# -*- coding: utf-8 -*-

import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, UserError, ValidationError
from odoo.tools import SQL


_POS_TOKEN_LOCK_NAMESPACE = 19419020


class AbSalesPosApi(models.TransientModel):
    _name = "ab_sales_pos_api"
    _description = "Sales POS API"

    @api.model
    def pos_default_employee(self):
        """Older POS assets can call this without a PIN session; do not guess the employee."""
        return False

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
    def _pos_draft_cache_key(self, cache_key=None):
        key = str(cache_key or "").strip()
        return key or "ab_sales_pos_cache_v1_%s" % self.env.uid

    @api.model
    def _pos_draft_employee(self, pos_hr_session_token=None):
        token = str(pos_hr_session_token or "").strip()
        if token and "ab_employee_access_sales_pos_session" in self.env.registry:
            session = self.env["ab_employee_access_sales_pos_api"]._get_session(
                token,
                states=["active", "locked"],
                required=False,
            )
            if session and session.service_user_id.id == self.env.uid:
                return session.employee_id
        return self.env["ab_hr_employee"]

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
            "is_service",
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
                "is_service": bool(row.get("is_service")),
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
                    line["is_service"] = flags["is_service"]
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
    def pos_promotions(self, store_id=None, lines=None, applied_program_id=None, manual_clear=False):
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
        try:
            store_id = int(store_id) if store_id else None
        except Exception:
            store_id = None

        records = self.env["ab_product"].browse(product_ids)
        products = records.read(fields_list)
        balances = records._sales_display_balances(store_id)
        for product in products:
            balance = balances.get(product["id"], 0)
            product.update(balance=balance, pos_balance=balance, pos_balance_last_sync_at=False)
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
        """Build display badges without creating or modifying a sales line."""
        payload = inventory_json or {}
        if not isinstance(payload, dict):
            payload = {}
        rows = payload.get("data") or []

        catalog = float(product.default_price or 0.0)
        quantities = {catalog: 0.0}
        today = fields.Date.to_string(fields.Date.context_today(self))
        for row in rows:
            if not isinstance(row, dict):
                continue
            expiry = str(row.get("exp_date") or "")[:10]
            if len(expiry) == 10 and expiry < today:
                continue
            try:
                price = round(float(row["price"]), 8)
                qty = float(row["qty"])
            except (KeyError, TypeError, ValueError):
                continue
            if qty > 0 and math.isfinite(qty) and math.isfinite(price):
                quantities[price] = quantities.get(price, 0.0) + qty

        if not product._pos_uses_batch_prices():
            return [{"price": max(quantities), "qty": sum(quantities.values()),
                     "is_default": True, "badge_key": "default"}]
        return [{"price": price, "qty": quantities[price], "is_default": price == catalog,
                 "badge_key": "default" if price == catalog else "price-%s" % price}
                for price in [catalog, *sorted(quantities.keys() - {catalog})]]

    @api.model
    def _pos_prepare_stock_prices(self, store, lines):
        inventory = self.env["ab_sales_inventory"]
        inventory._require_employee_stock(store, 'submit')
        product_ids = {int(vals["product_id"]) for vals in lines}
        products = self.env["ab_product"].browse(product_ids).exists()
        missing = product_ids - set(products.ids)
        if missing:
            line = next(index for index, vals in enumerate(lines, 1) if int(vals["product_id"]) in missing)
            raise UserError(_("Line %s: %s", line, _("Invalid product.")))
        products.check_access("read")
        payloads = inventory._sales_stock_payloads(store, products)
        for vals in lines:
            if (vals.get("inventory_json") or {}).get("stock_mode", "stock") not in ("stock", "shortage"):
                product = products.browse(int(vals["product_id"]))
                raise UserError(product._pos_line_message(_("Invalid payload.")))
            vals["inventory_json"] = dict(payloads[int(vals["product_id"])], **(
                {"selected_group": vals["inventory_json"]["selected_group"]}
                if "selected_group" in (vals.get("inventory_json") or {}) else {}),
                stock_mode=vals["inventory_json"].get("stock_mode", "stock"),
                allocation_version=1)
            if vals["inventory_json"]["is_service"]:
                vals.update(unavailable_reason=False, unavailable_reason_other=False)

    @api.model
    def _pos_submit_response(self, header, apply_submit=True):
        header.check_access("read")
        header._check_store_allowed()
        self.env["ab_sales_inventory"]._require_employee_stock(header.store_id, 'submit')
        if apply_submit and header.status not in ('pending', 'saved'):
            with header._submission_attempt():
                header = header._submission_attempt_records()
                header.action_submit()
                if header.status != 'pending':
                    raise ValidationError(_("The bill was not submitted."))
        elif header.status not in ('pending', 'saved') and not self.env.context.get("_ab_sales_submission_ui_v1"):
            # Older POS assets cannot interpret a non-final submission result.
            raise UserError(_("External submission needs attention. Reload POS and use Retry on the original invoice."))
        # The stock workflow queues delivery. Do not commit here: the invoice,
        # inventory, outbox and any inherited POS work must commit together.
        response = self._pos_submission_payload(header)
        if not apply_submit:
            response["recovery_header_id"] = response.pop("id")
        return response

    @api.model
    def _pos_try_token_lock(self, token):
        # Submit and draft removal serialize on the same token even before an
        # invoice exists. This transaction lock is released on commit or rollback.
        self.env.cr.execute(SQL(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, %s))",
            token, _POS_TOKEN_LOCK_NAMESPACE,
        ))
        return self.env.cr.fetchone()[0]

    @api.model
    def _pos_committed_tokens(self, tokens, check_drafts=False):
        """Read a fresh Branch snapshot while the caller owns the token locks."""
        if not tokens:
            return {}, set()
        # Odoo's request cursor may already have a repeatable-read snapshot
        # from before another request acquired and released the token lock.
        domain = fields.Domain("pos_client_token", "in", list(tokens))
        with self.env.registry.cursor() as cr:
            env = self.env(cr=cr)
            headers = env["ab_sales_header"].sudo().with_context(active_test=False).search(domain)
            retired = (env["ab_sales_pos_draft_cache"].sudo().search(
                domain & fields.Domain("state", "=", "retired"),
            ).mapped("pos_client_token") if check_drafts else ())
            return {header.pos_client_token: header.id for header in headers}, set(retired)

    @api.model
    def _pos_confirm_missing_tokens(self, tokens):
        locked = {token for token in sorted(tokens) if self._pos_try_token_lock(token)}
        committed, _retired = self._pos_committed_tokens(locked)
        return locked - committed.keys()

    @api.model
    def _pos_submission_payload(self, header):
        return {
            "id": header.id, "status": header.status,
            "eplus_serial": header.eplus_serial, "message": header.push_message or "",
            "stock_sync_state": header.sync_state if header.sales_stock_sale else False,
            "can_settle_offline": bool(header.status == "pending" and header.posted_at),
            "local_stock_queued": bool(header.sync_state == "queued" and header.posted_at),
            "stock_outstanding": bool(header.without_stock_json),
            "submission_in_progress": header.submission_phase != 'idle',
            "can_edit": header.status in ('prepending', 'rejected') and header.submission_phase == 'idle',
            "can_discard_draft": not header.line_ids and not header.eplus_serial
                and header.status in ("prepending", "rejected") and header.submission_phase == 'idle',
        }

    @api.model
    def pos_submission_status(self, tokens=None):
        tokens = {token.strip() for token in (tokens or [])
                  if isinstance(token, str) and 0 < len(token.strip()) <= 128}
        if len(tokens) > 200:
            raise UserError(_("Too many invoice tokens."))
        Header = self.env["ab_sales_header"].with_context(active_test=False)
        Header.check_access("read")
        # The elevated search is only for existence; record rules still govern
        # all returned invoice data and form access.
        headers = {header.pos_client_token: header.id for header in Header.sudo().search(
            fields.Domain("pos_client_token", "in", list(tokens)),
        )}
        allowed = Header._get_allowed_store_ids()
        result = {}
        for token, header_id in headers.items():
            header = Header.browse(header_id)
            if not header.has_access("read") or (allowed and header.store_id.id not in allowed):
                result[token] = {"status": "restricted", "message": _("You cannot access this draft bill.")}
            else:
                result[token] = self._pos_submission_payload(header)
        missing = tokens - headers.keys()
        confirmed = self._pos_confirm_missing_tokens(missing)
        for token in missing:
            result[token] = {"status": "draft", "can_edit": True} if token in confirmed else {
                "status": "checking", "submission_in_progress": True,
            }
        return result

    @api.model
    def pos_check_bill(self, token=None, store_id=None, pos_hr_session_token=None):
        """Find the original bill without submitting or synchronizing it."""
        if not isinstance(token, str) or not token.strip() or len(token.strip()) > 128 or not store_id:
            raise UserError(_("Invalid payload."))
        token = token.strip()
        self._branch_stock_employee(store_id, pos_hr_session_token, 'allow_pos_screen')
        state = self.pos_submission_status([token])[token]
        if state.get("id"):
            header = self.env["ab_sales_header"].browse(state["id"])
            if header.store_id.id != int(store_id):
                raise AccessError(_("The draft bill branch does not match its invoice."))
            state["action"] = header.action_open_form_dialog()
        return state

    @api.model
    def pos_check_draft_discard(self, drafts=None):
        """Check cache removal only; never delete or change an invoice."""
        if not isinstance(drafts, list) or len(drafts) > 200:
            raise UserError(_("Invalid payload."))
        requests = {}
        for draft in drafts:
            if not isinstance(draft, dict):
                raise UserError(_("Invalid payload."))
            token = draft.get("token")
            store_id = draft.get("store_id")
            if not isinstance(token, str) or not token.strip() or len(token) > 128 \
                    or not isinstance(store_id, int) or isinstance(store_id, bool) or store_id <= 0:
                raise UserError(_("Invalid payload."))
            token = token.strip()
            if token in requests and requests[token] != store_id:
                raise UserError(_("Invalid payload."))
            requests[token] = store_id
        result = dict.fromkeys(requests, False)
        headers = self.env["ab_sales_header"].with_context(active_test=False)
        allowed = headers._get_allowed_store_ids()
        # Elevated lookup only prevents a hidden invoice being mistaken for
        # absence. Eligibility always requires normal-user read access.
        existing = {
            header.pos_client_token: header.id
            for header in headers.sudo().search(fields.Domain("pos_client_token", "in", list(requests)))
        }
        stores = self.env["ab_store"].search(fields.Domain("id", "in", list(set(requests.values()))))
        readable_stores = set(stores.ids)
        confirmed = self._pos_confirm_missing_tokens({
            token for token, store_id in requests.items()
            if store_id in readable_stores and (not allowed or store_id in allowed) and token not in existing
        })
        for token, store_id in requests.items():
            if store_id not in readable_stores or (allowed and store_id not in allowed):
                continue
            try:
                headers.check_access("read")
                if token not in existing:
                    result[token] = token in confirmed
                    continue
                header = headers.browse(existing[token])
                header.check_access("read")
                # Include archived/hidden lines as a reason to deny removal.
                result[token] = header.store_id.id == store_id \
                    and header.status in ("prepending", "rejected", "unknown") \
                    and header.submission_phase == 'idle' \
                    and not header.eplus_serial and not header.sudo().line_ids
            except AccessError:
                pass
        return result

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
        """POS-editable line inputs, shared by initial submission and retries."""
        return {
            "product_id", "qty_str", "sell_price", "target_sell_price", "uom_id",
            "unavailable_reason", "unavailable_reason_other",
        }

    @api.model
    def _pos_editable_header_vals(self, values):
        fields_map = self.env["ab_sales_header"]._fields
        allowed = self._pos_allowed_header_fields()
        excluded = {"id", "status", "eplus_serial", "pos_client_token", "push_state", "push_message", "submission_phase",
                    "active", "create_uid", "create_date", "write_uid", "write_date"}
        return {
            name: value for name, value in (values or {}).items()
            if name in allowed and name in fields_map and name not in excluded and not name.startswith("pos_hr_")
            and not fields_map[name].readonly
        }

    @api.model
    def pos_retry(self, header_id=None, token=None, payload=None, pos_hr_session_token=None):
        self = self.with_context(_ab_sales_submission_ui_v1=True)
        header = self.env["ab_sales_header"].with_context(active_test=False).browse(int(header_id or 0)).exists()
        if not header:
            raise UserError(_("Existing invoice not found."))
        header.check_access("read")
        if not token or header.pos_client_token != str(token).strip():
            raise UserError(_("The invoice token does not match the saved invoice."))
        allowed = header._get_allowed_store_ids()
        if allowed and header.store_id.id not in allowed:
            raise UserError(_("Store %s is not allowed for sales.") % header.store_id.display_name)
        self = self.with_context(**self._authorize_sale_submission(header.store_id.id, pos_hr_session_token))
        header = header.with_env(self.env)
        if header.status in ('pending', 'saved'):
            if header.sales_stock_sale and header.sync_state == 'queued':
                header._deliver_sales_stock_now(retry=True)
            return self._pos_submission_payload(header)
        with header._submission_attempt():
            header = header._submission_attempt_records()
            if header.status in ("pending", "saved"):
                return self._pos_submission_payload(header)
            if payload and header.status in ("rejected", "prepending"):
                with self.env.cr.savepoint():
                    values = self._pos_editable_header_vals(payload.get("header") or {})
                    values.pop("store_id", None)
                    header.write(values)
                    self._pos_replace_lines(header, payload.get("lines") or [])
                    self._pos_apply_program(header, payload.get("applied_program_id"))
            return self._pos_submit_response(header.with_context(pos_submit=True))

    @api.model
    def _pos_replace_lines(self, header, lines):
        products = self.env["ab_product"].browse(list({
            int(line.get("product_id") or 0) for line in lines if line.get("product_id")
        })).exists()
        by_id = {product.id: product for product in products}
        vals_list = []
        allowed_line_fields = self._pos_allowed_line_fields()
        for line in lines:
            vals = {name: value for name, value in line.items() if name in allowed_line_fields}
            product_id = int(vals.get("product_id") or 0)
            if product_id not in by_id:
                raise UserError(_("Invalid product."))
            vals.update({"header_id": header.id, "qty_str": vals.get("qty_str") or "0"})
            vals["inventory_json"] = dict({"selected_group": line["selected_group"]} if "selected_group" in line else {},
                stock_mode=line.get("stock_mode", "stock"), allocation_version=line.get("allocation_version", 0))
            vals["uom_id"] = self._pos_line_uom_id(by_id[product_id], vals.get("uom_id"), line.get("selected_group"))
            vals_list.append(vals)
        if not vals_list:
            raise UserError(_("No lines to send."))
        self._pos_prepare_stock_prices(header.store_id, vals_list)
        header.line_ids.unlink()
        self.env["ab_sales_line"].create(vals_list)

    @api.model
    def _pos_apply_program(self, header, program_id):
        if "applied_program_ids" not in header._fields:
            return
        if isinstance(program_id, (list, tuple)):
            program_id = program_id[0] if program_id else False
        header.applied_program_ids = [(6, 0, [int(program_id)] if program_id else [])]
        if program_id and hasattr(header, "btn_apply_promotion"):
            # Existing promotion extensions accept prepending, not rejected.
            header._write_submission_state({"status": "prepending"})
            header.btn_apply_promotion()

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
        if product.only_default_sales_uom and not (isinstance(selected_group, dict) and selected_group.get('batch_id')):
            return default_uom_id

        if isinstance(uom_val, (list, tuple)):
            uom_val = uom_val[0] if uom_val else False
        try:
            uom_id = int(uom_val) if uom_val else 0
        except Exception:
            uom_id = 0
        return uom_id or default_uom_id

    @api.model
    def _authorize_sale_submission(self, store_id, token):
        session, _permissions = self._branch_stock_employee(store_id, token, 'allow_pos_screen')
        self.env['ab_employee_access_sales_pos_api']._check_service_user(session.store_id)
        session.mark_activity()
        return self.env['ab_sales_inventory']._employee_stock_context(session.store_id, 'submit')

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        """
        Create and submit a sales header from a POS payload.

        The method validates the header, handles duplicate client tokens,
        creates sales lines with default UoMs when needed, applies a promotion
        when provided, and returns the submit action or
        the created header metadata.
        """
        self._require_models("ab_sales_header", "ab_sales_line", "ab_product")
        if payload is None and kwargs:
            payload = kwargs
        if not payload or not isinstance(payload, dict):
            raise UserError(_("Invalid payload."))

        self = self.with_context(_ab_sales_submission_ui_v1=payload.get("submission_ui_version") == "1")
        header_vals = self._pos_editable_header_vals(payload.get("header") or {})
        if not header_vals.get("store_id"):
            raise UserError(_("Store is required."))
        self = self.with_context(**self._authorize_sale_submission(
            header_vals["store_id"], payload.get("pos_hr_session_token"),
        ))
        header_vals["pos_client_token"] = (payload.get("header") or {}).get("pos_client_token")
        if not header_vals.get("employee_id"):
            header_vals.pop("employee_id", None)
        line_vals = payload.get("lines") or []
        token = header_vals.get("pos_client_token")
        if not isinstance(token, str) or not token.strip() or len(token.strip()) > 128:
            raise UserError(_("POS invoice token is required."))
        token = header_vals["pos_client_token"] = token.strip()
        if not self._pos_try_token_lock(token):
            raise UserError(_("This bill is being submitted by another process. Please retry in a moment."))
        committed, retired = self._pos_committed_tokens([token], check_drafts=True)
        Header = self.env["ab_sales_header"].with_context(active_test=False)
        if token in committed:
            existing = Header.browse(committed[token]).exists()
            if not existing:
                # Odoo retries the request with a new transaction snapshot.
                raise ConcurrencyError("POS invoice committed during submission lookup")
            existing.check_access("read")
            if existing.store_id.id != int(header_vals["store_id"]):
                raise AccessError(_("The draft bill branch does not match its invoice."))
            return self._pos_submit_response(existing, apply_submit=False)
        if token in retired:
            raise UserError(_("This draft is no longer available. Refresh the draft list."))
        if not any(isinstance(line, dict) and line.get("product_id") for line in line_vals):
            raise UserError(_("No lines to send."))
        allowed_store_ids = self.env["ab_sales_header"]._get_allowed_store_ids()
        if allowed_store_ids:
            store = self.env["ab_store"].browse(int(header_vals["store_id"])).exists()
            if store and store.id not in allowed_store_ids:
                raise UserError(_("Store %s is not allowed for sales.") % (store.display_name,))
        self.env["ab_sales_header"].new(header_vals)._validate_new_customer()
        # The initial model state is only visible inside this transaction. A
        # failure rolls back the invoice and its lines rather than saving it.
        header = self.env["ab_sales_header"].create(header_vals)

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
        allowed_line_fields = self._pos_allowed_line_fields()
        for line in line_vals:
            vals = {name: value for name, value in (line or {}).items() if name in allowed_line_fields}
            if not vals.get("product_id"):
                continue
            product_id = int(vals.get("product_id"))
            vals["uom_id"] = self._pos_line_uom_id(product_by_id.get(product_id), vals.get("uom_id"),
                                                  line.get("selected_group"))
            vals["header_id"] = header.id
            vals["qty_str"] = vals.get("qty_str") or "0"
            vals["inventory_json"] = dict({"selected_group": line["selected_group"]} if "selected_group" in line else {},
                stock_mode=line.get("stock_mode", "stock"), allocation_version=line.get("allocation_version", 0))
            lines_to_create.append(vals)

        if lines_to_create:
            self._pos_prepare_stock_prices(header.store_id, lines_to_create)
            self.env["ab_sales_line"].create(lines_to_create)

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

        if hasattr(self, "_validate_pos_hr_payload"):
            hr_session = self._validate_pos_hr_payload(payload)
            header.write({
                "pos_hr_employee_id": hr_session.employee_id.id,
                "pos_hr_profile_id": hr_session._get_pos_profile().id,
                "pos_hr_role_id": hr_session.role_id.id,
                "pos_hr_shift_id": hr_session.shift_id.id,
                "pos_hr_session_id": hr_session.id,
                "pos_hr_service_user_id": hr_session.service_user_id.id,
                "pos_hr_device_uid": hr_session.device_uid or False,
                "pos_hr_device_name": hr_session.device_name or False,
                "pos_hr_device_ip": hr_session.device_ip or False,
            })
        return self._pos_submit_response(header.with_context(pos_submit=True), apply_submit=True)
