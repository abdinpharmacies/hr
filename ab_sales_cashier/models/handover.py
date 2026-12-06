from urllib.parse import urlsplit

import requests
from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

class HandoverAPI(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _wallet_session(self, store, token):
        if not token or 'ab_employee_access_sales_pos_api' not in self.env:
            raise AccessError(_('Sign in to the cashier for this store.'))
        self._require_cashier_access()
        self.env['ab_sales_backend']._check_store(store.id, cashier=True)
        session = self.env['ab_sales_backend']._check_employee_session(store, 'allow_cashier_screen', token=token)
        if (
            not session
            or session.store_id != store
            or not session.employee_id.active
            or not session.employee_id.accid
            or not session._get_pos_profile().pos_allow_login
        ):
            raise AccessError(_('An active cashier with a shared employee code is required.'))
        return session

    def _central_wallet_request(self, store, action, body):
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not replica or not replica.active or store not in replica.allowed_sales_store_ids or not store.code:
            raise AccessError(_('Store is not enrolled for this branch.'))
        client = inventory._offline_client()
        if not client:
            raise UserError(_('Configure the Central connection first.'))
        url = urlsplit(client.url)
        if url.scheme != 'https' and url.hostname not in ('127.0.0.1', 'localhost', '::1'):
            raise ValidationError(_('Use HTTPS for the Central cashier connection.'))
        try:
            response = requests.post(
                client.url + '/ab_sales_cashier/v1/handover/' + action,
                headers={
                    'Authorization': 'Bearer ' + client.key,
                    'X-Odoo-Database': client.database,
                    'X-Branch-Replica': str(client.replica_serial),
                },
                json=dict(body, origin=client.origin, store=store.code),
                timeout=(4, 30),
                allow_redirects=False,
            )
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or 'error' in result:
                raise ValueError
            return result
        except requests.HTTPError as exc:
            if exc.response.status_code == 425:
                raise UserError(
                    _('Payments are still synchronizing to Central. Retry handover after synchronization.')
                ) from None
            if exc.response.status_code == 403:
                raise AccessError(_('Central denied handover access for this branch.')) from None
            raise UserError(_('Central did not accept the handover. Refresh and retry.')) from None
        except (requests.RequestException, ValueError):
            raise UserError(_('Central is unavailable. Reopen handover to recover its status.')) from None

    @api.model
    def cashier_wallet_options(self, store_id, document_type, session_token=False, document_id=False):
        self._require_cashier_access()
        store = self._coerce_store(store_id=store_id, required=True)
        if not self.env['ab_sales_backend']._is_native(store.id):
            return {'split': False}
        self._wallet_session(store, session_token)
        if document_type == 'handover':
            return {'split': True}
        wallets = self.env['ab_sales_cashier_account']._operation_wallets(store, refund=document_type == 'return')
        self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        balances = self._balances(store)
        result = dict(split=True, wallets=[dict(id=w.id, name=w.name, cash=w.is_cash,
                      **({'balance': float(balances.get(w, 0))} if w.show_balance_to_cashier else {})) for w in wallets])
        if document_id:
            if document_type == 'return':
                record = self._get_cashier_return_header(store, document_id)
                if not record or not record.native_backend:
                    raise ValidationError(_('This E-Plus return cannot be paid from the native cash wallet.'))
                total = record.native_refund
            else:
                record = self._get_cashier_sale_header_from_odoo(store, document_id)
                if not record:
                    raise ValidationError(_('Invoice not found.'))
                total = record.native_totals['total_bill_net']
            result['due'] = (store.company_id.currency_id or self.env.company.currency_id).round(total)
        return result

    @api.model
    def cashier_save_split(
        self,
        invoice_id,
        allocations,
        request_id=None,
        store_id=None,
        wallet_id=None,
        document_type='sale',
        session_token=False,
    ):
        return self.with_context(cashier_allocations=allocations).save_pending_invoice(
            invoice_id,
            request_id=request_id,
            store_id=store_id,
            wallet_id=wallet_id,
            document_type=document_type,
            session_token=session_token,
        )
