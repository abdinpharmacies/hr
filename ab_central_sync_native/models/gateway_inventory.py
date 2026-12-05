from odoo import api, models


class GatewayInventoryCredential(models.Model):
    _inherit = 'ab_replica_db'

    @api.model
    def _inventory_connection(self, user, serial, origin, *args, **kwargs):
        replica, stores, info = super()._inventory_connection(user, serial, origin, *args, **kwargs)
        installation = self.env['ab_central_sync_binding']._for_branch(user, replica, origin)
        stores &= installation._stores()
        default = replica.default_sales_store_id & stores or stores[:1]
        codes = stores.mapped('code')
        info = dict(info, stores=codes, default_store=default.code,
                    held_products={code: value for code, value in info.get('held_products', {}).items() if code in codes},
                    cutover_serials={code: value for code, value in info.get('cutover_serials', {}).items() if code in codes})
        return replica, stores, info


class GatewayBinding(models.Model):
    _inherit = 'ab_central_sync_binding'

    def _connection_stores(self, replica, user, origin, stores):
        _, stores, _ = replica._inventory_connection(
            user, replica.db_serial, origin, allow_legacy_ledger=True, authorized_stores=stores)
        return stores

    def _filter_origin_stores(self, stores):
        return super()._filter_origin_stores(stores).filtered(
            lambda store: not store.sudo().native_ledger_origin or store.sudo().native_ledger_origin == self.origin)
