"""Prepare and activate the store 29 native ledger on its identified development copy."""
import argparse
from configparser import RawConfigParser
import csv
from decimal import Decimal
import gzip
import json
import os
from pathlib import Path
from types import SimpleNamespace

from cryptography.fernet import Fernet, InvalidToken
from psycopg2.extras import execute_values
from migrate19_purchase_inventory import connect
from migrate19_seed_opening import identity, require, store_id, checksum


CATALOG = """
WITH cat AS (
 SELECT category_id,count(*) FILTER (WHERE uom_type='reference' AND factor=1) AS refs,
 min(id) FILTER (WHERE uom_type='reference' AND factor=1) AS ref,
 jsonb_agg(jsonb_build_array(name,factor,uom_type,rounding) ORDER BY name,factor,uom_type,rounding) AS units,
 max(factor) AS max_factor FROM ab_product_uom WHERE active GROUP BY category_id
)
SELECT p.id,p.code,p.eplus_serial,p.uom_id,cat.ref,u.factor,sm.unit_no,
       p.active AND NOT pc.is_service AND u.active AND u.category_id=p.uom_category_id
       AND u.factor=cat.max_factor AND cat.refs=1 AND sm.unit_no>0 AND lg.unit_no=1 AS valid,
       cat.units,u.name,lt.name,mt.name,md.unit_no,st.name
FROM ab_product p JOIN ab_product_card pc ON pc.id=p.product_card_id
LEFT JOIN ab_product_uom u ON u.id=p.uom_id LEFT JOIN cat ON cat.category_id=p.uom_category_id
LEFT JOIN ab_uom sm ON sm.id=p.unit_s_id LEFT JOIN ab_uom_type st ON st.id=sm.type_id
LEFT JOIN ab_uom md ON md.id=p.unit_m_id LEFT JOIN ab_uom_type mt ON mt.id=md.type_id
LEFT JOIN ab_uom lg ON lg.id=p.unit_l_id LEFT JOIN ab_uom_type lt ON lt.id=lg.type_id
ORDER BY p.id
"""


def database(config, db):
    return connect(SimpleNamespace(database=db, config=config))


