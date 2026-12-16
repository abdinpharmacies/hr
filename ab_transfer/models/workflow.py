from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from uuid import UUID

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .inventory import TRANSFER_ENGINE


def _invalid():
    return ValidationError(_('Invalid stock transfer request.'))


def _uuid(value):
    try:
        return str(UUID(value))
    except (TypeError, ValueError, AttributeError):
        raise _invalid() from None


def _text(value, limit=128):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise _invalid()
    return value


def _int(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise _invalid()
    return value


def _number(value):
    if type(value) not in (float, int) or not 0 <= value <= 10**12 or not isfinite(value):
        raise _invalid()
    return value


class Replica(models.Model):
    _inherit = 'ab_replica_db'

    transfer_enabled = fields.Boolean(string='Enable Stock Transfers', groups='base.group_system')
    transfer_destination_ids = fields.Many2many(
        'ab_store', string='Allowed Transfer Destinations', groups='base.group_system',
    )


class TransferReport(models.AbstractModel):
    _name = 'ab_transfer_report_mixin'
    _description = 'Read-only branch transfer report'

    db_serial = fields.Integer(required=True, readonly=True, index=True)
    res_id = fields.Integer(required=True, readonly=True)
    _origin_unique = models.Constraint('UNIQUE(db_serial, res_id)', 'This Branch record already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_report(self):
        raise AccessError(_('Transfer movement history cannot be deleted.'))


class Header(models.Model):
    _name = 'ab_transfer_header'
    _inherit = ['ab_transfer_header', 'ab_transfer_report_mixin']

    is_receipt_return = fields.Boolean(compute='_compute_is_receipt_return')

    def _compute_is_receipt_return(self):
        keys = {'transfer-return/' + key for key in self.mapped('transfer_uuid') if key}
        headers = self.env['ab_inventory_header'].sudo().search([
            ('model_ref', '=', self._name), ('res_id', 'in', self.ids), ('header_ref', 'in', list(keys)),
        ])
        return_ids = set(headers.mapped('res_id'))
        for doc in self:
            doc.is_receipt_return = doc.id in return_ids

    def action_confirm_central_receipt(self):
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        self.to_store_id.check_access('read')
        store = self.to_store_id.sudo()
        employee = user.sudo()
        assigned_stores = (employee.ab_department_ids | employee.ab_employee_ids.department_id).store_id
        if (not self.is_receipt_return or not user.has_group('ab_transfer.group_transfer_receiver')
                or not store.active or store.sales_company_id not in self.env.companies
                or (not user.has_group('ab_transfer.group_transfer_manager')
                    and store not in assigned_stores)):
            raise AccessError(_('You cannot receive this return at the Central store.'))
        receiver = self.env['ab_sales_sync_request']
        receiver._transfer_lock(self.from_store_id.sudo() | store)
        doc = receiver._transfer_engine(self._name).browse(self.id)
        doc.invalidate_recordset(['status'])
        if doc.status in ('pending', 'saved'):
            receiver._transfer_transition(doc, 'receive')
        return False

    @api.model
    def _transfer_view(self, doc, store):
        return {
            'key': doc.transfer_uuid, 'name': doc.name, 'status': doc.status,
            'store': store.code, 'from': doc.from_store_id.code, 'to': doc.to_store_id.code,
            'peer': (doc.to_store_id if store == doc.from_store_id else doc.from_store_id).name,
            'direction': 'outgoing' if store == doc.from_store_id else 'incoming',
            'lines': [dict(batch=l.batch_reference, pieces=l.qty_sent, product=l.product_name,
                           product_code=l.product_code, expiry=fields.Date.to_string(l.expiry_date),
                           line=l.line_uuid, reference_per_piece=scale, rejected=l.qty_rejected,
                           reason=l.rejected_reason, note=l.rejection_note)
                      for l, scale in doc._transfer_batch_info()],
        }

    def _transfer_batch_info(self):
        self.ensure_one()
        sources = self.env['ab_product_source'].browse(self.line_ids.mapped('batch_reference'))
        by_id = {source.id: source for source in sources}
        sales = self.env['ab_sales_sync_request']
        return [(line, sales._reference_per_piece(by_id[line.batch_reference]))
                for line in self.line_ids]


class Line(models.Model):
    _name = 'ab_transfer_line'
    _inherit = ['ab_transfer_line', 'ab_transfer_report_mixin']


class TransferEvent(models.Model):
    _name = 'ab_transfer_report_event'
    _description = 'Branch Transfer Receipt'

    replica_id = fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict')
    token = fields.Char(required=True, readonly=True)
    payload_hash = fields.Char(required=True, readonly=True)
    event = fields.Json(required=True, readonly=True)
    result = fields.Json(required=True, readonly=True)
    _event_unique = models.Constraint('UNIQUE(replica_id, token)', 'This transfer request already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(_('Transfer receipts cannot be changed.'))

    @api.ondelete(at_uninstall=False)
    def _protect_receipt(self):
        raise AccessError(_('Transfer movement history cannot be deleted.'))


class SalesReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _balances(self, stores, products=None):
        balances = {(store, src): qty for store, src, qty in super()._balances(stores, products)}
        inventory = self.env['ab_inventory']
        domain = inventory._transfer_hold_domain(stores)
        if products is not None:
            domain &= fields.Domain('source_id.product_id.code', 'in', products)
        holds = inventory._read_group(domain, ['store_id', 'source_id'], ['qty:sum'])
        self.env['ab_product_source'].browse([src.id for _, src, _ in holds]).check_access('read')
        for store, source, qty in holds:
            balances[store, source] = balances.get((store, source), 0) + qty
        return [(store, source, qty) for (store, source), qty in balances.items()]

    @api.model
    def _transfer_scope(self, serial, origin, code, write=False):
        replica, stores = self._scope(serial, origin, write=write)
        store = stores.filtered(lambda record: record.code == code)
        if (len(store) != 1 or not store.allow_transfer or not replica.sudo().transfer_enabled
                or self._transfer_enrollments(store) != replica.sudo()):
            raise AccessError(_('Stock transfers are not enabled for this store.'))
        return replica, store

    @api.model
    def _transfer_engine(self, model):
        return self.env[model].with_user(SUPERUSER_ID).sudo().with_context(_transfer_engine=TRANSFER_ENGINE)

    @api.model
    def _transfer_document(self, key, store):
        doc = self._transfer_engine('ab_transfer_header').search([
            ('transfer_uuid', '=', _uuid(key)), '|',
            ('from_store_id', '=', store.id), ('to_store_id', '=', store.id),
        ], limit=1)
        if not doc:
            raise AccessError(_('Stock transfer is not available to this store.'))
        return doc

    @api.model
    def _transfer_lock(self, stores):
        for store in stores.sudo().sorted('id'):
            store.lock_for_update()
            store.sales_stock_revision += 1

    @api.model
    def transfer_destinations(self, serial, origin, store):
        """List the configured destinations for a sending store."""
        replica, sender = self._transfer_scope(serial, origin, store)
        destinations = self._transfer_routes(replica, sender)
        return {'rows': [dict(code=r.code, name=r.name) for r in destinations]}

    @api.model
    def _transfer_routes(self, replica, sender):
        configured = replica.sudo().transfer_destination_ids.filtered(
            lambda store: store.active and store.allow_sale and store.allow_transfer and store != sender
            and store.sales_company_id == sender.sudo().sales_company_id
        )
        return configured.filtered(lambda store: len(self._transfer_enrollments(store)) == 1)

    @api.model
    def _transfer_enrollments(self, store):
        return self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('transfer_enabled', '=', True), ('receive_branch_sales', '=', True),
            ('sales_api_user_id', '!=', False), ('sales_origin', '!=', False),
            ('allowed_sales_store_ids', 'in', store.ids),
        ]).filtered(lambda replica: store.sudo().sales_company_id in replica.sales_api_user_id.company_ids)

    @api.model
    def _transfer_return_destination(self, replica, sender, code):
        configured = self.env['ir.config_parameter'].sudo().get_param(
            f'ab_transfer.return_destination.{sender.code}')
        if not configured or configured != code:
            return self.env['ab_store']
        return replica.sudo().transfer_destination_ids.filtered(
            lambda store: store.code == configured and store.active and store.allow_transfer
            and store != sender and store.sales_company_id == sender.sudo().sales_company_id
        )

    @api.model
    def return_purchase_numbers(self, serial, origin, store, keys):
        _, selected, purchases = self._purchase_store(serial, origin, store)
        if (not isinstance(keys, list) or len(keys) > 100
                or any(not isinstance(key, str) or not key.isascii() or not key.isdigit()
                       or len(key) > 10 for key in keys)):
            raise _invalid()
        documents = purchases.sudo().search([
            ('id', 'in', [int(key) for key in keys]), ('store_id', '=', selected.id),
        ])
        return {str(doc.id): doc.doc_code for doc in documents if doc.doc_code}

    @api.model
    def pending_transfer_count(self, serial, origin, store):
        """Count incoming transfers and sender returns requiring attention."""
        _, selected = self._transfer_scope(serial, origin, store)
        return {'count': self._transfer_engine('ab_transfer_header').search_count([
            '|', '&', ('to_store_id', '=', selected.id), ('status', '=', 'pending'),
            '&', ('from_store_id', '=', selected.id), ('status', '=', 'cancel_pending'),
        ])}

    @api.model
    def pending_stock_transfers(self, serial, origin, store, after=0):
        """List pending receipts, dispatches, and sender returns for one store."""
        if after:
            _int(after)
        _, selected = self._transfer_scope(serial, origin, store)
        headers = self._transfer_engine('ab_transfer_header')
        rows = headers.search([
            ('id', '>', after), '|', '&', ('to_store_id', '=', selected.id), ('status', '=', 'pending'),
            '&', ('from_store_id', '=', selected.id), ('status', 'in', ['pending', 'cancel_pending']),
        ], order='id', limit=51)
        return {'rows': [headers._transfer_view(d, selected) for d in rows[:50]],
                'next': rows[49].id if len(rows) > 50 else 0}

    @api.model
    def pending_stock_purchases(self, serial, origin, store, after=0):
        """List released purchase receipts without changing the purchase workflow."""
        if after:
            _int(after)
        _, selected, purchases = self._purchase_store(serial, origin, store)
        domain = self._pending_purchase_domain(selected) & fields.Domain('id', '>', after)
        doc = purchases.sudo().search(domain, order='id', limit=51)
        rows = self._pending_purchase_rows(doc[:50])
        for row, purchase in zip(rows, doc):
            row['invoice_date'] = fields.Date.to_string(purchase.doc_date)
        return {'rows': rows, 'next': doc[49].id if len(doc) > 50 else 0}

    @api.model
    @api.readonly
    def pending_store_inventory(self, serial, origin, store):
        """List positive pending store balances without reopening their documents."""
        _replica, stores = self._scope(serial, origin)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        balances = self.env['ab_inventory']._read_group(
            fields.Domain('store_id', '=', selected.id) & fields.Domain('status', '=', 'pending_store'),
            ['header_id', 'source_id'], ['qty:sum'],
        )
        # Old movements may store either NULL or zero for the integer header reference.
        by_batch = defaultdict(float)
        for header_id, source, total in balances:
            by_batch[header_id or False, source] += float(total)
        # Read only the references attached to the already store-scoped results.
        header_ids = {header_id for (header_id, _source), total in by_batch.items() if header_id and total > 0}
        headers = self.env['ab_inventory_header'].sudo().browse(sorted(header_ids)).exists()
        references = {header.id: header.header_ref for header in headers}
        groups = {}
        for (header_id, source), pieces in by_batch.items():
            if pieces <= 0:
                continue
            group = groups.setdefault(header_id, dict(header_id=header_id, reference=references.get(header_id), lines=[]))
            unit = source.uom_id.display_name if (source and source.basis_box_factor > 0
                                                   and source.basis_physical_per_box > 0
                                                   and source.basis_unit_factor > 0) else False
            group['lines'].append(dict(batch_id=source.id, product=source.product_id.display_name,
                                       pieces=pieces, unit=unit,
                                       quantity=round(source._from_physical(pieces), 8) if unit else None))
        for group in groups.values():
            group['lines'].sort(key=lambda line: line['batch_id'] or 0)
        return dict(rows=sorted(groups.values(), key=lambda row: (not row['header_id'], row['header_id'])))

    @api.model
    def transfer_status(self, serial, origin, store, key):
        """Read the latest state of a transfer touching the caller's store."""
        _, selected = self._transfer_scope(serial, origin, store)
        header = self._transfer_document(key, selected)
        return header._transfer_view(header, selected)

    @api.model
    def transfer_sender_states(self, serial, origin, store, keys):
        """Read completion states for existing reservations at this sending store."""
        _, selected = self._transfer_scope(serial, origin, store)
        if not isinstance(keys, list) or len(keys) > 100:
            raise _invalid()
        docs = self._transfer_engine('ab_transfer_header').search([
            ('from_store_id', '=', selected.id), ('transfer_uuid', 'in', [_uuid(key) for key in keys]),
            ('status', 'in', ['cancel_pending', 'saved', 'cancelled']),
        ])
        return {'states': {doc.transfer_uuid: doc.status for doc in docs}}

    @api.model
    def post_transfer_event(self, serial, origin, store, event):
        """Dispatch, receive, reject, cancel or confirm a returned transfer exactly once."""
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if not isinstance(event, dict) or event.get('action') not in (
                'dispatch', 'receive', 'reject', 'cancel', 'return', 'discrepancy'):
            raise _invalid()
        token, key = _uuid(event.get('token')), _uuid(event.get('key'))
        action = event['action']
        allowed = {'action', 'key', 'token'}
        if action == 'discrepancy':
            allowed.add('discrepancy')
        if action == 'reject':
            allowed.update(('reason', 'revision', 'operator'))
        if action != 'dispatch' and set(event) != allowed:
            raise _invalid()
        if action == 'discrepancy' and not isinstance(event['discrepancy'], dict):
            raise _invalid()
        if action == 'reject':
            revision = event['revision']
            if (not isinstance(revision, str) or len(revision) != 64
                    or any(char not in '0123456789abcdef' for char in revision)):
                raise _invalid()
            event = dict(event, reason=_text(event['reason'], 500).strip(),
                         operator=_text(event['operator'], 512).strip())
        digest = sha256(json.dumps([store, event], sort_keys=True, allow_nan=False).encode()).hexdigest()
        journal = self._transfer_engine('ab_transfer_report_event')
        event_domain = [('replica_id', '=', replica.id), ('token', '=', token)]
        prior = journal.search(event_domain, limit=1)
        if prior:
            if prior.payload_hash != digest:
                raise _invalid()
            return prior.result
        if action == 'dispatch':
            if 'receipt_return' in event and event['receipt_return'] is not True:
                raise _invalid()
            if event.get('receipt_return'):
                destination = self._transfer_return_destination(replica, selected, event.get('to'))
            else:
                destination = self._transfer_routes(replica, selected).filtered(lambda r: r.code == event.get('to'))
            if len(destination) != 1:
                raise AccessError(_('This transfer destination is not authorized.'))
            stores = selected.sudo() | destination
        else:
            header = self._transfer_document(key, selected)
            incoming = action in ('receive', 'discrepancy', 'reject')
            required = header.to_store_id if incoming else header.from_store_id
            if required.id != selected.id or (header.is_receipt_return and incoming):
                raise AccessError(_('This transfer action is not available to this store.'))
            stores = header.from_store_id | header.to_store_id
            if action == 'reject' and not self._transfer_rejection_matches(header, selected, event['revision']):
                return dict(state='changed', key=key, token=token, store=store)
        self._transfer_lock(stores)
        prior = journal.search(event_domain, limit=1)
        if prior:
            if prior.payload_hash != digest:
                raise _invalid()
            return prior.result
        if action == 'dispatch':
            if event.get('db_serial') != serial or type(event.get('db_serial')) is not int:
                raise _invalid()
            result = self._transfer_dispatch(replica, selected, destination, key, event)
        else:
            header.invalidate_recordset(['status'])
            if action == 'reject':
                if not self._transfer_rejection_matches(header, selected, event['revision']):
                    return dict(state='changed', key=key, token=token, store=store)
                # Keep both legs pending. Only the sender confirming physical
                # return may release the original stock hold.
                result = self._transfer_transition(header, 'cancel')
            else:
                result = (self._transfer_discrepancy(header, event['discrepancy']) if action == 'discrepancy'
                          else self._transfer_transition(header, action))
        result = dict(result, key=key, token=token, store=store)
        journal.create(dict(replica_id=replica.id, token=token, payload_hash=digest, result=result, event=event))
        return result

    @api.model
    def _transfer_rejection_matches(self, header, store, revision):
        if header.status != 'pending':
            return False
        view = header._transfer_view(header, store)
        snapshot = [view['key'], view.get('to'), view['status'], view['lines']]
        return sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest() == revision

    @api.model
    def _transfer_dispatch(self, replica, sender, destination, key, event):
        headers = self._transfer_engine('ab_transfer_header')
        serial = replica.db_serial
        source_id = _int(event.get('res_id'))
        if headers.search_count(['|', ('transfer_uuid', '=', key), '&',
                                 ('db_serial', '=', serial), ('res_id', '=', source_id)], limit=1):
            raise _invalid()
        lines = event.get('lines')
        currency = sender.sudo().sales_company_id.currency_id
        receipt_return = event.get('receipt_return', False)
        if (not isinstance(lines, list) or not lines or (not receipt_return and len(lines) > 100)
                or event.get('currency') != currency.name
                or event.get('transport') not in ('delivery', 'company_car', 'private_car')):
            raise _invalid()
        if any(not isinstance(row, dict) for row in lines):
            raise _invalid()
        sources = self.env['ab_product_source'].browse([_int(row.get('batch')) for row in lines]).exists()
        sources.check_access('read')
        by_id = {s.id: s for s in sources}
        balances = {s.id: qty for _, s, qty in self._balances(sender, [s.product_id.code for s in sources])}
        totals = [0.0, 0.0]
        ids, uuids, products = set(), set(), set()
        commands = []
        for row in lines:
            batch = by_id.get(row['batch'])
            line_id, line_uuid = _int(row.get('res_id')), _uuid(row.get('line_uuid'))
            qty = _int(row.get('pieces'))
            if (line_id in ids or line_uuid in uuids or not batch
                    or batch.product_id.code != row.get('product_code')):
                raise _invalid()
            if (batch.exp_date and batch.exp_date < fields.Date.context_today(self)
                    or balances.get(batch.id, 0) < qty):
                return {'state': 'refused'}
            balances[batch.id] -= qty
            ids.add(line_id)
            uuids.add(line_uuid)
            products.add(row['product_code'])
            price, cost = _number(row.get('unit_price')), _number(row.get('unit_cost'))
            extended_price, extended_cost = currency.round(qty * price), currency.round(qty * cost)
            totals[0] += extended_price
            totals[1] += extended_cost
            commands.append(fields.Command.create(dict(
                res_id=line_id, db_serial=serial, line_uuid=line_uuid, batch_reference=batch.id,
                product_code=row['product_code'], product_name=_text(row.get('product_name'), 256),
                expiry_date=row.get('expiry') or False, qty_sent=qty,
                unit_price=price, unit_cost=cost, line_price=extended_price, line_cost=extended_cost,
            )))
        doc = headers.create(dict(
            name=_text(event.get('name')), transfer_uuid=key, db_serial=serial, res_id=source_id,
            from_store_id=sender.id, to_store_id=destination.id, company_id=sender.sudo().sales_company_id.id,
            currency_id=currency.id, status='pending', transmitted_by=event['transport'],
            description=_text(event['description'], 4000) if event.get('description') else False,
            delivery_name=_text(event['delivery_name'], 256) if event.get('delivery_name') else False,
            dispatched_at=fields.Datetime.now(), product_count=len(products),
            total_price=totals[0], total_cost=totals[1], line_ids=commands,
        ))
        ref = ('transfer-return/' if receipt_return else 'transfer/') + key
        inv_header = self._transfer_engine('ab_inventory_header').create(dict(
            header_ref=ref, model_ref=doc._name, res_id=doc.id, store_id=sender.id, to_store_id=destination.id,
        ))
        self._transfer_engine('ab_inventory').create([
            dict(header_id=inv_header.id, header_ref=ref, model_ref=line._name, res_id=line.id,
                 store_id=store.id, source_id=line.batch_reference, qty=sign * line.qty_sent,
                 status='pending_main' if receipt_return and sign > 0 else 'pending_store')
            for line in doc.line_ids for store, sign in ((sender, -1), (destination, 1))
        ])
        return {'state': 'pending'}

    @api.model
    def _transfer_discrepancy(self, doc, discrepancy):
        line = doc.line_ids.filtered(lambda row: row.line_uuid == discrepancy.get('line'))
        qty = _int(discrepancy.get('pieces'))
        reason = discrepancy.get('reason')
        note = discrepancy.get('note')
        if (not line or qty > line.qty_sent or reason not in ('wrong_product', 'wrong_quantity', 'damaged', 'other')
                or not isinstance(note, str) or len(note) > 500 or (reason == 'other' and not note.strip())):
            raise _invalid()
        if doc.status == 'pending':
            line.write(dict(qty_rejected=qty, rejected_reason=reason, rejection_note=note))
        return {'state': doc.status}

    @api.model
    def _transfer_transition(self, doc, action):
        transitions = {
            'receive': ('pending', 'saved'), 'cancel': ('pending', 'cancel_pending'),
            'return': ('cancel_pending', 'cancelled'),
        }
        expected, target = transitions[action]
        if doc.status != expected:
            return {'state': doc.status}
        if target != 'cancel_pending':
            receipt_return = doc.is_receipt_return
            reference = ('transfer-return/' if receipt_return else 'transfer/') + doc.transfer_uuid
            moves = self._transfer_engine('ab_inventory').search([
                ('header_ref', '=', reference), ('model_ref', '=', 'ab_transfer_line'),
            ])
            expected_moves = {(line.id, store.id, sign * line.qty_sent, line.batch_reference)
                              for line in doc.line_ids
                              for store, sign in ((doc.from_store_id, -1), (doc.to_store_id, 1))}
            if (len(moves) != len(expected_moves)
                    or any(m.status != ('pending_main' if receipt_return and m.store_id == doc.to_store_id
                                        else 'pending_store') for m in moves)
                    or {(m.res_id, m.store_id.id, m.qty, m.source_id.id) for m in moves} != expected_moves):
                raise _invalid()
            moves.write({'status': target})
        values = {'status': target}
        if target == 'saved':
            values['received_at'] = fields.Datetime.now()
            for line in doc.line_ids:
                line.write(dict(qty_received=line.qty_sent, qty_rejected=0))
        elif target == 'cancelled':
            values['cancelled_at'] = fields.Datetime.now()
        doc.write(values)
        return {'state': target}
