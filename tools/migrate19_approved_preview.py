"""Read-only reconciliation for an explicitly approved legacy movement capture."""

from argparse import Namespace
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import gzip
import json


from migrate19_purchase_inventory import EXCEPTIONS, UNIT_REVIEW, capture, connect, file_checksum


NEGATIVES = """
    WITH negative AS (
        SELECT store_id,source_id,sum(qty) AS net_small,
            coalesce(sum(qty) FILTER (WHERE qty>0),0) AS incoming_small
        FROM ab_inventory GROUP BY store_id,source_id HAVING sum(qty)<0
    )
    SELECT k.store_id,s.product_id,k.source_id,k.net_small,k.incoming_small,
        i.id AS movement_id,i.model_ref,i.res_id AS line_id,i.qty AS signed_small,
        i.header_id AS ledger_header_id,coalesce(l.header_id,nl.header_id,ol.header_id) AS document_id,
        coalesce(h.store_id,origin.store_id,oh.store_id) AS document_store_id,
        coalesce(l.source_id,nl.source_id,ol.source_id) AS document_source_id,
        n.notice_type,n.purchase_header_id,s.uom_id AS legacy_uom_id,
        old.unit_size AS legacy_size,small.unit_no AS current_small_per_box,
        medium.unit_no AS current_medium_per_box,
        CASE WHEN nl.id IS NOT NULL THEN nl.qty ELSE s.qty END AS document_qty,
        CASE WHEN nl.id IS NOT NULL THEN nl.bonus ELSE s.bonus END AS document_bonus
    FROM negative k JOIN ab_inventory i USING(store_id,source_id)
    LEFT JOIN ab_product_source s ON s.id=k.source_id
    LEFT JOIN ab_product p ON p.id=s.product_id
    LEFT JOIN ab_uom old ON old.id=s.uom_id
    LEFT JOIN ab_uom small ON small.id=p.unit_s_id
    LEFT JOIN ab_uom medium ON medium.id=p.unit_m_id
    LEFT JOIN ab_purchase_line l ON i.model_ref='ab_purchase_line' AND l.id=i.res_id
    LEFT JOIN ab_purchase_header h ON h.id=l.header_id
    LEFT JOIN ab_purchase_notice_line nl ON i.model_ref='ab_purchase_notice_line' AND nl.id=i.res_id
    LEFT JOIN ab_purchase_notice_header n ON n.id=nl.header_id
    LEFT JOIN ab_purchase_header origin ON origin.id=n.purchase_header_id
    LEFT JOIN ab_purchase_ob_line ol ON i.model_ref='ab_purchase_ob_line' AND ol.id=i.res_id
    LEFT JOIN ab_purchase_ob_header oh ON oh.id=ol.header_id
    ORDER BY k.store_id,k.source_id,i.id
"""

MISSING = """
    WITH missing AS MATERIALIZED (
        SELECT h.store_id,h.id AS invoice_id,h.doc_code,h.status AS invoice_status,
            j.is_posted AS journal_posted,l.id AS line_id,l.source_id,s.product_id,
            s.qty,s.bonus,s.uom_id
        FROM ab_purchase_line l JOIN ab_purchase_header h ON h.id=l.header_id
        LEFT JOIN ab_product_source s ON s.id=l.source_id
        LEFT JOIN ab_accounting_je_header j ON j.id=h.je_header_id
        WHERE h.status IN ('pending','saved') AND NOT EXISTS (
            SELECT FROM ab_inventory i WHERE i.model_ref='ab_purchase_line' AND i.res_id=l.id)
    ), evidence AS (
        SELECT i.source_id,i.store_id,count(*) AS movements,sum(i.qty) AS signed_small
        FROM ab_inventory i JOIN (SELECT DISTINCT source_id FROM missing) s USING (source_id)
        GROUP BY i.source_id,i.store_id
    )
    SELECT m.*,coalesce(sum(e.movements) FILTER (WHERE e.store_id=m.store_id),0) AS same_store_other_moves,
        coalesce(sum(e.movements) FILTER (WHERE e.store_id<>m.store_id),0) AS other_store_moves
    FROM missing m LEFT JOIN evidence e USING(source_id)
    GROUP BY m.store_id,m.invoice_id,m.doc_code,m.invoice_status,m.journal_posted,m.line_id,
        m.source_id,m.product_id,m.qty,m.bonus,m.uom_id
    ORDER BY m.line_id
"""


