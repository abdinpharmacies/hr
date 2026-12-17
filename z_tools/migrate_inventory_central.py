#!/usr/bin/env python3
"""Export E+ stock on Central and coordinate a guarded opening-stock cutover."""
import argparse
import ast
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import csv
from decimal import Decimal, InvalidOperation
import fcntl
from hashlib import sha256
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import socket
import stat
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
PYTHON = '/opt/odoo19/venv19/bin/python'
DATA_ROOT = Path('/opt/odoo19/inventory-migration')
SERVERS_HEADER = ('enabled', 'bconnect_branch_ip', 'ssh_alias', 'branch_odoo_db')
CSV_HEADER = ('row', 'sto_id', 'itm_id', 'product_code', 'purchase_price', 'price', 'sell_tax', 'qty_pieces')
QUERY = '''
SELECT ics.sto_id, ics.itm_id, ic.itm_code, ics.pharm_price,
       ics.sell_price, ics.sell_tax, ics.itm_qty
FROM item_class_store AS ics
JOIN item_catalog AS ic ON ic.itm_id = ics.itm_id
WHERE ics.sto_id IN (SELECT sto_id FROM store WHERE activated = 1)
  AND ics.itm_qty > 0
ORDER BY ics.sto_id, ics.itm_id, ic.itm_code,
         ics.pharm_price, ics.sell_price, ics.sell_tax, ics.itm_qty
'''
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
       '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3']
# The worker source and data travel on stdin. Nothing is installed on Branch.
BOOTSTRAP = ('import sys; stream = sys.stdin.buffer; '
             'source = stream.read(int(stream.readline())); '
             'exec(compile(source, "inventory_worker", "exec"), {"__name__": "__main__"})')


class MigrationError(Exception):
    pass


def positive_int(value):
    number = Decimal(str(value))
    if not number.is_finite() or number != number.to_integral_value() or not 0 < number < 2**31:
        raise ValueError('Expected a positive 32-bit integer')
    return int(number)


def decimal_setting(node):
    """Read the old script without evaluating or executing its code."""
    if isinstance(node, ast.Dict):
        return {decimal_setting(key): decimal_setting(value) for key, value in zip(node.keys, node.values)}
    if isinstance(node, ast.Tuple):
        return tuple(map(decimal_setting, node.elts))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'Decimal'
            and len(node.args) == 1 and not node.keywords):
        return Decimal(ast.literal_eval(node.args[0]))
    return ast.literal_eval(node)


def settings():
    path = DATA_ROOT / 'bconnect.settings.py'
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise MigrationError('BConnect settings must be a private regular file owned by the operator (mode 0600).')
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise MigrationError('Private BConnect settings are missing. See migrate_inventory_central.md.') from None
    allowed = {'MSSQL_DATABASE', 'MSSQL_USER', 'MSSQL_PASSWORD', 'MSSQL_TLS_HOSTNAME',
               'PRICE_UNIT_FIELD', 'EXPIRY_DATE', 'TAX_NAMES_BY_AMOUNT', 'TAX_NAMES_BY_PRODUCT_AND_AMOUNT',
               'TRUST_BCONNECT_CERTIFICATE'}
    config = {node.targets[0].id: decimal_setting(node.value) for node in tree.body
              if isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id in allowed}
    if config.get('MSSQL_DATABASE', '').casefold() != 'genius' or not config.get('MSSQL_USER', '').strip():
        raise MigrationError('Expected the configured legacy SQL Server account for Genius.')
    password = config.get('MSSQL_PASSWORD', '')
    if not isinstance(password, str) or not password or password.startswith(('<', 'REPLACE_', 'YOUR_')):
        raise MigrationError('BConnect password is not configured in the private settings.')
    if config.get('PRICE_UNIT_FIELD') != 'unit_l_id' or config.get('EXPIRY_DATE') is not False:
        raise MigrationError('This importer expects large-unit prices and no source expiry date.')
    if type(config.get('TRUST_BCONNECT_CERTIFICATE', False)) is not bool:
        raise MigrationError('TRUST_BCONNECT_CERTIFICATE must be True or False.')
    return config


