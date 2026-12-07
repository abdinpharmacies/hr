from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .journal import amount


class Cursor(models.Model):
    _inherit = 'ab_cashier_handover_cursor'

    shift_serial = fields.Integer(default=1, required=True)
    last_entry_serial = fields.Integer()
    pending_handover_id = fields.Many2one('ab_sales_cashier_header', ondelete='restrict')
    previous_handover_ref = fields.Char(default='initial')

    def _journal_cursor(self, store, opening=False):
        store.ensure_one()
        store._sales_ledger_lock()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or store not in replica.allowed_sales_store_ids:
            raise AccessError(_('Store is not enrolled for this branch.'))
        # Do not let UI-supplied default_* or active_test context populate ledger rows.
        Cursor = self.with_context({}).sudo()
        cursor = Cursor._for_store(store)
        if cursor and cursor.cutoff:
            raise ValidationError(_('Resolve the pending legacy handover before starting the journal.'))
        if (not opening and not cursor.last_entry_serial and not cursor.pending_handover_id
                and 'ab_sales_native_payment' in self.env and 'ab_sales_native_cash_balance' in self.env):
            domain = fields.Domain('store_id', '=', store.id)
            if self.env['ab_sales_native_payment'].sudo().search_count(domain, limit=1) or self.env[
                'ab_sales_native_cash_balance'
            ].sudo().search_count(domain & fields.Domain('amount', '!=', 0), limit=1):
                raise ValidationError(_('Post the verified migration opening for this store first.'))
        if 'ab_sales_cash_drawer' in self.env and self.env['ab_sales_cash_drawer']._for_store(store):
            raise ValidationError(_('This store cannot switch handover workflows.'))
        if not cursor:
            if not inventory._sales_stock_client():
                raise ValidationError(_('Configure the Central connection first.'))
            cursor = Cursor.create(dict(store_id=store.id, destination=inventory._offline_destination()))
        cursor._lock()
        return cursor

    def _entry(self, kind, employee, **vals):
        return (
            self.env['ab_sales_cashier_header']
            .sudo()
            .create(
                dict(
                    origin_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                    shift_serial=self.shift_serial,
                    store_id=self.store_id.id,
                    entry_type=kind,
                    employee_id=employee,
                    **vals,
                )
            )
        )

    def _post(self, entry, user_id):
        self.last_entry_serial += 1
        entry.write(
            dict(
                state='posted',
                entry_serial=self.last_entry_serial,
                posted_by=user_id,
                posted_at=fields.Datetime.now(),
            )
        )


