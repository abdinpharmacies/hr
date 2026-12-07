from odoo import models, _
from odoo.exceptions import AccessError, ValidationError


class Purchase(models.Model):
    _inherit = 'ab_purchase_header'

    def btn_to_store(self):
        self.check_access('write')
        stores = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True),
            ('allowed_sales_store_ids', 'in', self.store_id.ids),
        ]).allowed_sales_store_ids
        ledger = self.filtered(lambda invoice: invoice.store_id in stores and not invoice.branch_receipt_key)
        result = super(Purchase, self - ledger).btn_to_store() if self - ledger else None
        if ledger and not self.env.user.has_group('ab_purchase.group_ab_purchase_manager'):
            raise AccessError(_('Only purchase managers can release stock to a sales store.'))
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
            moves.filtered(lambda move: move.status == 'pending_main').write({'status': 'pending_store'})
        return result
