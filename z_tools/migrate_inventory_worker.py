"""Private SQL worker invoked as the Odoo OS user by the Central coordinator."""
from configparser import ConfigParser
import csv
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import io
import json
import os
import re
import sys

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values


MOVE_MODEL = 'ab_inventory'


class CheckError(Exception):
    pass


def decimal(value):
    return Decimal(str(value))


def positive_pieces(value):
    qty = decimal(value)
    if not qty.is_finite() or not 0 < qty < 2**31 or qty != qty.quantize(Decimal('0.000001')):
        raise CheckError('stock quantity exceeds the supported decimal precision or range')
    return qty


def same_number(actual, expected, tolerance=Decimal('0.000000000001')):
    return actual is not None and abs(decimal(actual) - decimal(expected)) <= tolerance


def get_config():
    config = ConfigParser(interpolation=None, strict=False)
    if not config.read('/opt/odoo19/odoo19.conf'):
        raise CheckError('cannot read the local Odoo configuration')
    options = config['options']
    if options.get('db_user') != 'odoo19' or options.get('db_host', 'False').lower() not in ('false', ''):
        raise CheckError('expected local PostgreSQL peer authentication as odoo19')
    return options


def db_columns(cur, table):
    cur.execute('''SELECT column_name, data_type FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = %s''', (table,))
    return dict(cur.fetchall())


def replica_serial(cur, options):
    serial = int(options.get('db_serial', '0'))
    if serial <= 0:
        raise CheckError('Branch has no configured replica serial')
    cur.execute('SELECT count(*) FROM ab_replica_db WHERE db_serial = %s AND active', (serial,))
    if cur.fetchone()[0] != 1:
        raise CheckError('Branch replica serial did not resolve to exactly one active replica')
    return serial


def resolve_store(cur, req, branch, write):
    central_checks = '' if branch else 'AND r.receive_branch_sales'
    lock = 'FOR UPDATE OF s' if write else ''
    mode = ('s.sales_stock_epoch' if branch else 's.sales_mirror_epoch')
    cur.execute(f'''SELECT s.id, {mode}
        FROM ab_replica_db r JOIN ab_replica_db_store_rel relation ON relation.replica_db_id = r.id
        JOIN ab_store s ON s.id = relation.store_id
        WHERE r.db_serial = %s AND r.active AND s.eplus_serial = %s AND s.active AND s.allow_sale
          {central_checks} {lock}''', (req['replica_serial'], req['store_serial']))
    rows = cur.fetchall()
    if len(rows) != 1:
        raise CheckError('E+ store does not resolve to exactly one allowed active sales store')
    store, epoch = rows[0]
    if 'store_id' in req and req['store_id'] != store:
        raise CheckError('store no longer matches the preflight mapping')
    if not branch:
        cur.execute('''SELECT r.db_serial FROM ab_store s LEFT JOIN ab_replica_db r ON r.id = s.sales_stock_owner_id
                       WHERE s.id = %s''', (store,))
        owner = cur.fetchone()[0]
        if owner and owner != req['replica_serial']:
            raise CheckError('Central store is owned by another stock replica')
    return store, epoch


def check_schema(cur, branch):
    movement = db_columns(cur, 'ab_inventory')
    source = db_columns(cur, 'ab_product_source')
    base_source = {'id', 'product_id', 'uom_id', 'qty', 'price', 'purchase_price', 'exp_date', 'source_model',
                   'bonus', 'extra_discount_percentage', 'create_uid', 'write_uid', 'create_date', 'write_date'}
    base_move = {'id', 'store_id', 'source_id', 'qty', 'model_ref', 'res_id', 'status', 'header_ref',
                 'create_uid', 'write_uid', 'create_date', 'write_date'}
    if branch:
        base_source |= {'res_id', 'sales_reference_per_piece'}
        base_move.add('sync_state')
    else:
        base_source |= {'recorded_unit_name', 'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box',
                        'basis_medium_per_box', 'no_expiry'}
        base_move |= {'product_id', 'price', 'db_serial'}
    if (not base_source <= source.keys() or not base_move <= movement.keys() or movement['qty'] != 'numeric'
            or not {'source_id', 'tax_id'} <= db_columns(cur, 'ab_product_source_tax_rel').keys()):
        raise CheckError('installed inventory schema is not supported by this migration')
    cur.execute('''SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
                   JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public'
                     AND c.relname IN ('ab_inventory', 'ab_product_source', 'ab_product_source_tax_rel')
                     AND NOT t.tgisinternal AND t.tgenabled <> 'D' ''')
    if cur.fetchone()[0]:
        raise CheckError('custom stock write triggers differ from the audited database schema')