def load_servers(path):
    result = []
    seen_aliases = set()
    with path.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != SERVERS_HEADER:
            raise MigrationError('Unexpected servers.csv header.')
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise MigrationError(f'Malformed servers.csv row {reader.line_num}.')
            row = {key: value.strip() for key, value in row.items()}
            if row['enabled'] == '0':
                continue
            alias, db = row['ssh_alias'], row['branch_odoo_db']
            if (row['enabled'] != '1' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}', alias)
                    or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,62}', db)
                    or alias in seen_aliases):
                raise MigrationError(f'Invalid or duplicate enabled servers.csv row {reader.line_num}.')
            row['bconnect_branch_ip'] = str(ipaddress.ip_address(row['bconnect_branch_ip']))
            seen_aliases.add(alias)
            result.append(row)
    return result


@contextmanager
def source_cursor(server, config, trust_certificate, tables):
    """Open the existing read-only BConnect account for explicit source tables."""
    import pyodbc

    options = {'SERVER': server['bconnect_branch_ip'], 'DATABASE': config['MSSQL_DATABASE'],
               'UID': config['MSSQL_USER'], 'PWD': config['MSSQL_PASSWORD']}
    if config.get('MSSQL_TLS_HOSTNAME') and not trust_certificate:
        options['HostnameInCertificate'] = config['MSSQL_TLS_HOSTNAME']
    dsn = ('DRIVER={ODBC Driver 18 for SQL Server};Encrypt=yes;TrustServerCertificate='
           + ('yes;' if trust_certificate else 'no;')
           + ';'.join(f'{key}={{{value.replace("}", "}}")}}}' for key, value in options.items()))
    try:
        with closing(pyodbc.connect(dsn, autocommit=True, timeout=15)) as connection, closing(connection.cursor()) as cur:
            connection.timeout = 120
            cur.execute("SELECT DB_NAME(), HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CONTROL')")
            actual_db, control = cur.fetchone()
            if actual_db.casefold() != config['MSSQL_DATABASE'].casefold():
                raise MigrationError('BConnect returned a different database than configured.')
            if control != 0:
                raise MigrationError('Could not verify that the BConnect login has no database control permission.')
            for table in tables:
                cur.execute("""SELECT HAS_PERMS_BY_NAME(?, 'OBJECT', 'INSERT'),
                                      HAS_PERMS_BY_NAME(?, 'OBJECT', 'UPDATE'),
                                      HAS_PERMS_BY_NAME(?, 'OBJECT', 'DELETE')""", table, table, table)
                if any(permission != 0 for permission in cur.fetchone()):
                    raise MigrationError(f'Could not verify read-only access to the BConnect {table} table.')
            yield cur
    except pyodbc.Error as exc:
        category = 'certificate validation' if 'certificate' in str(exc).lower() else 'connection/query'
        raise MigrationError(f'BConnect {category} failed (SQLSTATE {exc.args[0]}).') from None


def extract(server, config, trust_certificate):
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(CSV_HEADER)
    with source_cursor(server, config, trust_certificate, ('store', 'item_catalog', 'item_class_store')) as cur:
        cur.execute('SELECT sto_id FROM store WHERE activated = 1 ORDER BY sto_id')
        stores = [positive_int(row[0]) for row in cur.fetchall()]
        if not stores or len(set(stores)) != len(stores):
            raise MigrationError('Expected distinct active source stores.')
        cur.execute(QUERY)
        for index, row in enumerate(cur, 1):
            writer.writerow((index, positive_int(row[0]), positive_int(row[1]), *row[2:]))
        cur.execute('SELECT sto_id FROM store WHERE activated = 1 ORDER BY sto_id')
        if stores != [positive_int(row[0]) for row in cur.fetchall()]:
            raise MigrationError('The set of active stores changed during extraction.')
    return stores, output.getvalue().encode('utf-8')

