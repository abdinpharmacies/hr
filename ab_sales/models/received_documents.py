from odoo import api, fields, models, _
from odoo.exceptions import AccessError

from .sales_metadata import is_sales_metadata_remap

# Not serializable from RPC. A reporting document can only be built by the
# receiver, including when other integrations run generic ORM calls with sudo.
_RECEIVING = object()


class ReceivedRecord(models.AbstractModel):
    _name = 'ab_sales_received_record'
    _description = 'Received branch record'

    @api.model_create_multi
    def create(self, vals_list):
        self._check_receiver()
        return super().create(vals_list)

    def write(self, vals):
        if not is_sales_metadata_remap(self):
            self._check_receiver()
        return super().write(vals)

    def _check_receiver(self):
        if not self.env.su or self.env.context.get('_sales_receiver') is not _RECEIVING:
            raise AccessError(_('Only the branch sales receiver can change received documents.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_uninstall(self):
        raise AccessError(_('Received documents cannot be deleted.'))


class ReceivedDocument(models.AbstractModel):
    _name = 'ab_sales_received_document'
    _inherit = 'ab_sales_received_record'
    _description = 'Received branch document'
    _order = 'id desc'

    receipt_id = fields.Many2one('ab_sales_sync_request', required=True, readonly=True,
                                 ondelete='restrict', groups='base.group_system')
    replica_id = fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict')
    store_id = fields.Many2one('ab_store', required=True, readonly=True, index=True, ondelete='restrict')
    occurred_at = fields.Datetime(string='Branch transaction time', readonly=True)
    amount = fields.Float(string='Reported amount', required=True, readonly=True, digits=(20, 4))
    _receipt_unique = models.Constraint('UNIQUE(receipt_id)', 'This receipt already has a document.')


class ReceivedLine(models.AbstractModel):
    _name = 'ab_sales_received_line'
    _inherit = 'ab_sales_received_record'
    _description = 'Received branch document line'
    _rec_name = 'product_code'

    product_code = fields.Char(required=True, index=True, readonly=True)
    qty = fields.Float(string='Quantity', required=True, digits=(24, 8), readonly=True)
    unit = fields.Char(string='Branch unit', required=True, readonly=True)
    factor = fields.Float(string='Branch unit factor', required=True, digits=(24, 8), readonly=True)


class SalesHeader(models.Model):
    _name = 'ab_sales_header'
    _inherit = ['ab_sales_received_document', 'ab_sales_metadata']
    _description = 'Received branch invoice'
    _rec_name = 'res_id'
    _sales_metadata_protected = frozenset({
        'replica_id', 'receipt_id', 'store_id', 'occurred_at', 'amount', 'status', 'json_message',
    })

    res_id = fields.Integer(string='Branch Record ID', required=True, readonly=True, copy=False)
    db_serial = fields.Integer(string='Branch Database Serial', related='replica_id.db_serial',
                               depends=['replica_id'], store=True, readonly=True)
    _branch_record_unique = models.Constraint('UNIQUE(db_serial, res_id)', 'Duplicate branch record.')
    is_delivery = fields.Boolean()

    status = fields.Selection([('pending', 'Pending'), ('saved', 'Paid'), ('cancelled', 'Cancelled')],
                              required=True, default='pending', readonly=True)
    json_message = fields.Json(string='Import Warnings', readonly=True, copy=False)
    line_ids = fields.One2many('ab_sales_line', 'header_id', string='Lines', readonly=True)
    sales_returns_ids = fields.One2many(
        'ab_sales_return_header', 'sale_id', string='Returns', readonly=True,
    )
    total_returns_amount = fields.Float(
        string='Total Returns Amount', compute='_compute_return_amounts', digits=(20, 4),
    )
    net_amount = fields.Float(
        string='Net Amount', compute='_compute_return_amounts', digits=(20, 4),
    )

    # Optional Branch snapshots for reporting. Do not recompute posted amounts on Central.
    customer_id = fields.Many2one('ab_customer', string='Customer', readonly=True, copy=False)
    contract_id = fields.Many2one('ab_contract', string='Contract', readonly=True, copy=False)
    employee_id = fields.Many2one('ab_hr_employee', string='Actual Salesperson', readonly=True, copy=False)
    pos_hr_employee_id = fields.Many2one('ab_hr_employee', string='POS Operator', readonly=True, copy=False)
    employee_delivery_id = fields.Many2one('ab_hr_employee', string='Delivery Employee', readonly=True, copy=False)
    company_id = fields.Many2one('res.company', string='Company', readonly=True, copy=False)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True, copy=False)
    amount_untaxed = fields.Monetary(string='Untaxed Amount', readonly=True, copy=False)
    amount_tax = fields.Monetary(string='Tax Amount', readonly=True, copy=False)
    amount_total = fields.Monetary(string='Total Amount', readonly=True, copy=False)
    posted_gross_amount = fields.Float(string='Posted Gross Amount', digits=(20, 4), readonly=True, copy=False)
    discount = fields.Float(string='Total Discount', digits=(20, 8), readonly=True, copy=False)
    total_after_discount = fields.Float(string='Total After Discount', digits=(20, 8), readonly=True, copy=False)
    total_invoice_discount = fields.Float(string='Total Invoice Discount', digits=(20, 8), readonly=True, copy=False)
    applied_program_ids = fields.Many2many(
        'ab_promo_program', 'ab_sales_received_header_promo_program_rel', 'header_id', 'program_id',
        string='Applied Programs', readonly=True, copy=False,
    )
    promo_discount_amount = fields.Monetary(string='Promotion Discount', readonly=True, copy=False)
    amount_total_after_promo = fields.Monetary(string='Total After Promotion', readonly=True, copy=False)
    promo_manual_override = fields.Boolean(string='Manual Promotion Override', readonly=True, copy=False)
    contract_promotion_pricing = fields.Boolean(string='Contract Promotion Pricing', readonly=True, copy=False)
    contract_promotion_customer_pays = fields.Boolean(
        string='Contract Promotion Customer Pays', readonly=True, copy=False,
    )
    eplus_serial = fields.Integer(string='External Reference', readonly=True, copy=False)
    is_callcenter_order = fields.Boolean(string='Call Center Order', readonly=True, copy=False)
    description = fields.Text(string='Description', readonly=True, copy=False)
    doctor_id = fields.Many2one(
        'ab_doctor', string='Doctor', readonly=True, copy=False, groups='base.group_system',
    )
    is_doctor_prescription = fields.Boolean(
        string='Doctor Prescription', readonly=True, copy=False, groups='base.group_system',
    )
    bill_customer_name = fields.Char(
        string='Bill Customer Name', readonly=True, copy=False, groups='base.group_system',
    )
    bill_customer_phone = fields.Char(
        string='Bill Customer Phone', readonly=True, copy=False, groups='base.group_system',
    )
    bill_customer_address = fields.Char(
        string='Bill Customer Address', readonly=True, copy=False, groups='base.group_system',
    )
    new_customer_name = fields.Char(
        string='New Customer Name', readonly=True, copy=False, groups='base.group_system',
    )
    new_customer_phone = fields.Char(
        string='New Customer Phone', readonly=True, copy=False, groups='base.group_system',
    )
    new_customer_address = fields.Char(
        string='New Customer Address', readonly=True, copy=False, groups='base.group_system',
    )
    invoice_address = fields.Char(
        string='Invoice Address', readonly=True, copy=False, groups='base.group_system',
    )
    customer_insurance_name = fields.Char(
        string='Customer Insurance Name', readonly=True, copy=False, groups='base.group_system',
    )
    customer_insurance_number = fields.Char(
        string='Customer Insurance Number', readonly=True, copy=False, groups='base.group_system',
    )
    delivery_instructions = fields.Text(
        string='Delivery Instructions', readonly=True, copy=False, groups='base.group_system',
    )

    @api.depends('amount', 'sales_returns_ids.amount')
    def _compute_return_amounts(self):
        for invoice in self:
            total_returns_amount = sum(invoice.sales_returns_ids.mapped('amount'))
            invoice.total_returns_amount = total_returns_amount
            invoice.net_amount = total_returns_amount - invoice.amount


class SalesLine(models.Model):
    _name = 'ab_sales_line'
    _inherit = ['ab_sales_received_line', 'ab_sales_metadata']
    _description = 'Received branch invoice line'
    _sales_metadata_protected = frozenset({'product_code', 'qty', 'unit', 'factor', 'sell_price'})

    res_id = fields.Integer(string='Branch Record ID', required=True, readonly=True, copy=False)
    db_serial = fields.Integer(string='Branch Database Serial', related='header_id.db_serial', store=True,
                               readonly=True)
    _source_unique = models.Constraint('UNIQUE(header_id, res_id)', 'Duplicate branch line number.')
    _branch_record_unique = models.Constraint('UNIQUE(db_serial, res_id)', 'Duplicate branch record.')

    header_id = fields.Many2one('ab_sales_header', required=True, index=True, readonly=True, ondelete='restrict')
    sell_price = fields.Float(string='Branch sale price', digits=(20, 8), readonly=True)

    product_id = fields.Many2one('ab_product', string='Product', readonly=True, copy=False)
    uom_id = fields.Many2one('ab_product_uom', string='UoM', readonly=True, copy=False)
    price_subtotal = fields.Float(string='Subtotal', digits=(20, 8), readonly=True, copy=False)
    price_tax = fields.Float(string='Tax Amount', digits=(20, 8), readonly=True, copy=False)
    discount = fields.Float(string='Contract Discount %', readonly=True, copy=False)
    cost = fields.Float(string='Cost', digits=(20, 8), readonly=True, copy=False)
    ab_customer_amount = fields.Float(string='Customer Amount', digits=(20, 8), readonly=True, copy=False)
    ab_company_amount = fields.Float(string='Company Amount', digits=(20, 8), readonly=True, copy=False)
    ab_contract_gross_amount = fields.Float(string='Gross Amount', digits=(20, 8), readonly=True, copy=False)
    ab_contract_discount_amount = fields.Float(string='Discount Amount', digits=(20, 8), readonly=True, copy=False)
    ab_contract_net_amount = fields.Float(string='Net Amount', digits=(20, 8), readonly=True, copy=False)
    ab_contract_copay_percent = fields.Float(string='Copay %', readonly=True, copy=False)
    ab_contract_copay_mode = fields.Selection([
        ('before_discount', 'Copay Before Discount'),
        ('after_discount', 'Copay After Discount'),
    ], string='Copay Mode', readonly=True, copy=False)
    ab_contract_discount_source = fields.Selection([
        ('rule', 'Contract Rule'),
        ('origin', 'Contract Origin Default'),
        ('none', 'No Discount'),
        ('promotion', 'Promotion'),
    ], string='Discount Source', readonly=True, copy=False)
    price = fields.Float(string='Price', digits=(20, 8), readonly=True, copy=False)
    target_sell_price = fields.Float(string='Target Sell Price', digits=(20, 8), readonly=True, copy=False)
    unavailable_reason = fields.Selection([
        ('not_transferred', 'Not transferred yet from main store'),
        ('wrong_price', 'Wrong price in system'),
        ('stocktaking_error', 'Stocktaking error'),
        ('not_entered', 'Not entered by data entry yet'),
        ('promised_customer', 'Already told customer we will deliver product'),
        ('other', 'Other (please explain)'),
    ], string='Reason for selling without stock', readonly=True, copy=False)
    unavailable_reason_other = fields.Char(string='Other reason (details)', readonly=True, copy=False)
    is_doctor_prescription_product = fields.Boolean(
        string='Prescription Product', readonly=True, copy=False, groups='base.group_system',
    )


class ReturnHeader(models.Model):
    _name = 'ab_sales_return_header'
    _inherit = 'ab_sales_received_document'
    _description = 'Received branch return'
    _rec_name = 'source_document'

    source_document = fields.Integer(string='Branch document number', required=True, readonly=True)
    res_id = fields.Integer(string='Branch Record ID', related='source_document', store=True, readonly=True)
    db_serial = fields.Integer(string='Branch Database Serial', related='replica_id.db_serial',
                               depends=['replica_id'], store=True, readonly=True)
    _branch_record_unique = models.Constraint('UNIQUE(db_serial, res_id)', 'Duplicate branch record.')

    sale_id = fields.Many2one('ab_sales_header', string='Original invoice', required=True,
                              readonly=True, ondelete='restrict', index=True)
    status = fields.Selection([('pending', 'Pending'), ('saved', 'Refunded')],
                              required=True, default='pending', readonly=True)
    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')
    json_message = fields.Json(string='Import Warnings', readonly=True, copy=False)
    line_ids = fields.One2many('ab_sales_return_line', 'header_id', string='Lines', readonly=True)

    total_return_qty = fields.Float(string='Total Returned Quantity', digits=(24, 8), readonly=True, copy=False)
    total_sales_net = fields.Float(string='Original Sale Net Amount', digits=(20, 8), readonly=True, copy=False)
    origin_eplus_serial = fields.Integer(string='Original Sale External Reference', readonly=True, copy=False)
    sales_return_id = fields.Integer(string='External Sales Return ID', readonly=True, copy=False)
    f_transaction_id = fields.Integer(string='External Transaction Header ID', readonly=True, copy=False)
    is_callcenter_order = fields.Boolean(string='Call Center Order', readonly=True, copy=False)
    notes = fields.Text(string='Notes', readonly=True, copy=False)


class ReturnLine(models.Model):
    _name = 'ab_sales_return_line'
    _inherit = 'ab_sales_received_line'
    _description = 'Received branch return line'

    source_line = fields.Integer(string='Branch line number', required=True, readonly=True)
    _source_unique = models.Constraint('UNIQUE(header_id, source_line)', 'Duplicate branch line number.')
    res_id = fields.Integer(string='Branch Record ID', related='source_line', store=True, readonly=True)
    db_serial = fields.Integer(string='Branch Database Serial', related='header_id.db_serial', store=True,
                               readonly=True)
    _branch_record_unique = models.Constraint('UNIQUE(db_serial, res_id)', 'Duplicate branch record.')

    header_id = fields.Many2one('ab_sales_return_header', required=True, index=True, readonly=True, ondelete='restrict')
    sale_line_id = fields.Many2one('ab_sales_line', string='Original sale line', required=True,
                                   readonly=True, ondelete='restrict')
    product_id = fields.Many2one('ab_product', string='Product', readonly=True, copy=False)
    uom_id = fields.Many2one('ab_product_uom', string='UoM', readonly=True, copy=False)
    sell_price = fields.Float(string='Sell Price', digits=(20, 8), readonly=True, copy=False)
    line_value = fields.Float(string='Line Value', digits=(20, 8), readonly=True, copy=False)
    cost = fields.Float(string='Cost', digits=(20, 8), readonly=True, copy=False)
    qty_sold = fields.Float(string='Sold Qty', digits=(24, 8), readonly=True, copy=False)
    max_returnable_qty = fields.Float(string='Max Returnable', digits=(24, 8), readonly=True, copy=False)
    sales_return_source_id = fields.Many2one(
        'ab_product_source', string='Original Stock Batch', readonly=True, copy=False,
    )
    itm_eplus_id = fields.Integer(string='External Item ID (itm_id)', readonly=True, copy=False)
    std_id = fields.Integer(string='External Sale Line ID (std_id)', readonly=True, copy=False)
    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')
