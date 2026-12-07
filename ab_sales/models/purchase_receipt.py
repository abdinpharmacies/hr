"""Online-only branch POS receipt and shortage actions."""
from hashlib import sha256
import json

import requests

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

def digest(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class PurchaseReceiptPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _online_stock_store(self, store_id):
        sales = self.env['ab_sales_header']
        sales.check_access('read')
        if hasattr(sales, '_raise_sales_prevented'):
            sales._raise_sales_prevented()
        store = self.env['ab_store'].browse(int(store_id)).exists()
        replica = self.env['ab_replica_db'].get_current_from_config()
        if (not self.env.user.has_group('base.group_user') or not replica or not replica.active or not store
                or not store.active or not store.allow_sale or store not in replica.allowed_sales_store_ids
                or ('company_id' in store._fields and store.company_id and store.company_id not in self.env.companies)):
            raise AccessError(_('This store is unavailable for native sales.'))
        store.check_access('read')
        return store

    def _check_online_stock_ready(self, store):
        # No local stock snapshot is required; Central validates enrollment on each request.
        return

    def _online_stock_request(self, action, body):
        client = self.env['ab_sales_inventory']._offline_client()
        if not client:
            raise UserError(_('Configure a central HTTP or HTTPS URL, database, and API key.'))
        response = requests.post(client.url + '/ab_central_sync/v3/' + action, headers={
            'Authorization': 'Bearer ' + client.key, 'X-Odoo-Database': client.database,
            'X-Branch-Replica': str(client.replica_serial),
        }, json=body, timeout=(5, 20), allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get('error'):
            raise ValidationError(_('Central rejected the synchronization request.'))
        return result

    def _shortage_access(self, store):
        user = self.env.user
        if ('inventory_store_ids' in user._fields and user.has_group('ab_sales.group_purchase_receiver')
                and store in user.sudo().inventory_store_ids):
            return 'receive'
        if user.has_group('ab_sales.group_ab_sales_manager'):
            return 'read'
        return False

    @api.model
    @api.readonly
    def pos_shortage_access(self, store_id):
        try:
            store = self._online_stock_store(store_id)
        except AccessError:
            return False
        return self._shortage_access(store)

    def _shortage_context(self, store_id, approve=False):
        store = self._online_stock_store(store_id)
        self._check_online_stock_ready(store)
        access = self._shortage_access(store)
        if not access or (approve and access != 'receive'):
            raise AccessError(_('Stock shortage access for this store is required.'))
        return store, access

    def _branch_stock_employee(self, store_id, session_token, screen):
        """Authorize the employee and the replica before any stock data leaves central."""
        store = self._online_stock_store(store_id)
        if 'ab_employee_access_sales_pos_api' not in self.env.registry:
            raise AccessError(_('Sign in to the POS for this branch.'))
        sessions = self.env['ab_employee_access_sales_pos_api']
        session = sessions._get_session(session_token, states=['active'], required=False) if session_token else False
        if not session or session.service_user_id != self.env.user or session.store_id != store:
            raise AccessError(_('Sign in to the POS for this branch.'))
        profile = session._get_pos_profile()
        if (not profile or profile.employee_id != session.employee_id or not session.employee_id.active
                or not profile.pos_allow_login or not profile._is_store_allowed_for_pos(store)
                or not sessions._get_store(store.id, required=False)):
            raise AccessError(_('Sign in to the POS for this branch.'))
        permissions = profile._effective_pos_permissions()
        if not permissions.get('allow_pos_screen') or not permissions.get(screen):
            raise AccessError(_('Your POS role does not allow this screen.'))
        return session, permissions

    @api.model
    @api.readonly
    def pos_purchase_receipt_access(self, store_id, session_token=False):
        try:
            _session, permissions = self._branch_stock_employee(store_id, session_token, 'allow_purchase_receipt_screen')
        except AccessError:
            return False
        return 'receive' if permissions['allow_purchase_receipt_approve'] else 'read'

    def _receipt_request(self, store, action, values):
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        if action in ('pending_shortage', 'confirm_shortage'):
            values = dict(values, lang=self.env.lang)
        try:
            response = self._online_stock_request(action, dict(values, origin=origin, store=store.code))
        except requests.RequestException as error:
            if error.response is not None and error.response.status_code == 404:
                raise UserError(_('Central does not provide the native purchase receipt and shortage endpoints.')) from error
            if error.response is not None and error.response.status_code == 403:
                try:
                    body = error.response.json()
                except ValueError:
                    body = None
                if isinstance(body, dict) and body.get('code') == 'receipt_api_user_mismatch':
                    raise UserError(_(
                        'The branch API key belongs to a different account from the Purchase receipt API user '
                        'assigned to this replica on central. Ask your administrator to match the two accounts.'
                    )) from error
            if action in ('pending_shortage', 'confirm_shortage', 'shortage_confirmation'):
                raise UserError(_('Central could not confirm the shortage request. Check its status and try again.')) from error
            raise UserError(_('Central could not confirm the request. Refresh the pending receipts and try again.')) from error
        if response.get('store') != store.code:
            raise ValidationError(_('Invalid purchase receipt response.'))
        return response

    @api.model
    @api.readonly
    def pos_pending_purchase_receipt(self, store_id, session_token=False, cursor=0, direction='next', count_only=False):
        session, permissions = self._branch_stock_employee(store_id, session_token, 'allow_purchase_receipt_screen')
        store = session.store_id
        self._check_online_stock_ready(store)
        page = self._receipt_request(store, 'pending_purchase_receipt', {
            'cursor': cursor, 'direction': direction, 'count_only': count_only is True,
        })
        count = page.get('pending_count')
        if type(count) is not int or count < 0:
            raise ValidationError(_('Invalid purchase receipt response.'))
        if count_only is True:
            return {'pending_count': count}
        item = page.get('receipt')
        if item is not False:
            if (not isinstance(item, dict) or item.get('store') != store.code or type(item.get('cursor')) is not int
                    or not isinstance(item.get('lines'), list)
                    or item.get('revision') != digest({k: v for k, v in item.items() if k not in ('revision', 'cursor')})):
                raise ValidationError(_('Invalid purchase receipt response.'))
        return dict(page, can_approve=permissions['allow_purchase_receipt_approve'])

    @api.model
    def pos_approve_purchase_receipt(self, store_id, receipt_key, revision, session_token=False):
        session, permissions = self._branch_stock_employee(store_id, session_token, 'allow_purchase_receipt_screen')
        if not permissions['allow_purchase_receipt_approve']:
            raise AccessError(_('Your POS role does not allow purchase receipt approval.'))
        store = session.store_id
        self._check_online_stock_ready(store)
        response = self._receipt_request(store, 'approve_purchase_receipt', {
            'receipt_key': receipt_key, 'revision': revision, 'actor': self.env.user.login,
            'employee': session.employee_id.display_name,
        })
        if response.get('key') != receipt_key or response.get('state') not in ('received', 'already_received', 'changed', 'unavailable'):
            raise ValidationError(_('Invalid purchase receipt response.'))
        return response['state']

    @api.model
    @api.readonly
    def pos_pending_shortage(self, store_id, cursor=0, direction='next', count_only=False):
        store, access = self._shortage_context(store_id)
        if self.env['ab_sales_inventory']._offline_enabled():
            return self._local_shortage_page(store, access, cursor, direction, count_only)
        page = self._receipt_request(store, 'pending_shortage', {
            'cursor': cursor, 'direction': direction, 'count_only': count_only is True,
        })
        if type(page.get('pending_count')) is not int or page['pending_count'] < 0:
            raise ValidationError(_('Invalid shortage response.'))
        if not count_only and page.get('shortage') is not False:
            row = page.get('shortage')
            if (not isinstance(row, dict) or type(row.get('id')) is not int or not page.get('request_id')
                    or not row.get('revision') or not isinstance(row.get('batches'), list)):
                raise ValidationError(_('Invalid shortage response.'))
        return dict(page, can_confirm=access == 'receive')

    @api.model
    def pos_confirm_shortage(self, store_id, shortage_id, request_id, revision, source_id, quantity, note):
        store, _access = self._shortage_context(store_id, approve=True)
        if self.env['ab_sales_inventory']._offline_enabled():
            return self._local_issue_result(store, shortage_id, request_id, confirm=True)
        response = self._receipt_request(store, 'confirm_shortage', {
            'shortage_id': shortage_id, 'request_id': request_id, 'revision': revision,
            'source_id': source_id, 'quantity': quantity, 'note': note, 'actor': self.env.user.login,
        })
        if response.get('request_id') != request_id or response.get('state') not in ('issued', 'changed', 'refused'):
            raise ValidationError(_('Invalid shortage response.'))
        return response

    @api.model
    def pos_shortage_confirmation(self, store_id, shortage_id, request_id):
        store, _access = self._shortage_context(store_id, approve=True)
        if self.env['ab_sales_inventory']._offline_enabled():
            return self._local_issue_result(store, shortage_id, request_id)['state']
        response = self._receipt_request(store, 'shortage_confirmation', {
            'shortage_id': shortage_id, 'request_id': request_id, 'actor': self.env.user.login,
        })
        if response.get('request_id') != request_id or response.get('state') not in ('issued', 'unknown'):
            raise ValidationError(_('Invalid shortage response.'))
        return response['state']
