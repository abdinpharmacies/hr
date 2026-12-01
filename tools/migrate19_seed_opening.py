"""Seed store 29 on the new-main19 development copy via legacy Odoo opening documents."""

import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import os
from tempfile import NamedTemporaryFile, TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace

from migrate19_purchase_inventory import EXPORTS, capture, connect, file_checksum


STORE = "29"
CENTRAL_DB = "new-main19"
BRANCH_DB = "abdin_pos"
XML_NAME = "migrate19_development_opening_store_29"
LINE_MODEL = "ab_purchase_ob_line"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(cur):
    cur.execute("""SELECT current_database(),value,inet_server_addr()::text,current_setting('port'),
                          (SELECT oid FROM pg_database WHERE datname=current_database())
                   FROM ir_config_parameter WHERE key='database.uuid'""")
    return list(cur.fetchone())


def store_id(cur):
    cur.execute("SELECT id,eplus_serial FROM ab_store WHERE code=%s AND active", (STORE,))
    rows = cur.fetchall()
    require(len(rows) == 1 and rows[0][1] == int(STORE), "Cannot identify store 29.")
    return rows[0][0]


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(args):
    snapshot = json.loads((args.baseline / "manifest.json").read_text())
    branch = SimpleNamespace(database=BRANCH_DB, config=args.branch_config)
    central = SimpleNamespace(database=CENTRAL_DB, config=args.config)
    with connect(branch) as db, db.cursor() as cur:
        branch_id = identity(cur)
        branch_store = store_id(cur)
        cur.execute("""SELECT i.id,i.product_eplus_serial,i.product_code,i.balance::text,
                       i.central_initialized,i.central_product_uom_basis,u.name,u.factor,lt.name,sm.unit_no
                   FROM ab_sales_inventory i LEFT JOIN ab_product p ON p.id=i.product_id
                   LEFT JOIN ab_product_uom u ON u.id=p.uom_id
                   LEFT JOIN ab_uom lg ON lg.id=p.unit_l_id LEFT JOIN ab_uom_type lt ON lt.id=lg.type_id
                   LEFT JOIN ab_uom sm ON sm.id=p.unit_s_id
                   WHERE i.store_id=%s AND (i.balance<>0 OR i.balance IS NULL) ORDER BY i.id""", (branch_store,))
        cached = cur.fetchall()
        require(cached, "No branch balances available.")
    with connect(central) as db, db.cursor() as cur:
        central_id = identity(cur)
        require(central_id == [snapshot["database"], snapshot["uuid"], *snapshot["server"]]
                and snapshot["database"] == CENTRAL_DB, "Central instance differs from the approved baseline.")
        target_store = store_id(cur)
        cur.execute("""SELECT p.eplus_serial,p.id,p.code,p.unit_l_id,lg.unit_size,lg.unit_no,lt.name,
                              sm.unit_no,p.default_price,p.default_cost,card.is_service,u.name,u.factor
                       FROM ab_product p JOIN ab_product_card card ON card.id=p.product_card_id
                       LEFT JOIN ab_uom lg ON lg.id=p.unit_l_id LEFT JOIN ab_uom_type lt ON lt.id=lg.type_id
                       LEFT JOIN ab_uom sm ON sm.id=p.unit_s_id LEFT JOIN ab_product_uom u ON u.id=p.uom_id
                       WHERE p.eplus_serial=ANY(%s)""", ([r[1] for r in cached],))
        products = {}
        for serial, *values in cur:
            require(serial not in products, f"Duplicate central product serial {serial}.")
            products[serial] = values
    rows = []
    seen = set()
    for cid, serial, code, balance, initialized, native, unit, factor, branch_large, branch_small in cached:
        require(serial in products and serial not in seen, f"Unresolved or duplicate cache row {cid}.")
        seen.add(serial)
        pid, product_code, luid, size, large_factor, large_name, small, price, cost, service, cu, cf = products[
            serial]
        require((not code or code == product_code) and not service and size == 'large' and large_factor == 1
                and small and small > 0, f"Unresolved identity or unit on cache row {cid}.")
        require(branch_small in (None, small) and branch_large in (None, large_name),
                f"Branch package differs for cache row {cid}.")
        if initialized or native:
            require(initialized and native and unit == cu == large_name and factor == cf,
                    f"Central-cache sales unit needs a mapping for {cid}.")
        qty = Decimal(balance) if balance is not None else Decimal('NaN')
        require(qty.is_finite() and qty > 0, f"Invalid opening quantity on cache row {cid}.")
        require(cost is not None and price is not None and 0 <= cost <= price,
                f"Invalid master valuation for {product_code}.")
        raw = qty * small
        units = max(1, int(raw.to_integral_value(rounding=ROUND_HALF_UP)))
        seeded = Decimal(units) / small
        if units == raw:
            rounding = 'exact'
        elif seeded.quantize(Decimal('.01'), rounding=ROUND_HALF_UP) == qty:
            rounding = 'matches_at_cache_precision'
        else:
            rounding = 'synthetic_estimate'
        rows.append(dict(cache_id=cid, serial=serial, product_code=product_code, product_id=pid,
                         large_uom_id=luid, small_per_large=small, cache_large=str(qty), opening_small=units,
                         opening_large=str(seeded), rounding=rounding, price=str(price), cost=str(cost)))
    args.run.mkdir(mode=0o700, parents=False, exist_ok=False)
    with (args.run / 'lines.csv').open('x', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    manifest = dict(central=central_id, branch=branch_id, store_code=STORE, store_id=target_store,
                    branch_store_id=branch_store, source_baseline=snapshot['run'], rows=len(rows),
                    created_at=datetime.now(timezone.utc).isoformat(), test_expiry=args.test_expiry.isoformat(),
                    lines_sha256=checksum(args.run / 'lines.csv'))
    (args.run / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'rows': len(rows), 'opening': str(args.run)}))


