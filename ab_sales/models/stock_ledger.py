"""Stock movements and durable delivery for stores enrolled in the sales ledger."""
from collections import defaultdict
from decimal import Decimal
from math import isclose, isfinite
from uuid import NAMESPACE_URL, uuid4, uuid5

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .offline_sales import central_unreachable


_EMPLOYEE_SALES_STOCK = object()


class StockStore(models.Model):
    _inherit = 'ab_store'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    # Existing inherited views may still reference these during an upgrade.
    # Stock posting does not use either value.
    sales_ledger_enabled = fields.Boolean(string='Sales Stock Ledger', groups='base.group_system', copy=False)
    sales_ledger_offline = fields.Boolean(string='Allow Offline Stock Posting', groups='base.group_system', copy=False)

    def _sales_ledger_lock(self):
        self.ensure_one()
        store = self.sudo()
        store.lock_for_update()
        headers = self.env['ab_inventory_header'].sudo()
        key = f'ledger-lock/{store.id}'
        lock = headers.search([('sales_operation_id', '=', key), ('store_id', '=', store.id)], limit=1)
        if not lock:
            lock = headers.create(dict(store_id=store.id, header_ref=key, sales_operation_id=key))
        lock.lock_for_update()
        lock.sales_ledger_revision += 1

class StockSource(models.Model):
    _inherit = 'ab_product_source'

    res_id = fields.Integer(string='Central Sales Batch', groups='base.group_system', copy=False)
    sales_reference_per_piece = fields.Float(string='Sales Reference Quantity per Piece', digits=(24, 12),
                                            groups='base.group_system', copy=False)
    sales_inventory_move_ids = fields.One2many('ab_inventory', 'source_id', groups='base.group_system')
    _receipt_source_res_id_unique = models.UniqueIndex('(res_id) WHERE res_id > 0')

    def _from_physical(self, quantity):
        self.ensure_one()
        if self.sudo().sales_reference_per_piece and self.uom_id.factor:
            return quantity * self.sudo().sales_reference_per_piece / self.uom_id.factor
        parent = super()
        return parent._from_physical(quantity) if hasattr(parent, '_from_physical') else 0

    def convert_price(self, to_unit):
        if isinstance(to_unit, str):
            unit_fields = {'large': 'unit_l_id', 'medium': 'unit_m_id', 'small': 'unit_s_id'}
            to_unit = self.product_id[unit_fields[to_unit]] if to_unit in unit_fields else False
        return super().convert_price(to_unit)


