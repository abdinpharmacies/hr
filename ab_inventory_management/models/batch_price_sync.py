import logging

from odoo import _, api, models
from odoo.exceptions import LockError, UserError, ValidationError

from odoo.addons.ab_transfer.models.workflow import _key


_logger = logging.getLogger(__name__)


class BranchBatchPrice(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def _cron_sync_batch_prices(self):
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or not inventory._sales_stock_client():
            return
        cron = self.env['ir.cron']
        holds = self.env['ab_inventory_batch_hold']
        for store in replica.allowed_sales_store_ids.filtered(lambda item: item.active and item.allow_sale):
            if not holds._refresh_holds(store):
                continue
            after = 0
            while True:
                try:
                    result = self._transfer_rpc('inventory_management_requests', store, prices_only=True, after=after)
                    rows, next_id = result.get('rows'), result.get('next')
                    if (result.get('store') != store.code or not isinstance(rows, list)
                            or type(next_id) is not int or next_id and next_id <= after):
                        raise ValidationError(_('Central returned an invalid correction list.'))
                except UserError as error:
                    _logger.warning('Batch price sync for store %s: %s', store.code, error)
                    break
                for row in rows:
                    try:
                        with self.env.cr.savepoint():
                            if not isinstance(row, dict) or row.get('kind') != 'price':
                                raise ValidationError(_('Central returned an invalid correction list.'))
                            self._apply_correction(store, _key(row.get('key')), _('Batch price sync'), prices_only=True)
                    except (LockError, UserError) as error:
                        _logger.warning('Batch price sync for store %s: %s', store.code, error)
                    # Completion goes out only after the local change commits. If the
                    # time slice expires here, let Odoo schedule the confirmation promptly.
                    if not cron._commit_progress(1, remaining=1):
                        return
                if rows:
                    holds._refresh_holds(store)
                    if not cron._commit_progress(0, remaining=int(bool(next_id))):
                        return
                if not next_id:
                    break
                after = next_id
        cron._commit_progress(0, remaining=0)
