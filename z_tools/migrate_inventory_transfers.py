"""Read the BConnect sent transfers and stage receipts on Central only."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import sys
from typing import NamedTuple

from migrate_inventory_central import (
    DATA_ROOT, MigrationError, central_shell, configured_routes, create_once, positive_int, report_branch_failure,
    source_cursor, validate_rows, worker,
)


QUERY = '''
SELECT h.stnh_id, d.st_itm_id, d.st_itm_quantity, h.stnh_f_Sto_id, h.stnh_t_Sto_id, h.stnh_flag,
       d.st_c_id, d.st_itm_unit, ic.itm_code, d.st_itm_pharm_price, d.st_itm_sell, d.st_itm_tax,
       ic.itm_def_pharm_price, ic.itm_def_sell_price, ic.itm_def_tax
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
    default_cost: str = ''
    default_price: str = ''
    default_tax: str = ''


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
        for header, product, qty, sender, destination, flag, batch, unit, code, *prices in cur:
            header, product, sender, destination = map(positive_int, (header, product, sender, destination))
            qty = Decimal(str(qty))
            if (not qty.is_finite() or not 0 < qty < 2**31 or qty != qty.quantize(Decimal('0.000001'))
                    or str(flag).strip().lower() != 's' or sender == destination):
                raise MigrationError(f'BConnect transfer {header} has an invalid quantity, state or route.')
            facts.append(TransferFact(
                destination, header, sender, product, str(qty.normalize()), positive_int(batch) if batch else 0,
                unit or 0, price_value(code), *map(price_value, prices),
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


def usable_quote(quote):
    code, cost, price, tax = quote
    try:
        cost, price = Decimal(cost), Decimal(price)
    except InvalidOperation:
        return None
    if not code or not cost.is_finite() or not price.is_finite() or min(cost, price) < 0:
        return None
    try:
        tax = Decimal(tax) if tax else None
    except InvalidOperation:
        tax = None
    return code, cost, price, tax if tax is not None and tax.is_finite() else None


def price_choices(fact, prices):
    # Store_Trans records prices in the selected transfer unit. Only a
    # unit-1 line can supply the largest-unit price expected by the importer.
    recorded = ((fact.code, fact.cost, fact.price, fact.tax),) if fact.unit == 1 else ()
    default = (fact.code, fact.default_cost, fact.default_price, fact.default_tax)
    for source, candidates in (
        ('sending batch', prices.get((fact.sender, fact.product, fact.batch), ())),
        ('transfer line', recorded),
        ('destination store', prices.get((fact.destination, fact.product), ())),
        ('sending store', prices.get((fact.sender, fact.product), ())),
        ('item catalog default', (default,)),
    ):
        usable = {quote for candidate in candidates if (quote := usable_quote(candidate)) is not None}
        if usable:
            return source, usable
    return None, set()


def group_transfers(facts, prices, config):
    by_store = {}
    rows, exempt_rows, resolutions = [], [], []
    problems = {}
    for index, fact in enumerate(facts, 1):
        dest, header, sender, product, qty = fact[:5]
        source, choices = price_choices(fact, prices)
        if not choices:
            problems[index] = (
                f'Transfer {header}: no usable BConnect price or catalog default for item {product} '
                f'(sending batch {fact.batch})'
            )
            continue
        price, cost = max((price, cost) for _code, cost, price, _tax in choices)
        winners = [(code, tax) for code, quoted_cost, quoted_price, tax in choices
                   if (quoted_price, quoted_cost) == (price, cost)]
        codes = {code for code, _tax in winners}
        if len(codes) != 1:
            problems[index] = f'Transfer {header}: conflicting BConnect product codes for item {product}'
            continue
        code = codes.pop()
        taxes = {tax for _code, tax in winners}
        tax = next(iter(taxes)) if len(taxes) == 1 else None
        row = dict(row=str(index), sto_id=str(dest), itm_id=str(product), product_code=code,
                   purchase_price=str(cost), price=str(price), sell_tax='' if tax is None else str(tax),
                   qty_pieces=qty)
        (exempt_rows if tax is None else rows).append(row)
        if len(choices) > 1 or source == 'item catalog default' or tax is None:
            resolutions.append(dict(store_serial=dest, legacy_id=header, sender_serial=sender, row=index, product=product,
                                    sending_batch=fact.batch, source=source, usable_quotes=len(choices),
                                    price=str(price), purchase_price=str(cost),
                                    tax=str(tax) if tax is not None else 'Exempt'))
    prepared, _issues, fallback_rows = validate_rows(rows, config)
    # Missing, invalid or conflicting taxes use the normal 0% Exempt tax
    # rather than any operator mapping for an empty source tax.
    exempt, _issues, exempt_fallbacks = validate_rows(exempt_rows, {})
    prepared.extend(exempt)
    by_row = {row['row']: row for row in prepared}
    codes = {int(row['row']): row['product_code'] for row in rows + exempt_rows}
    for index, fact in enumerate(facts, 1):
        dest, header, sender, product, qty = fact[:5]
        docs = by_store.setdefault(dest, {})
        doc = docs.setdefault((header, sender), dict(legacy_id=header, sender_serial=sender, rows=[]))
        if index in by_row:
            row = dict(by_row[index], product_code=codes[index])
        else:
            # An already received transfer is identified by route, legacy item
            # and quantity even when the current store price has gone away.
            row = dict(row=index, product=product, qty=qty, problem=problems.get(
                index, f'Transfer {header}: invalid BConnect price or tax for item {product}',
            ))
        doc['rows'].append(row)
    groups = {dest: list(docs.values()) for dest, docs in by_store.items()}
    return groups, len(fallback_rows | exempt_fallbacks), resolutions


def check_branch_transfers(server, identity, config, trust):
    alias = server['ssh_alias']
    routes = {route['store_serial']: route for route in identity['stores']}
    stores = sorted(routes)
    with source_cursor(server, config, trust, (*TRANSFER_TABLES, 'item_class_store')) as cur:
        facts = pending_facts(cur, stores)
        prices = price_facts(cur, facts)
    by_store, fallback, resolutions = group_transfers(facts, prices, config)
    print(f'{alias}: {sum(map(len, by_store.values()))} sent transfers, {len(facts)} lines; '
          f'{fallback} Exempt tax fallbacks.', flush=True)
    groups = [dict(routes[dest], replica_serial=identity['serial'], headers=headers, branch=alias)
              for dest, headers in sorted(by_store.items())]
    if not groups:
        return [], None, []

    preflight = central_shell('check', groups, kind='transfer')
    for group in groups:
        key = str(group['store_serial'])
        info = preflight['stores'][key]
        if not info['ready']:
            continue
        ready = {tuple(route) for route in info['ready']}
        rows = [row for header in group['headers'] if (header['legacy_id'], header['sender_serial']) in ready
                for row in header['rows']]
        branch = worker(server, 'branch', {
            'action': 'pending_catalog', 'replica_serial': group['replica_serial'], 'store_serial': group['store_serial'],
            'store_id': group['store_id'], 'store_code': group['store_code'], 'rows': rows,
        })
        if branch['contract'] != info['contract']:
            raise MigrationError(f'{alias}/{key}: Central and Branch receipt batch metadata differ.')
        group['contract'] = info['contract']
        group['ready'] = info['ready']
    with source_cursor(server, config, trust, TRANSFER_TABLES) as cur:
        if pending_facts(cur, stores) != facts:
            raise MigrationError('BConnect pending transfers changed during preflight. '
                                 'No transfers were written for this Branch; retry from a fresh extract.')
    ready = {(group['store_serial'], legacy_id, sender)
             for group in groups for legacy_id, sender in group.get('ready', [])}
    resolutions = [row for row in resolutions if (row['store_serial'], row['legacy_id'], row['sender_serial']) in ready]
    if resolutions:
        print(f'{alias}: {len(resolutions)} new lines used a price or tax fallback; see the audit after staging.',
              flush=True)
    return groups, preflight, resolutions


def record_transfer_audit(result):
    audit = json.dumps(result, sort_keys=True, indent=2).encode() + b'\n'
    path = DATA_ROOT / f'pending-transfer-{sha256(audit).hexdigest()[:20]}.json'
    if not path.exists():
        create_once(path, audit)
    elif path.is_symlink() or path.read_bytes() != audit:
        raise MigrationError('Transfer audit reference exists with different contents; inspect Central before retrying.')
    return path


def migrate_transfers(servers, config):
    trust = config.get('TRUST_BCONNECT_CERTIFICATE', False)
    if trust:
        print('Warning: BConnect SQL Server certificates are not being verified.', flush=True)
    branch_errors = (MigrationError, ValueError, TypeError, KeyError, ArithmeticError)
    wave, failures = [], []
    claims = defaultdict(list)
    # Reject every claimant of an ambiguous destination before any Branch commits.
    for server in servers:
        alias = server['ssh_alias']
        try:
            identity = configured_routes(server, transfers_only=True)
            routes = [(route['store_serial'], route['store_id']) for route in identity['stores']]
        except branch_errors as exc:
            report_branch_failure(failures, alias, exc)
            continue
        for serial, store_id in routes:
            claims['serial', serial].append(alias)
            claims['store', store_id].append(alias)
        wave.append((server, identity))

    conflicting = {alias for owners in claims.values() if len(owners) > 1 for alias in owners}
    total_staged, total_existing = 0, 0
    for server, identity in wave:
        alias = server['ssh_alias']
        if alias in conflicting:
            report_branch_failure(failures, alias, MigrationError('Multiple destinations claim the same store.'))
            continue
        apply_attempted = False
        try:
            groups, result, resolutions = check_branch_transfers(server, identity, config, trust)
            if not groups:
                continue
            if any(group.get('ready') for group in groups):
                apply_attempted = True
                result = central_shell('apply', groups, kind='transfer')
            staged, existing = result['created'], result['existing']
        except branch_errors as exc:
            report_branch_failure(failures, alias, exc, apply_attempted=apply_attempted)
            continue

        total_staged += staged
        total_existing += existing
        try:
            audit = result | {'source_price_resolutions': resolutions} if resolutions else result
            path = record_transfer_audit(audit)
        except MigrationError as exc:
            failures.append(alias)
            print(f'{alias}: Central confirmed {staged} staged, {existing} already imported, but audit failed: {exc}',
                  file=sys.stderr, flush=True)
        else:
            print(f'{alias}: Central confirmed {staged} staged, {existing} already imported. Audit: {path}', flush=True)

    print(f'Central: {total_staged} transfers confirmed staged in this run, {total_existing} already imported.',
          flush=True)
    if failures:
        print(f'Pending transfers incomplete. Branches needing review: {", ".join(failures)}.',
              file=sys.stderr, flush=True)
        raise SystemExit(1)
