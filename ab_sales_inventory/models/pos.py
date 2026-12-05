import hashlib
import json
import uuid

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class _SubmitPreview:
    """Server-created, transaction-local stock used only to prepare draft lines."""

    def __init__(self, store_id, product_ids):
        self.store_id = store_id
        self.product_ids = tuple(dict.fromkeys(product_ids))
        self.rows = {}

    def stock(self, inventory, store, product):
        if product.id not in self.rows:
            # Central accepts at most 200 codes per request.
            ids = [pid for pid in self.product_ids if pid not in self.rows]
            offset = ids.index(product.id) // 200 * 200
            products = inventory.env['ab_product'].browse(ids[offset:offset + 200]).exists()
            products.check_access('read')
            result = inventory._offline_stock(store, products)
            self.rows.update({pid: rows for pid, (_facts, rows) in result.items()})
        return self.rows[product.id]


class NativeSalesPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def _native_relational_id(self, value):
        if isinstance(value, (list, tuple)):
            value = value[0] if value else False
        return int(value or 0)

    @api.model
    def _native_request_fingerprint(self, payload):
        header = payload.get('header') or {}
        signature = {
            'header': {
                'store_id': self._native_relational_id(header.get('store_id')),
                'customer_id': self._native_relational_id(header.get('customer_id')),
                'is_delivery': bool(header.get('is_delivery')),
                'employee_delivery_id': self._native_relational_id(header.get('employee_delivery_id')),
                'new_customer_name': header.get('new_customer_name') or '',
                'new_customer_phone': header.get('new_customer_phone') or '',
                'new_customer_address': header.get('new_customer_address') or '',
                'description': header.get('description') or '',
                'invoice_address': header.get('invoice_address') or '',
            },
            'lines': [],
            'applied_program_ids': [],
        }
        for line in payload.get('lines') or []:
            if not isinstance(line, dict) or not line.get('product_id'):
                continue
            product_id = self._native_relational_id(line.get('product_id'))
            product = self.env['ab_product'].browse(product_id).exists()
            signature['lines'].append({
                'product_id': product_id,
                'qty_str': str(line.get('qty_str') or '1').strip(),
                'sell_price': round(float(line.get('sell_price') or 0), 6),
                'target_sell_price': round(float(line.get('target_sell_price') or 0), 6),
                'uom_id': self._pos_line_uom_id(product, line.get('uom_id')),
                'unavailable_reason': line.get('unavailable_reason') or '',
                'unavailable_reason_other': str(line.get('unavailable_reason_other') or '').strip(),
            })
        program_id = payload.get('applied_program_id')
        if isinstance(program_id, (list, tuple)):
            program_id = program_id[0] if program_id else False
        if program_id:
            signature['applied_program_ids'] = [int(program_id)]
        value = json.dumps(signature, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
        return hashlib.sha256(value.encode()).hexdigest()

    @api.model
    def _with_submit_preview(self, payload):
        store_id = (payload.get('header') or {}).get('store_id')
        if not store_id or not self.env['ab_sales_inventory']._offline_enabled():
            return self
        ids = (self._native_relational_id(line['product_id']) for line in payload.get('lines') or []
               if isinstance(line, dict) and line.get('product_id'))
        return self.with_context(_native_submit_preview=_SubmitPreview(int(store_id), ids))

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        payload = payload if payload is not None else kwargs
        if isinstance(payload, dict) and self.env['ab_sales_backend']._is_native((payload.get('header') or {}).get('store_id')):
            fingerprint = self._native_request_fingerprint(payload)
            token = str((payload.get('header') or {}).get('pos_client_token') or '').strip()
            existing = self.env['ab_sales_header'].with_context(active_test=False).search([
                ('pos_client_token', '=', token),
                ('native_backend', '=', True),
            ], limit=1) if token else self.env['ab_sales_header']
            if existing and existing.native_request_fingerprint and existing.native_request_fingerprint != fingerprint:
                raise ValidationError(_('The request token is already assigned to different invoice content.'))
            self = self._with_submit_preview(payload).with_context(
                native_pos_hr_token=payload.get('pos_hr_session_token'),
                native_request_fingerprint=fingerprint,
            )
        return super().pos_submit(payload=payload)

    @api.model
    def pos_retry(self, header_id=None, token=None, payload=None, pos_hr_session_token=None):
        if isinstance(payload, dict):
            self = self._with_submit_preview(payload)
        return super(NativeSalesPOS, self.with_context(native_pos_hr_token=pos_hr_session_token)).pos_retry(
            header_id=header_id, token=token, payload=payload, pos_hr_session_token=pos_hr_session_token)

    @api.model
    def pos_barcode_products(self, barcode=None, store_id=None):
        local = bool(store_id and self.env['ab_sales_inventory']._offline_enabled())
        if local:
            self.env['ab_sales_backend']._check_store(store_id)
        result = super(NativeSalesPOS, self.with_context(local_barcode_catalog=local)).pos_barcode_products(
            barcode=barcode, store_id=store_id)
        if local:
            lookup = self._catalog_rows(store_id, [row['id'] for row in result])
            for row in result:
                row.update(self._catalog_values(lookup.get(row['id'])))
            return result
        if self.env['ab_sales_backend']._is_native(store_id):
            balances = self.pos_refresh_pos_balances(store_id, [row['id'] for row in result])
            for row in result:
                row.update(balance=balances.get(row['id'], 0), pos_balance=balances.get(row['id'], 0))
        return result

    def _catalog_domain(self, store_id):
        inventory = self.env['ab_sales_inventory']
        dest = inventory._offline_destination()
        cutoff = self.env['ir.config_parameter'].sudo().get_param('ab_sales.stock_denied.' + dest)
        domain = (fields.Domain('store_id', '=', store_id) & fields.Domain('catalog_destination', '=', dest)
                  & fields.Domain('last_sync_at', '!=', False) & fields.Domain('product_id', '!=', False))
        return domain & fields.Domain('last_sync_at', '>', cutoff) if cutoff else domain

    def _catalog_rows(self, store_id, ids):
        # Caller has checked the selected store and obtains IDs from accessible products.
        rows = self.env['ab_sales_inventory'].sudo().search(
            self._catalog_domain(store_id) & fields.Domain('product_id', 'in', ids))
        return {r.product_id.id: r for r in rows}

    def _catalog_values(self, row):
        return dict(local_catalog=True, balance=row.balance if row else None, pos_balance=row.balance if row else None,
                    stock_unknown=not row, stock_cached=bool(row), pos_balance_unavailable=not row,
                    pos_balance_last_sync_at=fields.Datetime.to_string(row.last_sync_at) if row else False)

    @api.model
    def _native_inventory_rows(self, store_id, product):
        store = self.env['ab_sales_backend']._check_store(store_id)
        product.check_access('read')
        if not product or product.is_service:
            return []
        preview = self.env.context.get('_native_submit_preview')
        if isinstance(preview, _SubmitPreview) and store.id == preview.store_id and product.id in preview.product_ids:
            stock = preview.stock(self.env['ab_sales_inventory'], store, product)
        else:
            stock = self.env['ab_sales_stock_allocation']._source_rows(store, product)
        return self._native_display_rows(store, product, stock)

    @api.model
    def _native_display_rows(self, store, product, stock):
        if not stock:
            return []
        factor = float(product._stock_unit_factor(product.uom_id))
        return [{
            'source_id': row['source_id'], 'source_identity': row['source_identity'],
            'store_id': store.id, 'store_eplus_serial': store.eplus_serial,
            'product_id': product.id, 'product_eplus_serial': product.eplus_serial,
            'qty': row['qty'] / factor, 'qty_in_small_unit': row['qty'],
            'price': row['price'] * factor, 'cost': row['cost'] * factor,
            'exp_date': row['expiry'] or False,
        } for row in stock]

    @api.model
    def _pos_submit_response(self, header, apply_submit=True):
        if not header.native_backend:
            return super()._pos_submit_response(header, apply_submit=apply_submit)
        if apply_submit:
            return header.action_submit(request_token=header.pos_client_token)
        header._validate_native_approval()
        return header._native_approval_result()

    @api.model
    def _fill_lines_balance_from_offline(self, header):
        if header.native_backend:
            header.line_ids._recompute_inventory_json()
            return
        return super()._fill_lines_balance_from_offline(header)

    @api.model
    def _store_default_price(self, store_id, product):
        if self.env['ab_sales_backend']._is_native(store_id):
            self.env['ab_sales_backend']._check_store(store_id)
            product.check_access('read')
            return product.default_price
        return super()._store_default_price(store_id, product)

    @api.model
    def pos_product_details(self, store_id, product_id):
        if not self.env['ab_sales_backend']._is_native(store_id):
            return super().pos_product_details(store_id, product_id)
        self.env['ab_sales_backend']._check_store(store_id)
        product = self.env['ab_product'].browse(int(product_id)).exists()
        product.check_access('read')
        if not product:
            raise ValidationError(_('Select an existing product.'))
        header = self.env['ab_sales_header'].new({'store_id': int(store_id), 'native_backend': True})
        line = self.env['ab_sales_line'].new({'header_id': header, 'product_id': product.id,
                                             'uom_id': product.uom_id.id, 'qty_str': '1'})
        status = {}
        inventory = self.env['ab_sales_inventory']
        if inventory._offline_enabled():
            snapshot, stock = inventory._offline_stock(header.store_id, product, warm=True)[product.id]
            line.inventory_json = {'data': self._native_display_rows(header.store_id, product, stock)}
            status = dict(stock_unknown=not snapshot and not product.is_service, stock_cached=bool(snapshot.get('cached')),
                          pos_balance_last_sync_at=snapshot.get('at'), inventory_json=line.inventory_json)
        else:
            line._recompute_inventory_json()
        line._compute_inventory_data()
        prices = self._available_prices_list(line)
        available = sum(row['qty'] for row in prices)
        return {
            **status,
            'balance': available, 'total_balance': available, 'pos_balance': available,
            'cost': line.cost, 'sell_price': prices[0]['price'],
            'available_prices': prices, 'is_priced': bool(product.is_priced), 'is_service': bool(product.is_service),
            'inventory_table_html': line.inventory_table_html,
            'uom_id': product.uom_id.id, 'uom_name': product.uom_id.name,
            'uom_category_id': product.uom_category_id.id, 'uom_factor': product.uom_id.factor,
            'default_uom_id': product.uom_id.id, 'default_uom_factor': product.uom_id.factor,
            'only_default_sales_uom': product.only_default_sales_uom, 'default_price': product.default_price,
        }

    @api.model
    def pos_refresh_pos_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        if not self.env['ab_sales_backend']._is_native(store_id):
            return super().pos_refresh_pos_balances(store_id=store_id, product_ids=product_ids,
                                                  include_sync_metadata=include_sync_metadata)
        self.env['ab_sales_backend']._check_store(store_id)
        include_sync_metadata = include_sync_metadata or self.env.context.get('native_catalog_stock_metadata')
        products = self.env['ab_product'].browse([int(pid) for pid in (product_ids or [])]).exists()
        products.check_access('read')
        store = self.env['ab_store'].browse(int(store_id))
        cache = self.env['ab_sales_inventory']
        offline = cache._offline_enabled()
        if offline and self.env.context.get('pos_catalog_only'):
            cached = self._catalog_rows(store.id, products.ids)
            result = {p.id: self._catalog_values(cached.get(p.id)) for p in products}
            if not include_sync_metadata:
                return {pid: value['balance'] for pid, value in result.items()}
            return {pid: dict(value, last_sync_at=value['pos_balance_last_sync_at'],
                              refresh_success=not value['stock_unknown']) for pid, value in result.items()}
        facts = cache._offline_stock(store, products, warm=include_sync_metadata and len(products) == 1) if offline else {}
        batches = {pid: pair[1] for pid, pair in facts.items()} if offline else self._native_product_batches(store, products)
        refreshed_at = fields.Datetime.to_string(fields.Datetime.now()) if include_sync_metadata else False
        result = {}
        for product in products:
            stock = batches.get(product.id, [])
            qty = sum(row['qty'] for row in stock)
            balance = qty / float(product._stock_unit_factor(product.uom_id)) if qty else 0.0
            if not include_sync_metadata:
                result[product.id] = balance
                continue
            metadata = {'balance': balance, 'last_sync_at': refreshed_at, 'refresh_success': True}
            if offline:
                snapshot = facts[product.id][0]
                metadata.update(stock_unknown=not snapshot and not product.is_service,
                                stock_cached=bool(snapshot.get('cached')),
                                last_sync_at=snapshot.get('at'), refresh_success=bool(snapshot))
            if self.env.context.get('pos_line_inventory'):
                inventory = {'data': self._native_display_rows(store, product, stock)}
                metadata.update(inventory_json=inventory, is_priced=bool(product.is_priced), is_service=bool(product.is_service),
                                available_prices=self._available_prices_from_inventory(product, inventory))
            result[product.id] = metadata
        return result

    @api.model
    def _native_product_batches(self, store, products):
        if self.env['ab_sales_inventory']._offline_enabled():
            return {pid: item[1] for pid, item in self.env['ab_sales_inventory']._offline_stock(store, products).items()}
        raise AccessError(_('This store is unavailable for native sales.'))

    @api.model
    def _native_stock_candidate_domain(self, store_id):
        return fields.Domain.TRUE

    @api.model
    def pos_customer_lookup(self, phone=None, store_id=None):
        if not self.env['ab_sales_backend']._is_native(store_id):
            return super().pos_customer_lookup(phone=phone, store_id=store_id)
        store = self.env['ab_sales_backend']._check_store(store_id)
        phone = self._normalize_phone(phone)
        customer = self.env['ab_customer'].search([('mobile_phone', '=', phone),
                                                  ('default_store_id', '=', store.id)], limit=1)
        return {'status': 'found', 'customer': self._customer_payload(customer)} if customer else {'status': 'not_found'}

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None):
        if not self.env['ab_sales_backend']._is_native(store_id):
            return super().pos_customer_create(phone=phone, name=name, address=address, store_id=store_id)
        store = self.env['ab_sales_backend']._check_store(store_id)
        values = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        existing = self.pos_customer_lookup(phone=values['phone'], store_id=store.id)
        if existing['status'] == 'found':
            return existing
        customer = self.env['ab_customer'].create({
            'code': 'N' + uuid.uuid4().hex[:15],
            'name': values['name'], 'mobile_phone': values['phone'],
            'address': values['address'], 'default_store_id': store.id,
        })
        return {'status': 'created', 'customer': self._customer_payload(customer)}


