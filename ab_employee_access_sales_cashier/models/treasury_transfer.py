from uuid import UUID

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.ab_sales_cashier.models.journal import amount


class POSRole(models.Model):
    _inherit = 'ab_employee_access_sales_role'

    allow_treasury_to_central = fields.Boolean(
        string='Allow Treasury Transfer to Central', groups='base.group_system', copy=False,
    )


class EmployeeAccess(models.Model):
    _inherit = 'ab_employee_access'

    def _can_transfer_treasury_to_central(self):
        self.ensure_one()
        role = self.sudo().pos_role_id
        return bool(role and role.active and role.allow_treasury_to_central)


class CashierAPI(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _treasury_transfer_session(self, store_id, session_token):
        store = self._coerce_store(store_id=store_id, required=True)
        session = self._wallet_session(store, session_token)
        profile = session._get_pos_profile().sudo()
        if not profile or not profile._can_transfer_treasury_to_central():
            raise AccessError(_('You are not allowed to transfer treasury funds to Central.'))
        self.env['ab_sales_cashier_header']._check_drawer_store(store)
        return store, session.employee_id

    @api.model
    def cashier_treasury_transfer_options(self, store_id, session_token):
        store, _employee = self._treasury_transfer_session(store_id, session_token)
        accounts = self.env['ab_sales_cashier_account'].sudo()
        accounts = accounts.search(accounts._store_domain(store)
                                   & fields.Domain('account_type', 'in', ('treasury', 'central')))
        balances = self._balances(store)
        currency = store.company_id.currency_id or self.env.company.currency_id
        options = []
        for account in accounts:
            option = dict(reference=account.reference, name=account.name, kind=account.account_type)
            if account.account_type == 'treasury':
                option.update(balance=float(balances.get(account, 0)), currency=currency.name)
            options.append(option)
        return options

    @api.model
    def cashier_transfer_treasury_to_central(self, store_id, session_token, reference, treasury, central, value):
        store, employee = self._treasury_transfer_session(store_id, session_token)
        try:
            if any(not isinstance(token, str) or str(UUID(token)) != token
                   for token in (reference, treasury, central)):
                raise ValueError
        except ValueError:
            raise ValidationError(_('Invalid treasury transfer.')) from None
        value = amount(value)
        if value <= 0 or treasury == central or not employee.accid:
            raise ValidationError(_('Invalid treasury transfer.'))

        store._sales_ledger_lock()
        Account = self.env['ab_sales_cashier_account'].sudo().with_context(active_test=False)
        accounts = Account.search(Account._store_domain(store)
                                  & fields.Domain('reference', 'in', [treasury, central]))
        source = accounts.filtered(lambda a: a.reference == treasury and a.account_type == 'treasury')
        destination = accounts.filtered(lambda a: a.reference == central and a.account_type == 'central')
        if not source or not destination:
            raise UserError(_('The cashier accounts have changed. Refresh their configuration before retrying the same transfer.'))
        journal = self.env['ab_sales_cashier_header'].sudo().with_context({})
        previous = journal.search(fields.Domain('reference', '=', reference), limit=1)
        if previous:
            expected = {(source.id, -value), (destination.id, value)}
            if (previous.entry_type != 'treasury_to_central' or previous.state != 'posted'
                    or previous.store_id != store or previous.employee_id != employee
                    or len(previous.line_ids) != 2
                    or {(line.account_id.id, amount(line.amount)) for line in previous.line_ids} != expected):
                raise ValidationError(_('Invalid treasury transfer.'))
            return {'state': 'received', 'reference': reference}

        payload = dict(reference=reference, treasury=source.id, central=destination.id,
                       employee=employee.accid, amount=f'{value:.2f}')
        inventory = self.env['ab_sales_inventory']
        try:
            result = inventory._branch_sync_rpc('cashier.treasury.transfer', store.code, payload)
        except (requests.RequestException, ValueError, UserError):
            raise UserError(_('Central could not confirm the transfer. Retry the same transfer.')) from None
        if result.get('reference') != reference:
            raise UserError(_('Central could not confirm the transfer. Retry the same transfer.'))
        if result.get('state') in ('insufficient', 'invalid_accounts'):
            return {'state': result['state']}
        posted_at = fields.Datetime.to_datetime(result.get('posted_at'))
        if result.get('state') != 'received' or not posted_at:
            raise UserError(_('Central could not confirm the transfer. Retry the same transfer.'))
        entry = journal.create({
            'reference': reference, 'entry_type': 'treasury_to_central', 'shift_serial': 0,
            'origin_uuid': inventory._sales_stock_client().origin, 'store_id': store.id,
            'employee_id': employee.id, 'posted_by': self.env.uid, 'payment_date': posted_at,
            'line_ids': [
                fields.Command.create(dict(account_id=source.id, line_type='transfer',
                                           amount=-value, pair_reference=reference)),
                fields.Command.create(dict(account_id=destination.id, line_type='transfer',
                                           amount=value, pair_reference=reference)),
            ],
        })
        entry.write({'state': 'posted', 'posted_at': posted_at})
        entry._write_transport_metadata({'sync_state': 'received'})
        return {'state': 'received', 'reference': reference}
