from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class ShortageReconciliationPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def _shortage_session(self, store_id, session_token):
        session, _permissions = self._branch_stock_employee(store_id, session_token, 'allow_reconcile_shortage_stock')
        self.env['ab_employee_access_sales_pos_api']._check_service_user(session.store_id)
        if not session.store_id.sudo().sales_stock_epoch:
            raise ValidationError(_('Only Branch-owned stock can be used to reconcile a shortage.'))
        return session

    @api.model
    @api.readonly
    def pos_shortage_reconciliation_access(self, store_id, session_token=False):
        try:
            return bool(self._shortage_session(store_id, session_token))
        except (AccessError, ValidationError):
            return False

    @api.model
    def _shortage_bill_domain(self, store):
        return (
            fields.Domain('store_id', '=', store.id)
            & fields.Domain('sales_stock_sale', '=', True)
            & fields.Domain('sync_state', '=', 'waiting_stock')
            & fields.Domain('status', 'in', ('pending', 'saved'))
        )

    @api.model
    @api.readonly
    def pos_shortage_bills(self, store_id, session_token=False, before=0):
        session = self._shortage_session(store_id, session_token)
        domain = self._shortage_bill_domain(session.store_id)
        if type(before) is int and before > 0:
            domain &= fields.Domain('id', '<', before)
        bills = self.env['ab_sales_header'].search(domain, order='id desc', limit=21)
        return {
            'bills': [{'id': bill.id, 'status': bill.status} for bill in bills[:20]],
            'next_before': bills[19].id if len(bills) > 20 else False,
        }

    @api.model
    def pos_reconcile_shortage(self, store_id, bill_id, session_token=False):
        session = self._shortage_session(store_id, session_token)
        if type(bill_id) is not int or not 0 < bill_id < 2**31:
            raise ValidationError(_('Only a bill awaiting stock reconciliation can be reconciled.'))
        bill = self.env['ab_sales_header'].search(
            self._shortage_bill_domain(session.store_id) & fields.Domain('id', '=', bill_id),
        )
        if not bill:
            raise ValidationError(_('Only a bill awaiting stock reconciliation can be reconciled.'))
        auth = self.env['ab_sales_inventory']._employee_stock_context(session.store_id, 'reconcile')
        bill.with_context(**auth)._reconcile_sales_stock()
        self.env['ab_employee_access_sales_pos_api']._log_operation(
            'shortage_reconcile', session.employee_id, session=session, header=bill,
        )
        return True
