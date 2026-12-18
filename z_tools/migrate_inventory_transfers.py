"""Read the BConnect sent transfers and stage receipts on Central only."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import subprocess
from typing import NamedTuple

from migrate_inventory_central import (
    DATA_ROOT, HERE, PYTHON, MigrationError, create_once, positive_int, source_cursor,
    validate_rows, worker,
)


QUERY = '''
SELECT h.stnh_id, d.st_itm_id, d.st_itm_quantity, h.stnh_f_Sto_id, h.stnh_t_Sto_id, h.stnh_flag,
       d.st_c_id, d.st_itm_unit, ic.itm_code, d.st_itm_pharm_price, d.st_itm_sell, d.st_itm_tax
FROM Store_Trans_h AS h
JOIN Store_Trans AS d ON h.stnh_id = d.stnh_id
    AND h.stnh_f_Sto_id = d.st_from_store AND h.stnh_t_Sto_id = d.st_to_store
JOIN store AS s ON s.sto_id = h.stnh_t_Sto_id
LEFT JOIN item_catalog AS ic ON ic.itm_id = d.st_itm_id
WHERE h.stnh_flag = 's' AND s.activated = 1 AND h.stnh_t_Sto_id IN ({stores})
'''
TRANSFER_TABLES = ('Store_Trans_h', 'Store_Trans', 'store', 'item_catalog')


class TransferFact(NamedTuple):
    destination: int
    header: int
    sender: int
    product: int
    qty: str
    batch: int
    unit: int
    code: str
    cost: str
    price: str
    tax: str


def price_value(value):
    return '' if value is None else str(value).strip()


def placeholders(values):
    return ','.join('?' for _ in values)


def pending_facts(cur, stores):
    """Keep duplicate detail rows and compare canonical quantities, not query order."""
    facts = []
    for offset in range(0, len(stores), 500):
        chunk = stores[offset:offset + 500]
        cur.execute(QUERY.format(stores=placeholders(chunk)), *chunk)
        for header, product, qty, sender, destination, flag, batch, unit, code, cost, price, tax in cur:
            header, product, sender, destination = map(positive_int, (header, product, sender, destination))
            qty = Decimal(str(qty))
            if (not qty.is_finite() or not 0 < qty < 2**31 or qty != qty.quantize(Decimal('0.000001'))
                    or str(flag).strip().lower() != 's' or sender == destination):
                raise MigrationError(f'BConnect transfer {header} has an invalid quantity, state or route.')
            facts.append(TransferFact(
                destination, header, sender, product, str(qty.normalize()), positive_int(batch) if batch else 0,
                unit or 0, price_value(code), price_value(cost), price_value(price), price_value(tax),
            ))
    facts.sort()
    return facts


def price_facts(cur, facts):
    products = sorted({fact.product for fact in facts})
    stores = sorted({store for fact in facts for store in (fact.sender, fact.destination)})
    prices = defaultdict(set)
    for start in range(0, len(products), 500):
        product_ids = products[start:start + 500]
        for offset in range(0, len(stores), 500):
            store_ids = stores[offset:offset + 500]
            cur.execute(f'''
                SELECT ics.sto_id, ics.itm_id, ics.c_id, ic.itm_code, ics.pharm_price, ics.sell_price, ics.sell_tax
                FROM item_class_store AS ics JOIN item_catalog AS ic ON ic.itm_id = ics.itm_id
                WHERE ics.sto_id IN ({placeholders(store_ids)}) AND ics.itm_id IN ({placeholders(product_ids)})
            ''', *store_ids, *product_ids)
            for store, product, batch, code, cost, price, tax in cur:
                quote = tuple(map(price_value, (code, cost, price, tax)))
                prices[store, product].add(quote)
                if batch:
                    prices[store, product, batch].add(quote)
    return prices


def price_choices(fact, prices):
    exact_batch = prices.get((fact.sender, fact.product, fact.batch))
    if exact_batch:
        return exact_batch
    # Store_Trans records prices in the selected transfer unit. Only a
    # unit-1 line can supply the largest-unit price expected by the importer.
    recorded = (fact.code, fact.cost, fact.price, fact.tax)
    if fact.unit == 1 and all(recorded):
        return {recorded}
    return prices.get((fact.destination, fact.product)) or prices.get((fact.sender, fact.product)) or set()


def group_transfers(facts, prices, config):
    by_store, senders = {}, {}
    rows, problems = [], {}
    for index, fact in enumerate(facts, 1):
        dest, header, sender, product, qty = fact[:5]
        previous = senders.setdefault(header, (sender, dest))
        if previous != (sender, dest):
            raise MigrationError(f'BConnect transfer {header} has conflicting sending or receiving stores.')
        choices = price_choices(fact, prices)
        if len(choices) != 1:
            problems[index] = f'Transfer {header}: no unique BConnect price for item {product} (sending batch {fact.batch})'
            continue
        code, cost, price, tax = next(iter(choices))
        if not code:
            problems[index] = f'Transfer {header}: item {product} has no BConnect product code'
            continue
        rows.append(dict(row=str(index), sto_id=str(dest), itm_id=str(product), product_code=code,
                         purchase_price=cost, price=price, sell_tax=tax, qty_pieces=qty))
    prepared, _issues, fallback_rows = validate_rows(rows, config)
    by_row = {row['row']: row for row in prepared}
    codes = {int(row['row']): row['product_code'] for row in rows}
    for index, fact in enumerate(facts, 1):
        dest, header, sender, product, qty = fact[:5]
        docs = by_store.setdefault(dest, {})
        doc = docs.setdefault(header, dict(legacy_id=header, sender_serial=sender, rows=[]))
        if index in by_row:
            row = dict(by_row[index], product_code=codes[index])
        else:
            # An already received transfer is identified by route, legacy item
            # and quantity even when the current store price has gone away.
            row = dict(row=index, product=product, qty=qty, problem=problems.get(
                index, f'Transfer {header}: invalid BConnect price or tax for item {product}',
            ))
        doc['rows'].append(row)
    return {dest: list(docs.values()) for dest, docs in by_store.items()}, len(fallback_rows)


def central_shell(action, groups):
    payload = json.dumps({'action': action, 'groups': groups})
    script = ('import json, sys\n'
              f'sys.path.insert(0, {str(HERE)!r})\n'
              'from migrate_inventory_transfer_shell import run_shell\n'
              f'run_shell(env, json.loads({payload!r}))\n')
    command = [
        'sudo', '-n', '-u', 'odoo19', '--', PYTHON, '-B', '/opt/odoo19/server/odoo-bin', 'shell',
        '-c', '/opt/odoo19/odoo19.conf', '-d', 'erp19', '--no-http',
        '--workers=0', '--max-cron-threads=0', '--http-port=5069', '--gevent-port=5072', '--logfile=/dev/null',
    ]
    try:
        result = subprocess.run(command, input=script, text=True, capture_output=True, check=False, timeout=900)
    except subprocess.TimeoutExpired:
        raise MigrationError('Central Odoo shell timed out. Check the same transfer references before retrying.') from None
    try:
        response = json.loads(result.stdout)
    except ValueError:
        raise MigrationError(f'Central Odoo shell returned no valid result (exit {result.returncode}).') from None
    if result.returncode or 'error' in response:
        raise MigrationError(f'Central Odoo shell: {response.get("error", "operation failed")}.')
    return response


def migrate_transfers(servers, config):
    trust = config.get('TRUST_BCONNECT_CERTIFICATE', False)
    if trust:
        print('Warning: BConnect SQL Server certificates are not being verified.', flush=True)
    chosen_stores = set()
    requests, snapshots = [], []
    for server in servers:
        alias = server['ssh_alias']
        identity = worker(server, 'branch', {'action': 'pending_routes'})
        routes = {route['store_serial']: route for route in identity['stores']}
        if chosen_stores.intersection(routes):
            raise MigrationError('Multiple enabled Branches claim the same destination store.')
        chosen_stores.update(routes)
        with source_cursor(server, config, trust, (*TRANSFER_TABLES, 'item_class_store')) as cur:
            facts = pending_facts(cur, sorted(routes))
            prices = price_facts(cur, facts)
        groups, fallback = group_transfers(facts, prices, config)
        snapshots.append((server, sorted(routes), facts))
        print(f'{alias}: {sum(map(len, groups.values()))} sent transfers, {len(facts)} lines; '
              f'{fallback} Exempt tax fallbacks.', flush=True)
        for dest, headers in sorted(groups.items()):
            request = dict(routes[dest], replica_serial=identity['serial'], headers=headers, branch=alias)
            requests.append((server, request))
    if not requests:
        print('No pending transfers for the enabled destinations.', flush=True)
        return

    groups = [group for _server, group in requests]
    preflight = central_shell('check', groups)
    for server, group in requests:
        key = str(group['store_serial'])
        info = preflight['stores'][key]
        if not info['ready']:
            continue
        ready = set(info['ready'])
        rows = [row for header in group['headers'] if header['legacy_id'] in ready for row in header['rows']]
        branch = worker(server, 'branch', {
            'action': 'pending_catalog', 'replica_serial': group['replica_serial'], 'store_serial': group['store_serial'],
            'store_id': group['store_id'], 'store_code': group['store_code'], 'rows': rows,
        })
        if branch['contract'] != info['contract']:
            raise MigrationError(f'{group["branch"]}/{key}: Central and Branch receipt batch metadata differ.')
        group['contract'] = info['contract']
        group['ready'] = info['ready']
    for server, stores, original in snapshots:
        with source_cursor(server, config, trust, TRANSFER_TABLES) as cur:
            if pending_facts(cur, stores) != original:
                raise MigrationError(f'{server["ssh_alias"]}: BConnect pending transfers changed during preflight. '
                                     'No transfers were written; retry from a fresh extract.')

    result = central_shell('apply', groups) if any(group.get('ready') for group in groups) else preflight
    audit = json.dumps(result, sort_keys=True, indent=2).encode() + b'\n'
    path = DATA_ROOT / f'pending-transfer-{sha256(audit).hexdigest()[:20]}.json'
    if not path.exists():
        create_once(path, audit)
    elif path.is_symlink() or path.read_bytes() != audit:
        raise MigrationError('Transfer audit reference exists with different contents; inspect Central before retrying.')
    print(f'Central: {result["created"]} staged, {result["existing"]} already imported. Audit: {path}', flush=True)
