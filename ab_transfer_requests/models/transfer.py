from collections import defaultdict

import requests as http

from odoo import api, fields, models, _
from odoo.addons.ab_transfer.models.workflow import _key, _positive
from odoo.exceptions import AccessError, UserError, ValidationError


class TransferRequestBranch(models.Model):
    _inherit = 'ab_transfer_header'

    request_uuid = fields.Char(string='Transfer Request Reference', readonly=True, copy=False)

    @api.model
    def _request_employee(self, store_id, session_token, permission):
        pos = self.env['ab_sales_pos_api']
        store = pos._online_stock_store(store_id)
        employee_session, permissions = pos._branch_stock_employee(store.id, session_token, 'allow_transfer_screen')
        if not permissions.get(permission):
            raise AccessError(_('Your POS role does not allow this transfer request action.'))
        return store, employee_session.employee_id

    @api.model
    def request_suppliers(self, store_id, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_request')
        return self._transfer_rpc('transfer_request_suppliers', store)

    @api.model
    def send_transfer_requests(self, store_id, requests, session_token=False):
        store, employee = self._request_employee(store_id, session_token, 'allow_transfer_request')
        try:
            return self.env['ab_sales_inventory']._branch_sync_rpc(
                'transfer_request.submit', store.code, dict(requests=requests, employee=employee.display_name),
            )
        except (http.RequestException, ValueError) as error:
            response = getattr(error, 'response', None)
            status = response.status_code if response is not None else None
            if status in (401, 403):
                raise AccessError(_('Central did not authorize the transfer request.')) from None
            if status == 422:
                raise ValidationError(_('Central rejected the cart. Review the supplying branches and items.')) from None
            raise UserError(_('Central did not confirm the transfer requests. Retry the original cart.')) from None

    @api.model
    def list_transfer_requests(self, store_id, after=0, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_dispatch')
        return self._transfer_rpc('incoming_transfer_requests', store, after=after)

    @api.model
    def list_sent_transfer_requests(self, store_id, after=0, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_request')
        return self._transfer_rpc('outgoing_transfer_requests', store, after=after)

    @api.model
    def reject_transfer_request(self, store_id, key, reason, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_dispatch')
        try:
            result = self.env['ab_sales_inventory']._branch_sync_rpc(
                'transfer_request.reject', store.code, dict(key=_key(key), reason=reason),
            )
        except (http.RequestException, ValueError) as error:
            response = getattr(error, 'response', None)
            if response is not None and response.status_code in (401, 403):
                raise AccessError(_('Central did not authorize the transfer request.')) from None
            result = {}
        if result.get('state') == 'closed':
            raise UserError(_('This transfer request has already been processed.'))
        if result.get('state') != 'rejected':
            raise UserError(_('Central did not confirm the rejection. Retry with the same reason.'))
        return result

    @api.model
    def inspect_transfer_request(self, store_id, key, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_dispatch')
        request = self._transfer_rpc('incoming_transfer_request', store, key=_key(key))
        batches = self._request_local_batches(store, request)
        for line in request['lines']:
            line['available'] = sum(batch['pieces'] for batch in batches[line['product']])
        return request

    @api.model
    def _request_local_batches(self, store, request):
        products = self.env['ab_product'].search([('code', 'in', [line['product'] for line in request['lines']])])
        available = self.env['ab_sales_inventory']._sales_local_batches(store, products)
        by_product = defaultdict(list)
        for batch in sorted(available, key=lambda row: (not row['expiry'], row['expiry'] or '', row['source'])):
            by_product[batch['product']].append(dict(batch=batch['source'], pieces=batch['pieces'],
                                                     expiry=batch['expiry'] or '',
                                                     price=batch['reference_price'] * batch['reference_per_piece']))
        return by_product

    @api.model
    def prepare_transfer_request(self, store_id, key, selections=None, session_token=False):
        store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_dispatch')
        request = self._transfer_rpc('incoming_transfer_request', store, key=_key(key))
        batches = self._request_local_batches(store, request)
        if selections is None:
            lines = []
            for line in request['lines']:
                code = line['product']
                product_batches = [batch for batch in batches[code] if batch['pieces'] >= 1]
                if product_batches:
                    batch = product_batches[0]
                    product = dict(product=line['name'], code=code, batches=product_batches)
                    lines.append(dict(batch, product=product, available=batch['pieces'], pieces=''))
            return dict(to=request['requester'], lines=lines)
        selected = self._request_quantities(selections)
        self._check_requested_quantities(request, selected)
        lines = []
        for line in request['lines']:
            code = line['product']
            remaining = selected.get(code, 0)
            product = dict(product=line['name'], code=code, batches=batches[code])
            for batch in batches[code]:
                if not remaining:
                    break
                pieces = min(remaining, batch['pieces'])
                lines.append(dict(batch, product=product, available=batch['pieces'], pieces=pieces))
                remaining -= pieces
            if remaining:
                raise ValidationError(_('Available stock changed. Review the request quantities again.'))
        if len(lines) > 100:
            raise ValidationError(_('Select quantities that fit in 100 transfer batches.'))
        return dict(to=request['requester'], lines=lines)

    @api.model
    def _request_quantities(self, selections):
        if not isinstance(selections, list) or not 0 < len(selections) <= 100:
            raise ValidationError(_('Enter valid quantities for this transfer request.'))
        totals = defaultdict(int)
        for line in selections:
            if (not isinstance(line, dict) or not isinstance(line.get('product'), str)
                    or not _positive(line.get('pieces'))):
                raise ValidationError(_('Enter valid quantities for this transfer request.'))
            totals[line['product']] += line['pieces']
        return totals

    @api.model
    def _check_requested_quantities(self, request, quantities):
        requested = {line['product']: line['pieces'] for line in request['lines']}
        if any(qty > requested.get(code, 0) for code, qty in quantities.items()):
            raise ValidationError(_('The transfer exceeds the requested items or quantities.'))

    @api.model
    def create_transfer_draft(self, store_id, to, lines, description='', transport='delivery',
                              session_token=False, delivery_name='', request_key=False, stock_move_reason=False):
        request = None
        if request_key:
            store, _employee = self._request_employee(store_id, session_token, 'allow_transfer_dispatch')
            request = self._transfer_rpc('incoming_transfer_request', store, key=_key(request_key))
            if to != request['requester']:
                raise AccessError(_('The transfer destination must match the requester.'))
        result = super().create_transfer_draft(store_id, to, lines, description, transport,
                                               session_token=session_token, delivery_name=delivery_name,
                                               stock_move_reason=stock_move_reason)
        if request:
            draft = self._transfer_doc(result['key'])
            self._check_requested_quantities(request, self._request_quantities([
                dict(product=line.product_code, pieces=line.qty_sent) for line in draft.line_ids
            ]))
            draft.request_uuid = request['key']
        return result

    @api.model
    def _transfer_dispatch_event(self, doc, store):
        event = super()._transfer_dispatch_event(doc, store)
        if doc.request_uuid:
            event['request'] = doc.request_uuid
        return event
