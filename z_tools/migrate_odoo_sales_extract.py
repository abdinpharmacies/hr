"""Read-only code sent to the Odoo shell on each Branch; nothing is installed there."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import json
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.tools import float_repr


MONEY = Decimal('0.0001')
LINE_PRECISION = Decimal('0.00000001')


def number(value, *, positive=False, step=None):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Invalid saved quantity, conversion, or amount') from None
    if not amount.is_finite() or not 0 <= amount <= 10**12 or (positive and not amount):
        raise ValueError('Invalid saved quantity, conversion, or amount')
    if step is not None and amount != amount.quantize(step, rounding=ROUND_HALF_UP):
        raise ValueError('Saved quantity or conversion exceeds Central precision')
    return amount


def money(value):
    return number(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def price_and_gross(value, qty):
    saved = number(value)
    price = saved.quantize(LINE_PRECISION, rounding=ROUND_HALF_UP)
    if price != saved:
        stored = float_repr(fields.Float.round(float(price), precision_digits=8), precision_digits=8)
        if number(float(stored)) != price:
            raise ValueError('Rounded unit price cannot be stored at Central precision')
    # Compare exact products before rounding to the verified amount precision.
    with localcontext() as context:
        context.prec = 50
        gross = money(qty * saved)
        if money(qty * price) != gross:
            raise ValueError('Rounding the saved unit price changes the verified line amount')
    return price, gross


def serialize(sale):
    lines = sale.with_context(active_test=False).line_ids
    if not 0 < len(lines) <= 250:
        raise ValueError('Expected 1–250 original bill lines')
    rows = []
    gross = []
    for line in lines:
        product, unit = line.product_id, line.uom_id
        if (not line.active or not product or not product.code or not unit or not unit.name
                or unit.category_id != product.uom_category_id):
            raise ValueError('Original product or unit is missing or ambiguous')
        qty = number(line.qty, positive=True, step=LINE_PRECISION)
        factor = number(unit.factor, positive=True, step=LINE_PRECISION)
        # Base POS prices are in the sold unit. Do not recompute the bill
        # using currently configured promotions, taxes, or contract terms.
        price, gross_amount = price_and_gross(line.sell_price, qty)
        gross.append(gross_amount)
        rows.append(dict(id=line.id, product=product.code, unit=unit.name, qty=str(qty),
                         factor=str(factor), price=str(price)))
    totals = [money(sale[name]) for name in ('amount_total_after_promo', 'total_after_discount')
              if name in sale._fields and sale[name] != 0]
    if len(set(totals)) > 1:
        raise ValueError('Stored paid invoice totals disagree')
    total = totals[0] if totals else sum(gross)
    frozen = []
    if 'ab_contract_net_amount' in lines._fields:
        frozen = [money(line.ab_contract_net_amount) for line in lines]
    if frozen and any(frozen) and sum(frozen) == total and all(n <= g for n, g in zip(frozen, gross)):
        net = frozen
    elif total == sum(gross):
        discount = any(sale[name] for name in ('promo_discount_amount', 'discount', 'total_invoice_discount')
                       if name in sale._fields)
        if not totals and discount:
            raise ValueError('No verified paid total for the historical discount')
        net = gross
    else:
        raise ValueError('No verifiable original allocation for the discounted invoice')
    for row, amount in zip(rows, net):
        row['net'] = str(amount)
    return dict(id=sale.id, store=sale.store_id.code, external_serial=sale.eplus_serial or False,
                occurred_at=fields.Datetime.to_string(sale.create_date), amount=str(total),
                delivery=bool(sale.is_delivery), lines=rows)


def export(env, date_from, date_to, database):
    tz = ZoneInfo('Africa/Cairo')

    def utc_start(day):
        return datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)

    with env.registry.cursor(readonly=True) as cr:
        read_env = env(cr=cr, context=dict(env.context, lang='en_US'))
        if cr.dbname != database:
            raise ValueError('The source database does not match servers.csv')
        inventory = read_env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if len(replica) != 1 or not replica.active:
            raise ValueError('Missing active Branch replica')
        origin = inventory._sales_transport_origin()
        emit(dict(serial=replica.db_serial, origin=origin, database=database))
        stores = replica.allowed_sales_store_ids.filtered(lambda store: store.active and store.allow_sale)
        cutoff = utc_start(date.fromisoformat(date_to) + timedelta(days=1))
        domain = (fields.Domain('store_id', 'in', stores.ids) & fields.Domain('status', '=', 'saved')
                  & fields.Domain('sales_stock_sale', '=', False) & fields.Domain('posted_at', '=', False)
                  & fields.Domain('create_date', '>=', utc_start(date.fromisoformat(date_from)))
                  & fields.Domain('create_date', '<', cutoff))
        last_id = 0
        while True:
            sales = read_env['ab_sales_header'].search(domain & fields.Domain('id', '>', last_id), order='id', limit=300)
            if not sales:
                break
            for sale in sales:
                try:
                    payload = serialize(sale)
                except ValueError as exc:
                    emit(dict(error=str(exc), id=sale.id))
                else:
                    emit(dict(bill=payload))
            last_id = sales[-1].id
            read_env.invalidate_all(flush=False)


def emit(payload):
    print(json.dumps(payload, allow_nan=False), flush=True)
