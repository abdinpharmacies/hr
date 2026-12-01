"""Capture and reconcile the legacy purchase/inventory dataset before registry upgrade."""

import argparse
import configparser
import csv
from decimal import Decimal
from psycopg2 import sql
import gzip
import hashlib
import json
import os
import sys
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4, uuid5

import psycopg2


# Explicit columns keep the evidence scoped to business quantities and document links.
EXPORTS = {
    "products": """SELECT id, code, unit_l_id, unit_m_id, unit_s_id, u_s_num,
        uom_category_id, uom_id, uom_pur_id, default_cost, default_price FROM ab_product ORDER BY id""",
    "legacy_units": "SELECT id, type_id, unit_size, unit_no FROM ab_uom ORDER BY id",
    "unit_types": "SELECT id, name FROM ab_uom_type ORDER BY id",
    "target_units": """SELECT id, category_id, name, factor, rounding, uom_type, active
        FROM ab_product_uom ORDER BY id""",
    "sources": """SELECT id, product_id, uom_id, qty, bonus, purchase_price, price,
        extra_discount_percentage, exp_date FROM ab_product_source ORDER BY id""",
    "source_taxes": "SELECT source_id, tax_id FROM ab_product_source_tax_rel ORDER BY 1,2",
    "taxes": "SELECT id, percentage, apply_on_total FROM ab_taxes ORDER BY id",
    "invoices": """SELECT id, store_id, supplier_id, doc_date, status, net_invoice, net_tax,
        total_extra_discount, je_header_id, is_closed FROM ab_purchase_header ORDER BY id""",
    "invoice_lines": """SELECT id, header_id, source_id, disc_tax_no_effect_value
        FROM ab_purchase_line ORDER BY id""",
    "notices": """SELECT id, purchase_header_id, notice_type, status, supplier_id, je_header_id
        FROM ab_purchase_notice_header ORDER BY id""",
    "notice_lines": "SELECT id, header_id, source_id, qty, bonus FROM ab_purchase_notice_line ORDER BY id",
    "opening_headers": "SELECT id, store_id, status FROM ab_purchase_ob_header ORDER BY id",
    "opening_lines": "SELECT id, header_id, source_id FROM ab_purchase_ob_line ORDER BY id",
    "movement_headers": """SELECT id,store_id,header_ref,model_ref,res_id FROM ab_inventory_header ORDER BY id""",
    "journal_headers": """SELECT id,account_id,costcenter_id,store_id,is_posted,active,res_header_ref,res_header_id
        FROM ab_accounting_je_header ORDER BY id""",
    "claim_distribution": """SELECT id,claim_id,account_id,payment_type_id,value,active
        FROM ab_purchase_claim_dist_line ORDER BY id""",
    "supplier_costcenters": "SELECT id,costcenter_id,active FROM ab_supplier ORDER BY id",
    "posted_balances": """SELECT l.costcenter_id,l.account_id,-sum(l.net_val) AS creditor_balance
        FROM ab_accounting_je_line l JOIN ab_accounting_je_header h ON h.id=l.header_id
        WHERE h.is_posted AND l.active GROUP BY 1,2 ORDER BY 1,2""",
    "movements": """SELECT id, store_id, source_id, model_ref, res_id, header_ref, header_id,
        qty, status, create_date, write_date FROM ab_inventory ORDER BY id""",
    "stock": """SELECT i.store_id, s.product_id, i.source_id,
        sum(CASE WHEN i.status='saved' THEN i.qty ELSE 0 END) AS posted,
        least(sum(CASE WHEN i.status='pending_main' THEN i.qty ELSE 0 END),sum(i.qty)) AS returnable
        FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id GROUP BY 1,2,3 ORDER BY 1,2,3""",
    "claims": "SELECT id, je_header_id, claim_value, active, is_closed FROM ab_purchase_claim ORDER BY id",
    "claim_lines": """SELECT id, claim_id, claim_supplier_id, actual_supplier_id, account_id,
        debit_val, credit_val FROM ab_purchase_claim_line ORDER BY id""",
    "journal_lines": """SELECT id, header_id, store_id, vendor_id, account_id, costcenter_id,
        claim_id, debit_val, credit_val, active FROM ab_accounting_je_line ORDER BY id""",
}

