from odoo import fields, models


class SalesInventory(models.Model):
    _name = 'ab_sales_inventory'
    _description = 'ab_sales_inventory'

    product_eplus_serial = fields.Integer(string="External Product Reference", index=True)
    product_id = fields.Many2one('ab_product', index=True, readonly=True)
    product_code = fields.Char(index=True, readonly=True)
    store_id = fields.Many2one('ab_store', index=True)
    balance = fields.Float()
    default_price = fields.Float()
    last_sync_at = fields.Datetime(readonly=True, copy=False)

    _store_product_unique = models.Constraint(
        'UNIQUE(store_id, product_eplus_serial)',
        'A product can have only one inventory record per branch.',
    )

    def init(self):
        super().init()
        # Speed up POS balance lookups used by the product search modal.
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_store_prod_pos_bal_idx
                                ON ab_sales_inventory (store_id, product_eplus_serial)
                                WHERE store_id IS NOT NULL AND balance > 0
                            """)
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_prod_global_bal_idx
                                ON ab_sales_inventory (product_eplus_serial)
                                WHERE store_id IS NULL AND balance > 0
                            """)
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_prod_store_sum_idx
                                ON ab_sales_inventory (product_eplus_serial)
                                WHERE store_id IS NOT NULL AND balance != 0
                            """)
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_product_store_bal_idx
                                ON ab_sales_inventory (product_id, store_id)
                                WHERE product_id IS NOT NULL AND balance > 0
                            """)
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_store_product_bal_idx
                                ON ab_sales_inventory (store_id, product_id)
                                WHERE product_id IS NOT NULL AND balance > 0
                            """)
        self.env.cr.execute("""
                            CREATE INDEX IF NOT EXISTS ab_sales_inventory_product_code_idx
                                ON ab_sales_inventory (product_code)
                                WHERE product_code IS NOT NULL
                            """)
