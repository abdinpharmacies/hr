from collections import defaultdict

from psycopg2.errors import SerializationFailure, UniqueViolation

from odoo import api, fields, models, _
from odoo.addons.ab_sales.models.sales_metadata import sync_header_values, sync_metadata_input, with_sync_metadata
from odoo.addons.ab_transfer.models.workflow import _invalid, _int, _uuid
from odoo.exceptions import AccessError, ValidationError


_REJECTION_REASONS = ('reserved_for_customer', 'unavailable_at_branch', 'phantom_stock')


class TransferRequestHeader(models.Model):
    _name = 'ab_transfer_request_header'
    _description = 'Branch Transfer Request'
    _rec_name = 'request_uuid'
    _order = 'id desc'

    request_uuid = fields.Char(required=True, readonly=True, copy=False)
    requester_store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    supplier_store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    requested_by = fields.Char(required=True, readonly=True)
    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')
    json_message = fields.Json(string='Import Warnings', readonly=True, copy=False)
    line_ids = fields.One2many('ab_transfer_request_line', 'request_id', readonly=True)
    shipment_id = fields.Many2one('ab_transfer_header', readonly=True, ondelete='restrict', copy=False, index=True)

    _uuid_unique = models.Constraint('UNIQUE(request_uuid)', 'The transfer request already exists.')
    _different_stores = models.Constraint('CHECK(requester_store_id != supplier_store_id)', 'Select two different stores.')

    def _rejection_reason(self):
        self.ensure_one()
        return (self.json_message or {}).get('request_rejection_reason')

    def _lock_request_decision(self):
        if not self.try_lock_for_update(allow_referencing=True):
            raise SerializationFailure()
        self.invalidate_recordset(['shipment_id', 'json_message'])

    def _incoming_row(self):
        self.ensure_one()
        return dict(key=self.request_uuid, requester=self.requester_store_id.code,
                    requester_name=self.requester_store_id.name, requested_by=self.requested_by,
                    created_at=fields.Datetime.to_string(self.create_date),
                    lines=[dict(product=line.product_id.code, name=line.product_id.display_name, pieces=line.pieces)
                           for line in self.line_ids])


class TransferRequestLine(models.Model):
    _name = 'ab_transfer_request_line'
    _description = 'Branch Transfer Request Line'

    request_id = fields.Many2one('ab_transfer_request_header', required=True, readonly=True,
                                 ondelete='cascade', index=True)
    product_id = fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict')
    pieces = fields.Integer(required=True, readonly=True)

    _one_product = models.Constraint('UNIQUE(request_id, product_id)', 'A product may only appear once per request.')
    _positive_pieces = models.Constraint('CHECK(pieces > 0)', 'Enter a positive quantity in pieces.')


class TransferRequestReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _branch_sync_handlers(self):
        return {
            **super()._branch_sync_handlers(),
            'transfer_request.submit': self._sync_transfer_request,
            'transfer_request.reject': self._sync_reject_transfer_request,
        }

    @api.model
    def _sync_reject_transfer_request(self, serial, origin, store, payload, optional):
        if set(payload) != {'key', 'reason'} or optional or payload['reason'] not in _REJECTION_REASONS:
            raise _invalid()
        replica, supplier = self._transfer_scope(serial, origin, store, write=True)
        request = self._supplier_transfer_request(replica, supplier, payload['key'])
        request._lock_request_decision()
        reason = payload['reason']
        previous = request._rejection_reason()
        if request.shipment_id or (previous and previous != reason):
            return {'state': 'closed'}
        if not previous:
            # Keep import warnings alongside the supplier's decision.
            request.json_message = dict(request.json_message or {}, request_rejection_reason=reason)
        return {'state': 'rejected'}

    @api.model
    def _sync_transfer_request(self, serial, origin, store, payload, optional):
        if (set(payload) != {'employee', 'requests'} or not isinstance(payload['requests'], list)
                or not 0 < len(payload['requests']) <= 100
                or any(not isinstance(row, dict) for row in payload['requests'])):
            raise _invalid()
        requests = [with_sync_metadata(row, optional) for row in payload['requests']]
        return self.submit_transfer_requests(serial, origin, store, payload['employee'], requests)

    @api.model
    def _request_suppliers(self, requester):
        replicas = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True), ('transfer_enabled', '=', True),
            ('transfer_destination_ids', 'in', requester.ids),
        ])
        suppliers = self.env['ab_store'].sudo().browse()
        for replica in replicas:
            suppliers |= replica.allowed_sales_store_ids.filtered(
                lambda store: self._transfer_enrollments(store) == replica
                and requester.sudo() in self._transfer_routes(replica, store)
                and store.active and store.allow_sale and store.allow_transfer)
        return suppliers

    @api.model
    @api.readonly
    def transfer_request_suppliers(self, serial, origin, store):
        _, requester = self._transfer_scope(serial, origin, store)
        return {'rows': [dict(code=row.code, name=row.name) for row in self._request_suppliers(requester)]}

    @api.model
    def submit_transfer_requests(self, serial, origin, store, employee, requests):
        requester = self._transfer_scope(serial, origin, store, write=True)[1]
        if (not isinstance(employee, str) or not employee.strip() or len(employee) > 256
                or not isinstance(requests, list) or not 0 < len(requests) <= 100):
            raise _invalid()

        submitted, metadata = {}, {}
        supplier_codes = set()
        for row in requests:
            required = {'key', 'supplier', 'lines'}
            if not isinstance(row, dict) or set(row) not in (required, required | {'json_metadata'}):
                raise _invalid()
            key, supplier, lines = _uuid(row['key']), row['supplier'], row['lines']
            if (key in submitted or not isinstance(supplier, str) or not supplier or len(supplier) > 128
                    or supplier in supplier_codes or not isinstance(lines, list) or not 0 < len(lines) <= 100):
                raise _invalid()
            pieces = {}
            for line in lines:
                if not isinstance(line, dict) or set(line) != {'product', 'pieces'}:
                    raise _invalid()
                code = line['product']
                if not isinstance(code, str) or not code or len(code) > 128 or code in pieces:
                    raise _invalid()
                pieces[code] = _int(line['pieces'])
            submitted[key] = (supplier, pieces)
            if 'json_metadata' in row:
                metadata[key] = sync_metadata_input(row['json_metadata'])
            supplier_codes.add(supplier)

        headers = self.env['ab_transfer_request_header'].sudo()
        existing = headers.search([('request_uuid', 'in', list(submitted))])
        if existing:
            if len(existing) != len(submitted):
                raise _invalid()
            for request in existing:
                supplier, pieces = submitted[request.request_uuid]
                if (request.requester_store_id.id != requester.id or request.supplier_store_id.code != supplier
                        or {line.product_id.code: line.pieces for line in request.line_ids} != pieces
                        or (request.request_uuid in metadata
                            and (request.json_metadata or {}) != metadata[request.request_uuid])):
                    raise _invalid()
            return {'keys': list(submitted)}

        suppliers = {row.code: row for row in self._request_suppliers(requester)}
        if not supplier_codes <= suppliers.keys():
            raise AccessError(_('A supplying branch is unavailable for this transfer request.'))
        codes = {code for _, pieces in submitted.values() for code in pieces}
        products = self.env['ab_product'].search([('code', 'in', list(codes)), ('is_service', '=', False)])
        by_code = {product.code: product.id for product in products}
        if by_code.keys() != codes or len(products) != len(codes):
            raise ValidationError(_('A requested product is unavailable.'))
        model = self.env['ab_transfer_request_header']
        allowed = self._branch_sync_optional_fields(model._name)
        vals = [dict(sync_header_values(model, requester, metadata.get(key, {}), allowed=allowed),
                     request_uuid=key, requester_store_id=requester.id, supplier_store_id=suppliers[supplier].id,
                     requested_by=employee.strip(), line_ids=[
                         fields.Command.create(dict(product_id=by_code[code], pieces=qty))
                         for code, qty in pieces.items()])
                for key, (supplier, pieces) in submitted.items()]
        try:
            with self.env.cr.savepoint():
                headers.create(vals)
        except UniqueViolation as error:
            if error.diag.constraint_name != 'ab_transfer_request_header_uuid_unique':
                raise
            raise SerializationFailure() from error
        return {'keys': list(submitted)}

    @api.model
    @api.readonly
    def incoming_transfer_requests(self, serial, origin, store, after=0):
        supplier = self._transfer_scope(serial, origin, store)[1]
        domain = fields.Domain('supplier_store_id', '=', supplier.id) & fields.Domain('shipment_id', '=', False)
        headers = self.env['ab_transfer_request_header'].sudo()
        requests = headers.browse()
        while len(requests) < 51:
            page = self._transfer_request_page(domain, after)
            requests += page.filtered(lambda request: not request._rejection_reason())
            if len(page) < 51:
                break
            after = page[-1].id
        return {'rows': [row._incoming_row() for row in requests[:50]],
                'next': requests[49].id if len(requests) > 50 else 0}

    @api.model
    @api.readonly
    def outgoing_transfer_requests(self, serial, origin, store, after=0):
        requester = self._transfer_scope(serial, origin, store)[1]
        requests = self._transfer_request_page(fields.Domain('requester_store_id', '=', requester.id), after)
        rows = []
        for request in requests[:50]:
            reason = request._rejection_reason()
            state = 'accepted' if request.shipment_id else 'rejected' if reason else 'pending'
            rows.append(dict(request._incoming_row(), supplier_name=request.supplier_store_id.name,
                             state=state, rejection_reason=reason if state == 'rejected' else False))
        return {'rows': rows, 'next': requests[49].id if len(requests) > 50 else 0}

    @api.model
    def _transfer_request_page(self, domain, after):
        if type(after) is not int or after < 0:
            raise _invalid()
        if after:
            domain &= fields.Domain('id', '<', after)
        return self.env['ab_transfer_request_header'].sudo().search(domain, order='id desc', limit=51)

    @api.model
    @api.readonly
    def incoming_transfer_request(self, serial, origin, store, key):
        replica, supplier = self._transfer_scope(serial, origin, store)
        request = self._supplier_transfer_request(replica, supplier, key)
        if request.shipment_id or request._rejection_reason():
            raise AccessError(_('This transfer request is unavailable.'))
        return request._incoming_row()

    @api.model
    def _supplier_transfer_request(self, replica, supplier, key):
        request = self.env['ab_transfer_request_header'].sudo().search([
            ('request_uuid', '=', _uuid(key)), ('supplier_store_id', '=', supplier.id),
        ], limit=1)
        if not request or request.requester_store_id not in self._transfer_routes(replica, supplier):
            raise AccessError(_('This transfer request is unavailable.'))
        return request

    @api.model
    def _transfer_dispatch(self, replica, sender, destination, key, event):
        if 'request' not in event:
            return super()._transfer_dispatch(replica, sender, destination, key, event)
        request = self.env['ab_transfer_request_header'].sudo().search([
            ('request_uuid', '=', _uuid(event['request'])), ('supplier_store_id', '=', sender.id),
            ('requester_store_id', '=', destination.id), ('shipment_id', '=', False),
        ], limit=1)
        if not request or event.get('receipt_return'):
            return {'state': 'refused'}
        request._lock_request_decision()
        if request.shipment_id or request._rejection_reason():
            return {'state': 'refused'}
        requested = {line.product_id.code: line.pieces for line in request.line_ids}
        sent = defaultdict(int)
        lines = event.get('lines')
        if not isinstance(lines, list) or not 0 < len(lines) <= 100:
            raise _invalid()
        for line in lines:
            if not isinstance(line, dict) or not isinstance(line.get('product_code'), str):
                raise _invalid()
            product = line['product_code']
            sent[product] += _int(line.get('pieces'))
            if sent[product] > requested.get(product, 0):
                return {'state': 'refused'}
        result = super()._transfer_dispatch(replica, sender, destination, key, event)
        if result['state'] == 'pending':
            shipment = self._transfer_document(key, sender)
            shipment.request_uuid = request.request_uuid
            request.shipment_id = shipment.id
        return result
