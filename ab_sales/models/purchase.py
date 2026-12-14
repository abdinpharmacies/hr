from odoo import fields, models, _
from odoo.exceptions import ValidationError


class Purchase(models.Model):
    _inherit = 'ab_purchase_header'

    receipt_return_count = fields.Integer(readonly=True, copy=False, groups='base.group_system',
                                          string='Receipt Returns to Main')

    def btn_to_store(self):
        self._check_purchase_approval()
        self.check_access('write')
        stores = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True),
            ('allowed_sales_store_ids', 'in', self.store_id.ids),
        ]).allowed_sales_store_ids
        ledger = self.filtered(lambda invoice: invoice.store_id in stores and not invoice.branch_receipt_key)
        result = super(Purchase, self - ledger).btn_to_store() if self - ledger else None
        for invoice in ledger:
            invoice.lock_for_update()
            if invoice.status != 'pending' or not invoice.je_header_id.is_posted:
                raise ValidationError(_('Post the purchase before releasing it to the store.'))
            moves = self.env['ab_inventory'].search([
                ('store_id', '=', invoice.store_id.id), ('model_ref', '=', 'ab_purchase_line'),
                ('res_id', 'in', invoice.line_ids.ids),
            ])
            if not moves or len(moves) != len(invoice.line_ids) or set(moves.mapped('res_id')) != set(invoice.line_ids.ids):
                raise ValidationError(_('The purchase has incomplete stock movements.'))
            moves.lock_for_update()
            moves.filtered(lambda move: move.status == 'pending_main').sudo().write({'status': 'pending_store'})
        return result
