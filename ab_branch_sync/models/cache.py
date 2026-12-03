"""Central balance snapshots and conservative branch reservations; no local ledger."""
from collections import defaultdict
from decimal import Decimal
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


def _physical_batch_quantity(batch, quantity):
    factor = Decimal(str(batch['box_factor']))
    pieces = Decimal(str(batch['physical_per_box']))
    value = Decimal(str(quantity))
    if factor <= 0 or pieces <= 0:
        raise ValidationError(_('Quantity must represent whole physical units for this store.'))
    physical = int((value * pieces / factor).to_integral_value())
    restored = (Decimal(physical) * factor / pieces).quantize(Decimal('.00000001'))
    return physical, restored


class SalesCache(models.Model):
    _inherit = 'ab_sales_inventory'

    central_product_uom_basis = fields.Boolean(readonly=True, copy=False)
    central_revision = fields.Integer(readonly=True, copy=False)
    central_watermark = fields.Integer(readonly=True, copy=False)
    central_accepted_serials = fields.Json(readonly=True, copy=False)
    central_batches = fields.Json(readonly=True, copy=False)
    central_initialized = fields.Boolean(readonly=True, copy=False)
    _store_product_unique = models.Constraint('UNIQUE(store_id, product_id)', 'A product can have only one inventory record per branch.')

    @api.model
    def _central_rows(self, store, product):
        product.ensure_one()
        return self._central_rows_by_product(store, product).get(product.id, [])

    @api.model
    def _central_rows_by_product(self, store, products):
        self.env['ab_sales_backend']._check_store(store.id)
        products.check_access('read')
        journal = self.env['ab_branch_sync_operation']
        if journal._is_live_store(store):
            rows = {}
            by_code = {p.code: p for p in products}
            codes = list(by_code)
            for offset in range(0, len(codes), 200):
                page = codes[offset:offset + 200]
                items = journal._live_request(store, codes=page)['products']
                if items.keys() != set(page):
                    raise ValidationError(_('Synchronize the product catalog before selling these items.'))
                for code, item in items.items():
                    product = by_code[code]
                    if item['units'] != product._rollout_unit_signature():
                        raise ValidationError(_('Synchronize the selling units for %s with central.', code))
                    rows[product.id] = self._available_central_batches(item['batches'], {}, fields.Date.context_today(self))
            return rows
        caches = self.sudo().search_fetch([
            ('store_id', '=', store.id), ('product_id', 'in', products.ids),
            ('central_initialized', '=', True),
        ], ['product_id', 'central_product_uom_basis', 'central_watermark',
            'central_accepted_serials', 'central_batches'])
        if (any(not row.central_product_uom_basis for row in caches)
                or (len(caches) != len(products) and not journal._param('ready'))):
            raise ValidationError(_('Download the central stock snapshot before selling this product.'))
        if not caches:
            return {}
        by_code = defaultdict(list)
        for row in caches:
            by_code[row.product_id.code].append((row, set(row.central_accepted_serials or [])))
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        pending = journal.sudo().with_context(active_test=False).search_fetch([
            ('direction', '=', 'out'), ('store_id', '=', store.id), ('origin', '=', origin),
            ('kind', '=', 'sale'), ('serial', '>', min(caches.mapped('central_watermark'))),
        ], ['serial', 'payload'])
        reservations = defaultdict(lambda: defaultdict(float))
        for operation in pending:
            for item in operation.payload.get('cache_reservations', []):
                for cache, accepted in by_code.get(item['product_code'], ()):
                    if operation.serial > cache.central_watermark and operation.serial not in accepted:
                        for allocation in item['batches']:
                            reservations[cache.id][allocation['source_id']] += allocation['qty']
        today = fields.Date.context_today(self)
        return {row.product_id.id: self._available_central_batches(
            row.central_batches, reservations[row.id], today) for row in caches}

    @staticmethod
    def _available_central_batches(batches, reservations, today):
        rows = [dict(row) for row in batches or []]
        remaining = sum(reservations.values())
        for row in rows:
            deducted = min(row['qty'], reservations.get(row['source_id'], 0))
            row['qty'] -= deducted
            remaining -= deducted
        for row in rows:
            deducted = min(row['qty'], remaining)
            row['qty'] -= deducted
            remaining -= deducted
            row['expiry'] = fields.Date.to_date(row['expiry']) if row.get('expiry') else False
        return [row for row in rows if not row['expiry'] or row['expiry'] >= today]

    @api.model
    def _accept_central_snapshot(self, store, snapshot):
        if not self.env.su:
            raise AccessError(_('Only the synchronization service can replace stock snapshots.'))
        if (snapshot.get('version') != 2 or snapshot.get('stock_basis') != 'product_uom_reference' or snapshot.get('store') != store.code
                or snapshot.get('origin') != self.env['ir.config_parameter'].sudo().get_param('database.uuid')
                or type(snapshot.get('revision')) is not int or snapshot['revision'] < 1
                or type(snapshot.get('watermark')) is not int or snapshot['watermark'] < 0
                or not isinstance(snapshot.get('products'), list) or len(snapshot['products']) > 500
                or not snapshot.get('at')):
            raise ValidationError(_('Invalid central stock snapshot.'))
        accepted = snapshot.get('accepted_serials', [])
        if not isinstance(accepted, list) or any(type(s) is not int or s <= snapshot['watermark'] for s in accepted):
            raise ValidationError(_('Invalid central stock snapshot.'))
        items = snapshot['products']
        if any(not isinstance(item, dict) or not isinstance(item.get('code'), str) or not item['code']
               for item in items):
            raise ValidationError(_('Invalid central stock snapshot.'))
        codes = [item['code'] for item in items]
        if len(set(codes)) != len(codes):
            raise ValidationError(_('Invalid central stock snapshot.'))
        products = self.env['ab_product'].with_context(active_test=False).search(
            fields.Domain('code', 'in', codes))
        by_code = products.grouped('code')
        cache_rows = self.search(fields.Domain('store_id', '=', store.id) & fields.Domain('product_id', 'in', products.ids))
        by_product = {row.product_id.id: row for row in cache_rows}
        unchanged = []
        new_rows = []
        for item in items:
            if (not isinstance(item.get('batches'), list)
                    or not all(isinstance(item.get(k), (int, float)) and math.isfinite(item[k]) and item[k] >= 0 for k in ('balance', 'default_price'))):
                raise ValidationError(_('Invalid central stock snapshot.'))
            source_ids = set()
            for batch in item['batches']:
                if (not isinstance(batch, dict) or type(batch.get('source_id')) is not int or batch['source_id'] <= 0 or batch['source_id'] in source_ids
                        or not isinstance(batch.get('qty'), (int, float)) or isinstance(batch['qty'], bool)
                        or not math.isfinite(batch['qty']) or batch['qty'] < 0
                        or not all(isinstance(batch.get(k), (int, float)) and math.isfinite(batch[k]) and batch[k] >= 0 for k in ('price', 'cost'))):
                    raise ValidationError(_('Invalid central stock snapshot.'))
                source_ids.add(batch['source_id'])
                if batch.get('expiry'):
                    fields.Date.to_date(batch['expiry'])
            product = by_code.get(item['code'])
            if not product or len(product) != 1:
                raise ValidationError(_('Synchronize the product catalog entry for %s before downloading stock.', item['code']))
            cache = by_product.get(product.id)
            if cache and cache.central_initialized and (cache.central_revision > snapshot['revision'] or cache.central_watermark > snapshot['watermark']):
                continue
            values = {'store_id': store.id, 'product_id': product.id, 'product_code': product.code,
                      'product_eplus_serial': product.eplus_serial, 'balance': item['balance'],
                      'default_price': item['default_price'], 'last_sync_at': snapshot['at'],
                      'central_revision': snapshot['revision'], 'central_watermark': snapshot['watermark'],
                      'central_accepted_serials': accepted,
                      'central_batches': item['batches'], 'central_initialized': True, 'central_product_uom_basis': True}
            if not cache:
                new_rows.append(values)
            elif all(cache[key] == value for key, value in values.items()
                     if key not in ('store_id', 'product_id', 'last_sync_at')):
                unchanged.append(cache.id)
            else:
                cache.write(values)
        if unchanged:
            self.browse(unchanged).write({'last_sync_at': snapshot['at']})
        if new_rows:
            self.create(new_rows)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(any(key.startswith('central_') for key in vals) for vals in vals_list):
            raise AccessError(_('Only the synchronization service can replace stock snapshots.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and (any(key.startswith('central_') for key in vals) or self.filtered('central_initialized')):
            raise AccessError(_('Only the synchronization service can replace stock snapshots.'))
        return super().write(vals)

    def _backend_inventory_snapshot(self, store, product_serials=None):
        if not self.env['ab_branch_sync_operation']._uses_central(store):
            return super()._backend_inventory_snapshot(store, product_serials=product_serials)
        self.env['ab_sales_backend']._check_store(store.id)
        domain = fields.Domain('active', '=', True)
        if product_serials is not None:
            domain &= fields.Domain('eplus_serial', 'in', product_serials)
        products = self.env['ab_product'].search(domain)
        balances = self.env['ab_sales_pos_api'].pos_refresh_pos_balances(store.id, products.ids)
        return [{'product_eplus_serial': p.eplus_serial, 'store_eplus_serial': store.eplus_serial,
                 'balance': balances[p.id], 'default_price': p.default_price} for p in products]

    def btn_update_balance_total(self):
        result = super().btn_update_balance_total()
        self.env['ab_branch_sync_operation']._refresh_snapshots()
        return result

    def _get_working_balance_store_pairs(self, exclude_default=False, default_store=None):
        pairs = super()._get_working_balance_store_pairs(exclude_default=exclude_default, default_store=default_store)
        journal = self.env['ab_branch_sync_operation']
        return [(store, serial) for store, serial in pairs if not journal._uses_central(store)]

    def btn_update_balance_per_pos(self):
        result = super().btn_update_balance_per_pos()
        self.env['ab_branch_sync_operation']._refresh_snapshots()
        return result

    def btn_update_balance_default_sales_store(self):
        store = self._get_default_sales_store()
        if self.env['ab_branch_sync_operation']._uses_central(store):
            return self.env['ab_branch_sync_operation']._refresh_snapshots(store_ids=store.ids)
        return super().btn_update_balance_default_sales_store()


class Backend(models.Model):
    _inherit = 'ab_sales_backend'

    @api.model
    def _is_native(self, store_id):
        store = self.env['ab_store'].sudo().browse(int(store_id or 0))
        if self.env['ab_branch_sync_operation']._uses_central(store):
            return True
        return super()._is_native(store_id)

    @api.model
    def _check_store(self, store_id, cashier=False):
        store = self.env['ab_store'].browse(int(store_id)).exists()
        journal = self.env['ab_branch_sync_operation']
        if not journal._uses_central(store, 'branch'):
            return super()._check_store(store_id, cashier=cashier)
        store = self._check_branch_store_access(store_id, cashier=cashier)
        journal.sudo()._ensure_store_connection(store)
        return store

    @api.model
    def _check_branch_store_access(self, store_id, cashier=False):
        """Authorize POS preparation without allowing a sale before readiness."""
        store = self.env['ab_store'].browse(int(store_id)).exists()
        if not self.env['ab_branch_sync_operation']._uses_central(store, 'branch'):
            raise AccessError(_('This store is unavailable for native sales.'))
        # Branch inventory access follows existing sales access. The API user
        # on central owns inventory permissions; local tills need no extra role.
        user = self.env.user
        sales = self.env['ab_sales_header']
        sales.check_access('read')
        if not user.has_group('base.group_user'):
            raise AccessError(_('Native sales access is required.'))
        if hasattr(sales, '_raise_sales_prevented'):
            sales._raise_sales_prevented()
        if cashier and not (user.has_group('base.group_system')
                            or user.has_group('ab_sales.group_ab_sales_manager')
                            or user.has_group('ab_sales.group_ab_sales_cashier')):
            raise AccessError(_('Cashier access is required.'))
        if not store.active or not store.allow_sale:
            raise AccessError(_('This store is unavailable for native sales.'))
        return store


class Allocation(models.Model):
    _inherit = 'ab_sales_stock_allocation'

    @api.model
    def _source_rows(self, store, product):
        if self.env['ab_branch_sync_operation']._uses_central(store, 'branch'):
            return self.env['ab_sales_inventory']._central_rows(store, product)
        return super()._source_rows(store, product)

    @api.model
    def _stock_context_unit_id(self, product):
        return product._stock_reference_unit().id

    @api.model
    def _post_sale_plan(self, sale, plans):
        if not self.env['ab_branch_sync_operation']._uses_central(sale.store_id, 'branch'):
            return super()._post_sale_plan(sale, plans)
        for plan in plans:
            for row in plan['allocations']:
                # Live and staged batches carry their immutable physical conversion.
                if 'physical_per_box' in row:
                    physical, restored = _physical_batch_quantity(row, row['take'])
                    if not 0 < physical < 2**31 or restored != Decimal(str(row['take'])):
                        raise ValidationError(_('Quantity must represent whole physical units for this store.'))
            allocations = [{'source_id': row['source_id'], 'qty': row['take'],
                            'price': row['price'], 'cost': row['cost']} for row in plan['allocations']]
            plan['line']._set_native_stock_snapshot(plan, allocations)
        return self.browse()

    @api.model
    def _post_return(self, line, qty):
        if not self.env['ab_branch_sync_operation']._uses_central(line.header_id.store_id, 'branch'):
            return super()._post_return(line, qty)
        previous = self.env['ab_sales_return_line'].search(
            fields.Domain('native_origin_line_id', '=', line.native_origin_line_id.id)
            & fields.Domain('header_id.native_posted', '=', True))
        if qty <= 0 or round(qty + sum(previous.mapped('native_stock_qty')), 8) > line.native_origin_line_id._return_stock_limit():
            raise ValidationError(_('The return exceeds the original sold quantity.'))
        return self.browse()


class Sale(models.Model):
    _inherit = 'ab_sales_header'

    def _validate_native_stock_evidence(self):
        if not self.env['ab_branch_sync_operation']._uses_central(self.store_id, 'branch'):
            return super()._validate_native_stock_evidence()
        for line in self.line_ids:
            data = self.native_totals['line_context'].get(str(line.id), {})
            if data.get('is_service'):
                continue
            deducted = sum(row['qty'] for row in line.native_allocations or [])
            if (not self._stock_qty_matches(deducted, data.get('deducted_qty'))
                    or not self._stock_qty_matches(line.native_requested_stock_qty, data.get('stock_qty'))
                    or not self._stock_qty_matches(line.native_shortage_qty, data.get('shortage_qty'))):
                raise ValidationError(_('The branch approval does not match its cached stock reservation.'))
        return True

    def _central_snapshot(self):
        result = super()._central_snapshot()
        if self.env['ab_branch_sync_operation']._uses_central(self.store_id, 'branch'):
            result.pop('allocations', None)
            if 'metadata' in self._fields and isinstance(self.sudo().metadata, dict):
                replica_serial = self.sudo().metadata.get('source_db_serial')
                if type(replica_serial) is int and replica_serial > 0:
                    result['promotion_replica_serial'] = replica_serial
            result['cache_reservations'] = [{'source_line': str(line.id), 'product_code': line.product_id.code,
                                            'batches': line.native_allocations or []} for line in self.line_ids]
        return result


class POS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def _native_product_batches(self, store, products):
        if not self.env['ab_branch_sync_operation']._uses_central(store, 'branch'):
            return super()._native_product_batches(store, products)
        return self.env['ab_sales_inventory']._central_rows_by_product(
            store, products.filtered(lambda product: not product.is_service))

    @api.model
    def _native_stock_candidate_domain(self, store_id):
        if not self.env['ab_branch_sync_operation']._uses_central(self.env['ab_store'].browse(store_id), 'branch'):
            return super()._native_stock_candidate_domain(store_id)
        store = self.env['ab_sales_backend']._check_store(store_id)
        journal = self.env['ab_branch_sync_operation']
        if journal._is_live_store(store):
            return fields.Domain('code', 'in', journal._live_request(store, 'stock_codes')['codes'])
        # Use the same cache record rules as the stock listing. Expiry and
        # pending reservations are checked on the resulting product page.
        cache = self.env['ab_sales_inventory']
        query = cache._search([
            ('store_id', '=', store_id), ('central_initialized', '=', True)])
        return fields.Domain('id', 'in', query.subselect(cache._field_to_sql(query.table, 'product_id')))


class BackendReads(models.Model):
    _inherit = 'ab_sales_header'

    @api.model
    def _backend_stock_lines(self, store, product_serials, crx=None):
        if not self.env['ab_sales_backend']._is_native(store.id):
            return super()._backend_stock_lines(store, product_serials, crx=crx)
        self.env['ab_sales_backend']._check_store(store.id)
        products = self.env['ab_product'].search(fields.Domain('eplus_serial', 'in', product_serials))
        if set(products.mapped('eplus_serial')) != set(product_serials):
            raise AccessError(_('Requested products are not accessible.'))
        return [dict(row, exp_date=fields.Date.to_string(row['exp_date']) if row['exp_date'] else '')
                for product in products for row in self.env['ab_sales_pos_api']._native_inventory_rows(store.id, product)]


class CustomerReads(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _backend_lookup_customer(self, store, phone):
        if self.env['ab_sales_backend']._is_native(store.id):
            return self.pos_customer_lookup(phone=phone, store_id=store.id)
        return super()._backend_lookup_customer(store, phone)

    def _backend_customer_values(self, store, reference=None, phone=None):
        if not self.env['ab_sales_backend']._is_native(store.id):
            return super()._backend_customer_values(store, reference=reference, phone=phone)
        self.env['ab_sales_backend']._check_store(store.id)
        # Missing replicated customers are not silently imported from the retired source.
        raise ValidationError(_('Synchronize the customer catalog before using this reference.'))


class DailySales(models.Model):
    _inherit = 'ab_sales_per_day'

    def _backend_sales_day(self, store, day):
        if not self.env['ab_sales_backend']._is_native(store.id):
            return super()._backend_sales_day(store, day)
        from datetime import datetime, time, timedelta
        self.env['ab_sales_backend']._check_store(store.id)
        start = datetime.combine(day, time.min)
        lines = self.env['ab_sales_line'].search(fields.Domain('header_id.store_id', '=', store.id)
            & fields.Domain('header_id.native_backend', '=', True) & fields.Domain('header_id.status', '=', 'saved')
            & fields.Domain('header_id.create_date', '>=', start) & fields.Domain('header_id.create_date', '<', start + timedelta(days=1)))
        returns = self.env['ab_sales_return_line']._read_group(
            fields.Domain('native_origin_line_id', 'in', lines.ids) & fields.Domain('header_id.native_posted', '=', True),
            ['native_origin_line_id'], ['native_stock_qty:sum'])
        returned = {line.id: qty for line, qty in returns}
        quantities = {}
        for line in lines:
            product = line.product_id
            factor = float(product._stock_unit_factor(product.uom_id)) if not product.is_service else 1
            quantities[product.id] = quantities.get(product.id, 0) + (line.native_requested_stock_qty - returned.get(line.id, 0)) / factor
        return [{'store_eplus_serial': store.eplus_serial, 'product_eplus_serial': product.eplus_serial,
                 'sales_qty': quantities[product.id], 'sale_date': str(day)} for product in lines.product_id]


class LegacyInvoiceReads(models.Model):
    _inherit = 'ab_sales_header'

    def _backend_invoice_statuses(self, store, serials):
        if self.env['ab_sales_backend']._is_native(store.id):
            self.env['ab_sales_backend']._check_store(store.id)
            raise ValidationError(_('Use native invoice references for this branch. Historical invoices require review.'))
        return super()._backend_invoice_statuses(store, serials)


class LegacyReturnReads(models.Model):
    _inherit = 'ab_sales_return_header'

    def _backend_invoice_date(self, store, invoice, require_saved=False):
        if self.env['ab_sales_backend']._is_native(store.id):
            self.env['ab_sales_backend']._check_store(store.id)
            raise ValidationError(_('Use native invoice references for this branch. Historical invoices require review.'))
        return super()._backend_invoice_date(store, invoice, require_saved=require_saved)


class SnapshotFreshness(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_refresh_pos_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        result = super().pos_refresh_pos_balances(store_id=store_id, product_ids=product_ids,
                                                 include_sync_metadata=include_sync_metadata)
        if self.env['ab_branch_sync_operation']._is_live_store(self.env['ab_store'].browse(store_id)):
            return result
        if include_sync_metadata and self.env['ab_branch_sync_operation']._uses_central(self.env['ab_store'].browse(store_id), 'branch'):
            caches = self.env['ab_sales_inventory'].search(fields.Domain('store_id', '=', store_id)
                & fields.Domain('product_id', 'in', list(result)))
            timestamps = {cache.product_id.id: fields.Datetime.to_string(cache.last_sync_at) for cache in caches}
            for product_id, values in result.items():
                values['last_sync_at'] = timestamps.get(product_id, False)
        return result


class SnapshotFreshnessUI(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def _attach_pos_sync_metadata(self, rows, store_id):
        if not self.env['ab_branch_sync_operation']._uses_central(self.env['ab_store'].browse(store_id), 'branch'):
            return super()._attach_pos_sync_metadata(rows, store_id)
        self.env['ab_sales_backend']._check_store(store_id)
        if self.env['ab_branch_sync_operation']._is_live_store(self.env['ab_store'].browse(store_id)):
            for row in rows:
                row['pos_balance_last_sync_at'] = fields.Datetime.to_string(fields.Datetime.now())
            return rows
        caches = self.env['ab_sales_inventory'].search(fields.Domain('store_id', '=', store_id)
            & fields.Domain('product_id', 'in', [row.get('id') for row in rows if row.get('id')]))
        timestamps = {cache.product_id.id: fields.Datetime.to_string(cache.last_sync_at) for cache in caches}
        for row in rows:
            row['pos_balance_last_sync_at'] = timestamps.get(row.get('id'), False)
        return rows
