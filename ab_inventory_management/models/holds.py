from uuid import UUID

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError


_CORRECTION_RESERVATION = object()
RECOUNT_PREFIX = 'batch-recount/'
_RECOUNT = object()


class InventoryBatchHold(models.Model):
    _name = 'ab_inventory_batch_hold'
    _description = 'Inventory Batch Hold'

    store_id = fields.Many2one('ab_store', required=True, readonly=True, index=True, ondelete='restrict')
    destination = fields.Char(required=True, readonly=True, index=True)
    hold_key = fields.Char(required=True, readonly=True)
    central_batch = fields.Integer(required=True, readonly=True, index=True)
    product_code = fields.Char(required=True, readonly=True)
    version = fields.Integer(required=True, readonly=True)
    blocked = fields.Boolean(required=True, readonly=True, default=True)
    reason = fields.Text(required=True, readonly=True)
    decision = fields.Selection([
        ('awaiting', 'Awaiting Store Review'), ('disputed', 'Discrepancy'), ('zero', 'Zero Stock'),
        ('approved', 'Reservation Pending'), ('reserved', 'Reserved'), ('refused', 'Reservation Refused'),
        ('cancellation_requested', 'Cancellation Requested'), ('cancelled', 'Reservation Cancelled'),
    ], default='awaiting', required=True, readonly=True)
    quantity = fields.Integer(string='Physical Count', readonly=True)
    discrepancy = fields.Text(readonly=True)
    acknowledged_version = fields.Integer(readonly=True)

    _unique_hold = models.Constraint('UNIQUE(destination, store_id, hold_key)', 'This hold is already recorded.')

    @api.model
    def _hold_domain(self, store, destination):
        return [('store_id', '=', store.id), ('destination', '=', destination)]

    @api.model
    def _blocked_batches(self, stores):
        # Keep recorded holds effective across destination configuration changes.
        holds = self.sudo().search([('store_id', 'in', stores.ids), ('blocked', '=', True)])
        return {(row.store_id.id, row.central_batch) for row in holds}

    @api.model
    def _refresh_holds(self, store):
        inventory = self.env['ab_sales_inventory']
        holds = self.sudo()
        try:
            with self.env.cr.savepoint():
                destination = inventory._offline_destination()
                if not destination:
                    return False
                domain = self._hold_domain(store, destination)
                # Only acknowledge versions which a previous request committed.
                store._sales_ledger_lock()
                candidates = holds.search(domain + [('acknowledged_version', '=', 0)], order='id', limit=100)
                if candidates:
                    versions = {row.hold_key: row.version for row in candidates}
                    inventory._sales_stock_rpc('inventory_management_acknowledge', store=store.code, versions=versions)
                    for row in candidates:
                        row.acknowledged_version = versions[row.hold_key]
                payload = inventory._sales_stock_rpc('inventory_management_holds', store=store.code)
                if payload.get('store') != store.code or not isinstance(payload.get('holds'), list):
                    raise ValidationError(_('Central returned an invalid batch hold list.'))
                self.env['ab_transfer_header']._acknowledge_correction_receipts(store, destination)
                current = {row.hold_key: row for row in holds.search(domain)}
                for directive in payload['holds']:
                    vals = self._hold_values(directive)
                    prior = current.get(vals['hold_key'])
                    if prior and prior.version > vals['version']:
                        continue
                    if prior and (prior.central_batch != vals['central_batch']
                                  or prior.product_code != vals['product_code']
                                  or (prior.version == vals['version'] and prior.blocked != vals['blocked'])):
                        raise ValidationError(_('Central returned a conflicting batch hold.'))
                    if prior:
                        if prior.version < vals['version']:
                            vals['acknowledged_version'] = 0
                        prior.write(vals)
                    else:
                        current[vals['hold_key']] = holds.create(dict(vals, store_id=store.id, destination=destination))
        except (requests.RequestException, AccessError, LockError, UserError, ValueError):
            return False
        return True

    @api.model
    def _hold_values(self, row):
        if (not isinstance(row, dict) or type(row.get('version')) is not int or row['version'] <= 0
                or type(row.get('active')) is not bool or type(row.get('batch')) is not int or row['batch'] <= 0
                or not isinstance(row.get('product'), str) or not row['product']
                or not isinstance(row.get('reason'), str) or not row['reason']
                or row.get('decision') not in dict(self._fields['decision'].selection)
                or type(row.get('quantity')) is not int or not 0 <= row['quantity'] < 2**31
                or not isinstance(row.get('discrepancy'), str)):
            raise ValidationError(_('Central returned an invalid batch hold.'))
        try:
            key = str(UUID(row['key']))
        except (AttributeError, KeyError, TypeError, ValueError):
            raise ValidationError(_('Central returned an invalid batch hold.')) from None
        return dict(hold_key=key, version=row['version'], blocked=row['active'], central_batch=row['batch'],
                    product_code=row['product'], reason=row['reason'], decision=row['decision'],
                    quantity=row['quantity'], discrepancy=row['discrepancy'])


