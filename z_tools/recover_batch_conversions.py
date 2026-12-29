#!/usr/bin/env python3
r"""Diagnose legacy purchase conversions on Central. Run as the DB owner using libpq.
Default: read-only preview. Reports and backups contain private business data.

    python recover_batch_conversions.py erp19 --report /private/review.csv.gz [--product 77619]
    python recover_batch_conversions.py DB --apply /private/review.csv.gz \
        --approve-sha256 DIGEST --backup /private/before.dump --audit /private/results.csv

Apply only during an approved offline maintenance window with all writers paused.
Each invocation takes a fresh pg_dump. To resume, reuse the reviewed report and
digest with new backup/audit paths. Already repaired batches are never updated.
No ORM writes: changing a posted unit through the ORM can repost quantities.
"""
import argparse
import csv
import gzip
import hashlib
import os
import shutil
import subprocess
import tempfile
from collections import Counter, defaultdict, namedtuple
from contextlib import closing, ExitStack
from datetime import datetime
from itertools import groupby, islice
from math import isfinite
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values


CUTOFF = datetime(2026, 11, 28)  # legacy import boundary in fix_uom_script.sh
CHUNK = 10_000
PRIORITIES = ('saved', 'pending', 'historical')
COLUMNS = """batch product priority classification reason old_uom old_purchase_uom
old_box old_factor old_pieces old_medium old_label proposed_uom proposed_purchase_uom
box_factor unit_factor physical_per_box medium_per_box unit_label category legacy_units_per_box
purchase_line invoice movement store status quantity bonus posted_pieces evidence""".split()

# Source and invoice details are repeated only for batches with several linked rows.
Row = namedtuple('Row', """id product old purchase box factor pieces medium label
category_snapshot sales_snapshot history created modified price cost qty bonus source_model
line invoice serial line_date header_serial header_status header_store active header_modified
move model ref product_ref store status posted header_ref move_modified branch""")
QUERY = """
SELECT s.id, s.product_id, s.uom_id, s.purchase_uom_id, s.basis_box_factor,
       s.basis_unit_factor, s.basis_physical_per_box, s.basis_medium_per_box, s.recorded_unit_name,
       s.uom_category_id, s.uom_sales_id, s.revision_history IS NOT NULL,
       s.create_date, s.write_date, s.price, s.purchase_price, s.qty, s.bonus, s.source_model,
       l.id, l.header_id, l.eplus_serial, l.create_date, h.eplus_serial, h.status,
       h.store_id, h.active, h.write_date,
       i.id, i.model_ref, i.res_id, i.product_id, i.store_id, i.status, i.qty, i.header_ref,
       i.write_date, i.db_serial
FROM ab_product_source s
LEFT JOIN ab_purchase_line l ON l.source_id=s.id
LEFT JOIN ab_purchase_header h ON h.id=l.header_id
LEFT JOIN ab_inventory i ON i.source_id=s.id
WHERE {where}
ORDER BY s.id
"""
MISSING = """(COALESCE(s.basis_box_factor,0) NOT BETWEEN 0.000000000001 AND 1e12
           OR COALESCE(s.basis_unit_factor,0) NOT BETWEEN 0.000000000001 AND 1e12
           OR COALESCE(s.basis_physical_per_box,0) NOT BETWEEN 0.000000000001 AND 1e12)"""


def require(test, message):
    if not test:
        raise ValueError(message)


def identity(cur):
    cur.execute("""SELECT current_database(), value FROM ir_config_parameter
                   WHERE key='database.uuid'""")
    name, uuid = cur.fetchone()
    require(uuid, 'Missing database UUID')
    return name, uuid


def catalog(cur):
    cur.execute("""SELECT p.id,p.uom_category_id,p.unit_l_id,p.unit_m_id,p.unit_s_id
                   FROM ab_product p""")
    products = {p: (category, large, middle, small) for p, category, large, middle, small in cur}
    cur.execute("""SELECT u.id,u.unit_size,u.unit_no,t.name
                   FROM ab_uom u JOIN ab_uom_type t ON t.id=u.type_id""")
    legacy = {key: (size, number, name) for key, size, number, name in cur}
    units = defaultdict(list)
    cur.execute("""SELECT u.category_id,u.id,u.name,u.factor FROM ab_product_uom u
                   JOIN ab_product_uom_category c ON c.id=u.category_id
                   WHERE c.active AND u.active ORDER BY u.id""")
    for cat, key, name, factor in cur:
        units[cat].append((key, name, factor))
    return products, legacy, units


