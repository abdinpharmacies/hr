"""Central Odoo-shell transaction for staging, not receiving, BConnect stock."""
from collections import Counter, defaultdict
from decimal import Decimal
import json
import os

import psycopg2
from odoo import fields
from odoo.exceptions import AccessError, LockError, ValidationError

from migrate_inventory_worker import (
    CheckError, active_products, blockers, bulk_insert, check_schema, db_columns, legacy_opening,
    pending_catalog, resolve_store,
)


def references(cur, group, senders):
    docs = {}
    legacy_routes = defaultdict(dict)
    for header in group['headers']:
        sender_serial = header['sender_serial']
        sender = senders.get(sender_serial)
        legacy_ref = f'bconnect-pending/{group["store_serial"]}/{header["legacy_id"]}'
        ref = f'{legacy_ref}/{sender_serial}'
        if ref in docs or not sender or sender == group['store_id'] or not header['rows']:
            raise CheckError(f'{ref}: duplicate transfer, invalid sender, or missing lines')
        docs[ref] = dict(header, sender=sender)
        legacy_routes[legacy_ref][sender] = ref

    # Preserve older receipt references for their exact sending store only.
    # Keep both targeted spellings in the evidence check to reject duplicates
    # or orphan movements instead of treating either as a new receipt.
    all_refs = docs.keys() | legacy_routes.keys()
    cur.execute('SELECT header_ref, store_id FROM ab_inventory_header WHERE header_ref = ANY(%s)',
                (sorted(legacy_routes),))
    for legacy_ref, sender in cur.fetchall():
        ref = legacy_routes[legacy_ref].get(sender)
        if not ref or legacy_ref in docs:
            raise CheckError(f'{legacy_ref}: existing legacy reference has a different or ambiguous sending store')
        docs[legacy_ref] = docs.pop(ref)
    return docs, all_refs - docs.keys()


def existing_headers(cur, store, docs, *, after_insert=False, alternate_refs=()):
    refs = sorted(docs.keys() | set(alternate_refs))
    cur.execute('''SELECT id, header_ref, store_id, to_store_id, model_ref, res_id
                   FROM ab_inventory_header WHERE header_ref = ANY(%s)''', (refs,))
    existing = {}
    for id_, ref, sender, destination, model, legacy in cur.fetchall():
        if ref not in docs:
            raise CheckError(f'{ref}: existing header under a conflicting alternate reference')
        doc = docs[ref]
        if ref in existing or (sender, destination, model, legacy) != (doc['sender'], store, None, doc['legacy_id']):
            raise CheckError(f'{ref}: existing header has a different source or route')
        existing[ref] = id_
    cur.execute('''SELECT m.header_id, m.header_ref, m.store_id, m.status, m.model_ref,
                          m.res_id, m.qty::text, m.db_serial, m.product_id, s.product_id, p.eplus_serial
                   FROM ab_inventory m LEFT JOIN ab_product_source s ON s.id = m.source_id
                   LEFT JOIN ab_product p ON p.id = s.product_id
                    WHERE m.header_id = ANY(%s) OR m.header_ref = ANY(%s)''', (list(existing.values()), refs))
    by_header = defaultdict(Counter)
    for id_, ref, target, status, model, res_id, qty, db_serial, product, source_product, legacy_product in cur.fetchall():
        # Odoo decodes PostgreSQL numeric values as floats. Read text to compare
        # the exact stored quantity with the BConnect Decimal.
        pieces = Decimal(qty) if qty is not None else Decimal(0)
        valid_status = status == 'pending_store' if after_insert else status in ('pending_store', 'saved')
        if after_insert and not valid_status:
            raise CheckError(f'{ref}: staged movement is {status!r}, expected pending_store')
        if (ref not in existing or existing[ref] != id_ or target != store or not valid_status
                or model != 'ab_inventory' or res_id != 0 or db_serial or not pieces.is_finite() or pieces <= 0
                or not legacy_product or product != source_product):
            raise CheckError(f'{ref}: mismatched or orphaned movement under the BConnect reference')
        by_header[ref][legacy_product, pieces] += 1
    for ref in existing:
        expected = Counter((row['product'], Decimal(row['qty'])) for row in docs[ref]['rows'])
        if by_header[ref] != expected:
            if after_insert:
                raise CheckError(f'{ref}: newly inserted movement quantities differ; rolling back this run')
            raise CheckError(f'{ref}: existing movement quantities differ; not creating a replacement')
    return existing


def new_ids(cur, table, count):
    cur.execute('SELECT nextval(pg_get_serial_sequence(%s, %s)) FROM generate_series(1, %s)', (table, 'id', count))
    return iter(id_ for id_, in cur.fetchall())


