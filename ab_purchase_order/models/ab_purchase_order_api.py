from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError


class AbPurchaseOrderApi(models.TransientModel):
    _name = "ab_purchase_order_api"
    _description = "Ab Purchase Order API"

    create_date = fields.Datetime(readonly=True)

    @api.model
    def _order_model(self):
        return self.env["ab_purchase_order"]

    @api.model
    def _current_user_recent_orders(self):
        orders = self.env["ab_purchase_order"].search(
            [("user_id", "=", self.env.user.id)],
            limit=20,
        )
        return [
            {
                "id": order.id,
                "name": order.name,
                "state": order.state,
                "analysis_date": fields.Date.to_string(order.analysis_date)
                if order.analysis_date
                else False,
                "store_count": order.store_count,
                "total_selected_qty": order._round_qty(order.total_selected_qty),
                "write_date": fields.Datetime.to_string(order.write_date)
                if order.write_date
                else False,
            }
            for order in orders
        ]

    @api.model
    def _available_stores(self):
        domain = self._order_model()._purchase_store_domain()
        stores = self.env["ab_store"].search(domain)
        return [
            {
                "id": store.id,
                "name": store.name,
                "code": store.code or "",
            }
            for store in stores
        ]

    @api.model
    def _get_or_create_order(self, order_id=None):
        Order = self.env["ab_purchase_order"]
        if order_id:
            order = Order.browse(int(order_id)).exists()
            if not order:
                raise UserError(_("Purchase order not found."))
            return order
        order = Order.search(
            [
                ("user_id", "=", self.env.user.id),
                ("state", "=", "draft"),
            ],
            limit=1,
        )
        if order:
            return order
        return Order.create({})

    @api.model
    def _planner_payload(self, order):
        return {
            "order": order._serialize_for_ui(),
            "stores": self._available_stores(),
            "recent_orders": self._current_user_recent_orders(),
            "current_user_id": self.env.user.id,
            "current_user_name": self.env.user.name,
        }

    @api.model
    def planner_bootstrap(self, order_id=None):
        order = self._get_or_create_order(order_id=order_id)
        return self._planner_payload(order)

    @api.model
    def new_order(self):
        order = self.env["ab_purchase_order"].create({})
        return self._planner_payload(order)

    @api.model
    def load_order(self, order_id):
        order = self._get_or_create_order(order_id=order_id)
        return self._planner_payload(order)

    @api.model
    def _normalize_store_ids(self, store_ids):
        ids = []
        for value in store_ids or []:
            try:
                value = int(value)
            except Exception:
                continue
            if value > 0 and value not in ids:
                ids.append(value)
        return ids

    @api.model
    def _profile_map(self, product_ids):
        profiles = self.env["ab_purchase_order_user_profile"].search(
            [
                ("user_id", "=", self.env.user.id),
                ("product_id", "in", list(product_ids)),
            ]
        )
        return {profile.product_id.id: profile for profile in profiles}

    @api.model
    def _analysis_rows(self, store_ids, analysis_days, analysis_date):
        Order = self._order_model()
        if not store_ids:
            return []

        analysis_days = int(analysis_days or 0) or 30
        if analysis_days <= 0:
            raise UserError(_("Analysis days must be greater than zero."))

        end_date = fields.Date.to_date(analysis_date or fields.Date.context_today(self))
        start_date = end_date - timedelta(days=analysis_days - 1)
        start_dt = datetime.combine(start_date, time.min)
        end_dt = datetime.combine(end_date, time.max)

        sales_groups = self.env["ab_sales_line"].read_group(
            [
                ("header_id.store_id", "in", store_ids),
                ("header_id.status", "in", ["saved", "pending"]),
                ("product_id.allow_purchase", "=", True),
                ("create_date", ">=", fields.Datetime.to_string(start_dt)),
                ("create_date", "<=", fields.Datetime.to_string(end_dt)),
            ],
            ["qty:sum"],
            ["product_id"],
            lazy=False,
        )
        sales_by_product = {
            group["product_id"][0]: Order._round_qty(group.get("qty", 0.0))
            for group in sales_groups
            if group.get("product_id")
        }

        product_ids = list(sales_by_product)
        if not product_ids:
            return []

        products = self.env["ab_product"].search(
            [
                ("id", "in", product_ids),
                ("allow_purchase", "=", True),
            ]
        )
        product_by_id = {product.id: product for product in products}
        product_serials = [serial for serial in products.mapped("eplus_serial") if serial]

        balance_by_serial = {}
        if product_serials:
            balance_groups = self.env["ab_sales_inventory"].read_group(
                [
                    ("store_id", "in", store_ids),
                    ("product_eplus_serial", "in", product_serials),
                ],
                ["balance:sum"],
                ["product_eplus_serial"],
                lazy=False,
            )
            balance_by_serial = {
                group["product_eplus_serial"]: Order._round_qty(group.get("balance", 0.0))
                for group in balance_groups
                if group.get("product_eplus_serial") is not False
            }

        profile_map = self._profile_map(product_ids)
        line_rows = []
        for product_id, sales_qty in sales_by_product.items():
            product = product_by_id.get(product_id)
            if not product:
                continue
            balance = Order._round_qty(balance_by_serial.get(product.eplus_serial, 0.0))
            need_qty = Order._round_qty(max(sales_qty - balance, 0.0))

            profile = profile_map.get(product.id)
            if profile and profile.last_total_qty > 0:
                default_qty = Order._round_qty(profile.last_total_qty)
            else:
                default_qty = need_qty

            line_rows.append(
                {
                    "product_id": product.id,
                    "base_code": Order._normalize_base_code(False, product_id=product.id),
                    "sales_qty": sales_qty,
                    "balance": balance,
                    "need_qty": need_qty,
                    "suggested_qty": default_qty,
                    "selected_qty": default_qty,
                }
            )

        line_rows.sort(key=lambda row: row["product_id"])
        return line_rows

    @api.model
    def _replace_snapshot(self, order, line_rows):
        if order.state != "draft":
            raise UserError(_("Only draft purchase orders can be analyzed."))

        order.line_ids.with_context(skip_summary_sync=True).unlink()
        for row in line_rows:
            self.env["ab_purchase_order_line"].with_context(skip_summary_sync=True).create(
                {
                    "order_id": order.id,
                    "product_id": row["product_id"],
                    "base_code": order._normalize_base_code(
                        row.get("base_code"), product_id=row["product_id"]
                    ),
                    "sales_qty": row["sales_qty"],
                    "balance": row["balance"],
                    "need_qty": row["need_qty"],
                    "suggested_qty": row["suggested_qty"],
                    "selected_qty": row["selected_qty"],
                }
            )
        order._rebuild_summaries_from_lines()

    @api.model
    def analyze_order(
        self, order_id, store_ids=None, analysis_days=None, analysis_date=None
    ):
        order = self._get_or_create_order(order_id=order_id)
        store_ids = self._normalize_store_ids(store_ids or order.store_ids.ids)
        analysis_days = int(analysis_days or order.analysis_days or 30)
        analysis_date = fields.Date.to_date(
            analysis_date or order.analysis_date or fields.Date.context_today(self)
        )
        order.write(
            {
                "analysis_days": analysis_days,
                "analysis_date": analysis_date,
                "store_ids": [Command.set(store_ids)],
            }
        )
        line_rows = self._analysis_rows(store_ids, analysis_days, analysis_date)
        self._replace_snapshot(order, line_rows)
        return self._planner_payload(order)

    @api.model
    def _sync_profiles(self, order):
        profiles = self.env["ab_purchase_order_user_profile"]
        line_by_product = {line.product_id.id: line for line in order.line_ids if line.product_id}
        existing_profiles = {
            profile.product_id.id: profile
            for profile in profiles.search(
                [
                    ("user_id", "=", self.env.user.id),
                    ("product_id", "in", list(line_by_product.keys())),
                ]
            )
        }
        for product_id, line in line_by_product.items():
            profile = existing_profiles.get(product_id)
            if not profile:
                profile = profiles.create(
                    {
                        "user_id": self.env.user.id,
                        "product_id": product_id,
                    }
                )
            commands = [Command.clear()]
            if line.selected_qty > 0:
                commands.append(
                    Command.create(
                        {
                            "product_id": product_id,
                            "qty": line.selected_qty,
                        }
                    )
                )
            profile.write({"line_ids": commands})

    @api.model
    def _log_changes(self, order, old_summary_qty, old_line_qty):
        change_vals = []
        new_summary_qty = {summary.base_code: float(summary.selected_qty or 0.0) for summary in order.summary_ids}
        all_base_codes = set(old_summary_qty.keys()) | set(new_summary_qty.keys())
        for base_code in sorted(all_base_codes):
            old_qty = float(old_summary_qty.get(base_code, 0.0) or 0.0)
            new_qty = float(new_summary_qty.get(base_code, 0.0) or 0.0)
            if not order._qty_changed(old_qty, new_qty):
                continue
            sample_line = order.line_ids.filtered(lambda line: line.base_code == base_code)[:1]
            product = sample_line.product_id if sample_line else order.line_ids[:1].product_id
            if not product:
                continue
            change_vals.append(
                {
                    "order_id": order.id,
                    "user_id": self.env.user.id,
                    "change_level": "summary",
                    "base_code": base_code,
                    "product_id": product.id,
                    "product_code": product.code or str(product.id),
                    "product_name": product.name or "",
                    "old_qty": old_qty,
                    "new_qty": new_qty,
                }
            )

        for line in order.line_ids:
            old_qty = float(old_line_qty.get(line.id, line.suggested_qty) or 0.0)
            new_qty = float(line.selected_qty or 0.0)
            if not order._qty_changed(old_qty, new_qty):
                continue
            change_vals.append(
                {
                    "order_id": order.id,
                    "user_id": self.env.user.id,
                    "change_level": "line",
                    "base_code": line.base_code,
                    "product_id": line.product_id.id,
                    "product_code": line.product_code or str(line.product_id.id),
                    "product_name": line.name or "",
                    "old_qty": old_qty,
                    "new_qty": new_qty,
                }
            )

        if change_vals:
            self.env["ab_purchase_order_change"].create(change_vals)

    @api.model
    def save_order(
        self, order_id, store_ids=None, analysis_days=None, analysis_date=None, lines=None
    ):
        order = self._get_or_create_order(order_id=order_id)
        if order.state != "draft":
            raise UserError(_("Only draft purchase orders can be edited."))

        store_ids = self._normalize_store_ids(store_ids or order.store_ids.ids)
        analysis_days = int(analysis_days or order.analysis_days or 30)
        analysis_date = fields.Date.to_date(
            analysis_date or order.analysis_date or fields.Date.context_today(self)
        )

        old_summary_qty = {summary.base_code: summary.selected_qty for summary in order.summary_ids}
        old_line_qty = {line.id: line.selected_qty for line in order.line_ids}
        line_payload_map = {}
        for row in lines or []:
            try:
                row_id = int(row.get("id"))
            except Exception:
                continue
            line_payload_map[row_id] = row

        for line in order.line_ids:
            payload = line_payload_map.get(line.id, {})
            vals = {
                "selected_qty": order._round_qty(payload.get("selected_qty", line.selected_qty)),
            }
            if "base_code" in payload:
                vals["base_code"] = order._normalize_base_code(
                    payload.get("base_code"), product_id=line.product_id.id
                )
            line.with_context(skip_summary_sync=True).write(vals)

        order._rebuild_summaries_from_lines()
        order.write(
            {
                "analysis_days": analysis_days,
                "analysis_date": analysis_date,
                "store_ids": [Command.set(store_ids)],
            }
        )
        self._log_changes(order, old_summary_qty, old_line_qty)
        self._sync_profiles(order)
        return self._planner_payload(order)

    @api.model
    def confirm_order(self, order_id):
        order = self._get_or_create_order(order_id=order_id)
        order.action_confirm()
        return self._planner_payload(order)
