from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isfinite
from uuid import UUID, uuid5

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_sales.models.record_sync import _record_retryable


MONEY = Decimal('0.0001')
HISTORICAL_NAMESPACE = UUID('255052e4-a44e-44f0-9692-20bdb24c8769')


def numeric(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError(_('Historical return quantities or amounts could not be verified.')) from None
    if not number.is_finite() or not 0 <= number <= 10**12:
        raise ValidationError(_('Historical return quantities or amounts could not be verified.'))
    return number


def rounded(value):
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


class BillWizard(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def _bill_wizard_header_payload(self, header, record_type='sale'):
        result = super()._bill_wizard_header_payload(header, record_type=record_type)
        result['historical_return'] = record_type == 'sale' and header._historical_return_source()
        return result

    @api.model
    def bill_wizard_open_return_action(self, header_id):
        kind, sale = self._bill_wizard_get_record_from_ref(header_id)
        if kind != 'sale' or not sale._historical_return_source():
            return super().bill_wizard_open_return_action(header_id)
        return self.env['ab_sales_return_ui_api']._open_historical_return(sale)


class HistoricalSale(models.Model):
    _inherit = 'ab_sales_header'

    def _historical_return_source(self):
        self.ensure_one()
        return self.status == 'saved' and not self.sales_stock_sale and not self.posted_at

    def _check_historical_history(self):
        self.ensure_one()
        self.check_access('read')
        if not self._historical_return_source():
            raise ValidationError(_('The bill is not eligible for a historical return.'))
        if self.env['ir.config_parameter'].sudo().get_param('ab_sales_historical_return.history_verified') != '1':
            raise UserError(_('An administrator must verify the Branch return history before enabling historical returns.'))
        if self.line_ids.sudo().filtered('stock_evidence_json') or self.env['ab_inventory'].sudo().search_count(
                fields.Domain('store_id', '=', self.store_id.id) & fields.Domain('status', '=', 'saved')
                & fields.Domain('model_ref', '=', 'ab_sales_line') & fields.Domain('res_id', 'in', self.line_ids.ids),
                limit=1):
            raise ValidationError(_('This bill has conflicting stock history and needs review.'))


class HistoricalReturnUi(models.TransientModel):
    _inherit = 'ab_sales_return_ui_api'

    @api.model
    def _open_historical_return(self, sale):
        sale.check_access('read')
        self.env['ab_sales_inventory']._sales_stock_scope(sale.store_id)
        sale._check_historical_history()
        action = self._action_payload(sale=sale)
        action['name'] = self.env._('Historical Return')
        return action

    @api.model
    def _serialize_header(self, header):
        result = super()._serialize_header(header)
        if header._is_historical_stock_return():
            result.update(historical=True, external_serial=header.origin_eplus_serial or header.origin_header_id)
        return result

    @api.model
    def _historical_paid_bill(self, sale):
        sale = sale.sudo().with_context(active_test=False)
        amount = rounded(numeric(sale.total_net_amount))
        contract = getattr(sale, 'contract_id', False)
        facts = {}
        for line in sale.line_ids:
            qty = numeric(line.qty)
            factor = numeric(line.uom_id.factor)
            if (not line.active or not line.product_id.code or not qty or not factor
                    or line.uom_id.category_id != line.product_id.uom_category_id):
                raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
            net = line.ab_customer_amount if contract else line.net_amount
            facts[line.id] = dict(product=line.product_id.code, qty=qty, factor=factor, net=rounded(numeric(net)))
        line_total = sum(line['net'] for line in facts.values())
        if not facts or (contract and line_total != amount):
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        if line_total != amount:
            facts = self._historical_promo_nets(sale, facts, line_total, amount)
        return facts, amount

    @api.model
    def _historical_promo_nets(self, sale, facts, gross, paid):
        """Reconcile the original saved offer without repricing the returned cart."""
        error = self.env._('Historical return quantities or amounts could not be verified.')
        programs = getattr(sale, 'applied_program_ids', ())
        if len(programs) != 1:
            raise ValidationError(error)
        program, = programs
        bill_date = sale.create_date
        # These two offer types on explicit products only need the bill's
        # prices and quantities, not today's product domains or unit conversions.
        if (program.apply_disc_on not in ('fixed_price', 'on_order') or not program.product_ids
                or not bill_date or not program.write_date or program.write_date > bill_date
                or (program.rule_date_from and bill_date < program.rule_date_from)
                or (program.rule_date_to and bill_date > program.rule_date_to)):
            raise ValidationError(error)
        discount = rounded(numeric(sale.promo_discount_amount))
        saved_gross = rounded(numeric(sale.amount_total))
        if not discount or saved_gross - paid != discount:
            raise ValidationError(error)

        if gross != saved_gross:
            # A legacy line may retain four decimals while the saved header
            # uses currency precision. Never spread an unexplained difference.
            currency = sale.currency_id
            if not currency or currency.compare_amounts(float(gross), float(saved_gross)):
                raise ValidationError(error)
            facts = {
                key: dict(fact, net=rounded(numeric(currency.round(float(fact['net'])))))
                for key, fact in facts.items()
            }
            if sum(fact['net'] for fact in facts.values()) != saved_gross:
                raise ValidationError(error)

        discounts = {line.id: rounded(numeric(value)) for line, value in sale._promotion_discounts_by_line().items()}
        if (discounts.keys() != facts.keys() or sum(discounts.values()) != discount
                or any(discounts[key] > fact['net'] for key, fact in facts.items())):
            raise ValidationError(error)
        return {key: dict(fact, net=fact['net'] - discounts[key]) for key, fact in facts.items()}

    @api.model
    def _historical_legacy_sale_line(self, sale, line, facts, candidates, quantity, factor):
        # E-Plus used std_id, not the Odoo sale line ID, even if the numbers coincide.
        if (len(candidates) != 1 or line.sth_id != sale.eplus_serial
                or line.sto_id != sale.store_id.eplus_serial or not line.std_id or line.sale_line_id != line.std_id
                or not line.itm_eplus_id or line.itm_eplus_id != line.product_id.eplus_serial):
            return False
        sale_line_id, = candidates
        fact = facts[sale_line_id]
        # Later legacy returns may have seen the reduced quantity after an earlier partial return.
        snapshot = numeric(line.qty_sold_source) * numeric(line.source_uom_factor)
        if (not snapshot or quantity > snapshot or snapshot > fact['qty'] * fact['factor']
                or abs(numeric(line.qty_sold) - snapshot / factor) > MONEY):
            return False
        return sale_line_id

    @api.model
    def _historical_returned(self, sale, facts):
        unmatched = self.env._('A prior return could not be matched to this bill. Review the history first.')
        relevant = fields.Domain('origin_header_id', '=', sale.id)
        if sale.eplus_serial:
            relevant |= fields.Domain('origin_eplus_serial', '=', sale.eplus_serial)
            if sale.eplus_serial != sale.id:
                # Some pre-cutover records used the external number as origin.
                relevant |= (fields.Domain('origin_header_id', '=', sale.eplus_serial)
                             & fields.Domain('origin_eplus_serial', '=', False))
        records = self.env['ab_sales_return_header'].sudo().search(
            fields.Domain('store_id', '=', sale.store_id.id)
            & fields.Domain('status', 'in', ['pending', 'saved', 'unknown', 'prepending']) & relevant,
        )
        quantities = defaultdict(Decimal)
        financial = defaultdict(Decimal)
        refunded = Decimal(0)
        product_by_line = {line.id: line.product_id for line in sale.line_ids.sudo()}
        legacy_records = records.filtered(lambda item: not item.posted_at and (
            item.sales_return_id or item.f_transaction_id or any(item.line_ids.mapped('std_id'))
        ))
        if sale.eplus_serial and (legacy_records or records.filtered(lambda item: item.origin_header_id != sale.id)):
            count = self.env['ab_sales_header'].sudo().with_context(active_test=False).search_count(
                fields.Domain('store_id', '=', sale.store_id.id) & fields.Domain('eplus_serial', '=', sale.eplus_serial),
                limit=2,
            )
            if count != 1:
                raise ValidationError(unmatched)
        lines_by_product = defaultdict(list)
        if legacy_records:
            for sale_line_id, product in product_by_line.items():
                lines_by_product[product].append(sale_line_id)
        for record in records:
            legacy = record in legacy_records
            if legacy and (
                record.status != 'saved' or not record.sales_return_id or not record.f_transaction_id
                or not sale.eplus_serial or not sale.store_id.eplus_serial
                or (record.origin_eplus_serial and record.origin_eplus_serial != sale.eplus_serial)
                or (record.origin_header_id and record.origin_header_id != sale.id
                    and (record.origin_eplus_serial or record.origin_header_id != sale.eplus_serial))
            ):
                raise ValidationError(unmatched)
            # The legacy screen stored unselected invoice lines with a zero quantity.
            lines = record.line_ids.filtered('qty') if legacy else record.line_ids
            if record.status not in ('pending', 'saved') or not lines:
                raise ValidationError(unmatched)
            refunded += numeric(record.posted_refund_amount if record.posted_at else record.total_return_value)
            for line in lines:
                factor = line.posted_unit_factor if record.posted_at else line.uom_id.factor
                if not factor or line.uom_id.category_id != line.product_id.uom_category_id or not line.qty:
                    raise ValidationError(unmatched)
                factor = numeric(factor)
                quantity = numeric(line.qty) * factor
                sale_line_id = line.sale_line_id
                if legacy:
                    sale_line_id = self._historical_legacy_sale_line(
                        sale, line, facts, lines_by_product[line.product_id], quantity, factor,
                    )
                if sale_line_id not in facts or line.product_id != product_by_line[sale_line_id]:
                    raise ValidationError(unmatched)
                quantities[sale_line_id] += quantity
                if line.itm_nexist:
                    financial[sale_line_id] += quantity
        if any(qty > numeric(facts[key]['qty']) * numeric(facts[key]['factor']) for key, qty in quantities.items()):
            raise ValidationError(unmatched)
        return quantities, refunded, financial

    @api.model
    def _historical_batches(self, store, products):
        domain = (fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
                  & fields.Domain('source_id.product_id', 'in', products.ids)
                  & fields.Domain('source_id.res_id', '>', 0))
        groups = self.env['ab_inventory'].sudo()._read_group(domain, ['source_id'])
        return {source.id: source for source, in groups
                if source.sales_reference_per_piece > 0 and source.uom_id.factor > 0}

    @api.model
    def _historical_target(self, sources, product):
        choices = [source for source in sources.values() if source.product_id == product]
        today = fields.Date.context_today(self)
        eligible = [source for source in choices if not source.exp_date or source.exp_date >= today]
        return max(eligible or choices, key=lambda source: (source.res_id, source.id), default=None)

    @api.model
    def _historical_unfulfilled(self, line, fact, financial):
        if 'unfulfilled_qty' not in fact and (getattr(line, 'products_not_exist', False)
                                              or getattr(line, 'itm_nexist', False)
                                              or fact.get('sold_without_balance') or fact.get('unfulfilled')):
            raise ValidationError(self.env._('The historical shortage quantity is not verified.'))
        quantity = numeric(fact.get('unfulfilled_qty', 0))
        if quantity > numeric(fact['qty']):
            raise ValidationError(self.env._('The historical shortage quantity is not verified.'))
        return max(Decimal(0), quantity * numeric(fact['factor']) - financial[line.id])

    @api.model
    def _historical_return_unit(self, line):
        unit = line.product_id.unit_l_id
        if (not unit or not unit.active or unit.category_id != line.product_id.uom_category_id
                or not numeric(unit.factor)):
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        return unit

    @api.model
    def _historical_preview_lines(self, sale, facts, prior, financial):
        result = []
        for line in sale.line_ids.sudo():
            facts_line = facts[line.id]
            source_factor = numeric(facts_line['factor'])
            qty = numeric(facts_line['qty'])
            if not (source_factor and qty):
                raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
            unit = self._historical_return_unit(line)
            missing = self._historical_unfulfilled(line, facts_line, financial)
            result.append(dict(
                id=line.id, product_name=line.product_id.display_name, item_id=line.product_id.code,
                source_factor=float(source_factor), source_price=float(numeric(facts_line['net']) / qty),
                source_qty_sold=float(qty), source_max_qty=float(qty - prior[line.id] / source_factor),
                uom_id=unit.id, uom_options=[dict(id=unit.id, name=unit.display_name, factor=unit.factor)],
                return_batches=[],
                unfulfilled=bool(missing), sold_without_balance=bool(missing),
            ))
        return result

    @api.model
    @api.readonly
    def draft_preview(self, sale_header_id, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        if not sale._historical_return_source():
            return super().draft_preview(sale_header_id, session_token=session_token)
        employee, can_submit = self._authorize_browser_return(sale, session_token)
        sale._check_historical_history()
        facts, paid = self._historical_paid_bill(sale)
        prior, refunded, financial = self._historical_returned(sale, facts)
        lines = self._historical_preview_lines(sale, facts, prior, financial)
        return dict(origin_header_id=sale.id, store_id=sale.store_id.id, store_name=sale.store_id.display_name,
                    draft_scope=f'{self.env.cr.dbname}:{self.env.uid}:{employee.id}:{sale.store_id.id}:{sale.id}:historical',
                    status='draft', status_label=self.env._('Draft'), status_class='text-bg-info', historical=True,
                    external_serial=sale.eplus_serial or sale.id, can_set_pending=can_submit, lines=lines,
                    total_sales_net=float(paid), total_sales_gross=float(paid),
                    reprice_contract=bool(getattr(sale.sudo(), 'contract_id', False)),
                    remaining_refund=float(max(Decimal(0), paid - refunded)))

    @api.model
    @api.readonly
    def draft_refund_preview(self, sale_header_id, lines, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        if not sale._historical_return_source():
            return super().draft_refund_preview(sale_header_id, lines, session_token=session_token)
        self._authorize_browser_return(sale, session_token)
        sale._check_historical_history()
        facts, paid = self._historical_paid_bill(sale)
        prior, refunded, financial = self._historical_returned(sale, facts)
        _, refund = self._historical_return_lines(sale, lines, facts, prior, financial, paid, refunded)
        return float(refund)

    @api.model
    def _historical_token(self, token):
        return str(uuid5(HISTORICAL_NAMESPACE, self._return_token(token)))

    @api.model
    def check_return(self, sale_header_id, token, session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        if sale._historical_return_source():
            token = self._historical_token(token)
        return super().check_return(sale_header_id, token, session_token=session_token)

    @api.model
    def submit_return(self, sale_header_id, token, lines, notes='', session_token=False):
        sale = self._browser_return_sale(sale_header_id)
        if not sale._historical_return_source():
            return super().submit_return(sale_header_id, token, lines, notes=notes, session_token=session_token)
        self._authorize_browser_return(sale, session_token, submit=True)
        token = self._historical_token(token)
        if not self._try_return_token_lock(token):
            return {'state': 'in_progress'}
        recorded = self._return_for_token(sale, token)
        if recorded:
            return {'state': 'found', 'return': self._serialize_header(recorded)}
        if not isinstance(notes, str) or len(notes) > 4000 or not isinstance(lines, list) or not 0 < len(lines) <= 250:
            raise ValidationError(self.env._('Invalid return draft.'))
        sale.sudo()._lock_for_push()
        sale.invalidate_recordset()
        sale._check_historical_history()
        store = sale.store_id
        store._sales_ledger_lock()
        store._pin_record_sync_destination()
        facts, paid = self._historical_paid_bill(sale)
        prior, refunded, financial = self._historical_returned(sale, facts)
        values, refund = self._historical_return_lines(sale, lines, facts, prior, financial, paid, refunded)
        auth = self.env['ab_sales_inventory']._employee_stock_context(store, 'return')
        Return = self.env['ab_sales_return_header'].with_context(**auth)._return_records()
        with self.env.cr.savepoint():
            header = Return.create(dict(origin_header_id=sale.id, store_id=store.id, status='pending',
                                        return_client_token=token, notes=notes.strip(), line_ids=values,
                                        total_sales_net=float(paid), posted_at=fields.Datetime.now(),
                                        posted_refund_amount=float(refund), sync_state='queued'))
            postings = header._historical_stock_postings()
            if refund == 0 and not postings:
                raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
            if postings:
                self.env['ab_inventory_process'].with_context(**auth)._post_sales_movements(store, token, postings)
                store._schedule_record_inventory_delivery()
            header._schedule_record_delivery()
        return {'state': 'found', 'return': self._serialize_header(header)}

    @api.model
    def _historical_return_lines(self, sale, rows, facts, prior, financial, paid, refunded):
        if not isinstance(rows, list) or not 0 < len(rows) <= 250:
            raise ValidationError(self.env._('Invalid return draft.'))
        contract = getattr(sale.sudo(), 'contract_id', False)
        sold = {line.id: line for line in sale.line_ids.sudo()}
        sources = self._historical_batches(sale.store_id, sale.line_ids.product_id)
        result, requested_quantities, refund = [], {}, Decimal(0)
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'line_id', 'uom_id', 'qty', 'batch_id'}
                    or any(type(row[key]) is not int for key in ('line_id', 'uom_id'))
                    or row['batch_id'] is not False
                    or type(row['qty']) not in (int, float) or not isfinite(row['qty'])):
                raise ValidationError(self.env._('Invalid return draft.'))
            original = sold.get(row['line_id'])
            if not original or original.id in requested_quantities:
                raise ValidationError(self.env._('Invalid return draft.'))
            unit = self._historical_return_unit(original)
            quantity = numeric(row['qty'])
            if row['uom_id'] != unit.id or quantity != rounded(quantity):
                raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
            fact = facts[original.id]
            factor = numeric(unit.factor)
            source_factor = numeric(fact['factor'])
            sold_reference = numeric(fact['qty']) * source_factor
            requested = quantity * factor
            remaining = sold_reference - prior[original.id]
            if not quantity or not sold_reference or requested > remaining:
                raise ValidationError(self.env._('Return quantity exceeds max returnable quantity.'))
            financial_quantity = requested if original.product_id.is_service else min(
                requested, self._historical_unfulfilled(original, fact, financial))
            stock_quantity = requested - financial_quantity
            source = self._historical_target(sources, original.product_id) if stock_quantity else None
            if stock_quantity and not source:
                raise ValidationError(self.env._('No registered batch is available for the historical stock return.'))
            paid_line = numeric(fact['net'])
            price = paid_line * factor / sold_reference
            for amount, batch in ((financial_quantity, None), (stock_quantity, source)):
                if not amount:
                    continue
                if amount / factor != rounded(amount / factor):
                    raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
                result.append(fields.Command.create(dict(
                    sale_line_id=original.id, product_id=original.product_id.id, uom_id=unit.id,
                    source_uom_factor=float(source_factor), qty_str=f'{amount / factor:.4f}',
                    qty_sold=float(sold_reference / factor), qty_sold_source=float(numeric(fact['qty'])),
                    max_returnable_qty=float(remaining / factor), max_returnable_source=float(remaining / source_factor),
                    sell_price=float(price), sales_return_source_id=batch.id if batch else False,
                    itm_nexist=not bool(batch), posted_unit=unit.with_context(lang='en_US').name,
                    posted_unit_factor=float(factor), posted_product_code=fact['product'],
                )))
            requested_quantities[original.id] = requested
            if not contract:
                refund += rounded(paid_line * requested / sold_reference)

        if contract:
            contract_refund = self.env['ab_sales_return_header']._contract_stock_return_refund(
                sale, prior, requested_quantities, paid, historical=True,
            )
            refund = min(rounded(numeric(contract_refund)), paid - refunded)
        if refund < 0 or refund > paid - refunded or (refund == 0 and not contract):
            raise ValidationError(self.env._('The historical refund exceeds the remaining paid amount or is zero.'))
        if refund == 0 and not any(command[2]['sales_return_source_id'] for command in result):
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        return result, refund


class HistoricalStockReturn(models.Model):
    _inherit = 'ab_sales_return_header'

    def _is_historical_stock_return(self):
        self.ensure_one()
        if not self.posted_at or not self.return_client_token:
            return False
        try:
            if UUID(self.return_client_token).version != 5:
                return False
        except ValueError:
            return False
        source = self.sudo()._origin_sale()
        return bool(source and source._historical_return_source())

    def _historical_refund_verified(self):
        self.ensure_one()
        if not self._is_historical_stock_return() or self.sync_state != 'received' or not self.line_ids:
            return False
        if all(line.itm_nexist and not line.sales_return_source_id for line in self.line_ids):
            return True
        return bool(self.env['ab_inventory_header'].sudo().search_count(
            fields.Domain('store_id', '=', self.store_id.id)
            & fields.Domain('header_ref', '=', f'branch-stock/{self.return_client_token}'), limit=1,
        ))

    def _can_settle_return_stock(self):
        ready = super()._can_settle_return_stock()
        return ready and (not self._is_historical_stock_return() or self._historical_refund_verified())

    @api.model
    def _historical_pieces(self, qty, factor, source):
        rate = numeric(source.sales_reference_per_piece)
        if not rate:
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        exact = qty * factor / rate
        pieces = exact.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)
        try:
            pieces = stock_piece_quantity(pieces)
        except ValueError:
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.')) from None
        if (not pieces or abs(pieces * rate - qty * factor) > Decimal('0.000001')
                or (pieces != pieces.to_integral_value()
                    and not self.env['ab_inventory']._fractional_quantity_reports_ready())):
            raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        return pieces

    def _historical_stock_postings(self):
        self.ensure_one()
        postings = []
        for line in self.line_ids.sudo():
            batch = line.sales_return_source_id
            if line.itm_nexist and not batch:
                continue
            if line.itm_nexist or not batch or batch.product_id != line.product_id or not batch.res_id:
                raise ValidationError(self.env._('No registered batch is available for the historical stock return.'))
            qty = self._historical_pieces(numeric(line.qty), numeric(line.posted_unit_factor), batch)
            postings.append((line._name, line.id, batch.id, qty))
        return postings

    def _historical_stock_receipt_payload(self, serial):
        self.ensure_one()
        store = self.store_id
        record = self.env['ab_inventory_header'].sudo().search(
            fields.Domain('store_id', '=', store.id)
            & fields.Domain('sales_operation_id', '=', self.return_client_token), limit=1)
        expected = {line: (batch, qty) for _, line, batch, qty in self._historical_stock_postings()}
        if numeric(self.posted_refund_amount) == 0:
            sale = self.sudo()._origin_sale()
            if not getattr(sale, 'contract_id', False) or not expected:
                raise ValidationError(self.env._('Historical return quantities or amounts could not be verified.'))
        moves = self.env['ab_inventory'].sudo().search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('header_id', '=', record.id)
            & fields.Domain('status', '=', 'saved') & fields.Domain('model_ref', '=', 'ab_sales_return_line'),
            order='id',
        ) if record else self.env['ab_inventory']
        if (len(moves) != len(expected) or len({move.res_id for move in moves}) != len(expected)
                or any(expected.get(move.res_id) != (move.source_id.id, numeric(move.qty)) for move in moves)):
            raise ValidationError(self.env._('The original sale has no verified stock history.'))
        lines = {line.id: line for line in self.line_ids.sudo()}
        rows = [dict(res_id=move.id, line=move.res_id, source=move.source_id.res_id,
                     product=lines[move.res_id].posted_product_code, qty=stock_piece_payload(move.qty),
                     reference_qty=str(numeric(lines[move.res_id].qty) * numeric(lines[move.res_id].posted_unit_factor)))
                for move in moves]
        return dict(db_serial=serial, res_id=self.id, original=self.origin_header_id,
                    amount=self.posted_refund_amount, rows=rows)

    def _deliver_record_document(self):
        self.ensure_one()
        if not self._is_historical_stock_return():
            return super()._deliver_record_document()
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        if self.sync_state != 'queued':
            return 'done'
        try:
            serial = self.store_id._record_sync_replica().db_serial
            body = self._historical_stock_receipt_payload(serial)
            result = self.env['ab_sales_inventory']._branch_sync_rpc(
                'historical_return.submit', self.store_id.code, body,
            )
            if result != dict(kind='return', state='received', db_serial=serial, res_id=self.id):
                raise ValidationError(self.env._('Invalid Central sales stock response.'))
        except (requests.RequestException, UserError) as exc:
            if _record_retryable(exc):
                return 'retry'
            self._offline_write({'sync_state': 'attention'})
            return 'attention'
        self._offline_write({'sync_state': 'received', 'sync_next_retry_at': False})
        if body['amount'] == 0:
            self._write_return_state({'status': 'saved'})
        return 'done'
