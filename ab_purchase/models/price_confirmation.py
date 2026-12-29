import hashlib
import json
from math import isfinite

from odoo import fields, models
from odoo.tools.float_utils import float_round


class PurchaseHeader(models.Model):
    _inherit = 'ab_purchase_header'

    def preview_card_prices(self):
        self.ensure_one()
        self.check_access('read')
        self.check_access('write')
        rows = []
        conflicts = []
        state = []
        for product, lines in self.line_ids.grouped('product_id').items():
            product.check_access('read')
            candidates = set()
            box = self.env['ab_product_source']._batch_box_unit(product)
            valid = bool(product.uom_id and isfinite(product.uom_id.factor) and product.uom_id.factor > 0)
            for line in lines.sorted('id'):
                state.append([line.id, line.source_id.id, product.id, line.price,
                              line.basis_box_factor, line.basis_unit_factor,
                              product.uom_id.id, product.uom_id.factor, box.factor,
                              product.default_price])
                factors = (line.basis_box_factor, line.basis_unit_factor, box.factor)
                if not all(isfinite(value) and value > 0 for value in factors) or not isfinite(line.price):
                    valid = False
                    continue
                price = line.price * line.basis_box_factor / line.basis_unit_factor
                price *= product.uom_id.factor / box.factor
                if not isfinite(price) or price < 0:
                    valid = False
                    continue
                candidates.add(float_round(price, precision_digits=2))
            if not valid or len(candidates) != 1:
                conflicts.append(product.display_name)
                continue
            price = candidates.pop()
            if price > float_round(product.default_price, precision_digits=2):
                rows.append({'product_id': product.id, 'name': product.display_name,
                             'unit': product.uom_id.display_name,
                             'old_price': product.default_price, 'new_price': price})
        payload = json.dumps([self.id, sorted(state)], sort_keys=True)
        return {'snapshot': hashlib.sha256(payload.encode()).hexdigest(),
                'rows': rows, 'conflicts': conflicts}

    def apply_card_prices(self, snapshot, product_ids=()):
        self.ensure_one()
        self.check_access('write')
        selected = set(product_ids)
        if not selected:
            return {'stale': False}
        self._lock_submission_rows(self)
        lines = self.line_ids
        products = lines.product_id
        self._lock_submission_rows(lines)
        self._lock_submission_rows(lines.source_id)
        self._lock_submission_rows(products)
        self._lock_submission_rows(products.uom_category_id.uom_ids)
        self.invalidate_recordset()
        lines.invalidate_recordset()
        lines.source_id.invalidate_recordset()
        products.invalidate_recordset()
        products.uom_category_id.uom_ids.invalidate_recordset()
        preview = self.preview_card_prices()
        if preview['snapshot'] != snapshot:
            return {'stale': True}
        rows = [row for row in preview['rows'] if row['product_id'] in selected]
        changed = self.env['ab_product'].browse([row['product_id'] for row in rows])
        if not changed.has_access('write') and self.env.user.has_group('ab_purchase.group_ab_purchase_data_entry'):
            # Only the invoice's selected, revalidated price increases may use elevated access.
            changed = changed.sudo()
        changed.check_access('write')
        for product, row in zip(changed, rows):
            product.write({'default_price': row['new_price']})
        if rows:
            # Only the locked, revalidated selection is logged, under the original caller.
            changed_at = fields.Datetime.now()
            self.env['ab_product_price_updates'].sudo().create([{
                'invoice_id': self.id,
                'invoice_number': self.doc_code,
                'invoice_status': self.status,
                'product_id': row['product_id'],
                'product_name': row['name'],
                'unit': row['unit'],
                'old_price': row['old_price'],
                'new_price': row['new_price'],
                'changed_by_id': self.env.uid,
                'changed_at': changed_at,
            } for row in rows])
        return {'stale': False}
