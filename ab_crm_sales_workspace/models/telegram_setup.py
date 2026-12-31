from contextvars import ContextVar
import re
from urllib.parse import urlsplit

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


_ENABLE = ContextVar('ab_crm_telegram_setup_enable', default=False)


class TelegramSetup(models.TransientModel):
    _name = 'ab_crm_chatter_telegram_setup'
    _description = 'Sales Chatter Telegram Setup'

    account_code = fields.Char(required=True)
    bot_username = fields.Char(required=True)
    token_configured = fields.Boolean(compute='_compute_connection')
    parameter_key = fields.Char(compute='_compute_connection')
    provider_account = fields.Char(string='Bot ID', compute='_compute_connection')

    @api.depends('account_code')
    def _compute_connection(self):
        for wizard in self:
            wizard.token_configured = False
            wizard.parameter_key = False
            wizard.provider_account = False

    def _admin(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only administrators can configure Telegram.'))

    def _parameters(self):
        return self.env['ir.config_parameter'].sudo()

    def _telegram_channel(self):
        self._admin()
        return self.env['ab_crm_channel'].search([('provider', '=', 'telegram'), ('active', '=', True)])

    def _connection(self):
        channel = self._telegram_channel()
        url, key = channel.service_url, channel.service_connection_key
        if not channel.active or not url or not key:
            raise UserError(_('Configure the FastTelegram connection in Advanced Telegram Settings first.'))
        return url, key

    def _request(self, path, payload=None):
        url, key = self._connection()
        try:
            with requests.Session() as client:
                client.trust_env = False
                response = client.post(url.rstrip('/') + path,
                                       headers={'Authorization': 'Bearer ' + key},
                                       json=payload or {}, timeout=25,
                                       allow_redirects=False)
            if response.status_code != 200:
                if path == '/telegram/pair' and response.status_code == 400:
                    try:
                        reason = response.json().get('detail')
                    except (ValueError, AttributeError):
                        reason = None
                    if reason == 'invalid_credentials':
                        raise UserError(_('Telegram rejected the BotFather token. Check the token and pair again.'))
                    if reason == 'invalid_request':
                        raise UserError(_('Enter a valid BotFather token.'))
                if path == '/telegram/pair' and response.status_code == 503:
                    raise UserError(_('FastTelegram could not verify the bot with Telegram. Retry pairing later.'))
                if path.endswith('/check/activate'):
                    raise UserError(_('Polling activation failed. Check the bot and Odoo authorization, then retry activation.'))
                raise UserError(_('FastTelegram rejected this check. Verify the connection and retry.'))
            return response.json()
        except requests.RequestException:
            raise UserError(_('FastTelegram is unavailable. Check its local service and retry.')) from None
        except ValueError:
            raise UserError(_('FastTelegram returned an invalid response.')) from None

    @api.model
    def setup_accounts(self):
        self._admin()
        accounts = self.env['ab_crm_messaging_account'].sudo().with_context(active_test=False).search(
            [('provider', '=', 'telegram')])
        return {
            'connection_ready': self.setup_defaults()['connection_ready'],
            'accounts': [{'id': account.id, 'name': account.name, 'code': account.code,
                          'enabled': account.enabled} for account in accounts],
        }

    @api.model
    def setup_defaults(self):
        self._admin()
        channel = self._telegram_channel()
        return {'service_url': channel.service_url or 'http://127.0.0.1:5089',
                'connection_ready': bool(channel.active and channel.service_url and channel.service_connection_key)}

    @api.model
    def save_connection(self, url, key):
        self._admin()
        try:
            parsed = urlsplit(url or '')
            valid = (isinstance(url, str) and parsed.scheme == 'http'
                     and parsed.hostname in ('127.0.0.1', '::1')
                     and not parsed.username and not parsed.password and not parsed.query
                     and not parsed.fragment and parsed.path in ('', '/')
                     and parsed.port is not None)
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise UserError(_('Use the local FastTelegram loopback URL with its port.'))
        channel = self._telegram_channel()
        if not key and not channel.service_connection_key:
            raise UserError(_('Enter the connection key.'))
        values = {'service_url': url, 'service_connection_key': key or channel.service_connection_key}
        if channel:
            channel.write(values)
        else:
            self.env['ab_crm_channel'].create(dict(values, name='Telegram', provider='telegram', code='telegram'))
        return True

    def _service_user(self, account=False):
        users = self.env['res.users'].sudo()
        configured = self._parameters().get_param('ab_crm_sales_workspace.telegram_service_user_id')
        if account:
            users = account.service_user_id
        elif configured:
            users = users.browse(int(configured)).exists()
        else:
            users = users.search([('all_group_ids', 'in', [self.env.ref('ab_crm_messaging.group_service').id]),
                                  ('share', '=', False)])
        eligible = users.filtered(lambda user: user.active and not user.share and
                                  user.has_group('ab_crm_messaging.group_service') and
                                  not user.has_group('ab_crm_core.group_user') and
                                  not user.has_group('base.group_system'))
        if len(eligible) != 1:
            raise UserError(_('Configure a dedicated Messaging Service account for Telegram before pairing.'))
        return eligible

    @api.model
    def pair(self, token):
        self._admin()
        if not isinstance(token, str) or len(token) > 512:
            raise UserError(_('Enter a valid BotFather token.'))
        token = token.strip()
        if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,}', token):
            raise UserError(_('Enter a valid BotFather token.'))
        accounts = self.env['ab_crm_messaging_account'].sudo().with_context(active_test=False)
        account = accounts.search([('provider', '=', 'telegram'),
                                   ('provider_account', '=', token.partition(':')[0])], limit=1)
        if account and account.enabled:
            raise UserError(_('Disable this bot before replacing its token.'))
        service = self._service_user(account)
        channel = self._telegram_channel()
        identity = self._request('/telegram/pair', {'token': token})
        if not isinstance(identity, dict) or identity.get('bot_id') != token.partition(':')[0]:
            raise UserError(_('FastTelegram returned an invalid response.'))
        code = identity.get('code')
        bot_id = identity['bot_id']
        if (not isinstance(bot_id, str) or not bot_id.isascii() or not bot_id.isdecimal()
                or not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', code)):
            raise UserError(_('FastTelegram returned an invalid response.'))
        name = identity.get('username') or code
        if account and account.code != code:
            raise UserError(_('This bot is already mapped to another account.'))
        if not account:
            if code != 'tg_' + bot_id:
                raise UserError(_('FastTelegram returned an invalid response.'))
            account = accounts.create({'name': name, 'code': code, 'provider': 'telegram',
                                       'provider_account': bot_id, 'channel_id': channel.id,
                                       'service_user_id': service.id, 'enabled': False,
                                       'outgoing_enabled': False,
                                       'legacy_worker_disabled': True})
        else:
            account.write({'service_user_id': service.id, 'enabled': False,
                           'outgoing_enabled': False})
        legacy = self._parameters().search([
            ('key', '=like', 'ab_crm_sales_workspace.telegram_token.%')])
        legacy.filtered(lambda parameter: parameter.value.partition(':')[0] == bot_id).unlink()
        return {'account_id': account.id, 'code': code, 'bot_id': bot_id, 'username': name}

    @api.model
    def check(self, account_id):
        self._admin()
        account = self.env['ab_crm_messaging_account'].sudo().browse(int(account_id)).exists()
        if not account or account.provider != 'telegram':
            raise UserError(_('Select a Telegram messaging account.'))
        return account._telegram_checks(include_polling=True)

    @api.model
    def enable(self, account_id):
        self._admin()
        account = self.env['ab_crm_messaging_account'].sudo().browse(int(account_id)).exists()
        if not account or account.provider != 'telegram':
            raise UserError(_('Select a Telegram messaging account.'))
        checks = account._telegram_checks()
        if not all(checks.get(name) is True for name in ('identity', 'readiness', 'authorization')):
            raise UserError(_('Complete all three Telegram checks before enabling intake.'))
        authorization = _ENABLE.set(True)
        try:
            account.write({'enabled': True})
        finally:
            _ENABLE.reset(authorization)
        return checks

    @api.model
    def activate(self, account_id):
        self._admin()
        account = self.env['ab_crm_messaging_account'].sudo().browse(int(account_id)).exists()
        if not account or account.provider != 'telegram' or not account.enabled:
            raise UserError(_('Enable Telegram intake in Odoo first.'))
        result = self._request('/telegram/%s/check/activate' % account.code)
        if not isinstance(result, dict) or result.get('enabled') is not True:
            raise UserError(_('FastTelegram returned an invalid response.'))
        return True


class TelegramAccount(models.Model):
    _inherit = 'ab_crm_messaging_account'

    def write(self, values):
        if values.get('enabled') and any(account.provider == 'telegram' for account in self):
            if not _ENABLE.get():
                raise AccessError(_('Use Telegram setup to enable intake.'))
            if not self.env.user.has_group('base.group_system'):
                raise AccessError(_('Only administrators can enable Telegram intake.'))
        return super().write(values)

    def _telegram_checks(self, *, include_polling=False):
        self.ensure_one()
        setup = self.env['ab_crm_chatter_telegram_setup']
        result = {'identity': False, 'readiness': False, 'authorization': False}
        if include_polling:
            result['polling'] = False
        try:
            identity = setup._request('/telegram/%s/check/identity' % self.code)
            result['identity'] = identity.get('bot_id') == self.provider_account and not identity.get('webhook_present')
        except UserError:
            pass
        try:
            url, key = setup._connection()
            with requests.Session() as client:
                client.trust_env = False
                response = client.get(url.rstrip('/') + '/diagnostics',
                                      headers={'Authorization': 'Bearer ' + key},
                                      timeout=5, allow_redirects=False)
            data = response.json() if response.status_code == 200 else {}
            result['readiness'] = (data.get('service') == 'fastelegram' and
                                   data.get('accounts', {}).get(self.code) ==
                                   {'provider': 'telegram', 'provider_account': self.provider_account} and
                                   bool(data.get('loops')) and
                                   all(loop.get('healthy') for loop in data['loops'].values()))
            if include_polling:
                result['polling'] = bool(result['readiness'] and self.enabled and
                                         data['loops'].get('polling:' + self.code, {}).get('healthy'))
        except (requests.RequestException, ValueError, TypeError, AttributeError, UserError):
            pass
        try:
            result['authorization'] = bool(setup._request(
                '/telegram/%s/check/odoo' % self.code).get('authorized'))
        except UserError:
            pass
        return result


class TelegramMessagingAPI(models.AbstractModel):
    _inherit = 'ab_crm_messaging_api'

    @api.model
    def telegram_status(self, account_code, provider_account):
        account = self._account(account_code, provider_account)
        if account.provider != 'telegram':
            raise AccessError(_('The messaging account is not authorized.'))
        return {'code': account.code, 'bot_id': account.provider_account,
                'enabled': bool(account.active and account.enabled and account.channel_id.sudo().active),
                'outgoing_enabled': bool(account.outgoing_enabled)}
