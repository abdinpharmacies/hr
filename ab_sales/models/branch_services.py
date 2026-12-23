"""Branch API operations with a read-only central aggregate balance exception."""
import hashlib
import json
import math
import logging
from datetime import datetime, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


_logger = logging.getLogger(__name__)


class BranchServices(models.AbstractModel):
    _inherit = 'ab_sales_branch_client'

    def _stores(self):
        configs = self.env['ab_sales_branch_rpc_config'].sudo().search(
            fields.Domain('active', '=', True))
        ids = set(configs.store_id.ids)
        allowed = self.env['ab_sales_header']._get_allowed_store_ids()
        ids &= set(allowed)
        return self.env['ab_store'].search(
            fields.Domain('id', 'in', list(ids))
            & fields.Domain('active', '=', True)
            & fields.Domain('allow_sale', '=', True), order='name, id')

    def _balance_snapshot(self, store, serials):
        serials = sorted({int(value) for value in serials if value})
        products = self.env['ab_product'].with_context(active_test=False).search(
            fields.Domain('eplus_serial', 'in', serials))
        if len(products) != len(serials) or set(products.mapped('eplus_serial')) != set(serials):
            raise UserError(_('Some products are unavailable at the branch.'))
        return self._product_balance_snapshot(store, products)

    def _product_balance_snapshot(self, store, products):
        products.check_access('read')
        by_code = {product.code: product for product in products if product.code}
        if len(by_code) != len(products):
            raise UserError(_('A product code is missing or ambiguous on this branch.'))
        config = self._config(store)
        result = []
        for offset in range(0, len(by_code), 200):
            codes = list(by_code)[offset:offset + 200]
            response = config._native_call('get_stock_snapshot_v2', product_codes=codes)
            rows = response.get('data')
            if not isinstance(rows, list) or len(rows) != len(codes):
                raise UserError(_('The branch returned invalid stock data.'))
            seen = set()
            for row in rows:
                code = row.get('product_code')
                if code not in codes or code in seen or type(row.get('balance')) not in (int, float):
                    raise UserError(_('The branch returned invalid stock data.'))
                seen.add(code)
                prices = [item.get('price') for item in row.get('batches', [])]
                if any(type(price) not in (int, float) or not math.isfinite(price) for price in prices):
                    raise UserError(_('The branch returned invalid stock data.'))
                factor = row.get('unit_factor')
                if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
                    raise UserError(_('The branch returned invalid stock data.'))
                product = by_code[code]
                ratio = factor / (product.uom_id.factor or factor)
                result.append({'product_eplus_serial': product.eplus_serial, 'product_id': product.id,
                               'product_code': code, 'store_code': store.code,
                               'balance': float(row['balance']) * ratio,
                               'default_price': max(prices) / ratio if prices else product.default_price,
                               'last_sync_at': response.get('fetched_at')})
            if seen != set(codes):
                raise UserError(_('The branch returned incomplete stock data.'))
        return result

    def _balances(self, store, serials):
        return self._balance_snapshot(store, serials)

    def _validate_balance_rows(self, store, rows):
        serials = set()
        for row in rows:
            product_id = row.get('product_id')
            if (type(product_id) is not int or product_id <= 0 or product_id in serials
                    or row.get('store_code') != store.code
                    or any(type(row.get(key)) not in (int, float)
                           or not math.isfinite(row[key]) or row[key] < 0
                           for key in ('balance', 'default_price'))):
                raise UserError(_('The branch returned invalid stock data.'))
            serials.add(product_id)


