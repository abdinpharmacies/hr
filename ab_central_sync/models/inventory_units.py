"""Product UoM metadata for newly posted synchronization inventory allocations."""
import math

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class Allocation(models.Model):
    _inherit = 'ab_sales_stock_allocation'

    # Keep the historical relation for old, immutable allocations only.
    uom_id = fields.Many2one(required=False)
    stock_uom_id = fields.Many2one('ab_product_uom', string='Inventory Product Unit', readonly=True, ondelete='restrict')

    @api.model
    def _stock_unit_values(self, product):
        reference_id = product._stock_reference_unit().id
        return {'uom_id': reference_id, 'stock_uom_id': reference_id}

    @api.model
    def _source_rows(self, store, product):
        product.ensure_one()
        return self._source_rows_by_product(store, product)[product.id]

    def _source_rows_by_product(self, store, products):
        self.env['ab_sales_backend']._check_store(store.id)
        products.check_access('read')
        process = self.env['ab_inventory_process'].with_context(ab_sales_branch_scope=True)
        rows = {product.id: [] for product in products}
        packages = None
        if store.sudo().native_ledger_origin:
            process._check_staged_read(store.id)
            records = self.env['ab_store_native_package'].sudo().search([
                ('store_id', '=', store.id), ('product_id', 'in', products.ids)])
            packages = {record.product_id.id: record for record in records}
            balances = process._store_source_balances(store.id, products.ids, packages=packages)
        else:
            balances = {}
            for product in products:
                balances.update(process.get_source_balances(store.id, product_id=product.id))
        sources = self.env['ab_product_source'].sudo().browse([sid for sid, qty in balances.items() if qty > 0])
        today = fields.Date.context_today(self)
        by_id = {product.id: product for product in products}
        for source in sources:
            if not math.isfinite(source.price) or not math.isfinite(source.unit_cost):
                raise ValidationError(_('The stock source has invalid unit or price values.'))
            if source.exp_date and source.exp_date < today:
                continue
            product = by_id[source.product_id.id]
            unit = process._store_source_unit(store, source, packages) if packages is not None else source.uom_id
            factor = source.basis_unit_factor if packages is not None else float(product._stock_unit_factor(unit))
            rows[product.id].append({'source_id': source.id, 'source_identity': source.source_identity,
                                     'qty': balances[source.id], 'price': source.price / factor,
                                     'cost': source.unit_cost / factor, 'expiry': source.exp_date})
            if store.sudo().rollout_id or store.sudo().live_replica_id:
                rows[product.id][-1].update(box_factor=source.basis_box_factor,
                                             physical_per_box=source.basis_physical_per_box)
        return rows

    def _build_sale_plan(self, sale):
        if sale.store_id.sudo().native_ledger_origin:
            for product in sale.line_ids.product_id.filtered(lambda p: not p.is_service):
                self.env['ab_inventory_process']._store_package(sale.store_id, product)
        return super()._build_sale_plan(sale)


class InventoryProcess(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    @api.model
    def _reference_unit_qty(self, rec, qty, sign):
        allocation = rec.allocation_id if rec._name == 'ab_sales_stock_reversal' else rec
        if allocation._name == 'ab_sales_stock_allocation' and allocation.stock_uom_id:
            if isinstance(sign, bool) or sign not in (-1, 1):
                raise ValidationError(_('Inventory direction must be +1 or -1.'))
            return sign * allocation.sale_line_id.product_id._validate_stock_quantity(qty)
        return super()._reference_unit_qty(rec, qty, sign)


class Reversal(models.Model):
    _inherit = 'ab_sales_stock_reversal'

    uom_id = fields.Many2one(required=False)
