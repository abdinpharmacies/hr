from math import isclose, isfinite

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html2plaintext

from odoo.addons.ab_inventory.models.ab_product_source_inherit import AbProductSource as PostedBatchGuard
from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_transfer.models.workflow import _key, STANDALONE_RECEIPT_PREFIX

from .holds import RECOUNT_PREFIX, _RECOUNT


class CorrectionRequestHold(models.Model):
    _name = 'ab_inventory_batch_hold'
    _inherit = ['ab_inventory_batch_hold', 'mail.thread']

    is_submission = fields.Boolean(readonly=True, copy=False)
    apply_data = fields.Json(readonly=True, copy=False)

    @api.model
    def _hold_values(self, row):
        values = super()._hold_values(row)
        values['is_submission'] = row.get('correction') is True
        return values

    def _refresh_holds(self, store):
        synced = super()._refresh_holds(store)
        if synced and self._deliver_submission_acknowledgements(store):
            # Fetch the signed-off hold version before returning updated availability.
            return super()._refresh_holds(store)
        return synced

    def _deliver_submission_acknowledgements(self, store):
        destination = self.env['ab_sales_inventory']._offline_destination()
        transfers = self.env['ab_transfer_header']
        rows = self.sudo().search(self._hold_domain(store, destination) + [
            ('is_submission', '=', True), ('apply_data', '!=', False),
        ], order='id').filtered(lambda hold: not hold.apply_data.get('acknowledged'))[:100]
        delivered = False
        for row in rows:
            data = row.apply_data
            try:
                with self.env.cr.savepoint():
                    source = self.env['ab_product_source'].sudo().search([('res_id', '=', row.central_batch)])
                    if len(source) != 1 or source.product_id.code != row.product_code:
                        raise ValidationError(_('The store has no verified local batch mapping.'))
                    terms = source._stock_batch_revision(store)
                    proof = {}
                    if terms.get('batch_sales_factor'):
                        proof['package'] = [terms[name] for name in (
                            'version', 'sales_uom_id', 'batch_sales_factor', 'uom_id', 'reference_per_piece')]
                    result = transfers._transfer_rpc('inventory_management_request_applied', store, **proof,
                                                      key=row.hold_key, version=data['version'],
                                                      operator=data['operator'])
                    if result != dict(store=store.code, key=row.hold_key, state='applied'):
                        raise ValidationError(_('Central returned an invalid correction acknowledgement.'))
                    row.apply_data = dict(data, acknowledged=True)
                    row.message_post(body=_('Central confirmed application.'), subtype_xmlid='mail.mt_note')
                delivered = True
            except (requests.RequestException, AccessError, UserError):
                if not data.get('confirmation_failed'):
                    row.apply_data = dict(data, confirmation_failed=True)
                    row.message_post(body=_('Central confirmation failed. Refresh Correction Requests to retry.'),
                                     subtype_xmlid='mail.mt_note')
                continue

        return delivered

    def _submission_chatter(self):
        self.ensure_one()
        return [dict(body=html2plaintext(message.body or ''), date=fields.Datetime.to_string(message.date))
                for message in self.message_ids.sorted('id')[-30:] if message.body]


