import requests

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class TransferAPI(models.AbstractModel):
    _name = 'ab_sales_transfer_api'
    _description = 'Live branch transfers'

    @api.model
    def call_transfer(self, store_id, action, data=None, key=None, session_token=False):
        session, permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
            store_id, session_token, 'allow_transfer_screen')
        roles = {role for role in ('request', 'dispatch', 'receive') if permissions['allow_transfer_' + role]}
        required = {'request': {'request'}, 'cancel': {'request'}, 'dispatch': {'dispatch'},
                    'decline': {'dispatch'}, 'receive': {'receive'}, 'batches': {'dispatch'},
                    'products': {'request', 'dispatch'}, 'home': set(), 'list': set(), 'detail': set()}
        if action not in required or (required[action] and roles.isdisjoint(required[action])):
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
                raise AccessError(_('Check the central transfer API user, roles and enrolled branch.')) from error
            raise UserError(_('Central could not confirm the transfer. Refresh or retry the same confirmation.')) from error
        except requests.RequestException as error:
            raise UserError(_('Central could not confirm the transfer. Refresh or retry the same confirmation.')) from error
        if response.get('store') != store.code or 'result' not in response:
            raise UserError(_('Unexpected transfer response from central.'))
        result = response['result']
        if action == 'home':
            result['roles'] = sorted(set(roles).intersection(result['roles']))
        return result
