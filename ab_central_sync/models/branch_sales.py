"""Read-only branch stock and idempotent reporting copies (never ledger posting)."""
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .gateway import fingerprint


class BranchReplica(models.Model):
    _inherit = 'ab_replica_db'

    central_chain_totals = fields.Boolean(string='Share other store totals', groups='base.group_system')
    central_total_store_ids = fields.Many2many(
        'ab_store', 'ab_replica_total_store_rel', 'replica_id', 'store_id',
        string='Additional stores for totals', groups='base.group_system', copy=False)

    def _visible_total_stores(self, authorized):
        self.ensure_one()
        if self.central_chain_totals:
            return authorized | self.central_total_store_ids.filtered(lambda s: s.active and s.allow_sale)
        return authorized


class BranchSalesGateway(models.Model):
    _inherit = 'ab_central_sync_request'

    @api.model
    def _execute(self, binding, action, body):
        if action == 'connection':
            result = super()._execute(binding, action, body)
            return dict(result, sales_actions=['sales_stock', 'store_totals'])
        if action not in ('sales_stock', 'store_totals'):
            return super()._execute(binding, action, body)
        if body.get('origin') != binding.origin:
            raise AccessError(_('Branch API access is unavailable.'))
        stores = binding._stores()
        if action == 'store_totals':
            return self._product_store_totals(binding, body.get('code'))
        return self._branch_sales_stock(binding, stores, body)

    def _product_store_totals(self, binding, code):
        if not isinstance(code, str) or not 0 < len(code) <= 128:
            raise ValidationError(_('Invalid requested fields.'))
        product = self.env['ab_product'].with_context(lang='en_US').search([('code', '=', code)], limit=2)
        result = dict(origin=binding.origin, serial=binding.replica_id.db_serial, code=code,
                      at=fields.Datetime.to_string(fields.Datetime.now()), rows=[], found=bool(product))
        if not product:
            return result
        if len(product) != 1 or not product.uom_id or not math.isfinite(product.uom_id.factor) or product.uom_id.factor <= 0:
            raise ValidationError(_('The stock unit conversion is unavailable.'))
        # Chain-wide visibility applies to this aggregate only, never to batches.
        stores = self.env['ab_store'].search([('active', '=', True), ('allow_sale', '=', True)], order='code, id')
        totals = dict.fromkeys(stores.ids, 0.0)
        inventory = self.env['ab_inventory']
        domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('status', '=', 'saved')
        if 'native_ledger_origin' in stores._fields:
            staged = stores.filtered(lambda s: s.native_ledger_origin and not s.live_replica_id)
            domain &= fields.Domain('store_id', 'not in', staged.ids) | fields.Domain('native_source_unit_id', '!=', False)
        domain &= fields.Domain('source_id.product_id', '=', product.id)
        today = fields.Date.context_today(self)
        for store, source, pieces in inventory._read_group(domain, ['store_id', 'source_id'], ['qty:sum']):
            if pieces and (not source.exp_date or source.exp_date >= today):
                totals[store.id] += self._reference_quantity(source, pieces) / product.uom_id.factor
        return dict(result, unit=product.uom_id.name, rows=[
            dict(code=s.code, name=s.name, qty=round(totals[s.id], 8)) for s in stores])

    def _branch_sales_stock(self, binding, stores, body):
        codes = body.get('codes')
        if not isinstance(codes, list) or not 0 < len(codes) <= 200 or not all(
                isinstance(code, str) and 0 < len(code) <= 128 for code in codes):
            raise ValidationError(_('Invalid requested fields.'))
        visible = binding.replica_id._visible_total_stores(stores)
        requested = visible
        if body.get('store'):
            requested = stores.filtered(lambda s: s.code == body['store'])
            if len(requested) != 1:
                raise AccessError(_('Branch API access is unavailable.'))
        products = self.env['ab_product'].with_context(lang='en_US').search([('code', 'in', codes)])
        if len(products) != len(set(products.mapped('code'))):
            raise ValidationError(_('Invalid requested fields.'))
        if len(visible) != len(set(visible.mapped('code'))):
            raise ValidationError(_('Store codes must be unique for synchronization.'))
        if any(not p.uom_id or not math.isfinite(p.uom_id.factor) or p.uom_id.factor <= 0 for p in products):
            raise ValidationError(_('The stock unit conversion is unavailable.'))
        by_store = {s.code: {
            p.code: {'balance': 0.0, 'unit': p.uom_id.name, 'factor': p.uom_id.factor,
                     **({'batches': []} if s in stores else {})}
            for p in products} for s in requested}
        today = fields.Date.context_today(self)
        inventory = self.env['ab_inventory']
        domain = fields.Domain.OR(self.env['ab_inventory_process']._report_movement_domain(s.id)
                                  for s in requested) & fields.Domain('source_id.product_id', 'in', products.ids)
        for store, source, pieces in inventory._read_group(domain, ['store_id', 'source_id'], ['qty:sum']):
            if not pieces or (source.exp_date and source.exp_date < today):
                continue
            product = source.product_id
            qty = self._reference_quantity(source, pieces)
            item = by_store[store.code][product.code]
            item['balance'] += qty / product.uom_id.factor
            if 'batches' in item and qty > 0:
                item['batches'].append({'source_id': source.id, 'qty': qty,
                    'price': source.price / source.basis_unit_factor, 'cost': source.unit_cost / source.basis_unit_factor,
                    'expiry': fields.Date.to_string(source.exp_date) if source.exp_date else False})
        # A reporting acknowledgment never releases reservations. Count only
        # independently posted, explicitly correlated movements for this origin.
        tagged = inventory._read_group(domain & fields.Domain('store_id', 'in', stores.ids)
            & fields.Domain('header_ref', '=like', 'branch-sale/%'), ['store_id', 'header_ref', 'source_id'], ['qty:sum'])
        tokens = {ref.split('/', 1)[1] for _, ref, _, _ in tagged}
        owners = {r.request_id: r.snapshot.get('store') for r in self.search([
            ('binding_id', '=', binding.id), ('model_name', '=', 'branch_sales_report'),
            ('request_id', 'in', list(tokens))]) if r.snapshot.get('kind') == 'sale'} if tokens else {}
        for store, ref, source, pieces in tagged:
            token = ref.split('/', 1)[1]
            if owners.get(token) == store.code and pieces:
                reflected = by_store[store.code][source.product_id.code].setdefault('reflected', {})
                reflected[token] = reflected.get(token, 0) - self._reference_quantity(source, pieces)
        # These credits are per sale LINE, not per invoice. Count only a posted
        # movement in this binding; a receipt acknowledgment alone is not stock.
        issues = inventory._read_group(domain & fields.Domain('store_id', 'in', stores.ids)
            & fields.Domain('model_ref', '=', 'ab_central_sync_request')
            & fields.Domain('header_ref', '=like', 'branch-shortage/%'),
            ['store_id', 'res_id', 'source_id'], ['qty:sum'])
        refs = {r.id: r.snapshot for r in self.search([('binding_id', '=', binding.id),
                ('model_name', '=', 'local_shortage_issue'), ('id', 'in', [i[1] for i in issues])])} if issues else {}
        for store, jid, source, pieces in issues:
            rec = refs.get(jid)
            if rec and rec['store'] == store.code and rec['product'] == source.product_id.code and pieces < 0:
                credits = by_store[store.code][rec['product']].setdefault('shortage_reflected', {})
                key = rec['line_key']
                credits[key] = credits.get(key, 0) - self._reference_quantity(source, pieces)
        for store in stores & requested:
            for item in by_store[store.code].values():
                if 'reflected' in item:
                    item['reflected'] = {k: v for k, v in item['reflected'].items() if v > 0}
                item['batches'].sort(key=lambda b: b['source_id'])
                item['revision'] = fingerprint(item)
        return {'origin': binding.origin, 'serial': binding.replica_id.db_serial,
                'central': self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                'allowed': stores.mapped('code'), 'visible': visible.mapped('code'), 'stores': by_store}

    @staticmethod
    def _reference_quantity(source, pieces):
        if not all(math.isfinite(x) and x > 0 for x in (
                source.basis_physical_per_box, source.basis_box_factor, source.basis_unit_factor)):
            raise ValidationError(_('The stock unit conversion is unavailable.'))
        return pieces * source.basis_box_factor / source.basis_physical_per_box
