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
        by_id = {product.id: product for product in products}
        config = self._config(store)
        result = []
        product_ids = list(by_id)
        for offset in range(0, len(product_ids), 200):
            ids = product_ids[offset:offset + 200]
            response = config._native_call('get_stock_snapshot_v2', product_ids=ids)
            rows = response.get('data')
            if not isinstance(rows, list) or len(rows) != len(ids):
                raise UserError(_('The branch returned invalid stock data.'))
            seen = set()
            for row in rows:
                product_id = row.get('product_id')
                if (type(product_id) is not int or product_id not in ids or product_id in seen
                        or type(row.get('balance')) not in (int, float)):
                    raise UserError(_('The branch returned invalid stock data.'))
                seen.add(product_id)
                prices = [item.get('price') for item in row.get('batches', [])]
                if any(type(price) not in (int, float) or not math.isfinite(price) for price in prices):
                    raise UserError(_('The branch returned invalid stock data.'))
                factor = row.get('unit_factor')
                if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
                    raise UserError(_('The branch returned invalid stock data.'))
                product = by_id[product_id]
                ratio = factor / (product.uom_id.factor or factor)
                result.append({'product_eplus_serial': product.eplus_serial, 'product_id': product.id,
                               'product_code': product.code, 'store_code': store.code,
                               'balance': float(row['balance']) * ratio,
                               'default_price': max(prices) / ratio if prices else product.default_price,
                               'last_sync_at': response.get('fetched_at')})
            if seen != set(ids):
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
                            or row['branch_line_id'] <= after or type(row.get('product_id')) is not int
                            or row['product_id'] <= 0 or type(row.get('quantity')) not in (int, float)
                            or not math.isfinite(row['quantity']) or row['quantity'] <= 0):
                        raise UserError(_('The branch returned invalid sales data.'))
                    after = row['branch_line_id']
                    product_id = row['product_id']
                    totals[product_id] = totals.get(product_id, 0.0) + row['quantity']
                next_after = response.get('next_after')
                if next_after is False:
                    break
                if type(next_after) is not int or next_after != after or not rows:
                    raise UserError(_('The branch returned invalid sales data.'))
            products = self.env['ab_product'].browse(list(totals)).exists()
            if len(products) != len(totals):
                raise UserError(_('The branch returned invalid sales data.'))
            products.check_access('read')
            for product in products:
                if not math.isfinite(product.uom_id.factor) or product.uom_id.factor <= 0:
                    raise UserError(_('The branch returned invalid sales data.'))
                result.append({'store_id': config.store_id.id, 'native_product_code': product.code,
                               'product_eplus_serial': product.eplus_serial, 'product_id': product.id,
                               'sales_qty': totals[product.id] / product.uom_id.factor})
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
                           'total_refreshed_at': snapshot['fetched_at_by_product'].get(p.id)} for p in products}
        return {p.id: snapshot['totals'].get(p.id, 0.0) for p in products}

    @api.model
    def pos_refresh_search_balances(self, store_id=None, product_ids=None):
        products = self.env['ab_product'].browse([int(p) for p in product_ids or []]).exists()
        totals = self.pos_cached_balance_totals(product_ids, store_id, include_sync_metadata=True)
        for total in totals.values():
            total['total_refresh_failed'] = False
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
        if not include_sync_metadata:
            return self._refresh_selected_balances(store_id, product_ids, False)
        totals = self.pos_cached_balance_totals(product_ids, store_id, include_sync_metadata=True)
        for total in totals.values():
            total['total_refresh_failed'] = False
        try:
            result = self._refresh_selected_balances(store_id, product_ids, True)
            for product_id, values in result.items():
                values['total_refresh_failed'] = False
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
            stock_rows, group_support = client._stock(store, products, include_group_support=True)
            stock_by_product = {}
            for row in stock_rows:
                stock_by_product.setdefault(row['product_id'], []).append(row)
            metadata = {row['product_id']: {'balance': row['balance'], 'last_sync_at': row['last_sync_at']} for row in rows}
            totals = self.pos_cached_balance_totals(products.ids, store.id, include_sync_metadata=True)
            result = {}
            for product in products:
                if product.id not in metadata:
                    continue
                details = dict(metadata[product.id], refresh_success=True, **totals[product.id])
                result[product.id] = details
                payload = {'data': [dict(row, store_id=store.id) for row in stock_by_product.get(product.id, [])],
                           'sales_stock_groups': group_support}
                details.update(inventory_json=payload,
                               available_prices=self._available_prices_from_inventory(product, payload),
                               is_priced=bool(product.is_priced), is_service=bool(product.is_service))
            return result
        result['_refreshed_at'] = fields.Datetime.to_string(fields.Datetime.now())
        return result

    @api.model
    def pos_customer_lookup(self, phone=None, store_id=None):
        if not store_id:
            return {'status': 'need_store', 'message': _('Select a branch to search customers.')}
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        self.env['ab_sales_branch_client']._config(store)
        phone = self._normalize_phone(phone)
        if not phone:
            raise UserError(_('Enter a phone number.'))
        # Discovery must work when Central is already down. Registration on
        # Central will still resolve an existing customer or reject a conflict.
        customers = self.env['ab_customer'].with_context(active_test=False).search(
            fields.Domain('mobile_phone', '=', phone)
            | fields.Domain('work_phone', '=', phone)
            | fields.Domain('delivery_phone', '=', phone), limit=2)
        if len(customers) > 1:
            raise UserError(_('The customer reference is ambiguous.'))
        if not customers:
            return {'status': 'not_found', 'customer': False}
        return {'status': 'found', 'customer': dict(self._customer_payload(customers), archived=not customers.active)}

    def _customer_registration_request(self, phone, name, address, store_id, is_delivery, pos_hr_session_token):
        store = self.env['ab_store'].browse(int(store_id or 0)).exists()
        config = self.env['ab_sales_branch_client']._config(store)
        session = self._pos_require_sales_session(pos_hr_session_token)
        if session:
            self.env['ab_employee_access_sales_pos_api']._require_scoped_store(
                store.id, profile=session._get_pos_profile())
        if type(is_delivery) is not bool:
            raise UserError(_('Invalid customer request.'))
        validated = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        payload = dict(validated, is_delivery=is_delivery)
        digest = hashlib.sha256(json.dumps([self.env.cr.dbname, self.env.uid,
                                           session.employee_id.id if session else False, store.id, payload],
                                          sort_keys=True).encode()).hexdigest()
        return config, 'customer-' + digest, payload

    def _pull_registered_customer(self, customer_id, code, phone):
        if 'ab_odoo_replication' not in self.env.registry:
            return False
        replication = self.env['ab_odoo_replication'].sudo()
        Customer = replication.env['ab_customer'].with_context(active_test=False)
        occupied = Customer.browse(customer_id).exists()
        if occupied and occupied.code != code:
            return False
        if (occupied and phone not in [self._normalize_phone(value) for value in
                                      (occupied.mobile_phone, occupied.work_phone,
                                       occupied.delivery_phone) if isinstance(value, str)]):
            return False
        if Customer.search_count(fields.Domain('code', '=', code) & fields.Domain('id', '!=', customer_id), limit=1):
            return False
        rows = self.env['ab_sales_central_balance']._central_read(
            'ab_customer', 'search_read', domain=[['id', '=', customer_id]],
            fields=['id', 'code', 'active', 'mobile_phone', 'work_phone', 'delivery_phone'], limit=1)
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or type(rows[0].get('id')) is not int or rows[0].get('id') != customer_id
                or rows[0].get('code') != code or rows[0].get('active') is not True
                or phone not in [self._normalize_phone(value) for value in
                                 (rows[0].get('mobile_phone'), rows[0].get('work_phone'),
                                  rows[0].get('delivery_phone')) if isinstance(value, str)]):
            return False
        if occupied and occupied.active:
            return True
        Cursor = replication.env['ab_odoo_replication_log']
        cursor = Cursor.search(fields.Domain('model_name', '=', 'ab_customer'), limit=1)
        if cursor:
            cursor.lock_for_update()
            checkpoint = {name: cursor[name] for name in ('last_write_date', 'last_id', 'last_run')}
        replication.replicate_model('ab_customer', commit=False, replicate_all=True,
                                    extra_domain=[('id', '=', customer_id)])
        imported = Customer.browse(customer_id).exists()
        if (not imported or not imported.active or imported.code != code
                or phone not in [self._normalize_phone(value) for value in
                                 (imported.mobile_phone, imported.work_phone,
                                  imported.delivery_phone) if isinstance(value, str)]):
            raise UserError(_('Central customer import is pending. Retry customer selection.'))
        if cursor:
            cursor.write(checkpoint)
        else:
            Cursor.search(fields.Domain('model_name', '=', 'ab_customer')).unlink()
        return True

    def _pos_customer_registration_result(self, result, payload, pull=False):
        status = result.get('status')
        details = {name: payload[name] for name in ('phone', 'name', 'address')}
        if status in ('not_found', 'registration_rejected'):
            return {'status': status, 'message': result.get('message', '')}
        if status in ('registration_queued', 'confirmation_pending'):
            return {'status': status, 'details': details, 'message': result.get('message', '')}
        customer_id, code = result.get('central_customer_id'), result.get('code')
        valid_reference = type(customer_id) is int and customer_id > 0 and isinstance(code, str) and bool(code)
        if status == 'replication_pending':
            branch_id = result.get('branch_customer_id')
            if (not valid_reference or (branch_id is not None and branch_id is not False
                                        and (type(branch_id) is not int or branch_id != customer_id))):
                return {'status': status, 'details': details, 'message': result.get('message', '')}
        elif (status not in ('created', 'found') or not valid_reference
              or customer_id != result.get('branch_customer_id')):
            raise UserError(_('The branch returned an invalid customer registration response.'))
        Customer = self.env['ab_customer'].with_context(active_test=False)
        record = Customer.browse(customer_id).exists()
        verified = status != 'replication_pending'
        if pull and (not verified or not (record and record.active and record.code == code)):
            try:
                with self.env.cr.savepoint():
                    verified = self._pull_registered_customer(customer_id, code, payload['phone'])
            except Exception as error:
                _logger.warning('Scoped Call Center customer replication did not complete: %s', type(error).__name__)
            record = Customer.browse(customer_id).exists()
        if (verified and record and record.active and record.code == code
                and payload['phone'] in [self._normalize_phone(value) for value in
                                         (record.mobile_phone, record.work_phone, record.delivery_phone)
                                         if isinstance(value, str)]):
            record.check_access('read')
            return {'status': status, 'customer': self._customer_payload(record)}
        return {'status': 'replication_pending' if status == 'replication_pending'
                else 'callcenter_replication_pending', 'details': details}

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None, is_delivery=False,
                            pos_hr_session_token=None):
        config, token, payload = self._customer_registration_request(
            phone, name, address, store_id, is_delivery, pos_hr_session_token)
        result = config._native_call('register_customer_v2', token=token, customer=payload,
                                     request_timeout=(5, max(45, config.connection_timeout)))
        return self._pos_customer_registration_result(result, payload, pull=True)

    @api.model
    def pos_customer_registration_status(self, phone=None, name=None, address=None, store_id=None, is_delivery=False,
                                         pos_hr_session_token=None):
        config, token, payload = self._customer_registration_request(
            phone, name, address, store_id, is_delivery, pos_hr_session_token)
        result = config._native_call('get_customer_registration_v2', token=token, request_timeout=(2, 4))
        return self._pos_customer_registration_result(result, payload, pull=True)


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
