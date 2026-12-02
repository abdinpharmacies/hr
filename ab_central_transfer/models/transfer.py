from decimal import Decimal
from uuid import UUID

from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_central_sync.models.operation import digest


ROLES = {'request': 'request', 'cancel': 'request', 'dispatch': 'dispatch',
         'decline': 'dispatch', 'receive': 'receive', 'batches': 'dispatch'}
WRITES = {'request', 'dispatch', 'receive', 'decline', 'cancel'}


class Replica(models.Model):
    _inherit = 'ab_replica_db'

    transfer_api_user_id = fields.Many2one('res.users', string='Transfer API user', copy=False,
                                            groups='base.group_system')
    _transfer_principal = models.UniqueIndex(
        '(transfer_api_user_id) WHERE active AND transfer_api_user_id IS NOT NULL',
        'Assign a dedicated transfer API user to each active replica.')

    def _inventory_api_user_domain(self, user):
        return super()._inventory_api_user_domain(user) | fields.Domain('transfer_api_user_id', '=', user.id)


def _retain_transfer_movements(records):
    if records:
        raise ValidationError(_('Posted transfer movements must retain their source documents.'))


class Inventory(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[('ab_central_transfer_line', 'Branch transfer')],
                                 ondelete={'ab_central_transfer_line': _retain_transfer_movements})


class TransferEvent(models.Model):
    _name = 'ab_central_transfer_event'
    _description = 'Branch transfer confirmation'

    replica_id = fields.Many2one('ab_replica_db', required=True, ondelete='restrict')
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    key = fields.Char(required=True)
    fingerprint = fields.Char(required=True)
    actor = fields.Char(required=True)
    api_user_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    operation = fields.Char(required=True)
    document_id = fields.Many2one('ab_central_transfer', index=True, ondelete='restrict')
    _unique_key = models.Constraint('UNIQUE(replica_id,store_id,key)', 'Transfer confirmation already exists.')


class TransferLine(models.Model):
    _name = 'ab_central_transfer_line'
    _description = 'Branch transfer line'

    document_id = fields.Many2one('ab_central_transfer', required=True, index=True, ondelete='restrict')
    event_id = fields.Many2one('ab_central_transfer_event', required=True, index=True, ondelete='restrict')
    request_line_id = fields.Many2one('ab_central_transfer_line', index=True, ondelete='restrict')
    shipment_line_id = fields.Many2one('ab_central_transfer_line', index=True, ondelete='restrict')
    product_id = fields.Many2one('ab_product', required=True, ondelete='restrict')
    unit_id = fields.Many2one('ab_product_uom', required=True, ondelete='restrict')
    factor = fields.Float(digits=(24, 8), required=True)
    quantity = fields.Float(digits=(24, 8), required=True)
    remaining_reference = fields.Float(digits=(24, 8))
    source_id = fields.Many2one('ab_product_source', ondelete='restrict')
    physical = fields.Integer()
    remaining_physical = fields.Integer()
    movement_id = fields.Many2one('ab_inventory', ondelete='restrict')

    def _post(self, store, signed_reference):
        process = self.env['ab_inventory_process']
        unit = process._store_source_unit(store, self.source_id)
        self.movement_id = process._post_staged_movement(self, store, self.document_id, unit, signed_reference)

    def _summary(self):
        self.ensure_one()
        return {'id': self.id, 'product': self.product_id.display_name, 'product_id': self.product_id.id,
                'unit': self.unit_id.display_name, 'unit_id': self.unit_id.id, 'quantity': self.quantity,
                'remaining': round(self.remaining_reference / self.factor, 8), 'batch': self.source_id.id,
                'expiry': str(self.source_id.exp_date or ''), 'physical': self.physical,
                'outstanding': self.remaining_physical, 'movement': self.movement_id.id}


