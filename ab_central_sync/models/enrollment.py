"""Standard Odoo user API keys authorize the inventory transport."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class InventoryWriter(models.Model):
    _inherit = 'res.users'

    def _check_central_inventory_writer(self):
        self.ensure_one()
        if not self.active or not self.has_group('ab_central_sync.group_inventory_writer'):
            raise AccessError(_('An active Inventory Writer user is required.'))

    def _central_inventory_stores(self, replica):
        """Return sale-enabled replica stores in the writer's companies."""
        self._check_central_inventory_writer()
        replica.ensure_one()
        stores = replica._sync_stores().filtered(
            lambda store: replica.active and store.active and store.allow_sale
            and store.company_id in self.company_ids)
        if not stores:
            raise AccessError(_('The replica has no active sales stores in the API user companies.'))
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
    def _inventory_replica(self, serial):
        replica = self.search([('active', '=', True), ('db_serial', '=', serial)], limit=2)
        if len(replica) != 1:
            raise AccessError(_('The branch replica is missing or ambiguous.'))
        return replica

    def _inventory_api_user_domain(self, user):
        return fields.Domain('central_purchase_user_id', '=', user.id)

    def _standard_key_stores(self, user):
        """Use the central assignment to identify the replica of an ordinary Odoo key."""
        self.ensure_one()
        stores = user._central_inventory_stores(self)
        if user.inventory_store_ids:
            # Existing keys may have deliberately narrower store access than the replica.
            return stores & user.inventory_store_ids
        named = self.search(fields.Domain('active', '=', True) & self._inventory_api_user_domain(user), limit=2)
        if named == self:
            return stores
        if not named:
            sale_store = (fields.Domain('active', '=', True) & fields.Domain('allow_sale', '=', True)
                          & fields.Domain('company_id', 'in', user.company_ids.ids))
            candidates = self.search(fields.Domain('active', '=', True)
                & fields.Domain('allowed_sales_store_ids', 'any', sale_store), limit=2)
            if candidates == self:
                return stores
        return stores.browse()

    @api.model
    def _authenticate_inventory_key(self, supplied, serial):
        if not isinstance(supplied, str) or not supplied.startswith('Bearer '):
            raise AccessError(_('A user API key is required.'))
        key = supplied.removeprefix('Bearer ').strip()
        if not key:
            raise AccessError(_('The user API key is invalid or expired.'))
        replica = self._inventory_replica(serial)
        keys = self.env['res.users.apikeys']
        # Odoo also accepts a global key when checking any narrower scope. Check RPC
        # first so it cannot be mistaken for a key issued specifically for this replica.
        uid = keys._check_credentials(scope='rpc', key=key)
        if uid:
            user = self.env['res.users'].browse(uid)
            stores = replica._standard_key_stores(user)
        else:
            uid = keys._check_credentials(scope=replica._inventory_key_scope(), key=key)
            if not uid:
                raise AccessError(_('The user API key is invalid or expired.'))
            user = self.env['res.users'].browse(uid)
            stores = user._central_inventory_stores(replica)
        if not stores:
            raise AccessError(_('The API user has no inventory access to this branch.'))
        return replica, user, stores

    def _inventory_key_scope(self):
        self.ensure_one()
        return f'ab_central_sync.replica.{self.id}'

    @api.model
    def _inventory_connection(self, user, serial, origin, *, allow_legacy_ledger=False, include_details=True, allow_activating=False, connect_live=None, authorized_stores=None):
        replica = self or self._inventory_replica(serial)
        stores = replica._standard_key_stores(user) if authorized_stores is None else authorized_stores
        if connect_live is not None:
            if (not isinstance(connect_live, dict) or len(connect_live) != 1
                    or any(type(n) is not int or not 0 <= n < 2**31 for n in connect_live.values())):
                raise AccessError(_('Invalid central connection response.'))
            selected = stores.filtered(lambda store: store.code in connect_live and store.allow_sale)
            if len(selected) != 1:
                raise AccessError(_('The API user has no inventory access to this branch.'))
            replica.with_company(selected.company_id)._connect_live_store(user, selected, origin, connect_live[selected.code])
        stores = stores.filtered(lambda s: not s.sudo().live_replica_id or (s.allow_sale and s.sudo().live_replica_id == replica))
        stores = stores.filtered(lambda s: not s.sudo().rollout_id or (
            s.sudo().rollout_id.replica_id == replica))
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
        for store in native.filtered(lambda s: s.sudo().native_ledger_origin and not s.sudo().live_replica_id):
            self.env.cr.execute('''SELECT DISTINCT p.code FROM ab_inventory i JOIN ab_product_source s ON s.id=i.source_id
                JOIN ab_product p ON p.id=s.product_id WHERE i.store_id=%s AND i.native_source_unit_id IS NULL ORDER BY p.code''',
                                (store.id,))
            holds[store.code] = [r[0] for r in self.env.cr.fetchall()]
        default = replica.default_sales_store_id & stores or stores[:1]
        return replica, stores, {'version': 2, 'inventory_protocol': protocol, 'authentication': 'user_api_key',
            'origin': origin, 'replica_serial': replica.db_serial,
            'live_stores': native.filtered(lambda s: s.sudo().live_replica_id).mapped('code'),
            'held_products': holds, 'cutover_serials': {s.code: s.sudo().native_ledger_start_serial for s in native if s.sudo().native_ledger_origin},
            'stores': stores.mapped('code'), 'default_store': default.code}

    def _connect_live_store(self, user, store, origin, floor):
        """Bind a fresh store once. Its existing saved movements are already its stock."""
        self.ensure_one()
        ledger = self.env['ab_store_native_ledger'].search([('store_id', '=', store.id)], limit=1)
        if ledger and ledger.origin != origin:
            raise AccessError(_('Branch identity mismatch'))
        if ledger and (ledger.live_replica_id or not ledger.rollout_id or ledger.rollout_id.state == 'ready'):
            if ledger.live_replica_id and ledger.live_replica_id != self:
                raise AccessError(_('The API user has no inventory access to this branch.'))
            return
        if not ledger and self.env['ab_inventory_process']._supports_native_stock(store.id):
            return
        if self.search([('active', '=', True), ('allowed_sales_store_ids', 'in', store.ids)]) != self:
            raise AccessError(_('The branch replica is missing or ambiguous.'))
        if self.env['ab_store_native_ledger'].search_count([('origin', '=', origin),
                ('live_replica_id', '!=', False), ('live_replica_id', '!=', self.id)], limit=1) or self.env[
                'ab_inventory_rollout'].search_count([('origin', '=', origin), ('replica_id', '!=', self.id)], limit=1):
            raise AccessError(_('This branch identity is already enrolled on another replica.'))
        store.lock_for_update()
        rollout = self.env['ab_inventory_rollout'].search([('store_id', '=', store.id)], limit=1)
        if rollout and (rollout.replica_id != self
                        or (rollout.origin and rollout.origin != origin)):
            raise AccessError(_('The API user has no inventory access to this branch.'))
        self.env['ab_inventory_process']._lock_stores(store.ids)
        if ledger:
            ledger.write({'live_replica_id': self.id, 'rollout_id': False, 'start_serial': max(ledger.start_serial, floor)})
        else:
            self.env['ab_store_native_ledger'].create({
                'store_id': store.id, 'origin': origin, 'start_serial': floor, 'live_replica_id': self.id})
        store.invalidate_recordset(['native_ledger_origin', 'native_ledger_start_serial', 'rollout_id', 'live_replica_id'])
        backend = self.env['ab_sales_backend'].search([('store_id', '=', store.id)], limit=1)
        if backend:
            backend.backend = 'native'
        else:
            self.env['ab_sales_backend'].create({'store_id': store.id, 'backend': 'native'})


