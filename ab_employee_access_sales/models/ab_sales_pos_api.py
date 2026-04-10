from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesPosApi(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    @api.model
    def _price_delta_percent(self, default_price, sell_price):
        default_value = float(default_price or 0.0)
        sell_value = float(sell_price or 0.0)
        if default_value <= 0:
            return 0.0
        if sell_value >= default_value:
            return 0.0
        return ((default_value - sell_value) / default_value) * 100.0

    @api.model
    def _approval_tokens_from_payload(self, payload):
        tokens = payload.get("pos_hr_approval_tokens") or []
        if isinstance(tokens, str):
            tokens = [tokens]
        return [str(token or "").strip() for token in tokens if str(token or "").strip()]

    @api.model
    def _validate_pos_hr_payload(self, payload):
        session_token = str(payload.get("pos_hr_session_token") or "").strip()
        if not session_token:
            raise UserError(_("Employee POS session is required."))

        session_api = self.env["ab_employee_access_sales_pos_api"]
        session = session_api._get_session(session_token, states=["active"])

        header_payload = payload.get("header") or {}
        try:
            store_id = int(header_payload.get("store_id") or 0)
        except Exception:
            store_id = 0
        if not store_id:
            raise UserError(_("Store is required."))
        if session.store_id.id != store_id:
            target_store = session_api._get_store(store_id, required=True)
            session_api._check_service_user(target_store)
            profile = session._get_pos_profile()
            if not profile or not profile._is_store_allowed_for_pos(target_store):
                raise UserError(_("Employee session does not match the selected store."))
            session.write({"store_id": target_store.id})

        profile = session._get_pos_profile()
        if not profile:
            raise UserError(_("Employee POS profile is missing."))
        employee = session.employee_id
        permissions = profile._effective_pos_permissions()
        if not permissions.get("allow_sale"):
            raise UserError(_("Employee is not allowed to perform sale operations."))

        approval_tokens = self._approval_tokens_from_payload(payload)
        approval_records = session_api._approval_records(
            session,
            operation_types=["discount", "price_change"],
            tokens=approval_tokens,
        )
        approval_types = set(approval_records.mapped("operation_type"))

        products_by_id = {}
        for line in payload.get("lines") or []:
            try:
                product_id = int((line or {}).get("product_id") or 0)
            except Exception:
                product_id = 0
            if not product_id:
                continue
            if product_id not in products_by_id:
                products_by_id[product_id] = self.env["ab_product"].browse(product_id).exists()

        allow_discount_direct = bool(permissions.get("allow_discount") or permissions.get("allow_change_price"))
        allow_price_direct = bool(permissions.get("allow_change_price"))
        direct_discount_limit = float(permissions.get("discount_percent_limit") or 0.0)
        manager_discount_limit = float(permissions.get("discount_percent_with_manager_limit") or 0.0)

        for line in payload.get("lines") or []:
            product = products_by_id.get(int((line or {}).get("product_id") or 0))
            if not product:
                continue
            sell_price = float((line or {}).get("sell_price") or 0.0)
            default_price = float(self._store_default_price(store_id, product) or 0.0)
            changed = abs(sell_price - default_price) > 0.0001
            if not changed:
                continue

            if sell_price > default_price and not allow_price_direct:
                if not (permissions.get("require_manager_for_price_change") and "price_change" in approval_types):
                    raise UserError(
                        _("Changing product price requires manager approval for %s.") % (product.display_name,))
                continue

            discount_percent = self._price_delta_percent(default_price, sell_price)
            if discount_percent <= direct_discount_limit and allow_discount_direct:
                continue
            if discount_percent <= manager_discount_limit and {"discount", "price_change"} & approval_types:
                continue
            if discount_percent > manager_discount_limit:
                raise UserError(
                    _(
                        "Discount %.2f%% on %s exceeds the maximum allowed %.2f%%."
                    )
                    % (discount_percent, product.display_name, manager_discount_limit)
                )
            raise UserError(_("Discount on %s requires manager approval.") % (product.display_name,))

        session.mark_activity()
        return session, approval_records

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        if payload is None and kwargs:
            payload = kwargs
        payload = dict(payload or {})
        session, approval_records = self._validate_pos_hr_payload(payload)

        header_payload = dict(payload.get("header") or {})
        selected_employee = self.env["ab_hr_employee"]
        try:
            selected_employee_id = int(header_payload.get("employee_id") or 0)
        except Exception:
            selected_employee_id = 0
        if selected_employee_id:
            selected_employee = self.env["ab_hr_employee"].sudo().browse(selected_employee_id).exists()[:1]
        if not selected_employee:
            selected_employee = session.employee_id
        header_payload["employee_id"] = selected_employee.id
        payload["header"] = header_payload

        try:
            result = super().pos_submit(payload=payload)
        except Exception as exc:
            self.env["ab_employee_access_sales_pos_api"]._log_operation(
                "sale_submit",
                session.employee_id,
                profile=session._get_pos_profile(),
                session=session,
                status="error",
                details={"message": str(exc)},
            )
            raise

        header_id = result.get("pos_header_id") or result.get("id") if isinstance(result, dict) else False
        header = self.env["ab_sales_header"].sudo().browse(int(header_id or 0)).exists() if header_id else False
        if header:
            header.write({
                "employee_id": selected_employee.id,
                "pos_hr_employee_id": session.employee_id.id,
                "pos_hr_profile_id": session._get_pos_profile().id if session._get_pos_profile() else False,
                "pos_hr_role_id": session.role_id.id if session.role_id else False,
                "pos_hr_shift_id": session.shift_id.id if session.shift_id else False,
                "pos_hr_session_id": session.id,
                "pos_hr_service_user_id": session.service_user_id.id if session.service_user_id else False,
                "pos_hr_device_uid": session.device_uid or False,
                "pos_hr_device_name": session.device_name or False,
                "pos_hr_device_ip": session.device_ip or False,
            })
            self.env["ab_employee_access_sales_pos_api"]._log_operation(
                "sale_submit",
                session.employee_id,
                profile=session._get_pos_profile(),
                session=session,
                status="success",
                header=header,
                details={"result_type": result.get("type") if isinstance(result, dict) else ""},
            )
        if approval_records:
            approval_records.mark_used()
        return result