def verify_document(env, header, rows, manifest, exempt):
    expected = {int(r['product_id']): r for r in rows}
    require(header.active and header.store_id.id == manifest['store_id'] and header.status == 'saved'
            and len(header.line_ids) == len(expected) == len(rows), "Opening document is incomplete.")
    lines = header.line_ids
    moves = env['ab_inventory'].search([('model_ref', '=', LINE_MODEL), ('res_id', 'in', lines.ids)])
    require(len(moves) == len(lines), "Opening movement count differs.")
    by_line = {m.res_id: m for m in moves}
    require(len(by_line) == len(moves), "Duplicate document line movement.")
    ledger_headers = set(moves.mapped('header_id'))
    require(len(ledger_headers) == 1, "Opening ledger header differs.")
    ledger = env['ab_inventory_header'].browse(ledger_headers.pop()).exists()
    require(ledger and ledger.store_id == header.store_id and ledger.res_id == header.id
            and ledger.model_ref == header._name and ledger.header_ref == f'O{header.id}', "Broken ledger header.")
    trace = []
    for line in lines:
        r = expected.pop(line.product_id.id, None)
        move = by_line.get(line.id)
        require(r and move and line.uom_id.id == int(r['large_uom_id']) and move.source_id == line.source_id
                and move.header_ref == ledger.header_ref and move.store_id == header.store_id and move.status == 'saved'
                and move.qty == int(r['opening_small']) and abs(line.qty - float(r['opening_large'])) < 1e-8
                and line.price == float(r['price']) and line.purchase_price == float(r['cost'])
                and line.taxes_ids == exempt and line.exp_date.isoformat() == manifest['test_expiry'],
                f"Opening line or movement differs at line {line.id}.")
        trace.append(dict(product_code=r['product_code'], cache_id=r['cache_id'], line_id=line.id,
                          source_id=line.source_id.id, movement_id=move.id, opening_small=move.qty))
    require(not expected, "Opening products missing.")
    return trace


