from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_round


_ADMIN_PRICE_EDIT = object()


class BatchPriceCorrection(models.Model):
    _inherit = 'ab_inventory_correction'

    def _admin_price_edit(self):
        return self.env.su and self.env.context.get('_admin_batch_price_edit') is _ADMIN_PRICE_EDIT


class BatchPrice(models.Model):
    _inherit = 'ab_product_source'

    def _check_batch_price_admin(self):
        if not self.env.is_system():
            raise AccessError(_('Only administrators can change batch selling prices.'))

    def action_edit_batch_prices(self):
        self._check_batch_price_admin()
        self.check_access('read')
        return dict(type='ir.actions.client', tag='ab_inventory_management.batch_price',
                    params={'batch': self.id if len(self) == 1 else False})

    def _batch_price_rows(self, rows):
        if (not isinstance(rows, list) or not rows or any(
                not isinstance(row, dict) or type(row.get('id')) is not int
                or not 0 < row['id'] < 2**31 or type(row.get('price')) not in (int, float)
                or not 0 < row['price'] < 10**12 for row in rows)):
            raise ValidationError(_('Enter a batch ID and a valid selling price on every row.'))
        prices = {row['id']: float_round(row['price'], precision_digits=3) for row in rows}
        if len(prices) != len(rows) or not all(prices.values()):
            raise ValidationError(_('Use distinct batch IDs and positive selling prices.'))
        batches = self.browse(sorted(prices)).exists()
        if len(batches) != len(prices):
            raise ValidationError(_('One or more batch IDs do not exist.'))
        batches.check_access('read')
        return prices, batches

    def _batch_price_preview(self, batches, prices):
        moves = self.env['ab_inventory'].sudo().search(
            fields.Domain('source_id', 'in', batches.ids)
            & self.env['ab_inventory_correction']._correction_move_domain())
        grouped = moves.grouped('source_id')
        empty = moves.browse()
        return [dict(id=batch.id, product=batch.product_id.display_name, old_price=batch.price,
                     price=prices[batch.id], stores=[dict(id=store.id, name=store.display_name)
                         for store in grouped.get(batch, empty).store_id.sorted('id')]) for batch in batches]

    @api.model
    @api.readonly
    def preview_batch_prices(self, rows):
        self._check_batch_price_admin()
        prices, batches = self._batch_price_rows(rows)
        return self._batch_price_preview(batches, prices)

    @api.model
    def submit_batch_prices(self, rows, reason):
        self._check_batch_price_admin()
        prices, batches = self._batch_price_rows(rows)
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError(_('Enter a reason on a draft correction.'))
        receiver = self.env['ab_sales_sync_request']
        store_ids = {store['id'] for item in self._batch_price_preview(batches, prices) for store in item['stores']}
        receiver._transfer_lock(self.env['ab_store'].browse(sorted(store_ids)))
        batches.product_id.sorted('id').lock_for_update(allow_referencing=True)
        batches.lock_for_update()
        batches.invalidate_recordset()
        model = self.env['ab_inventory_correction'].sudo().with_context(_admin_batch_price_edit=_ADMIN_PRICE_EDIT)
        reviewed = {row['id']: row for row in rows}
        drafts = []
        for item in self._batch_price_preview(batches, prices):
            submitted = reviewed[item['id']]
            affected = [store['id'] for store in item['stores']]
            if (submitted.get('old_price') != item['old_price'] or submitted.get('stores') != affected
                    or not set(affected) <= store_ids):
                raise ValidationError(_('Batch %s changed. Reopen the review before submitting.', item['id']))
            if item['price'] == item['old_price']:
                continue
            companies = self.env['ab_store'].sudo().browse(affected).sales_company_id
            if len(companies) > 1 or companies - self.env.companies:
                raise AccessError(_('Select stores in the correction company.'))
            drafts.append(dict(batch_number=item['id'], company_id=(companies or self.env.company).id,
                               new_type='price', selling_price=item['price'], reason=reason.strip()))
        if not drafts:
            return []
        requests = model.create(drafts)
        for request in requests:
            if request.line_ids:
                request.action_request_hold()
            else:
                source = request.source_id
                request._check_active_corrections(source)
                before = source.price
                request._apply_corrected_selling_price()
                request._set_request_workflow(dict(state='done', requested_by=self.env.uid,
                    recount_revision={'original': {'price': before}, 'price': source.price}))
        return requests.ids


class BranchPriceReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _price_replicas(self, store):
        replicas = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True),
            ('allowed_sales_store_ids', 'in', store.ids),
        ])
        if len(replicas) <= 1:
            return replicas
        # Sales reporting can span many stores; send the correction to the enrolled owner.
        owner = store.sudo().sales_stock_owner_id & replicas
        if owner:
            return owner
        primary = replicas.filtered(lambda replica: replica.default_sales_store_id == store)
        if len(primary) == 1:
            return primary
        transfer = self._transfer_enrollments(store) & replicas
        return transfer if len(transfer) == 1 else replicas

    def _has_correction_transfer_scope(self, replica, store):
        return (store.allow_transfer and replica.sudo().transfer_enabled
                and self._transfer_enrollments(store) == replica.sudo())

    @api.model
    def _price_scope(self, serial, origin, code):
        replica, stores = self._scope(serial, origin, write=True)
        store = stores.filtered(lambda record: record.code == code)
        if len(store) != 1 or (self._price_replicas(store) != replica.sudo()
                and not self._has_correction_transfer_scope(replica, store)):
            raise AccessError(_('Branch sales stock access is unavailable.'))
        return replica, store

    def _visible_correction_lines(self, replica, store):
        lines = self._correction_lines(replica, store)
        if not self._has_correction_transfer_scope(replica, store):
            lines = lines.filtered(lambda line: line.correction_id.correction_type == 'price')
        return lines
