"""Review or stage standalone opening stock at production replica abdin-63."""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import migrate_inventory_central as stock


HOST = 'erp-abdinpharmacies-com'
SERIAL = 88
ALIAS = 'abdin-63'
DATABASE = 'abdin_replica19'
SOURCE = '196.219.103.210'


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def source_rows(server, routes, config):
    serials = sorted(routes)
    markers = ','.join('?' for _ in serials)
    rows = defaultdict(list)
    with stock.source_cursor(server, config, config.get('TRUST_BCONNECT_CERTIFICATE', False),
                             ('store', 'item_catalog', 'item_class_store')) as cur:
        cur.execute(f'''SELECT sto_id, CASE WHEN activated = 1 THEN 1 ELSE 0 END
                        FROM store WHERE sto_id IN ({markers})''', serials)
        states = {}
        for key, active in cur:
            key = stock.positive_int(key)
            if key in states:
                raise stock.MigrationError(f'Duplicate BConnect store {key}.')
            states[key] = bool(active)
        # Fetch inactive stores as well, but surface their positive rows for review.
        # Negative and zero quantities are not opening credits.
        cur.execute(f'''SELECT s.sto_id, s.itm_id, p.itm_code, s.pharm_price,
                               s.sell_price, s.sell_tax, s.itm_qty
                        FROM item_class_store s LEFT JOIN item_catalog p ON p.itm_id = s.itm_id
                        WHERE s.sto_id IN ({markers}) AND s.itm_qty > 0
                        ORDER BY s.sto_id, s.itm_id, p.itm_code, s.pharm_price,
                                 s.sell_price, s.sell_tax, s.itm_qty''', serials)
        for row_no, (key, item, code, cost, price, tax, qty) in enumerate(cur, 1):
            key = stock.positive_int(key)
            values = (row_no, key, stock.positive_int(item), code, cost, price, tax, qty)
            rows[key].append(dict(zip(stock.CSV_HEADER, (str(v) if v is not None else '' for v in values))))
    return states, rows


def route_map(result):
    routes = {route['store_serial']: route for route in result['stores']}
    if (result['serial'] != SERIAL or not routes or len(routes) != len(result['stores'])
            or len({route['store_id'] for route in routes.values()}) != len(routes)):
        raise stock.MigrationError(f'Expected distinct stores for replica {SERIAL}.')
    return routes


def native_transfer_snapshot(cur, store_id, *, exclude_opening=None):
    """Recognize only intact, native destination transfer legs, not legacy credits."""
    cur.execute('''SELECT m.id, m.status, m.header_id, m.source_id, m.qty::text, m.write_date::text,
                          h.header_ref, h.write_date::text, t.id, t.status, t.write_date::text,
                          COALESCE(
                              h.header_ref = 'transfer/' || t.transfer_uuid
                              AND m.header_ref = h.header_ref
                              AND h.store_id = t.from_store_id AND h.to_store_id = t.to_store_id
                              AND m.store_id = t.to_store_id AND m.source_id = l.batch_reference
                              AND m.qty = l.qty_sent AND m.qty > 0
                              AND ((m.status = 'pending_store' AND t.status = 'pending')
                                   OR (m.status = 'cancelled' AND t.status IN ('cancelled', 'rejected'))),
                              false)
                   FROM ab_inventory m
                   LEFT JOIN ab_inventory_header h ON h.id = m.header_id
                   LEFT JOIN ab_transfer_header t ON h.model_ref = 'ab_transfer_header' AND t.id = h.res_id
                   LEFT JOIN ab_transfer_line l ON m.model_ref = 'ab_transfer_line'
                                                AND l.id = m.res_id AND l.header_id = t.id
                   WHERE m.store_id = %s AND m.status IS DISTINCT FROM 'saved'
                     AND (%s::integer IS NULL OR m.header_id IS DISTINCT FROM %s::integer)
                   ORDER BY m.id''', (store_id, exclude_opening, exclude_opening))
    rows = cur.fetchall()
    return dict(
        native_pending=sum(row[-1] and row[1] == 'pending_store' for row in rows),
        native_cancelled=sum(row[-1] and row[1] == 'cancelled' for row in rows),
        unresolved=sum(not row[-1] for row in rows),
        native_refs=sorted({row[6] for row in rows if row[-1]}),
        ledger=fingerprint(rows),
    )