def blockers(cur, store, epoch, prefix, branch):
    issues = []
    if epoch:
        issues.append('store has an active mirrored stock epoch; use the existing stock cutover workflow')
    cur.execute('''SELECT count(*) FROM (SELECT source_id FROM ab_inventory
                   WHERE store_id = %s AND status = 'saved'
                     AND NOT starts_with(COALESCE(header_ref, ''), %s)
                   GROUP BY source_id HAVING SUM(qty) <> 0) remaining''', (store, prefix))
    nonzero = cur.fetchone()[0]
    if nonzero:
        issues.append(f'{nonzero} existing nonzero batch balances')
    cur.execute("SELECT count(*) FROM ab_inventory WHERE store_id = %s AND status IS DISTINCT FROM 'saved'", (store,))
    if cur.fetchone()[0]:
        issues.append('pending inventory movements exist')
    if branch:
        for table in ('ab_inventory', 'ab_sales_header', 'ab_sales_return_header'):
            columns = db_columns(cur, table)
            if {'store_id', 'sync_state'} <= columns.keys():
                cur.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {} WHERE store_id = %s AND sync_state IN ('queued', 'attention'))")
                            .format(sql.Identifier(table)), (store,))
                if cur.fetchone()[0]:
                    issues.append(f'pending synchronization in {table}')
        header = db_columns(cur, 'ab_inventory_header')
        if 'sales_purchase_state' in header:
            cur.execute("""SELECT EXISTS (SELECT 1 FROM ab_inventory_header WHERE store_id = %s
                           AND sales_purchase_state IN ('queued', 'attention'))""", (store,))
            if cur.fetchone()[0]:
                issues.append('pending purchase deliveries exist')
        if {'transfer_queued', 'to_store_id'} <= header.keys():
            cur.execute('''SELECT EXISTS (SELECT 1 FROM ab_inventory_header WHERE (store_id = %s OR to_store_id = %s)
                           AND transfer_queued IS TRUE)''', (store, store))
            if cur.fetchone()[0]:
                issues.append('pending transfer deliveries exist')
    return issues


def active_products(cur, serials):
    cur.execute("""SELECT eplus_serial, id, code, uom_category_id FROM ab_product
                   WHERE eplus_serial = ANY(%s) AND active ORDER BY eplus_serial, id""", (serials,))
    products = {}
    for serial, id_, code, category in cur.fetchall():
        if serial in products:
            raise CheckError(f'E+ product {serial} maps to multiple active products')
        products[serial] = (id_, code, category)
    return products


def product_mapping(cur, serials, branch):
    # Unit positions are computed from the active category units in Odoo.
    products = active_products(cur, serials)
    categories = sorted({category for _, _, category in products.values() if category is not None})
    cur.execute("""SELECT category_id, id, name, factor FROM ab_product_uom
                   WHERE category_id = ANY(%s) AND active ORDER BY category_id, factor DESC, name, id""",
                (categories,))
    category_units = {}
    for category, id_, name, factor in cur.fetchall():
        category_units.setdefault(category, []).append((id_, name, factor))
    mapped, box_factors = {}, {}
    invalid_units = 0
    for serial, (id_, code, category) in products.items():
        units = category_units.get(category, [])
        if not units or any(factor is None or not decimal(factor).is_finite() or factor <= 0 for _, _, factor in units):
            invalid_units += 1
            continue
        uom, name, large = units[0]
        small = units[-1][2]
        medium = units[1][2] if len(units) > 2 else small
        boxes = [factor for _, unit, factor in units if unit == 'BOX']
        if not branch and len(boxes) > 1:
            invalid_units += 1
            continue
        if not branch:
            box_factors[category] = decimal(boxes[0]) if boxes else decimal(large)
        mapped[serial] = (id_, code, category, uom, name, decimal(large), decimal(small), decimal(medium))
    problems = []
    if len(products) != len(serials):
        problems.append(f'{len(set(serials) - products.keys())} E+ products have no active Odoo match')
    if invalid_units:
        problems.append(f'{invalid_units} products lack valid active units')
    if problems:
        raise CheckError('; '.join(problems))
    return mapped, box_factors