# Candidate dimensions, independent of any decision to receive a historical invoice.
# A strip as the new reference can represent several old capsules. Preserve both
# denominators so the reviewer can distinguish this from a wrong package size.
UNIT_REVIEW = """
    WITH used AS (
        SELECT product_id,uom_id,count(*) AS sources
        FROM ab_product_source GROUP BY product_id,uom_id
    )
    SELECT p.id AS product_id, used.uom_id AS historical_unit_id, used.sources,
        t.name AS historical_unit_type, old.unit_size,old.unit_no AS historical_units_per_box,
        small.unit_no AS old_small_per_box, box.id AS default_target_id,
        box.name AS default_target_name,box.factor AS default_target_factor,
        ref.name AS reference_name, ref.id AS reference_id,
        target.id AS candidate_unit_id,target.name AS candidate_name,target.factor AS candidate_factor,
        target.rounding AS candidate_rounding,
        used.uom_id = ANY(ARRAY[p.unit_l_id,p.unit_m_id,p.unit_s_id]) AS currently_assigned
    FROM used JOIN ab_product p ON p.id=used.product_id
    LEFT JOIN ab_uom old ON old.id=used.uom_id
    LEFT JOIN ab_uom_type t ON t.id=old.type_id
    LEFT JOIN ab_uom small ON small.id=p.unit_s_id
    LEFT JOIN ab_product_uom box ON box.id=p.uom_id AND box.category_id=p.uom_category_id
    LEFT JOIN ab_product_uom ref ON ref.category_id=p.uom_category_id AND ref.active
        AND ref.uom_type='reference' AND ref.factor=1
    LEFT JOIN ab_product_uom target ON target.category_id=p.uom_category_id AND target.active
        AND target.factor * old.unit_no = box.factor
    ORDER BY p.id,used.uom_id,ref.id,target.id
"""

EXCEPTIONS = {
    "historical_unit": """SELECT s.id AS source_id,s.product_id,s.uom_id
        FROM ab_product_source s JOIN ab_product p ON p.id=s.product_id
        WHERE NOT coalesce(s.uom_id = ANY(array_remove(ARRAY[p.unit_l_id,p.unit_m_id,p.unit_s_id],NULL)),false)
        ORDER BY s.id""",
    "large_factor_mismatch": """SELECT p.id AS product_id,s.unit_no AS legacy_small_per_large,
        u.factor AS target_large_factor FROM ab_product p LEFT JOIN ab_uom s ON s.id=p.unit_s_id
        LEFT JOIN ab_product_uom u ON u.id=p.uom_id WHERE s.unit_no IS NULL OR u.factor IS NULL
        OR u.category_id IS DISTINCT FROM p.uom_category_id OR s.unit_no<>u.factor ORDER BY p.id""",
    "missing_movement": """SELECT h.store_id,h.id AS invoice_id,l.id AS line_id,l.source_id
        FROM ab_purchase_line l JOIN ab_purchase_header h ON h.id=l.header_id
        WHERE h.status IN ('pending','saved') AND NOT EXISTS (
        SELECT 1 FROM ab_inventory i WHERE i.model_ref='ab_purchase_line' AND i.res_id=l.id)
        ORDER BY l.id""",
    "unlinked_notice": """SELECT n.id AS notice_id,l.id AS line_id,l.source_id,h.store_id
        FROM ab_purchase_notice_line l JOIN ab_purchase_notice_header n ON n.id=l.header_id
        LEFT JOIN ab_purchase_header h ON h.id=n.purchase_header_id WHERE n.status='saved'
        AND NOT EXISTS (SELECT 1 FROM ab_inventory i WHERE i.model_ref='ab_purchase_notice_line' AND i.res_id=l.id)
        ORDER BY l.id""",
    "notice_link_conflict": """SELECT i.store_id,i.id AS movement_id,i.res_id AS line_id,l.header_id
        FROM ab_inventory i LEFT JOIN ab_purchase_notice_line l ON l.id=i.res_id
        LEFT JOIN ab_purchase_notice_header n ON n.id=l.header_id LEFT JOIN ab_purchase_header h ON h.id=n.purchase_header_id
        WHERE i.model_ref='ab_purchase_notice_line' AND (n.id IS NULL OR l.source_id IS DISTINCT FROM i.source_id
        OR (h.store_id IS NOT NULL AND h.store_id IS DISTINCT FROM i.store_id)) ORDER BY i.id""",
    "unlinked_opening": """SELECT h.store_id,h.id AS opening_id,l.id AS line_id,l.source_id
        FROM ab_purchase_ob_line l JOIN ab_purchase_ob_header h ON h.id=l.header_id
        WHERE h.status='saved' AND NOT EXISTS (SELECT 1 FROM ab_inventory i WHERE i.model_ref='ab_purchase_ob_line'
        AND i.res_id=l.id AND i.source_id=l.source_id AND i.store_id=h.store_id) ORDER BY l.id""",
    "duplicate_movement": """SELECT store_id,model_ref,res_id,count(*) AS movement_count
        FROM ab_inventory WHERE res_id>0 GROUP BY 1,2,3 HAVING count(*)>1 ORDER BY 1,2,3""",
    "invoice_link_conflict": """SELECT i.store_id,i.id AS movement_id,i.res_id AS line_id,l.header_id
        FROM ab_inventory i LEFT JOIN ab_purchase_line l ON l.id=i.res_id
        LEFT JOIN ab_purchase_header h ON h.id=l.header_id WHERE i.model_ref='ab_purchase_line'
        AND (h.id IS NULL OR l.source_id IS DISTINCT FROM i.source_id OR h.store_id IS DISTINCT FROM i.store_id
        OR h.status='prepending') ORDER BY i.id""",
    "zero_movement": "SELECT store_id,source_id,id,model_ref,res_id FROM ab_inventory WHERE qty=0 ORDER BY id",
    "availability_conflict": """SELECT i.store_id,s.product_id,i.source_id,
        coalesce(sum(i.qty) FILTER (WHERE i.status='saved'),0) AS posted,
        least(coalesce(sum(i.qty) FILTER (WHERE i.status='pending_main'),0),sum(i.qty)) AS returnable,
        coalesce(sum(i.qty) FILTER (WHERE i.status='saved' OR
        (i.status IN ('pending_main','pending_store') AND i.qty<0)),0) AS central_if_left_pending
        FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id GROUP BY 1,2,3
        HAVING least(coalesce(sum(i.qty) FILTER (WHERE i.status='pending_main'),0),sum(i.qty))
            <> coalesce(sum(i.qty) FILTER (WHERE i.status='saved'),0)
        OR coalesce(sum(i.qty) FILTER (WHERE i.status IN ('pending_main','pending_store') AND i.qty<0),0)<>0
        ORDER BY 1,2,3""",
}