class ApiInventory(models.Model):
    _inherit = 'ab_sales_inventory'
    branch_refreshed_at = fields.Datetime(string='Branch Refreshed At', readonly=True)

    def _branch_sync_metadata(self, store, serials):
        store.check_access('read')
        rows = self.search(fields.Domain('store_id', '=', store.id)
                           & fields.Domain('product_eplus_serial', 'in', list(serials))
                           & fields.Domain('balance_refreshed_at', '!=', False))
        rows = rows.sorted(lambda r: (r.balance_refreshed_at or r.branch_refreshed_at or datetime.min, r.id))
        return {row.product_eplus_serial: {'balance': row.balance,
                'last_sync_at': fields.Datetime.to_string(row.balance_refreshed_at or row.branch_refreshed_at) if (row.balance_refreshed_at or row.branch_refreshed_at) else False}
                for row in rows}

    def _product_sync_metadata(self, store, products):
        store.check_access('read')
        rows = self.search(fields.Domain('store_id', '=', store.id)
                           & fields.Domain('product_id', 'in', products.ids)
                           & fields.Domain('balance_refreshed_at', '!=', False))
        rows = rows.sorted(lambda row: (row.balance_refreshed_at or row.branch_refreshed_at or datetime.min, row.id))
        return {row.product_id.id: {'balance': row.balance,
                'last_sync_at': fields.Datetime.to_string(row.balance_refreshed_at or row.branch_refreshed_at)}
                for row in rows}

    balance_refreshed_at = fields.Datetime(string='Balance Refreshed At', readonly=True)
    balance_source = fields.Selection([('eplus', 'E-Plus'), ('branch_api', 'Branch API')],
                                      string='Balance Source', readonly=True)

    def _apply_api_balances(self, store, rows, fetched, complete=False, *, started=None, scheduled=False):
        client = self.env['ab_sales_branch_client']
        client._config(store)
        client._validate_balance_rows(store, rows)
        fetched = fields.Datetime.to_datetime(fetched)
        if not fetched:
            raise UserError(_('The branch returned invalid stock data.'))
        self._apply_balance_cache(store, rows, 'branch_api', started or fetched,
                                  fetched=fetched, complete=complete, scheduled=scheduled)

    def _apply_balance_cache(self, store, rows, source, started, *, fetched=False,
                             complete=False, scheduled=False):
        """Private writer: callers must authorize and validate the complete response first.

        Local receipt time controls freshness; local request start orders responses.
        Provider timestamps remain diagnostic and cannot override a newer local save.
        """
        if not store.sudo().try_lock_for_update():
            raise UserError(_('A stock refresh is already running. Please retry.'))
        # A lock alone cannot prevent phantom inserts with Odoo's REPEATABLE READ.
        # Touch the row version without changing any branch/business value. A writer
        # with an older DB snapshot must then retry the entire transaction.
        self.env.cr.execute('UPDATE ab_store SET id = id WHERE id = %s', [store.id])
        now = datetime.utcnow()
        cutoff = now - timedelta(hours=1)
        Inventory = self.sudo()
        domain = fields.Domain('store_id', '=', store.id)
        by_product = {row['product_id']: row for row in rows}
        if not complete:
            domain &= fields.Domain('product_id', 'in', list(by_product))
        existing = Inventory.search(domain)
        existing.invalidate_recordset(['balance_refreshed_at', 'branch_refreshed_at', 'balance', 'default_price'])
        records_by_product = existing.grouped('product_id')
        if complete:
            for product in records_by_product:
                if product:
                    by_product.setdefault(product.id, {'balance': 0.0})
        creates = []
        for product_id, row in by_product.items():
            product = self.env['ab_product'].browse(product_id)
            records = records_by_product.get(product, Inventory)
            timestamps = [r.balance_refreshed_at or r.branch_refreshed_at for r in records]
            latest = max((t for t in timestamps if t), default=False)
            if latest and (latest > started or (scheduled and latest > cutoff)):
                continue
            values = {'balance': row['balance'], 'balance_refreshed_at': now, 'balance_source': source,
                      'product_id': product.id, 'product_code': product.code,
                      'product_eplus_serial': product.eplus_serial}
            if source == 'branch_api':
                values['branch_refreshed_at'] = fetched or now
                if 'default_price' in row:
                    values['default_price'] = row['default_price']
            if records:
                records.write(values)
            else:
                creates.append(dict(values, store_id=store.id))
        if creates:
            Inventory.create(creates)

    def _api_refresh_stores(self, stores, *, scheduled=False):
        client = self.env['ab_sales_branch_client']
        if not stores:
            raise UserError(_('No authorized branches are configured.'))
        products = self.env['ab_product'].search(
            fields.Domain('active', '=', True) & fields.Domain('code', '!=', False))
        snapshots = []
        for store in stores:
            started = datetime.utcnow()
            rows = client._product_balance_snapshot(store, products)
            client._validate_balance_rows(store, rows)
            snapshots.append((store, rows, fields.Datetime.to_string(fields.Datetime.now()), started))
        for store, rows, fetched, started in snapshots:
            self._apply_api_balances(store, rows, fetched, complete=True, started=started, scheduled=scheduled)
        return True

    def btn_update_balance_total(self):
        return self._api_refresh_stores(self.env['ab_sales_branch_client']._stores())

    def btn_update_balance_per_pos(self):
        try:
            return self.env['ab_sales_all_store_balance']._refresh(scheduled=True)
        except (AccessError, UserError):
            self.env.cr.rollback()
            _logger.warning('Scheduled all-store balance refresh unavailable; saved balances retained')
            return True

    def btn_update_balance_default_sales_store(self):
        store = self._get_default_sales_store()
        if not store:
            return True
        return self._api_refresh_stores(store, scheduled=True)