class Transfer(models.Model):
    _name = 'ab_central_transfer'
    _description = 'Branch transfer'
    _order = 'id desc'

    kind = fields.Selection([('request', 'Request'), ('shipment', 'Shipment')], required=True)
    state = fields.Selection([('open', 'Open'), ('complete', 'Complete'), ('cancelled', 'Cancelled'),
                              ('declined', 'Declined')], default='open', required=True)
    sender_id = fields.Many2one('ab_store', required=True, index=True, ondelete='restrict')
    destination_id = fields.Many2one('ab_store', required=True, index=True, ondelete='restrict')
    request_id = fields.Many2one('ab_central_transfer', index=True, ondelete='restrict')
    line_ids = fields.One2many('ab_central_transfer_line', 'document_id')
    revision = fields.Integer(default=1, required=True)

    def _eligible(self, store):
        configs = self.env['ab_store_native_ledger'].search([('store_id.company_id', '=', store.company_id.id)])
        ready = configs.filtered(lambda ledger: not ledger.rollout_id or ledger.rollout_id.state == 'ready')
        return ready.store_id.filtered(lambda s: s.active and s.allow_sale)

    def _partners(self, store, role):
        """Advertise only peers whose enrolled API user can perform their side."""
        eligible = self._eligible(store) - store
        peers = self.env['ab_store']
        replicas = self.env['ab_replica_db'].search([('transfer_api_user_id', '!=', False),
                                                   ('allowed_sales_store_ids', 'in', eligible.ids)])
        for replica in replicas:
            user = replica.transfer_api_user_id
            if (user.active and user.has_group('ab_central_sync.group_inventory_writer')
                    and user.has_group('ab_central_transfer.group_' + role)
                    and store.company_id in user.company_ids):
                peers |= eligible & user._central_inventory_stores(replica)
        return peers

    def _summary(self):
        self.ensure_one()
        return {'id': self.id, 'kind': self.kind, 'state': self.state, 'sender': self.sender_id.display_name,
                'sender_id': self.sender_id.id, 'destination': self.destination_id.display_name,
                'destination_id': self.destination_id.id, 'revision': self.revision, 'request': self.request_id.id}

    def _scope(self, store):
        return fields.Domain('sender_id', '=', store.id) | fields.Domain('destination_id', '=', store.id)

    def _document(self, store, value):
        if type(value) is not int or value <= 0:
            raise ValidationError(_('Select a transfer.'))
        doc = self.search(self._scope(store) & fields.Domain('id', '=', value), limit=1)
        if not doc:
            raise AccessError('Unavailable')
        return doc

    def _serve(self, store, replica, user, body):
        action = body['action']
        roles = {role for role in ('request', 'dispatch', 'receive')
                 if user.has_group('ab_central_transfer.group_' + role)}
        if not roles or (action in ROLES and ROLES[action] not in roles):
            raise AccessError('Unavailable')
        data = body.get('data', {})
        if not isinstance(data, dict):
            raise ValueError()
        if action == 'home':
            senders = self._partners(store, 'dispatch')
            receivers = self._partners(store, 'receive')
            return {'store_id': store.id, 'roles': sorted(roles),
                    'peers': [{'id': s.id, 'name': s.display_name, 'dispatch': s in receivers,
                               'request': s in senders} for s in senders | receivers]}
        if action == 'list':
            tab = data['tab']
            domain = {'requests': fields.Domain('kind', '=', 'request'),
                      'outgoing': fields.Domain('kind', '=', 'shipment') & fields.Domain('sender_id', '=', store.id),
                      'incoming': fields.Domain('kind', '=', 'shipment') & fields.Domain('destination_id', '=', store.id)}[tab]
            before = data.get('before', 0)
            if type(before) is not int or before < 0:
                raise ValueError()
            domain &= self._scope(store)
            if before:
                domain &= fields.Domain('id', '<', before)
            docs = self.search(domain, limit=51)
            return {'rows': [d._summary() for d in docs[:50]], 'more': len(docs) > 50}
        if action == 'detail':
            doc = self._document(store, data['id'])
            events = self.env['ab_central_transfer_event'].search([('document_id', '=', doc.id)], order='id')
            return dict(doc._summary(), lines=[l._summary() for l in doc.line_ids if not l.shipment_line_id],
                        history=[{'action': e.operation, 'actor': e.actor, 'date': str(e.create_date),
                                  'lines': [l._summary() for l in doc.line_ids if l.event_id == e and l.shipment_line_id]}
                                 for e in events],
                        shipments=self.search([('request_id', '=', doc.id)]).ids)
        if action == 'products':
            term = data['term'].strip()[:100]
            catalog = self.env['ab_product']
            domain = [('is_service', '=', False)]
            if term:
                matches = catalog.name_search(term, domain=domain, limit=40)
                products = catalog.browse([product_id for product_id, _name in matches])
            else:
                products = catalog.search(domain, order='name, id', limit=40)
            return [{'id': p.id, 'name': p.display_name, 'units': [{'id': u.id, 'name': u.display_name}
                    for u in p.uom_ids], 'default_unit': p.uom_id.id} for p in products]
        if action == 'batches':
            p = self.env['ab_product'].browse(data['product']).exists().ensure_one()
            self._check_product(store, p)
            rows = self.env['ab_sales_stock_allocation']._source_rows(store, p)
            return [{'source_id': row['source_id'], 'qty': row['qty'], 'expiry': str(row['expiry'] or '')}
                    for row in rows]
        if action not in WRITES:
            raise ValueError()
        return self._change(store, replica, user, action, data, body['actor'], body['key'])

    def _check_product(self, store, product):
        process = self.env['ab_inventory_process']
        process._store_package(store, product)
        if (not product.active or product.is_service or not store.sudo().live_replica_id and self.env['ab_inventory'].search_count([
                ('store_id', '=', store.id), ('source_id.product_id', '=', product.id),
                ('native_source_unit_id', '=', False)], limit=1)):
            raise ValidationError(_('This product is unavailable for transfer in one of the branches.'))

    def _change(self, store, replica, user, action, data, actor, key):
        key = str(UUID(key))
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 256:
            raise ValueError()
        Event = self.env['ab_central_transfer_event']
        fingerprint = digest([action, data, actor])
        existing = Event.search([('replica_id', '=', replica.id), ('store_id', '=', store.id), ('key', '=', key)], limit=1)
        if existing:
            if existing.fingerprint != fingerprint:
                raise ValidationError(_('This confirmation was already used for different transfer details.'))
            return {'id': existing.document_id.id}
        doc = self._document(store, data['id']) if 'id' in data else self.browse()
        if doc:
            sender, destination = doc.sender_id, doc.destination_id
        else:
            if action not in ('request', 'dispatch') or type(data.get('peer')) is not int:
                raise ValueError()
            peer = self._partners(store, 'dispatch' if action == 'request' else 'receive').filtered(
                lambda s: s.id == data['peer'])
            if len(peer) != 1 or peer == store:
                raise ValidationError(_('Select a different eligible branch.'))
            sender, destination = (peer, store) if action == 'request' else (store, peer)
        if (store != (sender if action in ('dispatch', 'decline') else destination)
                or sender == destination or sender.company_id != destination.company_id):
            raise AccessError('Unavailable')
        (sender | destination)._lock_stock_scope()
        if (sender | destination) - self._eligible(store):
            raise ValidationError(_('Both branches must have an active native ledger.'))
        if doc:
            doc.lock_for_update()
            doc.invalidate_recordset()
            if (doc.state != 'open' or data.get('revision') != doc.revision
                    or doc.kind != ('shipment' if action == 'receive' else 'request') or action == 'request'):
                raise ValidationError(_('This transfer changed. Refresh and review the outstanding quantities.'))
        event = Event.create({'replica_id': replica.id, 'store_id': store.id, 'key': key, 'actor': actor,
                              'api_user_id': user.id, 'fingerprint': fingerprint, 'operation': action})
        if action in ('cancel', 'decline'):
            doc.write({'state': 'cancelled' if action == 'cancel' else 'declined', 'revision': doc.revision + 1})
        else:
            lines = data['lines']
            if not isinstance(lines, list) or not 1 <= len(lines) <= 200:
                raise ValidationError(_('Enter between 1 and 200 transfer lines.'))
            if action == 'receive':
                doc._receive(event, lines)
            else:
                parent = doc
                if action == 'dispatch' and destination not in self._partners(sender, 'receive'):
                    raise ValidationError(_('The destination is unavailable for receipt.'))
                doc = self.create({'kind': 'request' if action == 'request' else 'shipment',
                                   'request_id': parent.id, 'sender_id': sender.id, 'destination_id': destination.id})
                for values in lines:
                    doc._add_line(event, parent, values)
                if parent:
                    parent._advance('remaining_reference')
        event.document_id = doc
        return {'id': doc.id}

    def _advance(self, field):
        lines = self.line_ids.filtered(lambda l: not l.shipment_line_id)
        self.write({'state': 'open' if any(lines.mapped(field)) else 'complete', 'revision': self.revision + 1})

    def _add_line(self, event, parent, values):
        product = self.env['ab_product'].browse(values['product']).exists().ensure_one()
        unit = self.env['ab_product_uom'].browse(values['unit']).exists().ensure_one()
        for store in self.sender_id | self.destination_id:
            self._check_product(store, product)
        qty = values['qty']
        if type(qty) not in (int, float) or not 0 < qty <= 2**31 or unit not in product.uom_ids:
            raise ValidationError(_('Select a valid product unit and quantity.'))
        factor = product._stock_unit_factor(unit)
        amount = (Decimal(str(qty)) * factor).normalize()
        product._validate_stock_quantity(amount)
        if amount > 2**31 or Decimal(str(qty)).as_tuple().exponent < -8:
            raise ValidationError(_('Transfer quantity exceeds the supported precision or range.'))
        vals = dict(document_id=self.id, event_id=event.id, product_id=product.id, unit_id=unit.id,
                    factor=float(factor), quantity=qty)
        if self.kind == 'request':
            vals['remaining_reference'] = float(amount)
            self.env['ab_central_transfer_line'].create(vals)
            return
        if parent:
            requested = parent.line_ids.filtered(lambda l: l.id == values['request_line'] and l.product_id == product)
            if not requested or amount > Decimal(str(requested.remaining_reference)):
                raise ValidationError(_('Dispatch exceeds the outstanding request.'))
            requested.remaining_reference = float(Decimal(str(requested.remaining_reference)) - amount)
            vals['request_line_id'] = requested.id
        source = self.env['ab_product_source'].browse(values['batch']).exists().ensure_one()
        if source.product_id != product or (source.exp_date and source.exp_date < fields.Date.context_today(self)):
            raise ValidationError(_('Select an available, unexpired batch of this product.'))
        process = self.env['ab_inventory_process']
        physical, native = process._store_amount(source, amount)
        process._store_source_unit(self.destination_id, source)
        line = self.env['ab_central_transfer_line'].create(dict(vals, source_id=source.id, physical=physical,
                                                                remaining_physical=physical))
        line._post(self.sender_id, -native)

    def _receive(self, event, rows):
        for values in rows:
            original = self.line_ids.filtered(lambda l: l.id == values['line'] and not l.shipment_line_id)
            qty = values['physical']
            if not original or type(qty) is not int or not 0 < qty <= original.remaining_physical:
                raise ValidationError(_('Receive a positive whole quantity within the outstanding batch balance.'))
            self._check_product(self.destination_id, original.product_id)
            source = original.source_id
            amount = Decimal(qty) * Decimal(str(source.basis_box_factor)) / Decimal(str(source.basis_physical_per_box))
            line = self.env['ab_central_transfer_line'].create({
                'document_id': self.id, 'event_id': event.id, 'product_id': original.product_id.id,
                'unit_id': original.unit_id.id, 'factor': original.factor, 'source_id': source.id,
                'shipment_line_id': original.id, 'physical': qty, 'quantity': float(amount / Decimal(str(original.factor)))})
            line._post(self.destination_id, amount)
            original.remaining_physical -= qty
        self._advance('remaining_physical')