def create_once(path, contents):
    """Publish a complete private file without replacing an existing one."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.pending-')
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())
        os.link(temp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        os.unlink(temp)


def snapshot(server, run_id, folder, config, trust_certificate):
    alias = server['ssh_alias']
    path = folder / f'{alias}.source.csv'
    manifest_path = folder / f'{alias}.source.json'
    identity = {key: value for key, value in server.items() if key != 'enabled'} | {'run': run_id}
    if os.path.lexists(path) or os.path.lexists(manifest_path):
        if not path.is_file() or not manifest_path.is_file() or path.is_symlink() or manifest_path.is_symlink():
            raise MigrationError('Incomplete snapshot; kept it untouched. Inspect it before retrying.')
        data = path.read_bytes()
        manifest = json.loads(manifest_path.read_bytes())
        stores = manifest.get('stores')
        if (manifest.get('identity') != identity or manifest.get('sha256') != sha256(data).hexdigest()
                or not isinstance(stores, list) or not stores or stores != sorted(set(map(positive_int, stores)))):
            raise MigrationError('Saved snapshot identity or checksum does not match. It was not overwritten.')
        print(f'{alias}: reused {path}', flush=True)
    else:
        stores, data = extract(server, config, trust_certificate)
        manifest = {'identity': identity, 'sha256': sha256(data).hexdigest(), 'stores': stores}
        create_once(path, data)
        create_once(manifest_path, json.dumps(manifest, sort_keys=True).encode())
        print(f'{alias}: saved {path}', flush=True)
    by_store = {store: [] for store in stores}
    reader = csv.DictReader(io.StringIO(data.decode('utf-8'), newline=''))
    if tuple(reader.fieldnames or ()) != CSV_HEADER:
        raise MigrationError('Invalid inventory CSV header.')
    for index, row in enumerate(reader, 1):
        if (None in row or any(value is None for value in row.values()) or positive_int(row['row']) != index
                or positive_int(row['sto_id']) not in by_store):
            raise MigrationError(f'Malformed snapshot row {index}.')
        by_store[int(row['sto_id'])].append(row)
    return by_store


def validate_rows(rows, config):
    issues = Counter()
    prepared, fallback = [], set()
    for row in rows:
        try:
            qty = Decimal(row['qty_pieces'])
            if not qty.is_finite() or not 0 < qty < 2**31 or qty != qty.quantize(Decimal('0.000001')):
                raise ValueError
        except (ValueError, InvalidOperation):
            qty = None
            issues['quantities not representable with six decimal places'] += 1
        try:
            raw_tax = Decimal(row['sell_tax']) if row['sell_tax'] else None
            if raw_tax is not None and not raw_tax.is_finite():
                raise InvalidOperation
            overrides = config.get('TAX_NAMES_BY_PRODUCT_AND_AMOUNT', {})
            taxes = overrides.get((row['product_code'], raw_tax), config.get('TAX_NAMES_BY_AMOUNT', {}).get(raw_tax))
            if taxes is None:
                taxes = ('Exempt',)
                fallback.add(row['row'])
            if not isinstance(taxes, tuple) or not taxes or any(not isinstance(tax, str) or not tax for tax in taxes):
                issues['invalid configured tax mappings'] += 1
                taxes = None
        except InvalidOperation:
            taxes = None
            issues['invalid tax amounts'] += 1
        prices = []
        for field in ('price', 'purchase_price'):
            try:
                value = Decimal(row[field])
                if not value.is_finite() or value < 0:
                    raise ValueError('Invalid price')
                prices.append(str(value))
            except (ValueError, InvalidOperation):
                issues['invalid prices'] += 1
        if qty and taxes and len(prices) == 2:
            prepared.append({'row': positive_int(row['row']), 'product': positive_int(row['itm_id']), 'qty': str(qty),
                             'price': prices[0], 'purchase_price': prices[1], 'taxes': sorted(set(taxes))})
    return prepared, issues, fallback


def record_selection(folder, alias, serial, skipped, fallback_rows):
    if not skipped and not fallback_rows:
        return
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    fields = ('row', 'sto_id', 'itm_id', 'product_code', 'qty_pieces', 'sell_tax')
    writer.writerow((*fields, 'action', 'reason'))
    for row, reason in skipped:
        writer.writerow((*(row[key] for key in fields), 'skip', reason))
    for row in fallback_rows:
        writer.writerow((*(row[key] for key in fields), 'tax fallback', 'Exempt (0%)'))
    data = stream.getvalue().encode('utf-8')
    path = folder / f'{alias}.{serial}.{sha256(data).hexdigest()[:16]}.selection.csv'
    if not path.exists():
        create_once(path, data)
    elif path.is_symlink() or path.read_bytes() != data:
        raise MigrationError('The selection audit file does not match; it was not overwritten.')
    print(f'{alias}/{serial}: selection audit {path}', flush=True)


def record_price_adjustments(folder, alias, serial, rows, adjustments):
    if not adjustments:
        return
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(('row', 'sto_id', 'itm_id', 'original_price', 'mapped_cost', 'adjusted_price'))
    for row in rows:
        adjustment = adjustments.get(str(row['row']))
        if adjustment:
            writer.writerow((row['row'], serial, row['product'], adjustment['original_price'],
                             adjustment['mapped_cost'], adjustment['adjusted_price']))
    data = stream.getvalue().encode('utf-8')
    path = folder / f'{alias}.{serial}.{sha256(data).hexdigest()[:16]}.price-adjustments.csv'
    if not path.exists():
        create_once(path, data)
    elif path.is_symlink() or path.read_bytes() != data:
        raise MigrationError('The saved price audit does not match; it was not overwritten.')
    print(f'{alias}/{serial}: {len(adjustments)} below-cost prices adjusted; audit {path}', flush=True)


def worker(server, role, request):
    db = 'erp19' if role == 'central' else server['branch_odoo_db']
    code = (HERE / 'migrate_inventory_worker.py').read_bytes()
    cmd = ['sudo', '-n', '-u', 'odoo19', '--', PYTHON, '-B', '-c', BOOTSTRAP]
    if role == 'branch':
        cmd = [*SSH, server['ssh_alias'], shlex.join(cmd)]
    payload = json.dumps(request | {'role': role, 'database': db}).encode()
    wire = f'{len(code)}\n'.encode() + code + payload
    try:
        result = subprocess.run(cmd, input=wire, capture_output=True, timeout=180, check=False)
    except subprocess.TimeoutExpired:
        raise MigrationError(f'{role} did not report a result. Check the same run before retrying.') from None
    if role == 'branch' and result.returncode == 255:
        diagnostic = result.stderr.decode('utf-8', errors='replace').lower()
        reasons = {
            'no route to host': 'no route to host',
            'connection timed out': 'the SSH connection timed out',
            'could not resolve hostname': 'the SSH hostname could not be resolved',
            'host key verification failed': 'SSH host-key verification failed',
            'permission denied': 'noninteractive SSH authentication failed',
        }
        reason = next((reason for fragment, reason in reasons.items() if fragment in diagnostic), 'SSH connection failed')
        raise MigrationError(f'{server["ssh_alias"]}: {reason}; no SSH safeguards were disabled.')
    try:
        response = json.loads(result.stdout)
    except (UnicodeError, ValueError):
        raise MigrationError(f'{role} worker did not return a valid result (exit {result.returncode}).') from None
    if result.returncode or 'error' in response:
        raise MigrationError(f'{role}: {response.get("error", "worker failed")}.')
    return response


def main(argv=None, *, configured_stores=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--servers', type=Path, default=HERE / 'servers.csv')
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--branch', action='append', default=[], help='Enabled SSH alias; repeat to select a wave.')
    parser.add_argument('--store', type=positive_int, action='append', default=[], help='Limit a single selected Branch to these E+ stores.')
    parser.add_argument('--extract-only', action='store_true', help='Only save or reuse source CSVs.')
    parser.add_argument('--apply', action='store_true', help='Commit a per-store transaction on each side after all preflights pass.')
    parser.add_argument('--stores-closed', action='store_true', help='Confirm stock writers are paused for the selected stores.')
    parser.add_argument('--trust-bconnect-certificate', action='store_true', help='Encrypt SQL Server traffic without authenticating its certificate.')
    args = parser.parse_args(argv)
    if socket.gethostname().split('.')[0] != 'demo-erp':
        parser.error('Run only on the confirmed Central host (demo-erp).')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,63}', args.run_id):
        parser.error('Run ID must be 1–64 letters, digits, dots or hyphens and start with a letter or digit.')
    if args.apply and (not args.branch or not args.stores_closed or args.extract_only):
        parser.error('--apply requires explicit --branch selection and --stores-closed; it cannot be combined with --extract-only.')
    if args.store and len(args.branch) != 1:
        parser.error('--store requires exactly one --branch.')
    servers = load_servers(args.servers)
    if set(args.branch) - {server['ssh_alias'] for server in servers}:
        parser.error('All selected Branch aliases must be enabled in servers.csv.')
    servers = [server for server in servers if not args.branch or server['ssh_alias'] in args.branch]
    if not servers:
        parser.error('No enabled Branches selected.')
    os.umask(0o077)
    folder = DATA_ROOT / args.run_id
    for directory in (DATA_ROOT, folder):
        directory.mkdir(mode=0o700, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_uid != os.geteuid() or directory.stat().st_mode & 0o077:
            raise MigrationError(f'Artifact directory must be private and owned by the caller: {directory}')
    config = settings()
    if args.trust_bconnect_certificate:
        print('Warning: BConnect traffic is encrypted but server certificates are not verified.', flush=True)
    selected_stores = set()
    plans = []
    blocked = False
    with (folder / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for server in servers:
            alias = server['ssh_alias']
            groups = snapshot(server, args.run_id, folder, config, args.trust_bconnect_certificate)
            if set(args.store) - groups.keys():
                raise MigrationError(f'{alias}: selected E+ store is not in the saved active-store list.')
            identity = None
            if not args.extract_only:
                identity = worker(server, 'branch', {'action': 'pending_routes' if configured_stores else 'identify'})
                if configured_stores:
                    allowed = {route['store_serial'] for route in identity['stores']}
                    groups = {serial: rows for serial, rows in groups.items() if serial in allowed}
                    if not groups:
                        raise MigrationError(f'{alias}: no BConnect active stores match the configured Branch stores.')
            for serial, rows in groups.items():
                if args.store and serial not in args.store:
                    continue
                print(f'{alias}/{serial}: {len(rows)} source rows.', flush=True)
                if args.extract_only:
                    continue
                digest = sha256(f'{alias}/{serial}'.encode()).hexdigest()[:16]
                prefix = f'eplus-seed/{args.run_id}/{digest}/'
                req = {'replica_serial': identity['serial'], 'store_serial': serial, 'prefix': prefix}
                try:
                    inspect = req | {'action': 'inspect', 'product_serials': sorted({positive_int(row['itm_id']) for row in rows})}
                    central = worker(server, 'central', inspect)
                    branch = worker(server, 'branch', inspect)
                    if (central['store'] != branch['store'] or central['store'] in selected_stores):
                        raise MigrationError('Store IDs differ between databases or multiple destinations claim the same store.')
                    selected_stores.add(central['store'])
                    shared = central['products'].keys() & branch['products'].keys()
                    mismatched = {key for key in shared if central['products'][key] != branch['products'][key]}
                    skipped, eligible = [], []
                    for row in rows:
                        if row['itm_id'] in shared:
                            eligible.append(row)
                        else:
                            missing = ', '.join(side for side, result in [('Central', central), ('Branch', branch)]
                                                if row['itm_id'] not in result['products'])
                            skipped.append((row, f'No active product match on {missing}'))
                    prepared, issues, fallback = validate_rows(eligible, config)
                    fallback_rows = [row for row in eligible if row['row'] in fallback]
                    record_selection(folder, alias, serial, skipped, fallback_rows)
                    fractional = sum(Decimal(row['qty']) != Decimal(row['qty']).to_integral_value() for row in prepared)
                    print(f'{alias}/{serial}: {len(prepared)} eligible rows ({fractional} fractional); '
                          f'{len(skipped)} skipped; {len(fallback_rows)} Exempt fallbacks.', flush=True)
                    errors = [f'{count} {reason}' for reason, count in issues.items()]
                    errors += [f'{side}: {problem}' for side, result in [('Central', central), ('Branch', branch)]
                               for problem in result['blockers']]
                    if mismatched:
                        errors.append(f'{len(mismatched)} active products have different Central and Branch IDs')
                    if not prepared:
                        errors.append('no eligible positive inventory in snapshot')
                    if fractional and (not central['fractional_reports'] or not branch['fractional_reports']):
                        message = 'inventory balance/period reports still use integer quantities'
                        if args.apply:
                            errors.append(message)
                        else:
                            print(f'{alias}/{serial}: apply blocked: {message}.', flush=True)
                    if errors:
                        raise MigrationError('; '.join(errors))
                    req |= {'store_id': central['store'], 'rows': prepared}
                    center = worker(server, 'central', req | {'action': 'check'})
                    branch = worker(server, 'branch', req | {'action': 'check', 'central_batches': center['batches']})
                    if (center['signature'] != branch['signature']
                            or center['price_adjustments'] != branch['price_adjustments']):
                        raise MigrationError('Central and Branch product IDs, units, taxes or prices differ.')
                    record_price_adjustments(folder, alias, serial, prepared, center['price_adjustments'])
                    plans.append((server, req, center['signature']))
                    print(f'{alias}/{serial}: preflight passed ({center["state"]}/{branch["state"]}).', flush=True)
                except MigrationError as exc:
                    print(f'{alias}/{serial}: blocked: {exc}', flush=True)
                    blocked = True
        if blocked:
            raise MigrationError('Preflight failed. No stock was written by this run.')
        if args.apply:
            for server, req, signature in plans:
                label = f'{server["ssh_alias"]}/{req["store_serial"]}'
                try:
                    center = worker(server, 'central', req | {'action': 'apply', 'signature': signature})
                    print(f'{label}: Central {center["state"]}; {len(center["batches"])} batches.', flush=True)
                    # Recreate the immutable handoff from committed rows, including after a lost reply.
                    handoff_path = folder / f'{server["ssh_alias"]}.{req["store_serial"]}.handoff.csv'
                    stream = io.StringIO(newline='')
                    writer = csv.writer(stream, lineterminator='\n')
                    writer.writerow(('row', 'sto_id', 'itm_id', 'qty_pieces', 'price', 'purchase_price',
                                     'tax_names', 'central_source_id', 'central_movement_id'))
                    for row in req['rows']:
                        row_key = str(row['row'])
                        price = center['price_adjustments'].get(row_key, {}).get('adjusted_price', row['price'])
                        writer.writerow((row['row'], req['store_serial'], row['product'], row['qty'], price,
                                         row['purchase_price'], json.dumps(row['taxes']),
                                         *center['batches'][row_key]))
                    handoff = stream.getvalue().encode('utf-8')
                    if handoff_path.exists():
                        if handoff_path.read_bytes() != handoff:
                            raise MigrationError('The saved handoff differs from the committed Central rows.')
                    else:
                        create_once(handoff_path, handoff)
                    branch_request = {key: value for key, value in req.items() if key != 'rows'}
                    branch = worker(server, 'branch', branch_request | {'action': 'apply', 'signature': signature,
                                                                       'handoff_csv': handoff.decode('utf-8')})
                    print(f'{label}: Branch {branch["state"]}; {len(branch["batches"])} batches, '
                          f'{sum(Decimal(row["qty"]) for row in req["rows"])} pieces.', flush=True)
                except (MigrationError, OSError) as exc:
                    raise MigrationError(f'{label}: {exc} Check the committed references and reuse run {args.run_id}; do not create a replacement run.') from None
        elif not args.extract_only:
            print('Read-only preflight complete. Review any apply blockers above. No stock was written.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (MigrationError, OSError, ValueError, TypeError, ArithmeticError, SyntaxError, ImportError) as exc:
        # Do not show raw exceptions from parsing the credential-bearing config.
        message = str(exc) if isinstance(exc, MigrationError) else type(exc).__name__
        raise SystemExit(f'Inventory migration stopped: {message}') from None
