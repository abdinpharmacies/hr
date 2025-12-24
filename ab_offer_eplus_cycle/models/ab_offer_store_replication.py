from odoo import fields, models


class ab_offer_replication(models.Model):
    _name = "ab_offer_store_replication"
    _description = "ab_offer_store_replication"
    _rec_name = "header_id"

    header_id = fields.Many2one("ab_promo_program")
    store_id = fields.Many2one("ab_store")
    added = fields.Boolean(default=False)
    removed = fields.Boolean(default=False)
