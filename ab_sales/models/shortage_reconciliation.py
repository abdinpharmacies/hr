from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class ShortageReconciliationPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def _shortage_session(self, store_id, session_token):
        session, _permissions = self._branch_stock_employee(store_id, session_token, 'allow_reconcile_shortage_stock')
        self.env['ab_employee_access_sales_pos_api']._check_service_user(session.store_id)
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
            & fields.Domain('without_stock_json', '!=', False)
            & fields.Domain('status', 'in', ('pending', 'saved'))
        )

    @api.model
    @api.readonly
    def pos_shortage_reconciliation_count(self, store_id, session_token=False):
        try:
            session = self._shortage_session(store_id, session_token)
        except (AccessError, ValidationError):
            return None
        return self.env['ab_sales_header'].search_count(self._shortage_bill_domain(session.store_id))

    @api.model
    @api.readonly
    def pos_shortage_bills(self, store_id, session_token=False, before=0, query=''):
        session = self._shortage_session(store_id, session_token)
        domain = self._shortage_bill_domain(session.store_id)
        query = str(query or '').strip()[:100]
        if query:
            match = (fields.Domain('line_ids.product_id.name', 'ilike', query)
                     | fields.Domain('line_ids.product_id.code', 'ilike', query))
            number = query.removeprefix('#')
            if number.isdecimal() and int(number) < 2**31:
                match |= fields.Domain('id', '=', int(number))
            domain &= match
        if type(before) is int and before > 0:
            domain &= fields.Domain('id', '<', before)
        bills = self.env['ab_sales_header'].search(domain, order='id desc', limit=21)
        return {
            'bills': self._shortage_bill_rows(bills[:20]),
            'next_before': bills[19].id if len(bills) > 20 else False,
            'can_reconcile': True,
        }

    @api.model
    def _shortage_bill_rows(self, bills):
        lines = {line.id: line for line in bills.line_ids}
        reasons = dict(self.env['ab_sales_line']._fields['unavailable_reason']._description_selection(self.env))
        result = []
        for bill in bills:
            items = []
            outstanding = bill.sudo().without_stock_json or {}
            for key, short in outstanding.items():
                line = lines.get(int(key))
                if line:
                    items.append(dict(id=line.id, product=line.product_id.display_name,
                                      code=line.product_id.code, sold=line.qty, sold_price=line.sell_price,
                                      needed=short['qty'] / short['factor'], unit=short['unit'],
                                      reason=line.unavailable_reason_other if line.unavailable_reason == 'other'
                                      else reasons.get(line.unavailable_reason)))
            result.append({'id': bill.id, 'status': bill.status, 'date': bill.create_date, 'items': items,
                           'can_reconcile': bool(outstanding and bill.posted_at)})
        return result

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
