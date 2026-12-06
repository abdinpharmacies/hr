from datetime import timedelta
import json
import time

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class MessagingAccount(models.Model):
    _inherit = 'ab_crm_messaging_account'

    dashboard_health = fields.Json(readonly=True, copy=False, groups='base.group_system')
    dashboard_checked_at = fields.Datetime(readonly=True, copy=False, groups='base.group_system')

    def write(self, values):
        if {'service_url', 'service_connection_key'} & values.keys():
            values = dict(values, dashboard_health=False, dashboard_checked_at=False)
        return super().write(values)

    def _dashboard_diagnostics(self):
        self.ensure_one()
        self._check_service_url()
        deadline = time.monotonic() + 5
        with requests.Session() as client:
            client.trust_env = False
            with client.get(
                self.service_url.rstrip('/') + '/diagnostics',
                headers={'Authorization': 'Bearer ' + self.service_connection_key},
                timeout=(2, 3), allow_redirects=False, stream=True,
            ) as response:
                if response.status_code != 200:
                    return {'connection': 'offline' if response.status_code >= 500 else 'attention'}
                body = bytearray()
                for chunk in response.iter_content(1):
                    body.extend(chunk)
                    if len(body) > 65536 or time.monotonic() > deadline:
                        raise ValueError()
                data = json.loads(body)
        expected = {'telegram': 'fastelegram', 'whatsapp': 'fastwhatsapp', 'website': 'fastecommerce'}
        if (data.get('service') != expected.get(self.provider)
                or data.get('accounts', {}).get(self.code) != {
                    'provider': self.provider, 'provider_account': self.provider_account}):
            return {'connection': 'attention'}
        loops = data.get('loops', {})
        delivery = loops.get('delivery', {})
        delivery_ready = delivery.get('healthy') is True and delivery.get('failures', 0) == 0
        reception = data.get('reception', {}).get(self.code, {})
        capabilities = data.get('capabilities', {}).get(self.code, {})
        sending = ('disabled' if capabilities.get('sending_enabled') is False else
                   ('ready' if delivery_ready else 'attention')
                   if capabilities.get('sending_enabled') is True else 'unknown')
        backlog = reception.get('backlog_age_seconds')
        receiving = 'ready' if delivery_ready else 'attention'
        mode = capabilities.get('reception', reception.get('reception'))
        if capabilities.get('receiving_enabled') is False:
            receiving = 'disabled'
        elif reception.get('enabled') is not True:
            receiving = 'disabled' if reception.get('enabled') is False else 'unknown'
        elif mode == 'polling':
            receiving = 'ready' if delivery_ready and reception.get('healthy') is True else 'attention'
        elif self.provider == 'website' and mode != 'exchange':
            receiving = 'unknown'
        elif mode == 'disabled':
            receiving = 'disabled'
        elif mode not in ('webhook', 'exchange'):
            receiving = 'unknown'
        if isinstance(backlog, (int, float)) and backlog > 900 and receiving == 'ready':
            receiving = 'attention'
        return {'connection': 'online', 'sending': sending,
                'receiving': receiving}

    def _refresh_dashboard_health(self):
        for account in self:
            if not account.service_url or not account.service_connection_key:
                result = {'connection': 'unconfigured'}
            else:
                try:
                    result = account._dashboard_diagnostics()
                except (requests.RequestException, OSError):
                    result = {'connection': 'offline'}
                except (ValueError, TypeError, KeyError, AttributeError, ValidationError):
                    result = {'connection': 'attention'}
            account.write({'dashboard_health': result, 'dashboard_checked_at': fields.Datetime.now()})

    @api.model
    def _cron_dashboard_health(self):
        accounts = self.sudo().search([
            ('provider', 'in', ['telegram', 'whatsapp', 'website']),
        ])
        for company in accounts.company_id:
            accounts.filtered(lambda account: account.company_id == company).with_company(company)._refresh_dashboard_health()


class DashboardAPI(models.AbstractModel):
    _inherit = 'ab_crm_dashboard_api'

    def _health_accounts(self, filters):
        scope, dates, channels, branches, normalized, provider = self._scope(filters)
        channel_ids = [normalized['channel_id']] if normalized['channel_id'] else channels.ids
        domain = scope + [('channel_id', 'in', channel_ids),
                          ('provider', 'in', [provider] if provider else ['telegram', 'whatsapp', 'website'])]
        return self.env['ab_crm_messaging_account'].with_context(active_test=False).search(domain)

    def _health_payload(self, accounts):
        now = fields.Datetime.now()
        counts = self.env['ab_crm_messaging_operation']._read_group(
            [('account_id', 'in', accounts.ids), ('state', 'in', ['queued', 'leased', 'received'])],
            ['account_id'], ['__count', 'create_date:min'])
        queued = {account.id: (count, oldest) for account, count, oldest in counts}
        rows = []
        for account in accounts:
            cached = account.sudo()
            result = cached.dashboard_health or {}
            checked = cached.dashboard_checked_at
            stale = bool(checked and now - checked > timedelta(minutes=20))
            connection = 'unknown' if not checked or stale else result.get('connection', 'unknown')
            fallback = 'offline' if connection == 'offline' else 'unknown'
            enabled = account.active and account.enabled and account.channel_id.active
            sending = result.get('sending', fallback) if connection == 'online' else fallback
            receiving = result.get('receiving', fallback) if connection == 'online' else fallback
            count, oldest = queued.get(account.id, (0, False))
            if sending == 'ready' and oldest and now - oldest > timedelta(minutes=15):
                sending = 'attention'
            rows.append({
                'id': account.id, 'name': account.name, 'provider': account.provider,
                'branch': account.branch_id.name,
                'connection': connection,
                'sending': sending if enabled and account.outgoing_enabled else 'disabled',
                'receiving': receiving if enabled else 'disabled',
                'checked_at': fields.Datetime.to_string(checked) if checked else False,
                'stale': stale, 'queued': count,
            })
        return {'accounts': rows, 'can_test': self.env.user.has_group('ab_crm_core.group_manager')
                or self.env.user.has_group('base.group_system'), 'interval_minutes': 15}

    @api.model
    def get_overview(self, filters=None):
        result = super().get_overview(filters)
        result['channel_health'] = self._health_payload(self._health_accounts(filters))
        return result

    @api.model
    def test_channel_connections(self, filters=None):
        accounts = self._health_accounts(filters)
        if not (self.env.user.has_group('ab_crm_core.group_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(self.env._('Only CRM managers can test channel connections.'))
        accounts.sudo()._refresh_dashboard_health()
        return self._health_payload(accounts)
