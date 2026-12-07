from odoo import fields, models


class AbSalesPerDay(models.Model):
    _name = "ab_sales_per_day"
    _description = "Sales Per Store/Product/Day"
    _order = "sale_date desc, store_id, product_eplus_serial"

    store_id = fields.Many2one(
        "ab_store",
        string="Store",
        required=True,
        index=True,
        ondelete="cascade",
    )
    product_eplus_serial = fields.Integer(
        string="External Product Reference",
        required=True,
        index=True,
    )
    product_id = fields.Many2one(
        "ab_product",
        string="Product",
        index=True,
        ondelete="set null",
    )
    sale_date = fields.Date(
        string="Sale Date",
        required=True,
        index=True,
    )
    sales_qty = fields.Float(
        string="Sales Quantity",
        digits=(16, 4),
        aggregator="sum",
    )
    sync_at = fields.Datetime(
        string="Synced At",
        readonly=True,
    )

    _uniq_store_product_day = models.Constraint(
        "UNIQUE(store_id, product_eplus_serial, sale_date)",
        "Sales per day already exists for this store, product, and date.",
    )

    def init(self):
        super().init()
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS ab_sales_per_day_store_date_idx
                ON ab_sales_per_day (store_id, sale_date)
        """)
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS ab_sales_per_day_product_date_idx
                ON ab_sales_per_day (product_eplus_serial, sale_date)
        """)
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS ab_sales_per_day_store_product_date_idx
                ON ab_sales_per_day (store_id, product_eplus_serial, sale_date)
        """)


class AbSalesPerDaySyncState(models.Model):
    _name = "ab_sales_per_day_sync_state"
    _description = "Sales Per Day Sync State"
    _order = "sale_date desc"

    sale_date = fields.Date(
        string="Sale Date",
        required=True,
        index=True,
    )
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("running", "Running"),
            ("done", "Done"),
            ("failed", "Failed"),
        ],
        string="Status",
        default="pending",
        required=True,
        index=True,
    )
    rows_synced = fields.Integer(
        string="Rows Synced",
        readonly=True,
    )
    started_at = fields.Datetime(
        string="Started At",
        readonly=True,
    )
    finished_at = fields.Datetime(
        string="Finished At",
        readonly=True,
    )
    error_message = fields.Text(
        string="Error",
        readonly=True,
    )

    _uniq_sale_date = models.Constraint(
        "UNIQUE(sale_date)",
        "Sales sync state already exists for this date.",
    )
