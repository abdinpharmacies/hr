from cryptography.fernet import Fernet, InvalidToken

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import config

from ..allocation import digest
from ..remote_protocol import identity, positive, validate_request, validate_result
from ..remote_transport import call, endpoint, RemoteUnavailable, RemoteRejected


class StocktakingGateway(models.Model):
    _inherit = 'ab_stocktaking_document'

    @api.model
    def _remote_authorize(self, serial, origin):
        if self.env.su or not self.env.user.has_group('ab_inventory_stocktaking.group_stocktaking_gateway'):
            raise AccessError(_('Stocktaking gateway access is required.'))
        return self.env['ab_sales_sync_request']._scope(serial, origin, write=True)

    @api.model
    def configure_remote_branch(self, serial, url, database, key, database_uuid):
        if not self.env.is_system():
            raise AccessError(_('Only Settings administrators can configure remote stocktaking.'))
        try:
            positive(serial)
            identity(database_uuid)
            url = endpoint(url)
            if (not isinstance(database, str) or not database or len(database) > 128
                    or not isinstance(key, str) or not key or len(key) > 4096):
                raise ValueError('Invalid credential')
            encrypted = 'fernet:' + Fernet(str(config.get('decryption_key', '')).encode()).encrypt(key.encode()).decode()
        except (TypeError, ValueError):
            raise ValidationError(_('Configure HTTPS, a database identity and a valid server encryption key.')) from None
        replicas = self.env['ab_replica_db'].sudo().search(
            fields.Domain('active', '=', True) & fields.Domain('db_serial', '=', serial)
            & fields.Domain('receive_branch_sales', '=', True), limit=2)
        if len(replicas) != 1:
            raise ValidationError(_('Select an enrolled Branch destination.'))
        params = self.env['ir.config_parameter'].sudo()
        prefix = f'ab_inventory_stocktaking.remote.{serial}.'
        for name, value in dict(url=url, database=database, key=encrypted, uuid=database_uuid).items():
            params.set_param(prefix + name, value)
        return True

    @api.model
    def _remote_target(self, store_id):
        try:
            positive(store_id)
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking request.')) from None
        selected = self.env['ab_store'].sudo().browse(store_id).exists()
        if len(selected) != 1 or not selected.active or not selected.allow_sale:
            raise AccessError(_('Select an authorized store.'))
        replicas = self.env['ab_replica_db'].sudo().search(
            fields.Domain('active', '=', True) & fields.Domain('receive_branch_sales', '=', True)
            & fields.Domain('allowed_sales_store_ids', 'in', selected.ids), limit=2)
        if len(replicas) != 1:
            raise ValidationError(_('Configure a unique authorized destination for this store.'))
        serial = replicas.db_serial
        params = self.env['ir.config_parameter'].sudo()
        prefix = f'ab_inventory_stocktaking.remote.{serial}.'
        values = {name: params.get_param(prefix + name, '') for name in ('url', 'database', 'key', 'uuid')}
        try:
            endpoint(values['url'])
            identity(values['uuid'])
            if not values['database'] or not values['key'].startswith('fernet:'):
                raise ValueError('Incomplete route')
        except (TypeError, ValueError):
            raise ValidationError(_('Configure a unique authorized destination for this store.')) from None
        return dict(target_serial=serial, company=selected.sales_company_id.id, store_code=selected.code,
                    route=digest([serial, values['url'], values['database'], values['uuid'], selected.id, selected.code, selected.sales_company_id.id])), values

    @api.model
    def remote_route(self, serial, origin, store):
        self._remote_authorize(serial, origin)
        return self._remote_target(store)[0]

    @api.model
    def remote_forward(self, serial, origin, request):
        self._remote_authorize(serial, origin)
        try:
            fingerprint = validate_request(request)
            if request['source_serial'] != serial or request['source_origin'] != origin:
                raise ValueError('Wrong origin')
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking request.')) from None
        route, destination = self._remote_target(request['store'])
        if route != {key: request[key] for key in ('target_serial', 'route', 'company', 'store_code')}:
            raise ValidationError(_('The remote destination changed; verify the original request.'))
        try:
            key = Fernet(str(config.get('decryption_key', '')).encode()).decrypt(
                destination['key'][len('fernet:'):].encode()).decode()
        except (ValueError, InvalidToken):
            raise ValidationError(_('The remote stocktaking connection key cannot be decrypted.')) from None
        try:
            answer = call(destination['url'], destination['database'], key,
                          'ab_stocktaking_remote_operation/execute',
                          dict(request=request, gateway_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                               target_uuid=destination['uuid']))
        except RemoteUnavailable:
            return dict(identity=request['identity'], fingerprint=fingerprint, state='pending')
        except RemoteRejected:
            return dict(identity=request['identity'], fingerprint=fingerprint, state='pending')
        if (not isinstance(answer, dict) or answer.get('identity') != request['identity']
                or answer.get('fingerprint') != fingerprint or answer.get('state') not in ('done', 'rejected')
                or set(answer) != {'identity', 'fingerprint', 'state', 'result'}):
            return dict(identity=request['identity'], fingerprint=fingerprint, state='pending')
        try:
            if answer['state'] == 'done':
                validate_result(request['action'], answer['result'])
            elif answer['result'] is not False:
                raise ValueError('Invalid rejection')
        except (TypeError, ValueError):
            return dict(identity=request['identity'], fingerprint=fingerprint, state='pending')
        return answer
