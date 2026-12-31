from decimal import Decimal
from math import isfinite
from uuid import uuid4

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.queue_job.exception import RetryableJobError

from ..allocation import allocate, digest, number


ENGINE = object()


def engine(records):
    return records.sudo().with_context(_stocktaking_engine=ENGINE)


def check_engine(records):
    if not records.env.su or records.env.context.get('_stocktaking_engine') is not ENGINE:
        raise AccessError(records.env._('Use the stocktaking workflow.'))


class Session(models.Model):
    _name = 'ab_stocktaking_session'
    _description = 'Stocktaking Session'
    _order = 'id desc'

    name = fields.Char(required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='restrict', index=True)
    document_ids = fields.One2many('ab_stocktaking_document', 'session_id', string='Documents')

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))

    @api.model
    def _store(self, store_id, posting=False):
        user = self.env.user
        if not self.env.is_system() and not user.has_group(
                'ab_inventory_stocktaking.group_stocktaking_poster'):
            raise AccessError(_('Stocktaking access is required.'))
        if type(store_id) is not int or store_id <= 0:
            raise AccessError(_('Select an authorized store.'))
        store = self.env['ab_store'].browse(store_id).exists()
        if len(store) != 1:
            raise AccessError(_('Select an authorized store.'))
        store.check_access('read')
        if not store.active or (
                not user.has_group('ab_inventory_stocktaking.group_stocktaking_poster')
                and store.sudo().company_id not in self.env.companies):
            raise AccessError(_('Select an authorized store.'))
        if posting:
            replica = self.env['ab_sales_inventory']._offline_replica()
            if not replica.active or store not in replica.sudo().allowed_sales_store_ids:
                raise AccessError(_('Select an enrolled Branch store.'))
        return store

    @api.model
    @api.readonly
    def workspace(self, store_id=False, session_id=False):
        if not store_id:
            if not self.env.is_system() and not self.env.user.has_group(
                    'ab_inventory_stocktaking.group_stocktaking_poster'):
                raise AccessError(_('Stocktaking access is required.'))
            if self.env.user.has_group('ab_inventory_stocktaking.group_stocktaking_poster'):
                stores = self.env['ab_store'].search(fields.Domain('active', '=', True))
            else:
                replica = self.env['ab_sales_inventory']._offline_replica().sudo()
                stores = replica.allowed_sales_store_ids.filtered(
                    lambda store: store.active and store.company_id in self.env.companies)
            replica = self.env['ab_sales_inventory']._offline_replica().sudo()
            enrolled = set(replica.allowed_sales_store_ids.ids) if replica.active else set()
            return dict(database_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'), browser_lazy=True,
                        stores=[dict(id=store.id, name=store.name, remote=store.id not in enrolled) for store in stores],
                        can_post=self.env.is_system() or self.env.user.has_group(
                            'ab_inventory_stocktaking.group_stocktaking_poster'))
        self._store(store_id)
        sessions = self.search(fields.Domain('store_id', '=', store_id), limit=100)
        session = self.browse(session_id).exists() if session_id else sessions[:1]
        if session and session not in sessions:
            session.check_access('read')
            if session.store_id.id != store_id:
                raise AccessError(_('Select an authorized store.'))
        replica = self.env['ab_sales_inventory']._offline_replica().sudo()
        return dict(sessions=[dict(id=row.id, name=row.name) for row in sessions],
                    can_post=bool(replica.active and store_id in replica.allowed_sales_store_ids.ids),
                    session_revision=session._remote_revision() if session else False,
                    session_id=session.id if session else False,
                    documents=[document._payload() for document in session.document_ids.sorted('id')]
                    if session else [])

    def _remote_revision(self):
        self.ensure_one()
        return digest([[document.id, document._payload(include_prices=False)['revision']]
                       for document in self.document_ids.sorted('id')])

    @api.model
    def start_session(self, store_id):
        store = self._store(store_id)
        row = engine(self).create(dict(name=fields.Datetime.to_string(fields.Datetime.now()),
                                       store_id=store.id, company_id=store.sudo().company_id.id))
        return row.id

    def new_document(self, correction_id=False):
        self.ensure_one()
        self.check_access('read')
        store = self._store(self.store_id.id)
        store._sales_ledger_lock()
        correction = self.env['ab_stocktaking_document'].browse(correction_id).exists()
        if correction_id:
            correction.check_access('read')
            if len(correction) != 1 or correction.store_id != store or correction.state != 'posted':
                raise ValidationError(_('Select a posted document from this store.'))
        document = engine(self.env['ab_stocktaking_document']).create(dict(
            session_id=self.id, name=str(uuid4()), correction_id=correction.id))
        return document._payload()