class ApiSalesDay(models.Model):
    _inherit = 'ab_sales_per_day'

    def _native_day_configs(self, sale_date):
        stores = self.env['ab_sales_branch_client']._stores()
        return self.env['ab_sales_branch_rpc_config'].sudo().search(
            fields.Domain('active', '=', True) & fields.Domain('store_id', 'in', stores.ids)
            & fields.Domain('native_sales_cutover_date', '!=', False)
            & fields.Domain('native_sales_cutover_date', '<=', sale_date))

    def _fetch_remote_sales_day(self, sale_date):
        result = []
        for config in self._native_day_configs(sale_date):
            totals = {}
            after = 0
            while True:
                response = config._native_call('get_sales_day_v2', sale_date=str(sale_date), after=after)
                rows = response.get('data')
                if response.get('sale_date') != str(sale_date) or not isinstance(rows, list):
                    raise UserError(_('The branch returned invalid sales data.'))
                for row in rows:
                    if (not isinstance(row, dict) or type(row.get('branch_line_id')) is not int
                            or row['branch_line_id'] <= after or not isinstance(row.get('product_code'), str)
                            or not row['product_code'] or type(row.get('quantity')) not in (int, float)
                            or not math.isfinite(row['quantity']) or row['quantity'] <= 0):
                        raise UserError(_('The branch returned invalid sales data.'))
                    after = row['branch_line_id']
                    code = row['product_code']
                    totals[code] = totals.get(code, 0.0) + row['quantity']
                next_after = response.get('next_after')
                if next_after is False:
                    break
                if type(next_after) is not int or next_after != after or not rows:
                    raise UserError(_('The branch returned invalid sales data.'))
            products = self.env['ab_product'].with_context(active_test=False).search(
                fields.Domain('code', 'in', list(totals))).grouped('code')
            for code, quantity in totals.items():
                product = products.get(code, self.env['ab_product'])
                if len(product) != 1 or product.uom_id.factor <= 0:
                    raise UserError(_('A product code is missing or ambiguous on this branch.'))
                result.append({'store_id': config.store_id.id, 'native_product_code': code,
                               'product_eplus_serial': product.eplus_serial, 'product_id': product.id,
                               'sales_qty': quantity / product.uom_id.factor})
        return result

    def _replace_sales_day(self, sale_date, rows):
        stores = self._native_day_configs(sale_date).store_id
        self.search(fields.Domain('sale_date', '=', sale_date)
                    & fields.Domain('store_id', 'in', stores.ids)).unlink()
        if rows:
            self.create([dict(row, sale_date=sale_date, sync_at=fields.Datetime.now()) for row in rows])
        return len(rows)


class ApiSalesHeader(models.Model):
    _inherit = 'ab_sales_header'


    @api.onchange('store_id')
    def _onchange_store_id(self):
        for header in self:
            if header.store_id and header.line_ids:
                header.line_ids._recompute_inventory_json()
        return

    @api.model
    def cron_update_status_from_store(self):
        self.refresh_bill_statuses()
        self.env['ab_sales_return_header'].refresh_return_statuses()
        return True


