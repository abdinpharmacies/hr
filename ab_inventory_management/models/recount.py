from math import isclose, isfinite

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_transfer.models.workflow import _key


from .holds import RECOUNT_PREFIX, _RECOUNT


class Batch(models.Model):
    _inherit = 'ab_product_source'

    revision_history = fields.Json(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any('revision_history' in vals for vals in vals_list):
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'revision_history' in vals and (
                set(vals) != {'revision_history'} or not self.env.su
                or self.env.context.get('_batch_recount') is not _RECOUNT):
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().write(vals)

    def _stock_batch_revision(self, store, version=None):
        self.ensure_one()
        history = self.sudo().revision_history or {}
        version = history.get('stores', {}).get(str(store.id), 1) if version is None else version
        if version == 1 and not history.get('1'):
            return super()._stock_batch_revision(store, version)
        values = history.get(str(version))
        if not values:
            raise ValidationError(_('The recorded batch revision is unavailable.'))
        return values

    def _install_recount_revision(self, store, original, revision):
        self.ensure_one()
        history = dict(self.sudo().revision_history or {})
        for values in (original, revision):
            version = str(values['version'])
            if version in history and history[version] != values:
                raise ValidationError(_('Central returned a conflicting batch revision.'))
            history[version] = values
        history['stores'] = {**history.get('stores', {}), str(store.id): revision['version']}
        self.sudo().with_context(_batch_recount=_RECOUNT).write({'revision_history': history})


class BatchHold(models.Model):
    _inherit = 'ab_inventory_batch_hold'

    def _refresh_holds(self, store):
        synced = super()._refresh_holds(store)
        if synced:
            self.env['ab_transfer_header']._acknowledge_recounts(store)
        return synced


class RecountTransfer(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def inventory_management_list(self, store_id, session_token=False):
        result = super().inventory_management_list(store_id, session_token=session_token)
        store, rights = self._transfer_scope(store_id, session_token)
        result.update(recounts=[], receive=bool(rights.get('receive')))
        if not result['synced']:
            return result
        try:
            response = self._transfer_rpc('inventory_management_recounts', store)
        except (AccessError, UserError):
            return dict(result, synced=False)
        if response.get('store') != store.code or not isinstance(response.get('rows'), list):
            raise ValidationError(_('Central returned an invalid recount list.'))
        result['recounts'] = response['rows']
        recounts = {row['key'] for row in result['recounts']}
        result['rows'] = [row for row in result['rows'] if row['key'] not in recounts]
        return result

    def _recount_hold(self, store, key):
        inventory = self.env['ab_sales_inventory']
        store = inventory._sales_stock_scope(store)
        destination = inventory._offline_destination()
        hold = self.env['ab_inventory_batch_hold'].sudo().search([
            ('store_id', '=', store.id), ('destination', '=', destination), ('hold_key', '=', key),
            ('blocked', '=', True),
        ])
        if len(hold) != 1 or hold.acknowledged_version != hold.version:
            raise ValidationError(_('Refresh the batch recount before continuing.'))
        return hold

    def _recount_source_balance(self, store, hold):
        source = self.env['ab_product_source'].sudo().search([('res_id', '=', hold.central_batch)])
        if len(source) != 1 or source.product_id.code != hold.product_code:
            raise ValidationError(_('The store has no verified local batch mapping.'))
        qty = self.env['ab_inventory'].sudo()._read_group([
            ('store_id', '=', store.id), ('source_id', '=', source.id), ('status', '=', 'saved'),
        ], [], ['qty:sum'])[0][0] or 0
        return source, stock_piece_quantity(round(qty, 6))

    @api.model
    def inventory_management_count_recount(self, store_id, key, counted, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        if type(counted) is not int or not 0 <= counted < 2**31:
            raise ValidationError(_('Enter a non-negative whole physical count.'))
        key = _key(key)
        store._sales_ledger_lock()
        hold = self._recount_hold(store, key)
        _source, balance = self._recount_source_balance(store, hold)
        # Only advertise category support for a cross-category recount. Older
        # Central versions return no category and keep the original RPC shape.
        response = self._transfer_rpc('inventory_management_recounts', store)
        if response.get('store') != store.code or not isinstance(response.get('rows'), list):
            raise ValidationError(_('Central returned an invalid recount list.'))
        category_id = next((row.get('category_id') for row in response['rows']
                            if row.get('key') == key and row.get('version') == hold.version), False)
        category = {}
        if category_id:
            if type(category_id) is not int or not self.env['ab_product_uom_category'].sudo().browse(
                    category_id).exists().active:
                raise ValidationError(_('Synchronize the corrected unit category before confirming the recount.'))
            category['category_id'] = category_id
        return self._transfer_rpc('inventory_management_recount_count', store, key=key, version=hold.version,
                                  balance=stock_piece_payload(balance), counted=counted,
                                  operator=rights.get('receiver') or self.env.user.display_name, **category)

    def _validate_recount_offer(self, offer, hold, source, balance):
        invalid = ValidationError(_('The stock or unit does not match the approved recount.'))
        if (offer.get('store') != hold.store_id.code or offer.get('key') != hold.hold_key
                or offer.get('version') != hold.version or offer.get('batch') != hold.central_batch
                or offer.get('product_id') != source.product_id.id):
            raise invalid
        try:
            delta = stock_piece_quantity(offer.get('delta'))
            if stock_piece_quantity(offer.get('balance')) != balance or delta > 0 or balance + delta < 0:
                raise invalid
        except ValueError:
            raise invalid from None
        original, revision = offer.get('original'), offer.get('revision')
        if (not isinstance(original, dict) or original.get('version') != 1 or not isinstance(revision, dict)
                or type(revision.get('version')) is not int or revision['version'] <= 1
                or type(revision.get('uom_id')) is not int):
            raise invalid
        unit = self.env['ab_product_uom'].sudo().browse(revision['uom_id']).exists()
        factor = revision.get('unit_factor')
        original_rate = original.get('reference_per_piece')
        if (not unit or not unit.active or not unit.category_id.active
                or type(factor) not in (int, float) or not isfinite(factor) or factor <= 0
                or not isclose(unit.factor, factor, abs_tol=1e-8, rel_tol=0)
                or type(original_rate) not in (int, float) or not isfinite(original_rate) or original_rate <= 0
                or not isclose(source.sales_reference_per_piece, original_rate,
                               abs_tol=1e-8, rel_tol=0)
                or original.get('uom_id') != source.uom_id.id
                or (type(offer.get('movement')) is not int or offer['movement'] <= 0) and delta
                or offer.get('movement') is not False and not delta):
            raise invalid
        if 'category_id' in revision:
            sales_unit = source.product_id.uom_id
            original_price = original.get('price')
            if (type(revision['category_id']) is not int or unit.category_id.id != revision['category_id']
                    or unit.category_id == source.product_id.uom_category_id
                    or not sales_unit.active or sales_unit != source.uom_id
                    or sales_unit.category_id != source.product_id.uom_category_id
                    or type(revision.get('sales_uom_id')) is not int or revision['sales_uom_id'] != sales_unit.id
                    or original.get('unit_factor') != sales_unit.factor
                    or revision.get('reference_per_piece') != sales_unit.factor
                    or revision.get('stock_reference_per_piece') != factor
                    or any(revision.get(key) != original.get(key) for key in ('price', 'unit_cost', 'expiry'))
                    or type(original_price) not in (int, float) or not isfinite(original_price)
                    or revision.get('reference_price') != original_price / sales_unit.factor):
                raise invalid
        elif unit not in source.product_id.uom_ids or revision.get('reference_per_piece') != factor:
            raise invalid
        return stock_piece_payload(delta)

    @api.model
    def inventory_management_receive_recount(self, store_id, key, session_token=False):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('receive'):
            raise AccessError(_('This transfer action is not permitted.'))
        key = _key(key)
        store._sales_ledger_lock()
        prior = self._transfer_local_header(store, key)
        if prior and (prior.header_ref or '').startswith(RECOUNT_PREFIX):
            return {'state': 'received'}
        hold = self._recount_hold(store, key)
        source, balance = self._recount_source_balance(store, hold)
        snapshot = self._transfer_rpc('inventory_management_recount_snapshot', store, key=key, version=hold.version)
        delta = self._validate_recount_offer(snapshot, hold, source, balance)
        category = ({'category_id': snapshot['revision']['category_id']}
                    if 'category_id' in snapshot['revision'] else {})
        response = self._transfer_rpc('inventory_management_receive_recount', store, key=key, version=hold.version,
                                      operator=rights.get('receiver') or self.env.user.display_name, **category)
        if response != dict(snapshot, state='received'):
            raise ValidationError(_('Central did not confirm this recount. Retry the original request.'))
        source._install_recount_revision(store, snapshot['original'], snapshot['revision'])
        header = self._transfer_local('ab_inventory_header').create(dict(
            header_ref=RECOUNT_PREFIX + key, store_id=store.id, transfer_key=key,
            transfer_outbox=dict(recount_ack=True, version=hold.version, destination=hold.destination),
        ))
        if delta:
            self._transfer_local('ab_inventory').with_context(_batch_recount=_RECOUNT).create(dict(
                header_id=header.id, header_ref=header.header_ref, store_id=store.id, status='saved',
                source_id=source.id, qty=delta, res_id=snapshot['movement'],
            ))
        return {'state': 'received'}

    def _acknowledge_recounts(self, store):
        headers = self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', store.id), ('header_ref', '=like', RECOUNT_PREFIX + '%'),
        ])
        destination = self.env['ab_sales_inventory']._offline_destination()
        for header in headers.filtered(lambda h: isinstance(h.transfer_outbox, dict)
                                       and h.transfer_outbox.get('recount_ack')
                                       and h.transfer_outbox.get('destination') == destination)[:100]:
            payload = header.transfer_outbox
            try:
                with self.env.cr.savepoint():
                    result = self._transfer_rpc('inventory_management_recount_applied', store,
                                                key=header.transfer_key, version=payload['version'])
                    if result != {'store': store.code, 'key': header.transfer_key, 'state': 'applied'}:
                        raise ValidationError(_('Central returned an invalid recount acknowledgement.'))
                    header.write({'transfer_outbox': dict(payload, recount_ack=False)})
            except (requests.RequestException, AccessError, UserError):
                continue


class RecountMovement(models.Model):
    _inherit = 'ab_inventory'

    @api.model_create_multi
    def create(self, vals_list):
        if (any((vals.get('header_ref') or '').startswith(RECOUNT_PREFIX) for vals in vals_list)
                and self.env.context.get('_batch_recount') is not _RECOUNT):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
        return super().create(vals_list)

    def _posted_sales_movements(self):
        return super()._posted_sales_movements() | self.filtered(
            lambda move: (move.header_ref or '').startswith(RECOUNT_PREFIX))

    def _sales_batch_revision(self):
        self.ensure_one()
        header = self.env['ab_inventory_header'].sudo().browse(self.header_id)
        return (header.transfer_outbox or {}).get('batch_revisions', {}).get(
            self._recount_movement_key(), super()._sales_batch_revision(),
        )

    def _recount_movement_key(self):
        self.ensure_one()
        return f'{self.model_ref}:{self.res_id}:{self.source_id.id}'


class SalesMovement(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    def _post_sales_movements(self, store, operation, postings):
        source_model = self.env['ab_product_source'].sudo()
        sources = {s.id: s for s in source_model.browse({source for _, _, source, _ in postings})}
        return_lines = self.env['ab_sales_return_line'].sudo().browse({
            line for model, line, _, _ in postings if model == 'ab_sales_return_line'})
        evidence = {}
        sold_lines = self.env['ab_sales_line'].sudo().browse(return_lines.mapped('sale_line_id'))
        for original in sold_lines.header_id:
            issued, _previous = self.env['ab_sales_return_header']._sales_return_batch_evidence(original)
            evidence.update(self.env['ab_sales_return_header']._return_batch_versions(original, issued))
        return_to_line = {line.id: line.sale_line_id for line in return_lines}
        versions, quarantine = {}, set()
        for model, line, source, _qty in postings:
            active = sources[source]._stock_batch_revision(store)['version']
            version = evidence.get((return_to_line[line], source), 1) if model == 'ab_sales_return_line' else active
            key = f'{model}:{line}:{source}'
            if version != 1:
                versions[key] = version
            if model == 'ab_sales_return_line' and version != active:
                quarantine.add((line, source))
        moves = super(SalesMovement, self.with_context(_recount_return_quarantine=(_RECOUNT, quarantine)))._post_sales_movements(
            store, operation, postings)
        if versions:
            self.env['ab_transfer_header']._transfer_local('ab_inventory_header').browse(
                list(set(moves.mapped('header_id')))).write({'transfer_outbox': {'batch_revisions': versions}})
        return moves
