from urllib.parse import urlsplit

import requests
from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

class HandoverAPI(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _wallet_session(self, store, token, *, document_type=None):
        if not token or 'ab_employee_access_sales_pos_api' not in self.env:
            raise AccessError(_('Sign in to the cashier for this store.'))
        # In PIN mode, the store-bound session below authorizes the employee's cashier role.
        if document_type in ('sale', 'return') or self._cashier_requires_pin_login():
            self._require_cashier_entry_access()
        else:
            self._require_cashier_access()
        session = self._stock_cashier_session(store, token)
        if (
            not session
            or session.store_id != store
            or not session.employee_id.active
            or not session._get_pos_profile().pos_allow_login
        ):
            raise AccessError(_('Sign in to the cashier for this store.'))
        return session

    def _send_central_wallet_request(self, store, action, body):
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not replica or not replica.active or store not in replica.allowed_sales_store_ids or not store.code:
            raise AccessError(_('Store is not enrolled for this branch.'))
        client = inventory._sales_stock_client()
        if not client:
            raise UserError(_('Configure the Central connection first.'))
        url = urlsplit(client.url)
        if url.scheme != 'https' and url.hostname not in ('127.0.0.1', 'localhost', '::1'):
            raise ValidationError(_('Use HTTPS for the Central cashier connection.'))
        response = requests.post(
            client.url + '/ab_sales_cashier/v1/handover/' + action,
            headers={
                'Authorization': 'Bearer ' + client.key,
                'X-Odoo-Database': client.database,
                'X-Branch-Replica': str(client.replica_serial),
            },
            json=dict(body, origin=client.origin, store=store.code),
            timeout=(4, 8),
            allow_redirects=False,
        )
        response.raise_for_status()
        result = response.json()
        if not 200 <= response.status_code < 300 or not isinstance(result, dict) or 'error' in result:
            raise ValueError
        return result

    def _central_wallet_request(self, store, action, body):
        try:
            return self._send_central_wallet_request(store, action, body)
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
        self._require_cashier_entry_access()
        document_type = self._normalize_document_type(document_type) if document_type != 'handover' else document_type
        store = self._coerce_store(store_id=store_id, required=True)
        self._wallet_session(store, session_token, document_type=document_type)
        if document_type == 'handover':
            return {}
        result = {}
        if document_id:
            if document_type == 'return':
                record = self._journal_refund_header(store, document_id)
                total = record._posted_sync_amount()
            else:
                record = self._get_cashier_sale_header_from_odoo(store, document_id)
                if not record:
                    raise ValidationError(_('Invoice not found.'))
                total = record._posted_sync_amount()
            result['due'] = (store.company_id.currency_id or self.env.company.currency_id).round(total)
        wallets = self.env['ab_sales_cashier_account']._operation_wallets(store, refund=document_type == 'return')
        balances = self._balances(store)
        result['wallets'] = [dict(id=w.id, name=w.name, cash=w.is_cash,
                            **({'balance': float(balances.get(w, 0))} if w.show_balance_to_cashier else {}))
                            for w in wallets]
        return result

    @api.model
    def cashier_save_split(
        self,
        invoice_id,
        allocations,
        request_id=None,
        store_id=None,
        document_type='sale',
        session_token=False,
    ):
        self._require_cashier_entry_access()
        document_type = self._normalize_document_type(document_type)
        invoice_id = self._safe_int(invoice_id)
        if invoice_id <= 0:
            raise UserError(_('Invalid invoice id.'))
        _session, _profile, store = self._resolve_cashier_context(session_token=session_token, store_id=store_id)
        refund = self._journal_refund_header(store, invoice_id) if document_type == 'return' else False
        sale = refund._origin_sale() if refund else self._get_cashier_sale_header_from_odoo(store, invoice_id)
        if not sale:
            raise ValidationError(_('Invoice not found.'))
        journal = self.env['ab_sales_cashier_header'].with_context(
            cashier_allocations=allocations, native_cashier_session_token=session_token)
        entry_id, created = journal._settle(sale, refund)
        entry = journal.sudo().browse(entry_id)
        document = refund or sale
        return {
            'status': 'saved' if created else 'already_saved',
            'invoice_id': invoice_id,
            'request_id': request_id or '',
            'store_id': store.id,
            'document_type': document_type,
            'collected_amount': document._posted_sync_amount(),
            'stock_sync_state': entry.sync_state,
            'stock_outstanding': bool(not refund and sale.without_stock_json),
        }