class InventoryHoldTransfer(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def inventory_management_list(self, store_id, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('transfer'):
            raise AccessError(_('Transfer access is required.'))
        holds = self.env['ab_inventory_batch_hold']
        synced = holds._refresh_holds(store)
        rows = holds.sudo().search([('store_id', '=', store.id), ('blocked', '=', True)], order='id desc')
        return {'synced': synced, 'dispatch': bool(rights.get('dispatch')),
                'rows': [dict(key=row.hold_key, batch=row.central_batch, product=row.product_code,
                              reason=row.reason, state=row.decision, quantity=row.quantity,
                              discrepancy=row.discrepancy or '') for row in rows]}

    @api.model
    def inventory_management_submit(self, store_id, key, quantity, reason='', session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        if not isinstance(key, str) or type(quantity) is not int or not 0 <= quantity < 2**31:
            raise ValidationError(_('Enter a non-negative whole physical count.'))
        if not isinstance(reason, str) or len(reason) > 4000:
            raise ValidationError(_('Enter a valid discrepancy reason.'))
        holds = self.env['ab_inventory_batch_hold']
        if not holds._refresh_holds(store):
            raise UserError(_('Central is unavailable. The recorded batch holds remain active.'))
        inventory = self.env['ab_sales_inventory']
        destination = inventory._offline_destination()
        row = holds.sudo().search(holds._hold_domain(store, destination) + [
            ('hold_key', '=', key), ('blocked', '=', True),
        ], limit=1)
        if not row or row.acknowledged_version != row.version:
            raise ValidationError(_('Refresh the hold before submitting a decision.'))
        if quantity and not reason.strip():
            batch = self.env['ab_product_source'].sudo().search([('res_id', '=', row.central_batch)], limit=1)
            if not batch or batch.product_id.code != row.product_code:
                raise ValidationError(_('The held batch has no verified local mapping.'))
            transfer = self.with_context(_inventory_correction_reservation=_CORRECTION_RESERVATION)
            header = transfer._transfer_local_header(store, key)
            if not header:
                eligible = inventory.with_context(_inventory_correction_reservation=_CORRECTION_RESERVATION)
                available = {item['source']: item['pieces'] for item in eligible._sales_local_batches(store, batch.product_id)}
                if available.get(row.central_batch, 0) < quantity:
                    raise ValidationError(_('The verified count exceeds the eligible local stock. Report a discrepancy.'))
        try:
            result = inventory._sales_stock_rpc(
                'inventory_management_decide', store=store.code, key=key, version=row.version, quantity=quantity,
                reason=reason.strip(), operator=rights.get('receiver') or self.env.user.display_name,
            )
        except (requests.RequestException, ValueError):
            raise UserError(_('Central did not confirm the decision. Refresh and retry the same count.')) from None
        vals = holds._hold_values(result)
        if (vals['hold_key'] != key or vals['version'] != row.version or not vals['blocked']
                or vals['central_batch'] != row.central_batch or vals['product_code'] != row.product_code
                or vals['quantity'] != quantity
                or (vals['decision'] in ('approved', 'reserved', 'refused') and (not quantity or reason.strip()))):
            raise ValidationError(_('Central returned a conflicting batch hold.'))
        row.write(vals)
        if vals['decision'] in ('approved', 'reserved', 'refused'):
            transfer.submit_stock_reservation(
                store.id, key, [{'batch': row.central_batch, 'pieces': quantity, 'receipt': False, 'move': False}],
                session_token=session_token,
            )
        return True

    @api.model
    def inventory_management_cancel(self, store_id, key, session_token=False):
        store = self._return_store(store_id, session_token)
        holds = self.env['ab_inventory_batch_hold']
        if not isinstance(key, str) or not holds._refresh_holds(store):
            raise UserError(_('Central is unavailable. The recorded batch holds remain active.'))
        destination = self.env['ab_sales_inventory']._offline_destination()
        hold = holds.sudo().search(holds._hold_domain(store, destination) + [
            ('hold_key', '=', key), ('blocked', '=', True),
        ], limit=1)
        if not hold or hold.decision not in ('cancellation_requested', 'cancelled'):
            raise ValidationError(_('Central must request cancellation for this reservation.'))
        return self.act_stock_reservation(store.id, key, 'cancel_reservation', session_token=session_token)

    @api.model
    def stock_reservation_available(self, store_id, session_token=False):
        store = self._return_store(store_id, session_token)
        self.env['ab_inventory_batch_hold']._refresh_holds(store)
        return super().stock_reservation_available(store_id, session_token=session_token)
