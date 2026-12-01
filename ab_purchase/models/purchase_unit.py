from decimal import Decimal

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PurchaseProduct(models.Model):
    _inherit = 'ab_product'

    def _purchase_stock_unit(self, unit):
        """Resolve the legacy stock adapter by physical quantity, never by record ID."""
        self.ensure_one()
        units = self.uom_category_id.uom_ids.filtered('active')
        boxes = units.filtered(lambda u: u.name == 'BOX')
        if len(unit) != 1 or unit not in units or len(boxes) != 1:
            raise ValidationError(_("Select an active purchase unit from the product's packaging category with one BOX unit."))
        box_factor = Decimal(str(boxes.factor))
        factor = Decimal(str(unit.factor))
        if factor.is_finite() and factor > 0 and box_factor.is_finite():
            for legacy in (self.unit_l_id, self.unit_m_id, self.unit_s_id):
                if legacy and factor * legacy.unit_no == box_factor:
                    return legacy
        raise ValidationError(_("The selected purchase unit has no exact stock equivalent for %s.") % self.display_name)

    def _purchase_unit_from_stock(self, legacy):
        self.ensure_one()
        units = self.uom_category_id.uom_ids.filtered('active')
        boxes = units.filtered(lambda u: u.name == 'BOX')
        if not legacy or len(boxes) != 1:
            return self.env['ab_product_uom']
        if legacy.unit_no == 1:
            return boxes
        matches = units.filtered(lambda u: Decimal(str(u.factor)) * legacy.unit_no == Decimal(str(boxes.factor)))
        if len(matches) > 1:
            matches = matches.filtered(lambda u: u.name.casefold() == legacy.type_id.name.casefold())
        return matches if len(matches) == 1 else self.env['ab_product_uom']


class PurchaseSource(models.Model):
    _inherit = 'ab_product_source'

    purchase_uom_id = fields.Many2one('ab_product_uom', string='Purchase Unit', ondelete='restrict')
    purchase_unit_name = fields.Char(string='Recorded Unit', compute='_compute_purchase_unit_name')

    @api.depends('purchase_uom_id.name', 'uom_id.display_name')
    def _compute_purchase_unit_name(self):
        for source in self:
            source.purchase_unit_name = (source.purchase_uom_id or source.uom_id).display_name

    @api.constrains('purchase_uom_id', 'uom_id', 'product_id')
    def _check_purchase_unit(self):
        for source in self.filtered('purchase_uom_id'):
            expected = source.product_id._purchase_stock_unit(source.purchase_uom_id)
            if source.uom_id not in source.product_id.uom_ids or expected.unit_no != source.uom_id.unit_no:
                raise ValidationError(_("The purchase unit and stock unit represent different quantities."))

    def _check_purchase_stock_quantity(self, qty):
        self.ensure_one()
        if self.purchase_uom_id:
            self._check_purchase_unit()
            physical = Decimal(str(qty)) * self.product_id.unit_s_id.unit_no / self.uom_id.unit_no
            if not physical.is_finite() or abs(physical - physical.to_integral_value()) > Decimal('0.00000001'):
                raise ValidationError(_("The purchase quantity must represent whole physical stock units."))

    def write(self, vals):
        if {'purchase_uom_id', 'product_id', 'uom_id'} & vals.keys():
            protected = self if 'purchase_uom_id' in vals else self.filtered('purchase_uom_id')
            if protected:
                headers = self.env['ab_purchase_line'].sudo().search([('source_id', 'in', protected.ids)]).header_id
                headers._lock_submission_rows(headers)
                if any(header.status != 'prepending' for header in headers):
                    raise ValidationError(_("The unit of a submitted purchase cannot be changed."))
        return super().write(vals)