class CorrectionRequestTransfer(models.Model):
    _inherit = 'ab_transfer_header'

    def _correction_operator(self, store_id, session_token):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('receive'):
            raise AccessError(_('This correction action requires stock receive permission.'))
        return store, rights.get('receiver') or self.env.user.display_name

    @api.model
    def inventory_management_correction_requests(self, store_id, session_token=False):
        store, _operator = self._correction_operator(store_id, session_token)
        holds = self.env['ab_inventory_batch_hold'].sudo()
        if not holds._refresh_holds(store):
            return dict(synced=False, rows=[])
        result = self._transfer_rpc('inventory_management_requests', store)
        if result.get('store') != store.code or not isinstance(result.get('rows'), list):
            raise ValidationError(_('Central returned an invalid correction list.'))
        destination = self.env['ab_sales_inventory']._offline_destination()
        rows = holds.search(holds._hold_domain(store, destination) + [('is_submission', '=', True)])
        by_key = {row.hold_key: row for row in rows}
        visible = []
        for offer in result['rows']:
            hold = by_key.get(offer['key'])
            if not hold or hold.central_batch != offer['batch'] or hold.product_code != offer['product']:
                raise ValidationError(_('The local correction request does not match Central. Refresh and try again.'))
            before, after = offer['before'], offer['revision']
            state = offer['state']
            if state == 'awaiting' and hold.apply_data:
                state = 'acknowledgement'
            visible.append(dict(key=hold.hold_key, batch=hold.central_batch, product=hold.product_code,
                                reason=hold.reason, state=state, kind=offer['kind'], chatter=hold._submission_chatter(),
                                old_price=before['price'], price=after['price'],
                                old_unit=before['unit'], unit=after['unit'], delta=offer['delta']))
        return dict(synced=True, rows=visible)

    @api.model
    def inventory_management_apply_correction(self, store_id, key, session_token=False):
        store, operator = self._correction_operator(store_id, session_token)
        key = _key(key)
        holds = self.env['ab_inventory_batch_hold'].sudo()
        if not holds._refresh_holds(store):
            raise UserError(_('Central is unavailable. Refresh and retry the correction.'))
        return self._apply_correction(store, key, operator)

    def _apply_correction(self, store, key, operator, prices_only=False):
        store._sales_ledger_lock()
        holds = self.env['ab_inventory_batch_hold'].sudo()
        destination = self.env['ab_sales_inventory']._offline_destination()
        hold = holds.search(holds._hold_domain(store, destination) + [
            ('hold_key', '=', key), ('is_submission', '=', True),
        ])
        if len(hold) != 1:
            raise AccessError(_('This correction request does not belong to the selected store.'))
        if hold.apply_data:
            return dict(state='applied' if hold.apply_data.get('acknowledged') else 'acknowledgement')
        if not hold.blocked:
            raise ValidationError(_('The correction is no longer waiting for this store.'))
        source = self.env['ab_product_source'].sudo().search([('res_id', '=', hold.central_batch)])
        if len(source) != 1 or source.product_id.code != hold.product_code:
            raise ValidationError(_('The store has no verified local batch mapping.'))
        inventory = self._transfer_local('ab_inventory')
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('source_id', '=', source.id)
        saved = domain & fields.Domain('status', '=', 'saved')
        balance = 0 if prices_only else (inventory._read_group(saved, [], ['qty:sum'])[0][0] or 0)
        offer = self._transfer_rpc('inventory_management_apply_snapshot', store, key=key, version=hold.version,
                                   balance=stock_piece_payload(stock_piece_quantity(round(balance, 6))))
        if (offer.get('store') != store.code or offer.get('key') != key or offer.get('version') != hold.version
                or offer.get('batch') != hold.central_batch or offer.get('state') != 'awaiting'
                or offer.get('product') != hold.product_code or prices_only and offer.get('kind') != 'price'):
            raise ValidationError(_('Central returned a conflicting correction request.'))
        delta = stock_piece_quantity(offer['delta'])
        movement = offer['movement']
        if (bool(delta) != (type(movement) is int and movement > 0) or offer['kind'] not in ('price', 'unit', 'batch_unit')
                or offer['kind'] == 'price' and delta
                or offer['kind'] in ('unit', 'batch_unit') and (inventory.search_count(saved & fields.Domain(
                    'sync_state', 'in', ('queued', 'attention')), limit=1)
                    or stock_piece_quantity(round(balance, 6)) + delta < 0)):
            raise ValidationError(_('Resolve outstanding stock operations before applying the correction.'))
        source._install_submission_terms(store, offer)
        if delta:
            self._post_submission_delta(store, source, key, movement, delta)
        hold.apply_data = dict(version=hold.version, operator=operator, acknowledged=False)
        hold.message_post(body=_('Correction applied by %s. Waiting for Central confirmation.', operator),
                          subtype_xmlid='mail.mt_note')
        return dict(state='acknowledgement')

    def _post_submission_delta(self, store, source, key, movement, delta):
        prefix = RECOUNT_PREFIX + key
        inventory = self._transfer_local('ab_inventory')
        if inventory.search_count([
            ('store_id', '=', store.id), ('source_id', '=', source.id), ('res_id', '=', movement),
            ('header_ref', '=', prefix),
        ], limit=1):
            return
        header = self._transfer_local('ab_inventory_header').create(dict(header_ref=prefix, store_id=store.id))
        inventory.with_context(_batch_recount=_RECOUNT).create(dict(
            header_id=header.id, header_ref=prefix, store_id=store.id, status='saved',
            source_id=source.id, qty=stock_piece_payload(delta), res_id=movement,
        ))

    @api.model
    def inventory_management_list(self, store_id, session_token=False):
        result = super().inventory_management_list(store_id, session_token=session_token)
        # Keep the original reservation/recount dialog for its original request types.
        holds = self.env['ab_inventory_batch_hold'].sudo().search([
            ('store_id', '=', store_id), ('is_submission', '=', True), ('blocked', '=', True)])
        keys = set(holds.mapped('hold_key'))
        return dict(result, rows=[row for row in result['rows'] if row['key'] not in keys])


