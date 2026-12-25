from odoo import fields, models


class TransferHeader(models.Model):
    _name = 'ab_transfer_header'
    _description = 'Stock Transfer'
    _order = 'id desc'

    name = fields.Char(required=True, readonly=True, copy=False)
    transfer_uuid = fields.Char(required=True, readonly=True, copy=False, index=True)
    from_store_id = fields.Many2one('ab_store', required=True, ondelete='restrict', index=True)
    to_store_id = fields.Many2one('ab_store', required=True, ondelete='restrict', index=True)
    company_id = fields.Many2one('res.company', required=True, ondelete='restrict', index=True)
    currency_id = fields.Many2one('res.currency', required=True, ondelete='restrict')
    description = fields.Text()
    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')
    json_message = fields.Json(string='Import Warnings', readonly=True, copy=False)
    stock_move_reason = fields.Char(string='Stock Move Reason', readonly=True, copy=False)
    status = fields.Selection([
        ('draft', 'Draft'), ('pending', 'In Transit'), ('saved', 'Received'),
        ('cancelled', 'Cancelled'),
        ('rejected', 'Rejected'),
    ], default='draft', required=True, copy=False, index=True)
    line_ids = fields.One2many('ab_transfer_line', 'header_id')
    transmitted_by = fields.Selection([
        ('delivery', 'Delivery'), ('company_car', 'Company Car'), ('private_car', 'Private Car'),
    ], default='delivery', required=True)
    delivery_name = fields.Char(readonly=True)
    delivery_id = fields.Many2one('ab_hr_employee', string='Delivery Employee', readonly=True, copy=False)
    request_uuid = fields.Char(string='Transfer Request Reference', readonly=True, copy=False)
    dispatched_at = fields.Datetime(readonly=True)
    received_at = fields.Datetime(readonly=True)
    cancelled_at = fields.Datetime(readonly=True)
    product_count = fields.Integer(readonly=True)
    total_price = fields.Monetary(readonly=True)
    total_cost = fields.Monetary(readonly=True, groups='ab_transfer.group_transfer_manager')

    _uuid_unique = models.Constraint('UNIQUE(transfer_uuid)', 'The transfer identity already exists.')
    _different_store = models.Constraint('CHECK(from_store_id != to_store_id)', 'Select two different stores.')


class TransferLine(models.Model):
    _name = 'ab_transfer_line'
    _description = 'Stock Transfer Line'
    _order = 'id'

    header_id = fields.Many2one('ab_transfer_header', required=True, ondelete='restrict', index=True)
    line_uuid = fields.Char(required=True, readonly=True, copy=False)
    header_status = fields.Selection(related='header_id.status', readonly=True)
    currency_id = fields.Many2one(related='header_id.currency_id')
    product_code = fields.Char(readonly=True, index=True)
    product_name = fields.Char(readonly=True)
    batch_reference = fields.Integer(readonly=True)
    source_id = fields.Many2one('ab_product_source', string='Stock Batch', readonly=True, copy=False)
    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')
    expiry_date = fields.Date(readonly=True)
    qty_sent = fields.Integer(required=True)
    qty_received = fields.Integer(readonly=True)
    qty_rejected = fields.Integer(readonly=True)
    rejected_reason = fields.Selection([
        ('wrong_product', 'Wrong Product'), ('wrong_quantity', 'Wrong Quantity'),
        ('damaged', 'Damaged'), ('other', 'Other'),
    ], readonly=True)
    rejection_note = fields.Char(readonly=True)
    unit_price = fields.Float(readonly=True, digits=(24, 8))
    unit_cost = fields.Float(readonly=True, digits=(24, 8), groups='ab_transfer.group_transfer_manager')
    line_price = fields.Monetary(readonly=True)
    line_cost = fields.Monetary(readonly=True, groups='ab_transfer.group_transfer_manager')

    _uuid_unique = models.Constraint('UNIQUE(line_uuid)', 'The transfer line identity already exists.')
    _positive_qty = models.Constraint('CHECK(qty_sent > 0)', 'Enter a positive quantity in pieces.')