class ApiPosServices(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_cached_balance_totals(self, product_ids=None, store_id=None, include_sync_metadata=False):
        """All-store display totals come exclusively from the persistent inventory cache."""
        products = self.env['ab_product'].browse([int(p) for p in product_ids or []]).exists()
        products.check_access('read')
        snapshot = self.env['ab_sales_all_store_balance']._read_products(products)
        if include_sync_metadata:
            return {p.id: {'total_balance': snapshot['totals'].get(p.id, 0.0),
                           'total_refresh_success': p.id in snapshot['available_product_ids'],
                           'total_refreshed_at': snapshot['fetched_at']} for p in products}
        return {p.id: snapshot['totals'].get(p.id, 0.0) for p in products}

    @api.model
    def pos_refresh_search_balances(self, store_id=None, product_ids=None):
        products = self.env['ab_product'].browse([int(p) for p in product_ids or []]).exists()
        central_failed = False
        central = self.env['ab_sales_central_balance']
        if central._settings():
            try:
                central.refresh(products)
            except (UserError, AccessError):
                _logger.info('Central balance refresh unavailable')
                central_failed = True
        totals = self.pos_cached_balance_totals(product_ids, store_id, include_sync_metadata=True)
        for total in totals.values():
            total['total_refresh_failed'] = central_failed
        products = self.env['ab_product'].browse(list(totals))
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        if not store:
            return totals
        self.env['ab_sales_ui_api']._inventory_balance_store_ids(store.id)
        client = self.env['ab_sales_branch_client']
        success = False
        metadata = self.env['ab_sales_inventory']._product_sync_metadata(store, products)
        try:
            rows = client._product_balance_snapshot(store, products)
            metadata = {row['product_id']: {'balance': row['balance'], 'last_sync_at': row['last_sync_at']} for row in rows}
            success = True
        except (UserError, AccessError):
            _logger.info('Selected branch balance refresh unavailable for store=%s', store.id)
        return {p.id: dict(metadata.get(p.id, {}), refresh_success=success,
                           **totals[p.id]) for p in products}

    @api.model
    def pos_refresh_pos_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        self.env['ab_sales_ui_api']._inventory_balance_store_ids(store_id)
        products = self.env['ab_product'].browse([int(p) for p in product_ids or []]).exists()
        central_failed = False
        central = self.env['ab_sales_central_balance']
        if central._settings():
            try:
                central.refresh(products)
            except (UserError, AccessError):
                _logger.info('Central balance refresh unavailable')
                central_failed = True
        if not include_sync_metadata:
            return self._refresh_selected_balances(store_id, product_ids, False)
        totals = self.pos_cached_balance_totals(product_ids, store_id, include_sync_metadata=True)
        for total in totals.values():
            total['total_refresh_failed'] = central_failed
        try:
            result = self._refresh_selected_balances(store_id, product_ids, True)
            for product_id, values in result.items():
                values['total_refresh_failed'] = central_failed
            return result
        except (UserError, AccessError):
            products = self.env['ab_product'].browse(list(totals))
            store = self.env['ab_store'].browse(int(store_id or 0)).exists()
            metadata = self.env['ab_sales_inventory']._product_sync_metadata(store, products)
            return {p.id: dict(metadata.get(p.id, {}), refresh_success=False,
                               **totals[p.id]) for p in products}

    @api.model
    def _refresh_selected_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        client = self.env['ab_sales_branch_client']
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        products = self.env['ab_product'].browse([int(p) for p in product_ids or []]).exists()
        products.check_access('read')
        self.env['ab_sales_ui_api']._inventory_balance_store_ids(store.id)
        rows = client._product_balance_snapshot(store, products)
        result = {row['product_id']: row['balance'] for row in rows}
        if include_sync_metadata:
            # Use the existing validated branch API, including successful empty
            # snapshots. These display reads never change the cashier's line.
            stock_rows = client._stock(store, products)
            stock_by_code = {}
            for row in stock_rows:
                stock_by_code.setdefault(row['product_code'], []).append(row)
            metadata = {row['product_id']: {'balance': row['balance'], 'last_sync_at': row['last_sync_at']} for row in rows}
            totals = self.pos_cached_balance_totals(products.ids, store.id, include_sync_metadata=True)
            result = {}
            for product in products:
                if product.id not in metadata:
                    continue
                details = dict(metadata[product.id], refresh_success=True, **totals[product.id])
                result[product.id] = details
                payload = {'data': [dict(row, store_id=store.id, product_id=product.id)
                                    for row in stock_by_code.get(product.code, [])]}
                details.update(inventory_json=payload,
                               available_prices=self._available_prices_from_inventory(product, payload),
                               is_priced=bool(product.is_priced))
            return result
        result['_refreshed_at'] = fields.Datetime.to_string(fields.Datetime.now())
        return result

    def _api_customer(self, store, result):
        config = self.env['ab_sales_branch_client']._config(store)
        config._validate_identity(result)
        customer = result.get('customer')
        if not customer:
            return {'status': 'not_found', 'customer': False}
        code = customer.get('code')
        branch_id = customer.get('branch_customer_id')
        if not isinstance(code, str) or not code or type(branch_id) is not int or branch_id <= 0:
            raise UserError(_('The branch returned an invalid customer.'))
        Customer = self.env['ab_customer']
        Customer.check_access('read')
        matches = Customer.with_context(active_test=False).search(fields.Domain('code', '=', code), limit=2)
        if len(matches) > 1 or (matches and not matches.active):
            raise UserError(_('The customer reference is ambiguous.'))
        if matches:
            record = matches
            if (record.default_store_id and record.default_store_id != store
                    or record.mobile_phone and customer.get('phone') and record.mobile_phone != customer['phone']):
                raise UserError(_('The customer reference is ambiguous.'))
        else:
            record = Customer.sudo().create({'code': code, 'name': customer['name'],
                                             'mobile_phone': customer.get('phone') or False,
                                             'address': customer.get('address') or False,
                                             'default_store_id': store.id})
        return {'status': 'found', 'customer': self._customer_payload(record),
                'branch_customer_id': branch_id}

    @api.model
    def pos_customer_lookup(self, phone=None, store_id=None):
        if not store_id:
            return {'status': 'need_store', 'message': _('Select a branch to search customers.')}
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        config = self.env['ab_sales_branch_client']._config(store)
        phone = self._normalize_phone(phone)
        if not phone:
            raise UserError(_('Enter a phone number.'))
        result = config._native_call('lookup_customer_v2', phone=phone)
        return self._api_customer(store, result)

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None):
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        config = self.env['ab_sales_branch_client']._config(store)
        validated = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        digest = hashlib.sha256(json.dumps([self.env.cr.dbname, self.env.uid, store.code, validated],
                                          sort_keys=True).encode()).hexdigest()
        token = 'customer-' + digest
        result = config._native_call('register_customer_v2', token=token, customer=validated)
        if result.get('status') == 'central_unavailable':
            return {'status': 'central_unavailable', 'details': validated}
        if result.get('status') == 'replication_pending':
            return {'status': 'replication_pending', 'message': _('Central customer import is pending. Retry customer selection.')}
        if result.get('status') not in ('created', 'found'):
            raise UserError(_('The branch returned an invalid customer registration response.'))
        customer = config._native_call('lookup_customer_v2', code=result.get('code'))
        if (not customer.get('customer') or customer['customer'].get('branch_customer_id') != result.get('branch_customer_id')):
            raise UserError(_('The branch returned an invalid customer.'))
        selected = self._api_customer(store, customer)
        selected['status'] = result['status']
        return selected