def exclusions(cur):
    # An old receipt can have a notice even without another posted movement.
    cur.execute("""SELECT source_id FROM ab_purchase_notice_line
                   UNION ALL SELECT source_id FROM ab_purchase_ob_line
                   UNION ALL SELECT source_id FROM ab_inventory_correction""")
    return {key for key, in cur}


def mapping(product, old, catalogs):
    products, legacy, units = catalogs
    category, large, middle, small = products.get(product, (None,) * 4)
    keys = (large, middle, small)
    if not old or old not in legacy or not large or not small or any(
            key and key not in legacy for key in keys):
        return 'missing_evidence', 'missing legacy package'
    size, number, name = legacy[old]
    pieces = legacy[small][1]
    medium = legacy[middle][1] if middle else pieces
    if (not all(n and n > 0 for n in (number, pieces, medium)) or not name
            or legacy[large][:2] != ('large', 1) or legacy[small][0] != 'small'
            or (middle and legacy[middle][0] != 'medium') or pieces % medium
            or old != dict(large=large, medium=middle, small=small).get(size)):
        return 'conflicting', 'legacy package mismatch'
    active = units.get(category, [])
    if not active:
        return 'missing_evidence', 'no active unit category'
    if any(not f or not f.is_finite() or not 0 < f <= 10**12 for _, _, f in active):
        return 'conflicting', 'invalid unit factor'
    boxes = [f for _, label, f in active if label == 'BOX']
    if len(boxes) != 1:
        return 'ambiguous', 'no unique box'
    box = boxes[0]
    matches = [(key, f) for key, label, f in active if f * number == box
               and label.casefold() == name.casefold() and (number != 1 or label == 'BOX')]
    if len(matches) != 1:
        return 'ambiguous', 'no unique matching package and ratio'
    if middle and medium != 1 and not any(
            f * medium == box and label.casefold() == legacy[middle][2].casefold()
            for _, label, f in active):
        return 'ambiguous', 'unconfirmed middle package'
    key, factor = matches[0]
    return 'candidate', (key, key, box, factor, pieces, medium, name, category, number)


def assess(r, multiple, blocked, mapping_result):
    if r.history or any(x is not None for x in r[3:11]):
        return 'ambiguous', 'existing snapshot or revision'
    if not r.line or not r.invoice or not r.serial or not r.header_serial:
        return 'missing_evidence', 'no legacy purchase'
    if (r.serial <= 0 or r.header_serial <= 0 or not r.created or not r.line_date
            or max(r.created, r.line_date) >= CUTOFF or r.source_model):
        return 'ambiguous', 'outside legacy import boundary'
    if multiple or blocked:
        return 'ambiguous', 'additional document, movement or correction'
    if not r.move:
        return 'missing_evidence', 'no original posting'
    if (r.model != 'ab_purchase_line' or r.ref != r.line or r.product_ref != r.product
            or r.header_ref != f'P{r.invoice}' or not r.store or r.store != r.header_store
            or r.branch or r.status not in ('pending_main', 'pending_store', 'saved')):
        return 'conflicting', 'posting identity mismatch'
    if not r.active or r.header_status not in ('pending', 'saved'):
        return 'ambiguous', 'unconfirmed purchase status'
    state, detail = mapping_result
    if state != 'candidate':
        return state, detail
    if (not r.qty or not isfinite(r.qty) or r.qty <= 0 or r.bonus is None or r.bonus < 0
            or not r.posted or not isfinite(r.posted) or r.posted <= 0):
        return 'conflicting', 'invalid document or posting quantity'
    if r.qty % 1 or r.posted % 1:
        return 'ambiguous', 'fractional document or posting'
    if (int(r.qty) + r.bonus) * detail[4] != int(r.posted) * detail[8]:
        return 'conflicting', 'posting differs from legacy package'
    return 'verified', 'exact purchase and posting'


def priority(rows):
    if len(rows) == 1:
        r = rows[0]
        if r.posted and isfinite(r.posted) and r.posted > 0:
            if r.status == 'saved':
                return 'saved'
            if r.status in ('pending_main', 'pending_store'):
                return 'pending'
        return 'historical'
    balances = Counter()
    for r in {item.move: item for item in rows if item.move}.values():
        balances[r.store, r.status] += r.posted
    for status in ('saved', 'pending_store', 'pending_main'):
        if any(stage == status and isfinite(qty) and qty > 0 for (_, stage), qty in balances.items()):
            return 'saved' if status == 'saved' else 'pending'
    return 'historical'


