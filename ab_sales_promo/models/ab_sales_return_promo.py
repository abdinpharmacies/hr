# -*- coding: utf-8 -*-

from decimal import Decimal
from math import isclose

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AbSalesReturnHeaderPromo(models.Model):
    _inherit = "ab_sales_return_header"

    def _promo_return_is_promo_source(self, source_header):
        if not source_header:
            return False
        fields_map = getattr(source_header, "_fields", {}) or {}
        if "contract_id" in fields_map and source_header.contract_id:
            if not source_header.contract_promotion_pricing:
                return False
        if "applied_program_ids" not in fields_map:
            return False
        return bool(source_header.with_context(active_test=False).applied_program_ids)

    def _promo_return_get_source_header(self):
        self.ensure_one()
        return self._origin_sale()

    def _promo_return_get_program(self, source_header=False):
        source_header = source_header or self._promo_return_get_source_header()
        if not self._promo_return_is_promo_source(source_header):
            return self.env["ab_promo_program"]
        program = source_header.with_context(active_test=False).applied_program_ids[:1]
        program_id = getattr(program, "id", None)
        origin = getattr(program_id, "origin", None)
        if origin:
            program = self.env["ab_promo_program"].browse(int(origin))
        return program

    @staticmethod
    def _promo_return_qty_text(value):
        value = float(value or 0.0)
        return f"{value:.4f}".rstrip("0").rstrip(".") or "0"

    @staticmethod
    def _promo_return_default_factor(product):
        factor = float(product.uom_id.factor or 0.0) if product and product.uom_id else 0.0
        if factor <= 0.0:
            factor = 1.0
        return factor

    def _promo_return_qty_in_default_uom(self, line, qty_source):
        self.ensure_one()
        qty_source = float(qty_source or 0.0)
        if qty_source <= 0.0 or not line.product_id:
            return 0.0
        source_factor = float(line.source_uom_factor or 0.0) or 1.0
        default_factor = self._promo_return_default_factor(line.product_id)
        return qty_source * source_factor / default_factor

    def _promo_return_price_ref(self, source_header, line):
        self.ensure_one()
        if not source_header or not line.product_id:
            return 0.0
        default_factor = self._promo_return_default_factor(line.product_id)
        selected_factor = float(line.uom_id.factor or 0.0) if line.uom_id else 0.0
        if selected_factor <= 0.0:
            selected_factor = float(line.source_uom_factor or 0.0) or default_factor
        ratio = selected_factor / default_factor if default_factor > 0.0 else 1.0
        if ratio <= 0.0:
            ratio = 1.0
        return float(source_header._price_ref_from_line(line, ratio) or 0.0)

    def _promo_return_line_qty_source(self, line, mode="remaining"):
        self.ensure_one()
        sold_qty = float(line.qty_sold_source or 0.0)
        current_qty = float(line.max_returnable_source or 0.0)
        returned_qty = float(line._qty_to_source_unit() or 0.0)
        if mode == "current":
            return max(0.0, current_qty)
        if mode == "sold":
            return sold_qty
        if mode == "returned":
            return returned_qty
        return max(0.0, current_qty - returned_qty)

    def _promo_return_build_virtual_header(self, source_header, mode="remaining"):
        self.ensure_one()
        if not source_header:
            return self.env["ab_sales_header"].new({})

        line_commands = []
        for line in self.line_ids.filtered(lambda l: l.product_id and float(l.qty_sold_source or 0.0) > 0.0):
            qty_source = self._promo_return_line_qty_source(line, mode=mode)
            qty_default = self._promo_return_qty_in_default_uom(line, qty_source)
            if qty_default <= 1e-8:
                continue
            price_ref = self._promo_return_price_ref(source_header, line)
            default_uom = line.product_id.uom_id or line.uom_id
            line_commands.append(
                (0, 0, {
                    "product_id": line.product_id.id,
                    "uom_id": default_uom.id if default_uom else False,
                    "qty_str": self._promo_return_qty_text(qty_default),
                    "sell_price": price_ref,
                })
            )

        header = self.env["ab_sales_header"].new(
            {
                "store_id": source_header.store_id.id,
                "company_id": source_header.company_id.id,
                "customer_id": source_header.customer_id.id if source_header.customer_id else False,
                "line_ids": line_commands,
            }
        )
        if header.line_ids:
            header.line_ids._compute_qty()
            header.line_ids._compute_amount()
        return header

    def _promo_return_virtual_total(self, source_header, mode="remaining"):
        self.ensure_one()
        if not source_header:
            return 0.0

        virtual_header = self._promo_return_build_virtual_header(source_header, mode=mode)
        if virtual_header.line_ids:
            virtual_header._compute_amounts()

        amount_total = float(virtual_header.amount_total or 0.0)
        program = self._promo_return_get_program(source_header=source_header)
        if not program or not virtual_header.line_ids:
            return amount_total

        virtual_header.applied_program_ids = program
        virtual_header.with_context(force_program_effective=True)._compute_promo_totals()
        return float(virtual_header.amount_total_after_promo)

    @api.model
    def _promo_stock_return_virtual_totals(self, sale, program, returned):
        lines = []
        for line in sale.line_ids:
            facts = line.stock_evidence_json or {}
            factor = facts.get('factor', 0)
            if not factor or 'price' not in facts or not isclose(line.uom_id.factor, factor, rel_tol=1e-9):
                raise ValidationError(self.env._('The original promotion could not be verified for this return.'))
            quantity = Decimal(str(line.qty)) - returned.get(line.id, 0) / Decimal(str(factor))
            if quantity > 0:
                lines.append(fields.Command.create({
                    'product_id': line.product_id.id, 'uom_id': line.uom_id.id,
                    'qty': float(quantity), 'sell_price': facts['price'],
                }))
        virtual = sale.with_context(force_program_effective=True).new({
            'store_id': sale.store_id.id, 'company_id': sale.company_id.id,
            'currency_id': sale.currency_id.id, 'customer_id': sale.customer_id.id,
            'status': 'saved', 'applied_program_ids': [fields.Command.set(program.ids)],
            'line_ids': lines,
        })
        return virtual._compute_header_numbers()

    @api.model
    def _promo_stock_return_refund(self, sale, returned_before, requested):
        program = self._promo_return_get_program(sale)
        original = self._promo_stock_return_virtual_totals(sale, program, {})
        if (original['total_bill'] != sale.posted_gross_amount
                or original['total_bill_net'] != sale.posted_net_amount):
            raise ValidationError(self.env._('The original promotion could not be verified for this return.'))

        before = original
        if any(returned_before.values()):
            before = self._promo_stock_return_virtual_totals(sale, program, returned_before)
        returned_after = dict(returned_before)
        for line_id, quantity in requested.items():
            returned_after[line_id] = returned_after.get(line_id, 0) + quantity
        after = self._promo_stock_return_virtual_totals(sale, program, returned_after)
        return before['total_bill_net'] - after['total_bill_net']

    def _promo_return_reprice_values(self):
        self.ensure_one()
        source_header = self._promo_return_get_source_header()
        if not source_header:
            raw_total = sum(float(line.qty or 0.0) * float(line.sell_price or 0.0) for line in self.line_ids)
            return {
                "source_header": source_header,
                "original_total": 0.0,
                "remaining_total": 0.0,
                "refund_total": raw_total,
            }

        original_total = self._promo_return_virtual_total(source_header, mode="current")
        remaining_total = self._promo_return_virtual_total(source_header, mode="remaining")
        refund_total = max(0.0, float(original_total or 0.0) - float(remaining_total or 0.0))
        return {
            "source_header": source_header,
            "original_total": float(original_total or 0.0),
            "remaining_total": float(remaining_total or 0.0),
            "refund_total": refund_total,
        }