class ApiProductBalances(models.Model):
    _inherit = 'ab_product'

    def _get_all_stores_balance_html(self, product_serials=None):
        snapshot = self.env['ab_sales_all_store_balance']._read(product_serials)
        rows = []
        products = self.env['ab_product'].search(fields.Domain('eplus_serial', 'in', list(snapshot['totals'])))
        codes = {product.eplus_serial: product.code for product in products}
        for store in self.env['ab_sales_all_store_balance']._stores():
            for serial in sorted(snapshot['totals']):
                balance = snapshot['balances'].get((store.id, serial))
                rows.append((store.display_name, codes.get(serial) or '',
                             str(balance) if balance is not None else '—',
                             _('Cached balance') if balance is not None else _('Unavailable')))
        return self.env['ir.qweb']._render('ab_sales.callcenter_product_store_balance_html', {'rows': rows})


class ApiProductSearch(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def search_products(self, *args, **kwargs):
        rows = super().search_products(*args, **kwargs)
        store_id = self._resolve_store_id(header_id=kwargs.get('header_id'), store_id=kwargs.get('store_id'))
        if store_id:
            products = self.env['ab_product'].browse([row['id'] for row in rows])
            store = self.env['ab_store'].browse(store_id)
            totals = self.env['ab_sales_all_store_balance']._read_products(products)
            cache = self.env['ab_sales_inventory']._product_sync_metadata(store, products)
            for row in rows:
                cached = cache.get(row['id'], {})
                row['pos_balance_stale'] = True
                row['pos_balance_refreshed_at'] = cached.get('last_sync_at')
                row['pos_balance'] = cached.get('balance')
                row['balance'] = totals['totals'][row['id']]
                row['total_balance_unavailable'] = row['id'] not in totals['available_product_ids']
        return rows
