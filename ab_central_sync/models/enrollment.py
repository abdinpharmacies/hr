"""Standard Odoo user API keys authorize the inventory transport."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class Store(models.Model):
    _inherit = 'ab_store'

    # The native stock integration uses the same column. On inventory-only
    # databases, never guess which company owns a store in a multi-company ERP.
    company_id = fields.Many2one(
        'res.company', index=True,
        default=lambda self: self._default_inventory_company(),
    )

    @api.model
    def _default_inventory_company(self):
        companies = self.env['res.company'].sudo().with_context(active_test=False).search([], limit=2)
        return companies if len(companies) == 1 else False

    def write(self, vals):
        if 'company_id' in vals:
            if not self.env.is_system():
                raise AccessError(_('Only administrators can assign a store company.'))
            self.check_access('write')
            self.lock_for_update(allow_referencing=True)
            changed = self.filtered(lambda s: s.company_id and s.company_id.id != vals['company_id'])
            if changed and self.env['ab_inventory'].sudo().search_count(
                    fields.Domain('store_id', 'in', changed.ids), limit=1):
                raise ValidationError(_('A store with inventory history cannot change its company.'))
        return super().write(vals)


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
