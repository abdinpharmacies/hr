# -*- coding: utf-8 -*-

from odoo import api, models


class AbSalesReturnHeaderRouter(models.Model):
    _inherit = "ab_sales_return_header"

    def _return_router_get_source_header(self):
        self.ensure_one()
        return self._origin_sale()

    def _return_router_mode(self, source_header=False):
        self.ensure_one()
        source_header = source_header or self._return_router_get_source_header()
        if not source_header:
            return "original", source_header

        fields_map = getattr(source_header, "_fields", {}) or {}
        if "contract_id" in fields_map and source_header.contract_id:
            return "contract", source_header
        if "applied_program_ids" in fields_map and source_header.applied_program_ids:
            return "promo", source_header
        return "original", source_header

    @api.depends(
        "line_ids.qty",
        "line_ids.sell_price",
        "line_ids.max_returnable_qty",
        "line_ids.qty_sold_source",
        "line_ids.uom_id",
        "line_ids.source_uom_factor",
        "origin_header_id",
        "store_id",
        "total_sales_net",
    )
    def _compute_totals(self):
        super()._compute_totals()
        for rec in self:
            if rec.posted_at or rec._is_total_return_invoice():
                continue
            mode, source_header = rec._return_router_mode()
            if mode == "contract" and hasattr(rec, "_contract_return_reprice_values"):
                repriced = rec._contract_return_reprice_values()
                rec.total_return_value = float(repriced.get("refund_net") or 0.0)
            elif mode == "promo" and hasattr(rec, "_promo_return_reprice_values"):
                repriced = rec._promo_return_reprice_values()
                rec.total_return_value = float(repriced.get("refund_total") or 0.0)
            elif mode == "original" or not source_header:
                continue
