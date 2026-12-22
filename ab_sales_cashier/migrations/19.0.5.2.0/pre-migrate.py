def migrate(cr, version):
    if not version:
        return
    cr.execute("SELECT 1 FROM ab_sales_cashier_header WHERE json_metadata ? '_cashier_settlement' LIMIT 1")
    if cr.fetchone():
        raise RuntimeError('Reserved cashier settlement metadata already exists')
    cr.execute("""
        SELECT 1 FROM ab_sales_cashier_header
         WHERE (sale_id IS NOT NULL OR return_id IS NOT NULL) AND jsonb_typeof(json_metadata) <> 'object'
         LIMIT 1
    """)
    if cr.fetchone():
        raise RuntimeError('Expected object metadata for linked cashier entries')
    cr.execute("""
        UPDATE ab_sales_cashier_header AS header
           SET json_metadata = COALESCE(header.json_metadata, '{}'::jsonb) ||
               jsonb_build_object('_cashier_settlement', jsonb_strip_nulls(jsonb_build_object(
                   'sale_id', NULLIF(header.sale_id, 0), 'return_id', NULLIF(header.return_id, 0),
                   'source_id', CASE header.entry_type
                       WHEN 'payment' THEN (SELECT sale.res_id FROM ab_sales_header AS sale
                                            WHERE sale.id = header.sale_id AND sale.replica_id = header.mirror_replica_id
                                              AND sale.store_id = header.store_id)
                       WHEN 'refund' THEN (SELECT refund.res_id FROM ab_sales_return_header AS refund
                                           WHERE refund.id = header.return_id AND refund.replica_id = header.mirror_replica_id
                                             AND refund.store_id = header.store_id)
                   END
               )))
         WHERE header.sale_id IS NOT NULL OR header.return_id IS NOT NULL
    """)
    cr.execute("""
        ALTER TABLE ab_sales_cashier_header
            DROP CONSTRAINT IF EXISTS ab_sales_cashier_header_sale_id_fkey,
            DROP CONSTRAINT IF EXISTS ab_sales_cashier_header_return_id_fkey
    """)
