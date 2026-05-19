# -*- coding: utf-8 -*-

from odoo import fields, models


class AbSalesPosDraftCache(models.Model):
    _name = "ab_sales_pos_draft_cache"
    _description = "Sales POS Draft Cache"
    _rec_name = "user_id"
    _order = "write_date desc, id desc"

    user_id = fields.Many2one(
        "res.users",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.user,
    )
    cache_key = fields.Char(required=True, index=True)
    selected_id = fields.Char()
    last_synced_at = fields.Datetime()
    bills_json = fields.Json(default=list)

    _uniq_user_cache_key = models.Constraint(
        "UNIQUE(user_id, cache_key)",
        "POS draft cache already exists for this user.",
    )