def prepare(cur, req, branch):
    rows = req['rows']
    if not rows or len({row['row'] for row in rows}) != len(rows):
        raise CheckError('expected distinct nonempty snapshot rows')
    mapped, box_factors = product_mapping(cur, sorted({row['product'] for row in rows}), branch)
    names = sorted({tax for row in rows for tax in row['taxes']})
    cur.execute('''SELECT name, id, percentage, COALESCE(apply_on_total, false)
                   FROM ab_taxes WHERE active AND name = ANY(%s)''', (names,))
    tax_map = {}
    for name, id_, percentage, total in cur.fetchall():
        if name in tax_map or percentage is None or not decimal(percentage).is_finite():
            raise CheckError('tax names must resolve uniquely to active tax definitions')
        if name == 'Exempt' and decimal(percentage) != 0:
            raise CheckError('Exempt tax must be exactly 0 percent')
        tax_map[name] = (id_, decimal(percentage), total)
    if len(tax_map) != len(names):
        raise CheckError('at least one mapped tax is not active or is missing')
    prepared = {}
    signature = sha256()
    for row in rows:
        product, code, category, uom, unit, large, small, medium = mapped[row['product']]
        original_price, cost = decimal(row['price']), decimal(row['purchase_price'])
        definitions = [tax_map[name] for name in row['taxes']]
        first = sum((cost * percent / 100 for _, percent, total in definitions if not total), Decimal(0))
        second = sum(((cost + first) * percent / 100 for _, percent, total in definitions if total), Decimal(0))
        mapped_cost = cost + first + second
        price = mapped_cost + Decimal('0.01') if original_price < mapped_cost else original_price
        ref = req['prefix'] + str(row['row'])
        pieces = positive_pieces(row['qty'])
        item = row | {'qty': pieces, 'product_id': product, 'uom': uom, 'unit': unit, 'large': large, 'small': small,
                      'quantity': pieces * small / large, 'price': price, 'cost': cost,
                      'tax_ids': sorted(definition[0] for definition in definitions), 'ref': ref}
        if price != original_price:
            item['price_adjustment'] = {'original_price': format(original_price, 'f'),
                                        'mapped_cost': format(mapped_cost, 'f'),
                                        'adjusted_price': format(price, 'f')}
        if not branch:
            box = box_factors[category]
            item['basis'] = (box, large, box / small, box / medium)
        prepared[ref] = item
        contract = [row['row'], product, code, str(pieces.normalize()), str(price.normalize()), str(cost.normalize()),
                    str(large.normalize()), str(small.normalize()), str(medium.normalize()),
                    [[name, str(pct.normalize()), total]
                                              for name, (_, pct, total) in zip(row['taxes'], definitions)]]
        signature.update(json.dumps(contract, ensure_ascii=True).encode() + b'\n')
    return prepared, signature.hexdigest()


