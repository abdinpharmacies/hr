"""Online-only branch POS receipt and shortage actions."""
from hashlib import sha256
import json

from odoo import api, models, _
from odoo.exceptions import AccessError, ValidationError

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
    def pos_approve_purchase_receipt(self, store_id, receipt_key, revision, session_token=False, deliver=False):
        session, permissions = self._branch_stock_employee(store_id, session_token, 'allow_purchase_receipt_screen')
        if not permissions['allow_purchase_receipt_approve']:
            raise AccessError(_('Your POS role does not allow purchase receipt approval.'))
        store = session.store_id
        self._check_online_stock_ready(store)
        method = 'deliver_purchase_receipt' if deliver else 'approve_purchase_receipt'
        response = self._receipt_request(store, method, {
            'receipt_key': receipt_key, 'revision': revision, 'actor': self.env.user.login,
            'employee': session.employee_id.display_name,
        })
        if response.get('key') != receipt_key or response.get('state') not in ('received', 'already_received', 'changed', 'unavailable', 'queued'):
            raise ValidationError(_('Invalid purchase receipt response.'))
        return response['state']
