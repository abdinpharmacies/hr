import requests
from cryptography.fernet import Fernet, InvalidToken
from odoo import _
from odoo.exceptions import UserError
from odoo.tools import config

PREFIX = 'fernet:'


def decrypt_secret(value):
    if not value:
        return ''
    if not value.startswith(PREFIX):
        raise UserError(_('Encrypt the API key before connecting.'))
    try:
        return Fernet(str(config.get('decryption_key', '')).encode()).decrypt(value[len(PREFIX):].encode()).decode()
    except (ValueError, InvalidToken):
        raise UserError(_('The connection key cannot be decrypted.')) from None


def encrypt_secret(value):
    if not value:
        return value
    if value.startswith(PREFIX):
        decrypt_secret(value)
        return value
    try:
        return PREFIX + Fernet(str(config.get('decryption_key', '')).encode()).encrypt(value.encode()).decode()
    except ValueError:
        raise UserError(_('Configure a valid encryption key in the server configuration.')) from None


def connection_parameters(env):
    params = env['ir.config_parameter'].sudo()
    return {
        'url': params.get_param('ab_central_branch_connection.url', '').rstrip('/'),
        'database': params.get_param('ab_central_branch_connection.database', ''),
        'key': params.get_param('ab_central_branch_connection.api_key', ''),
        'origin': params.get_param('database.uuid'),
    }


class Json2Client:
    def __init__(self, url, database, key, origin=None):
        self.url = url.rstrip('/')
        self.database = database
        self.key = key
        self.origin = origin

    @property
    def replica_serial(self):
        try:
            serial = int(config.get('db_serial', 0) or 0)
        except (TypeError, ValueError):
            raise UserError(_('Configure a positive branch serial number.')) from None
        if serial <= 0:
            raise UserError(_('Configure a positive branch serial number.'))
        return serial

    def request(self, action, payload):
        response = requests.post(self.url + '/ab_central_sync/v4/models/' + action,
            headers={'Authorization': 'Bearer ' + self.key, 'X-Odoo-Database': self.database,
                     'X-Branch-Replica': str(self.replica_serial)},
            json=dict(payload, origin=self.origin),
            timeout=(5, 30), allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or (result.get('error_code') and result.get('state') not in ('rejected', 'dependency_pending')):
            raise UserError(_('Central rejected the synchronization request.'))
        return result


class JSON2Connection:
    def __init__(self, env):
        self.env = env
        params = env['ir.config_parameter'].sudo()
        shared = connection_parameters(env)
        self.url = shared['url']
        self.database = shared['database']
        self.origin = shared['origin']
        self.is_gateway = params.get_param('server_gateway', 'False') == 'True'
        self.key = decrypt_secret(shared['key'])
        if not self.key:
            raise UserError(_('Configure the JSON-2 API key before replication.'))
        self.client = Json2Client(self.url, self.database, self.key, self.origin)
        self._policies = None

    def get_policies(self):
        if self._policies is None:
            self._policies = self.client.request('connection', {})['policies']
        return self._policies

    def check_connection(self):
        if self.is_gateway:
            self.get_policies()
        else:
            self.execute_kw('res.users', 'context_get', [])
        return True

    def get_connection(self):
        return self, None, self.database, self.key

    def get_server_version_info(self):
        from odoo import release
        return {'server_version_info': list(release.version_info), 'server_version': release.version}

    def execute_kw(self, model_name, method, params, kwargs=None):
        values = dict(kwargs or {})
        if self.is_gateway:
            values.pop('context', None)
            return self.client.request('rpc', {'model': model_name, 'method': method,
                'args': params, 'kwargs': values})['result']
        signatures = {'search_read': ['domain'], 'search': ['domain'], 'search_count': ['domain'],
            'read': ['ids', 'fields'], 'fields_get': ['allfields', 'attributes'], 'create': ['vals_list'],
            'write': ['ids', 'vals'], 'unlink': ['ids'], 'context_get': []}
        names = signatures.get(method)
        if names is None or len(params) > len(names):
            raise UserError(_('This method is unavailable through the JSON-2 connector.'))
        values.update(zip(names, params))
        response = requests.post(self.url + '/json/2/' + model_name + '/' + method,
            headers={'Authorization': 'Bearer ' + self.key, 'X-Odoo-Database': self.database},
            json=values, timeout=(5, 30), allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        if method == 'create' and params and isinstance(params[0], dict) and isinstance(result, list) and len(result) == 1:
            return result[0]
        return result