def committed(cur, req, store, prepared, branch):
    extra = ('s.res_id, s.sales_reference_per_piece, m.sync_state' if branch else
             'm.product_id, m.price, m.db_serial, s.no_expiry, s.recorded_unit_name, '
             's.basis_box_factor, s.basis_unit_factor, s.basis_physical_per_box, s.basis_medium_per_box')
    cur.execute(f'''SELECT m.header_ref, m.id, m.store_id, m.status, m.model_ref, m.res_id, m.qty,
                          s.id, s.product_id, s.uom_id, s.qty, s.price, s.purchase_price, s.exp_date,
                          ARRAY(SELECT tax_id FROM ab_product_source_tax_rel WHERE source_id = s.id ORDER BY tax_id), {extra}
                   FROM ab_inventory m LEFT JOIN ab_product_source s ON s.id = m.source_id
                   WHERE m.header_ref LIKE %s''', (req['prefix'] + '%',))
    batches = {}
    for (ref, move, store_id, status, model, movement_ref, pieces, source, product, uom, source_qty,
         price, cost, expiry, taxes, *details) in cur.fetchall():
        expected = prepared.get(ref)
        if (not expected or str(expected['row']) in batches or source is None
                or (store_id, status, model, movement_ref, pieces, product, uom) !=
                (store, 'saved', MOVE_MODEL, 0, expected['qty'], expected['product_id'], expected['uom'])
                or expiry is not None or taxes != expected['tax_ids']
                or not same_number(source_qty, expected['quantity'], Decimal('0.000000001'))
                or price != expected['price'] or cost != expected['cost']):
            raise CheckError('committed inventory differs from this snapshot; no automatic replacement')
        key = str(expected['row'])
        if branch:
            remote = req.get('central_batches', {}).get(key)
            if not remote or details[0] != remote[0] or not same_number(details[1], expected['small']) or details[2] is not None:
                raise CheckError('Branch batch linkage or sync state differs from the Central handoff')
        elif (details[:5] != [product, price, None, True, expected['unit']]
              or not all(same_number(value, basis) for value, basis in zip(details[5:], expected['basis']))):
            raise CheckError('Central conversion fields or movement identity differ from the snapshot')
        batches[key] = [source, move]
    if batches and len(batches) != len(prepared):
        raise CheckError('incomplete committed snapshot references; inspect the original run')
    if branch and not batches and req.get('central_batches'):
        ids = [pair[0] for pair in req['central_batches'].values()]
        cur.execute('SELECT EXISTS (SELECT 1 FROM ab_product_source WHERE res_id = ANY(%s))', (ids,))
        if cur.fetchone()[0]:
            raise CheckError('a Central batch is already linked outside this Branch import')
    return batches


def bulk_insert(cur, table, columns, rows):
    query = sql.SQL('INSERT INTO {} ({}) VALUES %s').format(
        sql.Identifier(table), sql.SQL(', ').join(map(sql.Identifier, columns)))
    # Odoo's cursor unwraps psycopg2 SQL objects before formatting them.
    if batch_execute := getattr(cur, 'execute_values', None):
        batch_execute(query, rows, page_size=1000)
    else:
        execute_values(cur, query, rows, page_size=1000)


def insert(cur, req, store, prepared, branch):
    central = req.get('central_batches', {})
    if branch and set(central) != {str(item['row']) for item in prepared.values()}:
        raise CheckError('Branch import requires a complete committed Central handoff')
    cur.execute("SELECT nextval(pg_get_serial_sequence('ab_product_source', 'id')) FROM generate_series(1, %s)",
                (len(prepared),))
    ids = [row[0] for row in cur.fetchall()]
    cur.execute("SELECT statement_timestamp() AT TIME ZONE 'UTC'")
    now = cur.fetchone()[0]
    audit = (1, 1, now, now)
    audit_fields = ('create_uid', 'write_uid', 'create_date', 'write_date')
    source_extra = (('res_id', 'sales_reference_per_piece') if branch else
                    ('recorded_unit_name', 'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box',
                     'basis_medium_per_box', 'no_expiry'))
    move_extra = () if branch else ('product_id', 'price')
    sources, taxes, moves = [], [], []
    for source_id, item in zip(ids, prepared.values()):
        fields = ((central[str(item['row'])][0], item['small']) if branch else (item['unit'], *item['basis'], True))
        sources.append((source_id, item['product_id'], item['uom'], item['quantity'], item['price'], item['cost'],
                        None, MOVE_MODEL, 0, 0, *fields, *audit))
        taxes.extend((source_id, tax_id) for tax_id in item['tax_ids'])
        derived = () if branch else (item['product_id'], item['price'])
        moves.append((store, source_id, item['qty'], MOVE_MODEL, 0, 'saved', item['ref'], *derived, *audit))
    bulk_insert(cur, 'ab_product_source', ('id', 'product_id', 'uom_id', 'qty', 'price', 'purchase_price',
                'exp_date', 'source_model', 'bonus', 'extra_discount_percentage', *source_extra, *audit_fields), sources)
    bulk_insert(cur, 'ab_product_source_tax_rel', ('source_id', 'tax_id'), taxes)
    bulk_insert(cur, 'ab_inventory', ('store_id', 'source_id', 'qty', 'model_ref', 'res_id', 'status',
                'header_ref', *move_extra, *audit_fields), moves)


