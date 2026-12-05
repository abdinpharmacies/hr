"""Durable transport journal. Business effects stay in the existing sales models."""
import hashlib
import json
import logging
import uuid
from datetime import timedelta

import requests
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import AccessError, ValidationError

_logger = logging.getLogger(__name__)


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class CentralOperation(models.Model):
    _name = 'ab_central_sync_operation'
    _description = 'Central Synchronization Operation'
    _order = 'id desc'
    _rec_name = 'token'

    active = fields.Boolean(default=True)
    token = fields.Char(required=True, readonly=True, index=True)
    origin = fields.Char(required=True, readonly=True, index=True)
    direction = fields.Selection([('out', 'Outgoing'), ('in', 'Incoming')], required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict')
    serial = fields.Integer(required=True, readonly=True)
    kind = fields.Selection([(x, x.replace('_', ' ').title()) for x in
                             ('sale', 'sale_settle', 'return', 'return_settle', 'sale_cancel', 'purchase_receipt')], required=True, readonly=True)
    state = fields.Selection([(x, x.title()) for x in
                              ('queued', 'processing', 'accepted', 'retryable', 'uncertain', 'rejected')], default='queued', readonly=True)
    payload = fields.Json(required=True, readonly=True)
    payload_hash = fields.Char(required=True, readonly=True)
    result = fields.Json(readonly=True)
    accepted_at = fields.Datetime(readonly=True)
    attempts = fields.Integer(readonly=True)
    next_retry = fields.Datetime(readonly=True)
    error = fields.Text(readonly=True)
    history = fields.Json(readonly=True)
    reconciliation = fields.Json(readonly=True)
    source_document = fields.Char(readonly=True, index=True)
    document_model = fields.Char(readonly=True)
    document_id = fields.Integer(readonly=True)
    resolution_reason = fields.Text(string='Reconciliation Reason', readonly=True, copy=False)
    resolved_by_id = fields.Many2one('res.users', string='Reconciled By', readonly=True, copy=False)
    resolved_at = fields.Datetime(string='Reconciled At', readonly=True, copy=False)
    resolution_evidence = fields.Json(string='Reconciliation Evidence', readonly=True, copy=False)
    _business_event = models.Constraint('UNIQUE(direction, origin, store_id, kind, source_document)', 'This business event already has a synchronization operation.')
    _identity = models.Constraint('UNIQUE(direction, origin, token)', 'Operation identity already exists.')
    _serial = models.Constraint('UNIQUE(direction, origin, store_id, serial)', 'Process serial already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_('The synchronization service maintains the journal.'))
        vals_list = [dict(vals, source_document=vals.get('payload', {}).get('source_document')) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su or {'token', 'origin', 'direction', 'store_id', 'serial', 'kind', 'payload', 'payload_hash', 'source_document'} & vals.keys():
            raise AccessError(_('Operation payloads and identities are immutable.'))
        return super().write(vals)

    def action_archive(self):
        if not self.env.user.has_group('ab_central_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        if any(operation.state != 'accepted' for operation in self):
            raise ValidationError(_('Only accepted operations can be archived.'))
        return super(CentralOperation, self.sudo()).action_archive()

    def action_unarchive(self):
        if not self.env.user.has_group('ab_central_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        return super(CentralOperation, self.sudo()).action_unarchive()

    def unlink(self):
        raise AccessError(_('Archive synchronization operations instead of deleting them.'))

    @api.model
    def _param(self, key, default=False):
        if key == 'role':
            return 'central'
        return self.env['ir.config_parameter'].sudo().get_param('ab_central_sync.' + key, default)

    @api.model
    def _uses_central(self, store, role=None):
        if not store or (role and role != 'central'):
            return False
        from .sales import REPLAY_ORIGIN
        origin = REPLAY_ORIGIN.get()
        return bool((origin and origin.get('inventory_store_id') == store.id) or self.sudo().search_count(
            fields.Domain('direction', '=', 'in') & fields.Domain('store_id', '=', store.id), limit=1))


    def action_retry(self):
        if not self.env.user.has_group('ab_central_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        # A stale Retry click must not undo acceptance or reconciliation.
        if self._param('role') == 'central':
            self.store_id._lock_stock_scope()
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        for operation in self:
            if operation.state != 'accepted':
                operation.sudo().write({'state': 'retryable', 'next_retry': False, 'error': False})
        return True


    def _staged_snapshot_token(self, store, origin, revision, watermark, accepted):
        """Fingerprint the inputs to staged batch valuation in this same transaction."""
        self.env.cr.execute("""
            WITH quantities AS (
                SELECT source_id, sum(qty) FILTER (WHERE status = 'saved') AS physical
                  FROM ab_inventory
                 WHERE store_id = %(store)s AND (%(live)s OR native_source_unit_id IS NOT NULL)
                 GROUP BY source_id
            ), sources AS (
                SELECT s.id, q.physical, s.product_id, s.uom_id, s.basis_box_factor,
                       s.basis_unit_factor, s.basis_physical_per_box,
                       s.exp_date, s.price, s.purchase_price, s.extra_discount_percentage
                  FROM quantities q JOIN ab_product_source s ON s.id = q.source_id
            ), products AS (
                SELECT p.id, p.code, p.default_price, p.active, c.is_service, p.uom_id,
                       p.uom_category_id,
                       pack.large_unit_id, pack.reference_id, pack.large_factor,
                       pack.small_per_box AS verified_small_per_box
                  FROM ab_product p JOIN ab_product_card c ON c.id = p.product_card_id
                  LEFT JOIN ab_store_native_package pack ON pack.product_id = p.id AND pack.store_id = %(store)s
                 WHERE p.id IN (SELECT product_id FROM sources)
            ), units AS (
                SELECT id, category_id, active, factor, uom_type, name FROM ab_product_uom
                 WHERE category_id IN (SELECT uom_category_id FROM products)
                    OR id IN (SELECT uom_id FROM products)
            ), taxes AS (
                SELECT r.source_id, t.id, t.active, t.percentage, t.apply_on_total
                  FROM ab_product_source_tax_rel r JOIN ab_taxes t ON t.id = r.tax_id
                 WHERE r.source_id IN (SELECT id FROM sources)
            )
            SELECT (SELECT md5(json_agg(s ORDER BY s.id)::text) FROM sources s),
                   (SELECT md5(json_agg(p ORDER BY p.id)::text) FROM products p),
                   (SELECT md5(json_agg(u ORDER BY u.id)::text) FROM units u),
                   (SELECT md5(json_agg(t ORDER BY t.source_id, t.id)::text) FROM taxes t)
        """, {'store': store.id, 'live': bool(store.sudo().live_replica_id)})
        stock_inputs = self.env.cr.fetchone()
        return digest(['staged-v2', self.env.cr.dbname, origin, store.code,
                       str(fields.Date.context_today(self)), revision, watermark, accepted, stock_inputs])

    @api.model
    def _central_stock_snapshot(self, store, origin, after, codes=None, *, conditional=False, previous=None):
        if not self.env.su or self._param('role') != 'central' or type(after) is not int or after < 0:
            raise AccessError(_('Invalid stock snapshot request.'))
        # The ledger and journal share the same repeatable-read database snapshot.
        lock = self.env['ab_stock_integration_lock'].search(fields.Domain('store_id', '=', store.id), limit=1)
        operations = self.with_context(active_test=False).search(fields.Domain('direction', '=', 'in')
            & fields.Domain('origin', '=', origin) & fields.Domain('store_id', '=', store.id)
            & fields.Domain('state', '=', 'accepted'), order='serial')
        staged = bool(store.sudo().native_ledger_origin)
        # Global ledgers previously advanced their counter on each snapshot read.
        # Reserve revision one for their initial empty state, before the first posting.
        revision = max(1, lock.revision or 0) if staged else (lock.revision or 0) + 1
        watermark = store.sudo().native_ledger_start_serial if staged else 0
        accepted_serials = operations.mapped('serial')
        for serial in accepted_serials:
            if serial <= watermark:
                continue
            if serial != watermark + 1:
                break
            watermark = serial
        sparse = [serial for serial in accepted_serials if serial > watermark]
        token = None
        if staged and conditional and codes is None:
            token = self._staged_snapshot_token(store, origin, revision, watermark, sparse)
            if after == 0 and token == previous:
                return {'unchanged': True, 'snapshot_token': token, 'origin': origin, 'store': store.code}
        live = bool(store.sudo().live_replica_id)
        domain = fields.Domain('id', '>', after)
        if codes is not None:
            if not isinstance(codes, list) or len(codes) > 200 or any(not isinstance(c, str) for c in codes):
                raise ValidationError(_('Invalid product snapshot request.'))
            domain &= fields.Domain('code', 'in', codes)
        if staged and not (live and codes is not None):
            self.env.cr.execute('''SELECT DISTINCT s.product_id FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
                               WHERE i.store_id=%s AND (%s OR i.native_source_unit_id IS NOT NULL)''', (store.id, live))
            domain &= fields.Domain('id', 'in', [row[0] for row in self.env.cr.fetchall()])
        elif not staged:
            domain &= fields.Domain('id', 'in', self._global_native_stocked_ids(store))
        products = self.env['ab_product'].with_context(active_test=False).search(domain, order='id', limit=501)
        if live and codes is not None and (set(products.mapped('code')) != set(codes)
                or any(not p.active or p.is_service for p in products)):
            raise ValidationError(_('Synchronize the product catalog before stock snapshots.'))
        rows = []
        page = products[:500]
        stock_products = page.filtered(lambda product: product.active and not product.is_service)
        batches_by_product = self.env['ab_sales_stock_allocation']._source_rows_by_product(store, stock_products)
        rollout = store.sudo().rollout_id
        opening = (rollout.opening_physical or {}) if rollout and rollout.state == 'snapshot' else None
        for product in page:
            batches = batches_by_product.get(product.id, [])
            for batch in batches:
                batch['expiry'] = fields.Date.to_string(batch['expiry']) if batch['expiry'] else False
            rows.append({'code': product.code, 'balance': sum(row['qty'] for row in batches) / (float(product._stock_unit_factor(product.uom_id)) if batches else 1),
                         'default_price': product.default_price, 'batches': batches})
            if opening is not None:
                rows[-1]['opening_physical'] = opening.get(product.code, {})
            if opening is not None or (live and product in stock_products):
                rows[-1]['selling_units'] = product._rollout_unit_signature()
        return {'version': 2, 'stock_basis': 'product_uom_reference', 'origin': origin, 'store': store.code, 'revision': revision,
                'watermark': watermark, 'accepted_serials': sparse, 'snapshot_token': token, 'at': fields.Datetime.to_string(fields.Datetime.now()),
                'products': rows, 'next': products[499].id if len(products) > 500 else None}


    def _global_native_stocked_ids(self, store):
        stocked = self.env['ab_inventory']._read_group(fields.Domain('store_id', '=', store.id), ['product_id'], [])
        return [product.id for product, in stocked if product]