def post(args):
    import odoo
    from odoo.orm.registry import Registry
    from odoo import api

    manifest = json.loads((args.run / 'manifest.json').read_text())
    require(manifest['central'][0] == CENTRAL_DB and manifest['store_code'] == STORE
            and manifest['lines_sha256'] == checksum(args.run / 'lines.csv'), "Seed evidence differs.")
    with (args.run / 'lines.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    require(rows and len(rows) == manifest['rows'] and len({r['product_id'] for r in rows}) == len(rows),
            "Seed product set differs.")
    digest = checksum(args.run / 'manifest.json')
    description = (f"DEVELOPMENT REHEARSAL | Store {STORE} synthetic opening | {digest}\n"
                   "One synthetic source per product. Quantities derived from the branch cache. "
                   "Batch identities and expiry are for testing.")
    odoo.tools.config.parse_config(['-c', args.config, '-d', CENTRAL_DB, '--no-http', '--max-cron-threads=0'])
    with Registry(CENTRAL_DB).cursor() as cr:
        require(identity(cr) == manifest['central'] and store_id(cr) ==
                manifest['store_id'], "Target database or store differs.")
        env = api.Environment(cr, odoo.SUPERUSER_ID, {'active_test': False, 'tracking_disable': True})
        require(env['ab_product_source']._fields['uom_id'].comodel_name ==
                'ab_uom', "This seed requires the legacy ledger.")
        store = env['ab_store'].browse(manifest['store_id'])
        store.lock_for_update()
        Header = env['ab_purchase_ob_header']
        Move = env['ab_inventory']
        exempt = env['ab_taxes'].search([('name', '=', 'Exempt'), ('percentage', '=', 0)])
        require(len(exempt) == 1, "Missing or ambiguous zero-rate opening tax.")
        ext = env['ir.model.data'].search([('module', '=', '__export__'), ('name', '=', XML_NAME)])
        created = False
        if ext:
            require(ext.model == Header._name, "Opening external ID points to a different model.")
            header = Header.browse(ext.res_id).exists()
            require(header and header.description == description,
                    "Different opening already owns this store seed.")
        else:
            require(not Header.search_count([('store_id', '=', store.id)]) and not Move.search_count([('store_id', '=', store.id)]),
                    "Store already has an opening or existing ledger activity.")
            if not args.execute:
                print(json.dumps({'would_create': len(rows), 'store': STORE}))
                cr.rollback()
                return
            products = env['ab_product'].browse([int(r['product_id']) for r in rows])
            catalog = {p.id: p for p in products.exists()}
            header = Header.create({'store_id': store.id, 'description': description})
            values = []
            for r in rows:
                p = catalog[int(r['product_id'])]
                require(p.code == r['product_code'] and p.eplus_serial == int(r['serial']) and not p.is_service
                        and p.unit_l_id.id == int(r['large_uom_id']) and p.unit_l_id.unit_size == 'large'
                        and p.unit_s_id.unit_no == int(r['small_per_large'])
                        and p.qty_to_small(float(r['opening_large']), 'large') == int(r['opening_small'])
                        and p.default_price == float(r['price']) and p.default_cost == float(r['cost']),
                        f"Product or unit changed after capture for {p.id}.")
                values.append({'header_id': header.id, 'product_id': p.id, 'uom_id': p.unit_l_id.id,
                               'qty': float(r['opening_large']), 'purchase_price': p.default_cost,
                               'price': p.default_price, 'taxes_ids': [odoo.fields.Command.set(exempt.ids)],
                               'exp_date': manifest['test_expiry'], 'source_model': LINE_MODEL})
            env[LINE_MODEL].create(values)
            header.with_context(default_store_id=store.id).btn_submit_inventory()
            moves = Move.search([('model_ref', '=', LINE_MODEL), ('res_id', 'in', header.line_ids.ids)])
            for move in moves:
                move.btn_pending_store()
                move.btn_saved_store()
            env['ir.model.data'].create({'module': '__export__', 'name': XML_NAME, 'model': Header._name,
                                         'res_id': header.id, 'noupdate': True})
            created = True
        trace = verify_document(env, header, rows, manifest, exempt)
        result = {'header': header.id, 'store': STORE, 'lines': len(
            trace), 'created_movements': len(trace) if created else 0}
        if created:
            cr.commit()
        else:
            cr.rollback()
    # Evidence may be regenerated from the saved opening after an interrupted export.
    with NamedTemporaryFile(mode='w', dir=args.run, delete=False, newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(trace[0]))
        w.writeheader()
        w.writerows(trace)
    Path(f.name).replace(args.run / 'posted-lines.csv')
    print(json.dumps(result))