class Document(models.Model):
    _name = 'ab_stocktaking_document'
    _description = 'Stocktaking Document'
    _order = 'id'

    name = fields.Char(required=True, readonly=True, copy=False, index=True)
    session_id = fields.Many2one('ab_stocktaking_session', required=True, readonly=True, ondelete='restrict')
    store_id = fields.Many2one(related='session_id.store_id', store=True, index=True)
    company_id = fields.Many2one(related='session_id.company_id', store=True, index=True)
    correction_id = fields.Many2one('ab_stocktaking_document', readonly=True, ondelete='restrict')
    state = fields.Selection([('draft', 'Draft'), ('ready', 'Ready'), ('posted', 'Posted')],
                             default='draft', required=True, readonly=True, index=True)
    sync_state = fields.Selection([('queued', 'Queued'), ('synced', 'Synced'), ('attention', 'Needs Attention')],
                                  readonly=True, copy=False, index=True)
    sync_error = fields.Text(readonly=True, copy=False)
    posted_at = fields.Datetime(readonly=True, copy=False)
    posted_by = fields.Many2one('res.users', readonly=True, ondelete='restrict')
    line_ids = fields.One2many('ab_stocktaking_line', 'document_id', string='Count Lines')
    envelope = fields.Json(readonly=True, copy=False, groups='base.group_system')
    destination = fields.Char(readonly=True, copy=False, groups='base.group_system')

    _name_unique = models.Constraint('UNIQUE(name)', 'Stocktaking identity already exists.')

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))

    def _scope(self, posting=False):
        self.ensure_one()
        self.check_access('read')
        store = self.env['ab_stocktaking_session']._store(self.store_id.id, posting)
        store._sales_ledger_lock()
        self.invalidate_recordset()
        return store

    def _previous(self):
        return self.search(fields.Domain('session_id', '=', self.session_id.id)
                           & fields.Domain('id', '<', self.id) & fields.Domain('state', '=', 'ready'), order='id')

    def _group(self, source):
        rate = source.sales_reference_per_piece
        factor = source.uom_id.factor
        if not source.res_id or rate <= 0 or factor <= 0:
            raise ValidationError(_('The batch has no verified receipt conversion.'))
        price = Decimal(str(source.price)) / Decimal(str(factor))
        key = digest([source.product_id.id, str(price.quantize(Decimal('0.000001'))),
                      fields.Date.to_string(source.exp_date) or False])
        return key, float(price)

    def _snapshot(self, product_id, group_key, predecessors, moves=None, blocked=None):
        if moves is None:
            moves = self.env['ab_inventory'].sudo().search(
                fields.Domain('store_id', '=', self.store_id.id)
                & fields.Domain('source_id.product_id', '=', product_id), order='id')
        batches, evidence = [], []
        ignore = {f'stocktaking/{row.name}' for row in predecessors}
        by_source = moves.grouped('source_id')
        if blocked is None:
            blocked = (self.env['ab_inventory_batch_hold']._blocked_batches(self.store_id)
                       if 'ab_inventory_batch_hold' in self.env.registry else set())
        for source in moves.source_id.sorted('id'):
            key, price = self._group(source)
            if key != group_key:
                continue
            rows = by_source[source]
            hold = sum(rows.filtered(lambda row: row.status == 'pending_store' and row.qty < 0).mapped('qty'))
            receipts = rows.filtered(lambda row: row.status == 'saved' and row.qty > 0
                                     and not row.header_ref.startswith('stocktaking/')
                                     and row.model_ref != 'ab_sales_return_line')
            saved = sum((number(row.qty) for row in rows if row.status == 'saved'), Decimal(0))
            evidence.append([source.id, source.res_id, price, fields.Date.to_string(source.exp_date),
                             source.sales_reference_per_piece, source.uom_id.id, source.uom_id.factor,
                             source.uom_sales_id.id, source.uom_sales_id.factor, source.uom_sales_id.category_id.id,
                             [[row.id, row.qty, row.status, fields.Datetime.to_string(row.write_date)]
                              for row in rows if row.header_ref not in ignore]])
            if hold < 0:
                raise ValidationError(_('This group has a pending stock hold; recount after it is resolved.'))
            if (self.store_id.id, source.res_id) in blocked:
                raise ValidationError(_('This group has a pending stock hold; recount after it is resolved.'))
            if saved < -0.000001:
                raise ValidationError(_('This group has a negative batch balance requiring review.'))
            if not receipts:
                if saved:
                    raise ValidationError(_('The batch has no verified receipt conversion.'))
                continue
            first = min(receipts, key=lambda row: (row.create_date, row.id))
            batches.append(dict(source=source.id, central=source.res_id, quantity=saved,
                                rate=source.sales_reference_per_piece,
                                receipt=f'{first.create_date.isoformat()}/{first.id:012d}',
                                expiry=fields.Date.to_string(source.exp_date) or False))
        for document in predecessors.filtered(lambda row: row.state == 'ready'):
            for allocation in document.line_ids.filtered(lambda row: row.group_key == group_key).allocation_ids:
                batch = next((row for row in batches if row['source'] == allocation.source_id.id), None)
                if batch is None:
                    raise ValidationError(_('The proposed allocation requires review.'))
                batch['quantity'] += number(allocation.quantity)
        for batch in batches:
            batch['quantity'] = float(batch['quantity'])
        return dict(fingerprint=digest(evidence), batches=batches,
                    predecessors=predecessors.ids)

    def _shortages(self, group_key, allocations=None, previous=None):
        if previous is None:
            previous = self._previous()
        if allocations is None:
            allocations = self.env['ab_stocktaking_allocation'].sudo().search(
                fields.Domain('line_id.store_id', '=', self.store_id.id)
                & fields.Domain('line_id.group_key', '=', group_key)
                & fields.Domain('quantity', '<', 0)
                & (fields.Domain('line_id.document_id.state', '=', 'posted')
                   | fields.Domain('line_id.document_id', 'in', previous.ids)), order='id')
        result = []
        for row in allocations:
            recovered = row.recovery_ids.filtered(
                lambda recovery: recovery.line_id.document_id.state == 'posted'
                or recovery.line_id.document_id in previous)
            remaining = -number(row.quantity) - sum((number(item.quantity) for item in recovered), Decimal(0))
            if remaining:
                result.append(dict(id=row.id, source=row.source_id.id, remaining=float(remaining)))
        return result

    def _verify(self, line):
        line = line.sudo()
        predecessors = self.browse(line.baseline.get('predecessors', []))
        if any(row.session_id != self.session_id or row.id >= self.id or row.state not in ('ready', 'posted')
               for row in predecessors):
            raise ValidationError(_('A preceding document changed; recount this group.'))
        snapshot = self._snapshot(line.product_id.id, line.group_key, predecessors)
        if (snapshot['fingerprint'] != line.baseline['fingerprint']
                or digest(snapshot['batches']) != digest(line.baseline['batches'])):
            raise ValidationError(_('Stock changed for %(product)s (price %(price)s, expiry %(expiry)s); recount this group.',
                                    product=line.product_id.display_name, price=line.price,
                                    expiry=line.expiry or _('No Expiry')))

    def _count_unit(self, baseline):
        sources = self.env['ab_product_source'].sudo().browse([
            row['source'] for row in (baseline or {}).get('batches', [])])
        units = sources.uom_sales_id
        if (len(units) == 1 and units.category_id and isfinite(units.factor) and units.factor > 0
                and all(source.uom_sales_id == units and source.uom_id.category_id == units.category_id
                        for source in sources)):
            return dict(uom=units.name, uom_factor=units.factor)
        return dict(uom=_('Reference Units'), uom_factor=1)

    def _payload(self, include_prices=True):
        result = dict(id=self.id, name=self.name, state=self.state, sync_state=self.sync_state,
                    sync_error=self.sync_error, correction_id=self.correction_id.id,
                    lines=[dict(id=line.id, key=line.group_key, product=line.product_id.display_name or line.product_id.code,
                                code=line.product_id.code, price=line.price, expiry=fields.Date.to_string(line.expiry),
                                uom=_('Reference Units'), expected=line.expected,
                                counted=line.counted if line.is_counted else None,
                                difference=line.difference) for line in self.line_ids])
        result['revision'] = digest([result, [[line.id, (line.baseline or {}).get('fingerprint'),
            [[row.id, row.source_id.id, row.quantity, row.recovery_id.id] for row in line.allocation_ids]]
            for line in self.line_ids.sudo()]])
        prices = self._price_groups() if include_prices else {}
        for line, values in zip(self.line_ids, result['lines']):
            values['prices'] = prices.get(line.product_id.id, [])
            values['product_id'] = line.product_id.id
            values.update(self._count_unit(line.sudo().baseline))
        return result

    def _price_groups(self, products=None):
        self.ensure_one()
        self.check_access('read')
        store = self.env['ab_stocktaking_session']._store(self.store_id.id)
        products = self.line_ids.product_id if products is None else products
        products.check_access('read')
        if not products:
            return {}
        replica = self.env['ab_sales_inventory']._offline_replica()
        if not replica.active or store not in replica.sudo().allowed_sales_store_ids:
            return {}
        inventory = self.env['ab_sales_inventory'].sudo().with_company(store.company_id)
        payloads = inventory._sales_stock_payloads(store, products)
        pos = self.env['ab_sales_pos_api']
        return {product.id: [dict(
            key=option['badge_key'], price=option['price'], quantity=option['qty'],
            unit=(option.get('package') or {}).get('name') or product.uom_id.name,
            package=(option.get('package') or {}).get('label') or '',
            batch_id=(option.get('group') or {}).get('batch_id') or False,
            expiry=(option.get('group') or {}).get('expiry') or False,
        ) for option in pos._available_prices_from_inventory(product, payloads[product.id])]
                for product in products}

    def catalog(self, query='', offset=0, limit=60):
        self.ensure_one()
        self.check_access('read')
        self.env['ab_stocktaking_session']._store(self.store_id.id)
        if not isinstance(query, str) or len(query) > 200 or type(offset) is not int or offset < 0:
            raise ValidationError(_('Invalid product search.'))
        limit = min(max(int(limit), 1), 100)
        groups = self._catalog_groups(query)
        return dict(groups=[{key: value for key, value in row.items() if key != 'baseline'}
                            for row in groups[offset:offset + limit]], more=len(groups) > offset + limit)

    def _catalog_groups(self, query='', previous=None, issues=None, products=None, group_keys=None):
        domain = fields.Domain('store_id', '=', self.store_id.id) & fields.Domain('source_id', '!=', False)
        if products is not None:
            products.check_access('read')
            domain &= fields.Domain('source_id.product_id', 'in', products.ids)
        if query:
            domain &= (fields.Domain('source_id.product_id.name', 'ilike', query)
                       | fields.Domain('source_id.product_id.code', '=', query)
                       | fields.Domain('source_id.product_id.barcode_ids', '=', query))
        moves = self.env['ab_inventory'].sudo().search(domain, order='id')
        by_source = moves.grouped('source_id')
        group_moves, descriptors = {}, {}
        for source in moves.source_id.sorted('id'):
            if not source.res_id or not source.sales_reference_per_piece or not source.uom_id.factor:
                if issues is not None:
                    issues.append(dict(product_id=source.product_id.id, product=source.product_id.display_name,
                                       reason=_('The batch has no verified receipt conversion.')))
                continue
            try:
                key, price = self._group(source)
            except ValidationError as error:
                if issues is None:
                    raise
                issues.append(dict(product_id=source.product_id.id, product=source.product_id.display_name, reason=str(error)))
                continue
            if group_keys is not None and key not in group_keys:
                continue
            group_moves.setdefault(key, []).extend(by_source[source].ids)
            descriptors[key] = (source, price)
        previous = self._previous() if previous is None else previous
        shortage_domain = (fields.Domain('store_id', '=', self.store_id.id) & fields.Domain('quantity', '<', 0)
            & (fields.Domain('line_id.document_id.state', '=', 'posted')
               | fields.Domain('line_id.document_id', 'in', previous.ids)))
        if products is not None:
            shortage_domain &= fields.Domain('line_id.product_id', 'in', products.ids)
        if group_keys is not None:
            shortage_domain &= fields.Domain('line_id.group_key', 'in', sorted(group_keys))
        negative = self.env['ab_stocktaking_allocation'].sudo().search(shortage_domain, order='id')
        shortages_by_group = negative.grouped(lambda row: row.line_id.group_key)
        blocked = (self.env['ab_inventory_batch_hold']._blocked_batches(self.store_id)
                   if 'ab_inventory_batch_hold' in self.env.registry else set())
        groups = []
        for key, (source, price) in descriptors.items():
            try:
                snapshot = self._snapshot(source.product_id.id, key, previous,
                                          moves.browse(group_moves[key]), blocked)
            except ValidationError as error:
                if issues is None:
                    raise
                issues.append(dict(key=key, product_id=source.product_id.id, product=source.product_id.display_name, reason=str(error)))
                continue
            total = sum(number(row['quantity']) * Decimal(str(row['rate'])) for row in snapshot['batches'])
            shortages = self._shortages(key, shortages_by_group.get(key, negative.browse()), previous)
            if total or shortages:
                groups.append(dict(key=key, product_id=source.product_id.id,
                                   product=source.product_id.display_name or source.product_id.code,
                                   code=source.product_id.code, price=price, baseline=snapshot,
                                   expiry=fields.Date.to_string(source.exp_date),
                                   expected=float(total.quantize(Decimal('0.000001'))),
                                   **self._count_unit(snapshot)))
        return groups

    def add_group(self, product_id, group_key):
        self._scope()
        if type(product_id) is not int or product_id <= 0 or not isinstance(group_key, str) or len(group_key) != 64:
            raise ValidationError(_('Invalid count line.'))
        if self.state != 'draft':
            raise ValidationError(_('Only draft counts are editable.'))
        existing = self.line_ids.filtered(lambda line: line.group_key == group_key)
        if existing:
            return self._payload()
        snapshot = self._snapshot(product_id, group_key, self._previous())
        if not snapshot['batches']:
            raise ValidationError(_('No verified eligible batch exists; review this group.'))
        source = self.env['ab_product_source'].sudo().browse(snapshot['batches'][0]['source'])
        key, price = self._group(source)
        expected = sum(number(row['quantity']) * Decimal(str(row['rate'])) for row in snapshot['batches'])
        engine(self.env['ab_stocktaking_line']).create(dict(
            document_id=self.id, product_id=source.product_id.id, group_key=key, price=price,
            expiry=source.exp_date, expected=float(expected.quantize(Decimal('0.000001'))), baseline=snapshot))
        return self._payload()

    def preload(self):
        self._scope()
        if self.state != 'draft':
            raise ValidationError(_('Only draft counts are editable.'))
        existing = set(self.line_ids.mapped('group_key'))
        engine(self.env['ab_stocktaking_line']).create([
            dict(document_id=self.id, product_id=group['product_id'], group_key=group['key'],
                 price=group['price'], expiry=group['expiry'], expected=group['expected'], baseline=group['baseline'])
            for group in self._catalog_groups() if group['key'] not in existing])
        return self._payload()

    def save_draft(self, counts):
        self._scope()
        if self.state != 'draft' or not isinstance(counts, list):
            raise ValidationError(_('Only draft counts are editable.'))
        by_id = {line.id: line for line in self.line_ids}
        seen = set()
        for row in counts:
            if not isinstance(row, dict) or set(row) != {'id', 'counted'} or row['id'] not in by_id or row['id'] in seen:
                raise ValidationError(_('Invalid count line.'))
            seen.add(row['id'])
            value = row['counted']
            try:
                quantity = number(value, nonnegative=True) if value is not None else Decimal(0)
            except ValueError:
                raise ValidationError(_('Enter a nonnegative quantity with at most six decimals.')) from None
            engine(by_id[row['id']]).write(dict(counted=float(quantity), is_counted=value is not None))
        return self._payload()

    def recount_group(self, line_id):
        self._scope()
        if self.state != 'draft':
            raise ValidationError(_('Only draft counts are editable.'))
        line = self.line_ids.filtered(lambda row: row.id == line_id)
        if len(line) != 1:
            raise ValidationError(_('Invalid count line.'))
        snapshot = self._snapshot(line.product_id.id, line.group_key, self._previous())
        expected = sum(number(row['quantity']) * Decimal(str(row['rate'])) for row in snapshot['batches'])
        engine(line).write(dict(baseline=snapshot, expected=float(expected.quantize(Decimal('0.000001'))), is_counted=False, counted=0))
        return self._payload()

    def mark_ready(self):
        self._scope()
        if self.state != 'draft' or not self.line_ids or any(not line.is_counted for line in self.line_ids):
            raise ValidationError(_('Count every selected group, including explicit zero counts.'))
        with self.env.cr.savepoint():
            for line in self.line_ids:
                self._verify(line)
                batches = [dict(row) for row in line.sudo().baseline['batches']
                           if not row['expiry'] or fields.Date.to_date(row['expiry']) >= fields.Date.context_today(self)]
                try:
                    difference = number(Decimal(str(line.counted)) - Decimal(str(line.expected)))
                    plan = allocate(difference, batches, self._shortages(line.group_key))
                except (ValueError, ArithmeticError):
                    raise ValidationError(_('No verified eligible batch exists; review this group.')) from None
                engine(self.env['ab_stocktaking_allocation']).create([
                    dict(line_id=line.id, source_id=row['source'], quantity=row['quantity'],
                         recovery_id=row['recovery']) for row in plan])
            engine(self).write(dict(state='ready'))
        return self._payload()

    def reopen_for_recount(self):
        self._scope()
        if self.state != 'ready':
            raise ValidationError(_('Only ready documents can be reopened for recount.'))
        later = self.search(fields.Domain('session_id', '=', self.session_id.id)
                            & fields.Domain('id', '>', self.id) & fields.Domain('state', '=', 'ready'))
        if any(self.id in line.sudo().baseline.get('predecessors', []) for line in later.line_ids):
            raise ValidationError(_('Reopen dependent ready documents first.'))
        engine(self.line_ids.allocation_ids).write(dict(active=False))
        engine(self).write(dict(state='draft'))
        for line in self.line_ids:
            self.recount_group(line.id)
        return self._payload()

    def save_to_store(self):
        self._scope(posting=True)
        with self.env.cr.savepoint():
            if self.state == 'draft':
                self.mark_ready()
            self._post()
        return self._payload()

    def save_all_to_store(self):
        self._scope(posting=True)
        documents = self.search(fields.Domain('session_id', '=', self.session_id.id)
                                & fields.Domain('state', '=', 'ready'), order='id')
        with self.env.cr.savepoint():
            for document in documents:
                document._post()
        return self.env['ab_stocktaking_session'].workspace(self.store_id.id, self.session_id.id)

    def _post(self):
        if self.state != 'ready':
            raise ValidationError(_('Only ready documents can be saved to store.'))
        if self._previous():
            raise ValidationError(_('Save earlier ready documents before this document.'))
        inventory = self.env['ab_sales_inventory']
        destination = inventory._offline_destination()
        client = inventory._sales_stock_client()
        if not client or not client.url.startswith('https://'):
            raise ValidationError(_('Configure the enrolled Central connection over HTTPS.'))
        replica = inventory._offline_replica()
        for line in self.line_ids:
            self._verify(line)
            for allocation in line.allocation_ids:
                if allocation.recovery_id and allocation.recovery_id.line_id.document_id.state != 'posted':
                    raise ValidationError(_('Save the original shortage before its recovery.'))
                move = engine(self.env['ab_inventory']).create(dict(
                    store_id=self.store_id.id, source_id=allocation.source_id.id,
                    qty=allocation.quantity, status='saved', model_ref='ab_inventory',
                    header_ref=f'stocktaking/{self.name}'))
                engine(allocation).write(dict(movement_id=move.id))
        at = fields.Datetime.now()
        envelope = dict(schema='stocktaking-1', identity=self.name, document=self.id,
                        session=self.session_id.id, store=self.store_id.id, company=self.company_id.id,
                        correction=self.correction_id.name or False, posted_at=fields.Datetime.to_string(at),
                        actor=self.env.uid, lines=[dict(
                            id=line.id, product=line.product_id.id, price=line.price,
                            expiry=fields.Date.to_string(line.expiry) or False, expected=line.expected,
                            counted=line.counted, allocations=[dict(
                                id=row.id, source=row.source_id.sudo().res_id, quantity=row.quantity,
                                movement=row.movement_id.id,
                                recovery=dict(document=row.recovery_id.line_id.document_id.name,
                                              allocation=row.recovery_id.id) if row.recovery_id else False)
                                for row in line.allocation_ids]) for line in self.line_ids])
        engine(self).write(dict(state='posted', posted_at=at, posted_by=self.env.uid, sync_state='queued',
                                envelope=envelope, destination=destination))
        engine(self).with_delay(identity_key=f'stocktaking/{self.name}', max_retries=20)._deliver()

    def retry_delivery(self):
        self._scope(posting=True)
        if self.state != 'posted' or self.sync_state == 'synced':
            return False
        engine(self).write(dict(sync_state='queued', sync_error=False))
        engine(self).with_delay(identity_key=f'stocktaking/{self.name}', max_retries=20)._deliver()
        return self._payload()

    def _retry(self, message):
        job_uuid = self.env.context.get('job_uuid')
        job = self.env['queue.job'].sudo().search(fields.Domain('uuid', '=', job_uuid), limit=1) if job_uuid else False
        if job and job.max_retries and job.retry + 1 >= job.max_retries:
            engine(self).write(dict(sync_state='attention', sync_error=message))
            return
        raise RetryableJobError(message)

    def _deliver(self):
        self.ensure_one()
        if not self.env.su:
            raise AccessError(_('Use the stocktaking workflow.'))
        self = engine(self)
        self.lock_for_update()
        self.invalidate_recordset()
        if self.sync_state != 'queued':
            return
        inventory = self.env['ab_sales_inventory']
        if self.destination != inventory._offline_destination():
            engine(self).write(dict(sync_state='attention', sync_error=_('The Central destination changed.')))
            return
        dependencies = self.line_ids.allocation_ids.recovery_id.line_id.document_id | self.correction_id
        if any(document.sync_state != 'synced' for document in dependencies):
            return self._retry(_('The original shortage is waiting for Central.'))
        client = inventory._sales_stock_client()
        try:
            response = requests.post(f'{client.url}/json/2/ab_stocktaking_document/receive_document',
                                     headers={'Authorization': f'Bearer {client.key}',
                                              'X-Odoo-Database': client.database,
                                              'X-Branch-Replica': str(client.replica_serial)},
                                     json=dict(serial=client.replica_serial, origin=client.origin,
                                               document=self.envelope), timeout=(5, 30), allow_redirects=False)
            if response.status_code in (408, 425, 429) or response.status_code >= 500:
                return self._retry(_('Central is unavailable; delivery will retry.'))
            response.raise_for_status()
            result = response.json()
            if result == dict(identity=self.name, state='waiting_document'):
                return self._retry(_('The original shortage is waiting for Central.'))
            if result != dict(identity=self.name, state='received', fingerprint=digest(self.envelope)):
                raise ValueError('Invalid acknowledgment')
        except (requests.ConnectionError, requests.Timeout):
            return self._retry(_('Central is unavailable; delivery will retry.'))
        except (requests.RequestException, ValueError):
            engine(self).write(dict(sync_state='attention', sync_error=_('Central rejected this document. Review the delivery job.')))
            return
        engine(self).write(dict(sync_state='synced', sync_error=False))