def central_checks(env, groups, *, apply=False):
    """Verify Central and optionally stage the exact reviewed stock in one transaction."""
    from odoo.exceptions import AccessError
    from migrate_inventory_transfer_shell import existing_headers, insert_pending, receipt_model
    from migrate_inventory_worker import (
        CheckError, active_products, blockers, check_schema, legacy_opening, pending_catalog, resolve_store,
    )

    cur = env.cr
    if cur.dbname != 'erp19' or os.geteuid() == 0 or socket.gethostname().split('.')[0] != HOST:
        raise CheckError('Expected the Central erp19 Odoo shell under the Odoo OS user.')
    if not apply:
        cur.execute('SET TRANSACTION READ ONLY')
    cur.execute('SHOW transaction_read_only')
    if cur.fetchone()[0] != ('off' if apply else 'on'):
        raise CheckError('Unexpected Central transaction mode.')
    check_schema(cur, False)
    if apply:
        if not groups:
            raise CheckError('No reviewed stores to stage.')
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0))", ('bconnect-pending-transfer/v1',))
        if not cur.fetchone()[0]:
            raise CheckError('Another BConnect stock staging transaction is active.')
    if (len({group['store_id'] for group in groups}) != len(groups)
            or len({group['store_serial'] for group in groups}) != len(groups)
            or any(group['replica_serial'] != SERIAL for group in groups)):
        raise CheckError('Unexpected or duplicate destinations in the opening scope.')
    results = {}
    for group in sorted(groups, key=lambda item: item['store_id']):
        ref = f'bconnect-opening/{group["store_serial"]}'
        result = results[str(group['store_serial'])] = dict(issues=[])
        issues = result['issues']
        try:
            store_id, epoch = resolve_store(cur, group, False, apply)
            store = env['ab_store'].browse(store_id)
            if store.code != group['store_code']:
                raise CheckError('Central store code changed since verification.')
            rows = group['rows']
            docs = {ref: dict(sender=store_id, legacy_id=0, rows=rows)}
            existing = existing_headers(cur, store_id, docs)
            if existing:
                if not rows or apply:
                    raise CheckError('Opening already exists; inspect the original receipt.')
                result['existing'] = existing[ref]
                continue
            if legacy_opening(cur, store_id, False):
                issues.append('An older opening import already exists.')
            result.update(native_transfer_snapshot(cur, store_id))
            issues.extend(
                issue for issue in blockers(cur, store_id, epoch, None, False)
                if issue != 'pending inventory movements exist' or result['unresolved']
            )
            if not rows:
                continue
            try:
                receiver = receipt_model(env, store, SERIAL)
            except (AccessError, CheckError) as exc:
                issues.append(f'Standalone receipt unavailable: {exc}')
            products = active_products(cur, sorted({line['product'] for line in rows}))
            unmatched = sum(
                line['product'] not in products or products[line['product']][1] != line['product_code']
                for line in rows
            )
            if unmatched:
                issues.append(f'{unmatched} source lines lack an exact active Central product match.')
            else:
                prepared, result['contract'] = pending_catalog(cur, group, False)
                result['price_adjustments'] = sum('price_adjustment' in item for item in prepared.values())
            if apply:
                if issues or result != group['reviewed']:
                    reason = '; '.join(issues) or 'Central stock or receipt metadata changed since preflight.'
                    raise CheckError(f'Store {store.code}: {reason}')
                insert_pending(cur, store_id, docs, prepared, status='pending_main')
                header = env['ab_inventory_header'].search([('header_ref', '=', ref)])
                if len(header) != 1 or header.to_store_id != store or header.store_id != store:
                    raise CheckError(f'{ref}: could not verify the new opening document.')
                header.btn_all_to_store()
                env['ab_inventory'].flush_model(['status', 'write_date'])
                if existing_headers(cur, store_id, docs, after_insert=True) != {ref: header.id}:
                    raise CheckError(f'{ref}: opening movement verification failed.')
                ledger = receiver.env['ab_inventory_header']
                pending = ledger._pending_store_movements(store, [header.id])
                eligible = receiver._standalone_pending_selection(header, pending, store)
                if len(pending) != len(rows) or eligible != pending or not receiver._standalone_pending_revision(
                        header, eligible, store):
                    raise CheckError(f'{ref}: the new opening is not fully receivable.')
                if native_transfer_snapshot(cur, store_id, exclude_opening=header.id)['ledger'] != result['ledger']:
                    raise CheckError(f'{ref}: pre-existing pending inventory changed.')
                result['created'] = header.id
        except (CheckError, AccessError) as exc:
            if apply:
                raise
            issues.append(str(exc))
    return results


