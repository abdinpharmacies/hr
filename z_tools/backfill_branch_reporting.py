#!/opt/odoo19/venv19/bin/python3
"""Fill missing Central sales reporting from enrolled production Branches.

Run as root on vps-erp19. Running this script applies changes immediately.
Optional: --branches abdin-1 abdin-54 (default: configured abdin-N aliases).
Use --since to replace the default UTC cutoff. Results are saved as CSV on Central.
Uses a transient read-only Python process over SSH; installs nothing on Branch.
Only existing Central reporting records are updated, one batch per transaction.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import select
import shlex
import socket
import subprocess
import sys
import threading
import time


CENTRAL_HOST = 'erp-abdinpharmacies-com'
CENTRAL_CONFIG = '/opt/odoo19/conf-erp19.conf'
CENTRAL_DB = 'erp19'
BRANCH_CONFIG = '/opt/odoo19/odoo19.conf'
BRANCH_DB = 'abdin_replica19'
PYTHON = '/opt/odoo19/venv19/bin/python3'
SINCE = '2026-12-19 21:59:59'  # UTC; strictly greater than.
REPORT_DIR = Path('/opt/odoo19/backfill_reports')
NATIVE = 'branch-record-1'
HISTORICAL = ('branch-historical-sale-1', 'branch-historical-sale-review-1')
MODELS = {
    'sale': ('ab_sales_header', 'ab_sales_line'),
    'return': ('ab_sales_return_header', 'ab_sales_return_line'),
}
COUNT_FIELDS = (*MODELS['sale'], *MODELS['return'], 'skipped_documents', 'missing_documents',
                'unmatched_lines', 'unresolved_references', 'metadata_only')
CSV_FIELDS = ('branch', 'replica_serial', 'status', 'error', 'since_utc', 'run_cutoff_utc', *COUNT_FIELDS)
ALIAS = re.compile(r'abdin-[1-9][0-9]*(?:-wan)?\Z')
MAX_HEADERS = 100
MAX_LINES = 1000
MAX_FRAME = 48 * 1024 * 1024
SSH = ('ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
       '-o', 'ConnectTimeout=8', '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2')


class BackfillError(Exception):
    """An operational problem safe to print without customer data."""


def verify(test, message):
    if not test:
        raise BackfillError(message)


def positive_id(value):
    return type(value) is int and 0 < value < 2**31


def parse_since(value):
    try:
        parsed = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        if parsed.isoformat(sep=' ') == value:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('Use a UTC timestamp in YYYY-MM-DD HH:MM:SS format.')


def digest_origin(origin):
    return hashlib.sha256(origin.encode()).hexdigest()


def encode(value):
    frame = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    verify(len(frame) < MAX_FRAME, 'Batch exceeds the safe message size.')
    return frame + b'\n'


def setup_odoo(config_path, database, *, readonly=False):
    if readonly:
        os.environ['PGOPTIONS'] = '-c default_transaction_read_only=on'
    sys.path.insert(0, '/opt/odoo19/server')
    from odoo.modules.registry import Registry
    from odoo.tools import config

    config.parse_config([
        '-c', config_path, '-d', database, '--no-http', '--workers=0', '--max-cron-threads=0',
        '--http-port=5069', '--gevent-port=5072',
    ], setup_logging=True)
    threading.current_thread().dbname = database
    return Registry(database)


def branch_identity(env):
    from odoo.addons.ab_sales.sales_hardware import read_sales_disk_serial

    replica = env['ab_sales_inventory']._offline_replica()
    verify(len(replica) == 1 and replica.active and replica.allowed_sales_store_ids,
           'Branch sales identity is not enabled.')
    origin = digest_origin('hdd:' + read_sales_disk_serial())
    return {'serial': replica.db_serial, 'stores': sorted(replica.allowed_sales_store_ids.ids),
            'origin': origin}


def branch_batch(env, identity, request):
    from odoo import fields
    from odoo.addons.ab_sales.models.reporting_fields import SALES_REPORTING_FIELDS, sales_reporting_payload

    kind = request['kind']
    rows = request['documents']
    verify(kind in MODELS and isinstance(rows, list) and 0 < len(rows) <= MAX_HEADERS
           and request['serial'] == identity['serial'], 'Invalid Branch batch.')
    requested = {}
    total_lines = 0
    for row in rows:
        verify(positive_id(row['res_id']) and row['res_id'] not in requested
               and row['store_id'] in identity['stores']
               and row['schema'] in ((NATIVE, *HISTORICAL) if kind == 'sale' else (NATIVE,))
               and all(positive_id(item) for item in row['lines']), 'Invalid source record or store.')
        requested[row['res_id']] = row
        total_lines += len(row['lines'])
    verify(total_lines <= MAX_LINES, 'Too many source lines in a batch.')
    header_model, line_model = (env[model] for model in MODELS[kind])
    docs = header_model.search(fields.Domain('id', 'in', list(requested))
                               & fields.Domain('store_id', 'in', identity['stores']))
    matched = header_model.browse()
    for doc in docs:
        row = requested[doc.id]
        if doc.store_id.id != row['store_id']:
            continue
        historical = row['schema'] in HISTORICAL
        when = doc.create_date if historical else doc.posted_at
        if not when or fields.Datetime.to_string(when) != row['occurred_at']:
            continue
        if historical and (doc.status != 'saved' or doc.sales_stock_sale or doc.posted_at
                           or (doc.eplus_serial or False) != row['external_serial']):
            continue
        if kind == 'return' and doc.origin_header_id != row['sale_id']:
            continue
        matched += doc
    absent = null_columns(matched, SALES_REPORTING_FIELDS[header_model._name])
    valid = {
        doc.id: {'res_id': doc.id, 'fields': {key: value for key, value in sales_reporting_payload(doc).items()
                                            if key not in absent[doc.id]}, 'lines': []}
        for doc in matched
    }
    if matched:
        ids = {line for doc_id in matched.ids for line in requested[doc_id]['lines']}
        if ids:
            lines = line_model.search(fields.Domain('id', 'in', list(ids))
                                      & fields.Domain('header_id', 'in', list(valid)))
            by_doc = {doc_id: set(requested[doc_id]['lines']) for doc_id in valid}
            absent = null_columns(lines, SALES_REPORTING_FIELDS[line_model._name])
            for line in lines:
                doc_id = line.header_id.id
                if line.id in by_doc[doc_id] and line.product_id.code:
                    valid[doc_id]['lines'].append({
                        'res_id': line.id, 'product': line.product_id.code,
                        'original': line.sale_line_id if kind == 'return' else False,
                        'fields': {key: value for key, value in sales_reporting_payload(line).items()
                                   if key not in absent[line.id]},
                    })
    return {'documents': list(valid.values())}


def central_replica(env, identity):
    from odoo import fields

    replica = env['ab_replica_db'].search(
        fields.Domain('db_serial', '=', identity['serial'])
        & fields.Domain('active', '=', True) & fields.Domain('receive_branch_sales', '=', True),
        limit=1,
    )
    verify(replica and replica.sales_api_user_id and replica.sales_origin
           and digest_origin(replica.sales_origin) == identity['origin'],
           'Branch hardware identity does not match Central enrollment.')
    stores = replica.allowed_sales_store_ids.filtered(
        lambda store: store.active and store.allow_sale and store.sales_company_id in replica.sales_api_user_id.company_ids)
    verify(identity['stores'] and set(identity['stores']) <= set(stores.ids),
           'Branch store IDs do not match its active Central enrollment.')
    return replica, stores.browse(identity['stores'])


def central_page(env, identity, request):
    from odoo import fields

    replica, stores = central_replica(env, identity)
    model = env[MODELS[request['kind']][0]]
    domain = (fields.Domain('replica_id', '=', replica.id) & fields.Domain('store_id', 'in', stores.ids)
              & fields.Domain('occurred_at', '>', request['since']) & fields.Domain('create_date', '<', request['before'])
              & fields.Domain('id', '>', request['after']))
    docs = model.search(domain, order='id', limit=request['limit'])
    items = []
    count = 0
    after = request['after']
    skipped = 0
    for doc in docs:
        snap = doc.receipt_id.snapshot
        schema = snap.get('schema')
        if (schema not in ((NATIVE, *HISTORICAL) if model._name == 'ab_sales_header' else (NATIVE,))
                or snap.get('res_id' if schema == NATIVE else 'id') != doc.res_id
                or snap.get('posted_at' if schema == NATIVE else 'occurred_at') != fields.Datetime.to_string(doc.occurred_at)
                or doc.receipt_id.replica_id != replica
                or (schema == NATIVE and snap.get('db_serial') != replica.db_serial)):
            skipped += 1
            after = doc.id
            continue
        lines = doc.line_ids.mapped('res_id')
        if count + len(lines) > MAX_LINES:
            if items:
                break
            skipped += 1  # Source record exceeds the guarded size.
            after = doc.id
            continue
        count += len(lines)
        items.append({
            'id': doc.id, 'res_id': doc.res_id, 'store_id': doc.store_id.id,
            'occurred_at': fields.Datetime.to_string(doc.occurred_at), 'schema': schema,
            'external_serial': snap.get('external_serial', False),
            'sale_id': doc.sale_id.res_id if request['kind'] == 'return' else False,
            'lines': lines,
        })
        after = doc.id
    return {'documents': items, 'after': after, 'skipped_documents': skipped}


def null_columns(records, names):
    """ORM reads conflate SQL NULL with stored False/0. Query nullness only."""
    from odoo.tools import SQL

    names = sorted(name for name in names if name in records._fields and records._fields[name].store
                   and records._fields[name].column_type and not records._fields[name].inherited)
    if not records or not names:
        return dict.fromkeys(records.ids, frozenset())
    records.env.cr.execute(SQL(
        'SELECT id, %s FROM %s WHERE id = ANY(%s)',
        SQL(', ').join(SQL('%s IS NULL', SQL.identifier(name)) for name in names),
        SQL.identifier(records._table), records.ids,
    ))
    return {record_id: {name for name, missing in zip(names, flags) if missing}
            for record_id, *flags in records.env.cr.fetchall()}


def fill_values(record, values, unresolved, missing, raw, counts):
    meta = dict(record.json_metadata or {})
    updates = {}
    new_meta = {}
    for key, value in unresolved.items():
        if (key in missing or (key == 'applied_program_ids' and not record[key]
                              and ('company_id' in missing or key in meta))):
            counts['unresolved_references'] += 1
            if key not in meta:
                new_meta[key] = value
    for key, value in values.items():
        field = record._fields[key]
        empty = key in missing or (field.type in ('char', 'text', 'selection', 'many2one') and not record[key])
        if field.type == 'many2many':
            # A new invoice's empty relation is a legitimate empty snapshot.
            # First evidence retained in metadata also permits a later retry.
            empty = not record[key] and ('company_id' in missing or key in meta)
            if not raw.get(key):
                continue
        if not empty or (key in meta and key != 'is_delivery' and meta[key] != raw.get(key)):
            continue
        if field.type in ('char', 'text') and not value:
            continue
        updates[key] = value
    if new_meta:
        combined = {**meta, **new_meta}
        if len(encode(combined)) <= 32768:
            updates['json_metadata'] = combined
    return updates


def central_apply(env, identity, request):
    from odoo import fields
    from odoo.addons.ab_sales.models.received_documents import _RECEIVING
    from odoo.addons.ab_sales.models.reporting_fields import ReportingValues, SALES_REPORTING_FIELDS, reporting_input

    replica, stores = central_replica(env, identity)
    kind = request['kind']
    header_name, line_name = MODELS[kind]
    header_model = env[header_name].with_context(_sales_receiver=_RECEIVING)
    line_model = env[line_name].with_context(_sales_receiver=_RECEIVING)
    expected = {row['res_id']: row for row in request['expected']}
    payload = request['payload']['documents']
    supplied = {row['res_id']: row for row in payload}
    verify(len(supplied) == len(payload) and supplied.keys() <= expected.keys(), 'Unexpected Branch document IDs.')
    docs = header_model.search(
        fields.Domain('id', 'in', [expected[key]['id'] for key in supplied])
        & fields.Domain('replica_id', '=', replica.id) & fields.Domain('store_id', 'in', stores.ids)
        & fields.Domain('occurred_at', '>', request['since']) & fields.Domain('create_date', '<', request['before']),
        order='id',
    )
    docs.lock_for_update(allow_referencing=True)
    docs.invalidate_recordset()
    lines = docs.line_ids.sorted('id')
    lines.lock_for_update(allow_referencing=True)
    lines.invalidate_recordset()
    allowed_headers, allowed_lines = SALES_REPORTING_FIELDS[header_name], SALES_REPORTING_FIELDS[line_name]
    header_null = null_columns(docs, allowed_headers | (
        {'company_id', 'currency_id', 'is_delivery'} if kind == 'sale' else set()))
    line_null = null_columns(lines, allowed_lines | ({'sell_price'} if kind == 'return' else set()))
    counts = Counter(missing_documents=len(expected) - len(docs))
    for store, store_docs in docs.grouped('store_id').items():
        gathered = {}
        line_rows = defaultdict(dict)
        for doc in store_docs:
            row = expected[doc.res_id]
            snap = doc.receipt_id.snapshot
            if (doc.store_id.id != row['store_id'] or doc.receipt_id.replica_id != replica
                    or fields.Datetime.to_string(doc.occurred_at) != row['occurred_at']
                    or snap.get('schema') != row['schema']
                    or snap.get('res_id' if row['schema'] == NATIVE else 'id') != doc.res_id):
                counts['skipped_documents'] += 1
                continue
            source = supplied[doc.res_id]
            gathered[doc.id] = reporting_input(source['fields'], allowed_headers)
            requested_lines = set(row['lines'])
            for item in source['lines']:
                line_id = item['res_id']
                verify(line_id in requested_lines and line_id not in line_rows[doc.id], 'Unexpected Branch line ID.')
                line_rows[doc.id][line_id] = item
        actor = replica.sales_api_user_id
        actor_context = {'allowed_company_ids': [store.sales_company_id.id], 'lang': 'en_US'}
        header_converter = ReportingValues(header_model.with_user(actor).with_context(actor_context), store,
                                           list(gathered.values()), allowed_headers)
        line_converter = ReportingValues(line_model.with_user(actor).with_context(actor_context), store, [
            reporting_input(item['fields'], allowed_lines) for rows in line_rows.values() for item in rows.values()
        ], allowed_lines)
        for doc in store_docs:
            if doc.id not in gathered:
                continue
            raw = gathered[doc.id]
            vals, unresolved = header_converter.values(raw)
            snap = doc.receipt_id.snapshot
            missing = header_null[doc.id]
            if kind == 'sale':
                delivery = snap.get('is_delivery' if snap['schema'] == NATIVE else 'delivery')
                if type(delivery) is bool:
                    vals['is_delivery'] = delivery
                vals['company_id'] = store.sales_company_id.id
                vals['currency_id'] = store.sales_company_id.currency_id.id
            updates = fill_values(doc, vals, unresolved, missing, raw, counts)
            if updates:
                doc.write(updates)
                counts[header_name if updates.keys() - {'json_metadata'} else 'metadata_only'] += 1
            receipt_lines = {row['res_id' if snap['schema'] == NATIVE else 'id']: row
                             for row in snap['lines']}
            for line in doc.line_ids:
                item = line_rows[doc.id].get(line.res_id)
                evidence = receipt_lines.get(line.res_id)
                if (not item or not evidence or item['product'] != line.product_code
                        or evidence.get('product') != line.product_code
                        or (kind == 'return' and (item['original'] != line.sale_line_id.res_id
                                                  or evidence.get('original') != line.sale_line_id.res_id))):
                    counts['unmatched_lines'] += 1
                    continue
                raw = item['fields']
                vals, unresolved = line_converter.values(raw, product_code=line.product_code)
                if kind == 'return' and type(evidence.get('price')) in (int, float) and 0 <= evidence['price'] <= 10**12:
                    vals['sell_price'] = evidence['price']
                updates = fill_values(line, vals, unresolved, line_null[line.id], raw, counts)
                if updates:
                    line.write(updates)
                    counts[line_name if updates.keys() - {'json_metadata'} else 'metadata_only'] += 1
    return dict(counts)


def worker(role):
    verify(os.geteuid() == pwd.getpwnam('odoo19').pw_uid, 'Workers must run as the Odoo service user.')
    central = role == '--central-worker'
    verify(not central or socket.gethostname().split('.')[0] == CENTRAL_HOST, 'Not the production Central host.')
    registry = setup_odoo(CENTRAL_CONFIG if central else BRANCH_CONFIG,
                          CENTRAL_DB if central else BRANCH_DB, readonly=not central)
    from odoo import SUPERUSER_ID, api

    identity = None
    while frame := sys.stdin.buffer.readline(MAX_FRAME):
        try:
            verify(frame.endswith(b'\n'), 'Incomplete or oversized request.')
            request = json.loads(frame)
            operation = request['op']
            readonly = operation != 'apply' or not central
            with registry.cursor(readonly=readonly) as cr:
                if readonly:
                    cr.execute('SET TRANSACTION READ ONLY')
                cr.execute("SET LOCAL statement_timeout = '45s'")
                cr.execute("SET LOCAL lock_timeout = '5s'")
                env = api.Environment(cr, SUPERUSER_ID, {'lang': 'en_US', 'active_test': False})
                if central and operation == 'start':
                    # Also verify that the reporting rollout is live before contacting Branches.
                    verify('contract_id' in env['ab_sales_header']._fields, 'Central reporting code is not installed.')
                    cr.execute('SELECT contract_id FROM ab_sales_header LIMIT 0')
                    result = {'before': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}
                elif central and operation == 'identify':
                    central_replica(env, request['identity'])
                    result = {}
                elif central and operation == 'page':
                    result = central_page(env, request['identity'], request)
                elif central and operation == 'apply':
                    result = {'counts': central_apply(env, request['identity'], request)}
                elif not central and operation == 'identify':
                    identity = branch_identity(env)
                    result = identity
                elif not central and operation == 'fetch' and identity:
                    result = branch_batch(env, identity, request)
                else:
                    raise BackfillError('Unknown worker request.')
            sys.stdout.buffer.write(encode(result))
            sys.stdout.buffer.flush()
        except Exception as exc:
            # Neither malformed payloads nor ORM errors may print customer data.
            error = str(exc) if isinstance(exc, BackfillError) else type(exc).__name__
            sys.stdout.buffer.write(encode({'error': error}))
            sys.stdout.buffer.flush()


class Process:
    def __init__(self, proc):
        self.proc = proc
        self.buffer = bytearray()

    def call(self, request):
        verify(self.proc.poll() is None, 'The worker exited.')
        deadline = time.monotonic() + 180
        try:
            frame = memoryview(encode(request))
            while frame:
                _, writable, _ = select.select([], [self.proc.stdin], [], max(0, deadline - time.monotonic()))
                verify(writable, 'Worker request timed out.')
                frame = frame[os.write(self.proc.stdin.fileno(), frame[:4096]):]
            while b'\n' not in self.buffer:
                readable, _, _ = select.select([self.proc.stdout], [], [], max(0, deadline - time.monotonic()))
                verify(readable, 'Worker reply timed out.')
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                verify(chunk and len(self.buffer) + len(chunk) <= MAX_FRAME, 'Worker disconnected or returned an oversized reply.')
                self.buffer.extend(chunk)
        except OSError as exc:
            raise BackfillError(f'Worker communication failed ({type(exc).__name__}).') from None
        line, _, tail = self.buffer.partition(b'\n')
        self.buffer = tail
        try:
            response = json.loads(line)
        except (ValueError, UnicodeError):
            raise BackfillError('Worker returned an invalid response.') from None
        if 'error' in response:
            raise BackfillError(response['error'])
        return response


@contextmanager
def launch(command):
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        yield Process(proc)
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def branch_aliases():
    path = Path(__file__).resolve().with_name('serv-prod.csv')
    with path.open(encoding='utf-8-sig', newline='') as source:
        rows = [row for row in csv.DictReader(source) if row['enabled'].strip() == '1']
    aliases = [row['ssh_alias'].strip() for row in rows]
    verify(aliases and len(set(aliases)) == len(aliases)
           and all(ALIAS.fullmatch(alias) for alias in aliases)
           and all(row['branch_odoo_db'].strip() == BRANCH_DB for row in rows),
           'Invalid enabled Branch roster in serv-prod.csv.')
    return aliases


def run_branch(local, remote, identity, since, before, limit, totals):
    for kind in MODELS:
        after = 0
        while True:
            page = local.call({'op': 'page', 'identity': identity, 'kind': kind, 'since': since, 'before': before,
                               'after': after, 'limit': limit})
            totals['skipped_documents'] += page['skipped_documents']
            if page['after'] == after:
                break
            after = page['after']
            if not page['documents']:
                continue
            expected = page['documents']
            payload = remote.call({'op': 'fetch', 'kind': kind, 'serial': identity['serial'],
                                   'documents': [{key: value for key, value in row.items() if key != 'id'}
                                                 for row in expected]})
            request = {'op': 'apply', 'identity': identity, 'kind': kind, 'expected': expected,
                       'payload': payload, 'since': since, 'before': before}
            for attempt in range(3):
                try:
                    counts = local.call(request)['counts']
                    break
                except BackfillError as exc:
                    if attempt == 2 or str(exc) not in ('LockError', 'SerializationFailure', 'DeadlockDetected'):
                        raise
                    time.sleep(attempt + 1)
            totals.update(counts)


def summary(counts):
    return ', '.join(f'{key}={counts[key]}' for key in COUNT_FIELDS)


def flush_report(stream):
    stream.flush()
    os.fsync(stream.fileno())


@contextmanager
def open_report(directory=REPORT_DIR):
    directory.mkdir(mode=0o750, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    path = directory / f'branch-reporting-{stamp}.csv'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        flush_report(stream)
        yield path, stream, writer


def save_branch_report(stream, writer, alias, serial, status, error, since, before, totals):
    writer.writerow({
        'branch': alias, 'replica_serial': serial, 'status': status, 'error': error,
        'since_utc': since, 'run_cutoff_utc': before,
        **{key: totals[key] for key in COUNT_FIELDS},
    })
    flush_report(stream)


def process_branches(local, aliases, branch_command, since, limit):
    before = local.call({'op': 'start'})['before']
    verify(since < before, 'The strict UTC cutoff must be earlier than the start of the run.')
    all_counts = Counter()
    seen = set()
    failed = []
    with open_report() as (report_path, stream, writer):
        print(f'Applying reporting backfill after {since} UTC; fixed run cutoff {before} UTC.', flush=True)
        print(f'CSV report: {report_path}', flush=True)
        for alias in aliases:
            totals = Counter()
            status, error, serial = 'completed', '', None
            try:
                with launch([*SSH, alias, branch_command]) as remote:
                    identity = remote.call({'op': 'identify'})
                    local.call({'op': 'identify', 'identity': identity})
                    serial = identity['serial']
                    verify(serial not in seen, 'Duplicate replica in this run.')
                    seen.add(serial)
                    run_branch(local, remote, identity, since, before, limit, totals)
            except (BackfillError, OSError) as exc:
                status = 'incomplete'
                error = str(exc) if isinstance(exc, BackfillError) else type(exc).__name__
                failed.append(alias)
            except KeyboardInterrupt:
                save_branch_report(stream, writer, alias, serial, 'interrupted',
                                   'Interrupted; verify any in-flight batch on rerun.', since, before, totals)
                raise BackfillError(f'Interrupted. Partial CSV report: {report_path}') from None
            save_branch_report(stream, writer, alias, serial, status, error, since, before, totals)
            label = status if not error else f'{status} ({error}); previously committed batches kept'
            print(f'{alias}: {label}; {summary(totals)}', flush=True)
            all_counts.update(totals)
    print(f'Total: {summary(all_counts)}', flush=True)
    if failed:
        print('Incomplete branches: ' + ', '.join(failed), flush=True)
    print(f'CSV report saved: {report_path}', flush=True)
    return int(bool(failed))


def main():
    argv = sys.argv[1:]
    if argv in (['--central-worker'], ['--branch-worker']):
        worker(argv[0])
        return 0
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--branches', nargs='+', help='Only these enabled aliases from serv-prod.csv.')
    parser.add_argument('--batch-size', type=int, default=60, help='Maximum headers per batch (1–100).')
    parser.add_argument('--since', type=parse_since, default=SINCE, metavar='"YYYY-MM-DD HH:MM:SS"',
                        help=f'Process records strictly after this UTC timestamp (default: {SINCE}).')
    args = parser.parse_args(argv)
    verify(os.geteuid() == 0 and socket.gethostname().split('.')[0] == CENTRAL_HOST,
           'Run as root on vps-erp19 only.')
    configured = branch_aliases()
    aliases = args.branches or configured
    verify(len(set(aliases)) == len(aliases) and set(aliases) <= set(configured),
           'Supply distinct, enabled aliases from serv-prod.csv.')
    verify(0 < args.batch_size <= MAX_HEADERS, 'Batch size must be between 1 and 100.')
    source = Path(__file__).resolve().read_text(encoding='utf-8')
    service = ('runuser', '-u', 'odoo19', '--', PYTHON, '-u')
    branch_command = shlex.join((*service, '-c', source, '--branch-worker'))
    with open('/run/lock/abdin-branch-reporting-backfill.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackfillError('Another Central reporting backfill is running.') from None
        with launch([*service, str(Path(__file__).resolve()), '--central-worker']) as local:
            return process_branches(local, aliases, branch_command, args.since, args.batch_size)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except BackfillError as exc:
        sys.exit(str(exc))
