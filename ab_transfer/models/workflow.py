from functools import partial
from hashlib import sha256
import json
from math import isclose, isfinite
from uuid import NAMESPACE_URL, UUID, uuid5

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.addons.ab_sales.models.reporting_fields import ReportingValues, reporting_input
from odoo.addons.ab_sales.models.sales_metadata import (
    merge_sync_evidence, sync_header_values, sync_metadata_input, with_sync_metadata,
)
from odoo.exceptions import AccessError, ValidationError

from .inventory import TRANSFER_ENGINE


_TRANSFER_RECEIPT_REPORTING_FIELDS = frozenset({'delivery_id'})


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
        if receiver._branch_pending_stores(store):
            raise AccessError(_('You cannot receive this return at the Central store.'))
        receiver._transfer_lock(self.from_store_id.sudo() | store)
        doc = receiver._transfer_engine(self._name).browse(self.id)
        doc.invalidate_recordset(['status'])
        if doc.status in ('pending', 'saved'):
            receiver._transfer_receive(doc)
        return False

    @api.model
    def _transfer_view(self, doc, store):
        return {
            'key': doc.transfer_uuid, 'name': doc.name, 'status': doc.status,
            'store': store.code, 'from': doc.from_store_id.code, 'to': doc.to_store_id.code,
            'from_store_id': doc.from_store_id.id, 'to_store_id': doc.to_store_id.id,
            'peer': (doc.to_store_id if store == doc.from_store_id else doc.from_store_id).name,
            'direction': 'outgoing' if store == doc.from_store_id else 'incoming',
            'stock_move_reason': doc.stock_move_reason,
            'return_receipt': doc.db_serial == 0,
            'lines': [dict(batch=l.batch_reference, pieces=l.qty_sent, product=l.product_name,
                            product_code=l.product_code, expiry=fields.Date.to_string(l.expiry_date),
                            line=l.line_uuid, reference_per_piece=terms['reference_per_piece'], rejected=l.qty_rejected,
                            reason=l.rejected_reason, note=l.rejection_note,
                            **({'batch_revision': terms['version']} if terms['version'] != 1 else {}),
                            **({'stock_reference_per_piece': terms['stock_reference_per_piece']}
                               if 'stock_reference_per_piece' in terms else {}))
                       for l, terms in doc._transfer_batch_info()],
        }

    def _transfer_batch_info(self):
        self.ensure_one()
        sources = self.env['ab_product_source'].browse(self.line_ids.mapped('batch_reference'))
        by_id = {source.id: source for source in sources}
        return [(line, by_id[line.batch_reference]._stock_batch_revision(
            self.from_store_id, line._dispatch_batch_revision()))
                 for line in self.line_ids]


