"""Read source metadata only for stock already released to an enrolled store."""
from odoo import api, fields, models

from .receiver import _invalid


class SalesReceiptBatches(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _receipt_batch_snapshot(self, sources):
        # Callers establish the receipt and destination before reading batch
        # costs. Do not expose a search or arbitrary source-ID endpoint.
        return [
            dict(
                batch=source.id, product_code=source.product_id.code,
                product_id=source.product_id.id, uom_id=source.uom_id.id,
                expiry=fields.Date.to_string(source.exp_date),
                unit=source.recorded_unit_name or source.uom_id.name,
                unit_factor=source.basis_unit_factor,
                uom_sales_id=source.uom_sales_id.id or False,
                uom_category_id=source.uom_category_id.id or False,
                uom_sales_factor=source.uom_sales_id.factor or False,
                reference_per_piece=self._reference_per_piece(source),
                price=source.price, purchase_price=source.purchase_price,
                discount=source.extra_discount_percentage,
                quantity=source.qty, bonus=source.bonus,
                taxes=[
                    dict(id=tax.id, name=tax.name, percentage=tax.percentage, status=tax.status,
                         apply_on_total=tax.apply_on_total)
                    for tax in source.taxes_ids.sorted('id')
                ],
            )
            for source in sources.sudo().with_context(lang='en_US').sorted('id')
        ]

    @api.model
    @api.readonly
    def purchase_receipt_sources(self, serial, origin, store, receipt_key, revision):
        """Return the batch definitions behind one unchanged pending purchase."""
        _replica, selected, purchases = self._purchase_store(serial, origin, store, write=True)
        if (not isinstance(receipt_key, str) or not receipt_key.isascii() or not receipt_key.isdigit()
                or len(receipt_key) > 10 or not 0 < int(receipt_key) < 2**31
                or not isinstance(revision, str) or len(revision) != 64):
            raise _invalid()
        purchase = purchases.sudo().search([
            ('id', '=', int(receipt_key)), ('store_id', '=', selected.id),
            ('status', '=', 'pending'), ('branch_receipt_key', '=', False),
        ], limit=1)
        if not purchase:
            raise _invalid()
        _item, digest, released = self._purchase_snapshot(purchase, self._purchase_moves(purchase))
        if digest != revision:
            raise _invalid()
        return dict(store=store, key=receipt_key, batches=self._receipt_batch_snapshot(released.source_id))
