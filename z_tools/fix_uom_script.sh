#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf 'Usage: bash %s [--limit N] [--from-id ID]\n' "$0"
    printf '  --limit N     Check up to N sources with a NULL basis_box_factor (default: 1000).\n'
    printf '  --from-id ID  Choose a start ID instead of resuming from the cache.\n'
}

limit=1000
from_id=None
choose_start_status=42
positive_integer='^[1-9][0-9]{0,9}$'
while (($#)); do
    case "$1" in
        --limit|--from-id)
            if ! [[ ${2:-} =~ $positive_integer ]]; then
                printf '%s requires a positive integer (up to 10 digits).\n' "$1" >&2
                exit 2
            fi
            if [[ $1 == --limit ]]; then
                limit=$2
            else
                from_id=$2
            fi
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            printf 'Unknown argument: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cache_file="$script_dir/.fix_uom_script.last_id"
if [[ $from_id == None && -e $cache_file ]]; then
    if ! IFS= read -r last_updated <"$cache_file" || ! [[ $last_updated =~ $positive_integer ]]; then
        printf 'Invalid resume cache: %s. Choose a starting source with --from-id ID.\n' "$cache_file" >&2
        exit 2
    fi
    from_id=$((last_updated + 1))
    printf 'Resuming from source %s (last updated: %s).\n' "$from_id" "$last_updated"
fi

record_progress() {
    local line last_updated temp
    while IFS= read -r line || [[ -n $line ]]; do
        case "$line" in
            "FIX_UOM_LAST_UPDATED "*)
                last_updated=${line#* }
                if ! [[ $last_updated =~ $positive_integer ]]; then
                    printf 'Invalid checkpoint: %s\n' "$line" >&2
                    return 1
                fi
                if ! temp=$(mktemp -- "${cache_file}.XXXXXX"); then
                    printf 'Could not save the checkpoint. Resume with --from-id %s.\n' "$((last_updated + 1))" >&2
                    return 1
                fi
                if ! printf '%s\n' "$last_updated" >"$temp" || ! mv -fT -- "$temp" "$cache_file"; then
                    rm -f -- "$temp"
                    printf 'Could not save the checkpoint. Resume with --from-id %s.\n' "$((last_updated + 1))" >&2
                    return 1
                fi
                ;;
            *) printf '%s\n' "$line" ;;
        esac
    done
}

