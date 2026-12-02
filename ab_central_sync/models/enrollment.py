"""Standard Odoo user API keys authorize the inventory transport."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class InventoryWriter(models.Model):
    _inherit = 'res.users'

    def _central_inventory_stores(self):
        self.ensure_one()
        if not self.active or not self.has_group('ab_central_sync.group_inventory_writer'):
            raise AccessError(_('An active Inventory Writer user is required.'))
        # API keys never inherit an administrator's unrestricted branch bypass.
        stores = self.inventory_store_ids.filtered(
            lambda store: store.active and store.company_id in self.company_ids)
        if not stores:
            raise AccessError(_('Assign inventory stores to the Inventory Writer user.'))
        return stores


class Replica(models.Model):
    _inherit = 'ab_replica_db'

    central_purchase_user_id = fields.Many2one('res.users', string='Purchase receipt API user',
                                               groups='base.group_system', copy=False)
    central_last_seen = fields.Datetime(readonly=True, copy=False)
    central_backlog = fields.Integer(readonly=True, copy=False)
    central_error = fields.Char(readonly=True, copy=False)

    def _sync_stores(self):
        self.ensure_one()
        return self.allowed_sales_store_ids

    @api.model
    def _authenticate_inventory_key(self, supplied):
        if not isinstance(supplied, str) or not supplied.startswith('Bearer '):
            raise AccessError(_('A user API key is required.'))
        key = supplied.removeprefix('Bearer ').strip()
        uid = self.env['res.users.apikeys']._check_credentials(scope='rpc', key=key) if key else False
        if not uid:
            raise AccessError(_('The user API key is invalid or expired.'))
        user = self.env['res.users'].browse(uid)
        user._central_inventory_stores()
        return user

    @api.model
    def _inventory_connection(self, user, serial, origin, *, allow_legacy_ledger=False, include_details=True, allow_activating=False):
        replica = self.search(fields.Domain('db_serial', '=', serial) & fields.Domain('active', '=', True), limit=2)
        if len(replica) != 1:
            raise AccessError(_('The branch replica is missing or ambiguous.'))
        stores = replica._sync_stores() & user._central_inventory_stores()
        stores = stores.filtered(lambda s: not s.sudo().rollout_id or (
            s.sudo().rollout_id.replica_id == replica and s.sudo().rollout_id.writer_id == user))
        if not stores or any(not store.code for store in stores):
            raise AccessError(_('The API user has no inventory access to this branch.'))
        stock = self.env['ab_inventory_process']
        native = stores.filtered(lambda item: (allow_activating or not item.sudo().rollout_id or item.sudo().rollout_id.state == 'ready')
                                 and stock._supports_native_stock(item.id)
                                 and (not item.sudo().native_ledger_origin or item.sudo().native_ledger_origin == origin))
        if native:
            stores = native
        elif not allow_legacy_ledger:
            raise AccessError(_('This replica has no active native ledger for its origin.'))
        if not include_details:
            return replica, stores, {}
        protocol = 3 if native else 0
        holds = {}
        for store in native.filtered(lambda s: s.sudo().native_ledger_origin):
            self.env.cr.execute('''SELECT DISTINCT p.code FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
                JOIN ab_product p ON p.id=s.product_id WHERE i.store_id=%s AND i.native_source_unit_id IS NULL ORDER BY p.code''',
                                (store.id,))
            holds[store.code] = [r[0] for r in self.env.cr.fetchall()]
        default = replica.default_sales_store_id & stores or stores[:1]
        return replica, stores, {'version': 2, 'inventory_protocol': protocol, 'authentication': 'user_api_key',
            'origin': origin, 'replica_serial': replica.db_serial,
            'held_products': holds, 'cutover_serials': {s.code: s.sudo().native_ledger_start_serial for s in native if s.sudo().native_ledger_origin},
            'stores': stores.mapped('code'), 'default_store': default.code}
