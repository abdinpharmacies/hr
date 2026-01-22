# -*- coding: utf-8 -*-

from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesPosApi(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    @api.model
    def pos_promotions(self, store_id=None, lines=None, applied_program_id=None):
        self._require_models("ab_sales_header", "ab_sales_line", "ab_promo_program")

        try:
            store_id = int(store_id or 0)
        except Exception:
            store_id = 0

        if not store_id:
            return self._empty_promo_payload()

        lines = lines or []
        if not isinstance(lines, list):
            raise UserError(_("Invalid lines payload."))

        line_commands = []
        for line in lines:
            try:
                product_id = int(line.get("product_id") or 0)
            except Exception:
                product_id = 0
            if not product_id:
                continue
            qty_str = line.get("qty_str") or "1"
            try:
                sell_price = float(line.get("sell_price") or 0.0)
            except Exception:
                sell_price = 0.0
            line_commands.append((0, 0, {
                "product_id": product_id,
                "qty_str": qty_str,
                "sell_price": sell_price,
            }))

        if not line_commands:
            return self._empty_promo_payload()

        header = self.env["ab_sales_header"].new({
            "store_id": store_id,
            "line_ids": line_commands,
        })

        header._compute_available_program_ids()

        promo_id = None
        if applied_program_id:
            if isinstance(applied_program_id, (list, tuple)) and applied_program_id:
                applied_program_id = applied_program_id[0]
            try:
                promo_id = int(applied_program_id)
            except Exception:
                promo_id = None

        if promo_id and promo_id in header.available_program_ids.ids:
            header.applied_program_ids = [(6, 0, [promo_id])]
            header.promo_manual_override = True
        else:
            header.applied_program_ids = [(6, 0, [])]

        if not header.applied_program_ids:
            header._onchange_auto_apply_single_promo()

        header._compute_amounts()
        header._compute_promo_totals()
        header._compute_need_qty_to_unlock_promo()

        available_programs = []
        for program in header.available_program_ids:
            available_programs.append({
                "id": program.id,
                "name": program.name,
                "display_name": program.display_name or program.name,
                "rule_text": program.rule_text or "",
                "apply_disc_on": program.apply_disc_on,
                "disc_percent": float(program.disc_percent or 0.0),
                "fixed_price": float(program.fixed_price or 0.0),
            })

        applied = header.applied_program_ids[:1]
        return {
            "available_programs": available_programs,
            "applied_program_id": applied.id if applied else False,
            "applied_program_name": applied.display_name if applied else "",
            "promo_message": header.need_qty_to_unlock_promo or "",
            "promo_discount_amount": float(header.promo_discount_amount or 0.0),
            "amount_total_after_promo": float(header.amount_total_after_promo or 0.0),
        }

    @api.model
    def _empty_promo_payload(self):
        return {
            "available_programs": [],
            "applied_program_id": False,
            "applied_program_name": "",
            "promo_message": "",
            "promo_discount_amount": 0.0,
            "amount_total_after_promo": 0.0,
        }
