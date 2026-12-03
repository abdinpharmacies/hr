"""Store-scoped synchronization for the branch POS status tag."""
import json
import math

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, ValidationError


class BranchSyncPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        try:
            return super().pos_submit(payload=payload, **kwargs)
        except LockError as error:
            # Native checkout is idempotent by client invoice token. Odoo retries
            # the complete transaction with a fresh snapshot after brief contention.
            data = payload if payload is not None else kwargs
            header = data.get('header', {}) if isinstance(data, dict) else {}
            store = self.env['ab_store'].browse(header.get('store_id'))
            if not header.get('pos_client_token') or not self.env['ab_branch_sync_operation']._uses_central(store):
                raise
            raise ConcurrencyError(str(error)) from error

    @api.model
    def pos_product_store_balances(self, store_id, product_id, session_token=False):
        backend = self.env['ab_sales_backend']
        selected = backend._check_branch_store_access(store_id)
        sessions = self.env['ab_employee_access_sales_pos_api']
        sessions._check_service_user(selected)
        session = backend._check_employee_session(selected, 'allow_pos_screen', token=session_token)
        permitted = sessions._available_stores_for_profile(session._get_pos_profile())
        assigned = self.env['ab_replica_db'].get_current_from_config()._sync_stores() & permitted
        if selected not in assigned:
            raise AccessError(_('This store is unavailable for native sales.'))
        product = self.env['ab_product'].browse(product_id).exists()
        if not product:
            raise ValidationError(_('Select an existing product.'))
        product.ensure_one()
        product.check_access('read')
        report = {'product': product.display_name, 'unit': product.uom_id.name, 'rows': [], 'service': product.is_service}
        if product.is_service:
            return report
        result = self.env['ab_branch_sync_operation']._live_request(selected, 'store_balances', [product.code])
        if result.get('product') != product.code or not result.get('found'):
            raise ValidationError(_('Synchronize the product catalog before selling these items.'))
        if result.get('units') != product._rollout_unit_signature():
            raise ValidationError(_('Synchronize the selling units for %s with central.', product.code))
        rows = result.get('rows')
        if not isinstance(rows, list):
            raise ValidationError(_('Invalid central connection response.'))
        assigned_codes = set(assigned.mapped('code'))
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('code'), str) or not isinstance(row.get('name'), str):
                raise ValidationError(_('Invalid central connection response.'))
            code = row['code']
            qty = row.get('qty')
            if (not code or code in seen or 'qty' not in row or
                    (qty is not None and (type(qty) not in (int, float) or not math.isfinite(qty) or qty < 0))):
                raise ValidationError(_('Invalid central connection response.'))
            seen.add(code)
            report['rows'].append({'code': code, 'name': row['name'], 'qty': qty,
                                   'assigned': code in assigned_codes, 'current': code == selected.code})
        if selected.code not in seen:
            raise ValidationError(_('Invalid central connection response.'))
        return report

    @api.model
    def pos_central_prepare(self, store_id):
        """Prepare the selected branch with saved credentials, before PIN login."""
        store = self.env['ab_sales_backend']._check_branch_store_access(store_id)
        if 'ab_employee_access_sales_pos_api' in self.env.registry:
            self.env['ab_employee_access_sales_pos_api']._check_service_user(store)
        return self._prepare_central_store(store, check_connection=True)

    @api.model
    def _prepare_central_store(self, store, *, check_connection=False):
        journal = self.env['ab_branch_sync_operation'].sudo()
        if not all(journal._param(key) for key in ('url', 'database', 'api_key')):
            return {'state': 'not_configured', 'ready': False, 'synced': False,
                    'message': _('Configure a central HTTP or HTTPS URL, database, and API key.')}
        ready = False
        try:
            connected = journal._ensure_store_connection(store)
            ready = True
            result = {'state': 'online', 'ready': True, 'synced': False, 'message': _('Connected to central.')}
            if connected:
                result.update(synced=True, message=_('Central stock synchronized.'))
            elif check_connection and journal._is_live_store(store):
                journal._live_request(store)
            return result
        except ValidationError as error:
            cause = error.__cause__
            offline = isinstance(cause, (requests.ConnectionError, requests.Timeout)) or (
                isinstance(cause, requests.HTTPError) and cause.response is not None and cause.response.status_code >= 500)
            if offline and ready:
                return {'state': 'offline', 'ready': True, 'synced': False,
                        'message': _('Central is unreachable. The last stock snapshot is retained.')}
            return {'state': 'offline' if offline else 'attention', 'ready': False, 'synced': False, 'message': str(error)}

    @api.model
    def pos_central_sync(self, store_id, session_token=False, synchronize=False, force_refresh=False):
        try:
            interval = int(self.env['ir.config_parameter'].sudo().get_param('ab_central_branch_connection.pos_sync_interval_seconds', '10'))
            if not 1 <= interval <= 86400:
                interval = 10
        except (ValueError, TypeError):
            interval = 10
        result = self._pos_central_sync(store_id, session_token, synchronize, force_refresh)
        result['receipt_access'] = self.pos_purchase_receipt_access(store_id, session_token) if session_token else False
        result['interval_seconds'] = interval
        return result

    @api.model
    def _pos_central_sync(self, store_id, session_token=False, synchronize=False, force_refresh=False):
        backend = self.env['ab_sales_backend']
        store = backend._check_branch_store_access(store_id)
        backend._check_employee_session(store, 'allow_pos_screen', token=session_token)
        preparation = self._prepare_central_store(store)
        if not preparation['ready'] or preparation['synced']:
            return preparation
        journal = self.env['ab_branch_sync_operation']
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        # Check the current replica and authorized scope before privileged queue/cache access.
        if (not journal._uses_central(store) or not journal._param('authorized')
                or journal._param('origin') != origin
                or store.code not in json.loads(journal._param('stores', '[]'))):
            return {'state': 'not_configured', 'synced': False,
                    'message': _('This branch is not connected to central.')}
        journal = journal.sudo()
        domain = (fields.Domain('direction', '=', 'out')
                  & fields.Domain('origin', '=', origin)
                  & fields.Domain('store_id', '=', store.id))
        domain &= journal._post_cutover_domain()
        result = {'state': 'online', 'synced': False,
                  'message': _('Connected to central.')}
        try:
            info = journal._request('connection', {'origin': origin})
            replica = self.env['ab_replica_db'].get_current_from_config()
            if (info.get('origin') != origin
                    or info.get('replica_serial') != replica.db_serial
                    or store.code not in info.get('stores', [])):
                raise ValidationError(_('Central connection details do not match this branch.'))
            if info.get('inventory_protocol') != 3:
                journal._save_connection(info)
                return {'state': 'connected_legacy', 'ready': False, 'synced': False,
                        'message': journal._legacy_connection_message(store.code)}
            if synchronize:
                # Bound POS work; the existing retry cron handles the rest.
                operations = journal.search(domain & fields.Domain('state', 'in',
                    ['queued', 'uncertain', 'retryable']), order='serial,id')
                for operation in operations.filtered(lambda op: op.payload.get('version') == 3)[:10]:
                    operation._deliver(refresh_stock=False)
                    if operation.state == 'uncertain':
                        return {'state': 'attention', 'synced': False,
                                'message': _('Central delivery is unconfirmed. Cached stock is retained.')}
                published = journal._refresh_snapshots(store_ids=store.ids, skip_busy=True,
                                                       only_if_changed=not force_refresh)
                if published:
                    result.update(synced=published is True, checked=True, message=_('Central stock synchronized.'))
                    token = self.env['ir.config_parameter'].sudo().get_param('ab_branch_sync.snapshot_token.%s' % store.id)
                    if token:
                        # Other tills can reserve stock between central snapshots.
                        last_sale = journal.with_context(active_test=False).search(
                            domain & fields.Domain('kind', '=', 'sale'), order='id desc', limit=1)
                        result['balance_version'] = [token, last_sale.id, str(fields.Date.context_today(self))]
        except requests.HTTPError as error:
            if error.response is not None and error.response.status_code < 500:
                return {'state': 'attention', 'synced': False,
                        'message': _('Central rejected the connection. Check branch synchronization settings.')}
            return {'state': 'offline', 'synced': False,
                    'message': _('Central is unreachable. The last stock snapshot is retained.')}
        except requests.RequestException:
            return {'state': 'offline', 'synced': False,
                    'message': _('Central is unreachable. The last stock snapshot is retained.')}
        except (ValidationError, ValueError, TypeError):
            return {'state': 'attention', 'synced': False,
                    'message': _('Central synchronization is incomplete. The previous stock snapshot is retained.')}
        if journal.search_count(domain & fields.Domain('state', '=', 'rejected'), limit=1):
            result['message'] = _('Connected to central. Some inventory operations need review.')
        elif journal.search_count(domain & fields.Domain('state', 'in',
                ['queued', 'uncertain', 'retryable']), limit=1):
            result['message'] = _('Connected to central. Inventory updates are still pending.')
        return result


class BranchProductBalanceWizard(models.TransientModel):
    _inherit = 'ab_product_balance_wizard'

    @api.depends('product_id')
    @api.depends_context('branch_balance_store_id', 'pos_hr_session_token', 'uid', 'lang')
    def _compute_balance_html(self):
        if 'branch_balance_store_id' not in self.env.context:
            return super()._compute_balance_html()

        for wizard in self:
            if not wizard.product_id:
                wizard.balance_html = False
                continue
            report = self.env['ab_sales_pos_api'].pos_product_store_balances(
                self.env.context['branch_balance_store_id'], wizard.product_id.id,
                self.env.context.get('pos_hr_session_token'))
            wizard.balance_html = self.env['ir.qweb']._render('ab_branch_sync.pos_store_balances', report)
