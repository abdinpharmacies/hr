from collections import defaultdict
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError

from .inventory import RESERVATION_PREFIX, TRANSFER_ENGINE


STANDALONE_RECEIPT_PREFIX = 'pending-receipt/'


def _key(value):
    try:
        return str(UUID(value))
    except (TypeError, ValueError, AttributeError):
        raise ValidationError(_('Invalid transfer reference.')) from None


def _positive(value):
    return type(value) is int and 0 < value < 2**31


class BranchTransferLine(models.Model):
    _inherit = 'ab_transfer_line'

    source_id = fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict',
                                groups='base.group_system')
    available_qty = fields.Integer(compute='_compute_available_qty')

    @api.depends('header_id.from_store_id', 'source_id', 'header_status')
    def _compute_available_qty(self):
        for line in self:
            line.available_qty = 0
        drafts = self.filtered(lambda line: line.header_status == 'draft')
        if not drafts:
            return
        moves = self.env['ab_inventory'].sudo()
        stores = drafts.header_id.from_store_id
        sources = drafts.sudo().source_id
        domain = (fields.Domain('store_id', 'in', stores.ids) & fields.Domain('status', '=', 'saved')
                  | moves._transfer_hold_domain(stores))
        rows = moves._read_group(domain & fields.Domain('source_id', 'in', sources.ids),
                                 ['store_id', 'source_id'], ['qty:sum'])
        amounts = {(store.id, source.id): qty for store, source, qty in rows}
        for line in drafts:
            line.available_qty = amounts.get((line.header_id.from_store_id.id, line.sudo().source_id.id), 0)

    @api.model_create_multi
    def create(self, vals_list):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_transfer(self):
        raise AccessError(_('Transfer movement history cannot be deleted.'))


class LocalMovementHeader(models.Model):
    _inherit = 'ab_inventory_header'

    transfer_key = fields.Char(readonly=True, copy=False)
    transfer_outbox = fields.Json(readonly=True, copy=False, groups='base.group_system')
    transfer_queued = fields.Boolean(readonly=True, copy=False, index=True)
    _transfer_local_unique = models.Constraint('UNIQUE(store_id, transfer_key)', 'The local transfer already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        if any({'transfer_key', 'transfer_outbox', 'transfer_queued'} & vals.keys() for vals in vals_list):
            self._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        if {'transfer_key', 'transfer_outbox', 'transfer_queued'} & vals.keys():
            self._check_transfer_engine()
        return super().write(vals)


class LocalSalesInventory(models.Model):
    _inherit = 'ab_sales_inventory'

    @api.model
    def _sales_local_sources(self, store, products):
        amounts = super()._sales_local_sources(store, products)
        moves = self.env['ab_inventory'].sudo()
        domain = moves._transfer_hold_domain(store) & fields.Domain('source_id.product_id', 'in', products.ids)
        for source, qty in moves._read_group(domain, ['source_id'], ['qty:sum']):
            ref = source.res_id
            if ref in amounts:
                amounts[ref] = (source, amounts[ref][1] + qty)
        return amounts

    @api.model
    def _sales_local_sellable_balances(self, store, products, *, all_products=False):
        amounts = super()._sales_local_sellable_balances(store, products, all_products=all_products)
        if not amounts:
            return amounts
        moves = self.env['ab_inventory'].sudo()
        today = fields.Date.context_today(self)
        domain = (moves._transfer_hold_domain(store)
                  & fields.Domain('source_id.product_id', 'in', list(amounts))
                  & fields.Domain('source_id.res_id', '>', 0)
                  & fields.Domain('source_id.sales_reference_per_piece', '>', 0)
                  & (fields.Domain('source_id.exp_date', '=', False)
                     | fields.Domain('source_id.exp_date', '>=', today)))
        held = dict(moves._read_group(domain, ['source_id'], ['qty:sum']))
        if not held:
            return amounts
        saved = dict(moves._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'),
            ('source_id', 'in', [s.id for s in held]),
        ], ['source_id'], ['qty:sum']))
        for source, hold in held.items():
            qty = min(max(saved.get(source, 0), 0), -hold)
            product = source.product_id
            terms = source._stock_batch_revision(store)
            if product.uom_id.factor > 0 and source._stock_package_available(terms):
                amounts[product.id] = max(0, amounts[product.id]
                                           - qty * terms['reference_per_piece'] / terms.get('batch_sales_factor', product.uom_id.factor))
        return amounts


