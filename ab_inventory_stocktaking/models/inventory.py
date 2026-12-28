from odoo import api, models, _
from odoo.exceptions import AccessError

from .stocktaking import check_engine


class InventoryMovement(models.Model):
    _inherit = 'ab_inventory'

    @api.model_create_multi
    def create(self, values):
        default_ref = self.default_get(['header_ref']).get('header_ref') or ''
        if any((row.get('header_ref', default_ref) or '').startswith('stocktaking/') for row in values):
            check_engine(self)
        return super().create(values)

    def write(self, values):
        if ((values.get('header_ref') or '').startswith('stocktaking/')
                or any((row.header_ref or '').startswith('stocktaking/') for row in self)):
            raise AccessError(_('Posted stocktaking movements cannot be edited or deleted.'))
        return super().write(values)

    def unlink(self):
        if any((row.header_ref or '').startswith('stocktaking/') for row in self):
            raise AccessError(_('Posted stocktaking movements cannot be edited or deleted.'))
        return super().unlink()
