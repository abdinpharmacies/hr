from odoo import api, models
from odoo.exceptions import AccessError


class AbSalesReturnUiApi(models.TransientModel):
    _inherit = "ab_sales_return_ui_api"

    @api.model
    def _authorize_browser_return(self, sale, session_token, *, submit=False):
        return self._return_employee(sale.store_id, session_token, submit=submit)

    @api.model
    def _return_employee(self, store, session_token, *, submit=False):
        session, permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
            store.id, session_token, 'allow_return' if submit else 'allow_return_screen',
        )
        if not permissions.get('allow_return_screen'):
            raise AccessError(self.env._('Employee role does not allow sales return screen access.'))
        self.env['ab_employee_access_sales_pos_api']._check_service_user(store)
        if submit:
            session.mark_activity()
        return session.employee_id, bool(permissions.get('allow_return'))

    @api.model
    def get_state(self, return_header_id, session_token=False):
        header = self._get_return_header(return_header_id)
        self._return_employee(header.store_id, session_token)
        return super().get_state(header.id)

    @api.model
    def open_employee_bill_return(self, sale_header_id, session_token=False):
        # Don't create a row if a browser is still running the previous release.
        self.env['ab_sales_return_header']._check_return_edit()
