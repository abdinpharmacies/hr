import hashlib
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from math import isfinite
from uuid import UUID, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity

from .received_documents import _RECEIVING
from .sales_metadata import sales_metadata

_STOCK_EVENT_FIELDS = {'token', 'store', 'kind', 'document', 'occurred_at', 'amount', 'lines', 'parent'}
_STOCK_VERSION_FIELDS = {'stock_epoch', 'stock_sequence', 'stock_date'}
_STOCK_LINE_FIELDS = {'line', 'product', 'unit', 'factor', 'qty', 'price', 'original_line', 'batches'}


def _sale_metadata(payload, mapped):
    try:
        return sales_metadata(payload, mapped)
    except ValueError:
        raise _invalid() from None


_HARDWARE_PREFIX = 'hdd:'
_HARDWARE_PLACEHOLDERS = {
    '0', 'none', 'null', 'unknown', 'to be filled by o.e.m.', 'to be filled by oem',
}


def _invalid():
    return ValidationError(_('Invalid sales stock request.'))


def _uuid(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise _invalid() from None


def _hardware_origin(value):
    if not isinstance(value, str) or not value.startswith(_HARDWARE_PREFIX):
        raise _invalid()
    serial = value[len(_HARDWARE_PREFIX):]
    if (not serial or len(serial) > 128 or serial != serial.strip()
            or serial.startswith('---') or serial.lower() in _HARDWARE_PLACEHOLDERS
            or set(serial) == {'0'} or any(ord(char) < 32 or ord(char) == 127 for char in serial)):
        raise _invalid()
    return value


def _sales_origin(value):
    return _hardware_origin(value) if isinstance(value, str) and value.startswith(_HARDWARE_PREFIX) else _uuid(value)


def _number(value, positive=False):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise _invalid() from None
    if not number.is_finite() or number < 0 or number > 10 ** 12 or (positive and not number):
        raise _invalid()
    return number


def _batch_price_matches(expected, billed, catalog, highest):
    tolerance = Decimal('0.005')
    return (abs(expected - billed) <= tolerance
            or (highest is not None and catalog > highest
                and expected == highest and abs(billed - catalog) <= tolerance))


class SalesBatch(models.Model):
    _inherit = 'ab_product_source'

    def _batch_sales_quantity(self, store, pieces):
        terms = self._stock_batch_revision(store)
        unit = self.product_id.uom_id
        if self.uom_sales_id and not (terms.get('corrected_sale_unit_id') or terms.get('sales_uom_id')):
            unit = self.uom_sales_id
        factor = terms.get('batch_sales_factor') or unit.factor
        return pieces * terms['reference_per_piece'] / float(_number(factor, True))

    def _stock_batch_revision(self, store, version=None):
        """Operational terms, separate from the source document's recorded values."""
        self.ensure_one()
        if version not in (None, 1):
            raise _invalid()
        batch = self.sudo().with_context(lang='en_US')
        unit_factor = float(_number(batch.basis_unit_factor, True))
        per_piece = float(_number(batch.basis_box_factor, True) / _number(batch.basis_physical_per_box, True))
        return dict(
            version=1, uom_id=batch.uom_id.id, unit=batch.recorded_unit_name or batch.uom_id.name,
            unit_factor=unit_factor, reference_per_piece=per_piece, reference_price=batch.price / unit_factor,
            price=batch.price, purchase_price=batch.purchase_price, unit_cost=batch.unit_cost,
            qty=batch.qty, bonus=batch.bonus, discount=batch.extra_discount_percentage,
            expiry=fields.Date.to_string(batch.exp_date),
            tax_rates=[dict(id=tax.id, percentage=tax.percentage, apply_on_total=tax.apply_on_total)
                       for tax in batch.taxes_ids.sorted('id')],
            unit_tax=batch.unit_taxes_value,
            line_cost=batch.qty * batch.purchase_price * (1 - batch.extra_discount_percentage / 100)
                      + (batch.qty + batch.bonus) * batch.unit_taxes_value,
        )


class SalesReplica(models.Model):
    _inherit = 'ab_replica_db'

    receive_branch_sales = fields.Boolean(string='Receive branch sales', groups='base.group_system', copy=False)
    sales_api_user_id = fields.Many2one('res.users', string='Sales API User', groups='base.group_system', copy=False)
    sales_origin = fields.Char(string='Sales Branch Identity', groups='base.group_system', copy=False)

    @api.constrains('sales_origin')
    def _check_sales_origin(self):
        for replica in self.filtered('sales_origin'):
            if _sales_origin(replica.sales_origin) != replica.sales_origin:
                raise _invalid()

    def _sales_journal_origin(self):
        self.ensure_one()
        if self.sales_origin.startswith(_HARDWARE_PREFIX):
            return f'{self.db_serial}-{self.sales_origin}'
        return self.sales_origin


class SalesStockStore(models.Model):
    _inherit = 'ab_store'

    sales_company_id = fields.Many2one('res.company', string='Sales Stock Company',
                                       default=lambda self: self.env.company, groups='base.group_system')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, groups='base.group_system')

    sales_stock_revision = fields.Integer(groups='base.group_system', copy=False)