def insert_pending(cur, store, docs, prepared, *, status='pending_store'):
    by_row = {item['row']: item for item in prepared.values()}
    header_ids = new_ids(cur, 'ab_inventory_header', len(docs))
    source_ids = new_ids(cur, 'ab_product_source', len(by_row))
    cur.execute("SELECT statement_timestamp() AT TIME ZONE 'UTC'")
    now = cur.fetchone()[0]
    audit = (1, 1, now, now)
    audit_fields = ('create_uid', 'write_uid', 'create_date', 'write_date')
    headers, sources, taxes, moves = [], [], [], []
    adjustments = 0
    for ref, doc in docs.items():
        header = next(header_ids)
        headers.append((header, ref, doc['sender'], store, doc['legacy_id'], *audit))
        for row in doc['rows']:
            item = by_row[row['row']]
            source = next(source_ids)
            sources.append((
                source, item['product_id'], item['uom'], item['quantity'], item['price'], item['cost'],
                None, 'ab_inventory', 0, 0, item['unit'], *item['basis'], *audit,
            ))
            taxes.extend((source, tax) for tax in item['tax_ids'])
            moves.append((header, ref, store, source, item['product_id'], item['price'],
                          item['qty'], 'ab_inventory', 0, status, *audit))
            adjustments += int('price_adjustment' in item)
    bulk_insert(cur, 'ab_inventory_header', ('id', 'header_ref', 'store_id', 'to_store_id', 'res_id',
                                            *audit_fields), headers)
    bulk_insert(cur, 'ab_product_source', ('id', 'product_id', 'uom_id', 'qty', 'price', 'purchase_price',
                'exp_date', 'source_model', 'bonus', 'extra_discount_percentage', 'recorded_unit_name',
                'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box', 'basis_medium_per_box',
                *audit_fields), sources)
    bulk_insert(cur, 'ab_product_source_tax_rel', ('source_id', 'tax_id'), taxes)
    bulk_insert(cur, 'ab_inventory', ('header_id', 'header_ref', 'store_id', 'source_id', 'product_id', 'price',
                                      'qty', 'model_ref', 'res_id', 'status', *audit_fields), moves)
    return adjustments


def receipt_model(env, store, replica_serial):
    replica = env['ab_replica_db'].sudo().search([
        ('active', '=', True), ('receive_branch_sales', '=', True), ('db_serial', '=', replica_serial),
        ('allowed_sales_store_ids', 'in', store.ids),
    ], limit=2)
    if len(replica) != 1 or not replica.sales_api_user_id or not replica.sales_origin or not store.sales_company_id:
        raise CheckError(f'Store {store.code}: configured Branch cannot confirm standalone pending stock')
    receiver = env['ab_sales_sync_request'].with_user(replica.sales_api_user_id).with_context(
        allowed_company_ids=store.sales_company_id.ids,
    )
    receiver._standalone_pending_scope(replica_serial, replica.sales_origin, store.code, 1, '0' * 64)
    return receiver


