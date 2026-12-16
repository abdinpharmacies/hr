"""Central records one authorized writer and generation per enrolled store."""
from datetime import timedelta
from hashlib import sha256
import json
from uuid import uuid4

from odoo import api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload

from .receiver import _invalid


class Store(models.Model):
    _inherit = 'ab_store'

    sales_stock_owner_id = fields.Many2one('ab_replica_db', readonly=True, copy=False,
                                           groups='base.group_system', ondelete='restrict')
    sales_mirror_epoch = fields.Char(readonly=True, copy=False, groups='base.group_system')
    sales_mirror_sequence = fields.Integer(readonly=True, copy=False, groups='base.group_system')

    def write(self, vals):
        if not self.env.su and {'sales_stock_owner_id', 'sales_mirror_epoch', 'sales_mirror_sequence'} & vals.keys():
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        return super().write(vals)


class LocalStockReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _check_exclusive_stock_replica(self, store, replica):
        enrolled = self.env['ab_replica_db'].sudo().search(
            fields.Domain('active', '=', True) & fields.Domain('receive_branch_sales', '=', True)
            & fields.Domain('allowed_sales_store_ids', 'in', store.ids))
        if enrolled != replica.sudo():
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))

    @api.model
    def _grant_local_stock_owner(self, store, replica):
        """Administrative cutover, not a public RPC or a normal store edit."""
        store.ensure_one()
        replica.ensure_one()
        if (not self.env.is_system() or store.sales_company_id not in self.env.companies
                or not store.active or not store.allow_sale or not replica.active or not replica.sales_origin
                or not replica.receive_branch_sales or store not in replica.allowed_sales_store_ids):
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        store = store.sudo()
        store.lock_for_update()
        self._check_exclusive_stock_replica(store, replica)
        if store.sales_stock_owner_id and store.sales_stock_owner_id != replica:
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        store.sales_stock_owner_id = replica

    @api.model
    def activate_local_sales_stock(self, serial, origin, store, baseline):
        replica, stores = self._scope(serial, origin, write=True)
        selected = stores.filtered(lambda record: record.code == store).sudo()
        if len(selected) != 1 or selected.sales_stock_owner_id != replica:
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        if not isinstance(baseline, str) or len(baseline) != 64:
            raise _invalid()
        selected.lock_for_update()
        selected.sales_stock_revision += 1
        self._check_exclusive_stock_replica(selected, replica)
        moves = self.env['ab_inventory'].sudo()
        at_store = fields.Domain('store_id', '=', selected.id)
        if selected.sales_mirror_sequence or moves.search_count(
                at_store & fields.Domain('status', '=', 'pending_store'), limit=1):
            return {'store': store, 'state': 'busy'}
        grouped = moves._read_group(at_store & fields.Domain('status', '=', 'saved'), ['source_id'], ['qty:sum'])
        if any(not source for source, qty in grouped if qty):
            return {'store': store, 'state': 'mismatch'}
        digest = sha256(json.dumps(sorted((source.id, stock_piece_payload(qty)) for source, qty in grouped if qty)).encode()).hexdigest()
        if baseline != digest:
            return {'store': store, 'state': 'mismatch'}
        if not selected.sales_mirror_epoch:
            selected.sales_mirror_epoch = str(uuid4())
        return {'store': store, 'state': 'active', 'epoch': selected.sales_mirror_epoch}

    @api.model
    def _validate_local_stock_event(self, store, replica, event):
        store = store.sudo()
        if 'stock_epoch' not in event:
            if store.sales_mirror_epoch:
                raise AccessError(self.env._('Branch sales stock access is unavailable.'))
            return
        if (store.sales_stock_owner_id != replica or not store.sales_mirror_epoch
                or event['stock_epoch'] != store.sales_mirror_epoch):
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        seq = event['stock_sequence']
        if type(seq) is not int or seq != store.sales_mirror_sequence + 1:
            raise _invalid()
        try:
            at = fields.Datetime.to_datetime(event['occurred_at'])
            stock_date = fields.Date.to_date(event['stock_date'])
            if (not at or not stock_date or abs((stock_date - at.date()).days) > 1
                    or at > fields.Datetime.now() + timedelta(minutes=5)):
                raise _invalid()
        except (TypeError, ValueError):
            raise _invalid() from None