class InventoryMove(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[
        ('ab_sales_line', 'Sales Line'), ('ab_sales_return_line', 'Sales Return Line'),
    ], ondelete={'ab_sales_line': 'set default', 'ab_sales_return_line': 'set default'})

    def write(self, vals):
        if any(row.header_ref.startswith('branch-stock/') for row in self):
            raise AccessError(_('Posted sales stock movements cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sales_stock(self):
        if any(row.header_ref.startswith('branch-stock/') for row in self):
            raise AccessError(_('Posted sales stock movements cannot be deleted.'))


class InventoryHeader(models.Model):
    _inherit = 'ab_inventory_header'

    sales_operation_id = fields.Char(string='Sales Stock Operation', readonly=True, copy=False)
    sales_ledger_revision = fields.Integer(groups='base.group_system', readonly=True, copy=False)
    sales_purchase_payload = fields.Json(groups='base.group_system', readonly=True, copy=False)
    sales_purchase_state = fields.Selection([('queued', 'Queued'), ('received', 'Received'),
                                             ('attention', 'Needs Attention')], readonly=True, copy=False, index=True)
    _sales_operation_unique = models.Constraint(
        'UNIQUE(sales_operation_id)', 'Sales stock operation already exists.')

    @api.model
    def _sales_purchase_batch_sources(self, lines):
        if not isinstance(lines, list) or not lines or any(
            not isinstance(row, dict) or type(row.get('batch')) is not int or row['batch'] <= 0
            or type(row.get('pieces')) is not int or row['pieces'] <= 0
            or not isinstance(row.get('product_code'), str) or not row['product_code']
            or any(type(row.get(key)) not in (int, float) or not isfinite(row[key])
                   for key in ('reference_per_piece', 'reference_price'))
            or row['reference_per_piece'] <= 0 or row['reference_price'] < 0
            for row in lines
        ):
            raise ValidationError(_('Invalid purchase receipt response.'))
        sources = self.env['ab_product_source'].sudo().search([
            ('res_id', 'in', [row['batch'] for row in lines]),
        ])
        by_ref = {source.res_id: source for source in sources}
        for row in lines:
            source = by_ref.get(row['batch'])
            if (not source or source.product_id.code != row['product_code']
                    or not source.uom_id.factor or source.uom_id.category_id != source.product_id.uom_category_id
                    or fields.Date.to_string(source.exp_date) != row.get('expiry')
                    or not isclose(source.sales_reference_per_piece, row['reference_per_piece'], abs_tol=1e-8)
                    or not isclose(source.price / source.uom_id.factor, row['reference_price'], abs_tol=1e-8)):
                raise ValidationError(_('Purchase receipt batch %(batch)s is missing or does not match Branch stock.',
                                        batch=row['batch']))
        return by_ref

    @api.model
    def _send_sales_purchase_receipts(self, destination):
        for receipt in self.sudo().search([('sales_purchase_state', '=', 'queued')], order='id', limit=20):
            receipt._deliver_sales_purchase_receipt(destination)
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return

    def _schedule_sales_purchase_delivery(self):
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()

    def _deliver_sales_purchase_receipt(self, destination):
        self.ensure_one()
        cache = self.env['ab_sales_inventory']
        self.invalidate_recordset(['sales_purchase_state'])
        if self.sales_purchase_state != 'queued':
            return
        self.store_id._sales_ledger_lock()
        self.lock_for_update()
        self.invalidate_recordset()
        if self.sales_purchase_state != 'queued':
            return
        stock = self.sales_purchase_payload
        if stock['destination'] != destination:
            self.sales_purchase_state = 'attention'
            return
        lines = stock.get('lines')
        try:
            by_ref = self._sales_purchase_batch_sources(lines)
        except ValidationError:
            self.sales_purchase_state = 'attention'
            return
        try:
            result = cache._sales_stock_rpc(
                'approve_purchase_receipt', store=self.store_id.code, receipt_key=stock['key'],
                revision=stock['revision'], token=self.sales_operation_id,
                **({'employee': stock['employee']} if stock.get('employee') else {}),
            )
        except requests.RequestException as exc:
            if isinstance(exc, requests.exceptions.SSLError) or (exc.response is not None
                    and exc.response.status_code not in (408, 429) and exc.response.status_code < 500):
                self.sales_purchase_state = 'attention'
            return
        except UserError:
            self.sales_purchase_state = 'attention'
            return
        if (result.get('state') in ('changed', 'unavailable') and result.get('key') == stock['key']
                and result.get('store') == self.store_id.code):
            self.write({'sales_purchase_state': 'attention',
                        'sales_purchase_payload': dict(stock, central_state=result['state'])})
            return
        if (result.get('state') != 'received' or result.get('key') != stock['key']
                or result.get('store') != self.store_id.code or result.get('lines') != lines):
            self.sales_purchase_state = 'attention'
            return
        self.env['ab_inventory'].sudo().create([
            dict(header_id=self.id, header_ref=self.header_ref, store_id=self.store_id.id, status='saved',
                 source_id=by_ref[row['batch']].id, qty=row['pieces'])
            for row in lines
        ])
        self.sales_purchase_state = 'received'


class StockProcess(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    @api.model
    def _post_sales_movements(self, store, operation, postings):
        inventory = self.env['ab_sales_inventory']
        purposes = ('return',) if all(model == 'ab_sales_return_line' for model, *_ in postings) else (
            'submit', 'reconcile',
        )
        if any(inventory._employee_stock_authorized(store, purpose) for purpose in purposes):
            inventory._sales_stock_scope(store)
        else:
            inventory._sales_stock_operator(store)
        ref = 'branch-stock/' + operation
        # Existing inventory ACLs do not grant POS users ledger editing.
        header = self.env['ab_inventory_header'].sudo().create({
            'header_ref': ref, 'store_id': store.id, 'sales_operation_id': operation,
        })
        self.env['ab_inventory'].sudo().create([
            dict(header_id=header.id, header_ref=ref, store_id=store.id, status='saved',
                 model_ref=model, res_id=line, source_id=source, qty=qty)
            for model, line, source, qty in postings
        ])


class StockCache(models.Model):
    _inherit = 'ab_sales_inventory'

    @api.model
    def _sales_stock_client(self):
        return self._offline_client()

    @api.model
    def _sales_stock_rpc(self, method, **payload):
        client = self._sales_stock_client()
        if not client or not client.url.startswith('https://'):
            raise UserError(_('Configure the Central sales stock connection over HTTPS.'))
        response = requests.post(
            f'{client.url}/json/2/ab_sales_sync_request/{method}',
            headers={'Authorization': f'Bearer {client.key}', 'X-Odoo-Database': client.database},
            json=dict(payload, serial=client.replica_serial, origin=client.origin),
            timeout=(5, 15), allow_redirects=False,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValidationError(_('Invalid Central sales stock response.'))
        return data

    @api.model
    def _sales_stock_scope(self, store):
        pos = self.env['ab_sales_pos_api']
        pos._get_store_record(store.id)
        pos._online_stock_store(store.id)
        return store.sudo()

    @api.model
    def _sales_stock_operator(self, store):
        record = self._sales_stock_scope(store)
        if not (self.env.user.has_group('base.group_system') or (
                self.env.user.has_group('ab_sales.group_sales_stock_operator')
                and store in self.env.user.inventory_store_ids)):
            raise AccessError(_('Sales stock posting is not allowed for this store.'))
        return record

    @api.model
    def _employee_stock_context(self, store, purpose):
        # Called only after the POS endpoint has verified the employee's PIN session.
        # A context supplied by an RPC caller cannot reproduce the marker.
        return {'_employee_sales_stock': (_EMPLOYEE_SALES_STOCK, self.env.uid, store.id, purpose)}

    @api.model
    def _employee_stock_authorized(self, store, purpose):
        return self.env.context.get('_employee_sales_stock') == (
            _EMPLOYEE_SALES_STOCK, self.env.uid, store.id, purpose,
        )

    @api.model
    def _require_employee_stock(self, store, purpose):
        if not self._employee_stock_authorized(store, purpose):
            raise AccessError(_('An authorized employee PIN session is required for this operation.'))
        return self._sales_stock_scope(store)

    @api.model
    def _sales_local_sources(self, store, products):
        self._sales_stock_scope(store)
        # Scope is checked above; the salesperson does not receive ledger ACLs.
        grouped = self.env['ab_inventory'].sudo()._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'),
            ('source_id.product_id', 'in', products.ids), ('source_id.res_id', '>', 0),
        ], ['source_id'], ['qty:sum'])
        return {source.res_id: (source, qty) for source, qty in grouped}

    @api.model
    def _sales_local_batches(self, store, products):
        today = fields.Date.context_today(self)
        return [
            dict(source=ref, product=source.product_id.code, pieces=qty,
                 reference_per_piece=source.sales_reference_per_piece,
                 reference_price=source.price / source.uom_id.factor,
                 expiry=fields.Date.to_string(source.exp_date))
            for ref, (source, qty) in self._sales_local_sources(store, products).items()
            if qty > 0 and source.sales_reference_per_piece > 0 and source.uom_id.factor > 0
            and (not source.exp_date or source.exp_date >= today)
        ]

    def _sales_local_sellable_balances(self, store, products, *, all_products=False):
        self._sales_stock_scope(store)
        today = fields.Date.context_today(self)
        domain = (fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
                  & fields.Domain('source_id.res_id', '>', 0)
                  & fields.Domain('source_id.sales_reference_per_piece', '>', 0)
                  & (fields.Domain('source_id.exp_date', '=', False)
                     | fields.Domain('source_id.exp_date', '>=', today)))
        if not all_products:
            domain &= fields.Domain('source_id.product_id', 'in', products.ids)
        groups = self.env['ab_inventory'].sudo()._read_group(domain, ['source_id'], ['qty:sum'])
        visible = self.env['ab_product'].search([('id', 'in', [source.product_id.id for source, qty in groups if qty > 0])])
        visible_ids = set(visible.ids)
        result = defaultdict(float)
        for source, qty in groups:
            product = source.product_id
            factor = product.uom_id.factor
            if qty > 0 and product.id in visible_ids and factor > 0:
                result[product.id] += qty * source.sales_reference_per_piece / factor
        return result

    @api.model
    def _sales_stock_batches(self, store, products):
        rows, _central_offline = self._sales_batch_availability(store, products)
        return rows

    @api.model
    def _sales_batch_availability(self, store, products):
        self._sales_stock_scope(store)
        if store.sudo().sales_stock_epoch:
            return self._sales_local_batches(store, products), False
        codes = products.mapped('code')
        if not codes:
            return [], False
        try:
            rows = []
            for offset in range(0, len(codes), 200):
                data = self._sales_stock_rpc('stock_batches', store=store.code, codes=codes[offset:offset + 200])
                if data.get('store') != store.code or not isinstance(data.get('rows'), list):
                    raise ValidationError(_('Invalid Central sales stock response.'))
                rows.extend(data['rows'])
            return rows, False
        except requests.RequestException as exc:
            if not central_unreachable(exc):
                raise UserError(_('Central sales stock is unavailable or access was denied.')) from exc
            return self._sales_local_batches(store, products), True

    @api.model
    def _sales_stock_payloads(self, store, products):
        by_code = {product.code: product for product in products}
        payloads = {product.id: {'sales_ledger': True, 'data': []} for product in products}
        rows, central_offline = self._sales_batch_availability(store, products)
        local_only = central_offline or store.sudo().sales_stock_epoch
        local = {} if local_only else {
            row['source']: row for row in self._sales_local_batches(store, products)
        }
        for row in rows:
            product = by_code.get(row['product'])
            if not product or not product.uom_id.factor:
                raise ValidationError(_('Invalid Central sales stock response.'))
            rate = row['reference_per_piece']
            if local_only:
                pieces = row['pieces']
            else:
                branch = local.get(row['source'])
                if not branch or branch['product'] != row['product'] or abs(branch['reference_per_piece'] - rate) > 1e-8:
                    continue
                # Online stock cannot include pieces already reserved on Branch.
                pieces = min(row['pieces'], branch['pieces'])
            if pieces <= 0:
                continue
            payloads[product.id]['data'].append(dict(
                source_id=row['source'], qty=pieces * rate / product.uom_id.factor,
                qty_in_small_unit=pieces * rate, price=row['reference_price'] * product.uom_id.factor,
                exp_date=row['expiry'], store_id=store.id, product_id=product.id,
            ))
        return payloads

def _ledger_price_options(product, quantities):
    # Map each displayed/billed price to its single stock price group.
    catalog = round(product.default_price or 0.0, 8)
    highest = max(quantities, default=None)
    if not product._pos_uses_batch_prices():
        billed = catalog if highest is None else max(catalog, highest)
        qty = quantities.get(highest, 0.0)
        return [dict(price=billed, qty=qty, stock_price=highest, stock_qty=qty,
                     is_default=billed == catalog, badge_key='only-price')]

    prices = sorted(quantities)
    if highest is None or catalog > highest:
        prices.append(catalog)
    return [
        dict(price=price, qty=quantities.get(price, 0.0), stock_price=stock_price,
             stock_qty=quantities.get(stock_price, 0.0),
             is_default=price == catalog, badge_key=f'price-{price}')
        for price in prices
        for stock_price in [price if price in quantities else highest]
    ]


def _line_event(line, batches, original_line=None):
    return {
        'line': line.id, 'product': line.product_id.code, 'unit': line.uom_id.with_context(lang='en_US').name,
        'qty': line.qty, 'factor': line.uom_id.factor, 'price': line.sell_price,
        'batches': batches, 'original_line': original_line,
    }


def _event(record, kind, lines, amount, parent=None):
    return dict(token=str(uuid4()), store=record.store_id.code, document=record.id, kind=kind,
                occurred_at=fields.Datetime.to_string(fields.Datetime.now()), amount=round(amount, 4),
                parent=parent, lines=lines)


class StockSale(models.Model):
    _inherit = 'ab_sales_header'

    status = fields.Selection(selection_add=[('cancelled', 'Cancelled')], ondelete={'cancelled': 'set default'})
    sync_state = fields.Selection(
        selection_add=[('waiting_stock', 'Awaiting Stock Reconciliation')],
        ondelete={'waiting_stock': 'set null'},
    )
    sales_stock_sale = fields.Boolean(compute='_compute_sales_stock_sale', store=True, index=True)

    @api.depends('sync_json')
    def _compute_sales_stock_sale(self):
        for record in self:
            record.sales_stock_sale = bool((record.sudo().sync_json or {}).get('sales_stock'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_sales_stock_state(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._check_sales_stock_state([vals])
        return super().write(vals)

    def _offline_write(self, vals):
        return super(StockSale, self._submission_records())._offline_write(vals)

    def _check_sales_stock_state(self, vals_list):
        if not (self.env.su or self._submission_internal()) and any(
            {'sync_state', 'sync_json', 'sync_next_retry_at'} & vals.keys() for vals in vals_list
        ):
            raise AccessError(_('Sales stock sync state cannot be changed manually.'))

    def _allocate_sales_batches(self, lines, batches_available):
        """Allocate against the supplied batches and local stock under the store lock."""
        inventory = self.env['ab_sales_inventory']
        local = inventory._sales_local_sources(self.store_id, self.line_ids.product_id)
        local_owner = bool(self.store_id.sudo().sales_stock_epoch)
        available = {key: qty for key, (_, qty) in local.items()}
        remote = {row['source']: row for row in batches_available}
        central = {ref: row['pieces'] for ref, row in remote.items()}
        products = {product.code: product for product in self.line_ids.product_id}
        by_product = defaultdict(list)
        quantities = defaultdict(lambda: defaultdict(float))
        for batch in sorted(batches_available, key=lambda row: (not row['expiry'], row['expiry'] or '', row['source'])):
            ref, code = batch['source'], batch['product']
            by_product[code].append(ref)
            if ref not in local or code not in products:
                continue
            source, qty = local[ref]
            pieces = min(qty, batch['pieces'])
            rate = batch['reference_per_piece']
            if (pieces > 0 and source.product_id == products[code] and rate > 0
                    and abs(source.sales_reference_per_piece - rate) <= 1e-8):
                factor = products[code].uom_id.factor
                quantities[code][round(batch['reference_price'] * factor, 8)] += pieces * rate / factor
        options = {
            code: {option['price']: option['stock_price']
                   for option in _ledger_price_options(product, quantities[code])}
            for code, product in products.items()
        }

        def verified_rate(ref, row, stock_price):
            batch = remote.get(ref)
            if (ref not in local or not batch or batch['product'] != row['product']
                    or stock_price != round(batch['reference_price'] * products[row['product']].uom_id.factor, 8)):
                return None
            source = local[ref][0]
            rate = Decimal(str(source.sales_reference_per_piece))
            if (source.product_id.code != row['product'] or rate <= 0
                    or abs(rate - Decimal(str(batch['reference_per_piece']))) > Decimal('0.00000001')):
                raise ValidationError(_('The local sales batch does not match Central.'))
            return rate

        remaining, stock_prices = {}, {}
        for row in lines:
            code = row['product']
            product_factor = products[code].uom_id.factor
            billed = round(row['price'] * product_factor / row['factor'], 8)
            stock_price = options[code].get(billed)
            factor = Decimal(str(row['factor']))
            quantity = Decimal(str(row['qty'])) * factor
            reserved_price = None
            for reserved in row['batches']:
                ref, count = reserved['source'], reserved['pieces']
                if local_owner and ref in local and ref not in remote:
                    # A reserved batch may now have zero free pieces. It is
                    # valid for the original allocation, not for another line.
                    source = local[ref][0]
                    if source.uom_id.factor > 0:
                        remote[ref] = dict(product=source.product_id.code, reference_price=source.price / source.uom_id.factor,
                                           reference_per_piece=source.sales_reference_per_piece)
                source = local[ref][0] if ref in local else None
                original_price = (round(source.price * product_factor / source.uom_id.factor, 8)
                                  if source and source.uom_id.factor > 0 else None)
                if reserved_price is None:
                    reserved_price = original_price
                rate = verified_rate(ref, row, reserved_price)
                if (original_price != reserved_price or not rate
                        or (not local_owner and central[ref] < count)):
                    raise ValidationError(_('A reserved batch is no longer available at the billed price.'))
                # Previously reserved pieces already reduce the Branch balance.
                if not local_owner:
                    central[ref] -= count
                quantity -= count * rate
            remaining[row['line']] = quantity
            # Reconciliation must finish the allocation from the original price group.
            stock_prices[row['line']] = reserved_price if row['batches'] else stock_price

        postings, rows, short = [], [], set()
        for row in lines:
            quantity = remaining[row['line']]
            batches = {batch['source']: batch['pieces'] for batch in row['batches']}
            for ref in by_product[row['product']]:
                if min(available.get(ref, 0), central[ref]) <= 0:
                    continue
                rate = verified_rate(ref, row, stock_prices[row['line']])
                if not rate:
                    continue
                take = min(available[ref], central[ref], int((quantity + Decimal('0.00000001')) / rate))
                if take <= 0:
                    continue
                quantity -= take * rate
                available[ref] -= take
                central[ref] -= take
                postings.append(('ab_sales_line', row['line'], local[ref][0].id, -take))
                batches[ref] = batches.get(ref, 0) + take
            if not batches or abs(quantity) > Decimal('0.000001'):
                short.add(row['line'])
            rows.append(dict(row, batches=[{'source': ref, 'pieces': count} for ref, count in batches.items()]))
        return rows, postings, short

    def _post_sales_stock(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        store = self.store_id
        inventory._require_employee_stock(store, 'submit')
        self._lock_for_push()
        self.invalidate_recordset(['sync_state', 'sync_json'])
        if self.status in ('pending', 'saved') and (self.sudo().sync_json or {}).get('sales_stock'):
            return True
        self._submission_records()._validate_before_push()
        lines = []
        for line in self.line_ids:
            if line.uom_id.factor <= 0 or line.uom_id.category_id != line.product_id.uom_category_id:
                raise ValidationError(_('Select an active unit from the product unit category.'))
            lines.append(_line_event(line, []))
        if store.sudo().sales_stock_epoch:
            store._sales_ledger_lock()
            inventory._check_local_stock_authority(store)
            batches_available = inventory._sales_local_batches(store, self.line_ids.product_id)
            central_offline = False
        else:
            batches_available, central_offline = inventory._sales_batch_availability(store, self.line_ids.product_id)
            store._sales_ledger_lock()
        rows, postings, short = self._allocate_sales_batches(lines, batches_available)
        if any(line.id in short and (not line.unavailable_reason
               or (line.unavailable_reason == 'other' and not (line.unavailable_reason_other or '').strip()))
               for line in self.line_ids):
            raise ValidationError(_('Enter a shortage reason for every item without enough verified stock.'))
        totals = self._compute_header_numbers()
        event = _event(self, 'sale', rows, totals['total_bill_net'])
        if postings:
            self.env['ab_inventory_process']._post_sales_movements(store, event['token'], postings)
        entries = [{'payload': event}]
        if not short:
            entries = inventory._number_local_stock_events(store, entries)
        # The authorized submission owns this transition; the frozen outbox
        # remains inaccessible to the POS user through ordinary ORM writes.
        self.sudo()._write_submission_state({
            **self._get_bill_customer_snapshot_vals(),
            'status': 'pending', 'push_state': 'success', 'submission_phase': 'idle', 'push_message': False,
            'sync_state': 'waiting_stock' if short else 'queued',
            'sync_next_retry_at': False if short or store.sudo().sales_stock_epoch else
            fields.Datetime.add(fields.Datetime.now(), minutes=1),
            'sync_json': {'sales_stock': True, 'totals': totals, 'events': entries,
                          'central_unreachable': central_offline,
                          'destination': inventory._offline_destination()},
        })
        if not short and not store.sudo().sales_stock_epoch:
            store._schedule_sales_stock_delivery()
        return True

    def action_reconcile_sales_stock(self):
        # Stored views may still reference the old button during a module upgrade.
        # The method below requires the privately issued POS authorization.
        return self._reconcile_sales_stock()

    def _reconcile_sales_stock(self):
        self.ensure_one()
        self.check_access('read')
        store = self.store_id
        inventory = self.env['ab_sales_inventory']
        inventory._require_employee_stock(store, 'reconcile')
        # Submitted invoices are read-only outside the authorized transition.
        self.sudo()._lock_for_push()
        self.invalidate_recordset(['sync_state', 'sync_json'])
        data = dict(self.sudo().sync_json or {})
        if self.sync_state != 'waiting_stock' or self.status not in ('pending', 'saved') or not data.get('sales_stock'):
            raise ValidationError(_('Only a bill awaiting stock reconciliation can be reconciled.'))
        store._sales_ledger_lock()
        if not inventory._check_local_stock_authority(store):
            raise ValidationError(_('Only Branch-owned stock can be used to reconcile a shortage.'))
        if data['destination'] != inventory._offline_destination():
            raise ValidationError(_('The Central destination has changed. Restore it before reconciling.'))
        batches = inventory._sales_local_batches(store, self.line_ids.product_id)
        sale, *others = data['events']
        event = sale['payload']
        rows, postings, short = self._allocate_sales_batches(event['lines'], batches)
        if short:
            products = self.line_ids.filtered(lambda line: line.id in short).product_id
            raise ValidationError(_('Not enough verified stock at the billed price for: %(products)s.',
                                    products=', '.join(products.mapped('display_name'))))
        # The original sale token remains stable. This operation deducts only
        # the additional Branch pieces, not the ones reserved at submission.
        if postings:
            token = str(uuid5(NAMESPACE_URL, f"sales-reconcile/{event['token']}"))
            self.env['ab_inventory_process']._post_sales_movements(store, token, postings)
        entries = [dict(sale, payload=dict(event, lines=rows)), *others]
        entries = inventory._number_local_stock_events(store, entries)
        self.sudo()._write_submission_state({
            'sync_state': 'queued', 'sync_next_retry_at': False,
            'sync_json': dict(data, events=entries, central_unreachable=False),
        })
        self.store_id._schedule_sales_stock_delivery()
        return True

    def _can_settle_sales_stock(self):
        self.ensure_one()
        return self.status == 'pending' and self.sales_stock_sale and (
            self.sync_state in ('received', 'waiting_stock') or self.sales_offline_waiting
            or (self.sync_state == 'queued' and self.sales_outbox_sequence > 0)
        )

    def _sales_stock_settled(self):
        """For a cashier integration to call in the same transaction as actual settlement."""
        self.ensure_one()
        self._lock_for_push()
        data = dict(self.sudo().sync_json or {})
        if not self._can_settle_sales_stock():
            raise ValidationError(_('Confirm Central stock posting before settlement.'))
        entries = list(data['events'])
        parent = entries[0]['payload']
        waiting = self.sync_state == 'waiting_stock'
        payment = [{'payload': _event(self, 'payment', [], parent['amount'], parent['token'])}]
        if not waiting and self.store_id.sudo().sales_stock_epoch:
            self.store_id._sales_ledger_lock()
            payment = self.env['ab_sales_inventory']._number_local_stock_events(self.store_id, payment, settlement=True)
        entries.extend(payment)
        self._write_submission_state({'status': 'saved', 'sync_state': 'waiting_stock' if waiting else 'queued',
                                       'sync_next_retry_at': False if waiting or self.store_id.sudo().sales_stock_epoch
                                       else (self.sync_next_retry_at or
                                           fields.Datetime.add(fields.Datetime.now(), minutes=1)),
                                       'sync_json': dict(data, events=entries)})
        if not waiting:
            self.store_id._schedule_sales_stock_delivery()

    def action_cancel_sales_stock(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only administrators can cancel a stock sale.'))
        self.check_access('read')
        self.sudo()._lock_for_push()
        self.invalidate_recordset(['sync_state', 'sync_json'])
        data = dict(self.sudo().sync_json or {})
        waiting = self.sync_state == 'waiting_stock'
        local_pending = self.sync_state == 'queued' and self.sales_outbox_sequence > 0
        if (not data.get('sales_stock') or self.status != 'pending'
                or (self.sync_state not in ('received', 'waiting_stock') and not local_pending)):
            raise ValidationError(_('Only an unpaid sale confirmed by Central or awaiting stock can be cancelled.'))
        store = self.store_id
        self.env['ab_sales_inventory']._sales_stock_operator(store)
        store._sales_ledger_lock()
        moves = self.env['ab_inventory'].sudo().search([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
            ('res_id', 'in', self.line_ids.ids),
        ])
        if (not moves and not waiting) or any(move.qty >= 0 for move in moves):
            raise ValidationError(_('The original sale has no verified stock history.'))
        entries = list(data['events'])
        parent = entries[0]['payload']
        event = _event(self, 'cancel', [], parent['amount'], parent['token'])
        if moves:
            self.env['ab_inventory_process']._post_sales_movements(store, event['token'], [
                ('ab_sales_line', move.res_id, move.source_id.id, -move.qty) for move in moves
            ])
        cancel = [{'payload': event}]
        if not waiting:
            cancel = self.env['ab_sales_inventory']._number_local_stock_events(store, cancel)
        entries.extend(cancel)
        self.sudo()._write_submission_state({'status': 'cancelled', 'sync_state': False if waiting else 'queued',
                                             'sync_json': dict(data, events=entries)})
        if not waiting:
            self.store_id._schedule_sales_stock_delivery()
        return True

    def action_open_sales_return(self):
        self.ensure_one()
        if not (self.sudo().sync_json or {}).get('sales_stock'):
            raise ValidationError(_('The original sale has no verified stock history.'))
        self.check_access('read')
        if self.sync_state == 'waiting_stock':
            raise ValidationError(_('Reconcile the original sale stock before processing a return.'))
        if self.status != 'saved':
            raise ValidationError(_('Settle the stock sale before opening its return.'))
        returns = self.env['ab_sales_return_header']
        draft = returns.search([('origin_header_id', '=', self.id), ('store_id', '=', self.store_id.id),
                                ('status', '=', 'prepending')], limit=1)
        if not draft:
            draft = returns.create({'origin_header_id': self.id, 'store_id': self.store_id.id})
            draft.action_load_lines()
        return {'type': 'ir.actions.act_window', 'res_model': returns._name, 'res_id': draft.id,
                'view_mode': 'form', 'target': 'new'}


class StockSaleLine(models.Model):
    _inherit = 'ab_sales_line'

    def _recompute_inventory_json(self, crx=None):
        for store in self.header_id.store_id:
            lines = self.filtered(lambda line: line.header_id.store_id == store and line.product_id)
            payloads = self.env['ab_sales_inventory']._sales_stock_payloads(store, lines.product_id)
            for line in lines:
                line.inventory_json = payloads[line.product_id.id]


class StockSalePOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _receipt_request(self, store, action, values):
        if action not in ('pending_purchase_receipt', 'approve_purchase_receipt', 'reject_purchase_receipt', 'deliver_purchase_receipt'):
            raise ValidationError(_('Invalid purchase receipt response.'))
        cache = self.env['ab_sales_inventory']
        if action == 'pending_purchase_receipt':
            try:
                return cache._sales_stock_rpc(action, store=store.code, **values)
            except requests.RequestException as exc:
                raise UserError(_('Central could not confirm the request. Refresh the pending receipts and try again.')) from exc
        # The public POS action already checked the employee's receipt approval
        # permission. Do not require a second receipt role on the Odoo login.
        cache._sales_stock_scope(store)
        destination = cache._offline_destination()
        key, revision = values.get('receipt_key'), values.get('revision')
        if (not isinstance(key, str) or not key.isascii() or not key.isdigit() or len(key) > 10
                or not isinstance(revision, str) or len(revision) != 64):
            raise ValidationError(_('Invalid purchase receipt response.'))
        token = str(uuid5(NAMESPACE_URL, f'{destination}:purchase:{store.code}:{key}'))
        headers = self.env['ab_inventory_header'].sudo()
        store._sales_ledger_lock()
        prior = headers.search([('sales_operation_id', '=', token), ('store_id', '=', store.id)], limit=1)
        if action == 'deliver_purchase_receipt':
            if not prior or prior.sales_purchase_payload['revision'] != revision:
                return dict(store=store.code, key=key, state='changed')
            prior._deliver_sales_purchase_receipt(destination)
            state = prior.sales_purchase_state
            return dict(store=store.code, key=key, state='changed' if state == 'attention' else state)
        superseded = (prior and prior.sales_purchase_state == 'attention'
                      and prior.sales_purchase_payload.get('central_state') in ('changed', 'unavailable'))
        if action == 'reject_purchase_receipt':
            reason = values.get('reason')
            if not isinstance(reason, str) or not reason.strip():
                raise ValidationError(_('Enter a reason for rejection.'))
            if prior and not superseded:
                raise UserError(_('This receipt already has a branch approval.'))
            try:
                result = cache._sales_stock_rpc(
                    action, store=store.code, receipt_key=key, revision=revision, token=token,
                    reason=reason.strip(), employee=values['employee'])
            except requests.RequestException as exc:
                raise UserError(_('Central could not confirm the request. Refresh the pending receipts and try again.')) from exc
            if (result.get('store') != store.code or result.get('key') != key
                    or result.get('state') not in ('rejected', 'changed', 'unavailable')):
                raise ValidationError(_('Invalid purchase receipt response.'))
            return result
        if prior and not superseded:
            if prior.sales_purchase_state == 'received':
                return dict(store=store.code, key=key, state='already_received')
            if prior.sales_purchase_payload['revision'] != revision or prior.sales_purchase_state == 'attention':
                return dict(store=store.code, key=key, state='changed')
        else:
            page = self._receipt_request(store, 'pending_purchase_receipt', {
                'cursor': int(key), 'direction': 'refresh',
            })
            item = page.get('receipt')
            if (not isinstance(item, dict) or item.get('store') != store.code or item.get('key') != key
                    or item.get('revision') != revision):
                return dict(store=store.code, key=key, state='changed')
            lines = item.get('lines')
            try:
                snapshot = cache._sales_stock_rpc(
                    'purchase_receipt_sources', store=store.code, receipt_key=key, revision=revision)
            except requests.RequestException as exc:
                raise UserError(_('Central could not confirm the request. Refresh the pending receipts and try again.')) from exc
            self.env['ab_product_source']._import_receipt_batches(store, key, lines, snapshot)
            headers._sales_purchase_batch_sources(lines)
            queue_values = {
                'sales_purchase_state': 'queued',
                'sales_purchase_payload': dict(key=key, revision=revision, destination=destination, lines=lines,
                                               employee=values.get('employee') or self.env.user.display_name),
            }
            if prior:
                prior.write(queue_values)
            else:
                prior = headers.create(dict(queue_values, sales_operation_id=token, header_ref='branch-stock/' + token,
                                            store_id=store.id))
        # Delivery runs after the outbox entry is saved.
        prior._schedule_sales_purchase_delivery()
        return dict(store=store.code, key=key, state='queued')

    @api.model
    def pos_refresh_pos_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        store = self._get_store_record(store_id)
        products = self.env['ab_product'].browse(product_ids or []).exists()
        products.check_access('read')
        data = self.env['ab_sales_inventory']._sales_stock_payloads(store, products)
        return {
            product.id: dict(balance=balance, refresh_success=True, inventory_json=data[product.id],
                             is_priced=product._pos_uses_batch_prices(),
                             available_prices=self._available_prices_from_inventory(product, data[product.id]))
            if include_sync_metadata else balance
            for product in products
            for balance in [sum(row['qty'] for row in data[product.id]['data'])]
        }

    def _available_prices_from_inventory(self, product, inventory_json):
        if not (inventory_json or {}).get('sales_ledger'):
            return super()._available_prices_from_inventory(product, inventory_json)
        prices = defaultdict(float)
        for row in inventory_json['data']:
            if row['qty'] > 0:
                prices[round(row['price'], 8)] += row['qty']
        return _ledger_price_options(product, prices)

    @api.model
    def pos_product_details(self, store_id, product_id):
        store = self._get_store_record(store_id)
        product = self.env['ab_product'].browse(int(product_id)).exists()
        product.ensure_one()
        product.check_access('read')
        payload = self.env['ab_sales_inventory']._sales_stock_payloads(store, product)[product.id]
        prices = self._available_prices_from_inventory(product, payload)
        balance = sum(row['qty'] for row in payload['data'])
        preferred = next((option for option in prices if option['is_default']), prices[-1])
        return dict(balance=balance, pos_balance=balance, total_balance=balance, cost=0,
                    sell_price=preferred['price'], available_prices=prices,
                    is_priced=product._pos_uses_batch_prices(), inventory_table_html='',
                    uom_id=product.uom_id.id, uom_name=product.uom_id.name, uom_factor=product.uom_id.factor,
                    uom_category_id=product.uom_category_id.id, default_uom_id=product.uom_id.id,
                    default_uom_factor=product.uom_id.factor, default_price=product.default_price,
                    only_default_sales_uom=product.only_default_sales_uom)

class StockReturnLine(models.Model):
    _inherit = 'ab_sales_return_line'

    sales_return_source_id = fields.Many2one('ab_product_source', string='Returned Batch',
                                            domain="[('product_id', '=', product_id)]")

    def _check_return_line_edit(self, headers):
        if not self.env['ab_sales_return_header']._return_internal() and any(
                (header.sudo().sync_json or {}).get('sales_stock') for header in headers):
            raise AccessError(_('Posted sales stock returns cannot be changed.'))
        return super()._check_return_line_edit(headers)


class StockReturn(models.Model):
    _inherit = 'ab_sales_return_header'

    # An existing inherited form can still refer to this while its parent
    # is validated during an upgrade. It no longer gates the stock ledger.
    sales_ledger_return = fields.Boolean(compute='_compute_sales_ledger_return')
    sales_stock_return = fields.Boolean(compute='_compute_sales_stock_return', store=True, index=True)

    @api.depends('store_id')
    def _compute_sales_ledger_return(self):
        for record in self:
            record.sales_ledger_return = bool(record.store_id)

    @api.depends('sync_json')
    def _compute_sales_stock_return(self):
        for record in self:
            record.sales_stock_return = bool((record.sudo().sync_json or {}).get('sales_stock'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_sales_return_stock_state(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._check_sales_return_stock_state([vals])
        return super().write(vals)

    def _offline_write(self, vals):
        return super(StockReturn, self._return_records())._offline_write(vals)

    def _check_return_store(self):
        for record in self:
            record.env['ab_sales_inventory']._sales_stock_scope(record.store_id)

    def _check_sales_return_stock_state(self, vals_list):
        if not (self.env.su or self._return_internal()) and any(
            {'sync_state', 'sync_json', 'sync_next_retry_at'} & vals.keys() for vals in vals_list
        ):
            raise AccessError(_('Sales stock sync state cannot be changed manually.'))

    def _sales_return_original(self):
        original = self._origin_sale()
        data = (original.sudo().sync_json or {}) if original else {}
        if not data.get('sales_stock') or original.status != 'saved' or original.store_id != self.store_id:
            raise ValidationError(_('The original sale has no verified stock history.'))
        original.check_access('read')
        if original.sync_state == 'waiting_stock':
            raise ValidationError(_('Reconcile the original sale stock before processing a return.'))
        self._validate_invoice_return_window(original.id, original.create_date)
        return original, data

    def action_load_lines(self):
        self.ensure_one()
        self._lock_return()
        if self.status != 'prepending':
            raise ValidationError(_('Only draft returns can load stock lines.'))
        original, data = self._sales_return_original()
        self.line_ids.unlink()
        self.env['ab_sales_return_line'].create([
            dict(header_id=self.id, sale_line_id=line.id, product_id=line.product_id.id,
                 uom_id=line.uom_id.id, source_uom_factor=line.uom_id.factor, qty_str='0',
                 qty_sold=line.qty, qty_sold_source=line.qty, max_returnable_qty=line.qty,
                 max_returnable_source=line.qty, sell_price=line.sell_price)
            for line in original.line_ids
        ])
        self._write_return_state({'total_sales_net': data['totals']['total_bill_net']})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    def action_set_pending(self):
        for record in self:
            record._post_sales_stock_return()
        return True

    def _post_sales_stock_return(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        store = self.store_id
        inventory._require_employee_stock(store, 'return')
        self._lock_return()
        if self.status == 'pending' and (self.sudo().sync_json or {}).get('sales_stock'):
            return
        selected = self.line_ids.filtered(lambda line: line.qty > 0)
        if self.status != 'prepending' or not selected or any(line.qty < 0 for line in self.line_ids):
            raise ValidationError(_('Select positive quantities on a draft stock return.'))
        original, data = self._sales_return_original()
        store._sales_ledger_lock()
        inventory._check_local_stock_authority(store)
        issued, previous = self._sales_return_batch_evidence(original)
        eligible_sources = self._sales_return_batches_by_line(issued, original)
        rows, postings, assignments = [], [], defaultdict(list)
        gross = 0
        original_lines = {line.id: line for line in original.line_ids}
        for line in selected:
            sold = original_lines.get(line.sale_line_id)
            sources = eligible_sources.get(line.sale_line_id, self.env['ab_product_source'].sudo())
            if line.sales_return_source_id:
                source = sources & line.sales_return_source_id.sudo()
            else:
                source = sources if len(sources) == 1 else self.env['ab_product_source'].sudo()
            if (not sold or sold.product_id != line.product_id or not source
                    or line.uom_id.category_id != sold.uom_id.category_id):
                raise ValidationError(_('Select the verified, unexpired batch returned for this sale line.'))
            pieces = Decimal(str(line.qty)) * Decimal(str(line.uom_id.factor)) / Decimal(str(source.sales_reference_per_piece))
            count = int(pieces.to_integral_value())
            key = (sold.id, source.id)
            if count <= 0 or abs(pieces - count) > Decimal('0.000001') or issued.get(key, 0) < count:
                raise ValidationError(_('The return exceeds the available quantity from the original batch.'))
            issued[key] -= count
            if not line.sales_return_source_id:
                assignments[source.id].append(line.id)
            gross += sold.sell_price * line.qty * line.uom_id.factor / sold.uom_id.factor
            rows.append(_line_event(line, [{'source': source.res_id, 'pieces': count}], sold.id))
            postings.append((line._name, line.id, source.id, count))
        for source_id, line_ids in assignments.items():
            self.env['ab_sales_return_line'].browse(line_ids).write({'sales_return_source_id': source_id})
        totals = data['totals']
        refund = round(gross * totals['total_bill_net'] / totals['total_bill'], 4) if totals['total_bill'] else 0
        prior_refunds = sum(record.sync_json['events'][0]['payload']['amount'] for record in previous)
        refund = max(0, min(refund, round(totals['total_bill_net'] - prior_refunds, 4)))
        event = _event(self, 'return', rows, refund, data['events'][0]['payload']['token'])
        self.env['ab_inventory_process']._post_sales_movements(store, event['token'], postings)
        entries = inventory._number_local_stock_events(store, [{'payload': event}])
        self.sudo()._write_return_state({
            'status': 'pending', 'sync_state': 'queued', 'sync_next_retry_at': False,
            'sync_json': {'sales_stock': True, 'destination': data['destination'], 'events': entries},
        })
        self.store_id._schedule_sales_stock_delivery()

    def _sales_return_batch_evidence(self, original):
        self.ensure_one()
        store = self.store_id
        moves = self.env['ab_inventory'].sudo()
        issued = {(line, source.id): -qty for line, source, qty in moves._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
            ('res_id', 'in', original.line_ids.ids),
        ], ['res_id', 'source_id'], ['qty:sum'])}
        previous = self.sudo().search([
            ('origin_header_id', '=', original.id), ('store_id', '=', store.id), ('id', '!=', self.id),
        ]).filtered(lambda record: (record.sync_json or {}).get('sales_stock'))
        return_line_by_id = {line.id: line.sale_line_id for line in previous.line_ids}
        for line, source, qty in moves._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_return_line'),
            ('res_id', 'in', list(return_line_by_id)),
        ], ['res_id', 'source_id'], ['qty:sum']):
            key = (return_line_by_id[line], source.id)
            issued[key] = issued.get(key, 0) - qty
        return issued, previous

    def _sales_return_batches_by_line(self, issued, original):
        sources = self.env['ab_product_source'].sudo()
        by_source = {source.id: source for source in sources.browse(
            {source_id for (_, source_id), qty in issued.items() if qty > 0},
        )}
        products = {line.id: line.product_id.id for line in original.line_ids}
        today = fields.Date.context_today(self)
        available = defaultdict(list)
        for (line_id, source_id), qty in sorted(issued.items()):
            source = by_source.get(source_id)
            if (qty > 0 and source and source.product_id.id == products.get(line_id) and source.res_id > 0
                    and source.sales_reference_per_piece > 0
                    and (not source.exp_date or source.exp_date >= today)):
                available[line_id].append(source_id)
        return {line_id: sources.browse(ids) for line_id, ids in available.items()}

    def _sales_return_batch_options(self):
        self.ensure_one()
        if self.status != 'prepending':
            return {}
        self.env['ab_sales_inventory']._sales_stock_scope(self.store_id)
        original = self._origin_sale()
        if not original:
            return {}
        original.check_access('read')
        issued, _previous = self._sales_return_batch_evidence(original)
        return {
            line_id: [{'id': source.id, 'reference': source.res_id,
                       'expiry': fields.Date.to_string(source.exp_date)} for source in batches]
            for line_id, batches in self._sales_return_batches_by_line(issued, original).items()
        }

    def _can_settle_return_stock(self):
        self.ensure_one()
        return self.status == 'pending' and self.sales_stock_return and (
            self.sync_state == 'received' or (self.sync_state == 'queued' and self.sales_outbox_sequence > 0))

    def _sales_stock_refunded(self):
        """For a cashier integration to call in the actual refund transaction."""
        self.ensure_one()
        self._lock_return()
        data = dict(self.sudo().sync_json or {})
        if not data.get('sales_stock') or not self._can_settle_return_stock():
            raise ValidationError(_('Confirm Central stock posting before settlement.'))
        entries = list(data['events'])
        parent = entries[0]['payload']
        refund = [{'payload': _event(self, 'refund', [], parent['amount'], parent['token'])}]
        if self.store_id.sudo().sales_stock_epoch:
            self.store_id._sales_ledger_lock()
            refund = self.env['ab_sales_inventory']._number_local_stock_events(self.store_id, refund, settlement=True)
        entries.extend(refund)
        self._write_return_state({'status': 'saved', 'sync_state': 'queued', 'sync_json': dict(data, events=entries)})
        self.store_id._schedule_sales_stock_delivery()


class StockSaleUI(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def pos_store_connection_status(self, store_id):
        """Report the transport state, not whether the store may sell."""
        store = self.env['ab_store'].browse(int(store_id)).exists()
        inventory = self.env['ab_sales_inventory']
        inventory._sales_stock_scope(store)
        result = {'branch': 'connected', 'central': 'unavailable',
                  'ledger_enabled': True, 'offline_sales': False}
        try:
            data = inventory._sales_stock_rpc('stock_status', store=store.code)
            if data.get('store') == store.code and data.get('state') == 'available':
                result['central'] = 'online'
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in (401, 403):
                result['central'] = 'denied'
            elif status in (502, 503, 504):
                result['central'] = 'offline'
        except requests.exceptions.SSLError:
            pass
        except (requests.Timeout, requests.ConnectionError):
            result['central'] = 'offline'
        except (requests.RequestException, UserError, ValueError):
            pass
        result['offline_sales'] = result['central'] == 'offline'
        return result

    @api.model
    def pos_store_status(self, store_id=None):
        store_id = store_id.id if isinstance(store_id, models.BaseModel) else store_id
        return bool(store_id and self.pos_store_connection_status(store_id)['central'] == 'online')
