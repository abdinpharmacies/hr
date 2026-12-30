from collections import defaultdict
from decimal import Decimal

from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from odoo.addons.ab_sales_cashier.models.journal import amount


class CashierAccount(models.Model):
    _inherit = 'ab_sales_cashier_account'

    def _report_payment_category(self):
        self.ensure_one()
        if self.account_type == 'cash':
            return 'cash'
        if self.account_type != 'wallet':
            return False
        if self.close_report_category:
            return self.close_report_category
        label = ' '.join((self.name or '').casefold().split())
        aliases = {'visa': 'visa', 'فيزا': 'visa', 'wallet': 'wallet', 'محفظة': 'wallet', 'محفظه': 'wallet'}
        return aliases.get(label)

    close_report_category = fields.Selection(
        [('visa', 'Visa'), ('wallet', 'Wallet')], string='Close Report Category',
        help='Classify noncash payment accounts for the shift report. Cash accounts are classified automatically.',
    )


class CashierCloseReporting(models.Model):
    _inherit = 'ab_sales_cashier_header'

    report_account_details = fields.Html(compute='_compute_close_totals', string='Account Details', sanitize=True)
    report_ready = fields.Boolean(compute='_compute_close_totals', string='Report Ready')
    report_warning = fields.Char(compute='_compute_close_totals', string='Report Warning')
    cash_expected = fields.Float(compute='_compute_close_totals', string='Expected Cash', digits=(18, 2))
    cash_declared = fields.Float(compute='_compute_close_totals', string='Declared Cash', digits=(18, 2))
    cash_difference = fields.Float(compute='_compute_close_totals', string='Cash Difference', digits=(18, 2))
    visa_expected = fields.Float(compute='_compute_close_totals', string='Expected Visa', digits=(18, 2))
    visa_declared = fields.Float(compute='_compute_close_totals', string='Declared Visa', digits=(18, 2))
    visa_difference = fields.Float(compute='_compute_close_totals', string='Visa Difference', digits=(18, 2))
    wallet_expected = fields.Float(compute='_compute_close_totals', string='Expected Wallet', digits=(18, 2))
    wallet_declared = fields.Float(compute='_compute_close_totals', string='Declared Wallet', digits=(18, 2))
    wallet_difference = fields.Float(compute='_compute_close_totals', string='Wallet Difference', digits=(18, 2))
    total_difference = fields.Float(compute='_compute_close_totals', string='Total Difference', digits=(18, 2))
    cash_available = fields.Boolean(compute='_compute_close_totals', string='Cash Amounts Available')
    cash_sales = fields.Float(compute='_compute_close_totals', string='Incoming Sales Cash', digits=(18, 2))
    visa_available = fields.Boolean(compute='_compute_close_totals', string='Visa Amounts Available')
    visa_sales = fields.Float(compute='_compute_close_totals', string='Incoming Sales Visa', digits=(18, 2))
    wallet_available = fields.Boolean(compute='_compute_close_totals', string='Wallet Amounts Available')
    wallet_sales = fields.Float(compute='_compute_close_totals', string='Incoming Sales Wallet', digits=(18, 2))
    cashier_code = fields.Char(related='employee_id.accid', string='Cashier Code')

    report_branch_code = fields.Char(compute='_compute_sheet_columns', string='Branch Code')
    report_branch_name = fields.Char(related='store_id.name', string='Branch Name')
    report_cashier_name = fields.Char(related='employee_id.name', string='Cashier Name')
    report_job_title = fields.Char(related='employee_id.job_id.name', string='Job Title')
    report_close_batch_number = fields.Char(compute='_compute_sheet_columns', string='Close Batch Number', help='Completed manually in Excel.')
    report_manual_adjustments = fields.Char(compute='_compute_sheet_columns', string='Manual Adjustments', help='Completed manually in Excel.')
    report_closing_error = fields.Char(compute='_compute_sheet_columns', string='Closing Error', help='Completed manually in Excel.')

    @api.depends('store_id.code')
    def _compute_sheet_columns(self):
        for close in self:
            close.report_branch_code = str(close.store_id.code) if close.store_id else False
            close.report_close_batch_number = False
            close.report_manual_adjustments = False
            close.report_closing_error = False

    @api.depends('close_report', 'close_state', 'entry_type', 'line_ids.amount', 'line_ids.account_id')
    def _compute_close_totals(self):
        reports = self._close_report_rows()
        for close in self:
            report = reports[close.id]
            close.report_warning = report['warning']
            close.report_ready = not report['warning']
            for category in ('cash', 'visa', 'wallet'):
                close[f'{category}_available'] = report['available'][category]
                for key in ('expected', 'declared', 'difference', 'sales'):
                    close[f'{category}_{key}'] = float(report['totals'][category][key])
            close.total_difference = sum(close[f'{category}_difference'] for category in ('cash', 'visa', 'wallet'))
            body = Markup('').join(Markup('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>') % (
                row['account'], row['category'], row['expected'], row['declared']) for row in report['details'])
            close.report_account_details = Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
                _('Account'), _('Payment Category'), _('Expected'), _('Declared'), body)

    def _close_report_rows(self):
        self.check_access('read')
        journal = self.env['ab_sales_cashier_line'].search([
            ('header_id.state', '=', 'posted'),
            '|', ('header_id', 'in', self.ids), ('handover_id', 'in', self.ids),
        ])
        references = set()
        for close in self:
            rows = (close.close_report or {}).get('reconciliation', {})
            if isinstance(rows, dict):
                references.update(rows)
        accounts = self.env['ab_sales_cashier_account'].with_context(active_test=False).search([
            ('reference', 'in', list(references)),
        ]) | journal.account_id
        by_ref = {a.reference: a for a in accounts}
        result = {}
        for close in self:
            totals = {group: defaultdict(Decimal) for group in ('cash', 'visa', 'wallet')}
            available = {group: True for group in totals}
            warnings, details = [], []
            rows = (close.close_report or {}).get('reconciliation')
            if close.close_state != 'received' or not isinstance(rows, dict):
                warnings.append(_('The close report is not fully reconciled.'))
            if not isinstance(rows, dict):
                rows = {}
                available = {group: False for group in totals}
            for reference, row in rows.items():
                if not isinstance(row, dict):
                    warnings.append(_('The close report has incomplete amounts.'))
                    available = {group: False for group in totals}
                    continue
                account = by_ref.get(reference)
                category = account._report_payment_category() if account else False
                details.append(dict(account=row.get('account', reference), category=category or _('Unclassified'),
                                    expected=str(row.get('expected') if row.get('expected') is not None else ''),
                                    declared=str(row.get('declared') if row.get('declared') is not None else '')))
                if not category:
                    warnings.append(_('Configure the Visa/Wallet category for account: %s', row.get('account', reference)))
                    available = {group: False for group in totals}
                    continue
                try:
                    expected, declared = amount(row['expected']), amount(row['declared'])
                except (KeyError, TypeError, ValueError, UserError):
                    warnings.append(_('The close report has incomplete amounts.'))
                    available[category] = False
                    continue
                totals[category]['expected'] += expected
                totals[category]['declared'] += declared
            result[close.id] = dict(totals=totals, details=details, available=available, warnings=warnings)
        for line in journal:
            account = line.account_id
            if account.account_type not in ('cash', 'wallet'):
                continue
            close = line.header_id if line.header_id.entry_type == 'handover' else line.handover_id
            if close.id not in result:
                continue
            category = account._report_payment_category()
            if not category:
                result[close.id]['warnings'].append(_('Configure the Visa/Wallet category for account: %s', account.name))
                continue
            if line.header_id.entry_type == 'handover' and line.line_type == 'variance':
                result[close.id]['totals'][category]['difference'] += amount(line.amount)
            elif line.header_id.entry_type == 'payment' and line.line_type == 'payment':
                result[close.id]['totals'][category]['sales'] += amount(line.amount)
        for report in result.values():
            report['warning'] = '\n'.join(dict.fromkeys(report.pop('warnings')))
        return result

    def action_export_live_shift_excel(self):
        self.check_access('read')
        return self.env.ref('ab_accounting_cashier.live_shift_xlsx').report_action(self, config=False)