def inspect_rows(cur, catalogs, blocked, db_id):
    cache = {}
    for _, group in groupby(cur, key=lambda row: row[0]):
        rows = [Row(*item) for item in group]
        # Show the original posting first even when a later debit cancels it.
        # Extra movements always exclude the source from automated repair.
        if len(rows) > 1:
            rows.sort(key=lambda r: (r.model != 'ab_purchase_line' or r.ref != r.line,
                                     r.move or 0, r.line or 0))
        r = rows[0]
        key = r.product, r.old
        if key not in cache:
            cache[key] = mapping(*key, catalogs)
        result = cache[key]
        state, reason = assess(r, len(rows) != 1, r.id in blocked, result)
        proposed = result[1] if result[0] == 'candidate' else (None,) * 9
        proof = ''
        if state == 'verified':
            proof = hashlib.sha256(repr((db_id, tuple(r), proposed, catalogs[0][r.product])).encode()).hexdigest()
        yield (r.id, r.product, priority(rows), state, reason, *r[2:9], *proposed,
               r.line, r.invoice, r.move, r.store, r.status, r.qty, r.bonus, r.posted, proof)


def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def preview(db, path, product):
    require(not path.exists(), 'Choose a new report path')
    db.set_session(readonly=True, isolation_level='REPEATABLE READ')
    with db, db.cursor() as cur, tempfile.TemporaryDirectory(dir=path.parent) as td:
        cur.execute('SET LOCAL cursor_tuple_fraction=1')
        cur.execute("SET LOCAL work_mem='48MB'")
        cur.execute('SET LOCAL max_parallel_workers_per_gather=0')
        db_id = identity(cur)
        catalogs = catalog(cur)
        blocked = exclusions(cur)
        counts = Counter()
        with ExitStack() as stack, db.cursor('recovery_scan') as stream:
            files = {k: stack.enter_context(gzip.open(Path(td) / k, 'wt', compresslevel=1,
                                                     encoding='utf-8', newline='')) for k in PRIORITIES}
            writers = {k: csv.writer(f) for k, f in files.items()}
            writers['saved'].writerow(COLUMNS)
            stream.itersize = CHUNK
            where = MISSING + (' AND s.product_id=%s' if product else '')
            stream.execute(QUERY.format(where=where), (product,) if product else ())
            for n, row in enumerate(inspect_rows(stream, catalogs, blocked, db_id), 1):
                writers[row[2]].writerow(row)
                counts[row[2], row[3], row[4]] += 1
                if n % 250000 == 0:
                    print('Reviewed', n, flush=True)
        # Concatenate gzip members in recovery order without holding the report in memory.
        with path.open('xb') as out:
            for k in PRIORITIES:
                with (Path(td) / k).open('rb') as src:
                    shutil.copyfileobj(src, out)
        for key, count in sorted(counts.items()):
            print(*key, count, sep=' | ')
        print('Total', sum(counts.values()), 'SHA256', digest(path))

def backup_database(db, path):
    # Use the same local socket, role and database as the checked connection.
    params = db.get_dsn_parameters()
    target = ['-h', db.info.host, '-p', params['port'],
              '-U', params['user'], '-d', params['dbname']]
    with path.open('xb') as out:
        subprocess.run(['pg_dump', '-Fc', '-Z0', '--no-publications', '--no-subscriptions',
                        *target], stdout=out, check=True)
        os.fsync(out.fileno())
    subprocess.run(['pg_restore', '--list', str(path.resolve())], stdout=subprocess.DEVNULL, check=True)


def offline(cur):
    cur.execute("""SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
                   AND backend_type='client backend' AND pid<>pg_backend_pid()""")
    require(cur.fetchone()[0] == 0, 'Stop other clients before recovery')