class Line(models.Model):
    _name = 'ab_transfer_line'
    _inherit = ['ab_transfer_line', 'ab_transfer_report_mixin']

    def _dispatch_batch_revision(self):
        self.ensure_one()
        return (self.sudo().json_metadata or {}).get('_batch_revision', 1)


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
    def _branch_sync_handlers(self):
        return {
            **super()._branch_sync_handlers(),
            **{f'transfer.{action}': partial(self._sync_transfer_event, action)
               for action in ('dispatch', 'receive', 'reject', 'cancel')},
        }

    @api.model
    def _branch_sync_optional_fields(self, model_name):
        allowed = super()._branch_sync_optional_fields(model_name)
        return allowed | {'description', 'delivery_name'} if model_name == 'ab_transfer_header' else allowed

    @api.model
    def _sync_transfer_event(self, action, serial, origin, store, payload, optional):
        if payload.get('action', action) != action:
            raise _invalid()
        event = with_sync_metadata(dict(payload, action=action), optional)
        return self.post_transfer_event(serial, origin, store, event)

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
            store._advance_sales_stock_revision()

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
        # Dispatch stages pending stock; the receiving branch still has to register its identity.
        return configured.filtered(
            lambda store: len(self._transfer_enrollments(store, require_identity=False)) == 1)

    @api.model
    def _transfer_enrollments(self, store, *, require_identity=True):
        domain = fields.Domain([
            ('active', '=', True), ('transfer_enabled', '=', True), ('receive_branch_sales', '=', True),
            ('sales_api_user_id', '!=', False),
            ('allowed_sales_store_ids', 'in', store.ids),
        ])
        if require_identity:
            domain &= fields.Domain('sales_origin', '!=', False)
        return self.env['ab_replica_db'].sudo().search(domain).filtered(
            lambda replica: store.sudo().sales_company_id in replica.sales_api_user_id.company_ids)

    @api.model
    def _transfer_return_destination(self, replica, sender, code):
        configured = self.env['ir.config_parameter'].sudo().get_param(
            f'ab_transfer.return_destination.{sender.code}')
        if not configured or configured != code:
            return self.env['ab_store']
        return replica.sudo().transfer_destination_ids.filtered(
            lambda store: store.code == configured and store.active and store.allow_transfer
            and store != sender and store.sales_company_id == sender.sudo().sales_company_id
        ).filtered(lambda store: not self._branch_pending_stores(store))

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
        """Count incoming transfers and linked return receipts."""
        _, selected = self._transfer_scope(serial, origin, store)
        return {'count': self._transfer_engine('ab_transfer_header').search_count([
            ('to_store_id', '=', selected.id), ('status', '=', 'pending'),
        ])}

    @api.model
    def pending_stock_transfers(self, serial, origin, store, after=0):
        """List pending receipts and dispatches for one store."""
        if after:
            _int(after)
        _, selected = self._transfer_scope(serial, origin, store)
        headers = self._transfer_engine('ab_transfer_header')
        rows = headers.search([
            ('id', '>', after), ('status', '=', 'pending'), '|',
            ('to_store_id', '=', selected.id), '&', ('from_store_id', '=', selected.id), ('db_serial', '!=', 0),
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
    def pending_store_inventory(self, serial, origin, store, receipt_view=False, count_only=False,
                                include_registrations=False):
        """Project pending stock after checking the destination's Branch scope."""
        replica, stores = self._scope(serial, origin)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        include_registrations = include_registrations and self._standalone_pending_enrollments(selected) == replica.sudo()
        inventory = self.env['ab_inventory_header']
        moves = inventory._pending_store_movements(selected).filtered(
            lambda move: not (move.header_ref or '').startswith('batch-recount/'))
        groups = moves.grouped('header_id')
        headers = inventory.sudo().browse(sorted(header_id for header_id in groups if header_id)).exists()
        standalone = {}
        registrations = {}
        for header in headers:
            eligible = self._standalone_pending_selection(header, groups[header.id], selected)
            revision = self._standalone_pending_revision(header, eligible, selected)
            if revision:
                standalone[header.id] = (eligible, revision)
            if include_registrations:
                zero_moves = self._zero_opening_pending(header, groups[header.id], selected)
                stamp = self._standalone_pending_revision(header, zero_moves, selected, registration=True)
                if stamp:
                    registrations[header.id] = dict(header_id=header.id, reference=header.header_ref,
                                                    lines=self._zero_opening_display(zero_moves),
                                                    revision=stamp, registration=True)
        if count_only:
            return {'standalone_header_ids': sorted(standalone.keys() | registrations.keys())}
        if not receipt_view:
            rows = inventory._pending_store_inventory_rows(moves)
            # Older Branch versions show one row per header. Give them a Receive
            # button only if that entire row matches the receivable snapshot.
            for row in rows:
                header_id = row['header_id']
                receipt = standalone.get(header_id)
                if receipt and receipt[0] == groups[header_id].filtered('qty'):
                    row['revision'] = receipt[1]
            return {'rows': rows}

        claimed = {move.id for selected_moves, _revision in standalone.values() for move in selected_moves}
        overview = inventory._pending_store_inventory_rows(moves.filtered(lambda move: move.id not in claimed))
        eligible = inventory._pending_store_inventory_rows(moves.filtered(lambda move: move.id in claimed))
        for row in eligible:
            row['revision'] = standalone[row['header_id']][1]
        return {'rows': sorted(overview + eligible + list(registrations.values()), key=lambda row: (
            not row['header_id'], row['header_id'], bool(row.get('revision')), bool(row.get('registration')),
        ))}

    @api.model
    def transfer_status(self, serial, origin, store, key, include_slip=False):
        """Read the latest state of a transfer touching the caller's store."""
        _, selected = self._transfer_scope(serial, origin, store)
        header = self._transfer_document(key, selected)
        row = header._transfer_view(header, selected)
        if include_slip:
            row['slip'] = header._transfer_slip_values()
        if header.from_store_id.id == selected.id:
            row['document_state'] = header.status
            row['sender_debited'] = self._transfer_sender_debited(header)
            # Older clients interpret cancelled as permission to release their hold.
            if row['sender_debited'] and header.status == 'cancelled':
                row['status'] = 'saved'
        return row

    @api.model
    def transfer_sender_states(self, serial, origin, store, keys, include_debit=False):
        """Read document state separately from the sender's stock deduction."""
        _, selected = self._transfer_scope(serial, origin, store)
        if not isinstance(keys, list) or len(keys) > 100:
            raise _invalid()
        docs = self._transfer_engine('ab_transfer_header').search([
            ('from_store_id', '=', selected.id), ('transfer_uuid', 'in', [_uuid(key) for key in keys]),
            ('status', 'in', ['pending', 'saved', 'cancelled']), ('db_serial', '!=', 0),
        ])
        returned_ids = set(self._transfer_engine('ab_transfer_header').search([
            ('db_serial', '=', 0), ('res_id', 'in', docs.ids),
        ]).mapped('res_id'))
        if include_debit is True:
            return {'states': {doc.transfer_uuid: doc.status for doc in docs},
                    'debited': [doc.transfer_uuid for doc in docs if self._transfer_sender_debited(
                        doc, returned_ids=returned_ids)]}
        return {'states': {doc.transfer_uuid: 'saved' if doc.id in returned_ids else doc.status
                           for doc in docs if doc.status != 'pending'}}

    @api.model
    def _transfer_sender_debited(self, doc, returned_ids=None):
        if doc.status == 'saved':
            return True
        if doc.status == 'pending':
            return not doc.is_receipt_return and doc.db_serial != 0
        if doc.status == 'cancelled':
            if returned_ids is None:
                return bool(self._transfer_engine('ab_transfer_header').search_count([
                    ('db_serial', '=', 0), ('res_id', '=', doc.id),
                ], limit=1))
            return doc.id in returned_ids
        return False

    @api.model
    def post_transfer_event(self, serial, origin, store, event):
        """Dispatch, receive, reject or cancel a transfer exactly once."""
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if not isinstance(event, dict) or event.get('action') not in (
                'dispatch', 'receive', 'reject', 'cancel', 'discrepancy'):
            raise _invalid()
        token, key = _uuid(event.get('token')), _uuid(event.get('key'))
        action = event['action']
        allowed = {'action', 'key', 'token'}
        optional = sync_metadata_input(event.get('json_metadata', {}))
        if 'json_metadata' in event:
            allowed.add('json_metadata')
        if action == 'discrepancy':
            allowed.add('discrepancy')
        if action == 'reject':
            allowed.update(('reason', 'revision', 'operator'))
        reporting = {}
        if action == 'receive' and 'reporting' in event:
            allowed.add('reporting')
            reporting = reporting_input(event['reporting'], _TRANSFER_RECEIPT_REPORTING_FIELDS)
        elif 'reporting' in event:
            raise _invalid()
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
            return self._transfer_replay(prior, digest, action, key, selected)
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
            if (required.id != selected.id or (header.is_receipt_return and incoming)
                    or (header.db_serial == 0 and action != 'receive')):
                raise AccessError(_('This transfer action is not available to this store.'))
            stores = header.from_store_id | header.to_store_id
            if action == 'reject' and not self._transfer_rejection_matches(header, selected, event['revision']):
                return dict(state='changed', key=key, token=token, store=store)
        self._transfer_lock(stores)
        prior = journal.search(event_domain, limit=1)
        if prior:
            return self._transfer_replay(prior, digest, action, key, selected)
        if action == 'dispatch':
            if event.get('db_serial') != serial or type(event.get('db_serial')) is not int:
                raise _invalid()
            result = self._transfer_dispatch(replica, selected, destination, key, event)
        else:
            header.invalidate_recordset(['status'])
            if action == 'reject' and not self._transfer_rejection_matches(header, selected, event['revision']):
                return dict(state='changed', key=key, token=token, store=store)
            if action in ('reject', 'cancel'):
                if header.status == 'pending':
                    self._transfer_requeue(header)
                result = {'state': header.status}
                if action == 'cancel' and self._transfer_sender_debited(header):
                    # Keep older senders from cancelling their debit.
                    result = dict(state='saved', document_state=header.status, sender_debited=True)
            elif action == 'discrepancy':
                result = self._transfer_discrepancy(header, event['discrepancy'])
            else:
                pending = header.status == 'pending'
                result = self._transfer_receive(header)
                if pending and result['state'] == 'saved' and reporting:
                    converter = ReportingValues(self.env['ab_transfer_header'], selected.sudo(), [reporting],
                                                _TRANSFER_RECEIPT_REPORTING_FIELDS)
                    vals, unresolved = converter.values(reporting)
                    if vals:
                        header.write(vals)
                    if unresolved:
                        merge_sync_evidence(header, {
                            'json_metadata': unresolved,
                            'json_message': {'issues': [dict(field=name, code='unresolved_reference')
                                                        for name in unresolved]},
                        })
            if optional:
                values = sync_header_values(self.env['ab_transfer_header'], selected, optional)
                merge_sync_evidence(header, values)
        result = dict(result, key=key, token=token, store=store)
        journal.create(dict(replica_id=replica.id, token=token, payload_hash=digest, result=result, event=event))
        return result

    @api.model
    def _transfer_replay(self, prior, digest, action, key, store):
        if prior.payload_hash != digest:
            raise _invalid()
        result = prior.result
        if action in ('reject', 'cancel', 'dispatch'):
            doc = self._transfer_document(key, store) if result['state'] != 'refused' else False
            if doc and doc.status == 'cancelled' and self._transfer_sender_debited(doc):
                if action == 'reject':
                    return dict(result, state='cancelled')
                return dict(result, state='saved', document_state='cancelled', sender_debited=True)
            if action == 'dispatch' and doc and self._transfer_sender_debited(doc):
                return dict(result, sender_debited=True)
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
                or serial <= 0 or event.get('currency') != currency.name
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
            version = row.get('batch_revision', 1)
            if type(version) is not int or version <= 0:
                raise _invalid()
            terms = batch._stock_batch_revision(sender)
            target = batch._stock_batch_revision(destination)
            if terms['version'] != version or target['version'] != version:
                raise ValidationError(_('The sending and receiving stores must apply the same batch correction before dispatch.'))
            if (batch.exp_date and batch.exp_date < fields.Date.context_today(self)
                    or balances.get(batch.id, 0) < qty):
                return {'state': 'refused'}
            balances[batch.id] -= qty
            ids.add(line_id)
            uuids.add(line_uuid)
            products.add(row['product_code'])
            price, cost = _number(row.get('unit_price')), _number(row.get('unit_cost'))
            if 'stock_reference_per_piece' in terms:
                if receipt_return:
                    raise ValidationError(_(
                        'This batch was recounted in another unit category. Review the supplier return through the original purchase.'))
                scale = terms['stock_reference_per_piece'] / terms.get('batch_sales_factor', terms['unit_factor'])
                if (not isclose(price, terms['price'] * scale, abs_tol=1e-8, rel_tol=0)
                        or not isclose(cost, terms['unit_cost'] * scale, abs_tol=1e-8, rel_tol=0)):
                    raise _invalid()
            extended_price, extended_cost = currency.round(qty * price), currency.round(qty * cost)
            totals[0] += extended_price
            totals[1] += extended_cost
            commands.append(fields.Command.create(dict(
                res_id=line_id, db_serial=serial, line_uuid=line_uuid, batch_reference=batch.id, source_id=batch.id,
                product_code=row['product_code'], product_name=_text(row.get('product_name'), 256),
                expiry_date=row.get('expiry') or False, qty_sent=qty,
                unit_price=price, unit_cost=cost, line_price=extended_price, line_cost=extended_cost,
                **({'json_metadata': {'_batch_revision': version}} if version != 1 else {}),
            )))
        optional = dict(event.get('json_metadata', {}))
        for name in ('description', 'delivery_name'):
            if event.get(name):
                optional[name] = event[name]
        metadata = sync_header_values(self.env['ab_transfer_header'], sender, optional,
                                      allowed=self._branch_sync_optional_fields('ab_transfer_header'),
                                      max_lengths={'description': 4000, 'delivery_name': 256})
        doc = headers.create(dict(
            metadata,
            name=_text(event.get('name')), transfer_uuid=key, db_serial=serial, res_id=source_id,
            from_store_id=sender.id, to_store_id=destination.id, company_id=sender.sudo().sales_company_id.id,
            currency_id=currency.id, status='pending', transmitted_by=event['transport'],
            stock_move_reason=event.get('stock_move_reason') or False,
            dispatched_at=fields.Datetime.now(), product_count=len(products),
            total_price=totals[0], total_cost=totals[1], line_ids=commands,
        ))
        ref = ('transfer-return/' if receipt_return else 'transfer/') + key
        inv_header = self._transfer_engine('ab_inventory_header').create(dict(
            header_ref=ref, model_ref=doc._name, res_id=doc.id, store_id=sender.id, to_store_id=destination.id,
            stock_move_reason=doc.stock_move_reason,
        ))
        states = {-1: 'pending_store', 1: 'pending_main'} if receipt_return else {-1: 'saved', 1: 'pending_store'}
        self._transfer_engine('ab_inventory').create([
            dict(header_id=inv_header.id, header_ref=ref, model_ref=line._name, res_id=line.id,
                 store_id=store.id, source_id=line.batch_reference, qty=sign * line.qty_sent,
                 status=states[sign])
            for line in doc.line_ids for store, sign in ((sender, -1), (destination, 1))
        ])
        return dict(state='pending', sender_debited=not receipt_return)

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
    def _transfer_legs(self, doc):
        """Check every original movement against its document before posting."""
        purchase_return = doc.is_receipt_return
        ref = ('transfer-return/' if purchase_return else 'transfer/') + doc.transfer_uuid
        header = self._transfer_engine('ab_inventory_header').search([
            ('header_ref', '=', ref), ('model_ref', '=', doc._name), ('res_id', '=', doc.id),
        ])
        if len(header) != 1 or header.store_id != doc.from_store_id or header.to_store_id != doc.to_store_id:
            raise _invalid()
        moves = self._transfer_engine('ab_inventory').search([
            ('header_id', '=', header.id), ('model_ref', '=', 'ab_transfer_line'),
        ])
        expected = {(line.id, doc.to_store_id.id, line.qty_sent, line.batch_reference)
                    for line in doc.line_ids}
        if doc.db_serial != 0:
            expected.update((line.id, doc.from_store_id.id, -line.qty_sent, line.batch_reference)
                            for line in doc.line_ids)
        if (not expected or len(moves) != len(expected) or any(m.header_ref != ref for m in moves)
                or {(m.res_id, m.store_id.id, m.qty, m.source_id.id) for m in moves} != expected):
            raise _invalid()
        return moves.filtered(lambda m: m.qty < 0), moves.filtered(lambda m: m.qty > 0)

    @api.model
    def _transfer_receive(self, doc):
        if doc.status != 'pending':
            return {'state': doc.status}
        debits, credits = self._transfer_legs(doc)
        states = ('pending_store', 'pending_main') if doc.is_receipt_return else ('saved', 'pending_store')
        if any(m.status != states[0] for m in debits) or any(m.status != states[1] for m in credits):
            raise _invalid()
        (debits | credits).filtered(lambda move: move.status != 'saved').write({'status': 'saved'})
        doc.write(dict(status='saved', received_at=fields.Datetime.now()))
        for line in doc.line_ids:
            line.write(dict(qty_received=line.qty_sent, qty_rejected=0))
        return {'state': 'saved'}

    @api.model
    def _transfer_requeue(self, doc):
        """Close the original credit and create one receivable return under the same locks."""
        store = doc.from_store_id
        if (doc.db_serial <= 0 or not (store.active and store.allow_sale and store.allow_transfer)
                or len(self._transfer_enrollments(store)) != 1):
            raise _invalid()
        debits, credits = self._transfer_legs(doc)
        debit_states = set(debits.mapped('status'))
        credit_state = 'pending_main' if doc.is_receipt_return else 'pending_store'
        if debit_states not in ({'saved'}, {'pending_store'}) or any(m.status != credit_state for m in credits):
            raise _invalid()
        key = str(uuid5(NAMESPACE_URL, 'ab-transfer-reversal:' + doc.transfer_uuid))
        new = self._transfer_engine(doc._name).create(dict(
            name=f'{doc.name}/R', transfer_uuid=key, db_serial=0, res_id=doc.id,
            from_store_id=doc.to_store_id.id, to_store_id=doc.from_store_id.id,
            company_id=doc.company_id.id, currency_id=doc.currency_id.id, status='pending',
            transmitted_by=doc.transmitted_by, dispatched_at=fields.Datetime.now(),
            product_count=doc.product_count, total_price=doc.total_price, total_cost=doc.total_cost,
            line_ids=[fields.Command.create(dict(
                res_id=line.id, db_serial=0, line_uuid=str(uuid5(NAMESPACE_URL, key + ':' + line.line_uuid)),
                batch_reference=line.batch_reference, source_id=line.batch_reference,
                product_code=line.product_code, product_name=line.product_name,
                expiry_date=line.expiry_date, qty_sent=line.qty_sent, unit_price=line.unit_price,
                unit_cost=line.unit_cost, line_price=line.line_price, line_cost=line.line_cost,
                **({'json_metadata': {'_batch_revision': line._dispatch_batch_revision()}}
                   if line._dispatch_batch_revision() != 1 else {}),
            )) for line in doc.line_ids],
        ))
        ref = 'transfer/' + key
        receipt = self._transfer_engine('ab_inventory_header').create(dict(
            header_ref=ref, model_ref=new._name, res_id=new.id, store_id=new.from_store_id.id,
            to_store_id=new.to_store_id.id,
        ))
        self._transfer_engine('ab_inventory').create([
            dict(header_id=receipt.id, header_ref=ref, model_ref=line._name, res_id=line.id,
                 store_id=new.to_store_id.id, source_id=line.batch_reference, qty=line.qty_sent,
                 status='pending_store')
            for line in new.line_ids
        ])
        debits.filtered(lambda move: move.status != 'saved').write({'status': 'saved'})
        credits.write({'status': 'cancelled'})
        doc.write(dict(status='cancelled', cancelled_at=doc.cancelled_at or fields.Datetime.now()))
