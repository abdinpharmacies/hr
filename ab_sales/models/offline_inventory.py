"""Store totals with private batch evidence for locally assigned stores only."""
from hashlib import sha256
import json
import subprocess
from urllib.parse import urlsplit

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import config
from odoo.addons.ab_odoo_connect.json2 import Json2Client, connection_parameters, decrypt_secret

from ..sales_hardware import read_sales_disk_serial


class OfflineInventory(models.Model):
    _inherit = 'ab_sales_inventory'

    inventory_batches_json = fields.Json(readonly=True, copy=False, groups='base.group_system')
    catalog_destination = fields.Char(compute='_compute_catalog_destination', store=True, index=True, groups='base.group_system')
    _snapshot_store_product = models.UniqueIndex(
        '(store_id, product_id) WHERE inventory_batches_json IS NOT NULL AND product_id IS NOT NULL')

    @api.depends('inventory_batches_json')
    def _compute_catalog_destination(self):
        for row in self:
            row.catalog_destination = (row.inventory_batches_json or {}).get('destination')

    def _offline_replica(self):
        return self.env['ab_replica_db'].get_current_from_config()

    def _offline_enabled(self):
        return int(config.get('db_serial', 0) or 0) > 0

    def _sales_transport_origin(self, settings):
        if str(config.get('ab_sales_hdd_identity', '')).strip().lower() not in ('true', '1', 'yes'):
            return settings['origin']
        try:
            serial = read_sales_disk_serial()
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
            raise UserError(_('A stable disk serial is required for the Central sales connection.')) from None
        # Never trust the copied value in a restored database. It is a display
        # cache only; discovery is local to a fresh Odoo process.
        if not self.env.cr.readonly:
            params = self.env['ir.config_parameter'].sudo()
            if params.get_param('server_hdd_serial') != serial:
                params.set_param('server_hdd_serial', serial)
        return 'hdd:' + serial

    def _sales_journal_origin(self):
        origin = self._sales_transport_origin(connection_parameters(self.env))
        if origin and origin.startswith('hdd:'):
            return f'{self._offline_replica().db_serial}-{origin}'
        return origin

    def _offline_client(self):
        cfg = connection_parameters(self.env)
        if not all(cfg[k] for k in ('url', 'database', 'key')):
            return None
        url = urlsplit(cfg['url'])
        if url.scheme not in ('https', 'http') or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValidationError(_('Configure a valid Central URL.'))
        return Json2Client(cfg['url'], cfg['database'], decrypt_secret(cfg['key']), self._sales_transport_origin(cfg))

    def _offline_destination(self):
        cfg = connection_parameters(self.env)
        identity = self._sales_transport_origin(cfg)
        return sha256(json.dumps([identity, cfg['url'], cfg['database'], self._offline_replica().db_serial]).encode()).hexdigest()

class ReplicaScope(models.Model):
    _inherit = 'ab_replica_db'

    def action_sync_sales_reports(self):
        self.ensure_one()
        if self != self.env['ab_sales_inventory']._offline_replica():
            raise AccessError(_('This store is unavailable for native sales.'))
        return self.env['ab_sales_header'].action_sync_offline_sales()

    def write(self, values):
        affected = bool({'allowed_sales_store_ids', 'active', 'db_serial'} & values.keys())
        current = self.env['ab_sales_inventory']._offline_replica()
        previous = current.allowed_sales_store_ids if affected and current and current in self else self.env['ab_store']
        result = super().write(values)
        if previous:
            current = self.env['ab_sales_inventory']._offline_replica()
            removed = previous - (current.allowed_sales_store_ids if current.active else self.env['ab_store'])
            if removed:
                self.env['ab_sales_inventory'].sudo().search([('store_id', 'in', removed.ids)]).write({'inventory_batches_json': {}})
        return result
