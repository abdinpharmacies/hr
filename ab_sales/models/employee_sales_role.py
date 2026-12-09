from odoo import fields, models


class EmployeeSalesRole(models.Model):
    _inherit = 'ab_employee_access_sales_role'

    allow_return = fields.Boolean(string='Submit Sales Returns')
    allow_transfer_screen = fields.Boolean(string='View Transfers')
    allow_transfer_request = fields.Boolean(string='Request Transfers')
    allow_transfer_dispatch = fields.Boolean(string='Dispatch Transfers')
    allow_transfer_receive = fields.Boolean(string='Receive Transfers')
    allow_purchase_receipt_screen = fields.Boolean(string='View Purchase Receipts')
    allow_purchase_receipt_approve = fields.Boolean(string='Approve Purchase Receipts')
    allow_reconcile_shortage_stock = fields.Boolean(string='Reconcile Shortage Stock')
