import logging
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import requests
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)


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

    def _refresh_wallets(self, store):
        store._lock_stock_scope()
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        if cursor:
            cursor._check_destination()
        result = self._central_wallet_request(store, 'wallets', {})
        Wallet = self.env['ab_wallet'].sudo().with_context(active_test=False)
        assigned = Wallet.search(fields.Domain('store_ids', 'in', store.ids))
        incoming = result['wallets']
        if not isinstance(incoming, list) or len({w['reference'] for w in incoming}) != len(incoming):
            raise ValidationError(_('Invalid Central wallet catalog.'))
        seen = Wallet.browse()
        for w in incoming:
            key = str(UUID(w['reference']))
            row = Wallet.search(fields.Domain('reference', '=', key), limit=1)
            vals = {
                k: w[k]
                for k in (
                    'name',
                    'cash',
                    'allow_collection',
                    'allow_return',
                    'is_relay_account',
                    'show_balance_to_cashier',
                    'sequence',
                )
            }
            vals.update(active=True, store_ids=[fields.Command.link(store.id)])
            if row:
                row.write(vals)
            else:
                row = Wallet.create(dict(vals, reference=key))
            seen |= row
        for row in assigned - seen:
            row.write({'store_ids': [fields.Command.unlink(store.id)]})
        return True

    @api.model
    def cashier_wallet_options(self, store_id, document_type, session_token=False, document_id=False):
        self._require_cashier_access()
        store = self._coerce_store(store_id=store_id, required=True)
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        if not cursor:
            return {'split': False}
        self._wallet_session(store, session_token)
        wallets = (
            self.env['ab_wallet']
            .sudo()
            .search(
                fields.Domain('store_ids', 'in', store.ids)
                & fields.Domain('allow_return' if document_type == 'return' else 'allow_collection', '=', True)
            )
        )
        result = dict(split=True, wallets=[{'id': w.id, 'name': w.name, 'cash': w.cash} for w in wallets])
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

    def _handover_state(self, store_id, token):
        store = self._coerce_store(store_id=store_id, required=True)
        session = self._wallet_session(store, token)
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        if not cursor or cursor.destination != self.env['ab_sales_inventory']._offline_destination():
            raise AccessError(_('The drawer destination must match its enrolled Central.'))
        cursor._lock()
        if cursor.employee_id and cursor.employee_id != session.employee_id:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        return store, cursor, session.employee_id

    def _unhanded(self, store):
        return (
            self.env['ab_sales_payment']
            .sudo()
            .search(
                fields.Domain('store_id', '=', store.id)
                & fields.Domain('historical', '=', False)
                & fields.Domain('shift_reference', '=', False),
                order='id',
            )
        )

    def _acknowledge(self, store, cursor, result):
        if (
            result.get('reference') != cursor.reference
            or result.get('cutoff') != cursor.cutoff
            or not cursor.cutoff
        ):
            raise ValidationError(_('Handover confirmation does not match the prepared drawer.'))
        pending = self._unhanded(store)
        included = pending.filtered(lambda p: p.prepared_ref == cursor.reference)
        included.write({'shift_reference': cursor.reference, 'prepared_ref': False})
        cursor.write(
            dict(
                previous_ref=cursor.reference,
                previous_employee_id=cursor.employee_id.id,
                reference=str(uuid4()),
                cutoff=False,
                opened_at=fields.Datetime.now(),
                employee_id=(pending - included)[:1].employee_id.id,
            )
        )
        return result

    def _request_body(self, store, cursor, employee):
        pending = self._unhanded(store)
        if pending.filtered(lambda p: p.employee_id != employee):
            raise AccessError(_('Drawer contains payments from another cashier.'))
        currency = store.company_id.currency_id or self.env.company.currency_id
        return dict(
            reference=cursor.reference,
            previous=cursor.previous_ref,
            employee=employee.accid,
            currency=currency.name,
            opened_at=fields.Datetime.to_string(cursor.opened_at),
            events=pending._events(currency),
        )

    @api.model
    def cashier_prepare_handover(self, store_id, session_token):
        store, cursor, employee = self._handover_state(store_id, session_token)
        if cursor.cutoff:
            status = self._central_wallet_request(
                store, 'status', dict(reference=cursor.reference, employee=employee.accid)
            )
            if status.get('state') == 'closed':
                return self._acknowledge(store, cursor, status)
        result = self._central_wallet_request(store, 'prepare', self._request_body(store, cursor, employee))
        if (
            result.get('state') != 'prepared'
            or result.get('reference') != cursor.reference
            or not result.get('cutoff')
        ):
            raise ValidationError(_('Invalid Central handover response.'))
        self._unhanded(store).write({'prepared_ref': cursor.reference})
        cursor.write(dict(employee_id=employee.id, cutoff=result['cutoff']))
        result['has_previous'] = cursor.previous_employee_id == employee
        return result

    @api.model
    def cashier_last_handover(self, store_id, session_token):
        store = self._coerce_store(store_id=store_id, required=True)
        employee = self._wallet_session(store, session_token).employee_id
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        if not cursor or employee != cursor.previous_employee_id:
            raise AccessError(_('Handover access denied.'))
        cursor._check_destination()
        return self._central_wallet_request(
            store, 'status', dict(reference=cursor.previous_ref, employee=employee.accid)
        )

    @api.model
    def cashier_confirm_handover(self, store_id, session_token, reference, cutoff, declarations):
        store, cursor, employee = self._handover_state(store_id, session_token)
        if reference == cursor.previous_ref:
            return self._central_wallet_request(
                store, 'status', dict(reference=reference, employee=employee.accid)
            )
        if reference != cursor.reference or cutoff != cursor.cutoff or not cutoff:
            raise ValidationError(_('Refresh the drawer before confirming.'))
        body = self._request_body(store, cursor, employee)
        result = self._central_wallet_request(
            store, 'confirm', dict(body, cutoff=cutoff, declarations=declarations)
        )
        if result.get('state') != 'closed':
            raise ValidationError(_('Invalid Central handover response.'))
        return self._acknowledge(store, cursor, result)


class CloseWizard(models.TransientModel):
    _inherit = 'ab_sales_cashier_close_wizard'

    def action_confirm_close(self):
        self.ensure_one()
        if self.env['ab_cashier_handover_cursor']._for_store(self.store_id):
            raise UserError(_('Use online drawer handover for this store.'))
        return super().action_confirm_close()


class WalletReplication(models.AbstractModel):
    _inherit = 'ab_odoo_replication'

    def replicate_model(self, model_name, *args, **kwargs):
        result = super().replicate_model(model_name, *args, **kwargs)
        if model_name == 'ab_store' and self.env.su:
            stores = self.env['ab_sales_inventory']._offline_replica().allowed_sales_store_ids
            for store in stores:
                try:
                    with self.env.cr.savepoint():
                        self.env['ab_sales_cashier_api']._refresh_wallets(store)
                except (UserError, ValueError, KeyError):
                    _logger.warning('Cashier wallet catalog was not refreshed for store %s.', store.id)
        return result
