from datetime import timedelta
import json
import time
from urllib.parse import urlsplit

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class Channel(models.Model):
    _inherit = 'ab_crm_channel'

    _single_service = models.UniqueIndex("(provider) WHERE active AND provider IN ('telegram', 'whatsapp', 'website')",
                                         'A channel already exists for this provider.')
    messaging_account_ids = fields.One2many('ab_crm_messaging_account', 'channel_id', string='Messaging Accounts')

    service_url = fields.Char(string='Service URL', groups='base.group_system', copy=False)
    service_connection_key = fields.Char(string='Connection Key', groups='base.group_system', copy=False)

    @api.constrains('service_url', 'provider')
    def _check_service_url(self):
        for account in self:
            if not account.service_url:
                continue
            try:
                url = urlsplit(account.service_url)
                if account.provider == 'telegram' and (url.scheme != 'http' or url.hostname not in ('127.0.0.1', '::1') or not url.port):
                    raise ValueError()
                valid = (url.hostname and not url.username and not url.password
                         and not url.query and not url.fragment and url.path in ('', '/')
                         and (url.scheme == 'https' or url.scheme == 'http' and url.hostname in ('127.0.0.1', '::1'))
                         and (url.port is None or 1 <= url.port <= 65535))
            except ValueError:
                valid = False
            if not valid:
                raise ValidationError(_('Use an HTTPS service URL, or HTTP on the same server loopback address.'))

    def write(self, values):
        result = super().write(values)
        if {'service_url', 'service_connection_key'} & values.keys():
            accounts = self.sudo().with_context(active_test=False).messaging_account_ids
            accounts.write({'service_connection_state': 'untested', 'service_checked_at': False})
        return result


class Account(models.Model):
    _inherit = 'ab_crm_messaging_account'

    service_url = fields.Char(related='channel_id.service_url', groups='base.group_system')
    service_connection_key = fields.Char(related='channel_id.service_connection_key', groups='base.group_system')

    service_connection_state = fields.Selection([
        ('untested', 'Not Tested'), ('ready', 'Connected'), ('failed', 'Connection Failed')],
        string='Connection Status', default='untested', readonly=True, copy=False, groups='base.group_system')
    service_checked_at = fields.Datetime(string='Last Connection Test', readonly=True, copy=False, groups='base.group_system')

    def _check_service_url(self):
        self.channel_id._check_service_url()

    def _connection_admin(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only administrators can configure service connections.'))
        self._authorize('write')
        self._check_mapping()

    def action_test_connection(self):
        self._connection_admin()
        self._check_service_url()
        if not self.service_url or not self.service_connection_key:
            raise ValidationError(_('Enter the service URL and connection key first.'))
        ready = False
        try:
            deadline = time.monotonic() + 5
            with requests.Session() as client:
                client.trust_env = False
                with client.get(self.service_url.rstrip('/') + '/diagnostics',
                                headers={'Authorization': 'Bearer ' + self.service_connection_key},
                                timeout=5, allow_redirects=False, stream=True) as response:
                    if response.status_code != 200:
                        raise ValueError()
                    body = bytearray()
                    for chunk in response.iter_content(1):
                        body.extend(chunk)
                        if len(body) > 65536 or time.monotonic() > deadline:
                            raise ValueError()
                    result = json.loads(body)
            expected = {'telegram': 'fastelegram', 'whatsapp': 'fastwhatsapp', 'website': 'fastecommerce'}[self.provider]
            identity = result.get('accounts', {}).get(self.code)
            loops = result.get('loops', {})
            ready = (result.get('service') == expected
                     and identity == {'provider': self.provider, 'provider_account': self.provider_account}
                     and bool(loops) and all(item.get('healthy') is True for item in loops.values()))
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            ready = False
        self.write({'service_connection_state': 'ready' if ready else 'failed',
                    'service_checked_at': fields.Datetime.now()})
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Service Connection'),
            'message': _('Connection verified. Reception and sending remain separately controlled.') if ready
                       else _('Connection failed. Check the URL, key, account mapping and service status.'),
            'type': 'success' if ready else 'warning', 'sticky': not ready}}

    def action_service_key(self):
        self._connection_admin()
        wizard = self.env['ab_crm_service_key_setup'].create({'account_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Service-to-Odoo Key'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new'}


class ServiceKeySetup(models.TransientModel):
    _name = 'ab_crm_service_key_setup'
    _description = 'Service-to-Odoo Key Setup'
    _transient_max_hours = .25

    account_id = fields.Many2one('ab_crm_messaging_account', required=True, readonly=True)
    service_user_id = fields.Many2one(related='account_id.service_user_id', readonly=True)


    expires_at = fields.Datetime(string='Expires At', required=True,
                                 default=lambda self: fields.Datetime.now() + timedelta(days=90))
    generated_key = fields.Char(string='New Service Key', readonly=True, copy=False, groups='base.group_system')

    def action_generate(self):
        self.ensure_one()
        self.check_access('write')
        self.account_id._connection_admin()
        if self.generated_key:
            raise ValidationError(_('This key has already been generated. Close this window after copying it.'))
        now = fields.Datetime.now()
        if not now < self.expires_at <= now + timedelta(days=365):
            raise ValidationError(_('Choose an expiration within the next 365 days.'))
        key = self.env['res.users.apikeys'].with_user(self.service_user_id).sudo()._generate(
            'rpc', _('Channel service: %s') % self.account_id.code, self.expires_at)
        self.generated_key = key
        return {'type': 'ir.actions.act_window', 'name': _('Service-to-Odoo Key'),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}
