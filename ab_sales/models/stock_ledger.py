"""Stock movements and durable delivery for stores enrolled in the sales ledger."""
from collections import defaultdict
from decimal import Decimal, ROUND_DOWN
from math import isclose, isfinite
from uuid import NAMESPACE_URL, uuid4, uuid5

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import STOCK_PIECE_STEP, stock_piece_payload

from .offline_sales import SYNC_STATES


_EMPLOYEE_SALES_STOCK = object()
_RECORD_MOVEMENT = object()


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

    def _stock_batch_revision(self, store, version=None):
        """Operational terms, separate from the original receipt."""
        self.ensure_one()
        if version not in (None, 1):
            raise ValidationError(_('The recorded batch revision is unavailable.'))
        batch = self.sudo().with_context(lang='en_US')
        factor = batch.uom_id.factor
        return dict(version=1, uom_id=batch.uom_id.id, unit=batch.uom_id.name, unit_factor=factor,
                    reference_per_piece=batch.sales_reference_per_piece,
                    reference_price=batch.price / factor if factor > 0 else 0,
                    price=batch.price, unit_cost=batch.unit_cost,
                    expiry=fields.Date.to_string(batch.exp_date))

    def _legacy_batch_sales_unit(self, terms):
        unit = self.uom_id
        product = self.product_id
        if (self.uom_sales_id or terms.get('corrected_sale_unit_id') or terms.get('sales_uom_id')
                or unit.category_id == product.uom_id.category_id == product.uom_category_id):
            return unit.browse()
        return unit

    def _stock_package_available(self, terms):
        if not terms.get('batch_sales_factor'):
            if self.uom_sales_id and not (terms.get('corrected_sale_unit_id') or terms.get('sales_uom_id')):
                unit = self.uom_sales_id
                return (unit.active and self.uom_category_id.active and unit.category_id == self.uom_category_id
                        and isfinite(unit.factor) and unit.factor > 0)
            unit = self._legacy_batch_sales_unit(terms)
            if unit:
                return bool(unit.active and unit.category_id.active and unit.factor > 0
                            and unit.id == terms['uom_id'] and unit.factor == terms['unit_factor'])
            return self._stock_revision_matches_sales_unit(terms, self.product_id.uom_id)
        sale = self.env['ab_product_uom'].sudo().browse(terms['sales_uom_id'])
        return (sale.active and sale.category_id.active and sale.category_id.id == terms['category_id']
                and sale.factor == terms['batch_sales_factor'] and sale.factor > 0)

    def _stock_sale_package(self, terms):
        if terms.get('batch_sales_factor'):
            unit_id = terms['sales_uom_id']
            category = terms['category_id']
            factor = terms['batch_sales_factor']
            name = terms['sales_unit_name']
        elif not (terms.get('corrected_sale_unit_id') or terms.get('sales_uom_id')):
            unit = self.uom_sales_id or self._legacy_batch_sales_unit(terms)
            if not unit or (unit == self.product_id.uom_id and unit.category_id == self.product_id.uom_category_id):
                return {}
            unit_id, category, factor, name = unit.id, unit.category_id.id, unit.factor, unit.name
        else:
            return {}
        return dict(batch_id=self.res_id, revision=terms['version'], factor=factor,
                    id=unit_id, category=category, name=name, label=f"{terms['unit']} / {name}")

    def _stock_revision_matches_sales_unit(self, terms, unit):
        if terms.get('batch_sales_factor'):
            return bool(unit.active and unit.category_id.id == terms['category_id'] and unit.factor > 0)
        if not terms.get('sales_uom_id'):
            return True
        return bool(unit.active and unit.id == terms['sales_uom_id']
                    and isclose(unit.factor, terms['reference_per_piece'], abs_tol=1e-8, rel_tol=0))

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

    sync_state = fields.Selection(SYNC_STATES, readonly=True, copy=False, index=True)

    def _sales_batch_revision(self):
        self.ensure_one()
        return 1

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_record_movement') is _RECORD_MOVEMENT and self.env.su:
            vals_list = [dict(vals, sync_state='queued') for vals in vals_list]
        else:
            # Generic creation (including defaults/import) is not an outbox.
            vals_list = [dict(vals, sync_state=False) for vals in vals_list]
        return super().create(vals_list)

    def _set_movement_sync_state(self, state):
        if (not self.env.su or state not in ('queued', 'received', 'attention')
                or any(move.status != 'saved' or move.sync_state not in ('queued', 'attention')
                       or move.model_ref not in ('ab_sales_line', 'ab_sales_return_line') for move in self)):
            raise AccessError(_('Sales stock sync state cannot be changed manually.'))
        return super().write({'sync_state': state})

    model_ref = fields.Selection(selection_add=[
        ('ab_sales_line', 'Sales Line'), ('ab_sales_return_line', 'Sales Return Line'),
    ], ondelete={'ab_sales_line': 'set default', 'ab_sales_return_line': 'set default'})

    def _posted_sales_movements(self):
        saved = self.filtered(lambda row: row.status == 'saved')
        if not saved:
            return saved
        # Receipt rows also use a sales operation header, but need not carry
        # a sales line model. Header text is not a protection boundary.
        headers = self.env['ab_inventory_header'].sudo().search(
            fields.Domain('id', 'in', saved.mapped('header_id')) & fields.Domain('sales_operation_id', '!=', False),
        )
        protected = set(headers.ids)
        return saved.filtered(lambda row: row.header_id in protected or row.model_ref in (
            'ab_sales_line', 'ab_sales_return_line',
        ))

    def write(self, vals):
        if 'sync_state' in vals or self._posted_sales_movements():
            raise AccessError(_('Posted sales stock movements cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sales_stock(self):
        if self._posted_sales_movements():
            raise AccessError(_('Posted sales stock movements cannot be deleted.'))

    def _sales_movement_payload(self):
        moves = self.sudo().sorted('id')
        if any(move.status != 'saved' or not move.res_id or not move.source_id.res_id for move in moves):
            raise ValidationError(_('The original sale has no verified stock history.'))
        return [{'res_id': move.id, 'line': move.res_id, 'source': move.source_id.res_id,
                 'model_ref': move.model_ref, 'qty': stock_piece_payload(move.qty)} for move in moves]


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
                    or not source.uom_id.factor
                    or source.uom_id.category_id != (source.uom_category_id or source.product_id.uom_category_id)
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
        return self.env['ab_inventory'].sudo().with_context(_record_movement=_RECORD_MOVEMENT).create([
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
    def _branch_sync_rpc(self, operation, store, payload, *, optional=None):
        # Wrap the existing business payload without changing its operation identity.
        if type(store) is int:
            document = dict(schema='branch-sync-3', operation=operation, store_id=store, payload=payload)
        else:
            document = dict(schema='branch-sync-2', operation=operation, store=store, payload=payload)
        if optional is not None:
            document['optional'] = optional
        return self._sales_stock_rpc('sync_branch_document', document=document)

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
        if not (self.env.user.has_group('base.group_system')
                or self.env.user.has_group('ab_sales.group_sales_stock_operator')):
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
        today = fields.Date.to_string(fields.Date.context_today(self))
        rows = []
        for ref, (source, qty) in self._sales_local_sources(store, products).items():
            try:
                terms = source._stock_batch_revision(store)
            except ValidationError as error:
                raise ValidationError(source.product_id._pos_line_message(str(error))) from error
            if (qty > 0 and terms['reference_per_piece'] > 0 and terms['unit_factor'] > 0
                    and source._stock_package_available(terms)
                    and (not terms['expiry'] or terms['expiry'] >= today)):
                rows.append(dict(source=ref, product=source.product_id.code, pieces=stock_piece_payload(qty),
                                 package=source._stock_sale_package(terms),
                                 reference_per_piece=terms['reference_per_piece'],
                                 reference_price=terms['reference_price'], expiry=terms['expiry']))
        return rows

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
        unpriced_rows = defaultdict(list)
        for source, qty in groups:
            product = source.product_id
            if qty > 0 and product.id in visible_ids:
                terms = source._stock_batch_revision(store)
                package = source._stock_sale_package(terms)
                factor = package.get('factor', product.uom_id.factor)
                if factor > 0 and source._stock_package_available(terms):
                    quantity = qty * terms['reference_per_piece'] / factor
                    result[product.id] += quantity
                    if not product._pos_uses_batch_prices():
                        unpriced_rows[product.id].append(dict(qty=quantity, package=package))
        for product in visible:
            rows = unpriced_rows[product.id]
            factor = _unpriced_pool_factor(product, rows)
            if factor:
                result[product.id] = sum(row['qty'] * row['package'].get('factor', factor) / factor for row in rows)
        return result

    @api.model
    def _sales_stock_payloads(self, store, products):
        by_code = {product.code: product for product in products}
        payloads = {product.id: {'sales_ledger': True, 'is_service': product.is_service, 'data': []}
                    for product in products}
        for row in self._sales_local_batches(store, products):
            product = by_code.get(row['product'])
            if not product:
                raise ValidationError(_('The local sales batch does not match Central.'))
            rate = row['reference_per_piece']
            factor = row['package'].get('factor', product.uom_id.factor)
            if not factor:
                raise ValidationError(product._pos_line_message(_('The local sales batch does not match Central.')))
            payloads[product.id]['data'].append(dict(
                source_id=row['source'], qty=row['pieces'] * rate / factor, package=row['package'],
                qty_in_small_unit=row['pieces'] * rate, price=row['reference_price'] * factor,
                exp_date=row['expiry'], store_id=store.id, product_id=product.id,
            ))
        for product in products:
            rows = payloads[product.id]['data']
            factor = _unpriced_pool_factor(product, rows)
            if factor:
                for row in rows:
                    ratio = factor / row['package'].get('factor', factor)
                    row.update(qty=row['qty'] / ratio, price=row['price'] * ratio, package={})
        return payloads

def _ledger_price_options(product, quantities):
    # Map each displayed/billed price to its single stock price group.
    catalog = round(product.default_price or 0.0, 8)
    highest = max(quantities, default=None)
    if not product._pos_uses_batch_prices():
        billed = catalog if highest is None else max(catalog, highest)
        qty = sum(quantities.values())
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


def _unpriced_pool_factor(product, rows):
    if product._pos_uses_batch_prices() or not rows:
        return None
    unit = product.uom_id
    factor = unit.factor if unit else 1.0
    if not isfinite(factor) or factor <= 0:
        return None
    for row in rows:
        package = row.get('package') or {}
        if package and (not unit or not unit.active or package.get('category') != unit.category_id.id
                        or unit.category_id != product.uom_category_id
                        or not isfinite(package.get('factor', 0)) or package.get('factor', 0) <= 0):
            return None
    return factor


def _group_price_options(product, rows):
    quantities = defaultdict(float)
    grouped = defaultdict(float)
    packages = {}
    today = fields.Date.to_string(fields.Date.context_today(product))
    for row in rows:
        expiry = row.get('exp_date') or False
        if row.get('qty', 0) > 0 and (not expiry or expiry >= today):
            price = round(row['price'], 8)
            quantities[price] += row['qty']
            package = row.get('package') or {}
            batch = package.get('batch_id', 0)
            packages[batch] = package
            grouped[(price, expiry, batch)] += row['qty']
    eligible = [row for row in rows if row.get('qty', 0) > 0
                and (not row.get('exp_date') or row['exp_date'] >= today)]
    pool_factor = _unpriced_pool_factor(product, eligible)
    if pool_factor:
        pooled = defaultdict(float)
        for row in eligible:
            ratio = pool_factor / (row.get('package') or {}).get('factor', pool_factor)
            pooled[round(row['price'] * ratio, 8)] += row['qty'] / ratio
        option = _ledger_price_options(product, pooled)[0]
        return [dict(option, package={}, group=dict(stock_price=option['stock_price'], expiry=False, pooled=True))]
    options = _ledger_price_options(product, quantities)
    result = []
    for (price, expiry, batch), qty in sorted(grouped.items(), key=lambda item: (item[0][0], item[0][1] or '')):
        candidates = [option for option in options if option['stock_price'] == price]
        if not product._pos_uses_batch_prices():
            candidates = options
        for option in candidates:
            group = dict(stock_price=price, expiry=expiry)
            package = packages[batch]
            if batch:
                group.update(batch_id=batch, revision=package['revision'])
            result.append(dict(option, package=package, qty=qty, stock_qty=qty, stock_price=price, group=group,
                               badge_key=f"{option['price']}:{price}:{expiry or ''}:{batch}"))
    return result or options


def _line_event(line, batches, original_line=None):
    return {
        'line': line.id, 'product': line.product_id.code, 'unit': line.uom_id.with_context(lang='en_US').name,
        'qty': line.qty, 'factor': line.uom_id.factor, 'price': line.sell_price,
        'batches': batches, 'original_line': original_line,
        'group': (line.inventory_json or {}).get('selected_group'),
        'stock_mode': (line.inventory_json or {}).get('stock_mode', 'stock'),
    }




class StockSale(models.Model):
    _inherit = 'ab_sales_header'

    status = fields.Selection(selection_add=[('cancelled', 'Cancelled')], ondelete={'cancelled': 'set default'})
    sales_stock_sale = fields.Boolean(compute='_compute_sales_stock_sale', store=True, index=True)
    without_stock_json = fields.Json(string='Outstanding Stock', readonly=True, copy=False)
    posted_at = fields.Datetime(string='Posted At', readonly=True, copy=False)
    posted_gross_amount = fields.Float(string='Posted Gross Amount', digits=(20, 4), readonly=True, copy=False)
    posted_net_amount = fields.Float(string='Posted Net Amount', digits=(20, 4), readonly=True, copy=False)

    @api.depends('posted_at')
    def _compute_sales_stock_sale(self):
        for record in self:
            record.sales_stock_sale = bool(record.posted_at)

    @api.model_create_multi
    def create(self, vals_list):
        self._check_sales_stock_state(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('status') == 'cancelled' and any(record.status in ('pending', 'saved') for record in self):
            raise ValidationError(_('Submitted bills cannot be cancelled. Use the return workflow after payment.'))
        self._check_sales_stock_state([vals])
        return super().write(vals)

    def _offline_write(self, vals):
        return super(StockSale, self._submission_records())._offline_write(vals)

    def _check_sales_stock_state(self, vals_list):
        protected = {'sync_state', 'sync_next_retry_at', 'without_stock_json', 'posted_at',
                     'posted_gross_amount', 'posted_net_amount'}
        if not self._submission_internal() and any(protected & vals.keys() for vals in vals_list):
            raise AccessError(_('Sales stock sync state cannot be changed manually.'))

    def _allocate_sales_batches(self, lines, *, reconcile=False):
        """Allocate only the requested stock lines under the store lock."""
        inventory = self.env['ab_sales_inventory']
        sale_lines = self.line_ids.browse([row['line'] for row in lines])
        stock_products = sale_lines.product_id
        sale_units = {line.id: line.uom_id for line in sale_lines}
        batches_available = inventory._sales_local_batches(self.store_id, stock_products)
        local = inventory._sales_local_sources(self.store_id, stock_products)
        step = (STOCK_PIECE_STEP if self.env['ab_inventory']._fractional_quantity_reports_ready() else Decimal(1))
        available = {key: Decimal(str(qty)).quantize(step, rounding=ROUND_DOWN) for key, (_, qty) in local.items()}
        batches = {row['source']: row for row in batches_available}
        prior_versions = defaultdict(set)
        if reconcile:
            sources = {source.id: ref for ref, (source, _qty) in local.items()}
            for move in self.env['ab_inventory'].sudo().search([
                ('store_id', '=', self.store_id.id), ('model_ref', '=', 'ab_sales_line'),
                ('res_id', 'in', sale_lines.ids), ('source_id', 'in', list(sources)),
                ('status', '=', 'saved'), ('qty', '<', 0),
            ]):
                prior_versions[move.res_id, sources[move.source_id.id]].add(move._sales_batch_revision())
        products = {product.code: product for product in stock_products}
        by_product = defaultdict(list)
        quantities = defaultdict(lambda: defaultdict(float))
        pool_batches = list(batches_available)
        if reconcile:
            for row in lines:
                for reserved in row['batches']:
                    source = local.get(reserved['source'], (None, 0))[0]
                    if source:
                        terms = source._stock_batch_revision(self.store_id)
                        pool_batches.append(dict(product=source.product_id.code,
                                                 package=source._stock_sale_package(terms)))
        pool_factors = {code: _unpriced_pool_factor(product, [batch for batch in pool_batches
                                                            if batch['product'] == code])
                        for code, product in products.items()}
        for batch in sorted(batches_available, key=lambda row: row['source']):
            ref, code = batch['source'], batch['product']
            by_product[code].append(ref)
            if ref not in local or code not in products:
                continue
            source, qty = local[ref]
            pieces = min(qty, batch['pieces'])
            rate = batch['reference_per_piece']
            if (pieces > 0 and source.product_id == products[code] and rate > 0
                    and abs(source._stock_batch_revision(self.store_id)['reference_per_piece'] - rate) <= 1e-8):
                factor = pool_factors[code] or batch['package'].get('factor', products[code].uom_id.factor)
                quantities[code][round(batch['reference_price'] * factor, 8)] += pieces * rate / factor
        options = {
            code: {option['price']: option['stock_price']
                   for option in _ledger_price_options(product, quantities[code])}
            for code, product in products.items()
        }

        def verified_rate(ref, row, stock_price):
            batch = batches.get(ref)
            group = row.get('group')
            pooled = bool(pool_factors[row['product']] and (reconcile or group and group.get('pooled') is True))
            if (ref not in local or not batch or batch['product'] != row['product']
                    or (not pooled and stock_price != round(batch['reference_price'] * batch.get('package', {}).get('factor', products[row['product']].uom_id.factor), 8))):
                return None
            if not reconcile and group:
                if pooled:
                    if batch.get('expiry') and batch['expiry'] < today:
                        return None
                elif ((batch.get('expiry') or False) != group['expiry']
                      or (group['expiry'] and group['expiry'] < today)):
                    return None
            source = local[ref][0]
            terms = source._stock_batch_revision(self.store_id)
            package = batch.get('package') or {}
            if package:
                if ((not pooled and (not group or group.get('batch_id') != ref
                                     or group.get('revision') != terms['version']))
                        or sale_units[row['line']].category_id.id != package['category']):
                    return None
            elif (group and group.get('batch_id')
                  or sale_units[row['line']].category_id != source.product_id.uom_category_id):
                return None
            previous = prior_versions.get((row['line'], ref))
            if (not source._stock_revision_matches_sales_unit(terms, sale_units[row['line']])
                    or previous and previous != {terms['version']}):
                return None
            rate = Decimal(str(terms['reference_per_piece']))
            if (source.product_id.code != row['product'] or rate <= 0
                    or abs(rate - Decimal(str(batch['reference_per_piece']))) > Decimal('0.00000001')):
                raise ValidationError(products[row['product']]._pos_line_message(
                    _('The local sales batch does not match Central.')))
            return rate

        remaining, stock_prices = {}, {}
        today = fields.Date.to_string(fields.Date.context_today(self))
        for row in lines:
            code = row['product']
            product = products[code]
            product_factor = product.uom_id.factor
            selected = row.get('group')
            if selected is not None and not isinstance(selected, dict):
                raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
            pooled = bool(selected and selected.get('pooled') is True or reconcile and pool_factors[code])
            if pooled and not pool_factors[code]:
                raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
            if selected and 'batch_id' in selected:
                ref = selected['batch_id']
                if type(ref) is not int or type(selected.get('revision')) is not int or ref not in batches:
                    raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                package = batches[ref]['package']
                if (not package or package['revision'] != selected['revision'] or batches[ref]['product'] != code
                        or sale_units[row['line']].category_id.id != package['category']
                        or (product.only_default_sales_uom and sale_units[row['line']].id != package['id'])):
                    raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                product_factor = package['factor']
            elif sale_units[row['line']].category_id != product.uom_category_id:
                raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
            elif (not selected and not reconcile and row.get('stock_mode') != 'shortage'
                  and not pool_factors[code] and any(batches[ref]['package'] for ref in by_product[code])):
                raise ValidationError(product._pos_line_message(_('Select a stock group for every item.')))
            billed = round(row['price'] * product_factor / row['factor'], 8)
            # A shortage can use any available, unexpired batch at the original billed price.
            stock_price = billed if reconcile else options[code].get(billed)
            group = None if reconcile else row.get('group')
            if group is None and not reconcile and row.get('stock_mode') != 'shortage':
                eligible = _group_price_options(product, [
                    dict(price=batch['reference_price'] * product_factor,
                         qty=batch['pieces'], exp_date=batch['expiry'])
                    for batch in batches_available if batch['product'] == code])
                matching = [option for option in eligible if 'group' in option and isclose(option['price'], billed, rel_tol=1e-12)]
                unique = {tuple(option['group'].items()): option['group'] for option in matching}
                if len(unique) > 1:
                    raise ValidationError(product._pos_line_message(_('Select a stock group for every item.')))
                if unique:
                    group = row['group'] = next(iter(unique.values()))
            if group is not None:
                if (not isinstance(group, dict) or frozenset(group) not in (
                        {'stock_price', 'expiry'}, {'stock_price', 'expiry', 'batch_id', 'revision'},
                        {'stock_price', 'expiry', 'pooled'})
                        or type(group['stock_price']) not in (int, float) or not isfinite(group['stock_price'])
                        or (group['expiry'] is not False and not isinstance(group['expiry'], str))):
                    raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                if group['expiry']:
                    try:
                        if fields.Date.to_string(fields.Date.to_date(group['expiry'])) != group['expiry']:
                            raise ValueError()
                    except (ValueError, TypeError):
                        raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                stock_price = round(group['stock_price'], 8)
                if 'pooled' in group:
                    if (group['pooled'] is not True or not pool_factors[code] or group['expiry'] is not False
                            or stock_price != max(quantities[code], default=None)):
                        raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                candidate_terms = ((source, source._stock_batch_revision(self.store_id))
                                   for source, _qty in local.values() if source.product_id == product)
                if not group.get('pooled') and not any(
                    source._stock_sale_package(terms).get('batch_id') == group.get('batch_id')
                    and terms['expiry'] == group['expiry'] and terms['unit_factor'] > 0
                    and source._stock_revision_matches_sales_unit(terms, sale_units[row['line']])
                    and isclose(terms['reference_price'] * product_factor, stock_price, rel_tol=1e-12)
                    for source, terms in candidate_terms
                ):
                    raise ValidationError(product._pos_line_message(_('Invalid stock group.')))
                highest = max(quantities[code], default=stock_price)
                expected = stock_price if product._pos_uses_batch_prices() else max(
                    round(product.default_price or 0.0, 8), highest)
                if product._pos_uses_batch_prices() and billed != stock_price:
                    expected = max(round(product.default_price or 0.0, 8), highest)
                    if stock_price != highest:
                        expected = stock_price
                if billed != expected:
                    raise ValidationError(product._pos_line_message(_('The selected batch price has changed.')))

            factor = Decimal(str(row['factor']))
            quantity = Decimal(str(row['qty'])) * factor
            if not quantity.is_finite() or quantity <= 0:
                raise ValidationError(product._pos_line_message(_('Enter a positive quantity and select a stock group for every item.')))
            reserved_price = None
            for reserved in row['batches']:
                ref, count = reserved['source'], Decimal(str(reserved['pieces']))
                if ref in local and ref not in batches:
                    # A reserved batch may now have zero free pieces. It is
                    # valid for the original allocation, not for another line.
                    source = local[ref][0]
                    terms = source._stock_batch_revision(self.store_id)
                    if terms['unit_factor'] > 0:
                        batches[ref] = dict(
                            product=source.product_id.code, reference_price=terms['reference_price'],
                            reference_per_piece=terms['reference_per_piece'], expiry=terms['expiry'],
                            package=source._stock_sale_package(terms),
                        )
                source = local[ref][0] if ref in local else None
                terms = source._stock_batch_revision(self.store_id) if source else None
                original_price = (round(terms['reference_price'] * product_factor, 8)
                                  if terms and terms['unit_factor'] > 0 else None)
                if reserved_price is None:
                    reserved_price = original_price
                rate = verified_rate(ref, row, reserved_price)
                if (not pooled and original_price != reserved_price) or not rate:
                    raise ValidationError(product._pos_line_message(_('A reserved batch is no longer available at the billed price.')))
                # Previously reserved pieces already reduce the Branch balance.
                quantity -= count * rate
            remaining[row['line']] = quantity
            # Keep the price of any pieces already reserved on this allocation.
            stock_prices[row['line']] = reserved_price if row['batches'] else stock_price

        postings, rows, short = [], [], set()
        for row in lines:
            quantity = remaining[row['line']]
            allocated = {batch['source']: Decimal(str(batch['pieces'])) for batch in row['batches']}
            for ref in by_product[row['product']]:
                if available.get(ref, 0) <= 0:
                    continue
                if row.get('stock_mode') == 'shortage' and not reconcile:
                    continue
                rate = verified_rate(ref, row, stock_prices[row['line']])
                if not rate:
                    continue
                revision = local[ref][0]._stock_batch_revision(self.store_id)['version']
                piece_step = Decimal(1) if revision != 1 else step
                wanted = ((quantity + Decimal('0.00000001')) / rate).quantize(piece_step, rounding=ROUND_DOWN)
                take = min(available[ref].quantize(piece_step, rounding=ROUND_DOWN), wanted)
                if take <= 0:
                    continue
                quantity -= take * rate
                available[ref] -= take
                postings.append(('ab_sales_line', row['line'], local[ref][0].id, -take))
                allocated[ref] = allocated.get(ref, 0) + take
            if not allocated or abs(quantity) > Decimal('0.000001'):
                short.add(row['line'])
            rows.append(dict(row, batches=[{'source': ref, 'pieces': stock_piece_payload(count)}
                                           for ref, count in allocated.items()]))
        return rows, postings, short

    def _post_sales_stock(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        store = self.store_id
        inventory._require_employee_stock(store, 'submit')
        self._lock_for_push()
        self.invalidate_recordset(['sync_state', 'posted_at'])
        if self.status in ('pending', 'saved') and self.sales_stock_sale:
            return True
        self._submission_records()._validate_before_push()
        # Freeze every billed line for Central, but only allocate physical goods.
        sale_rows, stock_rows = [], []
        for line in self.line_ids:
            if (not line.uom_id.active or line.uom_id.factor <= 0
                    or (line.uom_id.category_id != line.product_id.uom_category_id
                        and (line.product_id.is_service or not (line.inventory_json or {}).get('selected_group')))):
                raise ValidationError(line.product_id._pos_line_message(
                    _('Select an active unit from the product unit category.')))
            row = _line_event(line, [])
            sale_rows.append(row)
            if not line.product_id.is_service:
                stock_rows.append(row)
        if stock_rows:
            store._sales_ledger_lock()
            rows, postings, short = self._allocate_sales_batches(stock_rows)
            modern = {line.id for line in self.line_ids if (line.inventory_json or {}).get('allocation_version')}
            changed = next((row for row in rows if row['line'] in modern
                            and row.get('stock_mode') != 'shortage' and row['line'] in short), None)
            if changed:
                product = self.line_ids.browse(changed['line']).product_id
                raise ValidationError(product._pos_line_message(_('Stock changed. Review the distribution before submitting.')))
            local = inventory._sales_local_batches(store, self.line_ids.product_id)
            for code in {row['product'] for row in rows if row['line'] in modern and row.get('stock_mode') == 'shortage'}:
                shortage = sum(row['qty']*row['factor'] for row in rows if row['product']==code and row.get('stock_mode')=='shortage')
                # Compare shortage demand and supply in selling packages across mixed categories.
                factors = {b['source']: b['package']['factor'] for b in local
                           if b['product'] == code and b['package']}
                product = next(line.product_id for line in self.line_ids if line.product_id.code == code)
                catalog_factor = product.uom_id.factor
                if _unpriced_pool_factor(product, [batch for batch in local if batch['product'] == code]):
                    factors = {}
                requested = sum(row['qty'] * row['factor'] /
                                factors.get((row.get('group') or {}).get('batch_id'), catalog_factor)
                                for row in rows if row['product'] == code) * catalog_factor
                supply = sum(batch['pieces'] * batch['reference_per_piece'] * catalog_factor /
                             factors.get(batch['source'], catalog_factor) for batch in local if batch['product'] == code)
                if shortage > max(0,requested-supply)+1e-6:
                    raise ValidationError(product._pos_line_message(
                        _('Available stock must be distributed before selling without stock.')))
        else:
            rows, postings, short = [], [], set()
        missing_reason = next((line for line in self.line_ids if line.id in short and (not line.unavailable_reason
            or (line.unavailable_reason == 'other' and not (line.unavailable_reason_other or '').strip()))), None)
        if missing_reason:
            raise ValidationError(missing_reason.product_id._pos_line_message(
                _('Enter a shortage reason for every item without enough verified stock.')))
        totals = self._compute_header_numbers()
        frozen_lines = self.sudo()._submission_records().line_ids
        by_id = {line.id: line for line in frozen_lines}
        for row in sale_rows:
            line = by_id[row['line']]
            facts = {key: row[key] for key in ('product', 'unit', 'factor', 'price')}
            if row.get('group') is not None:
                facts['group'] = row['group']
            facts['stock_mode'] = row.get('stock_mode', 'stock')
            line.write({'stock_evidence_json': dict(facts, net_amount=line.net_amount)})
        store._pin_record_sync_destination()
        if postings:
            self.env['ab_inventory_process']._post_sales_movements(store, str(uuid4()), postings)
        self.sudo()._write_submission_state({
            **self._get_bill_customer_snapshot_vals(),
            'status': 'pending', 'push_state': 'success', 'submission_phase': 'idle', 'push_message': False,
            'sync_state': 'queued', 'sync_next_retry_at': False,
            'without_stock_json': self._outstanding_stock(rows) if short else False,
            'posted_at': fields.Datetime.now(),
            'posted_gross_amount': totals['total_bill'], 'posted_net_amount': totals['total_bill_net'],
        })
        self._schedule_record_delivery()
        if stock_rows:
            store._schedule_record_inventory_delivery()
        return True

    def _outstanding_stock(self, rows):
        refs = {batch['source'] for row in rows for batch in row['batches']}
        sources = self.env['ab_product_source'].sudo().search(fields.Domain('res_id', 'in', list(refs)))
        rates = {source.res_id: Decimal(str(source._stock_batch_revision(self.store_id)['reference_per_piece']))
                 for source in sources}
        outstanding = {}
        for row in rows:
            required = Decimal(str(row['qty'])) * Decimal(str(row['factor']))
            reserved = sum(Decimal(str(batch['pieces'])) * rates[batch['source']] for batch in row['batches'])
            remaining = required - reserved
            if remaining > Decimal('0.000001'):
                outstanding[str(row['line'])] = {'qty': float(remaining), 'price': row['price'],
                                                  'unit': row['unit'], 'factor': row['factor']}
        return outstanding

    def action_reconcile_sales_stock(self):
        # Keep the stale object button guarded during a rolling upgrade.
        return self._reconcile_sales_stock()

    def _reconcile_sales_stock(self):
        self.ensure_one()
        self.check_access('read')
        store = self.store_id
        inventory = self.env['ab_sales_inventory']
        inventory._require_employee_stock(store, 'reconcile')
        self.sudo()._lock_for_push()
        self.invalidate_recordset(['without_stock_json', 'posted_at', 'status'])
        outstanding = self.sudo().without_stock_json
        if not self.posted_at or not outstanding or self.status not in ('pending', 'saved'):
            raise ValidationError(_('Only a bill awaiting stock reconciliation can be reconciled.'))
        store._sales_ledger_lock()
        store._pin_record_sync_destination()
        by_id = {str(line.id): line for line in self.line_ids.sudo()}
        rows = []
        for key, short in outstanding.items():
            line = by_id[key]
            data = line.stock_evidence_json
            if not data or data.get('product') != line.product_id.code:
                raise ValidationError(_('The original sale has no verified stock history.'))
            rows.append(dict(data, line=line.id, price=short['price'], qty=short['qty'] / short['factor'], batches=[]))
        allocated, postings, short = self._allocate_sales_batches(rows, reconcile=True)
        if not postings:
            raise ValidationError(_('Not enough verified stock at the original sold price.'))
        self.env['ab_inventory_process']._post_sales_movements(store, str(uuid4()), postings)
        self.sudo()._write_submission_state({'without_stock_json': self._outstanding_stock(allocated) or False})
        store._schedule_record_inventory_delivery()
        return True

    def _can_settle_sales_stock(self):
        self.ensure_one()
        return self.status == 'pending' and bool(self.posted_at)

    def _sales_stock_settled(self):
        """The cashier journal changes payment state, not stock delivery."""
        self.ensure_one()
        self._lock_for_push()
        if not self._can_settle_sales_stock():
            raise ValidationError(_('Only submitted pending native documents can be settled.'))
        self._write_submission_state({'status': 'saved'})

    def action_cancel_sales_stock(self):
        raise ValidationError(_('Submitted bills cannot be cancelled. Use the return workflow after payment.'))

    def _check_sales_return_source(self, *, check_window=True):
        self.ensure_one()
        self.check_access('read')
        self.env['ab_sales_inventory']._sales_stock_scope(self.store_id)
        if not self.sales_stock_sale or not self.posted_at:
            raise ValidationError(_('The original sale has no verified stock history.'))
        if self.status != 'saved':
            raise ValidationError(_('Settle the stock sale before opening its return.'))
        if check_window:
            self.env['ab_sales_return_header']._validate_invoice_return_window(self.id, self.create_date)

    def action_open_sales_return(self):
        self._check_sales_return_source(check_window=False)
        return self.env['ab_sales_return_ui_api']._action_payload(sale=self)


class StockSaleLine(models.Model):
    _inherit = 'ab_sales_line'

    def _recompute_inventory_json(self, crx=None):
        for store in self.header_id.store_id:
            lines = self.filtered(lambda line: line.header_id.store_id == store and line.product_id)
            payloads = self.env['ab_sales_inventory']._sales_stock_payloads(store, lines.product_id)
            for line in lines:
                line.inventory_json = dict(payloads[line.product_id.id], **(
                    {'selected_group': line.inventory_json['selected_group']}
                    if 'selected_group' in (line.inventory_json or {}) else {}),
                    stock_mode=(line.inventory_json or {}).get('stock_mode','stock'),
                    allocation_version=(line.inventory_json or {}).get('allocation_version',0))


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
        purchase_uuid = uuid5(NAMESPACE_URL, f'{destination}:purchase:{store.code}:{key}')
        token = str(uuid5(purchase_uuid, revision))
        headers = self.env['ab_inventory_header'].sudo()
        store._sales_ledger_lock()
        # An approval queued before partial releases used the purchase UUID alone.
        candidates = headers.search(fields.Domain('store_id', '=', store.id)
                                    & fields.Domain('sales_operation_id', 'in', [token, str(purchase_uuid)]))
        prior = candidates.filtered(lambda header: (header.sales_purchase_payload or {}).get('revision') == revision)
        if action == 'deliver_purchase_receipt':
            if not prior:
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
                # Central already scopes rejections by revision. Preserve their original retry token.
                result = cache._sales_stock_rpc(
                    action, store=store.code, receipt_key=key, revision=revision, token=str(purchase_uuid),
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
            if prior.sales_purchase_state == 'attention':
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
                                               invoice=item.get('invoice') or '',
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
                             is_priced=product._pos_uses_batch_prices(), is_service=product.is_service,
                             available_prices=self._available_prices_from_inventory(product, data[product.id]))
            if include_sync_metadata else balance
            for product in products
            for balance in [sum(row['qty'] for row in data[product.id]['data'])]
        }

    def _available_prices_from_inventory(self, product, inventory_json):
        if not (inventory_json or {}).get('sales_ledger'):
            return super()._available_prices_from_inventory(product, inventory_json)
        return _group_price_options(product, inventory_json['data'])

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
        unit = product.uom_id
        if not unit or (payload['data'] and all(
                row['package'] and row['package']['category'] != unit.category_id.id for row in payload['data'])):
            package = preferred.get('package') or next((option['package'] for option in prices if option.get('package')), {})
            unit = self.env['ab_product_uom'].browse(package.get('id') or [])
        category = unit.category_id or product.uom_category_id
        return dict(balance=balance, pos_balance=balance, total_balance=balance, cost=0,
                    sell_price=preferred['price'], available_prices=prices, inventory_json=payload,
                    is_priced=product._pos_uses_batch_prices(), is_service=product.is_service, inventory_table_html='',
                    uom_id=unit.id, uom_name=unit.name, uom_factor=unit.factor,
                    uom_category_id=category.id, default_uom_id=unit.id,
                    default_uom_factor=unit.factor, default_price=product.default_price,
                    only_default_sales_uom=product.only_default_sales_uom)

class StockReturnLine(models.Model):
    _inherit = 'ab_sales_return_line'

    sales_return_source_id = fields.Many2one('ab_product_source', string='Returned Batch',
                                            domain="[('product_id', '=', product_id)]")

    posted_unit = fields.Char(string='Posted Unit', readonly=True, copy=False)
    posted_unit_factor = fields.Float(string='Posted Unit Factor', digits=(24, 12), readonly=True, copy=False)
    posted_product_code = fields.Char(string='Posted Product Code', readonly=True, copy=False)

    def _check_return_posting_fields(self, vals_list):
        if not self.env['ab_sales_return_header']._return_internal() and any(
                {'posted_unit', 'posted_unit_factor', 'posted_product_code'} & vals.keys() for vals in vals_list):
            raise AccessError(_('Posted sales stock returns cannot be changed.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_return_posting_fields(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._check_return_posting_fields([vals])
        return super().write(vals)


class StockReturn(models.Model):
    _inherit = 'ab_sales_return_header'

    # An existing inherited form can still refer to this while its parent
    # is validated during an upgrade. It no longer gates the stock ledger.
    sales_ledger_return = fields.Boolean(compute='_compute_sales_ledger_return')
    sales_stock_return = fields.Boolean(compute='_compute_sales_stock_return', store=True, index=True)
    posted_at = fields.Datetime(string='Posted At', readonly=True, copy=False)
    posted_refund_amount = fields.Float(string='Posted Refund Amount', digits=(20, 4), readonly=True, copy=False)

    @api.depends('store_id')
    def _compute_sales_ledger_return(self):
        for record in self:
            record.sales_ledger_return = bool(record.store_id)

    @api.depends('posted_at')
    def _compute_sales_stock_return(self):
        for record in self:
            record.sales_stock_return = bool(record.posted_at)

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
        protected = {'sync_state', 'sync_next_retry_at', 'posted_at', 'posted_refund_amount'}
        if not self._return_internal() and any(protected & vals.keys() for vals in vals_list):
            raise AccessError(_('Sales stock sync state cannot be changed manually.'))

    def action_load_lines(self):
        self._check_return_edit()

    def action_set_pending(self):
        self._check_return_edit()

    @api.model
    def _stock_return_has_promotion(self, sale):
        sale = sale.sudo().with_context(active_test=False)
        return bool(not getattr(sale, 'contract_id', False)
                    and getattr(sale, 'applied_program_ids', False)
                    and sale.posted_net_amount < sale.posted_gross_amount)

    @api.model
    def _stock_return_refund(self, sale, previous, returned_before, requested):
        totals = sale._posted_sale_totals()
        if getattr(sale.sudo(), 'contract_id', False):
            refund = self._contract_stock_return_refund(sale, returned_before, requested, totals['total_bill_net'])
        elif self._stock_return_has_promotion(sale):
            refund = self._promo_stock_return_refund(sale.sudo(), returned_before, requested)
        else:
            gross = 0.0
            for line in sale.line_ids.sudo().browse(list(requested)):
                facts = line.stock_evidence_json or {}
                factor = facts.get('factor') or line.uom_id.factor
                gross += facts.get('price', line.sell_price) * float(requested[line.id]) / factor
            refund = gross * totals['total_bill_net'] / totals['total_bill'] if totals['total_bill'] else 0
        prior_refunds = sum(record._posted_sync_amount() for record in previous)
        return max(0, min(round(refund, 4), round(totals['total_bill_net'] - prior_refunds, 4)))

    def _post_sales_stock_return(self, original, issued, previous):
        self.ensure_one()
        self._check_return_edit()
        store = self.store_id
        self.env['ab_sales_inventory']._require_employee_stock(store, 'return')
        selected = self.line_ids
        if (self.status != 'pending' or self.posted_at or not self.return_client_token or not selected
                or any(line.qty <= 0 for line in selected)):
            raise ValidationError(_('Select positive quantities on a draft stock return.'))
        eligible_sources = self._sales_return_batches_by_line(issued, original)
        revisions = self._return_batch_versions(original, issued)
        postings = []
        original_lines = {line.id: line for line in original.line_ids}
        original_facts = {str(line.id): line.stock_evidence_json for line in original.line_ids.sudo()}
        outstanding = dict(original.sudo().without_stock_json or {})
        returned_before = defaultdict(Decimal)
        requested = defaultdict(Decimal)
        for prior in previous:
            for row in prior._posted_return_lines():
                returned_before[row['original_line']] += Decimal(str(row['qty'])) * Decimal(str(row['factor']))
        for line in selected:
            sold = original_lines.get(line.sale_line_id)
            factor = line.uom_id.factor
            if (not sold or factor <= 0 or sold.product_id != line.product_id
                    or line.uom_id.category_id != sold.uom_id.category_id):
                raise ValidationError(_('Select the verified, unexpired batch returned for this sale line.'))
            key = str(sold.id)
            basis = original_facts.get(key, {}).get('factor') or sold.uom_id.factor
            needed = Decimal(str(line.qty)) * Decimal(str(factor))
            requested[sold.id] += needed
            sold_reference = Decimal(str(sold.qty)) * Decimal(str(basis))
            if returned_before[sold.id] + requested[sold.id] > sold_reference + Decimal('0.000001'):
                raise ValidationError(_('Return quantity exceeds max returnable quantity.'))
            short = outstanding.get(key, {})
            remaining = Decimal(str(short.get('qty', 0)))
            financial = min(needed, remaining) if not line.sales_return_source_id else Decimal(0)
            financial_only = financial > 0 and financial == needed
            needed -= financial
            if financial:
                after = remaining-financial
                if after > Decimal('0.000001'):
                    outstanding[key] = dict(short,qty=float(after))
                else:
                    outstanding.pop(key,None)
            sources = eligible_sources.get(sold.id,self.env['ab_product_source'].sudo())
            if line.sales_return_source_id:
                sources = sources & line.sales_return_source_id.sudo()
            sources = sources.sorted(lambda source:source.res_id,reverse=True)
            for source in sources:
                if needed <= Decimal('0.000001'):
                    break
                movement=(sold.id,source.id)
                terms = source._stock_batch_revision(store, revisions.get(movement, 1))
                if not source._stock_revision_matches_sales_unit(terms, line.uom_id):
                    continue
                rate = Decimal(str(terms['reference_per_piece']))
                count=min(issued.get(movement,Decimal(0)),needed/rate)
                step = (STOCK_PIECE_STEP if not terms.get('sales_uom_id')
                        and self.env['ab_inventory']._fractional_quantity_reports_ready() else Decimal(1))
                count=count.quantize(step,rounding=ROUND_DOWN)
                if count <= 0:
                    continue
                issued[movement]-=count
                needed-=count*rate
                postings.append((line._name,line.id,source.id,count))
            if needed > Decimal('0.000001'):
                raise ValidationError(_('The return exceeds the available quantity from the original batch.'))
            frozen = self.sudo()._return_records().line_ids.browse(line.id)
            frozen.write({'posted_unit': line.uom_id.with_context(lang='en_US').name,
                          'posted_unit_factor': factor, 'posted_product_code': line.product_id.code,
                          'itm_nexist': financial_only})
        refund = self._stock_return_refund(original, previous, returned_before, requested)
        if postings:
            self.env['ab_inventory_process']._post_sales_movements(store, str(uuid4()), postings)
        if outstanding != (original.sudo().without_stock_json or {}):
            original.sudo()._write_submission_state({'without_stock_json': outstanding or False})
        self.sudo()._write_return_state({
            'sync_state': 'queued', 'sync_next_retry_at': False,
            'posted_at': fields.Datetime.now(), 'posted_refund_amount': refund,
        })
        self._schedule_record_delivery()
        store._schedule_record_inventory_delivery()

    @api.model
    def _posted_returns_for_sale(self, sale):
        return self.sudo().search(
            fields.Domain('origin_header_id', '=', sale.id)
            & fields.Domain('store_id', '=', sale.store_id.id)
            & fields.Domain('posted_at', '!=', False)
            & fields.Domain('status', 'in', ['pending', 'saved'])
        )

    @api.model
    def _sales_return_batch_evidence(self, original):
        store = original.store_id
        moves = self.env['ab_inventory'].sudo()
        issued = {(line, source.id): -Decimal(str(qty)) for line, source, qty in moves._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
            ('res_id', 'in', original.line_ids.ids),
        ], ['res_id', 'source_id'], ['qty:sum'])}
        previous = self._posted_returns_for_sale(original)
        return_line_by_id = {line.id: line.sale_line_id for line in previous.line_ids}
        for line, source, qty in moves._read_group([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_return_line'),
            ('res_id', 'in', list(return_line_by_id)),
        ], ['res_id', 'source_id'], ['qty:sum']):
            key = (return_line_by_id[line], source.id)
            issued[key] = issued.get(key, 0) - Decimal(str(qty))
        return issued, previous

    def _sales_return_batches_by_line(self, issued, original):
        sources = self.env['ab_product_source'].sudo()
        by_source = {source.id: source for source in sources.browse(
            {source_id for (_, source_id), qty in issued.items() if qty > 0},
        )}
        products = {line.id: line.product_id.id for line in original.line_ids}
        available = defaultdict(list)
        for (line_id, source_id), qty in sorted(issued.items()):
            source = by_source.get(source_id)
            if (qty > 0 and source and source.product_id.id == products.get(line_id) and source.res_id > 0
                    and source.sales_reference_per_piece > 0):
                available[line_id].append(source_id)
        return {line_id: sources.browse(ids) for line_id, ids in available.items()}

    @api.model
    def _return_batch_versions(self, sale, issued):
        """Read the version attached to the original stock debit, not today's batch."""
        sources = self.env['ab_inventory'].sudo().search([
            ('store_id', '=', sale.store_id.id), ('status', '=', 'saved'), ('model_ref', '=', 'ab_sales_line'),
            ('res_id', 'in', sale.line_ids.ids), ('source_id', 'in', list({source for _, source in issued})),
            ('qty', '<', 0),
        ])
        versions = {}
        for move in sources:
            key = (move.res_id, move.source_id.id)
            if key not in issued or issued[key] <= 0:
                continue
            version = move._sales_batch_revision()
            if versions.setdefault(key, version) != version:
                raise ValidationError(_('The original sale has mixed batch revisions. Review the stock return.'))
        return versions

    def _can_settle_return_stock(self):
        self.ensure_one()
        return self.status == 'pending' and bool(self.posted_at)

    def _sales_stock_refunded(self):
        """The cashier journal changes refund state, not inventory delivery."""
        self.ensure_one()
        self._lock_return()
        if not self._can_settle_return_stock():
            raise ValidationError(_('Only submitted pending native documents can be settled.'))
        self._write_return_state({'status': 'saved'})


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
