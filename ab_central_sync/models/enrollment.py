"""Standard Odoo user API keys authorize the inventory transport."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


# Only the server-side stock route can opt into replica-only authorization.
_STOCK_LOOKUP = object()


class InventoryWriter(models.Model):
    _inherit = 'res.users'

    def _check_central_inventory_writer(self):
        self.ensure_one()
        if not self.active or not self.has_group('ab_central_sync.group_inventory_writer'):
            raise AccessError(_('An active Inventory Writer user is required.'))

    def _central_inventory_stores(self, replica):
        """Return sale-enabled stores explicitly assigned to this replica and writer."""
        self._check_central_inventory_writer()
        replica.ensure_one()
        stores = replica._sync_stores().filtered(
            lambda store: replica.active and store.active and store.allow_sale)
        if self.env.context.get('_stock_lookup') is not _STOCK_LOOKUP and self.inventory_store_ids:
            stores &= self.inventory_store_ids
        if not stores:
            raise AccessError(_('The API user has no inventory access to this branch.'))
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
        if self.env.context.get('_stock_lookup') is _STOCK_LOOKUP:
            return stores
        if user.inventory_store_ids:
            return stores
        named = self.search(fields.Domain('active', '=', True) & self._inventory_api_user_domain(user), limit=2)
        if named == self:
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
