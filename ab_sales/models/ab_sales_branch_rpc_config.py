# -*- coding: utf-8 -*-

import ipaddress
import logging
import threading
import time
from urllib.parse import urlparse

import requests
from urllib3.exceptions import NewConnectionError

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


_logger = logging.getLogger(__name__)
_status_retry_after = {}
_status_inflight = set()
_status_retry_lock = threading.Lock()
_status_retry_seconds = 60
STATUS_POLL_TIMEOUT = (2, 4)


class BranchBeforeDispatch(UserError):
    pass


class AbSalesBranchRpcConfig(models.Model):
    _name = "ab_sales_branch_rpc_config"
    _description = "Sales Branch RPC Configuration"
    _order = "store_id, id"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(required=True, default=lambda self: _("New Branch RPC Configuration"))
    active = fields.Boolean(default=True)
    store_id = fields.Many2one("ab_store", required=True, ondelete="restrict", index=True)
    db_serial = fields.Integer(string="DB Serial", required=True, index=True)
    store_code = fields.Char(related="store_id.code", readonly=True)
    rpc_url = fields.Char(string="Branch Odoo URL", required=True)
    rpc_db = fields.Char(string="Branch Database", required=True)
    rpc_user = fields.Char(string="Verified Integration User", readonly=True)
    api_key = fields.Char(string="API Key", copy=False, tracking=False,
                          groups='base.group_system', exportable=False,
                          help="Stored in plaintext. Only Settings administrators can access this key; exports are blocked.")
    enrollment_state = fields.Selection(
        [('required', 'Verification Required'), ('ready', 'Ready')],
        string='Connection Status', default='required', readonly=True, copy=False)
    expires_at = fields.Datetime(readonly=True, copy=False)
    last_success_at = fields.Datetime(readonly=True, copy=False)
    administrator_id = fields.Many2one('res.users', string='Responsible Administrator',
        required=True, default=lambda self: self.env.user)
    remote_user_id = fields.Integer(readonly=True, copy=False)
    alert_activity_id = fields.Many2one('mail.activity', readonly=True, copy=False)

    native_sales_cutover_date = fields.Date(string='First Complete Native Sales Day')
    connection_timeout = fields.Integer(default=15)
    last_test_state = fields.Selection(
        selection=[
            ("untested", "Untested"),
            ("success", "Success"),
            ("error", "Error"),
        ],
        default="untested",
        readonly=True,
        copy=False,
    )
    last_test_message = fields.Text(readonly=True, copy=False)
    last_tested_at = fields.Datetime(readonly=True, copy=False)
    remote_store_id = fields.Integer(readonly=True, copy=False)
    remote_store_name = fields.Char(readonly=True, copy=False)

    _uniq_store_rpc_config = models.Constraint(
        "UNIQUE(store_id)",
        "Only one branch RPC configuration is allowed per store.",
    )

    def _require_admin(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Settings administrator access is required.'))


    def export_data(self, fields_to_export):
        if any('key' in path.split('/')[0] for path in fields_to_export):
            raise AccessError(_('Credentials cannot be exported.'))
        return super().export_data(fields_to_export)

    @api.model
    def _check_unique_store_targets(self, store_ids, exclude_ids=()):
        store_ids = [int(store_id) for store_id in store_ids if store_id]
        if len(store_ids) != len(set(store_ids)):
            raise ValidationError(_("Only one branch RPC configuration is allowed per store."))
        if store_ids and self.sudo().search_count([
            ('store_id', 'in', store_ids),
            ('id', 'not in', list(exclude_ids)),
        ]):
            raise ValidationError(_("Only one branch RPC configuration is allowed per store."))

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(self._normalize_vals(vals), enrollment_state='required') for vals in vals_list]
        self._check_unique_store_targets([vals.get('store_id') for vals in vals_list])
        records = super().create(vals_list)
        records._sync_display_name()
        return records

    def write(self, vals):
        vals = self._normalize_vals(dict(vals or {}))
        if vals.get('store_id'):
            self._check_unique_store_targets([vals['store_id']] * len(self), self.ids)
        if set(vals) & {'rpc_url', 'rpc_db', 'store_id', 'db_serial', 'api_key', 'active'}:
            vals = dict(vals, enrollment_state='required', remote_user_id=0, rpc_user=False,
                        remote_store_id=0, remote_store_name=False, expires_at=False,
                        last_test_state='untested', last_test_message=False, last_tested_at=False)
        result = super().write(vals)
        if any(key in vals for key in ("store_id", "rpc_url", "rpc_db")):
            self._sync_display_name()
        return result

    @api.model
    def _normalize_vals(self, vals):
        normalized = dict(vals or {})
        if "rpc_url" in normalized and normalized["rpc_url"]:
            normalized["rpc_url"] = str(normalized["rpc_url"]).strip().rstrip("/")
        for key in ("rpc_db", "rpc_user", "api_key"):
            if key in normalized and normalized[key]:
                normalized[key] = str(normalized[key]).strip()
        return normalized

    def _sync_display_name(self):
        for record in self:
            if record.name and record.name != _("New Branch RPC Configuration"):
                continue
            store_name = record.store_id.display_name if record.store_id else _("Branch")
            record.name = _("%s RPC") % store_name

    @api.constrains('administrator_id')
    def _check_administrator(self):
        for record in self:
            if not record.administrator_id.active or not record.administrator_id.has_group('base.group_system'):
                raise ValidationError(_('Choose an active Settings administrator.'))

    @api.constrains('db_serial', 'store_id')
    def _check_branch_connection(self):
        for record in self:
            if record.db_serial <= 0:
                raise ValidationError(_('DB serial must be a positive integer.'))
            if (not record.store_id.active or not record.store_id.allow_sale
                    or not record.store_id.code):
                raise ValidationError(_('This store is not allowed.'))

    @api.constrains("rpc_url")
    def _check_rpc_url(self):
        for record in self:
            parsed = urlparse((record.rpc_url or "").strip())
            try:
                loopback = parsed.hostname == 'localhost' or ipaddress.ip_address(parsed.hostname).is_loopback
            except ValueError:
                loopback = False
            if (parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username
                    or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/')
                    or (parsed.scheme == 'http' and not loopback)):
                raise ValidationError(_("Use HTTPS for branch connections; HTTP is allowed only on loopback addresses."))

    @api.constrains("connection_timeout")
    def _check_connection_timeout(self):
        for record in self:
            timeout = int(record.connection_timeout or 0)
            if timeout < 3 or timeout > 120:
                raise ValidationError(_("Connection timeout must be between 3 and 120 seconds."))


    def _json_call(self, model, method, values, key=None, request_timeout=None):
        self.ensure_one()
        self._check_rpc_url()
        secret = key or self.api_key
        if not secret:
            raise UserError(_('Enroll a branch API credential first.'))
        try:
            response = requests.post(
                '%s/json/2/%s/%s' % (self.rpc_url, model, method), json=values,
                headers={'Authorization': 'bearer ' + secret, 'X-Odoo-Database': self.rpc_db},
                timeout=request_timeout or int(self.connection_timeout), allow_redirects=False, verify=True)
        except requests.ConnectTimeout:
            raise BranchBeforeDispatch(_('The branch connection failed. Check its network address and availability.')) from None
        except requests.ConnectionError as error:
            if any(isinstance(getattr(arg, 'reason', None), NewConnectionError) for arg in error.args):
                raise BranchBeforeDispatch(_('The branch connection failed. Check its network address and availability.')) from None
            raise UserError(_('The branch connection failed. Check its network address and availability.')) from None
        except requests.RequestException:
            raise UserError(_('The branch connection failed. Check its network address and availability.')) from None
        try:
            body = response.json()
        except ValueError:
            if response.ok and not response.is_redirect:
                raise UserError(_('The branch returned an invalid JSON response.')) from None
            body = {}
        if not response.ok or response.is_redirect:
            if isinstance(body, dict) and body.get('name') in (
                    'odoo.exceptions.UserError', 'odoo.exceptions.ValidationError', 'odoo.exceptions.AccessError'):
                message = str(body.get('message', ''))
                for value in (secret, values.get('key')):
                    if value:
                        message = message.replace(value, '[redacted]')
                raise UserError(message) from None
            if response.status_code in (401, 403):
                raise AccessError(_('The branch rejected the credential or its permissions.'))
            _logger.warning('Branch connection %s: %s.%s HTTP %s', self.id, model, method, response.status_code)
            raise UserError(_('The branch returned an unexpected response (HTTP %s).') % response.status_code)
        if not isinstance(body, (dict, list, str, bool)):
            raise UserError(_('The branch returned an invalid JSON response.'))
        return body

    def _native_capabilities(self):
        self.ensure_one()
        result = self._json_call('ab_branch_api', 'get_capabilities',
                                 {'db_serial': self.db_serial, 'store_code': self.store_id.code})
        self._validate_identity(result)
        if (result.get('version') != 2 or result.get('sales_submission_guard') != 2
                or result.get('contract_version') not in (None, 2)):
            raise UserError(_('Upgrade the branch API to native sales version 2.'))
        return result

    def _native_destination(self):
        self.ensure_one()
        return {'_branch_db_serial': self.db_serial, '_branch_rpc_url': self.rpc_url,
                '_branch_rpc_db': self.rpc_db, '_branch_store_code': self.store_id.code,
                '_branch_user_id': self.remote_user_id}

    def _check_native_destination(self, frozen):
        if any(frozen.get(name) != value for name, value in self._native_destination().items()):
            raise UserError(_('The branch database changed. Reconcile the original request before retrying.'))

    def _require_native_write(self):
        capability = self._native_capabilities()
        if not capability.get('stock_ready'):
            raise UserError(_('Native branch stock and cashier must be ready before posting.'))
        return capability

    def _native_document_status(self, token, request_timeout=None):
        rows = self._native_call('get_document_statuses_v2', request_timeout=request_timeout, tokens=[token]).get('data')
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get('token') != token or rows[0].get('contract_version') != 2):
            raise UserError(_('The branch returned invalid invoice status.'))
        self._validate_identity(rows[0])
        return rows[0]

    def _native_call(self, method, request_timeout=None, **values):
        self.ensure_one()
        self._check_branch_connection()
        if not self.active or not self.api_key or self.enrollment_state != 'ready':
            raise UserError(_('Verify and activate the branch connection before using it.'))
        if method not in {
            'get_capabilities', 'get_connection_status', 'get_stock_snapshot_v2',
            'get_sale_options_v2', 'get_document_statuses_v2', 'lookup_customer_v2',
            'ensure_customer_v2', 'register_customer_v2', 'prepare_stock_return', 'submit_stock_sale',
            'submit_stock_return', 'get_sales_day_v2',
        }:
            raise UserError(_('Unsupported branch API operation.'))
        if method == 'ensure_customer_v2':
            self._require_native_write()
        result = self._json_call('ab_branch_api', method,
                                 dict(values, db_serial=self.db_serial, store_code=self.store_id.code),
                                 request_timeout=request_timeout)
        self._validate_identity(result)
        if method not in {'get_capabilities', 'get_connection_status'} and result.get('contract_version') != 2:
            raise UserError(_('The branch returned an unsupported native sales version.'))
        return result

    def _status_poll_allowed(self):
        self.ensure_one()
        key = (self.env.cr.dbname, self.id)
        with _status_retry_lock:
            deadline = _status_retry_after.get(key, 0)
            if deadline > time.monotonic() or key in _status_inflight:
                return False
            _status_retry_after.pop(key, None)
            _status_inflight.add(key)
            return True

    def _status_poll_failed(self):
        self.ensure_one()
        with _status_retry_lock:
            key = (self.env.cr.dbname, self.id)
            _status_inflight.discard(key)
            _status_retry_after[key] = time.monotonic() + _status_retry_seconds

    def _status_poll_succeeded(self):
        self.ensure_one()
        with _status_retry_lock:
            key = (self.env.cr.dbname, self.id)
            _status_inflight.discard(key)
            _status_retry_after.pop(key, None)

    def _legacy_sale_status(self, token):
        self.ensure_one()
        if not self.active or not self.api_key or self.enrollment_state != 'ready':
            raise UserError(_('Verify and activate the branch connection before using it.'))
        result = self._json_call('ab_branch_api', 'get_operation_status', {
            'db_serial': self.db_serial, 'store_eplus_serial': int(self.store_id.eplus_serial), 'token': token,
        })
        self._validate_identity(result)
        return result

    def _validate_identity(self, result):
        self.ensure_one()
        if (not isinstance(result, dict)
                or type(result.get('db_serial')) is not int or result['db_serial'] != self.db_serial
                or result.get('store_code') != self.store_id.code):
            raise UserError(_('Branch identity or credential metadata is not configured correctly.'))

    def _status(self, key=None):
        self._check_branch_connection()
        result = self._json_call('ab_branch_api', 'get_connection_status',
                                 {'db_serial': self.db_serial, 'store_code': self.store_id.code}, key=key)
        self._validate_identity(result)
        if (not isinstance(result, dict) or result.get('version') != 2
                or type(result.get('db_serial')) is not int or result['db_serial'] != self.db_serial
                or 'expires_at' not in result
                or not result.get('user_id')):
            raise UserError(_('Branch identity or credential metadata is not configured correctly.'))
        required = {'get_stock_snapshot_v2', 'get_sale_options_v2', 'get_document_statuses_v2',
                    'lookup_customer_v2', 'ensure_customer_v2', 'register_customer_v2', 'prepare_stock_return',
                    'submit_stock_sale', 'submit_stock_return', 'get_sales_day_v2'}
        if result.get('bill_scope') != 'callcenter_only':
            raise UserError(_('Upgrade the branch API to support call-center-only bills, then retest the connection.'))
        if not required.issubset(set(result.get('methods') or [])):
            raise UserError(_('Upgrade the branch API before using this call-center version.'))
        return result

    def action_test_connection(self):
        self._require_admin()
        for record in self:
            record._check_connection()
        return True

    def _check_connection(self):
        self.ensure_one()
        try:
            result = self._status()
            self.write({'last_test_state': 'success', 'last_test_message': _('Connection verified.'),
                'last_tested_at': fields.Datetime.now(), 'last_success_at': fields.Datetime.now(),
                'remote_store_id': result['branch_store_id'], 'remote_store_name': result['store_name'],
                'remote_user_id': result['user_id'], 'rpc_user': result['login'],
                'expires_at': result['expires_at'], 'enrollment_state': 'ready'})
        except (UserError, AccessError) as error:
            self.write({'last_test_state': 'error', 'last_test_message': str(error),
                        'last_tested_at': fields.Datetime.now(), 'enrollment_state': 'required'})
        self._update_alert()

    def _update_alert(self):
        warning = self.last_test_state == 'error'
        activity = self.alert_activity_id.exists().filtered("active")
        if warning and not activity:
            self.alert_activity_id = self.activity_schedule(
                'mail.mail_activity_data_todo', user_id=self.administrator_id.id,
                summary=_('Branch connection needs attention'),
                note=_('Review the connection address, credential, and branch permissions.'))
        elif not warning and activity:
            activity.action_feedback()
            self.alert_activity_id = False

    def action_check_connections(self):
        self._require_admin()
        for record in self.filtered('active'):
            record._check_connection()
        return True