class Line(models.Model):
    _name = 'ab_stocktaking_line'
    _description = 'Stocktaking Group Count'
    _order = 'id'

    document_id = fields.Many2one('ab_stocktaking_document', required=True, readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one(related='document_id.store_id', store=True, index=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)
    product_id = fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict')
    group_key = fields.Char(required=True, readonly=True)
    price = fields.Float(string='Price', digits=(16, 6), required=True, readonly=True)
    expiry = fields.Date(string='Expiry', readonly=True)
    expected = fields.Float(string='Expected', digits=(16, 6), required=True, readonly=True)
    counted = fields.Float(string='Counted', digits=(16, 6), readonly=True)
    is_counted = fields.Boolean(string='Count Entered', readonly=True)
    difference = fields.Float(string='Short / Over', digits=(16, 6), compute='_compute_difference')
    baseline = fields.Json(readonly=True, groups='base.group_system')
    allocation_ids = fields.One2many('ab_stocktaking_allocation', 'line_id', string='Batch Allocations')

    _group_unique = models.Constraint('UNIQUE(document_id, group_key)', 'A group may occur once per document.')

    @api.depends('counted', 'expected', 'is_counted')
    def _compute_difference(self):
        for line in self:
            line.difference = line.counted - line.expected if line.is_counted else 0

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))


class Allocation(models.Model):
    _name = 'ab_stocktaking_allocation'
    _description = 'Stocktaking Batch Allocation'
    _order = 'id'

    line_id = fields.Many2one('ab_stocktaking_line', required=True, readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one(related='line_id.store_id', store=True, index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True, index=True)
    source_id = fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
    quantity = fields.Float(string='Signed Quantity', digits=(16, 6), required=True, readonly=True)
    active = fields.Boolean(default=True, readonly=True)
    recovery_id = fields.Many2one('ab_stocktaking_allocation', readonly=True, ondelete='restrict', index=True)
    recovery_ids = fields.One2many('ab_stocktaking_allocation', 'recovery_id', string='Recoveries')
    movement_id = fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')

    _nonzero = models.Constraint('CHECK(quantity != 0)', 'An allocation must have a signed quantity.')

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))
