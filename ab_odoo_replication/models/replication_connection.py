from urllib.parse import urlsplit

import requests
from odoo import _
from odoo.exceptions import AccessError, UserError
from odoo.addons.ab_odoo_connect.json2 import JSON2Connection, PREFIX, decrypt_secret


class ReplicationJSON2Connection(JSON2Connection):
    """Read-only source for scheduled downloads, using explicit replication settings."""

    is_gateway = False

    def __init__(self, env):
        if not env.is_system():
            raise AccessError(_('Only system administrators can run direct replication.'))
        params = env['ir.config_parameter'].sudo()
        self.url = params.get_param('ab_odoo_replication.central_url', '').strip().rstrip('/')
        self.database = params.get_param('ab_odoo_replication.central_db', '').strip()
        try:
            url = urlsplit(self.url)
            valid = (url.scheme == 'https' and url.hostname and url.username is None
                     and url.password is None and not url.query and not url.fragment and self.database)
        except ValueError:
            valid = False
        if not valid:
            raise UserError(_('Configure ab_odoo_replication.central_url (HTTPS) and ab_odoo_replication.central_db for replication.'))
        secret = params.get_param('ab_odoo_replication.central_api_key', '')
        if not secret.startswith(PREFIX):
            raise UserError(_('Set ab_odoo_replication.central_api_key and run Encrypt Parameter Value before downloading records.'))
        self.key = decrypt_secret(secret)
        self._version = None

    def execute_kw(self, model_name, method, params, kwargs=None):
        if method not in {'search_read', 'search', 'search_count', 'read', 'fields_get', 'context_get'}:
            raise UserError(_('Only read operations are allowed on the replication connection.'))
        return super().execute_kw(model_name, method, params, kwargs)

    def get_server_version_info(self):
        if self._version is None:
            try:
                response = requests.get(self.url + '/web/version', timeout=(5, 30), allow_redirects=False)
                response.raise_for_status()
                data = response.json()
                self._version = {'server_version': data['version'], 'server_version_info': data['version_info']}
            except (requests.RequestException, ValueError, KeyError, TypeError):
                raise UserError(_('Could not read the remote Odoo server version.')) from None
        return self._version