def prepare(a):
    seed = json.loads((a.seed / 'manifest.json').read_text())
    snapshot = json.loads((a.capture / 'manifest.json').read_text())
    require(seed['store_code'] == '29' and seed['lines_sha256'] ==
            checksum(a.seed / 'lines.csv'), 'Invalid opening evidence.')
    with database(a.branch_config, 'abdin_pos') as db, db.cursor() as c:
        require(identity(c) == seed['branch'] and store_id(c) ==
                seed['branch_store_id'], 'Wrong branch instance.')
        sid = seed['branch_store_id']
        c.execute("SELECT coalesce(max(serial),0),count(*) FILTER(WHERE origin<>%s) FROM ab_branch_sync_operation WHERE store_id=%s AND direction='out'",
                  (seed['branch'][1], sid))
        floor, foreign = c.fetchone()
        require(not foreign, 'The branch queue contains a different origin.')
        c.execute("SELECT coalesce(max(central_revision),0),coalesce(max(central_watermark),0) FROM ab_sales_inventory WHERE store_id=%s", (sid,))
        rev, water = c.fetchone()
        require(water <= floor, 'The cache watermark exceeds the captured branch journal.')
        c.execute(CATALOG)
        branch = {}
        for row in c:
            code = row[1]
            if code:
                branch[code] = None if code in branch else row
    with database(a.config, 'new-main19') as db, db.cursor() as c:
        require(identity(c) == seed['central'] == [snapshot['database'],
                                                   snapshot['uuid'], *snapshot['server']], 'Wrong central instance.')
        c.execute(CATALOG)
        packages = []
        for row in c:
            b = branch.get(row[1])
            if row[7] and b and b[7] and row[2] and b[2] == row[2] and b[5:7] == row[5:7] and b[8:] == row[8:]:
                packages.append((row[0], row[3], row[4], str(row[5]), row[6]))
        c.execute("SELECT res_id FROM ir_model_data WHERE module='__export__' AND name='migrate19_development_opening_store_29' AND model='ab_purchase_ob_header'")
        header = c.fetchone()[0]
        c.execute("""SELECT i.id,i.source_id,s.product_id,p.code,i.qty,l.id,s.uom_id,p.unit_l_id FROM ab_inventory i
                     JOIN ab_purchase_ob_line l ON l.id=i.res_id AND l.source_id=i.source_id
                     JOIN ab_product_source s ON s.id=i.source_id JOIN ab_product p ON p.id=s.product_id
                     WHERE i.store_id=%s AND i.status='saved' AND i.model_ref='ab_purchase_ob_line'
                     AND l.header_id=%s ORDER BY i.id""", (seed['store_id'], header))
        stock = c.fetchall()
        c.execute("SELECT count(*) FROM ab_inventory WHERE store_id=%s", (seed['store_id'],))
        require(c.fetchone()[0] == len(stock) == seed['rows'], 'Additional movements or incomplete opening.')
    with (a.seed / 'lines.csv').open() as f:
        expected = {int(r['product_id']): int(r['opening_small']) for r in csv.DictReader(f)}
    units = {r[0]: r for r in packages}
    opening = []
    for mid, source, pid, code, qty, line, old, large in stock:
        require(qty == expected.pop(pid, None) and old == large, 'Opening quantity or source unit differs.')
        unit = units.get(pid)
        q = (Decimal(qty) * Decimal(unit[3]) / unit[4]).quantize(Decimal('.00000001')) if unit else None
        if unit:
            require(round(q * unit[4] / Decimal(unit[3])) == qty,
                    'Physical quantity differs after conversion.')
        opening.append((mid, source, pid, code, qty, line, unit[1] if unit else '', str(q) if unit else ''))
    require(not expected, 'Opening products missing.')
    a.run.mkdir(mode=0o700, exist_ok=False)
    for name, cols, rows in [('packages', ['product', 'large', 'reference', 'factor', 'small'], packages),
                             ('opening', ['movement', 'source', 'product', 'code', 'physical', 'line', 'unit', 'native'], opening)]:
        with gzip.open(a.run / (name + '.csv.gz'), 'xt', newline='') as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
    manifest = dict(central=seed['central'], branch=seed['branch'], store=seed['store_id'], code='29', floor=floor,
                    minimum_revision=rev + 1, header=header, seed_digest=checksum(a.seed / 'manifest.json'),
                    capture=snapshot['run'], packages=checksum(a.run / 'packages.csv.gz'), opening=checksum(a.run / 'opening.csv.gz'))
    (a.run / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(dict(verified_products=len(packages), opening=len(
        opening), held=[r[3] for r in opening if not r[-1]])))


