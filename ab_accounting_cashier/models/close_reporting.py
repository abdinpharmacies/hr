from collections import defaultdict
from decimal import Decimal

from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from odoo.addons.ab_sales_cashier.models.journal import amount


class CashierAccount(models.Model):
    _inherit = 'ab_sales_cashier_account'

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
    cashier_code = fields.Char(related='employee_id.accid', string='Cashier Code')

    def _close_report_rows(self):
        self.check_access('read')
        references = set()
        for close in self:
            rows = (close.close_report or {}).get('reconciliation', {})
            if isinstance(rows, dict):
                references.update(rows)
        accounts = self.env['ab_sales_cashier_account'].with_context(active_test=False).search([
            ('reference', 'in', list(references)),
        ])
        by_ref = {account.reference: account for account in accounts}
        result = {}
        for close in self:
            totals = {group: defaultdict(Decimal) for group in ('cash', 'visa', 'wallet')}
            details = []
            warning = False
            reconciliation = (close.close_report or {}).get('reconciliation')
            if close.entry_type != 'handover' or close.close_state != 'received' or not isinstance(reconciliation, dict):
                warning = _('The close report is not fully reconciled.')
            else:
                for reference, row in reconciliation.items():
                    account = by_ref.get(reference)
                    category = 'cash' if account and account.account_type == 'cash' else account.close_report_category if account else False
                    if not category:
                        warning = _('Configure the Visa/Wallet category for account: %s', row.get('account', reference))
                        break
                    try:
                        expected, declared = amount(row['expected']), amount(row['declared'])
                    except (KeyError, TypeError, ValueError, UserError):
                        warning = _('The close report has incomplete amounts.')
                        break
                    difference = declared - expected
                    for key, value in dict(expected=expected, declared=declared, difference=difference).items():
                        totals[category][key] += value
                    details.append(dict(account=row.get('account') or account.name, category=category,
                                        expected=expected, declared=declared, difference=difference))
            result[close.id] = dict(totals=totals, details=details, warning=warning)
        return result

    @api.depends('close_report', 'close_state', 'entry_type')
    def _compute_close_totals(self):
        reports = self._close_report_rows()
        for close in self:
            report = reports[close.id]
            body = Markup('').join(Markup('<tr><td>%s</td><td>%s</td><td>%.2f</td><td>%.2f</td><td>%.2f</td></tr>') % (
                escape(row['account']), escape({'cash': _('Cash'), 'visa': _('Visa'), 'wallet': _('Wallet')}[row['category']]),
                row['expected'], row['declared'], row['difference']) for row in report['details'])
            close.report_account_details = Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
                _('Account'), _('Payment Category'), _('Expected'), _('Declared'), _('Difference'), body)
            if report['warning']:
                close.report_account_details = False
            close.report_warning = report['warning']
            close.report_ready = not report['warning']
            for category in ('cash', 'visa', 'wallet'):
                for key in ('expected', 'declared', 'difference'):
                    close[f'{category}_{key}'] = float(report['totals'][category][key]) if close.report_ready else False
            close.total_difference = sum(close[f'{category}_difference'] for category in ('cash', 'visa', 'wallet'))

