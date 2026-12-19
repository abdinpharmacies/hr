from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CashierAccount(models.Model):
    _inherit = 'ab_sales_cashier_account'

    linked_account_id = fields.Many2one(
        'ab_accounting_account_guide', string='Linked Account', ondelete='restrict',
        domain=[('active', '=', True), ('is_final', '=', True)],
        groups='base.group_system,ab_accounting.group_ab_accounting_manager',
        copy=False,
    )

    @api.constrains('account_type', 'linked_account_id')
    def _check_linked_account(self):
        for account in self.sudo():
            linked = account.linked_account_id
            if linked and (account.account_type != 'central' or not linked.active or not linked.is_final):
                raise ValidationError(_('Only a Central cashier account can be linked to an active final account.'))