class BranchTransfer(models.Model):
    _inherit = 'ab_transfer_header'

    delivery_id = fields.Many2one('ab_hr_employee', readonly=True, ondelete='restrict')
    is_incoming_copy = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        self.env['ab_inventory_header']._check_transfer_engine()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_transfer(self):
        raise AccessError(_('Transfer movement history cannot be deleted.'))

    @api.model
    def _transfer_local(self, name):
        return self.env[name].sudo().with_context(_transfer_engine=TRANSFER_ENGINE)

    @api.model
    def _transfer_replica(self):
        replica = self.env['ab_replica_db'].get_current_from_config()
        if not replica or not replica.active:
            raise AccessError(_('This Branch is not configured for stock transfers.'))
        return replica

    @api.model
    def _transfer_backend_stores(self):
        user = self.env.user
        if not user.has_group('ab_transfer.group_transfer_reader'):
            raise AccessError(_('Pending stock access is required.'))
        stores = self._transfer_replica().allowed_sales_store_ids
        if not user.has_group('ab_transfer.group_transfer_manager'):
            stores &= user.sudo().inventory_store_ids
        return stores.filtered(lambda r: r.active and r.allow_sale and r.company_id in self.env.companies)

    @api.model
    def pending_stock_stores(self):
        return [{'id': store.id, 'name': store.name} for store in self._transfer_backend_stores().sorted('name')]

    @api.model
    def _transfer_scope(self, store_id, session_token=False):
        if not _positive(store_id):
            raise AccessError(_('Select an authorized store.'))
        if session_token:
            pos = self.env['ab_sales_pos_api']
            store = pos._online_stock_store(store_id)
            result = {}
            for kind, screen in (('transfer', 'allow_transfer_screen'), ('purchase', 'allow_purchase_receipt_screen')):
                try:
                    session, perms = pos._branch_stock_employee(store.id, session_token, screen)
                except AccessError:
                    continue
                if kind == 'transfer':
                    result.update(transfer=True, receive=perms.get('allow_transfer_receive', False),
                                  dispatch=perms.get('allow_transfer_dispatch', False),
                                  receiver=session.employee_id.display_name)
                else:
                    result.update(purchase=True, approve=perms.get('allow_purchase_receipt_approve', False),
                                  employee=session.employee_id.display_name)
            if not result:
                raise AccessError(_('Pending stock access is required.'))
            return store, result
        if isinstance(session_token, str):
            raise AccessError(_('Sign in to the POS for this branch.'))
        store = self._transfer_backend_stores().filtered(lambda r: r.id == store_id)
        if not store:
            raise AccessError(_('Select an authorized store.'))
        user = self.env.user
        return store, dict(transfer=True, purchase=True,
                           receive=user.has_group('ab_transfer.group_transfer_receiver'),
                           approve=user.has_group('ab_transfer.group_transfer_receiver'),
                           dispatch=user.has_group('ab_transfer.group_transfer_operator'))

    @api.model
    def _transfer_rpc(self, method, store, **payload):
        inventory = self.env['ab_sales_inventory']
        try:
            if method == 'post_transfer_event':
                event = payload['event']
                action = event['action']
                if action in ('dispatch', 'receive', 'reject', 'cancel'):
                    return inventory._branch_sync_rpc(f'transfer.{action}', store.code, event)
            return inventory._sales_stock_rpc(method, store=store.code, **payload)
        except (requests.RequestException, ValueError) as exc:
            if (isinstance(exc, requests.HTTPError) and exc.response is not None
                    and exc.response.status_code in (401, 403)):
                raise AccessError(_('Central did not authorize this stock operation.')) from None
            raise UserError(_('Central did not confirm the stock operation. Retry the original request.')) from None

    @api.model
    def pending_stock_page(self, store_id, kind, after=0, session_token=False):
        if kind == 'reservation' and not after:
            store, rights = self._transfer_scope(store_id, session_token)
            if not rights.get('transfer'):
                return dict(rows=[], enabled=False, next=0, rights=rights)
            result = self._transfer_rpc('pending_branch_reservation_releases', store)
            rows = self._pending_display_prices(store, kind, result['rows'])
            return dict(result, rows=rows, enabled=True, next=0, rights=rights)
        if kind == 'inventory' and not after:
            store, rights = self._transfer_scope(store_id, session_token)
            if not rights.get('transfer'):
                return dict(rows=[], enabled=False, next=0, rights=rights)
            rows = self._pending_display_prices(store, kind, self._pending_inventory_rows(store, rights))
            return dict(rows=rows, enabled=True, next=0, rights=rights)
        if kind not in ('transfer', 'purchase') or (after != 0 and not _positive(after)):
            raise ValidationError(_('Invalid pending stock request.'))
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get(kind):
            return {'rows': [], 'next': 0, 'enabled': False, 'rights': rights}
        method = 'pending_stock_transfers' if kind == 'transfer' else 'pending_stock_purchases'
        try:
            result = self._transfer_rpc(method, store, after=after)
        except (AccessError, UserError):
            if kind == 'purchase':
                raise
            # Local outbox rows remain actionable during a Central outage.
            result = {'rows': [], 'next': 0}
            enabled = False
        else:
            enabled = True
        if kind == 'transfer' and not after:
            if enabled:
                self._transfer_sync_sender(store)
                try:
                    with self.env.cr.savepoint():
                        self._sync_reservation_releases(store)
                except (AccessError, LockError, UserError, ValidationError):
                    pass
            local = self._transfer_local('ab_inventory_header').search([
                ('store_id', '=', store.id), ('transfer_queued', '=', True),
                ('header_ref', 'not like', STANDALONE_RECEIPT_PREFIX + '%'),
            ], order='id', limit=100)
            queued = {row.transfer_key: row for row in local}
            result['rows'] = [r for r in result['rows'] if r['key'] not in queued]
            for header in local:
                envelope = header.transfer_outbox
                result['rows'].insert(0, dict(envelope['display'], retry=envelope['event']['action']))
            reservations = self._transfer_local('ab_inventory_header').search([
                ('store_id', '=', store.id), ('header_ref', '=like', RESERVATION_PREFIX + '%'),
                ('transfer_queued', '=', False),
            ], order='id desc', limit=50)
            result['rows'] = [h.transfer_outbox['display'] for h in reservations] + result['rows']
            if rights.get('dispatch'):
                drafts = self._transfer_local(self._name).search([
                    ('from_store_id', '=', store.id), ('status', '=', 'draft'), ('is_incoming_copy', '=', False),
                ], order='id desc', limit=50)
                for doc in drafts.filtered(lambda record: record.transfer_uuid not in queued):
                    result['rows'].insert(0, self._transfer_draft_display(doc))
        if kind == 'purchase':
            result['rows'] = self._pending_display_prices(store, kind, result['rows'])
        return dict(result, enabled=enabled, rights=rights)

    @api.model
    def _transfer_sync_sender(self, store):
        # Reconcile document status even after the dispatch debit has posted.
        # Never create destination credit from a status lookup.
        docs = self._transfer_local(self._name).search([
            ('from_store_id', '=', store.id), ('is_incoming_copy', '=', False), ('status', '=', 'pending'),
        ], order='id')
        updates = []
        for offset in range(0, len(docs), 100):
            chunk = docs[offset:offset + 100]
            by_key = {doc.transfer_uuid: doc for doc in chunk}
            headers = self._transfer_local('ab_inventory_header').search([
                ('store_id', '=', store.id), ('transfer_key', 'in', list(by_key)), ('transfer_queued', '=', False),
            ])
            if not headers:
                continue
            try:
                result = self._transfer_rpc('transfer_sender_states', store, keys=headers.mapped('transfer_key'),
                                            include_debit=True)
            except (AccessError, UserError):
                break
            states, debited = result['states'], set(result['debited'])
            held_headers = {ref for ref, in self._transfer_local('ab_inventory')._read_group([
                ('header_id', 'in', headers.ids), ('model_ref', '=', 'ab_transfer_line'),
                ('status', '=', 'pending_store'), ('qty', '<', 0),
            ], ['header_id'])}
            for header in headers:
                key = header.transfer_key
                if states.get(key) in ('saved', 'cancelled') or (key in debited and header.id in held_headers):
                    updates.append((header, by_key[key], states[key], key in debited))
        if updates:
            store._sales_ledger_lock()
            self._transfer_local('ab_inventory_header').browse([h.id for h, _, _, _ in updates]).invalidate_recordset(
                ['transfer_queued'])
            docs.invalidate_recordset(['status'])
            for header, doc, state, debited in updates:
                if not header.transfer_queued and doc.status == 'pending':
                    self._transfer_apply_state(header, doc, state, 'refresh', debited)

    @api.model
    def pending_stock_count(self, store_id, session_token, kind=False):
        if not session_token:
            raise AccessError(_('Sign in to the POS for this branch.'))
        if kind not in (False, 'purchase', 'transfer', 'incoming'):
            raise ValidationError(_('Invalid pending stock request.'))
        store, rights = self._transfer_scope(store_id, session_token)
        count = 0
        if rights.get('purchase') and kind != 'transfer':
            count += self._transfer_rpc('pending_purchase_receipt', store, count_only=True)['pending_count']
        if rights.get('transfer') and kind != 'purchase':
            try:
                count += self._transfer_rpc('pending_transfer_count', store)['count']
            except AccessError:
                pass
        if kind == 'incoming' and rights.get('receive'):
            try:
                count += self._transfer_rpc('pending_branch_reservation_releases', store, count_only=True)['count']
            except (AccessError, UserError):
                pass
            try:
                inventory = self._transfer_rpc('pending_store_inventory', store, count_only=True,
                                               include_registrations=True)
                ids = inventory.get('standalone_header_ids', [])
            except (AccessError, UserError):
                ids = []
            # A lost acknowledgement can hide a Central balance before the
            # Branch credits it. Count the original queued receipt once.
            count += len(set(ids) | set(self._standalone_receipts(store).mapped('res_id')))
        return count

    @api.model
    def transfer_options(self, store_id, query='', session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        store = self.env['ab_sales_inventory']._sales_stock_scope(store)
        if not isinstance(query, str) or len(query) > 120:
            raise ValidationError(_('Invalid product search.'))
        if not query.strip():
            return self._transfer_rpc('transfer_destinations', store)
        products = self.env['ab_product'].search([
            '|', ('code', 'ilike', query), ('name', 'ilike', query),
        ], limit=20)
        cache = self.env['ab_sales_inventory']
        by_code = {product.code: product.display_name for product in products}
        return {'rows': [
            dict(batch=row['source'], product=by_code[row['product']], pieces=row['pieces'],
                 expiry=row['expiry'] or '')
            for row in cache._sales_local_batches(store, products)
        ]}

    @api.model
    def create_transfer_draft(self, store_id, to, lines, description='', transport='delivery',
                              session_token=False, delivery_name='', stock_move_reason=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        store = self.env['ab_sales_inventory']._sales_stock_scope(store)
        doc = self._create_transfer_submission(store, str(uuid4()), to, lines, description, transport,
                                               delivery_name, stock_move_reason)
        return {'key': doc.transfer_uuid, 'name': doc.name}

    @api.model
    def _create_transfer_submission(self, store, key, to, lines, description, transport,
                                    delivery_name, stock_move_reason):
        if (not isinstance(description, str) or len(description) > 4000
                or not isinstance(delivery_name, str) or len(delivery_name) > 256
                or transport not in ('delivery', 'company_car', 'private_car')
                or not isinstance(lines, list) or not 0 < len(lines) <= 100
                or any(not isinstance(row, dict) or not _positive(row.get('batch'))
                       or not _positive(row.get('pieces')) for row in lines)):
            raise ValidationError(_('Enter valid transfer batches and quantities in pieces.'))
        allowed = self._transfer_rpc('transfer_destinations', store)['rows']
        if to not in {row['code'] for row in allowed}:
            raise AccessError(_('This transfer destination is not authorized.'))
        target = self.env['ab_store'].sudo().search([
            ('code', '=', to), ('company_id', '=', store.company_id.id), ('allow_transfer', '=', True),
        ], limit=1)
        if not target:
            raise UserError(_('The destination store has not been synchronized to this Branch.'))
        sources = self.env['ab_product_source'].sudo().search([
            ('res_id', 'in', [row['batch'] for row in lines]),
        ])
        by_ref = {r.res_id: r for r in sources}
        products = self.env['ab_product'].browse(sources.product_id.ids)
        products.check_access('read')
        local = self.env['ab_sales_inventory']._sales_local_sources(store, products)
        requested = defaultdict(int)
        for row in lines:
            requested[row['batch']] += row['pieces']
        if any(ref not in by_ref or not _positive(qty) or qty > local.get(ref, (False, 0))[1]
               for ref, qty in requested.items()):
            raise UserError(_('The selected batch does not have enough available stock.'))
        doc = self._transfer_local(self._name).create(dict(
            name='/', transfer_uuid=key, company_id=store.company_id.id,
            currency_id=store.company_id.currency_id.id, from_store_id=store.id, to_store_id=target.id,
            description=description, transmitted_by=transport, delivery_name=delivery_name.strip(),
            stock_move_reason=stock_move_reason,
            line_ids=[fields.Command.create(dict(source_id=by_ref[ref].id, qty_sent=qty, line_uuid=str(uuid4()),
                                                 batch_reference=ref,
                                                 product_name=by_ref[ref].product_id.display_name,
                                                 product_code=by_ref[ref].product_id.code))
                      for ref, qty in requested.items()],
        ))
        doc.name = f'TR/{self._transfer_replica().db_serial}/{doc.id}'
        return doc

    @api.model
    def _pos_submission_scope(self, store_id, session_token):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        return self.env['ab_sales_inventory']._sales_stock_scope(store)

    @api.model
    def _pos_submission_doc(self, store, key):
        doc = self._transfer_doc(key)
        if doc and (doc.from_store_id != store or doc.is_incoming_copy or doc.create_uid.id != self.env.uid):
            raise AccessError(_('Stock transfer is not available to this store.'))
        return doc

    @api.model
    def pos_transfer_submitted(self, store_id, key, session_token=False):
        store = self._pos_submission_scope(store_id, session_token)
        store.lock_for_update()
        return bool(self._pos_submission_doc(store, _key(key)))

    @api.model
    def submit_pos_transfer(self, store_id, key, to, lines, description='', transport='delivery',
                            session_token=False, delivery_name='', stock_move_reason=False):
        """Create the document only as part of staging an actual dispatch."""
        store = self._pos_submission_scope(store_id, session_token)
        key = _key(key)
        # Serialize submit/retry with stock changes and the existing dispatch engine.
        store._sales_ledger_lock()
        doc = self._pos_submission_doc(store, key)
        if not doc:
            if not stock_move_reason:
                raise ValidationError(_('Select a stock move reason.'))
            if isinstance(lines, list) and all(isinstance(row, dict) and _positive(row.get('batch')) for row in lines):
                if len({row['batch'] for row in lines}) != len(lines):
                    raise ValidationError(_('Choose each source batch only once.'))
            doc = self._create_transfer_submission(store, key, to, lines, description, transport,
                                                   delivery_name, stock_move_reason)
        elif doc.status != 'draft':
            return {'key': key, 'state': doc.status if doc.status != 'rejected' else 'refused'}
        result = self.confirm_pending_stock(store.id, 'dispatch', key, session_token=session_token)
        return dict(result, key=key)

    @api.model
    def _transfer_doc(self, key):
        return self._transfer_local(self._name).search([('transfer_uuid', '=', key)], limit=1)

    @api.model
    def _transfer_draft_display(self, doc):
        return dict(key=doc.transfer_uuid, name=doc.name, status='draft', peer=doc.to_store_id.name,
                    direction='outgoing', stock_move_reason=doc.stock_move_reason,
                    lines=[dict(product=line.product_name, pieces=line.qty_sent, batch=line.batch_reference,
                                expiry=fields.Date.to_string(line.expiry_date or line.source_id.exp_date))
                           for line in doc.line_ids])

    @api.model
    def _transfer_local_header(self, store, key):
        return self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', store.id), ('transfer_key', '=', key),
        ], limit=1)

    @api.model
    def _transfer_create_header(self, store, doc):
        return self._transfer_local('ab_inventory_header').create(dict(
            transfer_key=doc.transfer_uuid, model_ref=self._name, res_id=doc.id,
            header_ref=f'transfer/{store.id}/{doc.transfer_uuid}', store_id=store.id, to_store_id=doc.to_store_id.id,
            stock_move_reason=doc.stock_move_reason,
        ))

    @api.model
    def _transfer_moves(self, header):
        return self._transfer_local('ab_inventory').search([
            ('header_id', '=', header.id), ('model_ref', '=', 'ab_transfer_line'),
        ])

    @api.model
    def _transfer_move_values(self, header, doc, sign, status):
        return [dict(header_id=header.id, header_ref=header.header_ref, store_id=header.store_id.id,
                     model_ref=line._name, res_id=line.id, source_id=line.source_id.id,
                     qty=sign * line.qty_sent, status=status)
                for line in doc.line_ids]

    @api.model
    def _transfer_recount_units(self, terms):
        if terms.get('batch_sales_factor'):
            category = self.env['ab_product_uom_category'].sudo().browse(terms['category_id'])
            rate = terms['reference_per_piece']
            units = [dict(id=u.id, name=u.display_name, pieces_per_unit=u.factor / rate)
                     for u in category.uom_ids if u.active and u.factor >= rate and (u.factor / rate).is_integer()]
            return dict(units=units, default_unit_id=terms['sales_uom_id'],
                        recount_sales_unit_id=terms['sales_uom_id'], batch_sales_factor=terms['batch_sales_factor'])
        return dict(units=[dict(id=terms['uom_id'], name=terms['unit'],
                                pieces_per_unit=terms['unit_factor'] / terms['stock_reference_per_piece'])],
                    default_unit_id=terms['uom_id'], recount_sales_unit_id=terms['sales_uom_id'])

    @api.model
    def _transfer_dispatch_event(self, doc, store):
        cache = self.env['ab_sales_inventory']
        local = cache._sales_local_sources(store, self.env['ab_product'].browse(doc.line_ids.source_id.product_id.ids))
        available = {ref: qty for ref, (_, qty) in local.items()}
        currency = doc.currency_id
        lines = []
        for line in doc.line_ids:
            source = line.source_id
            ref = source.res_id
            terms = source._stock_batch_revision(store)
            if (not ref or available.get(ref, 0) < line.qty_sent
                    or terms['reference_per_piece'] <= 0 or not terms['unit_factor']
                    or (source.exp_date and source.exp_date < fields.Date.context_today(self))):
                raise UserError(_('The selected batch does not have enough available stock.'))
            available[ref] -= line.qty_sent
            scale = terms.get('stock_reference_per_piece', terms['reference_per_piece'])
            factor = scale / terms.get('batch_sales_factor', terms['unit_factor'])
            price, cost = terms['price'] * factor, terms['unit_cost'] * factor
            line.write(dict(product_name=source.product_id.display_name, product_code=source.product_id.code,
                            batch_reference=ref, expiry_date=source.exp_date, unit_price=price, unit_cost=cost,
                            line_price=currency.round(line.qty_sent * price),
                            line_cost=currency.round(line.qty_sent * cost)))
            lines.append(dict(res_id=line.id, line_uuid=line.line_uuid, batch=ref, pieces=line.qty_sent,
                              product_name=line.product_name, product_code=line.product_code,
                               expiry=fields.Date.to_string(line.expiry_date), unit_price=price, unit_cost=cost))
            if terms['version'] != 1:
                lines[-1]['batch_revision'] = terms['version']
        doc.write(dict(product_count=len({row['product_code'] for row in lines}),
                       total_price=sum(doc.line_ids.mapped('line_price')),
                       total_cost=sum(doc.line_ids.mapped('line_cost'))))
        event = dict(db_serial=self._transfer_replica().db_serial, res_id=doc.id, to=doc.to_store_id.code,
                     currency=currency.name, transport=doc.transmitted_by, name=doc.name,
                     description=doc.description or '', delivery_name=doc.delivery_name or '', lines=lines)
        if doc.stock_move_reason:
            event['stock_move_reason'] = doc.stock_move_reason
        return event

    @api.model
    def _transfer_incoming_doc(self, row, store, doc):
        if not _positive(row.get('to_store_id')) or row['to_store_id'] != store.id or not row.get('lines'):
            raise ValidationError(_('Invalid incoming transfer response.'))
        sender_id = row.get('from_store_id')
        sender = self.env['ab_store'].sudo().browse(sender_id).exists() if _positive(sender_id) else False
        if not sender or not sender.active or sender.company_id != store.company_id:
            raise UserError(_('The sending store has not been synchronized to this Branch.'))
        snapshot = self._transfer_rpc('transfer_receipt_sources', store, key=_key(row['key']))
        sources = self.env['ab_product_source']
        original = {item['batch']: item for item in snapshot.get('batches', [])}
        lines = []
        for item in row['lines']:
            if item.get('batch_revision', 1) != 1:
                source = sources.sudo().search([('res_id', '=', item['batch'])])
                if len(source) != 1:
                    raise ValidationError(_('Apply the batch correction before receiving this transfer.'))
                terms = source._stock_batch_revision(store)
                if (terms['version'] != item['batch_revision']
                        or terms['reference_per_piece'] != item['reference_per_piece']
                        or terms.get('stock_reference_per_piece') != item.get('stock_reference_per_piece')
                        or item['batch'] not in original):
                    raise ValidationError(_('Apply the batch correction before receiving this transfer.'))
                item = dict(item, reference_per_piece=original[item['batch']]['reference_per_piece'])
            lines.append(item)
        by_ref = sources._import_receipt_batches(store, row['key'], lines, snapshot)
        if doc:
            if (doc.to_store_id.id != store.id or doc.from_store_id.id != sender.id
                    or {(l.line_uuid, l.batch_reference, l.qty_sent) for l in doc.line_ids}
                    != {(l['line'], l['batch'], l['pieces']) for l in row['lines']}):
                raise ValidationError(_('The incoming transfer differs from the local document.'))
            return doc
        return self._transfer_local(self._name).create(dict(
            name=row['name'], from_store_id=sender.id, to_store_id=store.id, is_incoming_copy=True,
            company_id=store.company_id.id, currency_id=store.company_id.currency_id.id,
            transfer_uuid=_key(row['key']), status='pending',
            stock_move_reason=row.get('stock_move_reason') or False,
            product_count=len({item['product_code'] for item in row['lines']}),
            line_ids=[fields.Command.create(dict(line_uuid=_key(item['line']), qty_sent=item['pieces'],
                                                 source_id=by_ref[item['batch']].id, batch_reference=item['batch'],
                                                 product_code=item['product_code'], product_name=item['product'],
                                                 expiry_date=item['expiry'])) for item in row['lines']],
        ))

    @api.model
    def _receipt_delivery_choice(self, employee_id, no_representative):
        if type(no_representative) is not bool or (employee_id and not _positive(employee_id)):
            raise ValidationError(_('Select a delivery employee or choose No delivery representative.'))
        if bool(employee_id) == no_representative:
            raise ValidationError(_('Select a delivery employee or choose No delivery representative.'))
        employee = self.env['ab_hr_employee'].sudo().with_context(active_test=False).browse(employee_id or []).exists()
        if employee_id and not employee:
            raise ValidationError(_('The selected delivery employee no longer exists.'))
        return {'employee_id': employee.id or False, 'employee_name': employee.display_name if employee else False,
                'no_representative': no_representative}

    @api.model
    def confirm_pending_stock(self, store_id, action, key, revision=False, session_token=False, discrepancy=None,
                              reason=None, stock_move_reason=None, delivery_employee_id=False, no_delivery_representative=False):
        store, rights = self._transfer_scope(store_id, session_token)
        purchase_methods = {'purchase': 'approve_purchase_receipt', 'reject_purchase': 'reject_purchase_receipt',
                            'deliver_purchase': 'deliver_purchase_receipt'}
        if action in purchase_methods:
            if not rights.get('approve'):
                raise AccessError(_('Purchase receipt approval is required.'))
            response = self.env['ab_sales_pos_api']._receipt_request(store, purchase_methods[action], {
                'receipt_key': key, 'revision': revision, 'reason': reason,
                'employee': rights.get('employee') or self.env.user.display_name,
            })
            return {'state': response['state']}
        permission = {'dispatch': 'dispatch', 'cancel': 'dispatch',
                      'receive': 'receive', 'discrepancy': 'receive', 'refresh': 'dispatch'}
        if action not in permission or not rights.get(permission[action]):
            raise AccessError(_('This transfer action is not permitted.'))
        store = self.env['ab_sales_inventory']._sales_stock_scope(store)
        key = _key(key)
        store._sales_ledger_lock()
        doc = self._transfer_doc(key)
        header = self._transfer_local_header(store, key)
        delivery = None
        if action == 'receive' and not (header and header.transfer_queued):
            delivery = self._receipt_delivery_choice(delivery_employee_id, no_delivery_representative)
        if action not in ('receive', 'discrepancy') and (
                not doc or doc.from_store_id.id != store.id or doc.is_incoming_copy):
            raise AccessError(_('Stock transfer is not available to this store.'))
        if action == 'refresh':
            if not header or header.transfer_queued:
                raise UserError(_('Retry the queued transfer request first.'))
            remote = self._transfer_rpc('transfer_status', store, key=key)
            state = remote['document_state']
            self._transfer_apply_state(header, doc, state, 'refresh', remote['sender_debited'])
            return {'state': state}
        if header and header.transfer_queued:
            if header.transfer_outbox['event']['action'] != action:
                raise UserError(_('Retry the queued transfer request first.'))
        else:
            if action == 'dispatch':
                if doc.status != 'draft' or header:
                    raise UserError(_('Only a draft transfer can be dispatched.'))
                allowed = self._transfer_rpc('transfer_destinations', store)['rows']
                if doc.to_store_id.code not in {row['code'] for row in allowed}:
                    raise AccessError(_('This transfer destination is not authorized.'))
                if stock_move_reason is not None:
                    doc.stock_move_reason = stock_move_reason
                payload = self._transfer_dispatch_event(doc, store)
                header = self._transfer_create_header(store, doc)
                self._transfer_local('ab_inventory').create(self._transfer_move_values(header, doc, -1, 'pending_store'))
                display = self._transfer_draft_display(doc)
            else:
                payload = {}
                display = self._transfer_rpc('transfer_status', store, key=key)
                if action in ('receive', 'discrepancy'):
                    if display['status'] != 'pending':
                        raise UserError(_('This transfer is no longer available to receive.'))
                    if action == 'receive':
                        self.env['ab_transfer_pending_receipt']._check_transfer_receipt_revision(
                            store, display, revision)
                    doc = self._transfer_incoming_doc(display, store, doc)
                    if action == 'discrepancy':
                        payload['discrepancy'] = self._transfer_discrepancy(doc, discrepancy)
                elif not header or display['status'] != 'pending':
                    raise UserError(_('The transfer is not in the required state.'))
                header = header or self._transfer_create_header(store, doc)
            event = dict(payload, key=key, action=action,
                         token=str(uuid4() if action == 'discrepancy'
                                    else uuid5(NAMESPACE_URL, f'ab-transfer:{key}:{store.code}:{action}')))
            # Approved receipt reporting fields. Keep in sync with the Central
            # _TRANSFER_RECEIPT_REPORTING_FIELDS allowlist, not with UI/session data.
            if delivery and delivery['employee_id']:
                event['reporting'] = {'delivery_id': delivery['employee_id']}
            destination = self.env['ab_sales_inventory']._offline_destination()
            outbox = dict(header.transfer_outbox or {}, event=event, display=display, destination=destination)
            versions = {row.get('line', row.get('line_uuid')): row['batch_revision']
                        for row in payload.get('lines', display.get('lines', [])) if row.get('batch_revision')}
            if versions:
                outbox['batch_revisions'] = versions
            if delivery is not None:
                outbox['receipt_delivery'] = delivery
            header.write(dict(transfer_queued=True, transfer_outbox=outbox))
        # Durably stage the exact request and sender's hold at this RPC boundary,
        # like Sales, before a network failure can leave Central's outcome uncertain.
        self.env.cr.commit()
        return self._transfer_deliver(header, store, action)

    @api.model
    def reject_pending_transfer(self, store_id, key, revision, reason, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('receive'):
            raise AccessError(_('This transfer action is not permitted.'))
        if (not isinstance(revision, str) or len(revision) != 64
                or any(char not in '0123456789abcdef' for char in revision)
                or not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500):
            raise ValidationError(_('Invalid pending stock request.'))
        key = _key(key)
        store = self.env['ab_sales_inventory']._sales_stock_scope(store)
        store._sales_ledger_lock()
        doc = self._transfer_doc(key)
        if doc and (not doc.is_incoming_copy or doc.to_store_id.id != store.id or doc.status == 'saved'):
            raise AccessError(_('This transfer is no longer available to receive.'))
        header = self._transfer_local_header(store, key)
        if header.transfer_queued:
            raise UserError(_('Retry the queued transfer request first.'))
        token = str(uuid5(NAMESPACE_URL, f'ab-transfer-reject:{key}:{store.code}:{revision}'))
        result = self._transfer_rpc('post_transfer_event', store, event=dict(
            action='reject', key=key, token=token, revision=revision, reason=reason.strip(),
            operator=rights.get('receiver') or self.env.user.display_name,
        ))
        state = result.get('state')
        if (result.get('token') != token or result.get('key') != key or result.get('store') != store.code
                or state not in ('cancelled', 'changed')):
            raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
        if doc and state == 'cancelled' and doc.status == 'pending':
            doc.write(dict(status=state, cancelled_at=fields.Datetime.now()))
        return {'state': state}

    @api.model
    def _transfer_discrepancy(self, doc, discrepancy):
        if not isinstance(discrepancy, dict):
            raise ValidationError(_('Enter a valid quantity and reason for the discrepancy.'))
        line = doc.line_ids.filtered(lambda row: row.line_uuid == discrepancy.get('line'))
        qty, reason, note = discrepancy.get('pieces'), discrepancy.get('reason'), discrepancy.get('note')
        if (not line or not _positive(qty) or qty > line.qty_sent or not isinstance(note, str)
                or len(note) > 500 or (reason == 'other' and not note.strip())
                or reason not in ('wrong_product', 'wrong_quantity', 'damaged', 'other')):
            raise ValidationError(_('Enter a valid quantity and reason for the discrepancy.'))
        return dict(line=line.line_uuid, pieces=qty, reason=reason, note=note)

    @api.model
    def _transfer_deliver(self, header, store, action):
        store._sales_ledger_lock()
        header.invalidate_recordset()
        queue = header.transfer_outbox
        if not queue or queue['event']['action'] != action:
            raise UserError(_('The queued transfer request has changed. Refresh pending stock.'))
        if queue['destination'] != self.env['ab_sales_inventory']._offline_destination():
            raise UserError(_('The Central connection changed. Reconcile this transfer before retrying.'))
        if queue.get('reservation'):
            if not header.transfer_queued:
                return {key: queue['display'][key] for key in ('key', 'name', 'status')}
            return self._deliver_stock_reservation(header, store, queue)
        event = queue['event']
        doc = self._transfer_doc(event['key'])
        if not header.transfer_queued:
            return {'state': doc.status}
        result = self._transfer_rpc('post_transfer_event', store, event=event)
        state = result.get('document_state', result.get('state'))
        if (result.get('token') != event['token'] or result.get('key') != event['key']
                or result.get('store') != store.code
                or state not in ('pending', 'saved', 'cancelled', 'refused')):
            raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
        self._transfer_apply_state(header, doc, state, action, result.get('sender_debited') is True)
        if state == 'pending' and action == 'discrepancy':
            mismatch = event['discrepancy']
            doc.line_ids.filtered(lambda row: row.line_uuid == mismatch['line']).write(dict(
                qty_rejected=mismatch['pieces'], rejected_reason=mismatch['reason'], rejection_note=mismatch['note'],
            ))
        header.transfer_queued = False
        return {'state': state}

    @api.model
    def _transfer_apply_state(self, header, doc, state, action, sender_debited=False):
        outgoing = header.store_id.id == doc.from_store_id.id
        if state == 'refused' and action == 'dispatch':
            self._transfer_moves(header).write({'status': 'cancelled'})
            doc.status = 'rejected'
            return
        if not outgoing and action == 'receive' and state == 'saved':
            moves = self._transfer_moves(header)
            if not moves:
                self._transfer_local('ab_inventory').create(self._transfer_move_values(header, doc, 1, 'saved'))
        elif outgoing and (sender_debited or state in ('saved', 'cancelled')):
            status = 'saved' if sender_debited else state
            self._transfer_moves(header).filtered(lambda m: m.status == 'pending_store').write({'status': status})
        if state in ('pending', 'saved', 'cancelled'):
            changes = {'status': state}
            attribution = (header.transfer_outbox or {}).get('receipt_delivery')
            if not outgoing and state == 'saved' and attribution:
                changes['delivery_id'] = attribution['employee_id']
            if state == 'pending' and not doc.dispatched_at:
                changes['dispatched_at'] = fields.Datetime.now()
            if state == 'saved' and not doc.received_at:
                changes['received_at'] = fields.Datetime.now()
                for line in doc.line_ids:
                    line.write(dict(qty_received=line.qty_sent, qty_rejected=0))
            if state == 'cancelled' and not doc.cancelled_at:
                changes['cancelled_at'] = fields.Datetime.now()
            doc.write(changes)

    def action_dispatch(self):
        self.ensure_one()
        self.check_access('read')
        self.confirm_pending_stock(self.from_store_id.id, 'dispatch', self.transfer_uuid)
        return False

    def action_refresh(self):
        self.ensure_one()
        self.check_access('read')
        key, store = self.transfer_uuid, self.from_store_id.id
        self.confirm_pending_stock(store, 'refresh', key)
        return False
