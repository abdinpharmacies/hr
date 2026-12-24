from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PurchaseProduct(models.Model):
    _inherit = 'ab_product'

    def _check_purchase_allowed(self):
        blocked = self.filtered(lambda product: not product.allow_purchase or not product.product_card_id.allow_purchase)
        if blocked:
            raise ValidationError(_("Purchasing is disabled for %(product)s.", product=blocked[0].display_name))

    def _purchase_stock_unit(self, unit):
        self.ensure_one()
        units = self.uom_category_id.uom_ids.filtered('active')
        if len(unit) != 1 or unit not in units:
            raise ValidationError(_("Select an active unit from the product unit category."))
        box = self.env['ab_product_source']._batch_box_unit(self)
        for basis_unit in unit | box | self.unit_s_id | self.unit_m_id:
            if not isfinite(basis_unit.factor) or basis_unit.factor <= 0:
                raise ValidationError(_(
                    "Set a positive conversion factor for %(unit)s on %(product)s before purchasing.",
                    unit=basis_unit.display_name, product=self.display_name))
        return unit


class PurchaseSource(models.Model):
    _inherit = 'ab_product_source'

    purchase_uom_id = fields.Many2one('ab_product_uom', string='Purchase Unit', ondelete='restrict')
    purchase_unit_name = fields.Char(string='Recorded Unit', compute='_compute_purchase_unit_name')
    purchase_line_ids = fields.One2many('ab_purchase_line', 'source_id', string='Purchase Lines')

    @api.depends('recorded_unit_name', 'uom_id.display_name')
    def _compute_purchase_unit_name(self):
        for source in self:
            source.purchase_unit_name = source.recorded_unit_name or source.uom_id.display_name

    @api.constrains('purchase_uom_id', 'uom_id')
    def _check_purchase_unit(self):
        for source in self:
            if source.purchase_uom_id != source.uom_id:
                raise ValidationError(_("The purchase unit and stock unit represent different quantities."))

    def _has_purchase_stock_basis(self):
        self.ensure_one()
        return all(isfinite(value) and value > 0 for value in (
            self.basis_box_factor, self.basis_unit_factor, self.basis_physical_per_box))

    def _check_purchase_stock_quantity(self, qty):
        self.ensure_one()
        if not self._has_purchase_stock_basis():
            raise ValidationError(_(
                "Purchase source %(source)s has missing or invalid recorded unit conversions. "
                "Select a valid source or ask an administrator to review its original stock record.",
                source=self.id))
        if not isfinite(qty):
            raise ValidationError(_("The purchase quantity must represent whole physical stock units."))
        return self._to_physical(qty)

    def _purchase_document_stock_quantity(self):
        self.ensure_one()
        counts = self._purchase_fraction_stock_counts()
        if len(counts) > 1:
            raise ValidationError(_("This purchase quantity matches more than one stock quantity. "
                                    "Enter the quantity in a smaller unit."))
        if counts:
            return counts.pop() + self._to_physical(self.bonus)

        # The named fraction bands are a purchasing exception only. Keep the
        # existing exact conversion and UoM validation for other quantities.
        rounding = self.uom_id.rounding
        if isfinite(self.qty) and self.qty % 1 and not 0 < rounding < 1:
            raise ValidationError(_("The purchase unit does not allow fractional quantities."))
        return self._check_purchase_stock_quantity(self.qty + self.bonus)

    def _origin_posting_quantity(self, movement):
        if movement.model_ref == 'ab_purchase_line':
            return self._purchase_document_stock_quantity()
        return super()._origin_posting_quantity(movement)

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['purchase_uom_id', 'uom_id'])
        prepared = []
        for vals in vals_list:
            unit = (vals.get('uom_id') or vals.get('purchase_uom_id')
                    or defaults.get('uom_id') or defaults.get('purchase_uom_id'))
            prepared.append(dict(vals, uom_id=unit, purchase_uom_id=vals.get('purchase_uom_id', unit)))
        return super().create(prepared)

    def write(self, vals):
        if {'purchase_uom_id', 'product_id', 'uom_id'} & vals.keys():
            protected = self if 'purchase_uom_id' in vals else self.filtered('purchase_uom_id')
            if protected:
                headers = self.env['ab_purchase_line'].sudo().search([('source_id', 'in', protected.ids)]).header_id
                headers._lock_submission_rows(headers)
                if any(header.status != 'prepending' for header in headers):
                    raise ValidationError(_("The unit of a submitted purchase cannot be changed."))
        if 'uom_id' in vals:
            vals = dict(vals, purchase_uom_id=vals.get('purchase_uom_id', vals['uom_id']))
        elif 'purchase_uom_id' in vals:
            vals = dict(vals, uom_id=vals['purchase_uom_id'])
        return super().write(vals)
