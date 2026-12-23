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
    @api.readonly
    def pos_local_store_totals(self, product_ids, store_id):
        """Display stored per-store balances without fetching Central stock."""
        if (not isinstance(product_ids, list) or not 0 < len(product_ids) <= 200
                or any(type(product_id) is not int or product_id <= 0 for product_id in product_ids)):
            return {}
        self._online_stock_store(self._get_store_record(store_id).id)
        products = self.env['ab_product'].browse(list(dict.fromkeys(product_ids))).exists()
        products.check_access('read')
        stores = self.env['ab_store'].search(
            fields.Domain('active', '=', True) & fields.Domain('allow_sale', '=', True)
            & fields.Domain('company_id', 'in', self.env.companies.ids)
        )
        balances = self.env['ab_sales_inventory']._read_group(
            fields.Domain('product_id', 'in', products.ids) & fields.Domain('store_id', 'in', stores.ids),
            ['product_id'], ['balance:sum'],
        )
        return {product.id: balance for product, balance in balances}

    @api.model
    def pos_all_branch_totals(self, product_ids, store_id, include_rows=False):
        if (not isinstance(product_ids, list) or not 0 < len(product_ids) <= 200
                or any(type(product_id) is not int or product_id <= 0 for product_id in product_ids)
                or type(include_rows) is not bool):
            raise ValidationError(_('Invalid central connection response.'))
        store = self._online_stock_store(self._get_store_record(store_id).id)
        products = self.env['ab_product'].browse(list(dict.fromkeys(product_ids))).exists()
        products.check_access('read')
        codes = list(dict.fromkeys(product.code for product in products if product.code))
        reports = {product.id: dict(state='unavailable', total=None, rows=[], product=product.display_name)
                   for product in products}
        if not codes:
            return reports

        inventory = self.env['ab_sales_inventory']
        try:
            destination = 'all-branches:' + inventory._offline_destination()
        except UserError:
            return reports
        scope = sha256(json.dumps([destination, self.env.uid, sorted(self.env.companies.ids),
                                   store.code]).encode()).hexdigest()
        caches = inventory.sudo().search([
            ('store_totals_scope', '=', scope), ('product_id', 'in', products.ids),
        ])
        try:
            data = inventory._sales_stock_rpc('store_totals_all_branches', store=store.code, codes=codes)
        except (requests.RequestException, UserError) as exc:
            response = getattr(exc, 'response', None)
            if response is not None and response.status_code in (401, 403):
                if not self.env.cr.readonly:
                    inventory.sudo().search([('store_totals_destination', '=', destination)]).write(
                        {'store_totals_report': False})
                for report in reports.values():
                    report['state'] = 'denied'
            elif central_unreachable(exc):
                since = fields.Datetime.now() - timedelta(days=1)
                for cache in caches:
                    if cache.store_totals_report and cache.last_sync_at and cache.last_sync_at >= since:
                        saved = cache.store_totals_report
                        reports[cache.product_id.id].update(state='cached', total=saved['total'], rows=[
                            dict(row, source='cached') for row in saved['rows']
                        ] if include_rows else [])
            return reports

        snapshots, stores = self._all_branch_snapshots(data, set(codes), store.code)
        for product in products:
            report = reports[product.id]
            snapshot = snapshots.get(product.code)
            if snapshot:
                report.update(state='known', total=snapshot['total'], rows=snapshot['rows'] if include_rows else [])
            elif include_rows:
                report['rows'] = stores
        if not self.env.cr.readonly:
            self._cache_all_branch_snapshots(inventory, caches, scope, destination, products, snapshots)
        return reports

    @api.model
    def _cache_all_branch_snapshots(self, inventory, caches, scope, destination, products, snapshots):
        by_product = {cache.product_id.id: cache for cache in caches}
        pending = []
        now = fields.Datetime.now()
        for product in products:
            snapshot = snapshots.get(product.code)
            cache = by_product.get(product.id)
            values = dict(store_totals_report=snapshot or False, last_sync_at=now)
            if cache:
                cache.write(values)
            elif snapshot:
                pending.append(dict(values, product_id=product.id, store_totals_scope=scope,
                                    store_totals_destination=destination, store_id=False))
        if pending:
            try:
                with self.env.cr.savepoint():
                    inventory.sudo().create(pending)
            except errors.UniqueViolation as exc:
                if exc.diag.constraint_name != 'ab_sales_inventory_remote_totals_unique':
                    raise
                for values in pending:
                    inventory._remember_remote_totals(scope, destination, products.browse(values['product_id']),
                                                      values['store_totals_report'])

    @api.model
    def _all_branch_snapshots(self, data, codes, current_code):
        invalid = ValidationError(_('Invalid central connection response.'))
        locations, products, at = data.get('stores'), data.get('products'), data.get('at')
        if not isinstance(locations, list) or not isinstance(products, list) or not isinstance(at, str) or not at:
            raise invalid
        stores = {}
        for location in locations:
            if not isinstance(location, dict):
                raise invalid
            code, name = location.get('code'), location.get('name')
            if not isinstance(code, str) or not code or code in stores or not isinstance(name, str):
                raise invalid
            stores[code] = dict(code=code, name=name, current=code == current_code,
                                qty=None, source='unknown', at=False)
        if current_code not in stores:
            raise invalid

        snapshots = {}
        for product in products:
            if not isinstance(product, dict):
                raise invalid
            code, unit, quantities = product.get('code'), product.get('unit'), product.get('quantities')
            if (not isinstance(code, str) or code not in codes or code in snapshots or not isinstance(unit, str)
                    or not isinstance(quantities, list) or len(quantities) != len(stores)
                    or any(type(qty) not in (int, float) or not isfinite(qty) for qty in quantities)):
                raise invalid
            total = sum(quantities)
            if not isfinite(total):
                raise invalid
            snapshots[code] = dict(total=round(total, 8), rows=[
                dict(row, unit=unit, qty=qty, source='central', at=at)
                for row, qty in zip(stores.values(), quantities)
            ])
        return snapshots, list(stores.values())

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
