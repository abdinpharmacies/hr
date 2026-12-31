# -*- coding: utf-8 -*-

from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class AbSalesPosApi(models.TransientModel):
    _name = "ab_sales_pos_api"
    _description = "Sales POS API"

    @api.model
    def _pos_require_sales_session(self, pos_hr_session_token=None):
        """Accept screen-based roles while honoring explicit custom sale denial."""
        if "ab_employee_access_sales_pos_api" not in self.env.registry:
            return False
        session_api = self.env["ab_employee_access_sales_pos_api"]
        session = session_api._get_session(
            pos_hr_session_token, states=["active"], required=False,
        )
        if not session:
            raise AccessError(_("Employee POS session is missing or expired."))
        if session.service_user_id.id != self.env.uid:
            raise AccessError(_("This employee session belongs to another user."))
        profile = session._get_pos_profile()
        if not profile:
            raise AccessError(_("Employee POS profile is missing."))
        session_api._require_scoped_store(session.store_id.id, profile=profile)
        permissions = profile._effective_pos_permissions()
        if not permissions.get("allow_pos_screen") or not permissions.get("allow_sale", True):
            raise AccessError(_("Employee role does not allow sales."))
        return session

    @api.model
    @api.readonly
    def pos_all_branch_totals(self, product_ids, store_id=None, include_rows=False, pos_hr_session_token=None):
        if (not isinstance(product_ids, list) or not 0 < len(product_ids) <= 200
                or any(type(pid) is not int or pid <= 0 for pid in product_ids)
                or (store_id is not None and (type(store_id) is not int or store_id <= 0))
                or type(include_rows) is not bool):
            raise ValidationError(_("Central returned invalid balance data."))

        self.env['ab_product_balance_wizard'].check_access('read')
        if 'ab_employee_access_sales_pos_api' in self.env.registry:
            self._require_pos_operation_session(pos_hr_session_token)
        products = self.env['ab_product'].browse(list(dict.fromkeys(product_ids))).exists()
        products.check_access('read')
        # The selected store, when visible in CRM, only highlights a card.
        store = self.env['ab_store'].search(fields.Domain('id', '=', store_id), limit=1) if store_id else self.env['ab_store']
        reports = self.env['ab_sales_central_balance'].stock_reader_reports(products, store.code if store else None)
        if not include_rows:
            for report in reports.values():
                report['rows'] = []
        return reports

    @api.model
    def pos_default_employee(self):
        """
        Return the employee linked to the current user for POS defaults.

        The response contains only the employee id and display name, or
        `False` when the current user has no matching employee record.
        """
        self._require_models("ab_hr_employee")
        employee = self.env["ab_hr_employee"].sudo().search(
            [("user_id", "=", self.env.user.id)],
            limit=1,
        )
        if not employee:
            return False
        return {
            "id": employee.id,
            "name": employee.display_name or employee.name or "",
        }

    @api.model
    def _require_models(self, *model_names):
        missing = [m for m in model_names if m not in self.env.registry]
        if missing:
            raise UserError(_("Missing required models: %s") % ", ".join(missing))

    @api.model
    def _filter_vals(self, model_name, vals):
        self._require_models(model_name)
        model_fields = self.env[model_name]._fields
        return {key: value for key, value in (vals or {}).items() if key in model_fields}

    @api.model
    def _pos_allowed_header_fields(self):
        """POS-editable invoice inputs; addons extend their own fields."""
        return {
            "store_id", "description", "customer_id", "invoice_address",
            "new_customer_name", "new_customer_phone", "new_customer_address",
            "bill_customer_name", "bill_customer_phone", "bill_customer_address",
            "customer_insurance_name", "customer_insurance_number",
            "is_delivery", "employee_delivery_id", "employee_id",
        }

    @api.model
    def _pos_allowed_line_fields(self):
        """POS-editable line inputs shared by local records and branch requests."""
        return {
            "product_id", "qty_str", "sell_price", "target_sell_price", "uom_id",
            "unavailable_reason", "unavailable_reason_other",
        }

    @api.model
    def _pos_editable_header_vals(self, values):
        if (values or {}).get("is_callcenter_order"):
            raise UserError(_("The call-center origin cannot be changed."))
        fields_map = self.env["ab_sales_header"]._fields
        allowed = self._pos_allowed_header_fields()
        excluded = {"id", "status", "eplus_serial", "pos_client_token", "push_state", "push_message",
                    "active", "create_uid", "create_date", "write_uid", "write_date", "is_callcenter_order"}
        return {
            name: value for name, value in (values or {}).items()
            if name in allowed and name in fields_map and name not in excluded
            and not name.startswith(("pos_hr_", "branch_")) and not fields_map[name].readonly
        }

    @api.model
    def _pos_editable_line_vals(self, values):
        fields_map = self.env["ab_sales_line"]._fields
        allowed = self._pos_allowed_line_fields()
        return {
            name: value for name, value in (values or {}).items()
            if name in allowed and name in fields_map and not fields_map[name].readonly
        }

    @api.model
    def _pos_native_stock_intent(self, line):
        """Accept stock identity and shortage intent, never a browser stock snapshot."""
        result = {}
        if 'stock_mode' in line:
            if line['stock_mode'] not in ('stock', 'shortage'):
                raise UserError(_("Invalid stock group."))
            result['stock_mode'] = line['stock_mode']
        if 'selected_group' in line:
            group = line['selected_group']
            if (result.get('stock_mode') == 'shortage' or not isinstance(group, dict)
                    or set(group) not in ({'stock_price', 'expiry'}, {'stock_price', 'expiry', 'batch_id', 'revision'})
                    or type(group['stock_price']) not in (int, float)
                    or ('batch_id' in group and (type(group['batch_id']) is not int or group['batch_id'] <= 0
                                                or type(group['revision']) is not int or group['revision'] <= 0))):
                raise UserError(_("Invalid stock group."))
            try:
                price = float(group['stock_price'])
                expiry = group['expiry']
                if not isfinite(price) or price < 0 or (expiry is not False and (
                    not isinstance(expiry, str) or fields.Date.to_string(fields.Date.to_date(expiry)) != expiry
                )):
                    raise ValueError()
            except (ValueError, OverflowError):
                raise UserError(_("Invalid stock group.")) from None
            result['selected_group'] = dict(group)
        if result and (not isinstance(line.get('qty_str'), str) or not line['qty_str'].strip()):
            raise UserError(_("Enter a positive quantity for every item."))
        return result

    @api.model
    def _pos_submission_header_vals(self, payload):
        """Separate editable values from identity rebuilt from the active session."""
        incoming = payload.get("header") or {}
        values = self._pos_editable_header_vals(incoming)
        if values.get('customer_id'):
            client = self.env['ab_sales_branch_client']
            ids = client._sale_relation_ids(
                self.env['ab_sales_header']._fields['customer_id'], values['customer_id'], allow_inactive=True)
            customer = self.env['ab_customer'].browse(ids)
            client._sale_customer_reference(customer)
            values.update(customer_id=customer.id, new_customer_name=False,
                          new_customer_phone=False, new_customer_address=False)
        values.update(self.env['ab_sales_header'].new(values)._get_bill_customer_snapshot_vals())
        session = self._pos_require_sales_session(payload.get("pos_hr_session_token"))
        if session:
            employee = self.env["ab_hr_employee"]
            try:
                employee_id = int(values.get("employee_id") or 0)
            except (TypeError, ValueError):
                employee_id = 0
            if employee_id:
                employee = employee.sudo().browse(employee_id).exists()[:1]
            values.update(self._pos_hr_header_metadata(
                session=session,
                selected_employee=employee or session.employee_id,
                profile=session._get_pos_profile(),
                include_local_relations=not self._pos_hr_is_remote_branch_submit(),
            ))
        return values

    @api.model
    def _pos_draft_cache_key(self, cache_key=None):
        key = str(cache_key or "").strip()
        return key or "ab_sales_pos_cache_v1_%s" % self.env.uid

    @api.model
    def _pos_draft_employee(self, employee_id=None, pos_hr_session_token=None):
        employee = self.env["ab_hr_employee"]
        token = str(pos_hr_session_token or "").strip()
        if token and "ab_employee_access_sales_pos_session" in self.env.registry:
            session = self.env["ab_employee_access_sales_pos_api"]._get_session(
                token,
                states=["active", "locked"],
                required=False,
            )
            if session and session.service_user_id.id == self.env.uid:
                return session.employee_id
            return employee

        try:
            parsed_employee_id = int(employee_id or 0)
        except Exception:
            parsed_employee_id = 0
        if not parsed_employee_id:
            return employee

        if "ab_employee_access_sales_pos_session" in self.env.registry:
            return employee

        employee = self.env["ab_hr_employee"].sudo().browse(parsed_employee_id).exists()[:1]
        return employee if employee and employee.user_id == self.env.user else self.env["ab_hr_employee"]



    @api.model
    def _pos_draft_cache_with_product_pricing_flags(self, bills):
        if not isinstance(bills, list) or "ab_product" not in self.env.registry:
            return bills

        product_ids = set()
        for bill in bills:
            if not isinstance(bill, dict):
                continue
            for line in bill.get("lines") or []:
                if not isinstance(line, dict):
                    continue
                try:
                    product_id = int(line.get("product_id") or 0)
                except Exception:
                    product_id = 0
                if product_id:
                    product_ids.add(product_id)
        if not product_ids:
            return bills

        products = self.env["ab_product"].sudo().browse(list(product_ids)).exists().read([
            "is_priced",
            "only_default_sales_uom",
            "uom_id",
        ])
        uom_ids = []
        product_flags = {}
        for row in products:
            uom_val = row.get("uom_id") or False
            uom_id = uom_val[0] if isinstance(uom_val, (list, tuple)) and uom_val else False
            if uom_id:
                uom_ids.append(uom_id)
            product_flags[row["id"]] = {
                "is_priced": bool(row.get("is_priced")),
                "only_default_sales_uom": bool(row.get("only_default_sales_uom")),
                "uom_id": uom_id,
                "uom_name": uom_val[1] if isinstance(uom_val, (list, tuple)) and len(uom_val) > 1 else "",
            }
        uom_factor_by_id = {}
        if uom_ids:
            uoms = self.env["ab_product_uom"].sudo().browse(list(set(uom_ids))).read(["factor"])
            uom_factor_by_id = {int(uom["id"]): float(uom.get("factor") or 1.0) for uom in uoms}
        for bill in bills:
            if not isinstance(bill, dict):
                continue
            for line in bill.get("lines") or []:
                if not isinstance(line, dict):
                    continue
                try:
                    product_id = int(line.get("product_id") or 0)
                except Exception:
                    product_id = 0
                flags = product_flags.get(product_id)
                if flags:
                    uom_id = flags["uom_id"]
                    uom_factor = uom_factor_by_id.get(uom_id, 1.0) if uom_id else 1.0
                    line["product_is_priced"] = flags["is_priced"]
                    line["only_default_sales_uom"] = flags["only_default_sales_uom"]
                    line["default_uom_id"] = uom_id or line.get("default_uom_id") or False
                    line["default_uom_name"] = flags["uom_name"] or line.get("default_uom_name") or ""
                    line["default_uom_factor"] = uom_factor
                    if flags["only_default_sales_uom"] and uom_id:
                        line["uom_id"] = uom_id
                        line["uom_name"] = flags["uom_name"]
                        line["uom_factor"] = uom_factor
        return bills


    @api.model
    def _store_default_price(self, store_id, product):
        if not product:
            return 0.0
        try:
            store_id = int(store_id)
        except Exception:
            store_id = 0
        try:
            serial = int(product.eplus_serial or 0)
        except Exception:
            serial = 0
        if store_id and serial and "ab_sales_inventory" in self.env.registry:
            inv = self.env["ab_sales_inventory"].sudo().search([
                ("store_id", "=", store_id),
                ("product_eplus_serial", "=", serial),
            ], limit=1)
            if inv and inv.default_price:
                try:
                    return float(inv.default_price or 0.0)
                except Exception:
                    return 0.0
        try:
            return float(product.default_price or 0.0)
        except Exception:
            return 0.0

    @api.model
    def _empty_promo_payload(self, total_net_amount=0.0):
        total_net_amount = float(total_net_amount or 0.0)
        return {
            "available_programs": [],
            "applied_program_id": False,
            "applied_program_name": "",
            "selected_program_id": False,
            "selected_program_name": "",
            "promo_message": "",
            "promo_discount_amount": 0.0,
            "amount_total_after_promo": total_net_amount,
            "total_net_amount": total_net_amount,
        }

    @api.model
    def pos_promotions(self, store_id=None, lines=None, applied_program_id=None, manual_clear=False,
                       contract_id=None, total_invoice_discount=0.0, customer_id=None,
                       pos_hr_session_token=None):
        """
        Base fallback when `ab_sales_promo` is not installed.
        Returns a valid empty promo payload with net total equal to line total.
        """
        self._require_models("ab_sales_header", "ab_sales_line")
        try:
            store_id = int(store_id or 0)
        except Exception:
            store_id = 0
        if not store_id:
            return self._empty_promo_payload()

        line_commands = []
        for line in lines or []:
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
            uom_id = line.get("uom_id") or False
            if isinstance(uom_id, (list, tuple)):
                uom_id = uom_id[0] if uom_id else False
            try:
                uom_id = int(uom_id) if uom_id else False
            except Exception:
                uom_id = False
            line_commands.append(
                (0, 0, {
                    "product_id": product_id,
                    "qty_str": qty_str,
                    "sell_price": sell_price,
                    "uom_id": uom_id,
                })
            )

        if not line_commands:
            return self._empty_promo_payload()

        header = self.env["ab_sales_header"].new({
            "store_id": store_id,
            "line_ids": line_commands,
        })
        total = 0.0
        if header.line_ids:
            header.line_ids._compute_qty()
            header.line_ids._compute_amount()
            total = float(
                sum(float(line.price_subtotal or (line.qty or 0.0) * (line.sell_price or 0.0)) for line in
                    header.line_ids)
            )
        return self._empty_promo_payload(total_net_amount=total)

    @api.model
    def pos_product_details(self, store_id, product_id):
        """
        Return POS product details for a store-specific product selection.

        The payload includes balances, pricing, UoM information, available
        prices, and the rendered inventory table, with a reduced fallback
        payload when detailed inventory computation is not available.
        """
        self._require_models("ab_sales_header", "ab_sales_line", "ab_product")
        try:
            store_id = int(store_id)
            product_id = int(product_id)
        except Exception:
            raise UserError(_("Invalid store or product."))
        if not store_id or not product_id:
            raise UserError(_("Store and product are required."))

        header = self.env["ab_sales_header"].new({"store_id": store_id})
        line = self.env["ab_sales_line"].new({
            "header_id": header,
            "product_id": product_id,
            "qty_str": "1",
        })

        total_balance = 0.0
        pos_balance = 0.0
        total_balance_unavailable = True
        total_refreshed_at = False
        if "ab_sales_ui_api" in self.env.registry and line.product_id and line.product_id.eplus_serial:
            try:
                serial = int(line.product_id.eplus_serial or 0)
            except Exception:
                serial = 0
            if serial:
                snapshot = self.env['ab_sales_all_store_balance']._read_products(line.product_id)
                pos_by_serial = self.env['ab_sales_ui_api']._inventory_selected_balances_by_serial(
                    [serial], store_id)
                total_balance = float(snapshot['totals'].get(product_id, 0.0) or 0.0)
                total_balance_unavailable = product_id not in snapshot['available_product_ids']
                total_refreshed_at = snapshot['fetched_at_by_product'].get(product_id)
                pos_balance = float(pos_by_serial.get(serial, 0.0) or 0.0)

        try:
            line._recompute_inventory_json()
            line._compute_inventory_data()
            line._compute_available_prices_html()
            line._compute_inventory_table_html()
            line._compute_sell_price()
            store_default_price = self._store_default_price(store_id, line.product_id)
            line.sell_price = store_default_price
            line._compute_net_amount()

            return {
                "balance": line.balance or 0.0,
                "total_balance": total_balance,
                "total_balance_unavailable": total_balance_unavailable,
                "total_refreshed_at": total_refreshed_at,
                "pos_balance": pos_balance,
                "cost": line.cost or 0.0,
                "sell_price": store_default_price,
                "available_prices": self._available_prices_list(line),
                "inventory_json": line.inventory_json,
                "is_service": bool(line.product_id.is_service),
                "is_priced": bool(line.product_id.is_priced),
                "inventory_table_html": line.inventory_table_html or "",
                "uom_id": line.product_id.uom_id.id if line.product_id.uom_id else False,
                "uom_name": line.product_id.uom_id.name if line.product_id.uom_id else "",
                "uom_category_id": line.product_id.uom_category_id.id if line.product_id.uom_category_id else False,
                "uom_factor": line.product_id.uom_id.factor if line.product_id.uom_id else 1.0,
                "default_uom_id": line.product_id.uom_id.id if line.product_id.uom_id else False,
                "default_uom_factor": line.product_id.uom_id.factor if line.product_id.uom_id else 1.0,
                "only_default_sales_uom": bool(line.product_id.only_default_sales_uom),
                "default_price": store_default_price,
            }
        except Exception:
            balance = 0.0
            if "ab_sales_inventory" in self.env.registry:
                try:
                    serial = int(line.product_id.eplus_serial or 0) if line.product_id else 0
                except Exception:
                    serial = 0
                if serial:
                    inv = self.env["ab_sales_inventory"].sudo().search(
                        [("store_id", "=", store_id), ("product_eplus_serial", "=", serial)],
                        limit=1,
                    )
                    if inv:
                        balance = inv.balance or 0.0
            return {
                "balance": balance,
                "total_balance": total_balance,
                "total_balance_unavailable": total_balance_unavailable,
                "total_refreshed_at": total_refreshed_at,
                "pos_balance": pos_balance,
                "cost": 0.0,
                "sell_price": self._store_default_price(store_id, line.product_id),
                "available_prices": [],
                "is_service": bool(line.product_id.is_service),
                "is_priced": bool(line.product_id.is_priced),
                "inventory_table_html": "",
                "uom_id": line.product_id.uom_id.id if line.product_id.uom_id else False,
                "uom_name": line.product_id.uom_id.name if line.product_id.uom_id else "",
                "uom_category_id": line.product_id.uom_category_id.id if line.product_id.uom_category_id else False,
                "uom_factor": line.product_id.uom_id.factor if line.product_id.uom_id else 1.0,
                "default_uom_id": line.product_id.uom_id.id if line.product_id.uom_id else False,
                "default_uom_factor": line.product_id.uom_id.factor if line.product_id.uom_id else 1.0,
                "only_default_sales_uom": bool(line.product_id.only_default_sales_uom),
                "default_price": self._store_default_price(store_id, line.product_id),
            }

    @api.model
    def pos_barcode_products(self, barcode=None, store_id=None):
        """
        Return products linked to the given barcode.

        The method searches both the permanent barcode model and the temporary
        barcode model, merges the related products, reads the POS fields needed
        by the client, and adds `balance` and `pos_balance` values when store
        inventory data is available.
        """
        self._require_models("ab_product", "ab_product_barcode", "ab_product_barcode_temp")
        barcode = (barcode or "").strip()
        if not barcode:
            return []

        barcode_rows = self.env["ab_product_barcode"].search([("name", "=", barcode)])
        temp_rows = self.env["ab_product_barcode_temp"].search([("name", "=", barcode)])
        product_ids = (barcode_rows.mapped("product_ids") | temp_rows.mapped("product_ids")).ids
        if not product_ids:
            return []

        fields_list = [
            "name",
            "product_card_name",
            "code",
            "default_price",
            "is_priced",
            "allow_sell_fraction",
            "eplus_serial",
            "uom_id",
            "uom_category_id",
            "only_default_sales_uom",
        ]
        products = self.env["ab_product"].browse(product_ids).read(fields_list)
        records = self.env['ab_product'].browse(product_ids)
        snapshot = self.env['ab_sales_all_store_balance']._read_products(records)
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        selected = {}
        if store:
            self.env['ab_sales_ui_api']._inventory_balance_store_ids(store.id)
            selected = self.env['ab_sales_inventory']._product_sync_metadata(store, records)
        for product in products:
            product_id = product['id']
            product['balance'] = snapshot['totals'].get(product_id, 0.0)
            product['total_balance_unavailable'] = product_id not in snapshot['available_product_ids']
            product['total_refreshed_at'] = snapshot['fetched_at_by_product'].get(product_id)
            product['pos_balance'] = selected.get(product_id, {}).get('balance')
        return products

    @api.model
    def pos_link_barcode_temp(self, barcode=None, product_ids=None):
        """
        Create or update a temporary barcode to product mapping.

        Existing temporary mappings are replaced with the provided product ids.
        When no products are supplied, an existing mapping is cleared and a new
        one is not created.
        """
        self._require_models("ab_product", "ab_product_barcode_temp")
        barcode = (barcode or "").strip()
        if not barcode:
            raise UserError(_("Barcode is required."))
        ids = []
        for pid in product_ids or []:
            try:
                pid = int(pid)
            except Exception:
                pid = 0
            if pid:
                ids.append(pid)
        products = self.env["ab_product"].browse(list(set(ids))).exists() if ids else self.env["ab_product"]
        Barcode = self.env["ab_product_barcode_temp"]
        record = Barcode.search([("name", "=", barcode)], limit=1)
        if record:
            if products:
                record.write({"product_ids": [(6, 0, products.ids)]})
            else:
                record.write({"product_ids": [(5, 0, 0)]})
        else:
            if not products:
                return {
                    "id": False,
                    "product_ids": [],
                }
            record = Barcode.create({
                "name": barcode,
                "product_ids": [(6, 0, products.ids)],
            })
        return {
            "id": record.id,
            "product_ids": record.product_ids.ids,
        }

    @api.model
    def pos_barcode_temp_products(self, barcode=None):
        """
        Return products linked to a temporary barcode entry.

        The result is a lightweight list of product names and codes used by the
        POS client when a barcode exists only in the temporary mapping table.
        """
        self._require_models("ab_product", "ab_product_barcode_temp")
        barcode = (barcode or "").strip()
        if not barcode:
            return []

        Barcode = self.env["ab_product_barcode_temp"]
        record = Barcode.search([("name", "=", barcode)], limit=1)
        if not record:
            return []
        return record.product_ids.read(["display_name", "name", "code"])

    @api.model
    def _available_prices_list(self, line):
        if not line or not line.product_id:
            return []

        return self._available_prices_from_inventory(line.product_id, line.inventory_json)

    @api.model
    def _available_prices_from_inventory(self, product, inventory_json):
        """Build display badges by stock price and expiry without editing the line."""
        payload = inventory_json or {}
        if not isinstance(payload, dict):
            payload = {}
        rows = payload.get("data") or []
        if payload.get("stock_group_version") == 2:
            return payload["stock_options"]
        if payload.get("sales_stock_groups") and not product.is_service:
            return self._pos_stock_group_badges(product, rows)

        price_qty = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            price = row.get("price")
            qty = row.get("qty") or 0.0
            if price is None:
                continue
            try:
                price = round(float(price), 8)
                qty = float(qty)
            except (TypeError, ValueError):
                continue
            if not isfinite(price) or not isfinite(qty) or qty < 0.01:
                continue
            key = (price, row.get("exp_date") or "")
            price_qty[key] = price_qty.get(key, 0.0) + qty

        default_price = round(float(product.default_price or 0.0), 8)
        if not any(price == default_price for price, _expiry in price_qty):
            price_qty[default_price, ""] = 0.0

        items = [
            {
                "price": price,
                "qty": price_qty[price, expiry],
                "exp_date": expiry or False,
                "is_default": price == default_price,
                "badge_key": f"price-{price}:{expiry}",
            }
            for price, expiry in sorted(price_qty, key=lambda key: (key[0] != default_price, key))
        ]

        if not product.is_priced and items:
            highest_price = max(float(item.get("price") or 0.0) for item in items)
            for item in items:
                item["price"] = highest_price

        return items

    @api.model
    def _pos_stock_group_badges(self, product, rows):
        groups = {}
        for row in rows:
            if row['qty'] <= 0:
                continue
            key = (round(row['branch_price'], 8), row['exp_date'] or '')
            if key not in groups:
                groups[key] = [round(row['price'], 8), 0.0]
            groups[key][1] += row['qty']

        default = round(product.default_price or 0.0, 8)
        if not groups:
            return [dict(price=default, qty=0.0, is_default=True, badge_key='default')]

        highest = max(price for price, _qty in groups.values())
        badges = []
        for (stock_price, expiry), (price, qty) in sorted(groups.items()):
            if not product.is_priced:
                prices = [max(default, highest)]
            else:
                prices = [price, default] if price == highest and default > highest else [price]
            for billed in prices:
                badges.append(dict(price=billed, qty=qty, exp_date=expiry or False,
                                   group=dict(stock_price=stock_price, expiry=expiry or False),
                                   is_default=billed == default, badge_key=f'{billed}:{stock_price}:{expiry}'))
        return badges

    @api.model
    def _pos_fill_inventory_json_for_price_validation(self, header, vals_list):
        """Read authoritative branch prices before create runs line constraints."""
        header.ensure_one()
        lines = self.env["ab_sales_line"]
        for vals in vals_list:
            lines += self.env["ab_sales_line"].new({
                "header_id": header.id,
                "product_id": int(vals["product_id"]),
                "qty_str": vals.get("qty_str") or "1",
                "sell_price": vals.get("sell_price") or 0.0,
                "uom_id": vals.get("uom_id") or False,
                "inventory_json": {},
            })

        # The branch adapter groups by store and batches product serials. Never
        # trust browser snapshots or turn a failed stock read into default prices.
        lines._recompute_inventory_json()
        for vals, line in zip(vals_list, lines):
            intent = {key: vals.pop(key) for key in ('selected_group', 'stock_mode') if key in vals}
            vals["inventory_json"] = dict(line.inventory_json or {}, **intent)
        return vals_list

    @api.model
    def _fill_lines_balance_from_offline(self, header):
        if not header or not header.store_id:
            return
        if "ab_sales_ui_api" not in self.env.registry:
            return

        serials = []
        for line in header.line_ids:
            payload = line.inventory_json or {}
            if isinstance(payload, dict) and payload.get("data"):
                continue
            serial = int(line.product_id.eplus_serial or 0) if line.product_id else 0
            if serial:
                serials.append(serial)
        if not serials:
            return

        pos_balances = self.env["ab_sales_ui_api"]._inventory_selected_balances_by_serial(
            serials, header.store_id.id
        )
        for line in header.line_ids:
            payload = line.inventory_json or {}
            if isinstance(payload, dict) and payload.get("data"):
                continue
            serial = int(line.product_id.eplus_serial or 0) if line.product_id else 0
            if not serial:
                continue
            balance = float(pos_balances.get(serial, 0.0) or 0.0)
            line.inventory_json = {
                "data": [{
                    "product_eplus_serial": serial,
                    "qty": balance,
                    "price": line.sell_price or line.product_id.default_price or 0.0,
                    "cost": 0.0,
                }],
            }

    @api.model
    def _pos_submit_response(self, header, apply_submit=True):
        if not header:
            return {}
        if apply_submit:
            # Persist the local bill first so a later remote timeout does not
            # erase the Odoo record for the same transaction.
            self.env.cr.commit()
            action = header.action_submit()
            if isinstance(action, dict) and action.get("type"):
                action["pos_header_id"] = header.id
                return action
        return {
            "id": header.id,
            "status": header.status,
            "eplus_serial": header.eplus_serial,
        }

    @api.model
    def _pos_remote_submit_response(self, header, duplicate_token=False, message=None):
        header = header.exists()
        if not header:
            return {
                "remote_callcenter": True,
                "duplicate_token": bool(duplicate_token),
                "branch_header_id": 0,
                "remote_header_id": 0,
                "status": "",
                "eplus_serial": 0,
                "message": message or _("Remote invoice was not found."),
            }

        customer_name = (
            header.customer_id.display_name
            if header.customer_id
            else header.bill_customer_name
                 or header.new_customer_name
                 or ""
        )
        customer_phone = (
            header.customer_phone
            or header.customer_mobile
            or header.bill_customer_phone
            or header.new_customer_phone
            or ""
        )
        customer_address = (
            header.customer_address
            or header.bill_customer_address
            or header.new_customer_address
            or ""
        )
        if header.is_callcenter_order:
            customer_name = header.bill_customer_name or customer_name
            customer_phone = header.bill_customer_phone or customer_phone
            customer_address = header.bill_customer_address or customer_address

        response = {
            "remote_callcenter": True,
            "duplicate_token": bool(duplicate_token),
            "branch_header_id": int(header.id or 0),
            "remote_header_id": int(header.id or 0),
            "status": header.status or "",
            "eplus_serial": int(header.eplus_serial or 0),
            "message": message or _("Remote branch invoice created."),
        }
        if duplicate_token:
            response["existing_header"] = {
                "id": int(header.id or 0),
                "eplus_serial": int(header.eplus_serial or 0),
                "status": header.status or "",
                "store": {
                    "id": int(header.store_id.id or 0) if header.store_id else 0,
                    "name": header.store_id.display_name if header.store_id else "",
                    "code": header.store_id.code if header.store_id else "",
                },
                "customer": {
                    "name": customer_name,
                    "phone": customer_phone,
                    "address": customer_address,
                    "code": header.customer_code or "",
                },
                "create_date": fields.Datetime.to_string(header.create_date) if header.create_date else "",
                "totals": {
                    "total_price": float(header.total_price or 0.0),
                    "total_net_amount": float(header.total_net_amount or 0.0),
                    "number_of_products": int(header.number_of_products or len(header.line_ids)),
                },
                "line_count": int(len(header.line_ids)),
            }
        return response

    @api.model
    def _pos_unavailable_action(self, header):
        return None

    @api.model
    def _pos_existing_header_action(self, header):
        return {
            "type": "ir.actions.act_window",
            "name": _("Sales Header"),
            "res_model": "ab_sales_header",
            "view_mode": "form",
            "res_id": header.id,
            "pos_header_id": header.id,
        }

    @api.model
    def _pos_existing_header_payload(self, header, max_lines=12):
        header = header.exists()
        if not header:
            return {
                "duplicate_token": True,
                "message": _("Existing invoice not found."),
                "existing_header": {},
            }

        lines = header.line_ids.sorted(key=lambda l: l.id)[:max_lines]
        line_items = []
        for line in lines:
            product = line.product_id
            line_items.append({
                "id": line.id,
                "product_name": product.display_name if product else "",
                "product_code": line.product_code or (product.code if product else ""),
                "qty": line.qty or 0.0,
                "qty_str": line.qty_str or "",
                "uom_name": line.uom_id.name if line.uom_id else "",
                "sell_price": line.sell_price or 0.0,
                "net_amount": line.net_amount or 0.0,
            })

        customer_name = (
            header.customer_id.display_name
            if header.customer_id
            else header.bill_customer_name
                 or header.new_customer_name
                 or ""
        )
        customer_phone = (
                header.customer_phone
                or header.customer_mobile
                or header.bill_customer_phone
                or header.new_customer_phone
                or ""
        )
        customer_address = (
                header.customer_address
                or header.bill_customer_address
                or header.new_customer_address
                or ""
        )

        if header.is_callcenter_order:
            customer_name = header.bill_customer_name or customer_name
            customer_phone = header.bill_customer_phone or customer_phone
            customer_address = header.bill_customer_address or customer_address

        return {
            "duplicate_token": True,
            "message": _("An invoice already exists with the same token."),
            "existing_header": {
                "id": header.id,
                "eplus_serial": header.eplus_serial or 0,
                "status": header.status or "",
                "store": {
                    "id": header.store_id.id if header.store_id else False,
                    "name": header.store_id.display_name if header.store_id else "",
                    "code": header.store_id.code if header.store_id else "",
                },
                "customer": {
                    "name": customer_name,
                    "phone": customer_phone,
                    "address": customer_address,
                    "code": header.customer_code or "",
                },
                "totals": {
                    "total_price": header.total_price or 0.0,
                    "total_net_amount": header.total_net_amount or 0.0,
                    "number_of_products": header.number_of_products or len(header.line_ids),
                },
                "line_count": len(header.line_ids),
                "lines_truncated": len(header.line_ids) > len(line_items),
                "lines": line_items,
                "create_date": header.create_date,
            },
        }

    @api.model
    def _pos_line_uom_id(self, product, uom_val=False, selected_group=None):
        if not product:
            return False

        default_uom_id = product.uom_id.id if product.uom_id else False
        if product.only_default_sales_uom and not (selected_group or {}).get('batch_id'):
            return default_uom_id

        if isinstance(uom_val, (list, tuple)):
            uom_val = uom_val[0] if uom_val else False
        try:
            uom_id = int(uom_val) if uom_val else 0
        except Exception:
            uom_id = 0
        return uom_id or default_uom_id

    @api.model
    def _pos_apply_payload_promotion(self, header, payload):
        applied_program_id = payload.get("applied_program_id")
        if applied_program_id and "applied_program_ids" in header._fields:
            if isinstance(applied_program_id, (list, tuple)) and applied_program_id:
                applied_program_id = applied_program_id[0]
            try:
                promo_id = int(applied_program_id)
            except Exception:
                promo_id = 0
            if promo_id:
                header.applied_program_ids = [(6, 0, [promo_id])]
                if hasattr(header, "btn_apply_promotion"):
                    header.btn_apply_promotion()

    @api.model
    def _pos_create_prepending_header_from_payload(self, payload):
        self._require_models("ab_sales_header", "ab_sales_line", "ab_product")

        incoming = payload.get("header") or {}
        if incoming.get("is_callcenter_order"):
            raise UserError(_("The call-center origin cannot be changed."))
        line_vals = payload.get("lines") or []
        token = str(incoming.get("pos_client_token") or "").strip()
        on_existing_token = (payload.get("on_existing_token") or "").strip().lower()
        if token:
            existing = self.env["ab_sales_header"].with_context(active_test=False).search([("pos_client_token", "=", token)], limit=1)
            if existing:
                if not existing.active:
                    raise UserError(_("This invoice is archived. Create a new draft instead of resubmitting it."))
                return existing, True, on_existing_token
        # Existing attempts replay their frozen identity even after the session expires.
        header_vals = self._pos_submission_header_vals(payload)
        header_vals["status"] = "prepending"
        if not header_vals.get("employee_id"):
            header_vals.pop("employee_id", None)
        if token:
            header_vals["pos_client_token"] = token
        if not header_vals.get("store_id"):
            raise UserError(_("Store is required."))
        allowed_store_ids = self.env["ab_sales_header"]._get_allowed_store_ids()
        store = self.env["ab_store"].browse(int(header_vals["store_id"])).exists()
        if store and store.id not in allowed_store_ids:
            raise UserError(_("Store %s is not allowed for sales.") % (store.display_name,))
        self.env["ab_sales_header"].new(header_vals)._validate_new_customer()
        try:
            with self.env.cr.savepoint():
                Header = self.env["ab_sales_header"]
                header = (Header._create_callcenter_order(header_vals))
        except (UserError, ValidationError):
            raise
        except Exception:
            if token:
                existing = self.env["ab_sales_header"].with_context(active_test=False).search([("pos_client_token", "=", token)], limit=1)
                if existing:
                    if not existing.active:
                        raise UserError(_("This invoice is archived. Create a new draft instead of resubmitting it."))
                    return existing, True, on_existing_token
            raise

        product_ids = []
        for line in line_vals:
            try:
                pid = int((line or {}).get("product_id") or 0)
            except Exception:
                pid = 0
            if pid:
                product_ids.append(pid)
        products = self.env["ab_product"].browse(list(set(product_ids))).exists() if product_ids else self.env[
            "ab_product"]
        product_by_id = {product.id: product for product in products}

        lines_to_create = []
        for line in line_vals:
            vals = self._pos_editable_line_vals(line)
            if not vals.get("product_id"):
                continue
            product_id = int(vals.get("product_id"))
            intent = self._pos_native_stock_intent(line)
            vals["uom_id"] = self._pos_line_uom_id(
                product_by_id.get(product_id), vals.get("uom_id"), intent.get('selected_group'))
            vals.update(intent)
            vals["header_id"] = header.id
            vals["qty_str"] = vals.get("qty_str") or "1"
            lines_to_create.append(vals)

        if lines_to_create:
            self._pos_fill_inventory_json_for_price_validation(header, lines_to_create)
            self.env["ab_sales_line"].create(lines_to_create)

        self._pos_apply_payload_promotion(header, payload)
        return header, False, on_existing_token


    @api.model
    def pos_submit(self, payload=None, **kwargs):
        """
        Create and submit a sales header from a POS payload.

        The method validates the header, handles duplicate client tokens,
        creates sales lines with default UoMs when needed, applies a promotion
        when provided, fills offline balances, and returns the submit action or
        the created header metadata.
        """
        if payload is None and kwargs:
            payload = kwargs
        if not payload or not isinstance(payload, dict):
            raise UserError(_("Invalid payload."))

        return self._pos_submit_to_branch_rpc(payload)