def process(env, request):
    cur = env.cr
    action = request['action']
    kind = request['kind']
    if (action not in ('check', 'apply') or kind not in ('opening', 'transfer')
            or cur.dbname != 'erp19' or os.geteuid() == 0):
        raise CheckError('expected the Central erp19 Odoo shell under the Odoo OS user')
    check_schema(cur, False)
    columns = db_columns(cur, 'ab_inventory_header')
    if 'to_store_id' not in columns or not hasattr(env['ab_sales_sync_request'], '_standalone_pending_selection'):
        raise CheckError('the deployed standalone receipt workflow is required')
    if action == 'apply':
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0))", ('bconnect-pending-transfer/v1',))
        if not cur.fetchone()[0]:
            raise CheckError('another BConnect stock staging run is active')
    groups = sorted(request['groups'], key=lambda group: group['store_id'])
    if len({group['store_id'] for group in groups}) != len(groups):
        raise CheckError('duplicate destination database store')
    result = {'created': 0, 'existing': 0, 'stores': {}}
    for group in groups:
        store_id, epoch = resolve_store(cur, group, False, action == 'apply')
        store = env['ab_store'].browse(store_id)
        if store.code != group['store_code']:
            raise CheckError('Central and Branch destination store codes differ')
        receiver = receipt_model(env, store, group['replica_serial'])
        alternate_refs = ()
        if kind == 'opening':
            ref = f'bconnect-opening/{group["store_serial"]}'
            # An opening is a standalone credit, not a transfer from another store.
            docs = {ref: dict(sender=store_id, legacy_id=0, rows=group['rows'])}
        else:
            if not store.allow_transfer:
                raise CheckError(f'Store {store.code}: transfers are not enabled')
            sender_serials = sorted({header['sender_serial'] for header in group['headers']})
            senders = env['ab_store'].with_context(active_test=False).search(
                fields.Domain('eplus_serial', 'in', sender_serials),
            )
            if len(senders) != len(sender_serials) or len(set(senders.mapped('eplus_serial'))) != len(sender_serials):
                raise CheckError(f'Store {store.code}: missing or ambiguous BConnect sending store')
            docs, alternate_refs = references(cur, group, {sender.eplus_serial: sender.id for sender in senders})
        existing = existing_headers(cur, store_id, docs, alternate_refs=alternate_refs)
        ready = {ref: doc for ref, doc in docs.items() if ref not in existing}
        if ready and kind == 'opening':
            if legacy_opening(cur, store_id, False):
                raise CheckError(f'Store {store.code}: legacy opening stock already exists; no replacement was staged')
            if issues := blockers(cur, store_id, epoch, None, False):
                raise CheckError(f'Store {store.code}: ' + '; '.join(issues))
        ready_keys = ([doc['legacy_id'] for doc in ready.values()] if kind == 'opening' else
                      [[doc['legacy_id'], doc['sender_serial']] for doc in ready.values()])
        prepared, contract = ({}, None)
        if ready:
            rows = [row for doc in ready.values() for row in doc['rows']]
            if problem := next((row['problem'] for row in rows if 'problem' in row), None):
                raise CheckError(problem)
            products = active_products(cur, sorted({row['product'] for row in rows}))
            if any(row['product'] not in products or products[row['product']][1] != row['product_code'] for row in rows):
                raise CheckError(f'Store {store.code}: BConnect and Central active product codes do not match')
            prepared, contract = pending_catalog(cur, {'rows': rows}, False)
        report = dict(existing=existing, ready=ready_keys, contract=contract)
        if kind == 'opening':
            report['price_adjustments'] = {str(item['row']): item['price_adjustment']
                                           for item in prepared.values() if 'price_adjustment' in item}
        result['stores'][str(group['store_serial'])] = report
        result['existing'] += len(existing)
        if action == 'apply':
            if sorted(ready_keys) != sorted(group.get('ready', [])) or contract != group.get('contract'):
                raise CheckError(f'Store {store.code}: Odoo preflight no longer matches; no new stock was committed')
            if not ready:
                continue
            opening = kind == 'opening'
            adjusted = insert_pending(cur, store_id, ready, prepared,
                                      status='pending_main' if opening else 'pending_store')
            if opening:
                headers = env['ab_inventory_header'].search([
                    ('header_ref', 'in', list(ready)), ('store_id', '=', store_id), ('to_store_id', '=', store_id),
                ])
                if len(headers) != len(ready):
                    raise CheckError(f'Store {store.code}: could not find the staged opening balance')
                headers.btn_all_to_store()
                # The next check reads raw SQL, before the transaction commits.
                env['ab_inventory'].flush_model(['status', 'write_date'])
            else:
                report['price_adjustments'] = adjusted
            inserted = existing_headers(cur, store_id, ready, after_insert=True)
            if set(inserted) != set(ready):
                raise CheckError(f'Store {store.code}: the inserted rows did not match the transfer set')
            # The real receipt engine must recognize every new header before commit.
            ledger = receiver.env['ab_inventory_header']
            movements = ledger._pending_store_movements(store, list(inserted.values())).grouped('header_id')
            for header in ledger.sudo().browse(list(inserted.values())):
                pending = movements.get(header.id, receiver.env['ab_inventory'])
                eligible = receiver._standalone_pending_selection(header, pending, store)
                if eligible != pending or not receiver._standalone_pending_revision(header, eligible, store):
                    raise CheckError(f'{header.header_ref}: not eligible for Branch receipt')
            report['created'] = inserted
            result['created'] += len(inserted)
    return result


def run_shell(env, request):
    try:
        result = process(env, request)
        if request['action'] == 'apply':
            env.cr.commit()
        print(json.dumps(result))
    except (CheckError, AccessError, LockError, ValidationError, psycopg2.Error, OSError, ValueError, TypeError,
            KeyError, ArithmeticError) as exc:
        env.cr.rollback()
        if isinstance(exc, CheckError):
            message = str(exc)
        elif isinstance(exc, psycopg2.Error):
            message = f'PostgreSQL rejected the transaction ({exc.pgcode or "connection error"})'
        else:
            message = f'Pending transfer validation failed ({type(exc).__name__})'
        print(json.dumps({'error': message}))
        raise SystemExit(2) from None