def run_central(env, groups, apply):
    import psycopg2
    from odoo.exceptions import AccessError, ValidationError
    from migrate_inventory_worker import CheckError

    try:
        result = central_checks(env, groups, apply=apply)
        if apply:
            env.cr.commit()
        return result
    except (AccessError, ValidationError, CheckError, psycopg2.Error) as exc:
        env.cr.rollback()
        return {'error': f'PostgreSQL: {exc.pgcode or "connection error"}'
                if isinstance(exc, psycopg2.Error) else str(exc)}


def check_central(groups, *, apply=False):
    script = (
        'import json, sys\n'
        f'sys.path.insert(0, {str(stock.HERE)!r})\n'
        'from preflight_bconnect_opening import run_central\n'
        f'print(json.dumps(run_central(env, json.loads({json.dumps(groups)!r}), {apply!r})))\n'
    )
    command = stock.odoo_shell('erp19', stock.CENTRAL_CONFIG)
    if not apply:
        program = command.index('--') + 1
        command[program:program] = ['env', 'PGOPTIONS=-c default_transaction_read_only=on']
    try:
        result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=600, check=False)
    except subprocess.TimeoutExpired:
        reason = 'Staging result uncertain; verify the opening references before retrying.' if apply else (
            'Central read-only catalog check timed out.')
        raise stock.MigrationError(reason) from None
    if result.returncode:
        raise stock.MigrationError(f'Central Odoo shell failed (exit {result.returncode}); verify before retrying.')
    try:
        report = json.loads(result.stdout)
    except ValueError:
        raise stock.MigrationError('Central Odoo shell did not return a report; verify before retrying.') from None
    if 'error' in report:
        raise stock.MigrationError(f'Central rejected the operation: {report["error"]}')
    return report


