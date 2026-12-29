from odoo import fields, models


class ProductPriceUpdates(models.Model):
    _name = 'ab_product_price_updates'
    _description = 'Product Price Update'
    _order = 'changed_at desc, id desc'
    _rec_name = 'product_name'

    invoice_id = fields.Many2one('ab_purchase_header', string='Purchase Invoice', index=True, ondelete='set null')
    invoice_number = fields.Char(required=True, index=True)
    invoice_status = fields.Selection([
        ('prepending', 'PrePending'),
        ('pending', 'Pending'),
        ('saved', 'Saved'),
        ('rejected', 'Rejected'),
    ], string='Invoice Status')
    product_id = fields.Many2one('ab_product', index=True, ondelete='set null')
    product_name = fields.Char(string='Product at Change', required=True)
    unit = fields.Char(required=True)
    old_price = fields.Float(string='Old Selling Price', digits=(16, 2), required=True, aggregator=False)
    new_price = fields.Float(string='New Selling Price', digits=(16, 2), required=True, aggregator=False)
    changed_by_id = fields.Many2one('res.users', string='Changed By', required=True, ondelete='restrict', index=True)
    changed_at = fields.Datetime(required=True, index=True)