def get_store(cur, code):
    cur.execute("SELECT id,eplus_serial FROM ab_store WHERE code=%s ORDER BY id", (code,))
    rows = cur.fetchall()
    if len(rows) != 1:
        raise ValueError(f"Expected one store with code {code!r}, found {len(rows)}.")
    return rows[0]


def read_report(report, name):
    with gzip.open(report / f"{name}.csv.gz", "rt", newline="") as stream:
        yield from csv.DictReader(stream)


def branch_comparison(args, central, store, report):
    branch = Namespace(config=args.branch_config, database=args.branch_database)
    central.execute("""
        SELECT p.id,p.code,p.eplus_serial,stock.product_id IS NOT NULL
        FROM ab_product p LEFT JOIN (
            SELECT DISTINCT s.product_id FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
            WHERE i.store_id=%s
        ) stock ON stock.product_id=p.id
    """, (store[0],))
    codes, serials, products_with_moves = defaultdict(set), defaultdict(set), set()
    for pid, code, serial, has_movements in central:
        if code:
            codes[code].add(pid)
        if serial:
            serials[serial].add(pid)
        if has_movements:
            products_with_moves.add(pid)
    counts = Counter()
    cached_batches = []
    with connect(branch) as db, db.cursor() as cur:
        branch_store = get_store(cur, args.store_code)
        if not store[1] or branch_store[1] != store[1]:
            raise ValueError("Central and branch store external identifiers differ or are missing.")
        cur.execute("SELECT value FROM ir_config_parameter WHERE key='database.uuid'")
        database_uuid = cur.fetchone()[0]
        cur.execute("""
            SELECT i.id,i.product_id,i.product_code,i.product_eplus_serial,i.balance,i.last_sync_at,
                i.central_initialized,i.central_batches
            FROM ab_sales_inventory i WHERE i.store_id=%s ORDER BY i.id
        """, (branch_store[0],))
        with gzip.open(report / 'branch_product_comparison.csv.gz', 'xt', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['cache_id', 'branch_product', 'cached_code', 'cached_external_id', 'cache_balance',
                             'last_sync_at', 'central_initialized', 'has_batch_data', 'product_match',
                             'central_product', 'central_product_has_captured_movements'])
            for cid, pid, code, serial, balance, synced, initialized, batches in cur:
                by_code, by_serial = codes.get(code, set()), serials.get(serial, set())
                matches = by_code & by_serial if code and serial else by_code or by_serial
                match = 'unique' if len(matches) == 1 else 'ambiguous' if matches else 'unresolved'
                central_pid = next(iter(matches)) if len(matches) == 1 else None
                covered = central_pid in products_with_moves if central_pid else None
                writer.writerow([cid, pid, code, serial, balance, synced, initialized,
                                 bool(batches), match, central_pid, covered])
                if batches and not isinstance(batches, list):
                    raise ValueError(f"Invalid branch batch list for cache {cid}.")
                for batch in batches or []:
                    if not isinstance(batch, dict):
                        raise ValueError(f"Invalid branch batch in cache {cid}.")
                    cached_batches.append((cid, code, central_pid, batch.get('source_id'), batch.get('source_identity'),
                                           batch.get('qty'), batch.get('expiry')))
                counts['rows'] += 1
                counts['match_' + match] += 1
                if balance:
                    counts['nonzero'] += 1
                    counts['nonzero_with_batch_data'] += int(bool(batches))
                    counts['nonzero_with_timestamp'] += int(synced is not None)
                    counts['nonzero_with_central_movement'] += int(covered is True)
                    counts['nonzero_without_central_movement_or_match'] += int(covered is not True)
    ids = {row[3] for row in cached_batches if type(row[3]) is int and 0 < row[3] <= 2147483647}
    central.execute("""
        SELECT s.id,s.product_id,p.code,s.exp_date,
            EXISTS (SELECT FROM ab_inventory i WHERE i.source_id=s.id AND i.store_id=%s)
        FROM ab_product_source s JOIN ab_product p ON p.id=s.product_id WHERE s.id=ANY(%s)
    """, (store[0], sorted(ids)))
    sources = {row[0]: row[1:] for row in central}
    with gzip.open(report / 'branch_batch_comparison.csv.gz', 'xt', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['cache_id', 'branch_code', 'matched_central_product', 'branch_source_id', 'branch_source_identity',
                         'cached_quantity', 'branch_expiry', 'source_product', 'source_product_code', 'source_expiry',
                         'source_has_store_movement', 'finding'])
        for row in cached_batches:
            cid, code, product, sid, identity, qty, expiry = row
            source = sources.get(sid) if type(sid) is int else None
            if not source:
                finding = 'unknown_source'
            elif product != source[0]:
                finding = 'product_mismatch'
            elif str(source[2] or '') != str(expiry or ''):
                finding = 'expiry_mismatch'
            elif not source[3]:
                finding = 'no_store_movement'
            else:
                finding = 'matching_product_expiry_and_store'
            if finding != 'matching_product_expiry_and_store':
                counts['unreconciled_cached_batches'] += 1
            writer.writerow([*row, *(source or (None, None, None, None)), finding])
    return dict(database=args.branch_database, uuid=database_uuid, store_id=branch_store[0], **counts)


