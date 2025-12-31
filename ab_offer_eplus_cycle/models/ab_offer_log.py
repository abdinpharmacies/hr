from odoo import fields, models

STATUS_SELECTION = [
    ("pending", "Pending"),
    ("running", "Running"),
    ("finished", "Finished"),
    ("failed", "Failed"),
]


class OfferLog(models.Model):
    _name = 'ab_offer_log'
    _description = 'ab_offer_log'

    store_id = fields.Many2one('ab_store')
    promo_program_id = fields.Many2one('ab_promo_program', string="Promo Program", index=True)
    event_type = fields.Selection(
        selection=[
            ("customer_off_update", "Customer Off Update"),
            ("promo_activate", "Promo Activate"),
            ("promo_deactivate", "Promo Deactivate"),
            ("promo_state_change", "Promo State Change"),
        ],
        default="customer_off_update",
        string="Event Type",
    )
    status = fields.Selection(
        selection=STATUS_SELECTION,
        string="Status",
        index=True,
    )
    msg = fields.Char()
    logged_at = fields.Datetime(default=fields.Datetime.now)

# select li.product_id,re.branch_id , max(li.start_date)
# from ab_offer_line li join ab_offer_replication re on re.header_id = li.header_id
# group by li.product_id,re.branch_id
# order by product_id