class NativeSalesUI(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def _attach_pos_sync_metadata(self, rows, store_id):
        if self.env['ab_sales_backend']._is_native(store_id):
            self.env['ab_sales_backend']._check_store(store_id)
            refreshed_at = fields.Datetime.to_string(fields.Datetime.now())
            for row in rows:
                row['pos_balance_last_sync_at'] = refreshed_at
            return rows
        return super()._attach_pos_sync_metadata(rows, store_id)

    @api.model
    def pos_store_status(self, store_id=None):
        sid = store_id.id if isinstance(store_id, models.BaseModel) else store_id
        if self.env['ab_sales_backend']._is_native(sid):
            self.env['ab_sales_backend']._check_store(sid)
            return True
        return super().pos_store_status(store_id=store_id)

    @api.model
    def _inventory_balance_by_serial(self, product_serials, store_id=None):
        if self.env.context.get('local_barcode_catalog'):
            return {}
        if self.env['ab_sales_backend']._is_native(store_id):
            self.env['ab_sales_backend']._check_store(store_id)
            products = self.env['ab_product'].search([('eplus_serial', 'in', product_serials)])
            if self.env['ab_sales_inventory']._offline_enabled():
                rows = self.env['ab_sales_pos_api']._catalog_rows(store_id, products.ids)
                return {p.eplus_serial: rows[p.id].balance for p in products if p.id in rows}
            balances = self.env['ab_sales_pos_api'].pos_refresh_pos_balances(store_id, products.ids)
            return {p.eplus_serial: balances.get(p.id, 0) for p in products}
        return super()._inventory_balance_by_serial(product_serials, store_id=store_id)

    @api.model
    def _inventory_total_and_pos_balances_by_serial(self, product_serials, store_id=None):
        if self.env['ab_sales_backend']._is_native(store_id):
            balances = self._inventory_balance_by_serial(product_serials, store_id=store_id)
            return balances, balances
        return super()._inventory_total_and_pos_balances_by_serial(product_serials, store_id=store_id)

    @api.model
    def search_products(self, query='', limit=60, has_balance=True, has_pos_balance=False,
                        header_id=None, store_id=None, customer_phone=None, item_type='all',
                        min_price=None, max_price=None):
        sid = self._resolve_store_id(header_id=header_id, store_id=store_id)
        if not self.env['ab_sales_backend']._is_native(sid):
            return super().search_products(query=query, limit=limit, has_balance=has_balance,
                has_pos_balance=has_pos_balance, header_id=header_id, store_id=store_id,
                customer_phone=customer_phone, item_type=item_type,
                min_price=min_price, max_price=max_price)
        self.env['ab_sales_backend']._check_store(sid)
        price_bounds = self._product_price_bounds(min_price, max_price)
        limit = max(1, min(120, int(limit)))
        domain = fields.Domain('active', '=', True) & self._product_price_domain(price_bounds)
        if has_balance or has_pos_balance:
            stock_domain = self.env['ab_sales_pos_api']._native_stock_candidate_domain(sid)
            if query:
                stock_domain |= fields.Domain('is_service', '=', True)
            domain &= stock_domain
        if item_type in ('medicine', 'non_medicine'):
            domain &= fields.Domain('is_medicine', '=', item_type == 'medicine')
        product_model = self.env['ab_product']
        if query.strip():
            term = query.strip().replace('*', '%')
            # Keep barcode matching independent of the outer name/code scan.
            barcode_products = product_model._search(fields.Domain('barcode_ids.name', 'ilike', term))
            domain &= (fields.Domain('name', 'ilike', term) | fields.Domain('code', 'ilike', term)
                       | fields.Domain('id', 'in', barcode_products))
        product_ids = []
        balances = {}
        pos = self.env['ab_sales_pos_api']
        local = self.env['ab_sales_inventory']._offline_enabled()
        if local and (has_balance or has_pos_balance):
            unavailable = self.env['ab_sales_inventory'].sudo()._search(
                pos._catalog_domain(sid) & fields.Domain('balance', '<=', 0)).subselect('product_id')
            eligible = fields.Domain('id', 'not in', unavailable)
            domain &= eligible | fields.Domain('is_service', '=', True) if query else eligible
        offset = 0
        stock_only = has_balance or has_pos_balance
        page_size = max(48, limit) if stock_only or price_bounds else limit
        while len(product_ids) < limit:
            page = product_model.search(domain, order='name, id', limit=page_size, offset=offset)
            if not page:
                break
            candidates = page
            if price_bounds:
                candidates = page.filtered(lambda p: self._product_price_matches(
                    {'default_price': p.default_price}, price_bounds))
            if not local:
                page_balances = self.env['ab_sales_pos_api'].pos_refresh_pos_balances(sid, candidates.ids)
                balances.update(page_balances)
                if stock_only:
                    candidates = candidates.filtered(lambda p: page_balances.get(p.id, 0) > 0 or (query and p.is_service))
            product_ids.extend(candidates.ids[:limit - len(product_ids)])
            if len(page) < page_size:
                break
            offset += page_size
        products = product_model.browse(product_ids)
        rows = products.read(self._safe_fields('ab_product', ['name', 'product_card_name', 'code', 'is_service',
            'default_price', 'is_priced', 'is_medicine', 'allow_sell_fraction', 'eplus_serial',
            'uom_id', 'uom_category_id', 'only_default_sales_uom']))
        by_id = {p.id: p for p in products}
        cached = pos._catalog_rows(sid, product_ids) if local else {}
        for row in rows:
            product = by_id[row['id']]
            balance = balances.get(product.id, 0)
            row.update(balance=balance, pos_balance=balance, has_balance=balance > 0,
                has_pos_balance=balance > 0, uom_factor=product.uom_id.factor,
                default_uom_factor=product.uom_id.factor, customer_order_count_3m=0,
                is_top_customer=False, branch_order_count_30d=0, is_top_branch=False,
                is_pinned=False, rank_source='')
            if local:
                row.update(pos._catalog_values(cached.get(product.id)))
                row['has_balance'] = row['has_pos_balance'] = (row['balance'] or 0) > 0
        return rows

    @api.model
    def _bill_wizard_header_payload(self, header, record_type='sale'):
        result = super()._bill_wizard_header_payload(header, record_type=record_type)
        if record_type == 'sale' and header.native_backend:
            result['can_return'] = header.status == 'saved'
        return result

    @api.model
    def _bill_wizard_header_serial_text(self, header, record_type='sale'):
        if record_type == 'sale' and header.native_backend:
            return 'N-%s' % header.id
        return super()._bill_wizard_header_serial_text(header, record_type=record_type)

    @api.model
    def _bill_wizard_receipt_total_value(self, header, record_type='sale', fallback_total=0.0):
        if record_type == 'sale' and header.native_posted:
            return header.native_totals['total_bill_net']
        if record_type == 'return' and header.native_posted:
            return header.native_refund
        return super()._bill_wizard_receipt_total_value(header, record_type=record_type, fallback_total=fallback_total)
