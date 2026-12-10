"""Protect the Branch sync destination and its legacy enrollment fields."""
from odoo import api, fields, models
from odoo.exceptions import AccessError


_LOCAL_STOCK_WRITE = object()
_AUTHORITY_FIELDS = {'sales_stock_epoch', 'sales_stock_destination', 'sales_stock_event_sequence'}


class Store(models.Model):
    _inherit = 'ab_store'

    sales_stock_epoch = fields.Char(readonly=True, copy=False, groups='base.group_system')
    sales_stock_destination = fields.Char(readonly=True, copy=False, groups='base.group_system')
    sales_stock_event_sequence = fields.Integer(readonly=True, copy=False, groups='base.group_system')

    def write(self, vals):
        if _AUTHORITY_FIELDS & vals.keys() and self.env.context.get('_local_stock_write') is not _LOCAL_STOCK_WRITE:
            raise AccessError(self.env._('Only system administrators can manage connections.'))
        return super().write(vals)

    def _get_allowed_replication_override_write_fields(self, policy):
        allowed = super()._get_allowed_replication_override_write_fields(policy)
        if self.env.su and self.env.context.get('_local_stock_write') is _LOCAL_STOCK_WRITE:
            return allowed | _AUTHORITY_FIELDS
        return allowed

    def _write_local_stock_authority(self, vals):
        assert set(vals) <= _AUTHORITY_FIELDS
        return self.sudo().with_context(_local_stock_write=_LOCAL_STOCK_WRITE).write(vals)
