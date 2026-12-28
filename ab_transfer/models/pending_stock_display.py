from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


def _number(value):
    return type(value) in (int, float) and isfinite(value)


class PendingStockDisplay(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def _pending_display_prices(self, store, kind, rows):
        """Enrich only lines already authorized by the pending stock workflows."""
        if not rows:
            return rows
        sources = self.env['ab_product_source'].sudo()
        lines_by_row = [row.get('lines', []) if kind != 'reservation' else [row] for row in rows]
        batch_ids = {line.get('batch_id') or line.get('batch') for lines in lines_by_row for line in lines}
        local = {
            source.res_id: source
            for source in sources.search(fields.Domain('res_id', 'in', [batch for batch in batch_ids if batch]))
        }
        codes = {line.get('product_code') or line.get('code') for lines in lines_by_row for line in lines}
        products = self.env['ab_product'].search(fields.Domain('code', 'in', list(codes - {None, False})))
        by_code = {product.code: product for product in products}
        currency = store.company_id.currency_id
        header_model = self.env['ab_inventory_header']
        result = []
        remote_available = True
        for row, lines in zip(rows, lines_by_row):
            missing = [line for line in lines if (line.get('batch_id') or line.get('batch')) not in local]
            remote = self._pending_display_sources(store, kind, row, lines) if missing and remote_available else {}
            if remote is None:
                remote_available = False
                remote = {}
            decorated = []
            for line in lines:
                ref = line.get('batch_id') or line.get('batch')
                code = line.get('product_code') or line.get('code')
                source = local.get(ref)
                batch = remote.get(ref, {})
                if source and code and source.product_id.code != code:
                    source = False
                product = by_code.get(code) if code else (source.product_id if source else False)
                price_per_reference = line.get('reference_price')
                factor = line.get('factor')
                per_piece = line.get('reference_per_piece')
                unit = line.get('unit')
                if batch.get('product_code') == code and _number(batch.get('unit_factor')) and batch['unit_factor'] > 0:
                    factor, per_piece, unit = batch['unit_factor'], batch.get('reference_per_piece'), batch.get('unit')
                    if _number(batch.get('price')):
                        price_per_reference = batch['price'] / factor
                terms = source._stock_batch_revision(store, line.get('batch_revision', 1)) if source else None
                if terms and terms['unit_factor'] > 0:
                    stock_reference = terms.get('stock_reference_per_piece')
                    if stock_reference:
                        factor, per_piece, unit = terms['unit_factor'], stock_reference, terms['unit']
                        price_per_reference = terms['reference_price']
                    else:
                        if not _number(price_per_reference):
                            price_per_reference = terms['reference_price']
                        factor = factor or terms['unit_factor']
                        per_piece = per_piece or terms['reference_per_piece']
                        unit = unit or terms['unit']
                quantity = line.get('quantity')
                if (quantity is None and _number(factor) and factor > 0
                        and _number(per_piece) and per_piece > 0 and _number(line.get('pieces'))):
                    quantity = round(line['pieces'] * per_piece / factor, 8)
                expiry = line.get('expiry') or (fields.Date.to_string(source.exp_date) if source else False)
                prices = header_model._pending_unit_prices(product, price_per_reference, currency)
                category_id = source.uom_category_id.id if source else False
                if terms and terms.get('batch_sales_factor'):
                    category_id = terms['category_id']
                elif not source and batch.get('product_code') == code:
                    category_id = batch.get('uom_category_id')
                if category_id and _number(price_per_reference):
                    units = self.env['ab_product_uom_category'].sudo().browse(category_id).uom_ids
                    units = units.filtered(lambda u: u.active and u.factor > 0).sorted('factor')
                    if units:
                        prices = {key: dict(unit=u.display_name, amount=currency.round(price_per_reference * u.factor))
                                  for key, u in [('large', units[-1]), ('small', units[0])]}
                decorated.append(dict(
                    line, batch_id=ref, product_code=code or (product.code if product else False),
                    expiry=expiry, quantity=quantity, unit=unit,
                    prices=prices,
                    currency_id=currency.id,
                ))
            result.append(dict(row, lines=decorated) if kind != 'reservation' else decorated[0])
        return result

    @api.model
    def _pending_display_sources(self, store, kind, row, lines):
        """Reuse the receipt snapshot APIs instead of opening a general batch lookup."""
        try:
            if kind == 'transfer' and row.get('status') == 'pending' and not row.get('retry'):
                key = row['key']
                snapshot = self._transfer_rpc('transfer_receipt_sources', store, key=key)
            elif kind == 'inventory' and row.get('revision') and not row.get('queued'):
                key = str(row['header_id'])
                snapshot = self._transfer_rpc(
                    'standalone_pending_receipt_snapshot', store, header_id=row['header_id'], revision=row['revision'],
                    **({'registration': True} if row.get('registration') else {}),
                )
                if snapshot.get('state') != 'pending' or snapshot.get('revision') != row['revision']:
                    return {}
            else:
                return {}
        except (AccessError, UserError):
            # A missing price must not hide the pending receipt.
            return None
        if snapshot.get('key') != key or snapshot.get('store') != store.code:
            return {}
        expected = {line.get('batch_id') or line.get('batch') for line in lines}
        return {batch['batch']: batch for batch in snapshot.get('batches', []) if batch.get('batch') in expected}