class JournalSettlement(models.Model):
    _inherit = 'ab_sales_cashier_header'

    def _settle(self, sale, return_header=False):
        store = sale.store_id
        session = self.env['ab_sales_cashier_api']._wallet_session(
            store, self.env.context.get('native_cashier_session_token')
        )
        document = return_header or sale
        sale.check_access('read')
        document.check_access('read')
        document.lock_for_update(allow_referencing=True)
        document.invalidate_recordset()
        key = 'return_id' if return_header else 'sale_id'
        kind = 'refund' if return_header else 'payment'
        existing = self.sudo().search([(key, '=', document.id), ('entry_type', '=', kind)], limit=1)
        if existing:
            return existing.id, False
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        if cursor.pending_handover_id:
            raise ValidationError(_('Complete the pending handover before posting another payment.'))
        if cursor.employee_id and cursor.employee_id != session.employee_id:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        ready = (document.status == 'pending' and document.sync_state == 'received'
                 if return_header else sale._can_settle_sales_stock())
        if not ready or not sale.sales_stock_sale:
            raise ValidationError(_('Only submitted pending native documents can be settled.'))
        if return_header:
            if not return_header.sales_stock_return:
                raise ValidationError(_('This historical return cannot be refunded through the cashier journal.'))
            if return_header.origin_header_id != sale.id or return_header.store_id != store:
                raise ValidationError(_('The refund and original invoice must belong to the same store.'))
            if sale.status != 'saved':
                raise ValidationError(_('The original invoice must be settled before issuing a refund.'))
        accounts = self.env['ab_sales_cashier_account']._operation_wallets(store, bool(return_header))
        rows = self.env.context.get('cashier_allocations')
        if not isinstance(rows, list) or len(rows) > 200:
            raise ValidationError(_('Enter the wallet allocation for this bill.'))
        values = {}
        for row in rows:
            if (
                not isinstance(row, dict)
                or type(row.get('wallet_id')) is not int
                or row['wallet_id'] not in accounts.ids
            ):
                raise ValidationError(_('Invalid wallet allocation.'))
            value = amount(row.get('amount'))
            if value <= 0 or row['wallet_id'] in values:
                raise ValidationError(_('Invalid wallet allocation.'))
            values[row['wallet_id']] = value
        due = amount(document.sudo().sync_json['events'][0]['payload']['amount'])
        if sum(values.values()) != due:
            raise ValidationError(_('Wallet amounts must equal the bill total.'))
        h = cursor._entry(
            kind,
            session.employee_id.id,
            **{key: document.id},
            line_ids=[
                fields.Command.create(dict(account_id=k, line_type=kind, amount=-v if return_header else v))
                for k, v in values.items()
            ],
        )
        cursor._post(h, self.env.uid)
        cursor.employee_id = session.employee_id
        # A validated journal entry may settle this document, but the cashier
        # must still be unable to edit pending or saved invoices directly.
        document = document.sudo()
        if return_header:
            document._sales_stock_refunded()
        else:
            document._sales_stock_settled()
        return h.id, True


class Sale(models.Model):
    _inherit = 'ab_sales_header'

    def action_cancel_sales_stock(self):
        if self.env['ab_sales_cashier_header'].sudo().search_count([('sale_id', 'in', self.ids)], limit=1):
            raise ValidationError(_('A collected invoice cannot be cancelled. Use the return workflow.'))
        return super().action_cancel_sales_stock()


