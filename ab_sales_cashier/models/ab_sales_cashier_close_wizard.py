# -*- coding: utf-8 -*-

from odoo import fields, models, _
from odoo.exceptions import UserError

class AbSalesCashierCloseWizard(models.TransientModel):
    _name = "ab_sales_cashier_close_wizard"
    _description = "Sales Cashier Close Wizard"

    user_id = fields.Many2one(
        "res.users",
        string="Current User",
        readonly=True,
        default=lambda self: self.env.user.id,
    )
    close_time = fields.Datetime(
        string="Close Time",
        readonly=True,
        default=fields.Datetime.now,
    )
    store_id = fields.Many2one(
        "ab_store",
        string="Store",
        required=True,
        readonly=True,
    )
    employee_id = fields.Many2one(
        "ab_hr_employee",
        string="Cashier Employee",
        required=True,
    )
    line_ids = fields.One2many(
        "ab_sales_cashier_close_wizard_line",
        "wizard_id",
        string="Wallet Balances",
    )

    def action_confirm_close(self):
        raise UserError(_('Use online drawer handover for this store.'))


class AbSalesCashierCloseWizardLine(models.TransientModel):
    _name = "ab_sales_cashier_close_wizard_line"
    _description = "Sales Cashier Close Wizard Line"

    wizard_id = fields.Many2one(
        "ab_sales_cashier_close_wizard",
        required=True,
        ondelete="cascade",
    )
    wallet_id = fields.Integer(string="Wallet ID", readonly=True)
    wallet_name = fields.Char(string="Wallet", readonly=True)
    opening_balance = fields.Float(string="Opening Balance", readonly=True, digits=(16, 4))
    net_balance = fields.Float(string="Net Balance", required=True, digits=(16, 4))