class CorrectionRequestBatch(models.Model):
    _inherit = 'ab_product_source'

    @api.model
    def _apply_submission_product(self, product, offer):
        values = offer['product_values']
        if offer['kind'] == 'price' and values == {}:
            return
        supported = {'uom_category_id', 'uom_id', 'uom_pur_id', 'u_s_num', 'u_s_name'}
        required = {'uom_category_id', 'uom_id', 'uom_pur_id'}
        invalid = ValidationError(_('Synchronize the corrected unit category and units before applying.'))
        if (offer['kind'] != 'unit' or not isinstance(values, dict) or not required <= values.keys() <= supported
                or product.id != offer['product_id'] or any(
                    type(values[field]) is not int or values[field] <= 0 for field in required)):
            raise invalid
        units = self.env['ab_product_uom'].sudo()
        category = self.env['ab_product_uom_category'].sudo().browse(values['uom_category_id']).exists()
        defaults = units.browse([values['uom_id'], values['uom_pur_id']]).exists()
        if (not category.active or set(defaults.ids) != {values['uom_id'], values['uom_pur_id']}
                or defaults.filtered(lambda unit: not unit.active or unit.category_id != category)):
            raise invalid
        if ('u_s_num' in values) != ('u_s_name' in values) or ('u_s_num' in values and (
                type(values['u_s_num']) is not int or not 0 < values['u_s_num'] < 2**31
                or not isinstance(values['u_s_name'], str) or not values['u_s_name'].strip())):
            raise invalid
        product.sudo().lock_for_update(allow_referencing=True)
        product.invalidate_recordset()
        if any(product[field].id != value if field in required else product[field] != value
               for field, value in values.items()):
            product.sudo().write(values)

    def _install_submission_terms(self, store, offer):
        self.ensure_one()
        invalid = ValidationError(_('The batch terms do not match the approved correction.'))
        original, revision = offer['original'], offer['revision']
        if (self.res_id != offer['batch'] or self.product_id.id != offer['product_id']
                or original.get('version') != 1 or type(revision.get('version')) is not int
                or revision['version'] <= 1 or type(revision.get('uom_id')) is not int
                or type(revision.get('price')) not in (int, float)
                or not isfinite(revision['price']) or revision['price'] <= 0):
            raise invalid
        self.lock_for_update()
        self.invalidate_recordset()
        current = self._stock_batch_revision(store)
        if current['version'] > revision['version']:
            return
        changes = {}
        if offer['kind'] == 'price' and current.get('batch_sales_factor') and any(
                current.get(field) != revision.get(field)
                for field in ('batch_sales_factor', 'sales_uom_id', 'uom_id', 'reference_per_piece')):
            raise invalid
        if 'batch_sales_factor' in revision:
            sales = self.env['ab_product_uom'].sudo().browse(revision['sales_uom_id']).exists()
            stock = self.env['ab_product_uom'].sudo().browse(revision['uom_id']).exists()
            if (not revision.get('batch_only') or not sales or not stock or not sales.active or not stock.active
                    or not sales.category_id.active or sales.category_id != stock.category_id
                    or sales.category_id.id != revision['category_id'] or sales.factor <= 0 or stock.factor <= 0
                    or sales.factor != revision['batch_sales_factor'] or stock.factor != revision['reference_per_piece']
                    or stock.factor != revision['unit_factor'] or stock.factor != revision['stock_reference_per_piece']
                    or not isclose(revision['reference_price'] * sales.factor, revision['price'])):
                raise invalid
        if offer['kind'] == 'unit':
            self._apply_submission_product(self.product_id, offer)
            unit = self.env['ab_product_uom'].sudo().browse(revision['uom_id']).exists()
            if (not unit.active or unit.category_id != self.product_id.uom_category_id
                    or self.product_id.uom_id.id != revision.get('corrected_sale_unit_id')
                    or not isclose(unit.factor, revision['unit_factor'], rel_tol=0, abs_tol=1e-8)):
                raise invalid
            changes = dict(uom_id=unit.id, sales_reference_per_piece=revision['reference_per_piece'])
        elif offer['kind'] == 'batch_unit':
            unit = self.env['ab_product_uom'].sudo().browse(revision['uom_id']).exists()
            sales_unit = sales if revision.get('batch_sales_factor') else (self.uom_sales_id or self.product_id.uom_id)
            if (offer['product_values'] != {} or revision.get('batch_only') is not True
                    or not unit.active or not unit.category_id.active
                    or unit.category_id.id != revision.get('category_id')
                    or not sales_unit.active or sales_unit.id != revision.get('sales_uom_id')
                    or not isclose(unit.factor, revision['unit_factor'], rel_tol=0, abs_tol=1e-8)
                    or not isclose(unit.factor, revision['stock_reference_per_piece'], rel_tol=0, abs_tol=1e-8)
                    or not isclose(sales_unit.factor, revision.get('batch_sales_factor', revision['reference_per_piece']), rel_tol=0, abs_tol=1e-8)):
                raise invalid
            # Receipts and returns keep their recorded local batch fields; normal sales use the revision.
        elif offer['kind'] == 'price':
            changes = dict(price=revision['price'])
        else:
            raise invalid
        # Price correction deliberately writes only the selected batch's selling price.
        changed = {key: value for key, value in changes.items()
                   if (self[key].id if self._fields[key].type == 'many2one' else self[key]) != value}
        if changed:
            # A verified correction can edit these operational fields on a posted local batch.
            super(PostedBatchGuard, self.sudo().with_context({})).write(changed)
        self._install_recount_revision(store, original, revision)

    @api.model
    def _import_receipt_batches(self, store, key, lines, snapshot):
        fixes = snapshot.get('fixes', [])
        unit_fixes = {offer['batch']: offer for offer in fixes
                      if offer.get('kind') == 'unit' and 'product_values' in offer}
        price_fixes = {offer['batch']: offer for offer in fixes if offer.get('kind') == 'price'}
        if not unit_fixes and not price_fixes:
            return super()._import_receipt_batches(store, key, lines, snapshot)
        self._receipt_snapshot(store, key, lines, snapshot)
        if price_fixes:
            expected = {row['batch']: row for row in snapshot['batches']}
            if not price_fixes.keys() <= expected.keys() or any(
                    offer['revision']['price'] != expected[ref]['price'] for ref, offer in price_fixes.items()):
                raise ValidationError(_('The batch terms do not match the approved correction.'))
            existing = self.sudo().search(fields.Domain('res_id', 'in', list(price_fixes)))
            for source in existing:
                price = price_fixes[source.res_id]
                unit = unit_fixes.get(source.res_id)
                if unit and unit['revision']['version'] < price['revision']['version']:
                    source._install_submission_terms(store, unit)
                source._install_submission_terms(store, price)
        batches = []
        for row in snapshot['batches']:
            offer = unit_fixes.get(row['batch'])
            if offer:
                product = self.env['ab_product'].sudo().browse(offer['product_id']).exists()
                self._apply_submission_product(product, offer)
                revision = offer['revision']
                row = dict(row, uom_id=revision['uom_id'], unit_factor=revision['unit_factor'],
                           reference_per_piece=revision['reference_per_piece'])
            batches.append(row)
        receipt_prices = {row['batch']: row['price'] for row in batches}
        adjusted_lines = []
        for line in lines:
            offer = unit_fixes.get(line['batch'])
            if offer:
                revision = offer['revision']
                line = dict(line, reference_per_piece=revision['reference_per_piece'])
                if 'reference_price' in line:
                    line['reference_price'] = receipt_prices[line['batch']] / revision['unit_factor']
            adjusted_lines.append(line)
        return super()._import_receipt_batches(store, key, adjusted_lines, dict(snapshot, batches=batches))