def approved_capture(args, manifest, cur):
    approved = json.loads((args.approved_run / 'manifest.json').read_text())
    cur.execute("SELECT inet_server_addr()::text,current_setting('port'),(SELECT oid FROM pg_database WHERE datname=current_database())")
    instance = list(cur.fetchone())
    if (not all(approved.get(k) == manifest[k] for k in ('database', 'uuid', 'server'))
            or instance != manifest['server'] or approved['run'] != args.approved_run_id):
        raise ValueError("Approved capture identity or run ID differs.")
    entry = approved['files']['movements']
    if (entry != manifest['files']['movements'] or
            file_checksum(args.approved_run / 'movements.csv.gz') != entry['sha256']):
        raise ValueError("The explicitly approved movement set differs from the current capture.")
    return approved


def run_preview(args, manifest, cur, report, approved):
    store = get_store(cur, args.store_code)
    entry = approved['files']['movements']
    counts = {}

    def export(name, query, params=()):
        counts[name] = capture(cur, cur.mogrify(query, params).decode(cur.connection.encoding),
                               report / f'{name}.csv.gz')['rows']

    export('store_stock', """
        SELECT i.store_id,s.product_id,p.code,i.source_id,s.exp_date,s.uom_id AS source_legacy_uom_id,
            u.unit_no AS old_small_per_box,sum(i.qty) AS signed_legacy_small,count(*) AS movement_count
        FROM ab_inventory i LEFT JOIN ab_product_source s ON s.id=i.source_id
        LEFT JOIN ab_product p ON p.id=s.product_id LEFT JOIN ab_uom u ON u.id=p.unit_s_id
        WHERE i.store_id=%s GROUP BY 1,2,3,4,5,6,7 ORDER BY 2,4""", (store[0],))
    export('store_purchase_lines', """
        SELECT h.id AS invoice_id,h.doc_code,h.doc_date,h.status,h.je_header_id,j.is_posted,
            l.id AS line_id,l.source_id,s.product_id,s.uom_id AS legacy_unit,s.qty,s.bonus
        FROM ab_purchase_header h LEFT JOIN ab_purchase_line l ON l.header_id=h.id
        LEFT JOIN ab_product_source s ON s.id=l.source_id
        LEFT JOIN ab_accounting_je_header j ON j.id=h.je_header_id
        WHERE h.store_id=%s ORDER BY h.id,l.id""", (store[0],))
    large_receipts = """
        WITH observed AS (
            SELECT i.id AS movement_id,i.store_id,h.id AS purchase_id,l.id AS line_id,i.source_id,s.product_id,
                i.qty AS movement_qty,s.qty::numeric+coalesce(s.bonus,0) AS boxes,small.unit_no AS small_per_box
            FROM ab_inventory i
            JOIN ab_purchase_line l ON i.model_ref='ab_purchase_line' AND i.res_id=l.id AND i.source_id=l.source_id
            JOIN ab_purchase_header h ON h.id=l.header_id AND h.store_id=i.store_id
            JOIN ab_product_source s ON s.id=i.source_id JOIN ab_product p ON p.id=s.product_id
            JOIN ab_uom old ON old.id=s.uom_id JOIN ab_uom small ON small.id=p.unit_s_id
            WHERE old.unit_size='large' AND small.unit_no>1 AND i.qty>0
        ), classified AS (
            SELECT observed.*,CASE WHEN movement_qty=boxes THEN 'equals_document_box_count'
                WHEN movement_qty=boxes*small_per_box THEN 'equals_boxes_times_current_small_per_box'
                ELSE 'other_quantity' END AS observation FROM observed WHERE boxes>0
        )
    """
    export('large_purchase_quantity_basis', large_receipts + """
        SELECT store_id,observation,count(*) AS movements FROM classified GROUP BY 1,2 ORDER BY 1,2""")
    export('large_purchase_lines_to_review', large_receipts + """
        SELECT * FROM classified WHERE observation<>'equals_boxes_times_current_small_per_box' ORDER BY movement_id""")
    export('negative_traces', NEGATIVES)
    export('missing_lines', MISSING)
    export('unit_candidates', UNIT_REVIEW)
    for name in ('notice_link_conflict', 'invoice_link_conflict', 'unlinked_notice', 'unlinked_opening',
                 'duplicate_movement', 'zero_movement'):
        export(name, EXCEPTIONS[name])
    export('invalid_movement_identity', """
        SELECT i.id,i.store_id,i.source_id,i.model_ref,i.res_id,i.qty FROM ab_inventory i
        LEFT JOIN ab_product_source s ON i.source_id=s.id LEFT JOIN ab_store b ON i.store_id=b.id
        WHERE s.product_id IS NULL OR b.id IS NULL OR i.qty IS NULL OR i.res_id IS NULL OR
            i.model_ref IS NULL OR i.model_ref NOT IN ('ab_purchase_line','ab_purchase_notice_line','ab_purchase_ob_line')
        ORDER BY i.id""")
    negatives = {}
    for row in read_report(report, 'negative_traces'):
        key = row['store_id'], row['source_id']
        negatives[key] = ('no_positive_movement' if Decimal(row['incoming_small']) == 0
                          else 'outgoing_exceeds_incoming')
    missing = Counter()
    for row in read_report(report, 'missing_lines'):
        same, other = int(row['same_store_other_moves']), int(row['other_store_moves'])
        if same and other:
            group = 'same_and_other_store'
        elif same:
            group = 'same_store'
        elif other:
            group = 'other_store'
        else:
            group = 'no_moves_for_source'
        missing[group] += 1
    packages = defaultdict(set)
    references = defaultdict(set)
    for row in read_report(report, 'unit_candidates'):
        key = row['product_id'], row['historical_unit_id']
        packages[key].add(row['candidate_unit_id'])
        references[key].add(row['reference_id'])
    unmatched = sum('' in choices or len(choices) != 1 or '' in references[k] or len(references[k]) != 1
                    for k, choices in packages.items())
    branch = branch_comparison(args, cur, store, report) if args.branch_config else {}
    blockers = {k: v for k, v in counts.items() if v and k in {
        'missing_lines', 'notice_link_conflict', 'invoice_link_conflict', 'unlinked_notice', 'unlinked_opening',
        'duplicate_movement', 'invalid_movement_identity'}}
    basis_counts = Counter()
    for row in read_report(report, 'large_purchase_quantity_basis'):
        basis_counts[row['observation']] += int(row['movements'])
    if basis_counts['equals_document_box_count']:
        blockers['large_purchase_moves_matching_unscaled_box_count'] = basis_counts['equals_document_box_count']
    if basis_counts['other_quantity']:
        blockers['large_purchase_moves_with_other_quantity'] = basis_counts['other_quantity']
    if negatives:
        blockers['negative_stock_groups'] = len(negatives)
    if unmatched:
        blockers['unit_pairs_without_unique_candidate'] = unmatched
    if branch.get('nonzero_without_central_movement_or_match'):
        blockers['branch_nonzero_rows_without_central_movement_or_match'] = branch['nonzero_without_central_movement_or_match']
    if branch.get('unreconciled_cached_batches'):
        blockers['unreconciled_cached_batches'] = branch['unreconciled_cached_batches']
    summary = dict(database=manifest['database'], captured_at=manifest['timestamp'], capture_run=manifest['run'],
                   approved_run=approved['run'], approved_movements=entry, store_code=args.store_code,
                   central_store_id=store[0], branch=branch, report_rows=counts,
                   negative_groups_by_evidence=dict(Counter(negatives.values())), missing_lines_by_source=dict(missing),
                   large_purchase_basis=dict(basis_counts), unit_pairs_reviewed=len(packages), blocking_findings=blockers, preview_only=True)
    (report / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(report, json.dumps(summary))
    return 2 if blockers else 0