def audit(args):
    seed = json.loads((args.run / 'manifest.json').read_text())
    baseline = json.loads((args.baseline / 'manifest.json').read_text())
    require(seed['source_baseline'] == baseline['run'] and seed['lines_sha256'] == checksum(args.run / 'lines.csv'),
            "The opening and baseline differ.")
    protected = {}
    with connect(SimpleNamespace(database=CENTRAL_DB, config=args.config)) as db, db.cursor() as cur:
        require(identity(cur) == seed['central'] == [baseline['database'], baseline['uuid'], *baseline['server']],
                "Audit database identity differs.")
        cur.execute("""
            SELECT h.id,h.description FROM ir_model_data d JOIN ab_purchase_ob_header h ON h.id=d.res_id
            WHERE d.module='__export__' AND d.name=%s AND d.model='ab_purchase_ob_header'
            AND h.store_id=%s AND h.status='saved' AND h.active
        """, (XML_NAME, seed['store_id']))
        header, description = cur.fetchone()
        require(checksum(args.run / 'manifest.json') in description, "Opening evidence differs.")
        cur.execute("""
            SELECT l.id,s.id,i.id,i.header_id,s.product_id,i.qty FROM ab_purchase_ob_line l
            JOIN ab_product_source s ON s.id=l.source_id
            JOIN ab_inventory i ON i.model_ref='ab_purchase_ob_line' AND i.res_id=l.id AND i.source_id=s.id
            WHERE l.header_id=%s AND i.status='saved' AND i.store_id=%s ORDER BY l.id
        """, (header, seed['store_id']))
        rows = cur.fetchall()
        ids = list(zip(*rows))
        with (args.run / 'lines.csv').open(newline='') as f:
            expected = {int(r['product_id']): int(r['opening_small']) for r in csv.DictReader(f)}
        require(len(rows) == len(expected) == seed['rows'] and dict(zip(ids[4], ids[5])) == expected
                and all(len(set(group)) == len(rows) for group in ids[:3]) and len(set(ids[3])) == 1,
                "Opening quantities, identities or movement counts differ.")
        exclusions = {
            'opening_headers': ('id', [header]), 'opening_lines': ('id', ids[0]), 'sources': ('id', ids[1]),
            'source_taxes': ('source_id', ids[1]), 'movements': ('id', ids[2]),
            'movement_headers': ('id', set(ids[3])), 'stock': ('source_id', ids[1]),
        }
        with TemporaryDirectory(dir=args.run) as tmp:
            for name, query in EXPORTS.items():
                entry = baseline['files'][name]
                require(file_checksum(args.baseline / f'{name}.csv.gz') == entry['sha256'],
                        f"Invalid baseline checksum for {name}.")
                if name in exclusions:
                    column, allowed = exclusions[name]
                    inner, order = query.rsplit('ORDER BY', 1)
                    query = cur.mogrify(f'SELECT * FROM ({inner}) original WHERE NOT ({column}=ANY(%s)) ORDER BY {order}',
                                        (list(allowed),)).decode()
                out = Path(tmp) / f'{name}.csv.gz'
                protected[name] = capture(cur, query, out) == entry
                out.unlink()
    result = dict(header=header, store=seed['store_code'], seed_lines=len(rows), matching_baseline=protected)
    (args.run / 'historical-audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
    require(all(protected.values()), "Historical differences found. Inspect historical-audit.json.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('prepare', 'post', 'audit'))
    p.add_argument('--run', required=True, type=Path)
    p.add_argument('--config', required=True)
    p.add_argument('--branch-config')
    p.add_argument('--baseline', type=Path)
    p.add_argument('--test-expiry', type=date.fromisoformat)
    p.add_argument('--execute', action='store_true')
    args = p.parse_args()
    os.umask(0o077)
    require(not any((folder / '.git').is_file() or (folder / '.git' / 'HEAD').is_file() for folder in (args.run.resolve(), *args.run.resolve().parents)),
            "Keep seed evidence outside Git.")
    if args.action == 'prepare':
        require(args.branch_config and args.baseline and args.test_expiry and not args.execute,
                "Supply the baseline, branch config and test expiry for prepare.")
        prepare(args)
    elif args.action == 'audit':
        require(args.baseline and not args.execute, 'Audit requires the pre-seed baseline.')
        audit(args)
    else:
        post(args)


if __name__ == '__main__':
    main()