def apply_chunk(db, planned):
    ids = [int(row[0]) for row in planned]
    require(len(set(ids)) == len(ids), 'Duplicate batch in reviewed chunk')
    with db, db.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout='3s'")
        # Freeze all evidence, including insertion of new movements, until this chunk commits.
        cur.execute("""LOCK TABLE ab_product_source, ab_inventory, ab_purchase_line, ab_purchase_header,
                    ab_inventory_correction, ab_purchase_notice_line, ab_purchase_ob_line,
                    ab_product, ab_product_uom, ab_product_uom_category, ab_uom, ab_uom_type
                    IN SHARE ROW EXCLUSIVE MODE NOWAIT""")
        offline(cur)
        db_id = identity(cur)
        catalogs = catalog(cur)
        blocked = exclusions(cur)
        cur.execute(QUERY.format(where='s.id=ANY(%s)'), (ids,))
        current = {row[0]: row for row in inspect_rows(cur, catalogs, blocked, db_id)}
        updates, results = [], []
        for batch, reviewed in zip(ids, planned):
            actual = current.get(batch)
            if actual and ['' if x is None else str(x) for x in actual] == reviewed:
                require(actual[3] == 'verified' and actual[-1], 'Unverified input')
                updates.append((batch, *actual[12:19]))
                status = 'repaired'
            elif actual and [str(x) for x in actual[5:12]] == reviewed[12:19]:
                status = 'already_present'
            else:
                status = 'changed_or_missing'
            results.append((batch, status, reviewed[-1]))
        if updates:
            written = execute_values(cur, """
                UPDATE ab_product_source s SET
                  uom_id=v.unit, purchase_uom_id=v.purchase, basis_box_factor=v.box,
                  basis_unit_factor=v.factor, basis_physical_per_box=v.pieces,
                  basis_medium_per_box=v.medium, recorded_unit_name=v.label
                FROM (VALUES %s) AS v(id,unit,purchase,box,factor,pieces,medium,label)
                WHERE s.id=v.id AND s.purchase_uom_id IS NULL AND s.revision_history IS NULL
                  AND s.basis_box_factor IS NULL AND s.basis_unit_factor IS NULL
                  AND s.basis_physical_per_box IS NULL AND s.basis_medium_per_box IS NULL
                  AND s.recorded_unit_name IS NULL
                RETURNING s.id,s.uom_id,s.purchase_uom_id,s.basis_box_factor,s.basis_unit_factor,
                          s.basis_physical_per_box,s.basis_medium_per_box,s.recorded_unit_name
                """, updates, page_size=1000, fetch=True)
            require(sorted(written) == sorted(updates), 'Unexpected write, rolling back this chunk')
    return results


def apply(db, args):
    require(args.offline and args.backup and args.audit and args.approve_sha256,
            'Apply requires --offline, --backup, --audit and --approve-sha256')
    require(not args.audit.exists() and not args.backup.exists(), 'Use new backup and audit paths')
    # Keep the exact approved bytes private throughout the run, even if the report is replaced.
    with tempfile.TemporaryDirectory(dir=args.audit.parent) as directory:
        frozen = Path(directory) / 'review.csv.gz'
        shutil.copyfile(args.apply, frozen)
        require(digest(frozen) == args.approve_sha256, 'Wrong report digest')
        with db, db.cursor() as cur:
            offline(cur)
        backup_database(db, args.backup)
        counts = Counter()
        with gzip.open(frozen, 'rt', encoding='utf-8', newline='') as src, args.audit.open(
                'x', encoding='utf-8', newline='') as out:
            reader = csv.reader(src)
            require(next(reader) == COLUMNS, 'Unexpected report format')
            log = csv.writer(out)
            log.writerow(('batch', 'status', 'evidence'))
            # Non-verified rows and their reasons stay in the immutable input report.
            approved = (row for row in reader if row[3] == 'verified')
            while chunk := list(islice(approved, CHUNK)):
                results = apply_chunk(db, chunk)
                log.writerows(results)
                out.flush()
                os.fsync(out.fileno())
                counts.update(status for _, status, _ in results)
                print(dict(counts), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('database')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--report', type=Path, help='New gzip CSV path (read-only)')
    mode.add_argument('--apply', type=Path, help='Previously reviewed gzip CSV')
    parser.add_argument('--product', type=int, help='Limit preview to one product')
    parser.add_argument('--approve-sha256')
    parser.add_argument('--offline', action='store_true', help='Confirm all writers are stopped')
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--audit', type=Path)
    args = parser.parse_args()
    require(args.database.isidentifier(), 'Expected a simple local database name')
    require(args.product is None or 0 < args.product < 2**31, 'Invalid product ID')
    os.umask(0o077)
    with closing(psycopg2.connect(dbname=args.database, application_name='batch conversion recovery')) as db:
        if args.report:
            require(not (args.audit or args.backup or args.offline or args.approve_sha256),
                    'Do not supply write options for a preview')
            preview(db, args.report, args.product)
        else:
            require(args.product is None, 'Select the product at preview time')
            require(db.info.host.startswith('/'), 'Apply requires a local PostgreSQL socket')
            apply(db, args)


if __name__ == '__main__':
    main()