run_repair() {
    {
        printf 'LIMIT = %s\nFROM_ID = %s\nCHOOSE_START_STATUS = %s\n' "$limit" "$from_id" "$choose_start_status"
        cat <<'PY'
from time import perf_counter

APPLY = True         # Enable only after preview, with purchase writes paused.
SCAN_ROWS = 10_000    # Cap each query/transaction, even with a larger --limit.

query = """
WITH source_page AS MATERIALIZED (
    SELECT id, product_id, uom_id, create_date, purchase_uom_id,
           basis_unit_factor, basis_physical_per_box, basis_medium_per_box
    FROM ab_product_source
    WHERE basis_box_factor IS NULL
      AND (%(first_id)s IS NULL OR id >= %(first_id)s)
    ORDER BY id
    LIMIT %(scan_rows)s
), eligible AS MATERIALIZED (
    SELECT s.id, s.product_id, s.uom_id
    FROM source_page s
    WHERE s.create_date < TIMESTAMP '2026-11-28'
      AND s.purchase_uom_id IS NULL
      AND COALESCE(s.basis_unit_factor, 0) = 0
      AND COALESCE(s.basis_physical_per_box, 0) = 0
      AND COALESCE(s.basis_medium_per_box, 0) = 0
      AND (
          SELECT BOOL_AND(COALESCE(l.eplus_serial > 0 AND l.create_date < TIMESTAMP '2026-11-28', FALSE))
          FROM ab_purchase_line l WHERE l.source_id = s.id
      ) IS TRUE
      AND s.id NOT IN (
          SELECT source_id FROM ab_inventory WHERE source_id IS NOT NULL
      )
      AND NOT EXISTS (SELECT 1 FROM ab_purchase_notice_line n WHERE n.source_id = s.id)
), boxes AS (
    SELECT category_id, MIN(factor) AS factor
    FROM ab_product_uom
    WHERE active AND name = 'BOX' AND factor > 0 AND factor < 'Infinity'::numeric
    GROUP BY category_id HAVING COUNT(*) = 1
), current_categories AS MATERIALIZED (
    SELECT u.category_id, b.factor AS box_factor,
           ARRAY_AGG(u.id ORDER BY u.id) AS unit_ids,
           ARRAY_AGG(u.name ORDER BY u.id) AS unit_names,
           ARRAY_AGG(u.factor ORDER BY u.id) AS unit_factors
    FROM boxes b JOIN ab_product_uom u ON u.category_id = b.category_id
    WHERE u.active AND u.factor > 0 AND u.factor < 'Infinity'::numeric
    GROUP BY u.category_id, b.factor
), unit_map AS MATERIALIZED (
    SELECT k.source_ids, k.product_id, k.uom_id AS old_id, n.id AS new_id, t.name AS unit_label,
           c.box_factor, n.factor AS unit_factor,
           small.unit_no AS pieces_per_box,
           COALESCE(medium.unit_no, small.unit_no) AS medium_per_box
    FROM (
        SELECT product_id, uom_id, ARRAY_AGG(id) AS source_ids
        FROM eligible GROUP BY product_id, uom_id
    ) k
    JOIN ab_product p ON p.id = k.product_id
    JOIN ab_uom old ON old.id = k.uom_id
    JOIN ab_uom_type t ON t.id = old.type_id
    JOIN ab_uom small ON small.id = p.unit_s_id
    LEFT JOIN ab_uom medium ON medium.id = p.unit_m_id
    JOIN current_categories c ON c.category_id = p.uom_category_id
    JOIN LATERAL (
        SELECT CASE
            WHEN COUNT(*) = 1 THEN MIN(u.id)
            WHEN COUNT(*) FILTER (WHERE LOWER(u.name) = LOWER(t.name)) = 1
            THEN MIN(u.id) FILTER (WHERE LOWER(u.name) = LOWER(t.name))
        END AS id
        FROM UNNEST(c.unit_ids, c.unit_names, c.unit_factors) u(id, name, factor)
        WHERE u.factor * old.unit_no = c.box_factor
          AND (old.unit_no <> 1 OR u.name = 'BOX')
    ) matched ON matched.id IS NOT NULL
    JOIN ab_product_uom n ON n.id = matched.id
    WHERE small.unit_no > 0 AND (p.unit_m_id IS NULL OR medium.unit_no > 0)
      AND old.unit_no > 0
      AND old.unit_no = CASE old.unit_size
          WHEN 'large' THEN 1
          WHEN 'medium' THEN medium.unit_no
          WHEN 'small' THEN small.unit_no
      END
), ready AS (
    SELECT sources.id, m.product_id, m.old_id, m.new_id, m.unit_label, m.box_factor,
           m.unit_factor, m.pieces_per_box, m.medium_per_box
    FROM unit_map m CROSS JOIN LATERAL UNNEST(m.source_ids) sources(id)
)
"""

if APPLY:
    query += """
    , changed AS (
        UPDATE ab_product_source s
        SET uom_id = r.new_id,
            purchase_uom_id = r.new_id,
            basis_box_factor = r.box_factor,
            basis_unit_factor = r.unit_factor,
            basis_physical_per_box = r.pieces_per_box,
            basis_medium_per_box = r.medium_per_box,
            recorded_unit_name = COALESCE(NULLIF(s.recorded_unit_name, ''), r.unit_label)
        FROM ready r
        WHERE s.id = r.id AND s.product_id = r.product_id AND s.uom_id = r.old_id
          AND s.purchase_uom_id IS NULL
          AND s.basis_box_factor IS NULL
          AND COALESCE(s.basis_unit_factor, 0) = 0
          AND COALESCE(s.basis_physical_per_box, 0) = 0
          AND COALESCE(s.basis_medium_per_box, 0) = 0
        RETURNING s.id
    )
    """

query += """
    SELECT COUNT(*), MIN(id), MAX(id),
           (SELECT COUNT(*) FROM eligible),
           (SELECT COUNT(*) FROM ready),
           (SELECT COUNT(*) FROM ready WHERE old_id <> new_id)
""" + (
    ", (SELECT COUNT(*) FROM changed), (SELECT MAX(id) FROM changed)" if APPLY else ", 0, NULL"
) + " FROM source_page"

env.cr.execute("SET lock_timeout = '5s'; SET statement_timeout = '60s'")
first_id = FROM_ID
if first_id is None:
    env.cr.execute("""
        WITH first_missing AS MATERIALIZED (
            SELECT id FROM ab_product_source
            WHERE basis_box_factor IS NULL
            ORDER BY id LIMIT 1
        ), following AS (
            SELECT id, basis_box_factor FROM ab_product_source
            WHERE id > (SELECT id FROM first_missing)
            ORDER BY id LIMIT 100
        )
        SELECT (SELECT id FROM first_missing), COUNT(*),
               MIN(id) FILTER (WHERE basis_box_factor IS NOT NULL)
        FROM following
    """)
    first_id, checked, filled_id = env.cr.fetchone()
    if first_id is None:
        print("No sources with a NULL basis_box_factor.", flush=True)
        raise SystemExit(0)
    if filled_id is not None:
        print(
            f"First NULL is source {first_id}, but source {filled_id} already has a basis_box_factor. "
            "Automatic start stopped before processing any batches.",
            flush=True,
        )
        raise SystemExit(CHOOSE_START_STATUS)
    print(f"Starting at source {first_id}: the next {checked} records all have NULL basis_box_factor.", flush=True)

remaining = LIMIT
batch_no = 0
while remaining:
    scan_rows = min(remaining, SCAN_ROWS)
    started = perf_counter()
    env.cr.execute(query, {"first_id": first_id, "scan_rows": scan_rows})
    scanned, first, last, eligible, mapped, remapped, updated, last_updated = env.cr.fetchone()
    if not scanned:
        print("No more sources with a NULL basis_box_factor in this range.", flush=True)
        break
    if APPLY:
        if updated != mapped:
            env.cr.rollback()
            raise RuntimeError(f"Batch changed concurrently; rolled back. Resume with --from-id {first}.")
        env.cr.commit()
        if last_updated is not None:
            print(f"FIX_UOM_LAST_UPDATED {last_updated}", flush=True)
    batch_no += 1
    remaining -= scanned
    first_id = last + 1
    resume = (
        f"Saved last updated source {last_updated}; next run starts at {last_updated + 1}."
        if last_updated is not None
        else f"Resume with --from-id {first_id}."
    )
    print(
        f"Batch {batch_no}: scanned {scanned} sources with NULL basis_box_factor ({first}–{last}); "
        f"eligible {eligible}, unmapped {eligible - mapped}, {'updated' if APPLY else 'would update'} "
        f"{updated if APPLY else mapped}, UoM IDs remapped {remapped}. "
        f"{resume} {perf_counter() - started:.3f}s",
        flush=True,
    )
    if scanned < scan_rows:
        break
PY
    } | sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 \
        /opt/odoo19/server/odoo-bin shell \
        -c /opt/odoo19/odoo19.conf -d erp19 --no-http --workers=0 --max-cron-threads=0 \
        --http-port=5069 --gevent-port=5072 | record_progress
}

if run_repair; then
    exit 0
else
    status=$?
fi
if [[ $status != "$choose_start_status" || $from_id != None ]]; then
    exit "$status"
fi
if ! { exec 3</dev/tty; } 2>/dev/null; then
    printf 'Choose a starting source ID and rerun with --from-id ID.\n' >&2
    exit "$status"
fi
while true; do
    printf 'Starting source ID (Enter to cancel): ' >&2
    if ! IFS= read -r from_id <&3 || [[ -z $from_id ]]; then
        printf 'Cancelled before processing any batches.\n' >&2
        exit "$status"
    fi
    if [[ $from_id =~ $positive_integer ]]; then
        break
    fi
    printf 'Enter a positive integer (up to 10 digits).\n' >&2
done
exec 3<&-
run_repair
