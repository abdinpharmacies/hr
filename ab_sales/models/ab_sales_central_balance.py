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
    def configure(self, url, database, api_key):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(self.env._('Settings administrator access is required.'))
        parsed = urlparse(url or '')
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            raise UserError(self.env._('A valid Central HTTPS address is required.'))
        if not isinstance(database, str) or not database.strip() or not isinstance(api_key, str) or not api_key:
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
        params.set_param('ab_sales.central_api_key', 'fernet:' + encrypted)
        return True

    def _reader_settings(self):
        params = self.env['ir.config_parameter'].sudo()
        url = params.get_param('ab_sales.central_url') or ''
        database = params.get_param('ab_sales.central_db') or ''
        shared = params.get_param('ab_sales.central_api_key') or ''
        if not shared.startswith('fernet:'):
            return False
        encrypted = shared.removeprefix('fernet:')
        try:
            key = config.get('decryption_key')
            token = Fernet(key.encode()).decrypt(encrypted.encode()).decode() if key and encrypted else ''
        except (ValueError, TypeError, InvalidToken):
            return False
        parsed = urlparse(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment or not database or not token:
            return False
        return url.rstrip('/'), database, token

    def _settings(self):
        settings = self._reader_settings()
        if not settings:
            return False
        try:
            serial = int(config.get('db_serial', 0) or 0)
        except (TypeError, ValueError):
            return False
        return (settings[0], settings[1], serial, settings[2]) if serial > 0 else False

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

    def _request(self, settings, origin, codes, *, store_code=None):
        method = 'store_totals'
        payload = {'serial': settings[2], 'origin': origin, 'codes': codes}
        if store_code:
            method = 'store_totals_all_branches'
            payload.update(store=store_code, context={'lang': 'en_US'})
        try:
            response = requests.post(
                f'{settings[0]}/json/2/ab_sales_sync_request/{method}', json=payload,
                headers={'Authorization': 'bearer ' + settings[3], 'X-Odoo-Database': settings[1]},
                timeout=(5, 15), allow_redirects=False, verify=self._tls_verification())
            if response.status_code in (401, 403):
                raise AccessError(self.env._('Central balance is unavailable.'))
            if not response.ok or response.is_redirect:
                raise UserError(self.env._('Central balance is unavailable.'))
            return response.json()
        except (requests.RequestException, ValueError):
            raise UserError(self.env._('Central balance is unavailable.')) from None

    def stock_reader_reports(self, products, selected_code=None):
        """Return live display-only totals without using the CRM replica identity."""
        products.check_access('read')
        reports = {product.id: dict(state='unavailable', total=None, rows=[], product=product.display_name)
                   for product in products}
        by_code = {product.code: product for product in products if product.code}
        if not by_code:
            return reports
        if len(by_code) != len(products.filtered('code')):
            raise UserError(self.env._('Central returned invalid balance data.'))
        settings = self._reader_settings()
        if not settings:
            return reports
        url, database, token = settings
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid') or ''
        try:
            serial = int(config.get('db_serial', 0) or 0)
        except (TypeError, ValueError):
            serial = 0
        for product in products:
            if product.code:
                reports[product.id]['scope'] = hashlib.sha256(json.dumps([
                    url, database, serial, token, origin, selected_code or '', product.code,
                    self.env.uid, sorted(self.env.companies.ids),
                ]).encode()).hexdigest()
        try:
            response = requests.post(
                f'{url}/json/2/ab_sales_sync_request/store_totals_for_stock_readers',
                json={'codes': list(by_code)},
                headers={'Authorization': 'bearer ' + token, 'X-Odoo-Database': database},
                timeout=(5, 15), allow_redirects=False, verify=self._tls_verification())
            if response.status_code in (401, 403):
                for report in reports.values():
                    report.update(state='denied', diagnostic='access_denied')
                return reports
            if not response.ok or response.is_redirect:
                diagnostic = 'gateway_unavailable' if response.status_code >= 500 else 'http_unavailable'
                for report in reports.values():
                    report['diagnostic'] = diagnostic
                return reports
            data = response.json()
        except requests.exceptions.SSLError:
            diagnostic = 'tls_failure'
        except requests.exceptions.Timeout:
            diagnostic = 'timeout'
        except requests.RequestException:
            diagnostic = 'request_failed'
        except ValueError:
            diagnostic = 'invalid_data'
        else:
            self._apply_reader_report(data, by_code, reports, selected_code)
            return reports
        for report in reports.values():
            report['diagnostic'] = diagnostic
        return reports

    def _apply_reader_report(self, data, products, reports, selected_code):
        invalid = self.env._('Central returned invalid balance data.')
        if (not isinstance(data, dict) or not isinstance(data.get('at'), str)
                or not isinstance(data.get('stores'), list) or not isinstance(data.get('products'), list)):
            raise UserError(invalid)
        try:
            stamp = fields.Datetime.to_datetime(data['at'])
        except (TypeError, ValueError, OverflowError):
            raise UserError(invalid) from None
        if not stamp or stamp > datetime.utcnow() + timedelta(minutes=5) or stamp < datetime.utcnow() - timedelta(days=7):
            raise UserError(invalid)
        stores = {}
        for location in data['stores']:
            if (not isinstance(location, dict) or type(location.get('id')) is not int or location['id'] <= 0
                    or location['id'] in stores or not isinstance(location.get('code'), str)
                    or not isinstance(location.get('name'), str) or not location['name']):
                raise UserError(invalid)
            stores[location['id']] = dict(id=location['id'], code=location['code'], name=location['name'],
                                          current=bool(selected_code and location['code'] == selected_code), qty=None)
        for report in reports.values():
            report['rows'] = list(stores.values())
        seen = set()
        for row in data['products']:
            if not isinstance(row, dict) or not isinstance(row.get('code'), str):
                raise UserError(invalid)
            code, quantities, unit = row['code'], row.get('quantities'), row.get('unit')
            if (code not in products or code in seen or not isinstance(unit, str)
                    or not isinstance(quantities, list) or len(quantities) != len(stores)
                    or any(qty is not None and (type(qty) not in (int, float) or abs(qty) > 10**12 or not math.isfinite(qty))
                           for qty in quantities)):
                raise UserError(invalid)
            seen.add(code)
            product = products[code]
            if unit != product.uom_id.with_context(lang='en_US').name:
                continue
            reports[product.id].update(
                state='known', total=round(sum(quantities), 8) if None not in quantities else None,
                rows=[dict(store, qty=qty, unit=unit, at=data['at'])
                      for store, qty in zip(stores.values(), quantities)],
            )

    def popup_rows(self, product, store):
        """Keep the older balance wizard compatible with the Reader service."""
        product.ensure_one()
        store.check_access('read')
        report = self.stock_reader_reports(product, store.code)[product.id]
        if report['state'] == 'denied':
            raise AccessError(self.env._('Central balance is unavailable.'))
        if not report['rows'] and report['state'] == 'unavailable':
            raise UserError(self.env._('Central balance is unavailable.'))
        return [dict(store_id=row['id'], store_code=row['code'], store_name=row['name'],
                     balance=row['qty'] if row['qty'] is not None else False,
                     source='central' if row['qty'] is not None else 'unavailable', refreshed_at=row.get('at', False),
                     can_refresh=False, cached_fallback=False,
                     unavailable_reason=False if row['qty'] is not None else self.env._('Central balance is unavailable.'))
                for row in report['rows']]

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