def preflight(path, *, selected_stores=(), approval=None):
    if socket.gethostname().split('.')[0] != HOST:
        raise stock.MigrationError(f'Run this preflight on the verified production host {HOST}.')
    servers = stock.load_servers(path)
    identity = {'ssh_alias': ALIAS, 'branch_odoo_db': DATABASE, 'bconnect_branch_ip': SOURCE}
    if len(servers) != 1 or any(servers[0].get(k) != v for k, v in identity.items()):
        raise stock.MigrationError('Expected exactly one enabled row matching the approved replica and source.')
    server = servers[0]
    stock.check_central_config()
    query = {'action': 'pending_routes'}
    branch = route_map(stock.worker(server, 'branch', query))
    routes = route_map(stock.worker(server, 'central', query | {'replica_serial': SERIAL}))
    if branch != routes:
        raise stock.MigrationError('Central and Branch Allowed Sales Stores do not match.')
    selected = set(selected_stores)
    if selected - routes.keys():
        raise stock.MigrationError('A selected store is not in replica 88 Allowed Sales Stores.')
    if selected:
        routes = {key: route for key, route in routes.items() if key in selected}

    config = stock.settings()
    if config.get('TRUST_BCONNECT_CERTIFICATE'):
        print('Warning: the existing BConnect settings do not verify the SQL Server certificate.', flush=True)
    states, raw = source_rows(server, routes, config)
    groups, source_issues, notes = [], {}, {}
    for key, route in sorted(routes.items()):
        original = raw.get(key, [])
        compatible = [row for row in original if row['product_code'].strip()]
        prepared, errors, fallback = stock.validate_rows(compatible, config)
        issues = source_issues[key] = []
        warnings = notes[key] = []
        if len(compatible) != len(original):
            issues.append(f'{len(original) - len(compatible)} BConnect lines have no item code.')
        if errors:
            issues.extend(f'{count} {reason}' for reason, count in sorted(errors.items()))
        if len(prepared) != len(compatible) and not errors:
            issues.append('Some positive source rows could not be prepared.')
        if fallback:
            warnings.append(f'{len(fallback)} lines use Exempt tax fallback.')
        if key not in states:
            issues.append('No BConnect store record for this E+ mapping.')
        elif not states[key] and original:
            warnings.append('Inactive BConnect store has positive stock; confirm the closing balance.')
        codes = {int(row['row']): row['product_code'].strip() for row in compatible}
        for row in prepared:
            row['product_code'] = codes[row['row']]
        groups.append(route | {'replica_serial': SERIAL, 'rows': prepared})

    print(f'{ALIAS}: checked {len(routes)} assigned stores and {sum(map(len, raw.values()))} '
          'positive BConnect rows. Zero and negative rows are ignored.', flush=True)
    central = check_central(groups)
    summary = defaultdict(int)
    ready = []
    for group in groups:
        key = group['store_serial']
        report = central[str(key)]
        line_count = len(raw.get(key, ()))
        issues = source_issues[key] + (report['issues'] if line_count else [])
        warnings = notes[key]
        if line_count and report.get('native_refs'):
            warnings.append(f'{report["native_pending"]} pending and {report["native_cancelled"]} cancelled '
                            'native transfer lines will be left unchanged. Verify no physical stock overlap: '
                            + ', '.join(report['native_refs']))
        if adjustments := report.get('price_adjustments'):
            warnings.append(f'{adjustments} selling prices would be raised by the existing cost rule.')
        if line_count and not issues and not report.get('existing'):
            try:
                if 'contract' not in report:
                    raise stock.MigrationError('Central did not verify the opening batch catalog.')
                checked = stock.worker(server, 'branch', group | {'action': 'pending_catalog', 'opening': True})
                if report['contract'] != checked['contract']:
                    issues.append('Central and Branch receipt metadata differ.')
            except stock.MigrationError as exc:
                issues.append(str(exc))
        if issues:
            status = 'BLOCKED'
        elif report.get('existing'):
            status = 'ALREADY STAGED OR RECEIVED'
        elif not line_count:
            status = 'NO POSITIVE STOCK'
        else:
            status = 'REVIEW' if warnings else 'READY'
            ready.append(group | {'reviewed': report})
        summary[status] += 1
        print(f'[{status}] {key}: {line_count} positive rows; reference bconnect-opening/{key}.')
        for issue in issues + warnings:
            print(f'  - {issue}')
    print('Summary: ' + ', '.join(f'{count} {state}' for state, count in sorted(summary.items())), flush=True)
    if summary['BLOCKED']:
        print('Blocked stores need correction. No inventory was written.', flush=True)
        return 1
    if not ready:
        print('No new openings to stage. No inventory was written.', flush=True)
        return 0
    token = fingerprint(['opening-approval-v1', server, states, raw, ready, notes])
    if approval is None:
        print(f'Approval fingerprint: {token}\nNo inventory was written.', flush=True)
        return 0
    if approval != token:
        raise stock.MigrationError('Approval fingerprint does not match the current preflight. Nothing was staged.')
    if source_rows(server, routes, config) != (states, raw):
        raise stock.MigrationError('BConnect stock changed during verification. Nothing was staged.')
    staged = check_central(ready, apply=True)
    for key, result in staged.items():
        print(f'Staged bconnect-opening/{key}: Central header {result["created"]}.')
    print('Openings are pending receipt, not saved stock. Receive each from abdin-63 Pending Stock.')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--servers', type=Path, default=stock.HERE / 'serv-migrate-inventory.csv')
    parser.add_argument('--store', action='append', type=int, default=[], help='Limit to this E+ store; repeat for a wave.')
    parser.add_argument('--apply', action='store_true', help='Stage the exact reviewed opening stock on Central.')
    parser.add_argument('--approval', help='Approval fingerprint from a new preflight with the same store selection.')
    args = parser.parse_args()
    if args.apply != bool(args.approval) or (args.approval and not re.fullmatch('[0-9a-f]{64}', args.approval)):
        parser.error('--apply requires --approval with the 64-character preflight fingerprint.')
    try:
        if args.apply:
            if not sys.stdin.isatty():
                parser.error('--apply must be run from an interactive terminal on Central.')
            if input('Keep BConnect frozen; pause Central and Branch stock writes and receipts. Type PAUSED: ') != 'PAUSED':
                raise stock.MigrationError('No stock-write pause confirmed. Nothing was staged.')
        return preflight(args.servers, selected_stores=args.store, approval=args.approval)
    except (stock.MigrationError, EOFError, OSError, ValueError, TypeError, KeyError, ArithmeticError) as exc:
        sys.exit(f'Opening migration stopped: {exc}')


if __name__ == '__main__':
    sys.exit(main())
