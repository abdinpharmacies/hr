"""Read one pending central invoice at a time and acknowledge physical receipt online."""
import requests

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .operation import digest


class PurchaseReceiptPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _shortage_access(self, store):
        user = self.env.user
        if user.has_group('ab_sales.group_purchase_receiver') and store in user.sudo().inventory_store_ids:
            return 'receive'
        if user.has_group('ab_sales.group_ab_sales_manager'):
            return 'read'
        return False

    @api.model
    @api.readonly
    def pos_shortage_access(self, store_id):
        try:
            store = self.env['ab_sales_backend']._check_branch_store_access(store_id)
        except AccessError:
            return False
        return self._shortage_access(store)

    def _shortage_context(self, store_id, approve=False):
        store = self.env['ab_sales_backend']._check_branch_store_access(store_id)
        self.env['ab_branch_sync_operation']._check_enrolled_store(store)
        access = self._shortage_access(store)
        if not access or (approve and access != 'receive'):
            raise AccessError(_('Stock shortage access for this store is required.'))
        return store, access

    def _branch_stock_employee(self, store_id, session_token, screen):
        """Authorize the employee and the replica before any stock data leaves central."""
        store = self.env['ab_sales_backend']._check_branch_store_access(store_id)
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
        journal = self.env['ab_branch_sync_operation']
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        if action in ('pending_shortage', 'confirm_shortage'):
            values = dict(values, lang=self.env.lang)
        try:
            response = journal._request(action, dict(values, origin=origin, store=store.code))
        except requests.RequestException as error:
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
        self.env['ab_branch_sync_operation']._check_enrolled_store(store)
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
        self.env['ab_branch_sync_operation']._check_enrolled_store(store)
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
        response = self._receipt_request(store, 'confirm_shortage', {
            'shortage_id': shortage_id, 'request_id': request_id, 'revision': revision,
            'source_id': source_id, 'quantity': quantity, 'note': note, 'actor': self.env.user.login,
        })
        if response.get('request_id') != request_id or response.get('state') not in ('issued', 'changed', 'refused'):
            raise ValidationError(_('Invalid shortage response.'))
        return response

    @api.model
    @api.readonly
    def pos_shortage_confirmation(self, store_id, shortage_id, request_id):
        store, _access = self._shortage_context(store_id, approve=True)
        response = self._receipt_request(store, 'shortage_confirmation', {
            'shortage_id': shortage_id, 'request_id': request_id, 'actor': self.env.user.login,
        })
        if response.get('request_id') != request_id or response.get('state') not in ('issued', 'unknown'):
            raise ValidationError(_('Invalid shortage response.'))
        return response['state']
