import hashlib
import json
import math
from datetime import datetime, timedelta
from urllib.parse import urlparse

import requests
from cryptography.fernet import Fernet, InvalidToken

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import config


class CentralBalance(models.AbstractModel):
    _name = 'ab_sales_central_balance'
    _description = 'Central Sales Balance Reader'

    @api.model
    def configure(self, url, database, serial, api_key):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(self.env._('Settings administrator access is required.'))
        parsed = urlparse(url or '')
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            raise UserError(self.env._('A valid Central HTTPS address is required.'))
        if not isinstance(database, str) or not database.strip() or type(serial) is not int or serial <= 0 or not isinstance(api_key, str) or not api_key:
            raise UserError(self.env._('Central balance settings are incomplete.'))
        key = config.get('decryption_key')
        if not key:
            raise UserError(self.env._('Central balance encryption is unavailable.'))
        try:
            encrypted = Fernet(key.encode()).encrypt(api_key.encode()).decode()
        except (ValueError, TypeError):
            raise UserError(self.env._('Central balance encryption is unavailable.')) from None
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('ab_sales.central_url', url.rstrip('/'))
        params.set_param('ab_sales.central_db', database.strip())
        params.set_param('ab_sales.central_serial', serial)
        params.set_param('ab_sales.central_api_key_encrypted', encrypted)
        return True

    def _settings(self):
        params = self.env['ir.config_parameter'].sudo()
        url = params.get_param('ab_sales.central_url') or ''
        database = params.get_param('ab_sales.central_db') or ''
        encrypted = params.get_param('ab_sales.central_api_key_encrypted') or ''
        if not encrypted:
            shared = params.get_param('ab_sales.central_api_key') or ''
            encrypted = shared.removeprefix('fernet:') if shared.startswith('fernet:') else ''
        try:
            serial = int(params.get_param('ab_sales.central_serial') or 0)
            key = config.get('decryption_key')
            token = Fernet(key.encode()).decrypt(encrypted.encode()).decode() if key and encrypted else ''
        except (ValueError, TypeError, InvalidToken):
            return False
        parsed = urlparse(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment or not database or serial <= 0 or not token:
            return False
        return url.rstrip('/'), database, serial, token

    def _replication_settings(self):
        params = self.env['ir.config_parameter'].sudo()
        url = (params.get_param('ab_odoo_replication.central_url') or '').rstrip('/')
        database = params.get_param('ab_odoo_replication.central_db') or ''
        secret = params.get_param('ab_odoo_replication.central_api_key') or ''
        if secret.startswith('fernet:'):
            key = config.get('decryption_key')
            try:
                secret = Fernet(key.encode()).decrypt(secret[7:].encode()).decode() if key else ''
            except (ValueError, TypeError, InvalidToken):
                secret = ''
        parsed = urlparse(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or not database or not secret):
            raise UserError(self.env._('Central balance is unavailable.'))
        return url, database, secret

    def _central_read(self, model, method, **parameters):
        if method not in ('search_read', 'read_group'):
            raise ValueError('Central read method is unavailable')
        url, database, secret = self._replication_settings()
        try:
            response = requests.post(
                f'{url}/json/2/{model}/{method}', json=parameters,
                headers={'Authorization': 'bearer ' + secret, 'X-Odoo-Database': database},
                timeout=15, allow_redirects=False, verify=self._tls_verification(),
            )
            response.raise_for_status()
            if response.is_redirect:
                raise ValueError('Central redirected the request')
            return response.json()
        except (requests.RequestException, ValueError):
            raise UserError(self.env._('Central balance is unavailable.')) from None

    def _store_codes(self):
        stored = self.env['ir.config_parameter'].sudo().get_param('ab_sales.central_store_codes') or '[]'
        try:
            codes = json.loads(stored)
        except (TypeError, ValueError):
            return []
        return codes if isinstance(codes, list) and all(isinstance(code, str) for code in codes) else []

    def _scope(self, stores, settings):
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid') or ''
        if not origin:
            return False
        codes = sorted(store.code for store in stores if store.code)
        if len(codes) != len(stores) or len(codes) != len(set(codes)):
            return False
        basis = '\n'.join((settings[0], settings[1], str(settings[2]), settings[3], origin, *codes))
        return hashlib.sha256(basis.encode()).hexdigest(), origin, codes

    def _tls_verification(self):
        return self.env['ir.config_parameter'].sudo().get_param('ab_sales.central_ca_bundle') or True

    def _request(self, settings, origin, codes):
        try:
            response = requests.post(
                settings[0] + '/json/2/ab_sales_sync_request/store_totals',
                json={'serial': settings[2], 'origin': origin, 'codes': codes},
                headers={'Authorization': 'bearer ' + settings[3], 'X-Odoo-Database': settings[1]},
                timeout=15, allow_redirects=False, verify=self._tls_verification())
            if not response.ok or response.is_redirect:
                raise UserError(self.env._('Central balance is unavailable.'))
            return response.json()
        except (requests.RequestException, ValueError):
            raise UserError(self.env._('Central balance is unavailable.')) from None

    def popup_rows(self, product, store):
        product.ensure_one()
        product.check_access('read')
        if not product.code or not store.code:
            raise UserError(self.env._('Central balance is unavailable.'))
        invalid = self.env._('Central returned invalid balance data.')
        products = self._central_read('ab_product', 'search_read',
                                      domain=[['code', '=', product.code]], fields=['id', 'code'], limit=2)
        if not isinstance(products, list) or len(products) != 1 or products[0].get('code') != product.code:
            raise UserError(invalid)
        stores = self._central_read('ab_store', 'search_read', domain=[['active', '=', True]],
                                    fields=['id', 'code', 'name'], limit=1000)
        if (not isinstance(stores, list) or not stores or any(
                not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] <= 0
                or not isinstance(row.get('code'), str) or not row['code']
                or not isinstance(row.get('name'), str) or not row['name'] for row in stores)):
            raise UserError(invalid)
        ids = [row['id'] for row in stores]
        codes = [row['code'] for row in stores]
        if len(ids) != len(set(ids)) or len(codes) != len(set(codes)) or store.code not in codes:
            raise UserError(invalid)
        groups = self._central_read('ab_sales_inventory', 'read_group',
                                    domain=[['product_id', '=', products[0]['id']], ['store_id', 'in', ids]],
                                    fields=['store_id', 'balance:sum'], groupby=['store_id'], lazy=False)
        if not isinstance(groups, list):
            raise UserError(invalid)
        balances = {}
        for row in groups:
            pair = row.get('store_id') if isinstance(row, dict) else None
            amount = row.get('balance') if isinstance(row, dict) else None
            if (not isinstance(pair, (list, tuple)) or type(pair[0]) is not int or pair[0] not in ids
                    or pair[0] in balances or type(amount) not in (int, float) or not math.isfinite(amount)):
                raise UserError(invalid)
            balances[pair[0]] = max(0.0, float(amount))
        stamp = fields.Datetime.to_string(fields.Datetime.now())
        return [dict(store_id=row['code'], store_code=row['code'], store_name=row['name'],
                     balance=balances.get(row['id'], 0.0), source='central', refreshed_at=stamp,
                     can_refresh=False, cached_fallback=False, unavailable_reason=False)
                for row in stores]

    def _validated_popup_rows(self, data, product, selected_code):
        invalid = self.env._('Central returned invalid balance data.')
        if not isinstance(data, dict) or not isinstance(data.get('at'), str) or not isinstance(data.get('stores'), list) or not isinstance(data.get('products'), list):
            raise UserError(invalid)
        try:
            stamp = fields.Datetime.to_datetime(data['at'])
        except (TypeError, ValueError, OverflowError):
            raise UserError(invalid) from None
        if not stamp or stamp > datetime.utcnow() + timedelta(minutes=5) or stamp < datetime.utcnow() - timedelta(days=7):
            raise UserError(invalid)
        stores = data['stores']
        if not stores or len(stores) > 1000 or any(
                not isinstance(row, dict) or not isinstance(row.get('code'), str) or not row['code']
                or not isinstance(row.get('name'), str) or not row['name'] for row in stores):
            raise UserError(invalid)
        codes = [row['code'] for row in stores]
        if len(codes) != len(set(codes)) or selected_code not in codes:
            raise UserError(invalid)
        products = data['products']
        if len(products) > 1:
            raise UserError(invalid)
        quantities = None
        if products:
            entry = products[0]
            if not isinstance(entry, dict) or entry.get('code') != product.code or entry.get('unit') != product.uom_id.with_context(lang='en_US').name:
                raise UserError(invalid)
            quantities = entry.get('quantities')
            if not isinstance(quantities, list) or len(quantities) != len(stores) or any(
                    type(qty) not in (int, float) or qty < 0 or qty > 10**12 or not math.isfinite(qty)
                    for qty in quantities):
                raise UserError(invalid)
        return [dict(store_id=row['code'], store_code=row['code'], store_name=row['name'],
                     balance=float(quantities[index]) if quantities is not None else False,
                     source='central' if quantities is not None else 'unavailable',
                     refreshed_at=fields.Datetime.to_string(stamp) if quantities is not None else False,
                     can_refresh=False, cached_fallback=False,
                     unavailable_reason=False if quantities is not None else self.env._('Central balance is unavailable.'))
                for index, row in enumerate(stores)]

    def _validated(self, response, codes, products):
        invalid = self.env._('Central returned invalid balance data.')
        if not isinstance(response, dict) or not isinstance(response.get('found'), list) or not isinstance(response.get('rows'), list):
            raise UserError(invalid)
        if not isinstance(response.get('at'), str):
            raise UserError(invalid)
        try:
            stamp = fields.Datetime.to_datetime(response.get('at'))
        except (TypeError, ValueError, OverflowError):
            raise UserError(invalid) from None
        if not stamp or stamp > datetime.utcnow() + timedelta(minutes=5) or stamp < datetime.utcnow() - timedelta(days=7):
            raise UserError(invalid)
        by_code = {product.code: product for product in products}
        found = response['found']
        if any(not isinstance(code, str) for code in found) or len(found) != len(set(found)) or not set(found) <= set(codes):
            raise UserError(invalid)
        if any(not isinstance(row, dict) or not isinstance(row.get('code'), str)
               or not isinstance(row.get('product'), str) for row in response['rows']):
            raise UserError(invalid)
        store_codes = {row['code'] for row in response['rows']}
        if any(not isinstance(code, str) or not code for code in store_codes) or (found and not store_codes):
            raise UserError(invalid)
        expected = {(store_code, code) for store_code in store_codes for code in found}
        seen = set()
        values = []
        for row in response['rows']:
            if not isinstance(row, dict):
                raise UserError(invalid)
            if not isinstance(row.get('code'), str) or not isinstance(row.get('product'), str):
                raise UserError(invalid)
            pair = (row['code'], row['product'])
            qty = row.get('qty')
            if pair not in expected or pair in seen or type(qty) not in (int, float) or not math.isfinite(qty) or qty < 0 or row.get('unit') != by_code[pair[1]].uom_id.with_context(lang='en_US').name:
                raise UserError(invalid)
            seen.add(pair)
            values.append((pair[0], by_code[pair[1]], float(qty)))
        if seen != expected:
            raise UserError(invalid)
        return stamp, values, found, store_codes

    def refresh(self, products):
        products.check_access('read')
        if not products:
            return True
        settings = self._settings()
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid') or ''
        if not settings or not origin:
            raise UserError(self.env._('Central balance is unavailable.'))
        by_code = {product.code: product for product in products if product.code}
        if len(by_code) != len(products):
            raise UserError(self.env._('Central balance is unavailable.'))
        results = []
        missing = set()
        response_store_codes = None
        for offset in range(0, len(by_code), 200):
            codes = sorted(by_code)[offset:offset + 200]
            stamp, rows, found, store_codes = self._validated(self._request(settings, origin, codes), codes, products)
            if store_codes:
                if response_store_codes is not None and response_store_codes != store_codes:
                    raise UserError(self.env._('Central returned invalid balance data.'))
                response_store_codes = store_codes
            results.extend((stamp, *row) for row in rows)
            missing.update(set(codes) - set(found))
        store_codes = sorted(response_store_codes if response_store_codes is not None else self._store_codes())
        stores = self.env['ab_store'].sudo().search(fields.Domain('code', 'in', store_codes))
        if len(stores) != len(store_codes) or set(stores.mapped('code')) != set(store_codes):
            raise UserError(self.env._('Central returned invalid balance data.'))
        scope = self._scope(stores, settings) if stores else False
        if not scope:
            raise UserError(self.env._('Central balance is unavailable.'))
        inventory = self.env['ab_sales_inventory'].sudo()
        existing = inventory.search(fields.Domain('store_id', 'in', stores.ids) & fields.Domain('product_id', 'in', products.ids))
        by_pair = {(row.store_id.code, row.product_id.id): row for row in existing}
        if any(by_pair.get((store_code, product.id)) and
               by_pair[(store_code, product.id)].central_scope == scope[0] and
               by_pair[(store_code, product.id)].central_refreshed_at and
               by_pair[(store_code, product.id)].central_refreshed_at > stamp
               for stamp, store_code, product, _qty in results):
            raise UserError(self.env._('Central returned invalid balance data.'))
        for row in existing:
            if row.product_id.code in missing and row.central_scope == scope[0]:
                row.write({'central_scope': False})
        stores_by_code = {store.code: store for store in stores}
        for stamp, store_code, product, qty in results:
            row = by_pair.get((store_code, product.id))
            values = {'central_balance': qty, 'central_refreshed_at': stamp, 'central_scope': scope[0]}
            if row:
                if not row.central_refreshed_at or row.central_refreshed_at <= stamp:
                    row.write(values)
            else:
                inventory.create(dict(values, store_id=stores_by_code[store_code].id,
                                      product_id=product.id, product_code=product.code,
                                      product_eplus_serial=product.eplus_serial, balance=0))
        self.env['ir.config_parameter'].sudo().set_param('ab_sales.central_store_codes', json.dumps(store_codes))
        return True