class ReplicaAPIKeys(models.Model):
    _inherit = 'res.users.apikeys'

    def _generate(self, scope, name, expiration_date):
        # Use the existing Odoo key dialog. Attach the restriction at issuance so
        # changing a request header or renaming a key cannot change its authority.
        replicas = self.env['ab_replica_db'].sudo()
        replica = replicas.browse()
        prefix = 'ab_central_sync.replica.'
        if isinstance(scope, str) and scope.startswith(prefix):
            record_id = scope[len(prefix):]
            if len(record_id) <= 10 and record_id.isascii() and record_id.isdigit() and 0 < int(record_id) < 2**31:
                replica = replicas.browse(int(record_id)).exists()
            if not replica or scope != replica._inventory_key_scope():
                raise AccessError(_('The branch replica is missing or ambiguous.'))
        elif scope is None and isinstance(name, str) and name.startswith('replica:'):
            serial = name.removeprefix('replica:').strip()
            if not (len(serial) <= 10 and serial.isascii() and serial.isdigit() and 0 < int(serial) < 2**31):
                raise AccessError(_('The branch replica is missing or ambiguous.'))
            replica = replicas._inventory_replica(int(serial))
        if replica:
            user = self.env.user.sudo()
            stores = user._central_inventory_stores(replica)
            if not self.env.user.has_group('base.group_system') and replica._standard_key_stores(user) != stores:
                raise AccessError(_('The API user has no inventory access to this branch.'))
            scope = replica._inventory_key_scope()
        return super()._generate(scope, name, expiration_date)
