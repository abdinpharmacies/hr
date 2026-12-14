from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ReceiptHeader(models.Model):
    _name = 'ab_inventory_header'
    _inherit = ['ab_inventory_header', 'mail.thread']

    # Older inventory headers carry the purchase reference but no store.
    receipt_purchase_id = fields.Many2one('ab_purchase_header', compute='_compute_receipt_purchase',
                                          search='_search_receipt_purchase', groups='base.group_system')

    def btn_all_to_store(self):
        self.check_access('read')
        headers = self.filtered(lambda header: header.model_ref == 'ab_purchase_header')
        for line in headers.line_ids.filtered(lambda line: line.status == 'pending_main'):
            line.btn_pending_store()
        return True

    @api.depends('model_ref', 'res_id')
    def _compute_receipt_purchase(self):
        for header in self:
            header.receipt_purchase_id = header.res_id if header.model_ref == 'ab_purchase_header' else False

    def _search_receipt_purchase(self, operator, value):
        if operator in ('any', 'any!'):
            if isinstance(value, fields.Domain):
                value = self.env['ab_purchase_header']._search(value)
        elif operator != 'in':
            return NotImplemented
        return fields.Domain('model_ref', '=', 'ab_purchase_header') & fields.Domain('res_id', 'in', value)


class Store(models.Model):
    _inherit = 'ab_store'

    receipt_department_ids = fields.One2many('ab_hr_department', 'store_id', groups='base.group_system')


class Inventory(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[
        ('ab_purchase_line', 'Purchase Line'),
        ('ab_purchase_notice_line', 'Purchase Notice Line'),
    ],
        required=True,
        ondelete={
            'ab_purchase_line': 'set default',
            'ab_purchase_notice_line': 'set default',
        })

    # Preserve receipts already stored under the former terminal state until reconciled.
    status = fields.Selection(selection_add=[('rejected', 'Rejected')], ondelete={'rejected': 'set default'})

    def write(self, vals):
        if 'status' in vals and (vals['status'] == 'rejected' or 'rejected' in self.mapped('status')):
            raise ValidationError(_('A rejected receipt cannot be posted or released.'))
        released = self.browse()
        if vals.get('status') == 'pending_store':
            released = self.filtered(lambda line: line.model_ref == 'ab_purchase_line' and line.status == 'pending_main')
        result = super().write(vals)
        for lines in released.grouped('header_id').values():
            lines[:1]._log_purchase_line_action(_('Released to store: %(products)s',
                                                 products=', '.join(lines.sudo().mapped('product_id.display_name'))))
        return result

    def btn_pending_main(self):
        self.ensure_one()
        returned = self.model_ref == 'ab_purchase_line' and self.status == 'pending_store'
        result = super().btn_pending_main()
        if returned:
            self._log_purchase_line_action(_('Returned to main inventory: %(product)s', product=self.product_id.display_name))
        return result

    def btn_saved_store(self):
        self.ensure_one()
        received = self.model_ref == 'ab_purchase_line' and self.status == 'pending_store'
        result = super().btn_saved_store()
        if received:
            self._log_purchase_line_action(_('Received at store: %(product)s', product=self.product_id.display_name))
        return result

    def _log_purchase_line_action(self, body):
        header = self.env['ab_inventory_header'].sudo().browse(self.header_id)
        header.with_context(mail_create_nosubscribe=True).message_post(body=body, subtype_xmlid='mail.mt_note')

    def btn_pending_store(self):
        if self.has_access('write'):
            return super().btn_pending_store()
        self.ensure_one()
        self.check_access('read')
        self.env['ab_inventory_process'].check_access('write')
        self.lock_for_update()
        self.invalidate_recordset(['status', 'model_ref'])
        if self.model_ref not in ('ab_purchase_line', 'ab_purchase_notice_line') or self.status != 'pending_main':
            self.check_access('write')
        return super(Inventory, self.sudo()).btn_pending_store()