class CorrectionReceiptLedger(models.Model):
    _inherit = 'ab_inventory'

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        receipts = moves.sudo().filtered(lambda move: move.status == 'saved' and move.qty > 0 and (
            move.header_ref.startswith(('branch-stock/', STANDALONE_RECEIPT_PREFIX))
            or move.header_ref.startswith('transfer/') and move.model_ref == 'ab_transfer_line'
        ))
        if receipts:
            receipts._apply_receipt_submissions()
        return moves

    def _apply_receipt_submissions(self):
        headers = self.env['ab_inventory_header'].sudo().browse(set(self.mapped('header_id'))).exists()
        transfers = self.env['ab_transfer_header']
        for header in headers:
            if header.header_ref.startswith(STANDALONE_RECEIPT_PREFIX):
                receipt = dict(kind='standalone', key=str(header.res_id))
            elif header.header_ref.startswith('transfer/'):
                receipt = dict(kind='transfer', key=header.transfer_key)
            elif (header.sales_purchase_payload or {}).get('key'):
                receipt = dict(kind='purchase', key=header.sales_purchase_payload['key'])
            else:
                continue
            store = header.store_id
            sources = self.filtered(lambda move: move.header_id == header.id).source_id
            by_batch = {source.res_id: source for source in sources if source.res_id}
            if not by_batch:
                continue
            for start in range(0, len(by_batch), 100):
                batches = list(by_batch)[start:start + 100]
                result = transfers._transfer_rpc('inventory_management_receipt_fixes', store,
                                                 batches=batches, receipt=receipt)
                if result.get('store') != store.code:
                    raise ValidationError(_('Central returned a correction for another store.'))
                for offer in result.get('fixes', []):
                    if 'product_values' in offer:
                        by_batch[offer['batch']]._install_submission_terms(store, offer)
                for item in result.get('adjustments', []):
                    delta = stock_piece_quantity(item['quantity'])
                    if delta:
                        transfers._post_submission_delta(store, by_batch[item['batch']],
                                                         _key(item['key']), item['movement'], delta)
