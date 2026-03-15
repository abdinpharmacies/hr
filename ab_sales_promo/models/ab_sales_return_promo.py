# -*- coding: utf-8 -*-

from math import floor

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class AbSalesReturnHeaderPromo(models.Model):
    _inherit = "ab_sales_return_header"

    def _promo_return_get_source_header(self):
        self.ensure_one()
        if not self.origin_header_id or not self.store_id:
            return self.env["ab_sales_header"]
        return self.env["ab_sales_header"].sudo().search(
            [
                ("eplus_serial", "=", int(self.origin_header_id)),
                ("store_id", "=", self.store_id.id),
            ],
            order="id desc",
            limit=1,
        )

    def _promo_return_get_program(self, source_header=False):
        self.ensure_one()
        source_header = source_header or self._promo_return_get_source_header()
        if not source_header:
            return self.env["ab_promo_program"]
        program = source_header.applied_program_ids.filtered(
            lambda p: source_header._program_is_effective(p)
        )[:1]
        program_id = getattr(program, "id", None)
        origin = getattr(program_id, "origin", None)
        if origin:
            program = self.env["ab_promo_program"].browse(int(origin))
        return program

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

    def _promo_return_group_payload(self):
        self.ensure_one()
        source_header = self._promo_return_get_source_header()
        program = self._promo_return_get_program(source_header=source_header)
        if (
            not source_header
            or not program
            or program.apply_disc_on != "cheapest_product"
            or int(program.rule_min_qty or 0) <= 1
        ):
            return {
                "source_header": source_header,
                "program": program,
                "need": 0,
                "scope_units": [],
                "groups": [],
                "tail_units": [],
                "selected_scope_gross": 0.0,
                "selected_scope_net": 0.0,
            }

        scope = source_header._program_discount_products(program)
        scope_lines = self.line_ids.filtered(
            lambda l: l.product_id
            and l.product_id in scope
            and float(l.qty_sold_source or 0.0) > 0.0
        )
        if not scope_lines:
            return {
                "source_header": source_header,
                "program": program,
                "need": int(program.rule_min_qty or 0),
                "scope_units": [],
                "groups": [],
                "tail_units": [],
                "selected_scope_gross": 0.0,
                "selected_scope_net": 0.0,
            }

        selected_by_line = {}
        sold_units = []
        for line in scope_lines:
            sold_qty_default = self._promo_return_qty_in_default_uom(line, line.qty_sold_source)
            sold_count = int(floor(sold_qty_default + 1e-8))
            if sold_count <= 0:
                continue

            selected_qty_source = float(line._qty_to_source_unit() or 0.0)
            selected_qty_default = self._promo_return_qty_in_default_uom(line, selected_qty_source)
            selected_count = min(int(floor(selected_qty_default + 1e-8)), sold_count)
            selected_by_line[line.id] = selected_count

            price_ref = self._promo_return_price_ref(source_header, line)
            for _idx in range(sold_count):
                sold_units.append(
                    {
                        "line_id": int(line.id),
                        "std_id": int(line.std_id or 0),
                        "product_id": int(line.product_id.id),
                        "product_name": line.product_id.display_name or line.product_id.name or "",
                        "price": float(price_ref or 0.0),
                        "selected": False,
                    }
                )

        sold_units.sort(
            key=lambda unit: (
                float(unit["price"] or 0.0),
                int(unit["product_id"] or 0),
                int(unit["std_id"] or 0),
                int(unit["line_id"] or 0),
            ),
            reverse=True,
        )

        for unit in sold_units:
            remaining = int(selected_by_line.get(unit["line_id"], 0) or 0)
            if remaining > 0:
                unit["selected"] = True
                selected_by_line[unit["line_id"]] = remaining - 1

        need = int(program.rule_min_qty or 0)
        full_group_units = (len(sold_units) // need) * need if need > 0 else 0
        groups = []
        for start in range(0, full_group_units, need):
            groups.append(sold_units[start:start + need])
        tail_units = sold_units[full_group_units:]

        pct = max(0.0, min(float(program.disc_percent or 0.0), 100000.0)) / 100.0
        selected_scope_gross = 0.0
        selected_scope_net = 0.0
        for group in groups:
            if not group or not all(unit["selected"] for unit in group):
                continue
            group_gross = sum(float(unit["price"] or 0.0) for unit in group)
            discount = float(group[-1]["price"] or 0.0) * pct
            selected_scope_gross += group_gross
            selected_scope_net += max(0.0, group_gross - discount)
        for unit in tail_units:
            if unit["selected"]:
                price = float(unit["price"] or 0.0)
                selected_scope_gross += price
                selected_scope_net += price

        return {
            "source_header": source_header,
            "program": program,
            "need": need,
            "scope_units": sold_units,
            "groups": groups,
            "tail_units": tail_units,
            "selected_scope_gross": selected_scope_gross,
            "selected_scope_net": selected_scope_net,
        }

    def _promo_return_validate_group_selection(self):
        self.ensure_one()
        payload = self._promo_return_group_payload()
        program = payload.get("program")
        groups = payload.get("groups") or []
        need = int(payload.get("need") or 0)
        if not program or not groups or need <= 1:
            return

        invalid_groups = []
        for index, group in enumerate(groups, start=1):
            selected_count = sum(1 for unit in group if unit.get("selected"))
            if selected_count not in (0, len(group)):
                invalid_groups.append(index)

        if not invalid_groups:
            return

        raise UserError(
            _(
                "Promotion '%(promo)s' allows returns only as full offer groups of %(need)s unit(s). "
                "Invalid partial selection in group(s): %(groups)s."
            ) % {
                "promo": program.display_name or program.name,
                "need": need,
                "groups": ", ".join(str(num) for num in invalid_groups),
            }
        )

    def _get_return_adjustments(self, cur, sth_id, total_value, net_return):
        self.ensure_one()
        adjustments = super()._get_return_adjustments(
            cur=cur,
            sth_id=sth_id,
            total_value=total_value,
            net_return=net_return,
        )
        payload = self._promo_return_group_payload()
        program = payload.get("program")
        if not program:
            return adjustments

        selected_scope_gross = float(payload.get("selected_scope_gross") or 0.0)
        selected_scope_net = float(payload.get("selected_scope_net") or 0.0)
        if selected_scope_gross <= 0.0:
            return adjustments

        adjusted_net = float(total_value or 0.0) - selected_scope_gross + selected_scope_net
        adjustments.update(
            {
                "total_bill_after_disc_delta": adjusted_net,
                "total_bill_net_delta": adjusted_net,
                "fcs_current_balance_delta": adjusted_net,
                "fh_value_delta": adjusted_net,
                "sales_return_payment_value": -adjusted_net,
            }
        )
        return adjustments

    def _validate_return(self):
        result = super()._validate_return()
        for rec in self:
            rec._promo_return_validate_group_selection()
        return result
