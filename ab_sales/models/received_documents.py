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
