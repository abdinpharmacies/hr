from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesReturnUiApi(models.TransientModel):
    _inherit = "ab_sales_return_ui_api"

    @api.model
    def _open_from_bill_wizard(self, sale):
        sale.check_access("read")
        return self._action_payload(sale=sale)

    @api.model
    def open_employee_bill_return(self, sale_header_id, session_token):
        sale = self._get_sale_header(sale_header_id)
        sale.check_access("read")
        session = self._validate_return_session_for_store(sale.store_id, session_token, same_store=True)
        action = self.with_context(ab_return_session_token=session.session_token).open_from_sale_header(sale.id)
        if action.get("res_model") == "ab_sales_return_header":
            return_header_id = action.get("res_id")
        else:
            return_header_id = (action.get("params") or {}).get("return_header_id")
        return self._get_return_header(return_header_id).id

    @api.model
    def _validate_return_employee_session(self, return_header_id, session_token, states=None):
        header = self._get_return_header(return_header_id)
        return self._validate_return_session_for_store(header.store_id, session_token, states=states)

    @api.model
    def _validate_return_session_for_store(self, target_store, session_token, states=None, *, same_store=False):
        token = str(session_token or self.env.context.get("ab_return_session_token") or "").strip()
        if not token:
            raise UserError(_("Employee login is required."))

        session_api = self.env["ab_employee_access_sales_pos_api"]
        session = session_api._get_session(token, states=states or ["active"])
        if session.service_user_id != self.env.user or (same_store and session.store_id != target_store):
            raise UserError(_("Employee POS session is missing or expired."))
        profile = session._get_pos_profile()
        if not profile:
            raise UserError(_("Employee POS profile is missing."))

        permissions = profile._effective_pos_permissions()
        if not permissions.get("allow_return_screen"):
            raise UserError(_("Employee role does not allow sales return screen access."))

        if not target_store:
            raise UserError(_("Sales return store is missing."))

        session_api._check_service_user(target_store)
        if not profile._is_store_allowed_for_pos(target_store):
            raise UserError(_("Employee is not allowed to work in store %s.") % (target_store.display_name,))

        if session.store_id != target_store:
            session.write({"store_id": target_store.id})

        session.mark_activity()
        return session

    @api.model
    def get_state(self, return_header_id, session_token=False):
        session = self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=session.session_token)).get_state(return_header_id)

    @api.model
    def save_notes(self, return_header_id, notes="", session_token=False):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).save_notes(
            return_header_id,
            notes=notes,
        )

    @api.model
    def update_line(self, return_header_id, line_id, qty_str=None, uom_id=False, session_token=False, return_batch_id=None):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).update_line(
            return_header_id,
            line_id,
            qty_str=qty_str,
            uom_id=uom_id,
            return_batch_id=return_batch_id,
        )

    @api.model
    def reload_lines(self, return_header_id, session_token=False):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).reload_lines(
            return_header_id
        )

    @api.model
    def clear_lines(self, return_header_id, session_token=False):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).clear_lines(
            return_header_id
        )

    @api.model
    def total_return_invoice(self, return_header_id, session_token=False):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).total_return_invoice(
            return_header_id
        )

    @api.model
    def set_pending(self, return_header_id, session_token=False):
        header = self._get_return_header(return_header_id)
        token = str(session_token or self.env.context.get("ab_return_session_token") or "").strip()
        session, permissions = self.env["ab_sales_pos_api"]._branch_stock_employee(
            header.store_id.id, token, "allow_return",
        )
        if not permissions.get("allow_return_screen"):
            raise UserError(_("Employee role does not allow sales return screen access."))
        self.env["ab_employee_access_sales_pos_api"]._check_service_user(header.store_id)
        session.mark_activity()
        auth = self.env["ab_sales_inventory"]._employee_stock_context(header.store_id, "return")
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=token, **auth)).set_pending(
            return_header_id
        )

    @api.model
    def push_to_eplus(self, return_header_id, session_token=False):
        self._validate_return_employee_session(return_header_id, session_token, states=["active"])
        return super(AbSalesReturnUiApi, self.with_context(ab_return_session_token=str(session_token or "").strip())).push_to_eplus(
            return_header_id
        )