class InventoryMove(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[
        ('ab_sales_line', 'Sales Line'), ('ab_sales_return_line', 'Sales Return Line'),
    ], ondelete={'ab_sales_line': 'set default', 'ab_sales_return_line': 'set default'})

    def write(self, vals):
        if any(row.status == 'saved' and row.header_ref.startswith(('branch-sale/', 'branch-return/', 'branch-cancel/'))
               for row in self):
            raise AccessError(_('Posted sales stock movements cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sales_stock(self):
        if any(row.status == 'saved' and row.header_ref.startswith(('branch-sale/', 'branch-return/', 'branch-cancel/'))
               for row in self):
            raise AccessError(_('Posted sales stock movements cannot be deleted.'))


class StockProcess(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    @api.model
    def _post_sales_movements(self, store, request, postings):
        self._check_store(store.id)
        ref = f"branch-{request.snapshot['kind']}/{request.request_id}"
        header = self.env['ab_inventory_header'].sudo().create({
            'store_id': store.id, 'header_ref': ref, 'model_ref': request._name, 'res_id': request.id,
        })
        return self.env['ab_inventory'].sudo().create([
            dict(header_id=header.id, header_ref=ref, store_id=store.id, status='saved',
                 model_ref=model, res_id=line, source_id=source, qty=qty)
            for model, line, source, qty in postings
        ]).ids


class SalesReceiver(models.Model):
    _name = 'ab_sales_sync_request'
    _description = 'Branch sales stock request'
    _rec_name = 'request_id'

    replica_id = fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict', index=True)
    request_id = fields.Char(required=True, readonly=True, index=True)
    source_reference = fields.Char(required=True, readonly=True)
    payload_hash = fields.Char(required=True, readonly=True)
    snapshot = fields.Json(required=True, readonly=True)
    result = fields.Json(readonly=True)
    _request_unique = models.Constraint('UNIQUE(replica_id, request_id)', 'Sales stock request already exists.')
    _document_unique = models.Constraint('UNIQUE(replica_id, source_reference)', 'Sales stock event already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        self._check_journal()
        return super().create(vals_list)

    def write(self, vals):
        self._check_journal()
        if set(vals) != {'result'} or any(row.result for row in self):
            raise AccessError(_('Sales stock requests are immutable.'))
        return super().write(vals)

    def _update_inventory_review_result(self, *, movement=None, reason=None):
        self.ensure_one()
        self._check_journal()
        snapshot = self.snapshot
        result = dict(self.result)
        row = snapshot.get('payload', {}).get('movement', {})
        if (snapshot.get('schema') != 'branch-delivery-review-1' or snapshot.get('operation') != 'inventory.post'
                or result.get('state') != 'needs_review' or (movement is None) == (reason is None)):
            raise _invalid()
        if movement is not None:
            if (movement.status != 'saved' or movement.db_serial != self.replica_id.db_serial
                    or (movement.store_id.id, movement.res_id, movement.model_ref, movement.source_id.id,
                        stock_piece_quantity(movement.qty))
                    != (snapshot['store_id'], row['res_id'], row['model_ref'], row['source'],
                        stock_piece_quantity(row['qty']))):
                raise _invalid()
            result.update(state='posted', movement_id=movement.id)
            result.pop('stock_reason', None)
        elif reason == result.get('reason'):
            result.pop('stock_reason', None)
        else:
            result['stock_reason'] = reason
        if result != self.result:
            # Preserve the original snapshot, identity, fingerprint, and review reason.
            return super().write({'result': result})
        return True

    def _check_journal(self):
        if not self.env.su or self.env.context.get('_sales_receiver') is not _RECEIVING:
            raise AccessError(_('Only the sales receiver can maintain its journal.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_uninstall(self):
        raise AccessError(_('Sales stock requests cannot be deleted.'))

    @api.model
    def _replica_scope(self, serial, write=False):
        group = 'group_sales_stock_api_poster' if write else 'group_sales_stock_api_reader'
        if (self.env.su or not self.env.user.has_group(f'ab_sales.{group}')
                or type(serial) is not int or serial <= 0):
            raise AccessError(_('Branch sales stock access is unavailable.'))
        replicas = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('db_serial', '=', serial),
            ('sales_api_user_id', '=', self.env.uid), ('receive_branch_sales', '=', True),
        ], limit=2)
        if len(replicas) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        stores = self.env['ab_store'].search([
            ('id', 'in', replicas.allowed_sales_store_ids.ids),
            ('active', '=', True), ('allow_sale', '=', True),
        ]).filtered(lambda store: store.sudo().sales_company_id.id in self.env.companies.ids)
        if not stores:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        return replicas, stores

    @api.model
    def _require_sales_origin(self, replica, origin):
        try:
            supplied = _sales_origin(origin)
        except ValidationError:
            raise AccessError(_('Branch sales stock access is unavailable.')) from None
        if not replica.sales_origin or supplied != replica.sales_origin:
            raise AccessError(_('Branch sales stock access is unavailable.'))

    @api.model
    def _scope(self, serial, origin, write=False):
        replica, stores = self._replica_scope(serial, write=write)
        self._require_sales_origin(replica, origin)
        return replica, stores

    @api.model
    def _balances(self, stores, products=None):
        domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('status', '=', 'saved')
        domain &= fields.Domain('source_id', '!=', False)
        if products is not None:
            domain &= fields.Domain('source_id.product_id.code', 'in', products)
        rows = self.env['ab_inventory']._read_group(domain, ['store_id', 'source_id'], ['qty:sum'])
        self.env['ab_product_source'].browse([source.id for _, source, _ in rows]).check_access('read')
        return rows

    @api.model
    def stock_status(self, serial, origin, store):
        replica, stores = self._replica_scope(serial)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        self.env['ab_inventory'].check_access('read')
        if not replica.sales_origin:
            self._enroll_sales_hardware(serial, origin, selected)
        else:
            self._require_sales_origin(replica, origin)
        return {'store': store, 'state': 'available'}

    @api.model
    def _enroll_sales_hardware(self, serial, origin, selected):
        try:
            hardware_origin = _hardware_origin(origin)
        except ValidationError:
            raise AccessError(_('Branch sales stock access is unavailable.')) from None
        replica, stores = self._replica_scope(serial, write=True)
        if selected not in stores:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        replica.lock_for_update()
        replica.invalidate_recordset()
        current, stores = self._replica_scope(serial, write=True)
        if current != replica or selected not in stores:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        if replica.sales_origin:
            self._require_sales_origin(replica, hardware_origin)
        else:
            replica.write({'sales_origin': hardware_origin})

    @api.model
    def stock_batches(self, serial, origin, store, codes):
        stores = self._scope(serial, origin)[1]
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        self._validate_codes(codes)
        today = fields.Date.context_today(self)
        rows = []
        for movement_store, source, qty in self._balances(selected, codes):
            if qty <= 0 or (source.exp_date and source.exp_date < today):
                continue
            terms = source._stock_batch_revision(movement_store)
            rows.append({
                'source': source.id, 'product': source.product_id.code, 'pieces': stock_piece_payload(qty),
                'reference_per_piece': terms['reference_per_piece'],
                'reference_price': terms['reference_price'],
                'expiry': fields.Date.to_string(source.exp_date),
            })
        return dict(store=store, at=fields.Datetime.to_string(fields.Datetime.now()), rows=rows)

    @api.model
    def store_totals(self, serial, origin, codes):
        _, stores = self._scope(serial, origin)
        self._validate_codes(codes)
        balances = defaultdict(float)
        today = fields.Date.context_today(self)
        for store, source, qty in self._balances(stores, codes):
            if not source.exp_date or source.exp_date >= today:
                balances[store.code, source.product_id.code] += source._batch_sales_quantity(store, qty)
        products = self.env['ab_product'].search([('code', 'in', codes)])
        if len(products) != len(set(products.mapped('code'))):
            raise _invalid()
        return {
            'at': fields.Datetime.to_string(fields.Datetime.now()), 'found': products.mapped('code'),
            'rows': [dict(code=store.code, name=store.name, product=product.code,
                          qty=round(balances[store.code, product.code], 8),
                          unit=product.uom_id.name) for store in stores for product in products],
        }

    @api.model
    @api.readonly
    def store_totals_all_branches(self, serial, origin, store, codes):
        """Return a company-wide, display-only snapshot for an enrolled store."""
        assigned = self._scope(serial, origin)[1]
        selected = assigned.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        self._validate_codes(codes)
        stores = self.env['ab_store'].sudo().search([
            ('active', '=', True), ('allow_sale', '=', True),
            ('sales_company_id', '=', selected.sudo().sales_company_id.id),
        ], order='code, id')
        if not all(stores.mapped('code')) or len(stores) != len(set(stores.mapped('code'))):
            raise _invalid()

        products = self.env['ab_product'].search([('code', 'in', codes)])
        if len(products) != len(set(products.mapped('code'))):
            raise _invalid()
        balances = defaultdict(float)
        today = fields.Date.context_today(self)
        if products:
            for location, source, qty in self._balances(stores, products.mapped('code')):
                if not source.exp_date or source.exp_date >= today:
                    balances[location.id, source.product_id.code] += source._batch_sales_quantity(location, qty)

        rows = []
        for product in products:
            rows.append(dict(code=product.code, unit=product.uom_id.name, quantities=[
                round(balances[location.id, product.code], 8) for location in stores
            ]))
        return {
            'at': fields.Datetime.to_string(fields.Datetime.now()),
            'stores': [dict(code=location.code, name=location.name) for location in stores],
            'products': rows,
        }

    @api.model
    @api.readonly
    def store_totals_for_stock_readers(self, codes):
        """Read aggregate sellable stock without a replica or selected-store scope."""
        if not self.env.user.has_group('ab_sales.group_sales_stock_api_reader'):
            raise AccessError(_('Branch sales stock access is unavailable.'))
        self._validate_codes(codes)

        # The Reader role authorizes this aggregate across all active stores,
        # not unrestricted inventory records or posting through this service.
        reader = self.sudo().with_context(active_test=True, lang='en_US')
        stores = reader.env['ab_store'].search([('active', '=', True)], order='code, id')
        products = reader.env['ab_product'].search([('code', 'in', codes)])
        by_code = {product.code: product for product in products}
        if len(by_code) != len(products):
            raise _invalid()

        totals = defaultdict(float)
        unknown = set()
        today = fields.Date.context_today(reader)
        if products:
            for store, source, qty in reader._balances(stores, list(by_code)):
                if not qty or (source.exp_date and source.exp_date < today):
                    continue
                key = (source.product_id.code, store.id)
                try:
                    if not isfinite(qty):
                        raise _invalid()
                    terms = source._stock_batch_revision(store)
                    if terms.get('batch_sales_factor') or source.uom_sales_id:
                        totals[key] += source._batch_sales_quantity(store, qty) * source.product_id.uom_id.factor
                    else:
                        totals[key] += qty * reader._reference_per_piece(source)
                except ValidationError:
                    unknown.add(key)

        rows = []
        for code, product in by_code.items():
            quantities = []
            try:
                factor = float(_number(product.uom_id.factor, True))
            except ValidationError:
                factor = 0
            for store in stores:
                key = (code, store.id)
                qty = totals[key] / factor if factor and key not in unknown else None
                quantities.append(round(qty, 8) if qty is not None and isfinite(qty) else None)
            rows.append(dict(code=code, unit=product.uom_id.name or '', quantities=quantities))
        return {
            'at': fields.Datetime.to_string(fields.Datetime.now()),
            'stores': [dict(id=store.id, code=store.code or '', name=store.name) for store in stores],
            'products': rows,
        }

    @api.model
    def _validate_codes(self, codes):
        if not isinstance(codes, list) or not 0 < len(codes) <= 200 or any(
                not isinstance(code, str) or not 0 < len(code) <= 128 for code in codes):
            raise _invalid()

    @api.model
    def _reference_per_piece(self, source):
        return float(_number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True))

    @api.model
    def _purchase_store(self, serial, origin, code, write=False):
        replica, stores = self._scope(serial, origin, write=write)
        store = stores.filtered(lambda record: record.code == code)
        if len(store) != 1 or 'ab_purchase_header' not in self.env:
            raise AccessError(_('Branch purchase receipts are unavailable.'))
        return replica, store, self.env['ab_purchase_header'].with_context(lang='en_US')

    @api.model
    def _pending_purchase_domain(self, store):
        released = self.env['ab_inventory'].search(
            fields.Domain('model_ref', '=', 'ab_purchase_line') & fields.Domain('store_id', '=', store.id)
            & fields.Domain('status', '=', 'pending_store') & fields.Domain('qty', '>', 0))
        return (fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'pending')
                & fields.Domain('branch_receipt_key', '=', False)
                & fields.Domain('line_ids', 'in', released.mapped('res_id')))

    @api.model
    def _purchase_moves(self, purchases):
        return self.env['ab_inventory'].search(
            fields.Domain('model_ref', '=', 'ab_purchase_line') & fields.Domain('store_id', '=', purchases.store_id.id)
            & fields.Domain('res_id', 'in', purchases.line_ids.ids))

    @api.model
    def _purchase_snapshot(self, purchase, moves):
        # Check the complete movement set before selecting the lines Branch can decide.
        lines = purchase.line_ids
        by_line = {move.res_id: move for move in moves}
        released = moves.filtered(lambda move: move.status == 'pending_store')
        if (not released or set(by_line) != set(lines.ids) or len(moves) != len(lines)
                or not purchase.je_header_id.is_posted):
            raise _invalid()
        result = []
        for line in lines.sorted('id'):
            move = by_line[line.id]
            if move.status in ('pending_main', 'saved'):
                continue
            source = move.source_id
            if (move.status != 'pending_store' or source != line.source_id or move.qty <= 0 or
                    (source._posted_purchase_alias_paid_pieces(move.qty) is None
                     and move.qty != source._to_physical(line.qty + line.bonus))):
                raise _invalid()
            result.append(dict(line_ref=line.id, batch=source.id, expiry=fields.Date.to_string(line.exp_date),
                               product=line.product_id.display_name, product_code=line.product_id.code,
                               unit=source.uom_id.display_name, factor=source.basis_unit_factor, qty=line.qty,
                               bonus=line.bonus, pieces=stock_piece_payload(move.qty),
                               reference_per_piece=self._reference_per_piece(source),
                               reference_price=source.price / float(_number(source.basis_unit_factor, True))))
        item = dict(key=str(purchase.id), invoice=purchase.doc_code, store=purchase.store_id.code,
                    supplier=purchase.supplier_id.display_name, lines=result)
        if purchase.receipt_return_count:
            item['return_count'] = purchase.receipt_return_count
        revision = hashlib.sha256(json.dumps(item, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return item, revision, released

    @api.model
    def _pending_purchase_rows(self, purchases):
        if not purchases:
            return []
        by_line = {line.id: line.header_id.id for line in purchases.line_ids}
        moves = self._purchase_moves(purchases)
        grouped = moves.grouped(lambda move: by_line[move.res_id])
        rows = []
        for purchase in purchases:
            item, revision, _released = self._purchase_snapshot(purchase, grouped[purchase.id])
            rows.append(dict(item, revision=revision))
        return rows

    @api.model
    def pending_purchase_receipt(self, serial, origin, store, cursor=0, direction='next', count_only=False):
        _replica, selected, purchases = self._purchase_store(serial, origin, store)
        if type(cursor) is not int or cursor < 0 or direction not in ('next', 'previous', 'refresh'):
            raise _invalid()
        domain = self._pending_purchase_domain(selected)
        # This endpoint exposes only released receipts for the authenticated
        # replica's store, not generic purchase or accounting read access.
        purchases = purchases.sudo()
        count = purchases.search_count(domain)
        if count_only:
            return dict(store=store, pending_count=count)
        previous = direction == 'previous'
        order = 'id desc' if previous else 'id'
        operator = '<' if previous else '>=' if direction == 'refresh' else '>'
        doc = purchases.search(domain & fields.Domain('id', operator, cursor), order=order, limit=1)
        doc = doc or purchases.search(domain, order=order, limit=1)
        receipt = dict(self._pending_purchase_rows(doc)[0], cursor=doc.id) if doc else False
        # Display metadata stays outside the revision used by queued approvals.
        return dict(store=store, pending_count=count, receipt=receipt,
                    invoice_date=fields.Date.to_string(doc.doc_date) if doc else False,
                    previous=bool(doc and purchases.search_count(domain & fields.Domain('id', '<', doc.id), limit=1)),
                    next=bool(doc and purchases.search_count(domain & fields.Domain('id', '>', doc.id), limit=1)))

    @api.model
    def approve_purchase_receipt(self, serial, origin, store, receipt_key, revision, token, employee=None):
        return self._decide_purchase_receipt(serial, origin, store, receipt_key, revision, token, employee)

    @api.model
    def reject_purchase_receipt(self, serial, origin, store, receipt_key, revision, token, reason, employee):
        if not isinstance(reason, str) or not reason.strip() or not isinstance(employee, str) or not employee.strip():
            raise _invalid()
        return self._decide_purchase_receipt(serial, origin, store, receipt_key, revision, token, employee,
                                             reason.strip())

    @api.model
    def _decide_purchase_receipt(self, serial, origin, store, receipt_key, revision, token, employee, reason=None):
        replica, selected, purchases = self._purchase_store(serial, origin, store, write=True)
        if (not isinstance(receipt_key, str) or not receipt_key.isascii() or not receipt_key.isdigit()
                or len(receipt_key) > 10 or not isinstance(revision, str) or len(revision) != 64):
            raise _invalid()
        token = _uuid(token)
        journal = self.sudo().with_context(_sales_receiver=_RECEIVING)
        base_reference = f'{store}:purchase:{receipt_key}'
        decision = 'return' if reason else 'receive'
        suffix = f'{decision}:{revision}'
        reference = f'{base_reference}:{suffix}'
        with self.env.cr.savepoint():
            # The scoped Poster can confirm this receipt without generic
            # write access to Purchase or Inventory.
            purchase = purchases.sudo().search([
                ('store_id', '=', selected.id), ('id', '=', int(receipt_key)), ('branch_receipt_key', '=', False),
            ], limit=1)
            if not purchase:
                return dict(store=store, key=receipt_key, state='unavailable')
            purchase.lock_for_update()
            purchase.invalidate_recordset()
            if purchase.store_id != selected or purchase.branch_receipt_key:
                return dict(store=store, key=receipt_key, state='unavailable')
            # Older whole-purchase approvals may still need their response replayed.
            references = [reference]
            if not reason and purchase.status == 'saved' and not purchase.receipt_return_count:
                references.append(base_reference)
            prior = journal.search(fields.Domain('replica_id', '=', replica.id)
                                   & fields.Domain('source_reference', 'in', references), limit=1)
            if not prior or prior.source_reference == reference:
                token = str(uuid5(UUID(token), suffix))
            if prior:
                if reason:
                    returned = {line['line_ref'] for line in prior.snapshot['lines']}
                    at_main = {move.res_id for move in self._purchase_moves(purchase) if move.status == 'pending_main'}
                    if purchase.status != 'pending' or not returned <= at_main:
                        return dict(store=store, key=receipt_key, state='changed')
                if prior.result.get('state') != ('rejected' if reason else 'received'):
                    return dict(store=store, key=receipt_key, state='unavailable')
                if reason and reason != prior.snapshot.get('reason'):
                    return dict(store=store, key=receipt_key, state='unavailable')
                if prior.request_id != token or prior.payload_hash != revision:
                    raise _invalid()
                return prior.result
            if purchase.status != 'pending':
                return dict(store=store, key=receipt_key, state='unavailable')
            moves = self._purchase_moves(purchase)
            moves.lock_for_update()
            if not any(move.status == 'pending_store' for move in moves):
                return dict(store=store, key=receipt_key, state='unavailable')
            item, digest, released = self._purchase_snapshot(purchase, moves)
            if digest != revision:
                return dict(store=store, key=receipt_key, state='changed')
            if reason:
                released.sudo().write({'status': 'pending_main'})
                purchase.receipt_return_count += 1
                note = _('Purchase rejected by %(employee)s at %(store)s. Reason: %(reason)s',
                         employee=employee, store=selected.display_name, reason=reason)
            else:
                released.sudo().write({'status': 'saved'})
                if all(move.status == 'saved' for move in moves):
                    purchase.write({'status': 'saved'})
                note = _('Purchase received by %(employee)s at %(store)s.',
                         employee=employee or replica.display_name, store=selected.display_name)
            purchase._log_inventory_receipt(note, released)
            record = journal.create(dict(replica_id=replica.id, source_reference=reference, request_id=token,
                                         payload_hash=digest, snapshot=dict(item, reason=reason) if reason else item))
            result = dict(store=store, key=receipt_key, state='rejected' if reason else 'received', reference=record.id)
            if not reason:
                result['lines'] = item['lines']
            record.write({'result': result})
            return result

    @api.model
    def post_sale_stock(self, serial, origin, event):
        return self._post_stock(serial, origin, event, 'sale')

    @api.model
    def post_return_stock(self, serial, origin, event):
        return self._post_stock(serial, origin, event, 'return')

    @api.model
    def post_stock_state(self, serial, origin, event):
        kind = event.get('kind') if isinstance(event, dict) else None
        if kind not in ('payment', 'refund', 'cancel'):
            raise _invalid()
        return self._post_stock(serial, origin, event, kind)

    @api.model
    def _post_stock(self, serial, origin, event, kind):
        with self.env.cr.savepoint():
            return self._post_stock_transaction(serial, origin, event, kind)

    @api.model
    def _post_stock_transaction(self, serial, origin, event, kind):
        replica, stores = self._scope(serial, origin, write=True)
        if not isinstance(event, dict) or not _STOCK_EVENT_FIELDS <= event.keys():
            raise _invalid()
        version_fields = _STOCK_VERSION_FIELDS & event.keys()
        if (version_fields and version_fields != _STOCK_VERSION_FIELDS
                or kind != 'sale' and event.keys() != _STOCK_EVENT_FIELDS | version_fields):
            raise _invalid()
        store = stores.filtered(lambda record: record.code == event['store'])
        if len(store) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        if kind != event['kind'] or type(event['document']) is not int or not 0 < event['document'] < 2 ** 31:
            raise _invalid()
        amount = float(_number(event['amount']))
        lines = event['lines']
        if not isinstance(lines, list) or len(lines) > 250 or bool(lines) != (kind in ('sale', 'return')):
            raise _invalid()
        token = _uuid(event['token'])
        key = f"{store.code}:{kind}:{event['document']}"
        journal = self.sudo().with_context(_sales_receiver=_RECEIVING)
        domain = fields.Domain('replica_id', '=', replica.id)
        # Update a shared row version so concurrent checkouts retry against the new balance.
        store = store.sudo()
        store._advance_sales_stock_revision()
        store = self.env['ab_store'].browse(store.id)
        digest = hashlib.sha256(json.dumps(event, sort_keys=True, allow_nan=False).encode()).hexdigest()
        prior = journal.search(domain & fields.Domain('request_id', '=', token), limit=1)
        if prior:
            if prior.payload_hash != digest or not prior.result:
                raise _invalid()
            return prior.result
        if kind == 'cancel':
            raise _invalid()
        self._validate_local_stock_event(store, replica, event)
        if journal.search_count(domain & fields.Domain('source_reference', '=', key), limit=1):
            raise _invalid()
        original = None
        if kind != 'sale':
            parent = journal.search(domain & fields.Domain('request_id', '=', _uuid(event['parent'])), limit=1)
            expected = 'return' if kind == 'refund' else 'sale'
            if not parent.result or parent.snapshot['store'] != store.code or parent.snapshot['kind'] != expected:
                raise _invalid()
            model = 'ab_sales_return_header' if kind == 'refund' else 'ab_sales_header'
            original = self.env[model].sudo().search([('receipt_id', '=', parent.id), ('store_id', '=', store.id)])
            if (not original or parent.snapshot.get('schema') == 'branch-record-1'
                    or (kind != 'return' and original['source_document' if kind == 'refund' else 'res_id'] != event[
                        'document'])):
                raise _invalid()
        elif event['parent']:
            raise _invalid()
        request = journal.create({
            'replica_id': replica.id, 'request_id': token, 'source_reference': key,
            'payload_hash': digest, 'snapshot': event,
        })
        if kind in ('sale', 'return'):
            movement_ids = self._post_document(store, request, lines, amount, original)
        else:
            if original.status != 'pending' or round(original.amount, 4) != round(amount, 4):
                raise _invalid()
            movement_ids = self._cancel_stock(store, request, original) if kind == 'cancel' else []
            original.with_context(_sales_receiver=_RECEIVING).write({
                'status': 'cancelled' if kind == 'cancel' else 'saved',
            })
        result = dict(token=token, reference=request.id, state='posted', movements=movement_ids)
        request.write({'result': result})
        if 'stock_epoch' in event:
            store.sudo().sales_mirror_sequence = event['stock_sequence']
        return result

    @api.model
    def _post_document(self, store, request, lines, amount, original):
        if original and original.status != 'saved':
            raise _invalid()
        codes = list(dict.fromkeys(row['product'] for row in lines
                                   if isinstance(row, dict) and isinstance(row.get('product'), str)))
        self._validate_codes(codes)
        moves = self.env['ab_inventory']
        local_owner = 'stock_epoch' in request.snapshot
        today = (fields.Date.to_date(request.snapshot['stock_date']) if local_owner
                 else fields.Date.context_today(self))
        highest_prices = {}
        if local_owner:
            # The Branch owns availability. Central still verifies that every
            # batch was released to this store and matches the frozen product
            # and piece conversion. Its mirrored balance can lag behind.
            released = moves._read_group(
                fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
                & fields.Domain('qty', '>', 0) & fields.Domain('source_id.product_id.code', 'in', codes),
                ['source_id'])
            balances = {source.id: 0 for source, in released}
        else:
            balances = {}
            for _, source, qty in self._balances(store, codes):
                balances[source.id] = Decimal(str(qty))
                if original or qty <= 0 or (source.exp_date and source.exp_date < today):
                    continue
                unit_price = _number(source.price) / _number(source.basis_unit_factor, True)
                code = source.product_id.code
                highest_prices[code] = max(highest_prices.get(code, unit_price), unit_price)
        original_lines = {line.res_id: line for line in original.line_ids} if original else {}
        if original:
            previous = self.env['ab_sales_return_header'].sudo().search([('sale_id', '=', original.id)])
            if round(sum(previous.mapped('amount')) + amount, 4) > round(original.amount, 4):
                raise _invalid()
            issued = {(line, source.id): -Decimal(str(qty)) for line, source, qty in moves._read_group([
                ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
                ('res_id', 'in', original.line_ids.ids),
            ], ['res_id', 'source_id'], ['qty:sum'])}
            returned = previous.line_ids
            for line, source, qty in moves._read_group([
                ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_return_line'),
                ('res_id', 'in', returned.ids),
            ], ['res_id', 'source_id'], ['qty:sum']):
                key = (returned.browse(line).sale_line_id.id, source.id)
                issued[key] = issued.get(key, 0) - Decimal(str(qty))
        commands, allocations, seen = [], {}, set()
        for row in lines:
            if (not isinstance(row, dict) or not _STOCK_LINE_FIELDS <= row.keys()
                    or original and row.keys() != _STOCK_LINE_FIELDS):
                raise _invalid()
            number = row['line']
            if (type(number) is not int or not 0 < number < 2 ** 31 or number in seen
                    or not isinstance(row['unit'], str) or not 0 < len(row['unit']) <= 128):
                raise _invalid()
            seen.add(number)
            self._validate_codes([row['product']])
            qty = _number(row['qty'], True)
            factor = _number(row['factor'], True)
            price = _number(row['price'])
            batches = row['batches']
            if not isinstance(batches, list) or not 0 < len(batches) <= 100:
                raise _invalid()
            sold = original_lines.get(row['original_line']) if original else None
            if original and (not sold or sold.product_code != row['product']):
                raise _invalid()
            total = Decimal(0)
            allocations[number] = []
            sold_product = self.env['ab_product']
            for batch in batches:
                if (not isinstance(batch, dict) or set(batch) != {'source', 'pieces'}
                        or type(batch['source']) is not int):
                    raise _invalid()
                try:
                    pieces = stock_piece_quantity(batch['pieces'])
                except ValueError:
                    raise _invalid() from None
                if pieces <= 0:
                    raise _invalid()
                source_id = batch['source']
                if source_id not in balances:
                    raise _invalid()
                source = self.env['ab_product_source'].browse(source_id)
                if source.product_id.code != row['product']:
                    raise _invalid()
                if sold_product and source.product_id != sold_product:
                    raise _invalid()
                sold_product = source.product_id
                if original:
                    key = (sold.id, source_id)
                    if issued.get(key, 0) < pieces:
                        raise _invalid()
                    issued[key] -= pieces
                else:
                    if ((not local_owner and balances[source_id] < pieces)
                            or (source.exp_date and source.exp_date < today)):
                        raise ValidationError(_('The selected batch is no longer available.'))
                    if not local_owner:
                        expected = _number(source.price) / _number(source.basis_unit_factor, True)
                        if abs(expected * factor - price) > Decimal('0.005'):
                            product = source.product_id
                            catalog = _number(product.default_price) / _number(product.uom_id.factor, True)
                            highest = highest_prices.get(row['product'])
                            if not _batch_price_matches(expected * factor, price, catalog * factor,
                                                        highest * factor if highest is not None else None):
                                raise ValidationError(_('The selected batch price has changed.'))
                        balances[source_id] -= pieces
                total += pieces * _number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True)
                allocations[number].append((source_id, pieces if original else -pieces))
            if abs(total - qty * factor) > Decimal('0.000001'):
                raise _invalid()
            units = sold_product.uom_category_id.uom_ids.with_context(lang='en_US')
            unit = units.filtered(lambda value: value.active and value.name == row['unit']
                                                and abs(Decimal(str(value.factor)) - factor) <= Decimal('0.000001'))
            if not local_owner and len(unit) != 1:
                raise _invalid()
            values = dict(product_code=row['product'], unit=row['unit'], factor=float(factor), qty=float(qty))
            if original:
                values.update(source_line=number, sale_line_id=sold.id)
            else:
                values.update(res_id=number, sell_price=float(price),
                              json_metadata=_sale_metadata(row, _STOCK_LINE_FIELDS))
            commands.append(fields.Command.create(values))
        model = 'ab_sales_return_header' if original else 'ab_sales_header'
        values = dict(receipt_id=request.id, replica_id=request.replica_id.id, store_id=store.id,
                      amount=amount, line_ids=commands,
                      occurred_at=fields.Datetime.to_datetime(request.snapshot['occurred_at']))
        if original:
            values.update(source_document=request.snapshot['document'], sale_id=original.id)
        else:
            values.update(res_id=request.snapshot['document'],
                          json_metadata=_sale_metadata(request.snapshot, _STOCK_EVENT_FIELDS | _STOCK_VERSION_FIELDS))
        line_key = 'source_line' if original else 'res_id'
        document = self.env[model].sudo().with_context(_sales_receiver=_RECEIVING).create(values)
        return self.env['ab_inventory_process']._post_sales_movements(store, request, [
            (line._name, line.id, source_id, qty) for line in document.line_ids
            for source_id, qty in allocations[line[line_key]]
        ])

    @api.model
    def _cancel_stock(self, store, request, original):
        moves = self.env['ab_inventory'].search([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
            ('res_id', 'in', original.line_ids.ids),
        ])
        if not moves or any(move.qty >= 0 for move in moves):
            raise _invalid()
        return self.env['ab_inventory_process']._post_sales_movements(store, request, [
            ('ab_sales_line', move.res_id, move.source_id.id, -move.qty) for move in moves
        ])
