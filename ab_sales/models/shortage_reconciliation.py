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
        }

    @api.model
    def _shortage_bill_rows(self, bills):
        # The original sale records quantities in sale units and reservations in physical pieces.
        # Read only these values from the private outbox of the already scoped bills.
        sales = {bill.id: bill.sync_json['events'][0]['payload']['lines'] for bill in bills.sudo()}
        refs = {batch['source'] for rows in sales.values() for row in rows for batch in row['batches']}
        sources = self.env['ab_product_source'].sudo().search(fields.Domain('res_id', 'in', list(refs)))
        rates = {source.res_id: source.sales_reference_per_piece for source in sources}
        lines = {line.id: line for line in bills.line_ids}
        reasons = dict(self.env['ab_sales_line']._fields['unavailable_reason']._description_selection(self.env))
        result = []
        for bill in bills:
            items = []
            for row in sales[bill.id]:
                line = lines.get(row['line'])
                if not line:
                    continue
                needed = None
                if row['factor'] > 0 and all(rates.get(b['source'], 0) > 0 for b in row['batches']):
                    reserved = sum(b['pieces'] * rates[b['source']] for b in row['batches'])
                    remainder = row['qty'] * row['factor'] - reserved
                    if remainder <= 0.000001:
                        continue
                    needed = remainder / row['factor']
                items.append({
                    'id': line.id, 'product': line.product_id.display_name, 'code': row['product'],
                    'sold': row['qty'], 'needed': needed, 'unit': line.uom_id.name or row['unit'],
                    'reason': (line.unavailable_reason_other if line.unavailable_reason == 'other'
                               else reasons.get(line.unavailable_reason)),
                })
            result.append({'id': bill.id, 'status': bill.status, 'date': bill.create_date, 'items': items})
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