def connect(args):
    config = configparser.RawConfigParser()
    with open(args.config) as stream:
        config.read_file(stream)
    opts = config["options"]
    params = {k: opts["db_" + k] for k in ("host", "port", "user", "password")
              if opts.get("db_" + k) not in ("", "False", None)}
    db = psycopg2.connect(dbname=args.database, application_name="migrate19_readonly", **params)
    db.set_session(isolation_level="REPEATABLE READ", readonly=True)
    return db


def file_checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def capture(cursor, query, destination):
    # PostgreSQL streams COPY without accumulating large result sets in Python.
    with destination.open("xb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=1, mtime=0) as out:
        cursor.copy_expert(f"COPY ({query}) TO STDOUT WITH CSV HEADER", out)
    return {"rows": cursor.rowcount, "sha256": file_checksum(destination)}


def read_rows(run, dataset):
    with gzip.open(run / f"{dataset}.csv.gz", "rt", newline="") as stream:
        yield from csv.DictReader(stream)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rehearsal_plan(args, manifest, cursor):
    """For a seeded fixture only. Never interpret ambiguous historical movements as receipts."""
    evidence = json.loads(args.evidence.read_text())
    cursor.execute("SELECT value FROM ir_config_parameter WHERE key='migrate19.synthetic_fixture'")
    marker = cursor.fetchone()
    require(marker and str(UUID(marker[0])) == evidence['fixture'] == manifest.get('fixture'),
            "This write rehearsal requires the matching synthetic fixture.")
    require(args.run_id == manifest['run'], "Run ID does not match the capture.")
    for name, entry in manifest['files'].items():
        require(file_checksum(args.run / f"{name}.csv.gz") == entry['sha256'],
                f"Snapshot checksum differs for {name}.")
    def indexed(dataset):
        return {int(row['id']): row for row in read_rows(args.run, dataset)}
    products = indexed('products')
    legacy = indexed('legacy_units')
    units = indexed('target_units')
    mapping = {}
    for rule in evidence['units']:
        product, old, new = products[rule['product']], legacy[rule['legacy']], units[rule['target']]
        scale = Decimal(str(rule['small_per_reference']))
        old_small = Decimal(legacy[int(product['unit_s_id'])]['unit_no'])
        require(new['category_id'] == product['uom_category_id'] and new['active'] == 't'
                and scale.is_finite() and scale > 0 and Decimal(new['factor']) > 0
                and Decimal(new['factor']) * scale * Decimal(old['unit_no']) == old_small,
                f"Unreconciled package for product {product['id']}.")
        key = rule['product'], rule['legacy']
        require(key not in mapping, f"Duplicate unit mapping {key}.")
        mapping[key] = (rule['target'], scale)
    sources = indexed('sources')
    source_units = {}
    for source_id, source in sources.items():
        source_units[source_id] = mapping[int(source['product_id']), int(source['uom_id'])]
    invoices, lines = indexed('invoices'), indexed('invoice_lines')
    by_line = {}
    projected = {}
    movements = {}
    pending = set()
    for mid, move in indexed('movements').items():
        require(move['model_ref'] == 'ab_purchase_line',
                f"Movement {mid} needs a reviewed source-specific conversion.")
        line_id, source_id, store = int(move['res_id']), int(move['source_id']), int(move['store_id'])
        line = lines[line_id]
        header = invoices[int(line['header_id'])]
        source = sources[source_id]
        require(line_id not in by_line and line['source_id'] == str(source_id)
                and header['store_id'] == str(store), f"Conflicting movement {mid}.")
        state = evidence['movements'][str(mid)]
        new_unit, scale = source_units[source_id]
        physical = Decimal(move['qty'])
        qty = physical / scale
        require(qty > 0 and qty == qty.quantize(Decimal('.00000001'))
                and qty == (Decimal(source['qty']) + Decimal(source['bonus'])) * Decimal(units[new_unit]['factor']),
                f"Partial or unmatched line quantity {line_id}.")
        require(state in ('saved', 'pending') and
                (state == 'saved') == (move['status'] == 'saved'),
                f"Receipt evidence conflicts with movement {mid}.")
        by_line[line_id] = state
        if state == 'pending':
            pending.add(int(header['id']))
        key = (store, int(source['product_id']), source_id)
        projected[key] = projected.get(key, Decimal(0)) + (physical if state == 'saved' else 0)
        movements[mid] = (qty, state, move)
    require(set(evidence['movements']) == {str(k) for k in movements}, "Unexpected movement evidence.")
    for lid, line in lines.items():
        status = invoices[int(line['header_id'])]['status']
        if status in ('saved', 'pending'):
            require(lid in by_line and (status != 'saved' or by_line[lid] == 'saved'),
                    f"Missing receipt evidence for line {lid}.")
        else:
            require(lid not in by_line, f"Draft or rejected invoice has movement on line {lid}.")
    require(pending == {hid for hid,h in invoices.items() if h['status'] == 'pending'},
            "Pending invoice list differs from receipt register.")
    expected = {}
    for row in evidence['stock']:
        key = row['store'], row['product'], row['source']
        require(key not in expected and row['reserved_small'] == 0, f"Unsupported stock evidence {key}.")
        expected[key] = Decimal(str(row['posted_small']))
    require(projected == expected, "Physical count differs by store, product, or batch.")
    return sources, source_units, movements, pending, expected


def verify_fixture(args, manifest, cur, sources, source_units, movements, pending, expected):
    differences = []
    def compare(key, wanted, actual):
        if wanted != actual:
            differences.append(dict(record=key, expected=str(wanted), actual=str(actual)))
    # Check immutable documents, prices, taxes, state and supplier journals row by row.
    sensitive = {'legacy_units', 'unit_types', 'products', 'sources', 'movements', 'stock'}
    for name, query in EXPORTS.items():
        if name in sensitive:
            continue
        # Compare CSV from PostgreSQL itself to retain numeric formatting and timestamps.
        with tempfile.TemporaryDirectory(dir=args.run) as tmp:
            output = Path(tmp)/f'{name}.csv.gz'
            if capture(cur, query, output) != manifest['files'][name]:
                with gzip.open(output, 'rt', newline='') as stream:
                    actual = list(csv.DictReader(stream))
                before = list(read_rows(args.run, name))
                for row in before:
                    if row not in actual:
                        differences.append({'dataset': name, 'missing_or_changed': row})
                for row in actual:
                    if row not in before:
                        differences.append({'dataset': name, 'new_or_changed': row})
    cur.execute("SELECT id,uom_category_id,uom_id,uom_pur_id,default_cost,default_price,code FROM ab_product ORDER BY id")
    products = {int(r['id']): r for r in read_rows(args.run,'products')}
    rows=cur.fetchall()
    compare('products', set(products), {r[0] for r in rows})
    for pid, category, unit, pur, cost, price, code in rows:
        if pid in products:
            old=products[pid]
            compare(f'product/{pid}', (old['uom_category_id'],old['uom_id'],old['uom_pur_id'],
                Decimal(old['default_cost'] or '0'),Decimal(old['default_price'] or '0'),old['code']),
                (str(category or ''),str(unit or ''),str(pur or ''),Decimal(str(cost or 0)),Decimal(str(price or 0)),code or ''))
    query = EXPORTS['sources']
    with tempfile.TemporaryDirectory(dir=args.run) as tmp:
        dest=Path(tmp)/'actual.gz'
        capture(cur,query,dest)
        with gzip.open(dest,'rt',newline='') as stream:
            actual={int(row['id']): row for row in csv.DictReader(stream)}
    compare('source IDs', set(sources), set(actual))
    for sid, row in sources.items():
        compare(f'source/{sid}', dict(row,uom_id=str(source_units[sid][0])), actual.get(sid))
    cur.execute("SELECT id,store_id,source_id,model_ref,res_id,header_ref,header_id,qty,status,saved_at,product_id FROM ab_inventory")
    actual_stock = {}
    seen = set()
    for mid, store, sid, model, rid, href, hid, qty, status, saved_at, product_id in cur:
        seen.add(mid)
        if mid not in movements or sid not in sources:
            continue
        wanted,state,old=movements[mid]
        compare(f'movement/{mid}',(old['store_id'],old['source_id'],old['model_ref'],old['res_id'],old['header_ref'],
                old['header_id'],wanted,state), (str(store),str(sid),model,str(rid),href,str(hid),Decimal(str(qty)),status))
        compare(f'movement/{mid}/posting time',
                datetime.fromisoformat(old['write_date']) if state == 'saved' else None, saved_at)
        compare(f'movement/{mid}/product', int(sources[sid]['product_id']), product_id)
        key=store,int(sources[sid]['product_id']),sid
        actual_stock[key]=actual_stock.get(key,Decimal(0))+(Decimal(str(qty))*source_units[sid][1] if status=='saved' else 0)
    compare('movement IDs',set(movements),seen)
    for key in sorted(set(actual_stock)|set(expected)):
        compare(f'stock/{key}',expected.get(key),actual_stock.get(key))
    cur.execute("SELECT id FROM ab_purchase_header WHERE branch_receipt_key IS NOT NULL")
    compare('eligible invoices',pending,{r[0] for r in cur})
    path=args.run/f'verify-{uuid4()}.json'
    path.write_text(json.dumps(differences,indent=2))
    print(json.dumps({'differences': len(differences),'report': str(path)}))
    return 2 if differences else 0


def rehearsal_command(args, manifest, cur):
    evidence_hash = file_checksum(args.evidence)
    sources, source_units, movements, pending, expected = rehearsal_plan(args, manifest, cur)
    cur.execute("SELECT to_regclass('migrate19_receipt_batch')")
    phases = {}
    if cur.fetchone()[0]:
        cur.execute("SELECT phase, run_id, evidence_hash FROM migrate19_receipt_batch ORDER BY phase")
        for phase, run_id, digest in cur.fetchall():
            require((run_id, digest) == (manifest['run'], evidence_hash), "Different run already owns this fixture.")
            phases[phase] = True

    if args.command == 'check' or (args.command == 'apply' and not phases):
        # Verify every captured table, including accounting, before changing any field type.
        with tempfile.TemporaryDirectory(dir=args.run) as tmp:
            for name, query in EXPORTS.items():
                dest = Path(tmp)/f'{name}.csv.gz'
                require(capture(cur, query, dest) == manifest['files'][name], f"Baseline drift in {name}.")
        for name, query in EXCEPTIONS.items():
            if name in ('large_factor_mismatch', 'availability_conflict'):
                continue  # validated independently in physical units above
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM ({query}) AS exceptions)")
            require(not cur.fetchone()[0], f"Resolve {name} before conversion.")

    if args.command == 'verify':
        require('post-upgrade' in phases, "Post-upgrade phase is incomplete.")
        return verify_fixture(args, manifest, cur, sources, source_units, movements, pending, expected)

    if args.command == 'check':
        print(json.dumps({'run': manifest['run'], 'sources': len(sources), 'movements': len(movements),
                          'eligible_invoices': sorted(pending), 'checked_stock_groups': len(expected)}))
        return 0
    phase = args.phase
    remaining = 0 if phase in phases else (len(sources)+len(movements) if phase=='pre-upgrade' else len(pending))
    print(json.dumps({'run':manifest['run'],'command':args.command,'phase':phase,'rows':remaining,
                      'already_applied':phase in phases,'execute':args.execute}))
    if phase in phases:
        return 0
    if phase == 'post-upgrade':
        require('pre-upgrade' in phases, "Pre-upgrade phase is incomplete.")
        cur.execute("SELECT EXISTS(SELECT FROM information_schema.columns WHERE table_name='ab_purchase_header' AND column_name='branch_receipt_key')")
        require(cur.fetchone()[0], "Upgrade the target modules before linking receipts.")
    if not args.execute:
        return 0
    if phase == 'pre-upgrade':
        cur.execute("CREATE TABLE migrate19_receipt_batch(phase text PRIMARY KEY, run_id text NOT NULL, evidence_hash text NOT NULL, rows_changed integer NOT NULL, completed_at timestamptz NOT NULL DEFAULT now())")
        cur.execute("DROP VIEW IF EXISTS ab_product_source_pending")
        cur.execute("ALTER TABLE ab_product_source DROP CONSTRAINT ab_product_source_uom_id_fkey")
        cur.executemany("UPDATE ab_product_source SET uom_id=%s WHERE id=%s AND uom_id=%s",
                        [(u[0],sid,int(sources[sid]['uom_id'])) for sid,u in source_units.items()])
        cur.execute("ALTER TABLE ab_product_source ADD CONSTRAINT ab_product_source_uom_id_fkey FOREIGN KEY(uom_id) REFERENCES ab_product_uom(id) ON DELETE RESTRICT")
        cur.execute("ALTER TABLE ab_inventory ALTER COLUMN qty TYPE numeric(24,8), ADD COLUMN saved_at timestamp")
        cur.executemany("UPDATE ab_inventory SET qty=%s,status=%s,saved_at=CASE WHEN %s='saved' THEN write_date ELSE NULL END WHERE id=%s",
                        [(qty,state,state,mid) for mid,(qty,state,_) in movements.items()])
        # The new size fields are nonstored. Keep the captured historical assignments in the snapshot.
        for field in ('unit_l_id','unit_m_id','unit_s_id'):
            cur.execute(sql.SQL('ALTER TABLE ab_product DROP CONSTRAINT {}, ALTER COLUMN {} DROP NOT NULL')
                        .format(sql.Identifier(f'ab_product_{field}_fkey'),sql.Identifier(field)))
    else:
        cur.executemany("UPDATE ab_purchase_header SET branch_receipt_key=%s WHERE id=%s AND status='pending' AND branch_receipt_key IS NULL",
                        [(str(uuid5(UUID(manifest['run']),f'invoice/{hid}')),hid) for hid in sorted(pending)])
        require(cur.rowcount==len(pending) or not pending,"Pending invoices changed before linking.")
    cur.execute("INSERT INTO migrate19_receipt_batch(phase,run_id,evidence_hash,rows_changed) VALUES (%s,%s,%s,%s)",
                (phase,manifest['run'],evidence_hash,remaining))
    return 0


