"""Display-only snapshots. These rows are never consulted by checkout."""
import math

import requests
from psycopg2.errors import UniqueViolation

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StoreTotalsSnapshot(models.Model):
    _name = 'ab_sales_store_totals_snapshot'
    _description = 'Store totals snapshot'

    destination = fields.Char(required=True)
    product_id = fields.Many2one('ab_product', required=True, ondelete='restrict')
    report = fields.Json(required=True)
    _unique_scope = models.Constraint('UNIQUE(destination,product_id)', 'Duplicate store totals snapshot.')


class StoreTotalsPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_store_totals(self, product_id, store_id=None):
        store_id = store_id or self.env['ab_sales_header']._get_default_store_id()
        self._get_store_record(store_id)
        self._online_stock_store(store_id)
        product = self.env['ab_product'].browse(int(product_id)).exists()
        product.ensure_one()
        product.check_access('read')
        inventory = self.env['ab_sales_inventory']
        destination = inventory._offline_destination()
        client = inventory._offline_client()
        cache = self.env['ab_sales_store_totals_snapshot'].sudo()
        row = cache.search([('destination', '=', destination), ('product_id', '=', product.id)], limit=1)
        params = self.env['ir.config_parameter'].sudo()
        deny_key = 'ab_sales.totals_denied.' + destination
        def fallback():
            denied = params.get_param(deny_key)
            if row and row.report.get('code') == product.code and (not denied or fields.Datetime.to_string(row.write_date) > denied):
                return dict(row.report, cached=True)
            return {'state': 'unavailable', 'rows': []}

        if not client:
            return {'state': 'unavailable', 'rows': []}
        try:
            data = client.request('store_totals', {'code': product.code})
        except requests.exceptions.SSLError as exc:
            raise ValidationError(_('Invalid central connection response.')) from exc
        except (requests.Timeout, requests.ConnectionError):
            return fallback()
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in (401, 403):
                params.set_param(deny_key, fields.Datetime.to_string(fields.Datetime.now()))
                return {'state': 'denied', 'rows': []}
            if status in (502, 503, 504):
                return fallback()
            raise ValidationError(_('Invalid central connection response.')) from exc
        if (data.get('origin') != client.origin or data.get('serial') != client.replica_serial
                or data.get('code') != product.code or type(data.get('found')) is not bool
                or not data.get('at') or not isinstance(data.get('rows'), list)
                or any(not isinstance(r, dict) or set(r) != {'code', 'name', 'qty'}
                       or type(r['qty']) not in (float, int) or not math.isfinite(r['qty']) for r in data['rows'])):
            raise ValidationError(_('Invalid central connection response.'))
        report = dict(code=product.code, state='known' if data['found'] else 'unknown', rows=data['rows'],
                      unit=data.get('unit'), at=data['at'], product=product.display_name or product.code)
        if row:
            row.write({'report': report})
        else:
            try:
                with self.env.cr.savepoint():
                    cache.create(dict(destination=destination, product_id=product.id, report=report))
            except UniqueViolation:
                pass  # A concurrent viewer already cached this product.
        return report
