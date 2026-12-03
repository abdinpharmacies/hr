import requests

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.translate import LazyTranslate


_lt = LazyTranslate(__name__)
TRANSFER_DENIALS = {
    'transfer_unavailable': _lt('Central Inventory Transfers is unavailable in the configured database.'),
    'transfer_auth': _lt('Central could not authorize the branch API key for this replica. The central server log records the failed check.'),
    'transfer_store_scope': _lt('This store is outside the inventory access granted to the API key for this replica.'),
    'transfer_no_ledger': _lt('Central has no native stock ledger enrolled for this store.'),
    'transfer_origin': _lt('The store ledger on central belongs to a different branch database identity.'),
    'transfer_enrollment': _lt('The central store ledger is unavailable for this replica. Check its assigned replica and opening status.'),
    'transfer_access': _lt('Central refused access to the requested transfer operation or document.'),
}

ACTION_ROLES = {
    'home': (), 'list': (), 'detail': (),
    'request': ('request',), 'cancel': ('request',),
    'dispatch': ('dispatch',), 'decline': ('dispatch',), 'batches': ('dispatch',),
    'receive': ('receive',), 'products': ('request', 'dispatch'),
}


class TransferAPI(models.AbstractModel):
    _name = 'ab_sales_transfer_api'
    _description = 'Live branch transfers'

    def _transfer_denial(self, response, store):
        try:
            body = response.json()
        except ValueError:
            message = _('The transfers endpoint returned HTTP 403 without a JSON response. Check the central URL and proxy access to the transfers endpoint.')
        else:
            code = body.get('code') if isinstance(body, dict) else None
            reason = TRANSFER_DENIALS.get(code) if isinstance(code, str) else None
            message = self.env._(reason) if reason else _(
                'The server returned HTTP 403 without a transfer reason. Check that the central transfer service is up to date.')
        replica = self.env['ab_replica_db'].get_current_from_config()
        return _('Central denied transfers for store %(store)s on replica %(serial)s. %(message)s',
                 store=store.code, serial=replica.db_serial, message=message)

    @api.model
    def call_transfer(self, store_id, action, data=None, key=None, session_token=False):
        session, permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
            store_id, session_token, 'allow_transfer_screen')
        if action not in ACTION_ROLES:
            raise ValidationError(_('Invalid transfer request.'))
        roles = {role for role in ('request', 'dispatch', 'receive')
                 if permissions.get('allow_transfer_' + role)}
        if ACTION_ROLES[action] and roles.isdisjoint(ACTION_ROLES[action]):
            raise AccessError(_('Transfer access is required for this branch.'))
        store = session.store_id
        journal = self.env['ab_branch_sync_operation']
        journal._check_enrolled_store(store)
        payload = {'origin': self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                   'store': store.code, 'action': action, 'key': key, 'data': data or {},
                   'lang': self.env.lang, 'actor': f'#{session.employee_id.id} {session.employee_id.display_name}'[:256]}
        try:
            response = journal._request('transfers', payload)
        except ValidationError as error:
            # Keep the same key when the transport cannot validate a reply.
            raise UserError(str(error)) from error
        except requests.HTTPError as error:
            if error.response.status_code == 422:
                raise ValidationError(error.response.json()['message']) from error
            if error.response.status_code == 403:
                raise AccessError(self._transfer_denial(error.response, store)) from error
            raise UserError(_('Central could not confirm the transfer. Refresh or retry the same confirmation.')) from error
        except requests.RequestException as error:
            raise UserError(_('Central could not confirm the transfer. Refresh or retry the same confirmation.')) from error
        if response.get('store') != store.code or 'result' not in response:
            raise UserError(_('Unexpected transfer response from central.'))
        result = response['result']
        if action == 'home':
            result['roles'] = sorted(roles.intersection(result['roles']))
        return result
