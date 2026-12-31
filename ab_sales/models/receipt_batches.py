"""Import the local definitions of batches in a Central receipt, not their stock."""
from decimal import Decimal
from math import isclose, isfinite

from psycopg2 import errors

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def _positive_id(value):
    return type(value) is int and 0 < value < 2**31


def _number(value):
    return type(value) in (int, float) and abs(value) < 10**13 and isfinite(value)


def _text(value, size=128):
    return isinstance(value, str) and 0 < len(value) <= size and '\x00' not in value and bool(value.strip())


def _same_number(left, right):
    return isclose(left, right, rel_tol=0, abs_tol=1e-8)


class ReceiptBatch(models.Model):
    _inherit = 'ab_product_source'

    @api.model
    def _receipt_batch_invalid(self):
        return ValidationError(self.env._('Invalid Central receipt batch information.'))

    @api.model
    def _receipt_snapshot(self, store, key, lines, snapshot):
        if (not isinstance(snapshot, dict) or snapshot.get('store') != store.code or snapshot.get('key') != key
                or not isinstance(snapshot.get('batches'), list) or not isinstance(lines, list) or not lines):
            raise self._receipt_batch_invalid()
        rows = {}
        for row in snapshot['batches']:
            if (not isinstance(row, dict) or not _positive_id(row.get('batch'))
                    or row['batch'] in rows or not _text(row.get('product_code'))
                    or not _positive_id(row.get('product_id')) or not _positive_id(row.get('uom_id'))
                    or 'expiry' not in row
                    or any(not _number(row.get(name)) for name in (
                        'unit_factor', 'reference_per_piece', 'price', 'purchase_price', 'discount', 'quantity'))
                    or row['unit_factor'] <= 0 or row['reference_per_piece'] <= 0
                    or row['price'] < 0 or row['purchase_price'] < 0 or row['quantity'] < 0
                    or type(row.get('bonus')) is not int or not 0 <= row['bonus'] < 2**31
                    or not isinstance(row.get('taxes'), list)):
                raise self._receipt_batch_invalid()
            if row['expiry'] is not False:
                try:
                    date = fields.Date.to_date(row['expiry'])
                except (TypeError, ValueError):
                    raise self._receipt_batch_invalid() from None
                if not date or fields.Date.to_string(date) != row['expiry']:
                    raise self._receipt_batch_invalid()
            for tax in row['taxes']:
                if (not isinstance(tax, dict) or not _positive_id(tax.get('id'))
                        or not _number(tax.get('percentage')) or 'status' not in tax
                        or tax['status'] not in ('purchase', 'sales', 'all', False)
                        or type(tax.get('apply_on_total')) is not bool):
                    raise self._receipt_batch_invalid()
            rows[row['batch']] = row
        refs = set()
        for line in lines:
            if (not isinstance(line, dict) or not _positive_id(line.get('batch'))
                    or not _positive_id(line.get('pieces')) or not _number(line.get('reference_per_piece'))):
                raise self._receipt_batch_invalid()
            batch = rows.get(line['batch'])
            if (not batch or line.get('product_code') != batch['product_code']
                    or line.get('expiry') != batch['expiry']
                    or not _same_number(line['reference_per_piece'], batch['reference_per_piece'])):
                raise self._receipt_batch_invalid()
            if 'reference_price' in line and (
                    not _number(line['reference_price'])
                    or not _same_number(line['reference_price'], batch['price'] / batch['unit_factor'])):
                raise self._receipt_batch_invalid()
            refs.add(line['batch'])
        if set(rows) != refs:
            raise self._receipt_batch_invalid()
        return rows

    @api.model
    def _receipt_source_values(self, rows):
        product_ids = {row['product_id'] for row in rows.values()}
        unit_ids = {row['uom_id'] for row in rows.values()}
        unit_ids.update(row['uom_sales_id'] for row in rows.values() if _positive_id(row.get('uom_sales_id')))
        tax_ids = {tax['id'] for row in rows.values() for tax in row['taxes']}
        products = self.env['ab_product'].sudo().browse(sorted(product_ids)).exists().filtered('active')
        units = self.env['ab_product_uom'].sudo().browse(sorted(unit_ids)).exists().filtered('active')
        taxes = self.env['ab_taxes'].sudo().browse(sorted(tax_ids)).exists()
        by_product = {product.id: product for product in products}
        by_unit = {unit.id: unit for unit in units}
        by_tax = {tax.id: tax for tax in taxes}

        values = {}
        for ref, row in rows.items():
            product = by_product.get(row['product_id'])
            unit = by_unit.get(row['uom_id'])
            selling_unit = by_unit.get(row.get('uom_sales_id')) if _positive_id(row.get('uom_sales_id')) else None
            category_id = row.get('uom_category_id')
            factor = row.get('uom_sales_factor')
            has_defaults = any(value is not None and value is not False
                               for value in (row.get('uom_sales_id'), category_id, factor))
            valid_unit = (
                bool(selling_unit and _positive_id(category_id) and _number(factor) and factor > 0
                     and selling_unit.category_id.active and selling_unit.category_id.id == category_id
                     and unit and unit.category_id == selling_unit.category_id
                     and _same_number(selling_unit.factor, factor))
                if has_defaults else bool(product and unit and unit in product.uom_ids)
            )
            if not product or not valid_unit or not _same_number(unit.factor, row['unit_factor']):
                raise ValidationError(self.env._(
                    'Synchronize the product and unit of measure for Central batch %(batch)s before receiving.',
                    batch=ref))
            tax_ids = set()
            for tax in row['taxes']:
                match = by_tax.get(tax['id'])
                if (not match or match.id in tax_ids or round(match.percentage, 8) != round(tax['percentage'], 8)
                        or match.status != tax['status'] or match.apply_on_total != tax['apply_on_total']):
                    raise ValidationError(self.env._(
                        'Synchronize the tax definitions for Central batch %(batch)s before receiving.',
                        batch=ref))
                tax_ids.add(match.id)
            values[ref] = dict(
                res_id=ref, product_id=product.id, uom_id=unit.id, exp_date=row['expiry'],
                sales_reference_per_piece=row['reference_per_piece'], price=row['price'],
                purchase_price=row['purchase_price'], extra_discount_percentage=row['discount'],
                qty=row['quantity'], bonus=row['bonus'], taxes_ids=sorted(tax_ids),
            )
            if selling_unit:
                values[ref].update(uom_sales_id=selling_unit.id, uom_category_id=category_id)
        return values

    @api.model
    def _import_receipt_batches(self, store, key, lines, snapshot):
        """Only called after the workflow authorizes receipt of this document."""
        rows = self._receipt_snapshot(store, key, lines, snapshot)
        values = self._receipt_source_values(rows)
        model = self.sudo().with_context(lang='en_US')
        sources = model.search(fields.Domain('res_id', 'in', list(rows)), order='id')
        sources.lock_for_update()
        sources.invalidate_recordset()
        by_ref = {source.res_id: source for source in sources}
        # Any ledger reference protects the source, including reserved stock.
        used = {source.id for source, in self.env['ab_inventory'].sudo()._read_group(
            fields.Domain('source_id', 'in', sources.ids), ['source_id'])} if sources else set()
        pending = []
        updates = []
        defaults = {'uom_sales_id': False, 'uom_category_id': False}
        tolerate_price_difference = store.company_id.currency_id.name == 'EGP'
        for ref, vals in values.items():
            source = by_ref.get(ref)
            if not source:
                pending.append(dict({**defaults, **vals}, taxes_ids=[fields.Command.set(vals['taxes_ids'])]))
                continue
            changes = {}
            for name, value in vals.items():
                current = source[name]
                kind = model._fields[name].type
                if name in ('price', 'purchase_price') and source.id in used and tolerate_price_difference:
                    same = abs(Decimal(str(current)) - Decimal(str(value))) <= Decimal(1)
                elif kind == 'float':
                    same = _same_number(current, value)
                elif kind == 'many2one':
                    same = current.id == value
                elif kind == 'many2many':
                    same = sorted(current.ids) == value
                    value = [fields.Command.set(value)]
                elif kind == 'date':
                    same = fields.Date.to_string(current) == value
                else:
                    same = current == value
                if not same:
                    changes[name] = value
            if changes:
                fill_defaults = (changes.keys() <= defaults.keys() and 'uom_sales_id' in vals
                                 and all(not source[name] or source[name].id == vals[name] for name in defaults))
                if source.id in used and not fill_defaults:
                    raise ValidationError(self.env._(
                        'Central batch %(batch)s differs from stock already used on this Branch. Reconcile the batch before receiving.',
                        batch=ref))
                updates.append((source, changes))
        try:
            with self.env.cr.savepoint():
                for source, changes in updates:
                    source.write(changes)
                if pending:
                    by_ref.update({source.res_id: source for source in model.create(pending)})
        except errors.UniqueViolation as exc:
            if exc.diag.constraint_name != 'ab_product_source_receipt_source_res_id_unique':
                raise
            raise ValidationError(self.env._(
                'Another receipt imported a batch at the same time. Retry the original receipt.')) from None
        return by_ref