def apply(a):
    import odoo
    from odoo import api
    from odoo.orm.registry import Registry
    m = json.loads((a.run / 'manifest.json').read_text())
    require(m['central'][0] == 'new-main19' and m['code'] == '29', 'Wrong activation scope.')
    for n in ('packages', 'opening'):
        require(checksum(a.run / (n + '.csv.gz')) == m[n], 'Changed activation evidence.')
    with gzip.open(a.run / 'packages.csv.gz', 'rt', newline='') as f:
        packs = [(m['store'], int(r['product']), int(r['large']), int(r['reference']),
                  Decimal(r['factor']), int(r['small'])) for r in csv.DictReader(f)]
    with gzip.open(a.run / 'opening.csv.gz', 'rt', newline='') as f:
        opening = list(csv.DictReader(f))
    converted = [(int(r['movement']), int(r['unit']), Decimal(r['native'])) for r in opening if r['unit']]
    odoo.tools.config.parse_config(['-c', a.config, '-d', 'new-main19', '--no-http', '--max-cron-threads=0'])
    with Registry('new-main19').cursor() as cr:
        require(identity(cr) == m['central'] and store_id(cr) == m['store'], 'Central database differs.')
        env = api.Environment(cr, odoo.SUPERUSER_ID, {})
        store = env['ab_store'].browse(m['store'])
        store.lock_for_update()
        require(not store.native_ledger_origin or store.native_ledger_origin ==
                m['branch'][1], 'Wrong store owner.')
        activated = bool(store.native_ledger_origin)
        replica = env['ab_replica_db'].search(
            [('db_serial', '=', a.replica_serial), ('active', '=', True)], limit=2)
        user = env['res.users'].search([('login', '=', a.writer)], limit=1)
        require(len(replica) == 1 and user and store in replica._sync_stores()
                and store in user._central_inventory_stores(replica), 'Wrong receiver or enrollment.')
        with database(a.branch_config, 'abdin_pos') as branch, branch.cursor() as cursor:
            require(identity(cursor) == m['branch'], 'Wrong branch instance.')
            cursor.execute(
                "SELECT value FROM ir_config_parameter WHERE key='ab_sales.central_api_key'")
            credential = cursor.fetchone()
            require(credential and credential[0] and credential[0].startswith('fernet:'),
                    'The Branch sales API credential must be encrypted.')
            branch_options = RawConfigParser()
            require(branch_options.read(a.branch_config), 'Cannot read the Branch server configuration.')
            try:
                cipher = Fernet(branch_options.get('options', 'decryption_key', fallback='').encode())
                key = cipher.decrypt(credential[0][len('fernet:'):].encode()).decode()
            except (ValueError, InvalidToken):
                require(False, 'Cannot decrypt the Branch sales API credential.')
            require(env['res.users.apikeys']._check_credentials(scope='rpc', key=key) == user.id,
                    'The receipt login must match the API credential configured on the branch.')
            if not activated:
                cursor.execute(
                    "SELECT coalesce(max(serial),0) FROM ab_branch_sync_operation WHERE store_id=%s AND direction='out'", (store_id(cursor),))
                require(cursor.fetchone()[0] == m['floor'], 'Branch activity changed after prepare.')
        require(not replica.central_purchase_user_id or replica.central_purchase_user_id ==
                user, 'Receipt credential already assigned.')
        if not activated:
            cr.execute("""SELECT i.id,i.source_id,s.product_id,i.qty,i.res_id FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
                          WHERE i.store_id=%s ORDER BY i.id""", (store.id,))
            require(cr.fetchall() == [tuple(int(r[k]) for k in (
                'movement', 'source', 'product', 'physical', 'line')) for r in opening], 'Stock changed after prepare.')
            require(not env['ab_store_native_package'].search_count(
                [('store_id', '=', store.id)]), 'Unowned store package mapping.')
            if not (a.execute or a.rehearse):
                print(json.dumps(dict(would_convert=len(converted), held=len(opening) - len(converted))))
                cr.rollback()
                return
            # The store row lock and this single transaction cover package mapping,
            # opening, backend and enrollment.
            execute_values(
                cr._obj, "INSERT INTO ab_store_native_package(store_id,product_id,large_unit_id,reference_id,large_factor,small_per_box) VALUES %s", packs, page_size=2000)
            execute_values(
                cr._obj, "UPDATE ab_inventory i SET native_source_unit_id=v.unit,native_reference_qty=v.qty FROM (VALUES %s) v(id,unit,qty) WHERE i.id=v.id", converted, page_size=1000)
            env['ab_store_native_ledger'].create(
                {'store_id': store.id, 'origin': m['branch'][1], 'start_serial': m['floor']})
            store.invalidate_recordset(['native_ledger_origin', 'native_ledger_start_serial'])
            replica.write({'central_purchase_user_id': user.id})
            Backend = env['ab_sales_backend']
            backend = Backend.search([('store_id', '=', store.id)])
            if not backend:
                Backend.create({'store_id': store.id, 'backend': 'native'})
            elif backend.backend != 'native':
                backend.write({'backend': 'native'})
        lock = env['ab_stock_integration_lock'].search([('store_id', '=', store.id)])
        require(len(lock) == 1, 'Missing synchronization lock.')
        lock.flush_recordset(['revision'])
        repair_revision = lock.revision < m['minimum_revision']
        if repair_revision and (a.execute or a.rehearse):
            cr.execute('UPDATE ab_stock_integration_lock SET revision=%s WHERE store_id=%s',
                       (m['minimum_revision'], store.id))
            lock.invalidate_recordset(['revision'])
        require(lock.revision >= m['minimum_revision'],
                'Snapshot revision does not supersede the branch cache.')
        cr.execute("SELECT id,native_source_unit_id,native_reference_qty FROM ab_inventory WHERE store_id=%s AND id=ANY(%s) AND native_source_unit_id IS NOT NULL ORDER BY id",
                   (store.id, [int(r['movement']) for r in opening]))
        actual = cr.fetchall()
        require(len(actual) == len(converted), f'Expected {
                len(converted)} native opening rows, observed {len(actual)}.')
        for (mid, unit, qty), expected in zip(actual, converted):
            require((mid, unit, Decimal(str(qty))) == expected,
                    f'Native opening differs at {mid}: {(unit, qty)} vs {expected[1:]}.')
        require(replica.central_purchase_user_id.id == user.id, 'Receipt user differs.')
        require(env['ab_sales_backend']._is_native(store.id) and env['ab_store_native_package'].search_count(
            [('store_id', '=', store.id)]) == len(packs), 'Missing verified packages or backend.')
        result = dict(store=store.code, converted=len(converted), held=len(opening) - len(converted),
                      changed=len(converted) if a.execute and not activated else 0, rolled_back=a.rehearse)
        if a.execute and (not activated or repair_revision):
            cr.commit()
        else:
            cr.rollback()
        print(json.dumps(result))


