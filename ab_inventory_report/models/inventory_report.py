"""Keep earlier private wizard results isolated until Odoo vacuums them."""

from odoo import fields, models

_STATUSES = [('saved', 'Saved'), ('pending_store', 'Pending Store'), ('pending_main', 'Pending Main')]


class BranchInventoryReport(models.TransientModel):
    _name = 'ab_inventory_report'
    _description = 'Branch Inventory'
    _rec_name = 'generated_at'

    store_ids = fields.Many2many('ab_store', string='Branches', domain=[('store_type', '=', 'branch')])
    product_ids = fields.Many2many('ab_product', string='Products')
    group_ids = fields.Many2many('ab_product_group', string='Product Groups')
    batch_number = fields.Integer(string='Batch Number')
    expiry_from = fields.Date(string='Expiry From')
    expiry_to = fields.Date(string='Expiry To')
    include_saved = fields.Boolean(string='Saved', default=True)
    include_pending_store = fields.Boolean(string='Pending Store')
    include_pending_main = fields.Boolean(string='Pending Main')
    balance = fields.Selection([
        ('nonzero', 'Nonzero'), ('positive', 'Positive'), ('negative', 'Negative'),
        ('zero', 'Zero'), ('all', 'All'),
    ], string='Balance', required=True, default='nonzero')
    generated_at = fields.Datetime(string='Calculated At', readonly=True)
    line_ids = fields.One2many('ab_inventory_report_line', 'report_id', string='Balances', readonly=True)


class BranchInventoryReportLine(models.TransientModel):
    _name = 'ab_inventory_report_line'
    _description = 'Branch Inventory Balance'
    _order = 'store_id, product_name, product_id, status'
    _rec_name = 'product_name'

    report_id = fields.Many2one('ab_inventory_report', required=True, index=True, ondelete='cascade')
    store_id = fields.Many2one('ab_store', string='Branch', required=True)
    product_id = fields.Many2one('ab_product', string='Product Reference', required=True)
    status = fields.Selection(_STATUSES, string='Status', default='saved', required=True)
    product_code = fields.Char(string='Product Code')
    product_name = fields.Char(string='Product')
    qty = fields.Float(string='Smallest Qty', digits=(16, 6))
    smallest_unit = fields.Char(string='Smallest Unit')
    sales_qty = fields.Float(string='Sales Qty', digits=(24, 8))
    sales_unit = fields.Char(string='Sales Unit')
    conversion_ok = fields.Boolean(string='Conversion Available')
    batches = fields.Json(string='Batches')
