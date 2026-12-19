from datetime import timedelta
import math
import secrets
import time
import hashlib
import json
import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .eta_policy import day_bounds, local_datetime, retrieval_cutoff


class EtaConfig(models.Model):
    _name = 'ab_tax_eta_archive_config'
    _description = 'ETA Archive Configuration'

    name = fields.Char(required=True, default='ETA Archive')
    active = fields.Boolean(default=True)
    archive_timezone = fields.Selection(
        selection=lambda self: self.env['res.partner']._fields['tz']._description_selection(self.env),
        string='Archive Timezone', required=True,
        default=lambda self: self.env.context.get('tz') or self.env.user.tz or self.env.company.partner_id.tz or 'UTC',
        help='Timezone used for invoice and receipt fetch days, archive issue dates and Excel reports.')
    safety_delay_hours = fields.Float(default=12, required=True)
    detail_queue_progress = fields.Json(readonly=True, copy=False,
                                        groups='ab_tax_eta_archive.group_eta_manager')

    @api.constrains('safety_delay_hours')
    def _check_safety_delay(self):
        for config in self:
            if not 0 <= config.safety_delay_hours <= 8760:
                raise ValidationError(_('Safety delay must be between 0 and 8760 hours.'))

    def _retrieval_cutoff(self):
        self.ensure_one()
        return retrieval_cutoff(self.safety_delay_hours, zone=self.archive_timezone)

    def _day_bounds(self, day):
        self.ensure_one()
        return day_bounds(day, self.archive_timezone)

    def _local_datetime(self, value):
        self.ensure_one()
        return local_datetime(value, self.archive_timezone)

    def _local_date(self, value=None):
        self.ensure_one()
        return self._local_datetime(value or fields.Datetime.now()).date()

    def _format_archive_datetime(self, value):
        self.ensure_one()
        return self._local_datetime(value).isoformat(sep=' ', timespec='milliseconds')
    taxpayer_rin = fields.Char(string='Taxpayer RIN', groups='ab_tax_eta_archive.group_eta_manager')
    callback_key = fields.Char(string='Callback Pre-shared Key', copy=False,
                               default=lambda self: secrets.token_urlsafe(32),
                               groups='ab_tax_eta_archive.group_eta_manager')
    detail_last_request_at = fields.Datetime(string='Last ETA detail request',
                                             copy=False, readonly=True)
    request_schedule = fields.Json(string='ETA Request Schedule', copy=False, readonly=True,
                                   groups='ab_tax_eta_archive.group_eta_manager')
    access_tokens = fields.Json(string='ETA Authentication Cache', copy=False, readonly=True,
                                groups='ab_tax_eta_archive.group_eta_manager')

    def _profile_credentials(self, kind):
        self.ensure_one()
        if kind not in ('invoice', 'receipt'):
            raise ValueError('Unsupported ETA stream')
        dedicated = kind == 'receipt' and self.receipt_auth_mode != 'taxpayer'
        if dedicated:
            return self.receipt_client_id, self.receipt_client_secret
        return self.invoice_client_id, self.invoice_client_secret

    def _receipt_package_auth_kind(self):
        self.ensure_one()
        # Historical packages need taxpayer-wide ERP access. A dedicated
        # receipt ERP profile can provide that access; POS credentials cannot.
        return 'receipt' if self.receipt_auth_mode == 'separate_taxpayer' else 'invoice'

    def _eta_auth_headers(self, kind, session=None, force_refresh=False, rejected_authorization=None):
        self.ensure_one()
        pos = kind == 'receipt' and self.receipt_auth_mode == 'pos'
        client_id, client_secret = self._profile_credentials(kind)
        if not client_id or not client_secret:
            raise UserError(_('Configure ETA credentials before retrieving export details.'))
        identity_url, api_url = self._base_urls()
        options = {}
        data = {'grant_type': 'client_credentials'}
        if pos:
            required = (self.pos_serial, self.pos_os_version,
                        self.pos_model_framework, self.pos_preshared_key)
            if not all(required):
                raise UserError(_('Configure all ETA POS authentication headers.'))
            options['headers'] = dict(zip(
                ('posserial', 'pososversion', 'posmodelframework', 'presharedkey'), required))
            data.update({'client_id': client_id, 'client_secret': client_secret})
        else:
            options['auth'] = (client_id, client_secret)
        fingerprint = hashlib.sha256(json.dumps(
            [identity_url, client_id, client_secret, options.get('headers')],
            sort_keys=True).encode()).hexdigest()
        profile = self._detail_rate_owner(kind)
        from .eta_sync import EtaRequestDeferred, eta_failure_message
        failure = None
        with profile._state_transaction('authentication') as state:
            tokens = {key: value for key, value in (state.access_tokens or {}).items()
                      if value.get('expires_at', 0) > time.time()}
            cached = tokens.get(fingerprint, {})
            token = cached.get('token')
            if cached.get('error') and not (force_refresh and not rejected_authorization):
                raise UserError(cached['error'])
            # A concurrent worker may have refreshed the rejected token already.
            refresh = force_refresh and (not rejected_authorization or
                                         rejected_authorization == f'Bearer {token}')
            if refresh or not token:
                if state.next_request_at > time.time():
                    raise EtaRequestDeferred(delay=state.next_request_at - time.time())
                tokens.pop(fingerprint, None)
                started_at = time.time()
                try:
                    payload = self.env['ab_tax_eta_archive_sync']._request(
                        'POST', f'{identity_url}/connect/token', data=data,
                        request_session=session, request_attempts=1, timeout=(5, 10),
                        allow_redirects=False, refresh_auth=False, **options)
                    token = payload.get('access_token')
                    if not isinstance(token, str) or not token.strip():
                        raise UserError(_('ETA authentication returned no access token.'))
                    try:
                        lifetime = float(payload.get('expires_in') or 0)
                    except (ValueError, TypeError, OverflowError) as exc:
                        raise UserError(_('ETA returned an invalid JSON response.')) from exc
                    if not math.isfinite(lifetime) or lifetime <= 0 or isinstance(payload.get('expires_in'), bool):
                        raise UserError(_('ETA returned an invalid JSON response.'))
                    if str(payload.get('token_type', 'Bearer')).lower() != 'bearer':
                        raise UserError(_('ETA returned an invalid JSON response.'))
                    expires_at = started_at + lifetime - min(60, lifetime / 10)
                    if expires_at <= time.time():
                        raise UserError(_('ETA returned an invalid JSON response.'))
                    tokens[fingerprint] = {'token': token, 'expires_at': expires_at}
                    state.next_request_at = 0
                except EtaRequestDeferred as exc:
                    # Commit the provider's cooldown even when page work is rolled back.
                    state.next_request_at = max(state.next_request_at, time.time() + exc.delay)
                    failure = exc
                except (UserError, requests.RequestException) as exc:
                    # Prevent a backlog of daily jobs from repeatedly submitting
                    # invalid credentials. An explicit authentication test or a
                    # changed credential fingerprint can retry immediately.
                    tokens[fingerprint] = {'error': eta_failure_message(exc),
                                           'expires_at': time.time() + 60}
                    failure = exc
                state.access_tokens = tokens
        if failure is not None:
            raise failure
        return api_url, {'Authorization': f'Bearer {token}', 'Accept': 'application/json',
                         'Content-Type': 'application/json'}

    def _detail_rate_owner(self, kind):
        """Profiles using the same ERP/POS identity share its API budget."""
        self.ensure_one()
        client_id, _secret = self._profile_credentials(kind)
        identity = hashlib.sha256(json.dumps([self.environment, client_id]).encode()).hexdigest()
        return self.env['ab_tax_eta_archive_connection_state'].with_context(
            eta_connection_identity=identity)

    def _test_authentication(self, kind):
        from .eta_sync import EtaRequestDeferred, eta_failure_message
        self.ensure_one()
        self.check_access('write')
        try:
            self._eta_auth_headers(kind, force_refresh=True)
        except EtaRequestDeferred as exc:
            raise UserError(_('ETA authentication is busy or temporarily limited. Try again later.')) from exc
        except requests.RequestException as exc:
            raise UserError(eta_failure_message(exc)) from exc
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('ETA Authentication'),
                       'message': _('ETA issued an access token successfully.'),
                       'type': 'success', 'sticky': False},
        }

    def action_test_invoice_authentication(self):
        return self._test_authentication('invoice')

    def action_test_receipt_authentication(self):
        return self._test_authentication('receipt')

    callback_url = fields.Char(string='Callback Base URL', compute='_compute_callback_url',
                               groups='ab_tax_eta_archive.group_eta_manager')

    def _compute_callback_url(self):
        for config in self:
            config.callback_url = (f'{config.get_base_url().rstrip("/")}/ab_tax_eta_archive/callback/{config.id}'
                                   if isinstance(config.id, int) else False)
    environment = fields.Selection([('production', 'Production'), ('preproduction', 'Preproduction')],
                                   required=True, default='production')
    start_date = fields.Date(required=True, default='2026-10-01')
    invoice_start_date = fields.Date(
        string='Invoice Start Date', compute='_compute_invoice_start_date',
        store=True, readonly=False, precompute=True, required=True, copy=True,
        help='First submission date to retrieve invoices in the archive timezone.')
    receipt_start_date = fields.Date(
        string='Receipt Start Date', compute='_compute_receipt_start_date',
        store=True, readonly=False, precompute=True, required=True, copy=True,
        help='First submission date to retrieve receipts in the archive timezone.')
    telegram_start_date = fields.Date(
        string='Telegram Delivery Start Date',
        help='Automatically send unsent files with issue dates on or after this date. '
             'Leave empty to use the archive start date. Automatic delivery waits four days.',
        default=lambda self: fields.Date.context_today(self) - timedelta(days=4))
    telegram_scan_date = fields.Date(string='Next Telegram Scan Date', copy=False, readonly=True,
                                    groups='ab_tax_eta_archive.group_eta_manager')
    file_scan_date = fields.Date(string='Next File Generation Date', copy=False, readonly=True,
                                groups='ab_tax_eta_archive.group_eta_manager')
    invoice_client_id = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    invoice_client_secret = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    receipt_client_id = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    receipt_client_secret = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    receipt_auth_mode = fields.Selection(
        [('taxpayer', 'Taxpayer ERP'), ('separate_taxpayer', 'Dedicated Receipt ERP'),
         ('pos', 'POS Device')],
        string='Receipt Authentication', required=True, default='taxpayer',
        help='Taxpayer ERP shares the invoice credentials. Dedicated Receipt ERP uses separate ERP credentials for receipt searches, details and packages. POS Device uses device credentials for searches and details. Both ERP profiles must belong to the same taxpayer.',
        groups='ab_tax_eta_archive.group_eta_manager')
    pos_serial = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    pos_os_version = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    pos_model_framework = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    pos_preshared_key = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')
    telegram_chat_id = fields.Char(
        groups='ab_tax_eta_archive.group_eta_manager',
        help='Enter a negative numeric group chat ID or a public @username. Invite links and bot IDs cannot receive group files.')
    telegram_bot_token = fields.Char(groups='ab_tax_eta_archive.group_eta_manager')

    @api.depends('start_date')
    def _compute_invoice_start_date(self):
        for config in self:
            config.invoice_start_date = config.start_date

    @api.depends('start_date')
    def _compute_receipt_start_date(self):
        for config in self:
            config.receipt_start_date = config.start_date

    def _fetch_start_date(self, kind=None):
        self.ensure_one()
        invoice = self.invoice_start_date or self.start_date
        receipt = self.receipt_start_date or self.start_date
        if kind == 'invoice':
            return invoice
        if kind == 'receipt':
            return receipt
        return min(invoice, receipt)

    @api.constrains('start_date', 'invoice_start_date', 'receipt_start_date')
    def _check_start_date(self):
        for config in self:
            today = config._local_date()
            if any(day and day > today for day in (config.start_date, config.invoice_start_date,
                                                    config.receipt_start_date)):
                raise ValidationError(_('The ETA start date cannot be in the future.'))

    def _base_urls(self):
        self.ensure_one()
        prefix = 'preprod.' if self.environment == 'preproduction' else ''
        return (f'https://id.{prefix}eta.gov.eg',
                f'https://api.{prefix}invoicing.eta.gov.eg')

    def action_find_telegram_group_ids(self):
        self.ensure_one()
        self.check_access('write')
        token = (self.telegram_bot_token or '').strip()
        if not token:
            raise UserError(_('Configure the Telegram bot token first.'))
        try:
            response = requests.get(
                f'https://api.telegram.org/bot{token}/getUpdates',
                params={'limit': 100}, timeout=15)
        except requests.RequestException as exc:
            raise UserError(_(
                'Could not read Telegram group updates (%(reason)s).',
                reason=type(exc).__name__)) from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise UserError(_('Telegram returned an invalid group update response.')) from exc
        finally:
            response.close()
        if not isinstance(payload, dict) or not payload.get('ok'):
            detail = payload.get('description') if isinstance(payload, dict) else None
            detail = ' '.join(str(detail or response.reason or response.status_code).split())[:300]
            detail = detail.replace(token, '***')
            raise UserError(_(
                'Telegram could not list group updates: %(detail)s', detail=detail))
        if not isinstance(payload.get('result'), list):
            raise UserError(_('Telegram returned an invalid group update response.'))
        groups = {}
        for update in payload['result']:
            if not isinstance(update, dict):
                continue
            for key in ('message', 'my_chat_member', 'chat_member', 'channel_post'):
                event = update.get(key)
                chat = event.get('chat') if isinstance(event, dict) else None
                if (isinstance(chat, dict) and
                        chat.get('type') in ('group', 'supergroup') and
                        isinstance(chat.get('id'), int)):
                    groups[chat['id']] = chat.get('title') or str(chat['id'])
        if not groups:
            raise UserError(_(
                'No Telegram group updates found. Add this bot to the intended group and send it a command there, then try again.'))
        message = '\n'.join(f'{title}: {chat_id}'
                            for chat_id, title in sorted(groups.items(), key=lambda item: item[1]))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('Telegram Group Chat IDs'), 'message': message,
                       'type': 'info', 'sticky': True},
        }