def verify(a):
    """Compare the seeded opening, the posted ledger and the branch's sellable batches."""
    from datetime import date

    m = json.loads((a.run / 'manifest.json').read_text())
    seed = json.loads((a.seed / 'manifest.json').read_text())
    require(checksum(a.seed / 'manifest.json') == m['seed_digest'] and
            checksum(a.seed / 'lines.csv') == seed['lines_sha256'], 'Opening evidence changed.')
    for name in ('packages', 'opening'):
        require(checksum(a.run / (name + '.csv.gz')) == m[name], 'Activation evidence changed.')
    with gzip.open(a.run / 'opening.csv.gz', 'rt') as stream:
        opening = {int(row['movement']): row for row in csv.DictReader(stream)}
    with gzip.open(a.run / 'packages.csv.gz', 'rt') as stream:
        packages = {int(row['product']): row for row in csv.DictReader(stream)}
    with (a.seed / 'lines.csv').open() as stream:
        master = {int(row['product_id']): row for row in csv.DictReader(stream)}
    differences = []

    def compare(key, expected, actual):
        if expected != actual:
            differences.append(dict(key=key, expected=expected, actual=actual))

    balances = {}
    opening_prices = {}
    with database(a.config, 'new-main19') as db, db.cursor() as c:
        require(identity(c) == m['central'] and store_id(c) == m['store'], 'Wrong central instance.')
        c.execute("""SELECT i.id,i.source_id,s.product_id,i.res_id,i.qty,i.native_source_unit_id,
                            i.native_reference_qty,i.status,p.code,s.exp_date,s.price,s.purchase_price
                     FROM ab_inventory i JOIN ab_product_source s ON i.source_id=s.id
                     JOIN ab_product p ON p.id=s.product_id WHERE i.store_id=%s AND i.id=ANY(%s)""",
                  (m['store'], list(opening)))
        seen = set()
        for move, source, pid, line, physical, unit, native, status, code, expiry, price, cost in c:
            row = opening[move]
            seen.add(move)
            expected = [int(row[k]) for k in ('source', 'product', 'line', 'physical')]
            expected += [int(row['unit']) if row['unit'] else None,
                         Decimal(row['native'] or '0'), 'saved', row['code']]
            compare(['opening', move], expected, [source, pid, line,
                                                  physical, unit, Decimal(str(native or 0)), status, code])
            compare(['opening-price-cost', move], [Decimal(master[pid][k]) for k in ('price', 'cost')],
                    [Decimal(str(price)), Decimal(str(cost))])
            if unit:
                package = packages[pid]
                factor = Decimal(package['factor'])
                compare(['smallest-unit', move], physical,
                        round(Decimal(str(native)) * int(package['small']) / factor))
                opening_prices[(code, source)] = [Decimal(str(n)) / factor for n in (price, cost)]
        compare('missing opening movements', [], sorted(opening.keys() - seen))
        c.execute("""SELECT p.code,i.source_id,s.exp_date,p.id,SUM(i.qty),p.active,
                            bool_and(i.qty=round(i.native_reference_qty*k.small_per_box/k.large_factor))
                     FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
                     JOIN ab_product p ON p.id=s.product_id
                     LEFT JOIN ab_store_native_package k ON k.store_id=i.store_id AND k.product_id=p.id
                     WHERE i.store_id=%s AND i.status='saved' AND i.native_source_unit_id IS NOT NULL
                     GROUP BY p.code,i.source_id,s.exp_date,p.id,p.active""", (m['store'],))
        for code, source, expiry, pid, physical, active, consistent in c:
            compare(['physical quantity per movement',code,source],True,consistent)
            if physical < 0:
                differences.append(dict(key=['negative batch', code, source], physical=physical))
            if active and physical > 0 and (not expiry or expiry >= date.today()):
                package = packages[pid]
                native = Decimal(physical) * Decimal(package['factor']) / int(package['small'])
                balances[(code, source)] = [native.quantize(Decimal('.00000001')), str(expiry) if expiry else False]
        c.execute('SELECT store_id FROM ab_store_native_ledger ORDER BY store_id')
        compare('activated stores', [m['store']], [row[0] for row in c])
        c.execute(
            'SELECT count(*) FROM ab_inventory WHERE store_id<>%s AND native_source_unit_id IS NOT NULL', (m['store'],))
        compare('native movements outside store', 0, c.fetchone()[0])
    observed = {}
    with database(a.branch_config, 'abdin_pos') as db, db.cursor() as c:
        require(identity(c) == m['branch'], 'Wrong branch instance.')
        sid = store_id(c)
        c.execute("""SELECT product_code,central_batches FROM ab_sales_inventory
                     WHERE store_id=%s AND central_initialized""", (sid,))
        for code, batches in c:
            for batch in batches or []:
                key = (code, batch['source_id'])
                if key in observed:
                    differences.append(dict(key=['duplicate branch batch', *key]))
                observed[key] = [Decimal(str(batch['qty'])), batch['expiry']]
                if key in opening_prices:
                    compare(['branch-price-cost', *key],
                            [n.quantize(Decimal('.000001')) for n in opening_prices[key]],
                            [Decimal(str(batch[k])).quantize(Decimal('.000001')) for k in ('price', 'cost')])
    for key in sorted(balances.keys() | observed.keys()):
        compare(['branch batch', *key], balances.get(key), observed.get(key))
    report = dict(store=m['code'], opening=m['header'], mapped_products=len(packages),
                  native_opening=sum(bool(r['unit']) for r in opening.values()),
                  held=sorted(r['code'] for r in opening.values() if not r['unit']),
                  sellable_central_batches=len(balances), branch_batches=len(observed), differences=differences)
    result_path = a.run / 'verification.json'
    result_path.write_text(json.dumps(report, indent=2, default=str) + '\n')
    print(json.dumps(dict(store=m['code'], batches=len(balances),
                          differences=len(differences), report=str(result_path))))
    require(not differences, 'Store verification failed; see verification.json.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare', 'apply', 'verify'])
    p.add_argument('--config', required=True)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--branch-config')
    p.add_argument('--seed', type=Path)
    p.add_argument('--capture', type=Path)
    p.add_argument('--replica-serial', type=int)
    p.add_argument('--writer')
    writes = p.add_mutually_exclusive_group()
    writes.add_argument('--execute', action='store_true')
    writes.add_argument('--rehearse', action='store_true')
    a = p.parse_args()
    os.umask(0o077)
    require(not any((f / '.git').is_file() or (f / '.git/HEAD').is_file()
                    for f in (a.run.resolve(), *a.run.resolve().parents)), 'Keep evidence outside Git.')
    if a.command == 'prepare':
        require(a.seed and a.capture and a.branch_config and not a.execute and not a.rehearse,
                'Supply the opening and branch evidence.')
        prepare(a)
    elif a.command == 'verify':
        require(a.seed and a.branch_config and not a.execute and not a.rehearse,
                'Supply the opening and branch evidence.')
        verify(a)
    else:
        require(a.branch_config and a.replica_serial and a.writer,
                'Supply the receipt API account and replica serial.')
        apply(a)
