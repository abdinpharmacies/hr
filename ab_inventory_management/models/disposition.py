from uuid import UUID

import requests

from odoo import api, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_quantity

from .quarantine import _QUARANTINE_OFFSET


class BranchQuarantineDispositions(models.Model):
    _inherit = 'ab_transfer_header'

    def _local_quarantine_move(self, store, movement, batch, quantity):
        if type(movement) is not int or movement <= 0 or type(batch) is not int:
            raise ValidationError(_('Invalid quarantine disposition.'))
        try:
            pieces = stock_piece_quantity(quantity)
        except ValueError:
            raise ValidationError(_('Invalid quarantine disposition.')) from None
        move = self.env['ab_inventory'].sudo().browse(movement).exists()
        if (not move or move.store_id != store or move.status != 'quarantined'
                or move.model_ref != 'ab_sales_return_line' or move.source_id.res_id != batch
                or pieces <= 0 or stock_piece_quantity(move.qty) != pieces):
            raise ValidationError(_('The disposition does not match the local quarantined return.'))
        return move

    def _quarantine_offset(self, store, original, header_ref, *, header=None):
        ledger = self._transfer_local('ab_inventory').with_context(_inventory_quarantine_offset=_QUARANTINE_OFFSET)
        prior = ledger.search([
            ('store_id', '=', store.id), ('status', '=', 'quarantined'), ('source_id', '=', original.source_id.id),
            ('model_ref', '=', 'ab_inventory'), ('res_id', '=', original.id), ('qty', '<', 0),
        ], limit=1)
        if prior:
            if prior.header_ref != header_ref or (header and prior.header_id != header.id):
                raise ValidationError(_('This quarantined return already has a different disposition.'))
            return prior
        if not header:
            header = self._transfer_local('ab_inventory_header').create(dict(store_id=store.id, header_ref=header_ref))
        return ledger.create(dict(
            store_id=store.id, source_id=original.source_id.id, status='quarantined', header_ref=header_ref,
            header_id=header.id, model_ref='ab_inventory', res_id=original.id, qty=-original.qty,
        ))

    def _deliver_standalone_receipt(self, header, store, expected, destination):
        queue = header.transfer_outbox
        reference = queue.get('display', {}).get('reference') or ''
        if not reference.startswith('batch-correction/') or '/quarantine/' not in reference:
            return super()._deliver_standalone_receipt(header, store, expected, destination)
        store._sales_ledger_lock()
        try:
            prefix, hold_key, action, movement_id, release_key = reference.split('/')
            UUID(release_key)
            movement_id = int(movement_id)
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid quarantine disposition.')) from None
        hold = self.env['ab_inventory_batch_hold'].sudo().search([
            ('store_id', '=', store.id), ('destination', '=', destination), ('hold_key', '=', hold_key),
            ('blocked', '=', True),
        ], limit=1)
        if prefix != 'batch-correction' or action != 'quarantine' or not hold or len(queue.get('lines', [])) != 1:
            raise ValidationError(_('The disposition does not match the local quarantined return.'))
        line = queue['lines'][0]
        original = self._local_quarantine_move(store, movement_id, hold.central_batch, line['pieces'])
        corrected = self.env['ab_product_source'].sudo().browse(line['source']).exists()
        if not corrected or corrected == original.source_id or corrected.product_id != original.product_id:
            raise ValidationError(_('The disposition does not match the local quarantined return.'))
        result = super()._deliver_standalone_receipt(header, store, expected, destination)
        if result['state'] == 'saved':
            self._quarantine_offset(store, original, f'quarantine-resale/{header.res_id}', header=header)
        return result

    @api.model
    def inventory_management_list(self, store_id, session_token=False):
        result = super().inventory_management_list(store_id, session_token=session_token)
        result['disposals'] = []
        if not result['synced']:
            return result
        store, rights = self._transfer_scope(store_id, session_token)
        try:
            payload = self.env['ab_sales_inventory']._sales_stock_rpc('inventory_management_disposals', store=store.code)
        except (requests.RequestException, UserError, ValueError):
            return result
        if payload.get('store') != store.code or not isinstance(payload.get('disposals'), list):
            raise ValidationError(_('Invalid quarantine disposition.'))
        for row in payload['disposals']:
            original = self._local_quarantine_move(store, row['movement'], row['batch'], row['quantity'])
            if row.get('state') == 'disposed':
                self._quarantine_offset(store, original, f'quarantine-disposal/{original.id}')
            elif row.get('state') == 'approved':
                result['disposals'].append(row)
        return result

    @api.model
    def inventory_management_confirm_disposal(self, store_id, movement, batch, quantity, reference, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        if not isinstance(reference, str) or not 0 < len(reference.strip()) <= 200:
            raise ValidationError(_('Enter the reference of the completed authorized disposal.'))
        store._sales_ledger_lock()
        original = self._local_quarantine_move(store, movement, batch, quantity)
        try:
            result = self.env['ab_sales_inventory']._sales_stock_rpc(
                'inventory_management_confirm_disposal', store=store.code, movement=movement,
                reference=reference.strip(), operator=rights.get('receiver') or self.env.user.display_name,
            )
        except (requests.RequestException, ValueError):
            raise UserError(_('Central did not confirm disposal. Refresh and retry using the same reference.')) from None
        if (result.get('state') != 'disposed' or result.get('movement') != movement
                or result.get('batch') != batch or result.get('quantity') != quantity
                or result.get('reference') != reference.strip()):
            raise ValidationError(_('Invalid quarantine disposition.'))
        self._quarantine_offset(store, original, f'quarantine-disposal/{original.id}')
        return True
