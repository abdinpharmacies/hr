"""Display-only snapshots. These rows are never consulted by checkout."""
import requests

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
        try:
            data = inventory._sales_stock_rpc('store_totals', codes=[product.code])
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            status = exc.response.status_code if exc.response is not None else None
            return {'state': 'denied' if status in (401, 403) else 'unavailable', 'rows': []}
        rows = data.get('rows')
        found = data.get('found')
        if not isinstance(rows, list) or not isinstance(found, list) or not data.get('at'):
            raise ValidationError(_('Invalid central connection response.'))
        return dict(state='known' if product.code in found else 'unknown',
                    unit=rows[0]['unit'] if rows else product.uom_id.name,
                    rows=[{k: row[k] for k in ('code', 'name', 'qty')} for row in rows],
                    at=data['at'], product=product.display_name)