def parse_handoff(req):
    expected = ('row', 'sto_id', 'itm_id', 'qty_pieces', 'price', 'purchase_price', 'tax_names',
                'central_source_id', 'central_movement_id')
    reader = csv.DictReader(io.StringIO(req['handoff_csv'], newline=''))
    if tuple(reader.fieldnames or ()) != expected:
        raise CheckError('invalid Central handoff header')
    rows, batches = [], {}
    for entry in reader:
        if None in entry or any(value is None for value in entry.values()) or int(entry['sto_id']) != req['store_serial']:
            raise CheckError('Central handoff contains an invalid row or another store')
        row, product = map(int, (entry['row'], entry['itm_id']))
        qty = positive_pieces(entry['qty_pieces'])
        batch, move = map(int, (entry['central_source_id'], entry['central_movement_id']))
        if min(row, product, batch, move) <= 0 or max(product, batch, move) >= 2**31 or str(row) in batches:
            raise CheckError('invalid or repeated Central handoff row')
        batches[str(row)] = [batch, move]
        rows.append({'row': row, 'product': product, 'qty': str(qty), 'price': entry['price'],
                     'purchase_price': entry['purchase_price'], 'taxes': json.loads(entry['tax_names'])})
    if len({pair[0] for pair in batches.values()}) != len(batches) or len({pair[1] for pair in batches.values()}) != len(batches):
        raise CheckError('repeated Central batch or movement ID in the handoff')
    return req | {'rows': rows, 'central_batches': batches}


def fractional_reports(cur):
    period_fields = ('opening_qty', 'incoming_qty', 'outgoing_qty', 'closing_qty')
    for table, names in (
        ('ab_inventory_balance_report_line', ('balance_qty',)),
        ('ab_inventory_period_report_line', period_fields),
        ('ab_inventory_period_movement_line', period_fields),
    ):
        columns = db_columns(cur, table)
        cur.execute('SELECT name, ttype FROM ir_model_fields WHERE model = %s AND name = ANY(%s)',
                    (table, list(names)))
        model_types = dict(cur.fetchall())
        if any(columns.get(name) not in ('numeric', 'double precision') or model_types.get(name) != 'float'
               for name in names):
            return False
    return True


def pending_catalog(cur, req, branch):
    """Compare the metadata Branch needs to import the batches on receipt."""
    prepared, signature = prepare(cur, {'rows': req['rows'], 'prefix': ''}, branch)
    tax_ids = sorted({tax for item in prepared.values() for tax in item['tax_ids']})
    cur.execute('SELECT name, status FROM ab_taxes WHERE id = ANY(%s) ORDER BY name', (tax_ids,))
    contract = {
        'signature': signature,
        'units': {str(item['product']): item['unit'] for item in prepared.values()},
        'tax_statuses': [list(row) for row in cur.fetchall()],
    }
    if any(item['qty'] != item['qty'].to_integral_value() for item in prepared.values()) and not fractional_reports(cur):
        raise CheckError('inventory reports still use integer quantities')
    return prepared, contract


def pending_routes(cur, serial):
    cur.execute('''SELECT s.eplus_serial, s.id, s.code FROM ab_replica_db r
                   JOIN ab_replica_db_store_rel relation ON relation.replica_db_id = r.id
                   JOIN ab_store s ON s.id = relation.store_id
                   WHERE r.db_serial = %s AND r.active AND s.active AND s.allow_sale
                     AND s.eplus_serial > 0 ORDER BY s.eplus_serial''', (serial,))
    rows = cur.fetchall()
    if not rows or len({row[0] for row in rows}) != len(rows) or any(not row[2] for row in rows):
        raise CheckError('expected distinct active E+ stores with a configured store code')
    return {'serial': serial, 'stores': [dict(store_serial=legacy, store_id=id_, store_code=code)
                                        for legacy, id_, code in rows]}

