from odoo import api, fields, models, _
from odoo.exceptions import AccessError


TRANSFER_ENGINE = object()
RESERVATION_PREFIX = 'stock-reservation/'


def _preserve_transfer_movements(records):
    if records:
        raise AccessError(records.env._('Transfer movement history cannot be deleted.'))


class InventoryHeader(models.Model):
    _inherit = 'ab_inventory_header'

    to_store_id = fields.Many2one('ab_store', readonly=True, ondelete='restrict', index=True)
    stock_move_reason = fields.Char(string='Stock Move Reason', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get('to_store_id') or v.get('model_ref') == 'ab_transfer_header'
               or (v.get('header_ref') or '').startswith(RESERVATION_PREFIX) for v in vals_list):
            self._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        if ('to_store_id' in vals or vals.get('model_ref') == 'ab_transfer_header'
                or (vals.get('header_ref') or '').startswith(RESERVATION_PREFIX)
                or any(r.model_ref == 'ab_transfer_header' or (r.header_ref or '').startswith(RESERVATION_PREFIX)
                       for r in self)):
            self._check_transfer_engine()
        return super().write(vals)

    def _check_transfer_engine(self):
        if not self.env.su or self.env.context.get('_transfer_engine') is not TRANSFER_ENGINE:
            raise AccessError(_('Use the stock transfer actions to change transfer movements.'))

    @api.ondelete(at_uninstall=False)
    def _protect_transfer_header(self):
        if any(r.model_ref == 'ab_transfer_header' or (r.header_ref or '').startswith(RESERVATION_PREFIX)
               for r in self):
            raise AccessError(_('Transfer movement history cannot be deleted.'))


class InventoryMove(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[('ab_transfer_line', 'Stock Transfer Line')],
                                 ondelete={'ab_transfer_line': _preserve_transfer_movements})
    status = fields.Selection(selection_add=[('cancelled', 'Cancelled Transfer')],
                              ondelete={'cancelled': _preserve_transfer_movements})
    _transfer_leg_unique = models.UniqueIndex(
        "(header_id, res_id, store_id) WHERE model_ref = 'ab_transfer_line'"
    )

    @api.model
    def _check_pending_stage_owner(self, store_ids):
        if not store_ids:
            return
        replica = self.env['ab_replica_db'].get_current_from_config()
        if replica.active and set(store_ids).intersection(replica.allowed_sales_store_ids.ids):
            raise AccessError(_('Change pending stock stages at Central.'))

    @api.model_create_multi
    def create(self, vals_list):
        positive = [v for v in vals_list if v.get('store_id') and (v.get('qty') or 0) > 0]
        default_stage = self.default_get(['status']).get('status') if any('status' not in v for v in positive) else False
        self._check_pending_stage_owner({
            v['store_id'] for v in positive if v.get('status', default_stage) in ('pending_main', 'pending_store')
        })
        if any(v.get('model_ref') == 'ab_transfer_line' or v.get('status') == 'cancelled'
               or (v.get('header_ref') or '').startswith(RESERVATION_PREFIX) for v in vals_list):
            self.env['ab_inventory_header']._check_transfer_engine()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('status') in ('pending_main', 'pending_store'):
            positive = self.filtered(lambda move: vals.get('qty', move.qty) > 0)
            self._check_pending_stage_owner({vals.get('store_id', move.store_id.id) for move in positive})
        if (vals.get('model_ref') == 'ab_transfer_line' or vals.get('status') == 'cancelled'
                or (vals.get('header_ref') or '').startswith(RESERVATION_PREFIX)
                or any(r.model_ref == 'ab_transfer_line' or (r.header_ref or '').startswith(RESERVATION_PREFIX)
                       for r in self)):
            self.env['ab_inventory_header']._check_transfer_engine()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_transfer_move(self):
        if any(r.model_ref == 'ab_transfer_line' or (r.header_ref or '').startswith(RESERVATION_PREFIX)
               for r in self):
            raise AccessError(_('Transfer movement history cannot be deleted.'))

    @api.model
    def _transfer_hold_domain(self, stores):
        return (fields.Domain('store_id', 'in', stores.ids)
                & (fields.Domain('model_ref', '=', 'ab_transfer_line')
                   | fields.Domain('header_ref', '=like', RESERVATION_PREFIX + '%'))
                & fields.Domain('status', '=', 'pending_store')
                & fields.Domain('qty', '<', 0))