class Wizard(models.Model):
    _name = 'ab_sales_cashier_handover_wizard'
    _description = 'Cashier Handover Record'
    _rec_name = 'store_id'

    header_id = fields.Many2one('ab_sales_cashier_header', readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    employee_id = fields.Many2one(related='header_id.employee_id', store=True)
    shift_serial = fields.Integer(related='header_id.shift_serial', store=True)
    notes = fields.Char()
    line_ids = fields.One2many('ab_sales_cashier_handover_wizard_line', 'wizard_id')
    _header_unique = models.Constraint('UNIQUE(header_id)', 'Duplicate handover record.')

    def write(self, vals):
        if not self.env.su and (self.header_id or 'header_id' in vals):
            raise AccessError(_('Handover access denied.'))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(v.get('header_id') for v in vals_list):
            raise AccessError(_('Handover access denied.'))
        return super().create(vals_list)

    def action_post_opening(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Handover access denied.'))
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(self.store_id, opening=True)
        if self.header_id or cursor.last_entry_serial or cursor.pending_handover_id or not self.line_ids:
            raise ValidationError(_('Opening balances can only be posted before the first journal entry.'))
        accounts = self.env['ab_sales_cashier_account']
        eligible = accounts.sudo().search(accounts._store_domain(self.store_id))
        rows = self.line_ids
        if (
            len(rows.account_id) != len(rows)
            or rows.account_id - eligible
            or any(r.row_type != 'count' or not r.count_entered for r in rows)
        ):
            raise ValidationError(_('Enter a verified opening for each selected account.'))
        h = cursor._entry(
            'opening',
            False,
            notes=self.notes,
            line_ids=[
                fields.Command.create(
                    dict(account_id=r.account_id.id, amount=amount(r.amount), line_type='opening', notes=r.notes)
                )
                for r in rows
            ],
        )
        cursor._post(h, self.env.uid)
        self.sudo().header_id = h
        return {'type': 'ir.actions.act_window_close'}


class WizardLine(models.Model):
    _name = 'ab_sales_cashier_handover_wizard_line'
    _description = 'Cashier Handover Input'
    wizard_id = fields.Many2one('ab_sales_cashier_handover_wizard', required=True, index=True, ondelete='restrict')
    row_type = fields.Selection([('count', 'Count'), ('transfer', 'Transfer')], required=True, default='count')
    account_id = fields.Many2one('ab_sales_cashier_account', required=True, ondelete='restrict')
    to_account_id = fields.Many2one('ab_sales_cashier_account', ondelete='restrict')
    amount = fields.Float(digits=(18, 3))
    count_entered = fields.Boolean()
    notes = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        if (
            not self.env.su
            and self.env['ab_sales_cashier_handover_wizard'].browse([v['wizard_id'] for v in vals_list]).header_id
        ):
            raise AccessError(_('Handover access denied.'))
        for vals in vals_list:
            amount(vals.get('amount', 0))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and ('wizard_id' in vals or self.wizard_id.header_id):
            raise AccessError(_('Handover access denied.'))
        if 'amount' in vals:
            amount(vals['amount'])
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_input(self):
        if not self.env.su and self.wizard_id.header_id:
            raise AccessError(_('Handover access denied.'))


class JournalHandover(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _drawer(self, store_id, token):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, token).employee_id
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        if cursor.employee_id and cursor.employee_id != emp:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        return cursor, emp

    def _balances(self, store):
        groups = (
            self.env['ab_sales_cashier_line']
            .sudo()
            ._read_group(
                [('store_id', '=', store.id), ('header_id.state', '=', 'posted')], ['account_id'], ['amount:sum']
            )
        )
        return {account: amount(round(total, 2)) for account, total in groups}

    def _count_accounts(self, store, balances):
        Account = self.env['ab_sales_cashier_account'].sudo()
        active = Account.with_context(active_test=True).search(Account._store_domain(store))
        wallets = active.filtered(lambda a: a.account_type in ('cash', 'wallet'))
        for account, value in balances.items():
            if value and account.account_type in ('cash', 'wallet'):
                wallets |= account
        return wallets, active.filtered(lambda a: a.account_type == 'treasury')

    @api.model
    def cashier_prepare_handover(self, store_id, session_token):
        cursor, emp = self._drawer(store_id, session_token)
        if cursor.pending_handover_id:
            return self._deliver(cursor, emp)
        balances = self._balances(cursor.store_id)
        wallets, relays = self._count_accounts(cursor.store_id, balances)
        if not wallets:
            self.env['ab_sales_cashier_account']._operation_wallets(cursor.store_id)
        Wizard = self.env['ab_sales_cashier_handover_wizard'].with_context({}).sudo()
        wizard = Wizard.search([('header_id.reference', '=', cursor.reference)], limit=1)
        if not wizard:
            h = cursor._entry(
                'handover',
                emp.id,
                reference=cursor.reference,
                previous_handover_ref=cursor.previous_handover_ref,
                cutoff_entry_serial=cursor.last_entry_serial,
            )
            wizard = Wizard.create(dict(header_id=h.id, store_id=cursor.store_id.id))
        if wizard.employee_id != emp or wizard.header_id.cutoff_entry_serial != cursor.last_entry_serial:
            wizard.sudo().line_ids.unlink()
            wizard.write({'notes': False})
            wizard.header_id.write(dict(employee_id=emp.id, cutoff_entry_serial=cursor.last_entry_serial))
        counts = {r.account_id.id: r for r in wizard.line_ids if r.row_type == 'count'}
        transfers = defaultdict(list)
        for r in wizard.line_ids.filtered(lambda l: l.row_type == 'transfer'):
            transfers[r.account_id.id].append(
                dict(wallet=r.to_account_id.reference, amount=r.amount, purpose=r.notes or '')
            )
        # No expected amount is included, including for electronically settled wallets.
        return dict(
            reference=cursor.reference,
            cutoff=str(cursor.last_entry_serial),
            state='prepared',
            notes=wizard.notes,
            previous=(
                cursor.previous_handover_ref
                if cursor.previous_employee_id == emp and cursor.previous_handover_ref != 'initial'
                else False
            ),
            lines=[
                dict(
                    wallet=w.reference,
                    name=w.name,
                    cash=w.is_cash,
                    amount=counts[w.id].amount if w.id in counts and counts[w.id].count_entered else None,
                    transfers=transfers[w.id],
                )
                for w in wallets
            ],
            relays=[dict(wallet=r.reference, name=r.name) for r in relays],
        )

    @api.model
    def cashier_stage_handover(
        self, store_id, session_token, reference, cutoff, declarations, notes=False, draft=False
    ):
        cursor, emp = self._drawer(store_id, session_token)
        if reference == cursor.previous_handover_ref and cursor.previous_employee_id == emp:
            return True
        if reference != cursor.reference or str(cursor.last_entry_serial) != cutoff:
            raise ValidationError(_('Refresh the drawer before confirming.'))
        if cursor.pending_handover_id:
            return True
        wizard = (
            self.env['ab_sales_cashier_handover_wizard']
            .with_context({})
            .sudo()
            .search([('header_id.reference', '=', reference)])
        )
        if (
            not wizard
            or wizard.employee_id != emp
            or wizard.header_id.cutoff_entry_serial != cursor.last_entry_serial
        ):
            raise ValidationError(_('Refresh the drawer before confirming.'))
        balances = self._balances(cursor.store_id)
        wallets, relays = self._count_accounts(cursor.store_id, balances)
        if (
            not wallets
            or not isinstance(declarations, dict)
            or set(declarations) != set(wallets.mapped('reference'))
        ):
            raise ValidationError(_('Enter a counted amount for each wallet.'))
        by_ref = {r.reference: r for r in relays}
        adjust, inputs = [], []

        def pair(source, dest, value, kind, note=False):
            ref = str(uuid4())
            for account, signed in ((source, -value), (dest, value)):
                adjust.append(
                    fields.Command.create(
                        dict(account_id=account.id, amount=signed, line_type=kind, pair_reference=ref, notes=note)
                    )
                )

        Account = self.env['ab_sales_cashier_account'].sudo()
        short = Account.with_context(active_test=True).search(
            Account._store_domain(cursor.store_id) & fields.Domain('account_type', '=', 'short_over')
        )
        for wallet in wallets:
            row = declarations[wallet.reference]
            if not isinstance(row, dict):
                raise ValidationError(_('Invalid wallet allocation.'))
            entered = row.get('amount') not in ('', None)
            declared = amount(row['amount']) if entered or not draft else Decimal(0)
            transfers = row.get('transfers', [])
            if (wallet.is_cash and declared < 0) or not isinstance(transfers, list) or len(transfers) > 200:
                raise ValidationError(_('Invalid wallet allocation.'))
            inputs.append(
                fields.Command.create(
                    dict(row_type='count', account_id=wallet.id, amount=declared, count_entered=entered)
                )
            )
            delta = declared - balances.get(wallet, 0)
            if delta and not draft:
                if len(short) != 1:
                    raise ValidationError(_('Configure exactly one Short/Over account for this store.'))
                pair(short, wallet, delta, 'variance')
            transferred = Decimal(0)
            for t in transfers:
                dest = by_ref.get(t['wallet'])
                value = amount(t['amount'])
                if not dest or value <= 0 or (not draft and transferred + value > declared):
                    raise ValidationError(_('Invalid wallet allocation.'))
                transferred += value
                pair(wallet, dest, value, 'transfer', t.get('purpose'))
                inputs.append(
                    fields.Command.create(
                        dict(
                            row_type='transfer',
                            account_id=wallet.id,
                            to_account_id=dest.id,
                            amount=value,
                            notes=t.get('purpose'),
                        )
                    )
                )
        wizard.line_ids.unlink()
        wizard.write(dict(notes=notes, line_ids=inputs))
        if draft:
            return True
        h = wizard.header_id
        h.write(dict(notes=notes, line_ids=adjust))
        cursor.write(dict(pending_handover_id=h.id, employee_id=emp.id))
        return True  # This RPC commits before a separate RPC attempts delivery.

    def _deliver(self, cursor, emp):
        h = cursor.pending_handover_id
        entries = (
            self.env['ab_sales_cashier_header']
            .sudo()
            .search(
                [
                    ('store_id', '=', h.store_id.id),
                    ('state', '=', 'posted'),
                    ('shift_serial', '=', h.shift_serial),
                    ('entry_serial', '<=', h.cutoff_entry_serial),
                    ('handover_id', '=', False),
                    ('entry_type', '!=', 'handover'),
                ]
            )
        )
        totals = defaultdict(Decimal)
        for line in entries.line_ids | h.line_ids:
            totals[line.account_id.reference] += amount(line.amount)
        result = self._central_wallet_request(
            h.store_id,
            'confirm',
            dict(
                schema='journal-1',
                reference=h.reference,
                previous=h.previous_handover_ref,
                employee=emp.accid,
                shift_serial=h.shift_serial,
                entry_serial=h.cutoff_entry_serial + 1,
                cutoff=h.cutoff_entry_serial,
                payment_date=fields.Datetime.to_string(h.payment_date),
                totals={key: str(value) for key, value in totals.items()},
            ),
        )
        if result != dict(state='closed', reference=h.reference, shift_serial=h.shift_serial):
            raise ValidationError(_('Invalid Central handover response.'))
        cursor._post(h, self.env.uid)
        entries._acknowledge(h)
        cursor.write(
            dict(
                pending_handover_id=False,
                employee_id=False,
                reference=str(uuid4()),
                previous_employee_id=emp.id,
                previous_handover_ref=h.reference,
                shift_serial=h.shift_serial + 1,
            )
        )
        return self._journal_result(h)

    def _journal_result(self, h):
        wizard = self.env['ab_sales_cashier_handover_wizard'].sudo().search([('header_id', '=', h.id)])
        variance, transferred = defaultdict(Decimal), defaultdict(Decimal)
        for l in h.line_ids:
            if l.line_type == 'variance':
                variance[l.account_id] += amount(l.amount)
            if l.line_type == 'transfer':
                transferred[l.account_id] += amount(l.amount)
        lines = [
            dict(
                wallet=r.account_id.reference,
                name=r.account_id.name,
                declared=r.amount,
                expected=float(amount(r.amount) - variance[r.account_id]),
                difference=float(-variance[r.account_id]),
                carry=float(amount(r.amount) + transferred[r.account_id]),
            )
            for r in wizard.line_ids
            if r.row_type == 'count'
        ]
        return dict(state='closed', reference=h.reference, lines=lines)

    @api.model
    def cashier_confirm_handover(self, store_id, session_token, reference):
        cursor, emp = self._drawer(store_id, session_token)
        if reference == cursor.previous_handover_ref and cursor.previous_employee_id == emp:
            h = (
                self.env['ab_sales_cashier_header']
                .sudo()
                .search(
                    [
                        ('reference', '=', reference),
                        ('store_id', '=', store_id),
                        ('employee_id', '=', emp.id),
                        ('entry_type', '=', 'handover'),
                        ('state', '=', 'posted'),
                    ],
                    limit=1,
                )
            )
            if h:
                return self._journal_result(h)
        if not cursor.pending_handover_id or reference != cursor.pending_handover_id.reference:
            raise ValidationError(_('Refresh the drawer before confirming.'))
        return self._deliver(cursor, emp)