def run(cur, req, options):
    branch = req['role'] == 'branch'
    action = req['action']
    if (req['role'] not in ('central', 'branch') or action not in (
            'identify', 'inspect', 'check', 'apply', 'pending_routes', 'pending_catalog',
    ) or (not branch and action in ('pending_routes', 'pending_catalog'))):
        raise CheckError('invalid worker request')
    cur.execute('SELECT current_database()')
    if cur.fetchone()[0] != req['database']:
        raise CheckError('database identity did not match')
    check_schema(cur, branch)
    if branch:
        serial = replica_serial(cur, options)
        if action == 'identify':
            return {'serial': serial}
        if action == 'pending_routes':
            return pending_routes(cur, serial)
        if serial != req['replica_serial']:
            raise CheckError('Branch replica identity changed since preflight')
        if action == 'pending_catalog':
            store, _epoch = resolve_store(cur, req, True, False)
            cur.execute('SELECT code FROM ab_store WHERE id = %s', (store,))
            if cur.fetchone()[0] != req['store_code']:
                raise CheckError('Branch destination store code changed since preflight')
            _prepared, contract = pending_catalog(cur, req, True)
            return {'contract': contract}
    if not re.fullmatch(r'eplus-seed/[A-Za-z0-9][A-Za-z0-9.-]{0,63}/[a-f0-9]{16}/', req['prefix']):
        raise CheckError('invalid inventory reference prefix')
    store, epoch = resolve_store(cur, req, branch, action == 'apply')
    problems = blockers(cur, store, epoch, req['prefix'], branch)
    if action == 'inspect':
        products = active_products(cur, req['product_serials']) if req.get('product_serials') else {}
        return {'store': store, 'blockers': problems,
                'products': {str(serial): values[0] for serial, values in products.items()},
                'fractional_reports': fractional_reports(cur)}
    if problems:
        raise CheckError('; '.join(problems))
    if branch and action == 'apply':
        req = parse_handoff(req)
    prepared, signature = prepare(cur, req, branch)
    adjustments = {str(item['row']): item['price_adjustment']
                   for item in prepared.values() if 'price_adjustment' in item}
    if action == 'apply':
        if branch and adjustments:
            raise CheckError('Central handoff contains an unadjusted below-cost price')
        if req.get('signature') != signature:
            raise CheckError('products, units, taxes or prices changed since preflight')
        if (any(qty['qty'] != qty['qty'].to_integral_value() for qty in prepared.values())
                and not fractional_reports(cur)):
            raise CheckError('inventory reports still use integer quantities')
    batches = committed(cur, req, store, prepared, branch)
    state = 'already committed' if batches else 'ready'
    if action == 'apply' and not batches:
        insert(cur, req, store, prepared, branch)
        batches = committed(cur, req, store, prepared, branch)
        if len(batches) != len(prepared):
            raise CheckError('post-insert check did not match the full snapshot')
        state = 'committed'
    return {'store': store, 'batches': batches, 'signature': signature, 'state': state,
            'price_adjustments': adjustments}


def main():
    req = json.load(sys.stdin.buffer)
    if os.geteuid() == 0:
        raise CheckError('the SQL worker must run as the Odoo OS user')
    options = get_config()
    port = options.get('db_port', 'False')
    with closing(psycopg2.connect(dbname=req['database'], user='odoo19', host='/var/run/postgresql',
                                   port=5432 if port.lower() in ('false', '') else int(port),
                                   connect_timeout=8, options='-c search_path=public -c lock_timeout=5000 -c statement_timeout=90000')) as conn:
        conn.set_session(readonly=req['action'] != 'apply')
        with conn, conn.cursor() as cur:
            result = run(cur, req, options)
        print(json.dumps(result))


if __name__ == '__main__':
    try:
        main()
    except (CheckError, psycopg2.Error, KeyError, ValueError, TypeError, OSError, ArithmeticError) as exc:
        if isinstance(exc, CheckError):
            message = str(exc)
        elif isinstance(exc, psycopg2.Error):
            message = f'PostgreSQL rejected the operation ({exc.pgcode or "connection error"})'
        else:
            message = f'Invalid worker input or configuration ({type(exc).__name__})'
        print(json.dumps({'error': message}))
        sys.exit(2)