def code_revision(config_path):
    config = configparser.RawConfigParser()
    config.read(config_path)
    for path in config['options'].get('addons_path', '').split(','):
        folder = Path(path.strip()).resolve()
        if (folder / 'ab_purchase' / '__manifest__.py').is_file():
            git = ['git', '-c', f'safe.directory={folder}', '-C', str(folder)]
            head = subprocess.check_output(git + ['rev-parse', 'HEAD'], text=True).strip()
            return {'addons': str(folder), 'commit': head,
                    'dirty': bool(subprocess.check_output(git + ['status', '--porcelain']))}
    return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "check", "approved-preview", "compare-backup", "apply", "verify"])
    parser.add_argument("--database")
    parser.add_argument("--config")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--backup-run", type=Path, help="Second prepare output for compare-backup")
    parser.add_argument("--phase", choices=["pre-upgrade", "post-upgrade"])
    parser.add_argument("--run-id")
    parser.add_argument("--evidence", type=Path, help="Approved synthetic fixture evidence outside Git")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approved-run", type=Path, help="Original capture containing the approved movements")
    parser.add_argument("--approved-run-id", help="Explicit run UUID from that approved capture")
    parser.add_argument("--store-code", help="Branch code for the approved movement preview")
    parser.add_argument("--branch-database", help="Branch database for read-only cache comparison")
    parser.add_argument("--branch-config", help="Branch config for read-only cache comparison")
    args = parser.parse_args()
    approval = (args.approved_run, args.approved_run_id, args.store_code)
    if args.command == 'approved-preview':
        if not all(approval) or bool(args.branch_config) != bool(args.branch_database):
            parser.error("Supply the approved capture, its run ID and a store code. Branch config and database go together.")
    elif any((*approval, args.branch_config, args.branch_database)):
        parser.error("Movement approval and branch comparison apply only to approved-preview.")
    if args.command in ('apply', 'verify') and not (args.run_id and args.evidence):
        parser.error("Explicit --run-id and --evidence are required.")
    if (args.command == 'apply') != bool(args.phase) or (args.execute and args.command != 'apply'):
        parser.error("Specify --phase for apply only. --execute requires apply.")
    if args.evidence and (args.command not in ('apply','verify','check') or not args.run_id):
        parser.error("Evidence requires check, apply or verify with a run ID.")
    os.umask(0o077)
    existing_parent = args.run.resolve()
    while not existing_parent.exists():
        existing_parent = existing_parent.parent
    tracked_root = any((folder / '.git').is_file() or (folder / '.git' / 'HEAD').is_file()
                       for folder in (existing_parent, *existing_parent.parents))
    if tracked_root or args.run.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("Store migration evidence outside the repository.")
    if args.command == "compare-backup":
        if not args.backup_run:
            parser.error("Specify the prepared backup with --backup-run.")
        manifests = []
        for folder in (args.run, args.backup_run):
            meta = json.loads((folder / "manifest.json").read_text())
            for name in EXPORTS:
                actual = file_checksum(folder / f"{name}.csv.gz")
                if actual != meta["files"][name]["sha256"]:
                    parser.error(f"Snapshot checksum failed for {folder.name}/{name}")
            manifests.append(meta)
        differences = [name for name in EXPORTS if manifests[0]["files"][name] != manifests[1]["files"][name]]
        print(json.dumps({"datasets": len(EXPORTS), "differing_datasets": differences}))
        return 2 if differences else 0
    if not args.database or not args.config:
        parser.error("Specify --database and --config for a database capture or check.")
    with connect(args) as db, db.cursor() as cur:
        if args.execute:
            db.set_session(isolation_level="SERIALIZABLE", readonly=False)
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(current_database()), 190033)")
        cur.execute("SELECT current_database(),value FROM ir_config_parameter WHERE key='database.uuid'")
        database, db_uuid = cur.fetchone()
        cur.execute("SELECT EXISTS (SELECT FROM information_schema.columns WHERE table_name='ab_accounting_je_line' AND column_name='vendor_id')")
        if not cur.fetchone()[0]:
            EXPORTS['journal_lines'] = EXPORTS['journal_lines'].replace('vendor_id,', 'NULL AS vendor_id,')
        manifest_path = args.run / "manifest.json"
        if args.command == "prepare":
            args.run.mkdir(mode=0o700, parents=True, exist_ok=False)
            manifest = {"database": database, "uuid": db_uuid, "run": str(uuid4()),
                        "timestamp": datetime.now(timezone.utc).isoformat(), "files": {}}
            cur.execute("SELECT value FROM ir_config_parameter WHERE key='migrate19.synthetic_fixture'")
            marker = cur.fetchone()
            manifest['fixture'] = marker[0] if marker else None
            manifest['legacy_code'] = code_revision(args.config)
            cur.execute("SELECT inet_server_addr()::text, current_setting('port'), (SELECT oid FROM pg_database WHERE datname=current_database())")
            manifest['server'] = list(cur.fetchone())
            for name, query in EXPORTS.items():
                manifest["files"][name] = capture(cur, query, args.run / f"{name}.csv.gz")
            manifest_path.write_text(json.dumps(manifest, indent=2))
            print(f"Captured {len(EXPORTS)} datasets in {args.run}")
            return 0
        manifest = json.loads(manifest_path.read_text())
        if (manifest["database"], manifest["uuid"]) != (database, db_uuid):
            parser.error("Snapshot database identity differs from the selected database.")
        if args.evidence:
            cur.execute("SELECT inet_server_addr()::text, current_setting('port'), (SELECT oid FROM pg_database WHERE datname=current_database())")
            if list(cur.fetchone()) != manifest.get('server'):
                parser.error("Snapshot server or database instance differs.")
            return rehearsal_command(args, manifest, cur)
        if args.command == 'approved-preview':
            from migrate19_approved_preview import approved_capture, run_preview
            approved = approved_capture(args, manifest, cur)
        for name, entry in manifest['files'].items():
            require(file_checksum(args.run / f"{name}.csv.gz") == entry['sha256'], f"Corrupt snapshot: {name}")
        report = args.run / f"check-{uuid4()}"
        report.mkdir(mode=0o700)
        # Recheck inside this transaction. New transactions since prepare must
        # invalidate the baseline even if exception counts happen to match.
        with tempfile.TemporaryDirectory(dir=report) as temp:
            for name, query in EXPORTS.items():
                dest = Path(temp) / f"{name}.csv.gz"
                result = capture(cur, query, dest)
                dest.unlink()
                if result != manifest["files"][name]:
                    parser.error(f"{name} changed since prepare. Capture a new baseline.")
        if args.command == "approved-preview":
            return run_preview(args, manifest, cur, report, approved)
        capture(cur, """WITH effects AS (
            SELECT h.id AS invoice_id,h.store_id,h.status,l.id AS line_id,
                count(i.id) AS movements,
                count(i.id) FILTER (WHERE i.status='saved') AS posted,
                bool_or(i.store_id IS DISTINCT FROM h.store_id OR i.source_id IS DISTINCT FROM l.source_id)
                    FILTER (WHERE i.id IS NOT NULL) AS conflict
            FROM ab_purchase_header h LEFT JOIN ab_purchase_line l ON l.header_id=h.id
            LEFT JOIN ab_inventory i ON i.model_ref='ab_purchase_line' AND i.res_id=l.id
            GROUP BY h.id,l.id
        ) SELECT invoice_id,store_id,status,count(line_id) AS lines,sum(movements) AS movements,
            CASE WHEN bool_or(conflict OR movements>1) THEN 'conflicting'
                 WHEN count(line_id)=0 THEN 'empty'
                 WHEN sum(movements)=0 AND status='prepending' THEN 'draft'
                 WHEN bool_or(movements=0) THEN 'missing_effect'
                 WHEN bool_and(posted=1) THEN 'fully_posted'
                 WHEN bool_or(posted=1) THEN 'partially_posted'
                 ELSE 'awaiting_receipt_evidence' END AS classification
            FROM effects GROUP BY invoice_id,store_id,status ORDER BY invoice_id""",
            report / 'invoice_effects.csv.gz')
        capture(cur, """SELECT i.store_id,s.product_id,i.source_id,
            -sum(i.qty) AS reserved_small FROM ab_inventory i
            JOIN ab_product_source s ON s.id=i.source_id
            WHERE i.status IN ('pending_store','pending_main') AND i.qty<0
            GROUP BY 1,2,3 ORDER BY 1,2,3""", report / 'pending_outgoing.csv.gz')
        capture(cur, UNIT_REVIEW, report / "unit_candidates.csv.gz")
        issues = {}
        for name, query in EXCEPTIONS.items():
            issues[name] = capture(cur, query, report / f"{name}.csv.gz")["rows"]
        (report / "summary.json").write_text(json.dumps(issues, indent=2))
        print(report, json.dumps(issues))
        return 2 if any(issues.values()) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, psycopg2.Error) as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        sys.exit(2)
