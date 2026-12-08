"""Display-only snapshots. These rows are never consulted by checkout."""
from datetime import timedelta
from hashlib import sha256
import json
from math import isfinite

from psycopg2 import errors
import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .offline_sales import central_unreachable


class StoreTotalsSnapshot(models.Model):
    _name = 'ab_sales_store_totals_snapshot'
    _description = 'Store totals snapshot'

    destination = fields.Char(required=True)
    product_id = fields.Many2one('ab_product', required=True, ondelete='restrict')
    report = fields.Json(required=True)
    _unique_scope = models.Constraint('UNIQUE(destination,product_id)', 'Duplicate store totals snapshot.')


class StoreTotalsCache(models.Model):
    _inherit = 'ab_sales_inventory'

    store_totals_scope = fields.Char(readonly=True, copy=False, groups='base.group_system')
    store_totals_destination = fields.Char(readonly=True, copy=False, groups='base.group_system', index=True)
    store_totals_report = fields.Json(readonly=True, copy=False, groups='base.group_system')
    _remote_totals_unique = models.UniqueIndex(
        '(store_totals_scope, product_id) WHERE store_totals_scope IS NOT NULL')

    @api.model
    def _remote_totals_cache(self, scope, product):
        return self.sudo().search(fields.Domain('store_totals_scope', '=', scope)
                                  & fields.Domain('product_id', '=', product.id), limit=1)

    @api.model
    def _remember_remote_totals(self, scope, destination, product, report):
        if self.env.cr.readonly:
            return
        cache = self._remote_totals_cache(scope, product)
        values = {'store_totals_report': report, 'last_sync_at': fields.Datetime.now()}
        if cache:
            cache.write(values)
            return
        try:
            with self.env.cr.savepoint():
                self.sudo().create(dict(values, product_id=product.id, store_totals_scope=scope,
                                        store_totals_destination=destination, store_id=False))
        except errors.UniqueViolation as exc:
            if exc.diag.constraint_name != 'ab_sales_inventory_remote_totals_unique':
                raise
            # A concurrent display request populated the same cache.


class StoreTotalsPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_store_totals(self, product_id, store_id=None):
        store_id = store_id or self.env['ab_sales_header']._get_default_store_id()
        store = self._online_stock_store(self._get_store_record(store_id).id)
        product = self.env['ab_product'].browse(int(product_id)).exists()
        product.ensure_one()
        product.check_access('read')
        inventory = self.env['ab_sales_inventory']
        visible = self.env['ab_store'].search(
            fields.Domain('id', 'in', inventory._offline_replica().allowed_sales_store_ids.ids)
            & fields.Domain('active', '=', True) & fields.Domain('allow_sale', '=', True)
            & fields.Domain('company_id', 'in', self.env.companies.ids))
        local_stores = store | visible.filtered(lambda record: record.sudo().sales_stock_epoch)
        rows = [self._local_store_total(record, product) for record in local_stores]
        remote = visible - local_stores
        result = dict(state='known', rows=rows, product=product.display_name)
        if not remote:
            return result
        try:
            destination = inventory._offline_destination()
        except UserError:
            rows.extend(self._unknown_store_total(record, product) for record in remote)
            result['state'] = 'unavailable'
            return result
        scope = sha256(json.dumps([destination, self.env.uid, sorted(self.env.companies.ids),
                                   sorted(remote.mapped('code'))]).encode()).hexdigest()
        try:
            data = inventory._sales_stock_rpc('store_totals', codes=[product.code])
        except (requests.RequestException, UserError) as exc:
            response = getattr(exc, 'response', None)
            denied = response is not None and response.status_code in (401, 403)
            if denied and not self.env.cr.readonly:
                inventory.sudo().search(fields.Domain('store_totals_destination', '=', destination)).write(
                    {'store_totals_report': False})
            cache = inventory._remote_totals_cache(scope, product) if central_unreachable(exc) else inventory.browse()
            if (cache and cache.store_totals_report and cache.last_sync_at
                    and cache.last_sync_at >= fields.Datetime.now() - timedelta(days=1)):
                report = cache.store_totals_report
                rows.extend(dict(row, source='cached') if row['qty'] is not None else row for row in report['rows'])
                result['state'] = 'cached'
            else:
                if not denied:
                    rows.extend(self._unknown_store_total(record, product) for record in remote)
                result['state'] = 'denied' if denied else 'unavailable'
            return result
        data_rows = data.get('rows')
        found = data.get('found')
        if not isinstance(data_rows, list) or not isinstance(found, list) or not isinstance(data.get('at'), str):
            raise ValidationError(_('Invalid central connection response.'))
        by_code = {}
        visible_codes = set(remote.mapped('code'))
        for row in data_rows:
            if not isinstance(row, dict) or not isinstance(row.get('code'), str):
                raise ValidationError(_('Invalid central connection response.'))
            if row['code'] not in visible_codes:
                continue
            if (row['code'] in by_code or row.get('product') != product.code or product.code not in found
                    or type(row.get('qty')) not in (float, int) or not isfinite(row['qty'])
                    or not isinstance(row.get('unit'), str)):
                raise ValidationError(_('Invalid central connection response.'))
            by_code[row['code']] = row
        remote_rows = []
        for record in remote:
            entry = self._unknown_store_total(record, product)
            if record.code in by_code:
                item = by_code[record.code]
                entry.update(qty=item['qty'], unit=item['unit'], source='central', at=data['at'])
            remote_rows.append(entry)
        inventory._remember_remote_totals(scope, destination, product, {'rows': remote_rows})
        rows.extend(remote_rows)
        return result

    @api.model
    def _unknown_store_total(self, store, product):
        return dict(code=store.code, name=store.name, qty=None, unit=product.uom_id.name, source='unknown', at=False)

    @api.model
    def _local_store_total(self, store, product):
        entry = self._unknown_store_total(store, product)
        moves = self.env['ab_inventory'].sudo()
        initialized = store.sudo().sales_stock_epoch or moves.search_count(
            fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
            & fields.Domain('source_id.res_id', '>', 0), limit=1)
        if initialized:
            balances = self.env['ab_sales_inventory']._sales_local_sellable_balances(store, product)
            entry.update(qty=balances.get(product.id, 0.0), source='local')
        return entry
