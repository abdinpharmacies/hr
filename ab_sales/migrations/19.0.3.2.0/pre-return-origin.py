import logging


def migrate(cr, version):
    # Before registry initialization: origin_header_id still contains the old
    # E-Plus number (or a local ID for a native return). Never guess by ID.
    cr.execute("LOCK TABLE ab_sales_return_header IN SHARE ROW EXCLUSIVE MODE")
    cr.execute("ALTER TABLE ab_sales_return_header ADD COLUMN origin_eplus_serial integer")
    cr.execute("""
        SELECT EXISTS (SELECT FROM pg_attribute
                        WHERE attrelid = 'ab_sales_return_header'::regclass
                          AND attname = 'native_origin_id' AND NOT attisdropped)
    """)
    has_native = cr.fetchone()[0]
    if has_native:
        cr.execute("""
            SELECT r.id FROM ab_sales_return_header r
            LEFT JOIN ab_sales_header s ON s.id = r.native_origin_id
            WHERE r.native_origin_id IS NOT NULL AND
                (s.id IS NULL OR s.store_id IS DISTINCT FROM r.store_id
                 OR NOT COALESCE(s.native_backend, false)
                 OR COALESCE(r.origin_header_id, 0) NOT IN (0, s.id))
            ORDER BY r.id LIMIT 20
        """)
        conflicts = cr.fetchall()
        if conflicts:
            raise ValueError(f"Conflicting native return origins; reconcile before upgrade: {conflicts}")
        cr.execute("ALTER TABLE ab_sales_return_header ADD COLUMN native_backend boolean")
        cr.execute("""
            UPDATE ab_sales_return_header SET native_backend = true,
                   origin_header_id = native_origin_id WHERE native_origin_id IS NOT NULL
        """)
    legacy = "WHERE native_origin_id IS NULL" if has_native else ""
    cr.execute(f"""
        UPDATE ab_sales_return_header SET origin_eplus_serial = NULLIF(origin_header_id, 0),
               origin_header_id = NULL {legacy}
    """)
    cr.execute("""
        WITH refs AS (
            SELECT DISTINCT store_id, origin_eplus_serial FROM ab_sales_return_header
            WHERE origin_eplus_serial IS NOT NULL
        ), matches AS (
            SELECT s.store_id, s.eplus_serial, MIN(s.id) AS sale_id
            FROM ab_sales_header s JOIN refs r ON r.store_id = s.store_id
                AND r.origin_eplus_serial = s.eplus_serial
            GROUP BY s.store_id, s.eplus_serial HAVING count(*) = 1
        )
        UPDATE ab_sales_return_header r SET origin_header_id = m.sale_id
        FROM matches m WHERE r.store_id = m.store_id AND r.origin_eplus_serial = m.eplus_serial
    """)
    cr.execute("""
        SELECT id FROM ab_sales_return_header
        WHERE origin_eplus_serial IS NOT NULL AND origin_header_id IS NULL ORDER BY id
    """)
    unresolved = [row[0] for row in cr.fetchall()]
    if unresolved:
        logging.getLogger(__name__).warning(
            "No unique same-store sale for %d historical returns; E-Plus numbers retained. Return IDs: %s",
            len(unresolved), unresolved,
        )
