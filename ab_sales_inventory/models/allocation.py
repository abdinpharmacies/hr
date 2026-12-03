import math
from decimal import Decimal

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class SalesStockAllocation(models.Model):
    _name = 'ab_sales_stock_allocation'
    _description = 'Sales Stock Allocation'
    _order = 'id'

    operation_key = fields.Char(required=True, readonly=True, index=True)
    sale_line_id = fields.Many2one('ab_sales_line', required=True, readonly=True, ondelete='restrict', index=True)
    return_line_id = fields.Many2one('ab_sales_return_line', readonly=True, ondelete='restrict', index=True)
    shortage_id = fields.Many2one('ab_sales_stock_shortage', readonly=True, ondelete='restrict', index=True)
    resolution_note = fields.Char(readonly=True)
    resolved_by_id = fields.Many2one('res.users', readonly=True, ondelete='restrict')
    original_id = fields.Many2one('ab_sales_stock_allocation', readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    source_id = fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
    uom_id = fields.Many2one('ab_product_uom', required=True, readonly=True, ondelete='restrict')
    sale_uom_id = fields.Many2one('ab_product_uom', readonly=True, ondelete='restrict')
    sale_qty = fields.Float(readonly=True, digits=(18, 8))
    unit_factor = fields.Float(readonly=True, digits=(18, 8))
    qty = fields.Float(required=True, readonly=True, digits=(24, 8))
    qty_smallest = fields.Float(readonly=True, digits=(24, 8))
    unit_price = fields.Float(readonly=True, digits=(18, 6))
    source_unit_price = fields.Float(readonly=True, digits=(18, 6))
    unit_cost = fields.Float(readonly=True, digits=(18, 6))
    inventory_movement_id = fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')
    _operation_unique = models.Constraint('UNIQUE(operation_key)', 'Stock allocation operation keys must be unique.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Stock allocations are created only by sale approval.'))

    def write(self, vals):
        raise AccessError(_('Posted stock allocations cannot be changed.'))

    def unlink(self):
        raise AccessError(_('Posted stock allocations cannot be deleted.'))

    @api.model
    def _source_rows(self, store, product):
        self = self.with_context(ab_sales_branch_scope=True)
        self.env['ab_sales_backend']._check_store(store.id)
        product.ensure_one()
        product.check_access('read')
        balances = self.env['ab_inventory_process'].get_source_balances(store.id, product_id=product.id)
        sources = self.env['ab_product_source'].sudo().browse([sid for sid, qty in balances.items() if qty > 0])
        rows = []
        today = fields.Date.context_today(self)
        for source in sources:
            if source.product_id != product or (source.exp_date and source.exp_date < today):
                continue
            if source.uom_id.category_id != product.uom_category_id:
                raise ValidationError(_('The stock source has invalid unit or price values.'))
            factor = Decimal(str(source.uom_id.factor))
            if factor <= 0 or not all(math.isfinite(value) for value in (source.price, source.unit_cost)):
                raise ValidationError(_('The stock source has invalid unit or price values.'))
            rows.append({
                'source_id': source.id,
                'source_identity': source.source_identity,
                'qty': balances[source.id],
                'price': source.price / float(factor),
                'cost': source.unit_cost / float(factor),
                'expiry': source.exp_date,
            })
        return rows

    @api.model
    def _build_sale_plan(self, sale):
        sale.ensure_one()
        available_by_source = {}
        rows_by_product = {}
        prices_by_product = {}
        plans = []
        for line in sale.line_ids.sorted('id'):
            service = bool(line.product_id.is_service)
            if service:
                plans.append({'line': line, 'service': True, 'qty': line.qty, 'factor': 1.0,
                              'allocations': [], 'shortage': 0})
                continue
            qty_smallest = line.product_id._to_stock_quantity(line.qty, line.uom_id)
            factor = line.product_id._stock_unit_factor(line.uom_id)
            if line.product_id.id not in rows_by_product:
                rows = sorted(self._source_rows(sale.store_id, line.product_id), key=lambda row: (
                    not bool(row['expiry']), row['expiry'], row['source_id']))
                base_factor = float(line.product_id._stock_unit_factor(line.product_id.uom_id))
                inventory = {'data': [{'price': row['price'] * base_factor, 'qty': row['qty'] / base_factor}
                                      for row in rows]}
                badges = self.env['ab_sales_pos_api']._available_prices_from_inventory(line.product_id, inventory)
                prices_by_product[line.product_id.id] = [badge['price'] for badge in badges]
                rows_by_product[line.product_id.id] = rows
                available_by_source.update({row['source_id']: round(row['qty'], 8) for row in rows})
            matching = rows_by_product[line.product_id.id]
            base_factor = line.product_id.uom_id.factor
            ratio = float(factor) / base_factor
            line._validate_sale_price([price * ratio for price in prices_by_product[line.product_id.id]])
            if line.product_id._pos_uses_batch_prices():
                matching = [row for row in matching
                            if line._matches_sale_price(round(row['price'] * base_factor, 8) * ratio)]
            remaining = qty_smallest
            allocations = []
            for row in matching:
                available = available_by_source.get(row['source_id'], 0)
                take = min(remaining, available)
                if take <= 0:
                    continue
                allocations.append(dict(row, take=take))
                available_by_source[row['source_id']] = round(available - take, 8)
                remaining = round(remaining - take, 8)
                if not remaining:
                    break
            plans.append({
                'line': line,
                'service': False,
                'qty': qty_smallest,
                'factor': float(factor),
                'allocations': allocations,
                'shortage': remaining,
            })
        return plans

    @api.model
    def _validate_shortage_reasons(self, plans):
        missing = []
        for plan in plans:
            line = plan['line']
            if not plan['shortage']:
                continue
            if not line.unavailable_reason or (
                    line.unavailable_reason == 'other'
                    and not (line.unavailable_reason_other or '').strip()):
                missing.append(line.product_id.display_name)
        if missing:
            raise ValidationError(_(
                "Products sold without matching stock require a reason. If reason is 'Other', details are required:\n%s"
            ) % '\n'.join('- %s' % name for name in missing))

    @api.model
    def _stock_unit_values(self, product):
        return {'uom_id': product._stock_reference_unit().id}

    @api.model
    def _stock_context_unit_id(self, product):
        values = self._stock_unit_values(product)
        return values.get('stock_uom_id') or values.get('uom_id')

    @api.model
    def _post_sale_plan(self, sale, plans):
        created = self.browse()
        Shortage = self.env['ab_sales_stock_shortage']
        for plan in plans:
            line = plan['line']
            if plan['service']:
                line._set_native_stock_snapshot(plan, [])
                continue
            line_allocations = self.browse()
            for row in plan['allocations']:
                key = 'sale:%s:source:%s' % (line.id, row['source_id'])
                allocation = self._issue_batch(line, row, plan['factor'], key)
                line_allocations |= allocation.with_env(self.env)
                created |= allocation.with_env(self.env)
            if plan['shortage']:
                Shortage._create_from_plan(sale, plan)
            line._set_native_stock_snapshot(plan, line_allocations._snapshot())
        return created

    def _issue_batch(self, line, row, factor, key, shortage=None, note=None, audit=None):
        values = {
            'operation_key': key,
            'sale_line_id': line.id,
            'store_id': line.header_id.store_id.id,
            'source_id': row['source_id'],
            **self._stock_unit_values(line.product_id),
            'sale_uom_id': line.uom_id.id,
            'sale_qty': row['take'] / factor,
            'unit_factor': factor,
            'qty': row['take'],
            'qty_smallest': row['take'],
            'unit_price': line.sell_price,
            'source_unit_price': row['price'],
            'unit_cost': row['cost'],
        }
        if shortage:
            values.update(shortage_id=shortage.id, resolved_by_id=self.env.uid, resolution_note=note, **(audit or {}))
        allocation = super(SalesStockAllocation, self.sudo()).create(values)
        movement = self.env['ab_inventory_process'].inventory_write(
            allocation, row['take'], line.header_id.store_id.id, sign=-1, status='saved')
        super(SalesStockAllocation, allocation).write({'inventory_movement_id': movement.id})
        return allocation

    def _snapshot(self):
        return [{
            'allocation_id': rec.id,
            'source_id': rec.source_id.id,
            'sale_uom_id': rec.sale_uom_id.id,
            'sale_qty': rec.sale_qty,
            'unit_factor': rec.unit_factor,
            'qty': rec.qty_smallest,
            'unit_price': rec.unit_price,
            'source_unit_price': rec.source_unit_price,
            'unit_cost': rec.unit_cost,
            'inventory_movement_id': rec.inventory_movement_id.id,
        } for rec in self]

    @api.model
    def _post_return(self, line, qty):
        self = self.with_context(ab_sales_branch_scope=True)
        line.ensure_one()
        line.check_access('read')
        header = line.header_id
        store = self.env['ab_sales_backend']._check_store(header.store_id.id, cashier=True)
        self.env['ab_sales_backend']._check_employee_session(store, 'allow_cashier_screen')
        original = line.native_origin_line_id
        if (header.status != 'pending' or original.header_id != header.native_origin_id
                or not original.header_id.native_posted or original.header_id.store_id != store):
            raise ValidationError(_('A stock return must reference its posted original bill.'))
        qty = original.product_id._validate_stock_quantity(qty)
        store._lock_stock_scope()
        existing = self.sudo().search(fields.Domain('return_line_id', '=', line.id))
        if existing:
            if round(sum(rec.qty_smallest or rec.qty for rec in existing), 8) != qty:
                raise ValidationError(_('The return already has different stock allocations.'))
            return
        allocations = self.sudo().search(fields.Domain([
            ('sale_line_id', '=', original.id), ('return_line_id', '=', False),
        ]))
        returned = self.sudo().search(fields.Domain('original_id', 'in', allocations.ids))
        totals = {}
        for returned_allocation in returned:
            totals[returned_allocation.original_id.id] = totals.get(returned_allocation.original_id.id, 0) + (
                returned_allocation.qty_smallest or returned_allocation.qty)
        if qty > round(sum((rec.qty_smallest or rec.qty) - totals.get(rec.id, 0) for rec in allocations), 8):
            raise ValidationError(_('The return exceeds the original stock allocations.'))
        remaining = qty
        for original_allocation in allocations:
            original_qty = original_allocation.qty_smallest or original_allocation.qty
            take = min(remaining, round(original_qty - totals.get(original_allocation.id, 0), 8))
            if take <= 0:
                continue
            allocation = super(SalesStockAllocation, self.sudo()).create({
                'operation_key': 'return:%s:allocation:%s' % (line.id, original_allocation.id),
                'sale_line_id': original.id,
                'return_line_id': line.id,
                'original_id': original_allocation.id,
                'store_id': store.id,
                'source_id': original_allocation.source_id.id,
                **self._stock_unit_values(original.product_id),
                'sale_uom_id': original_allocation.sale_uom_id.id or original.uom_id.id,
                'sale_qty': take / (original_allocation.unit_factor or original.native_unit_factor),
                'unit_factor': original_allocation.unit_factor or original.native_unit_factor,
                'qty': take,
                'qty_smallest': take,
                'unit_price': original_allocation.unit_price,
                'source_unit_price': original_allocation.source_unit_price,
                'unit_cost': original_allocation.unit_cost,
            })
            movement = self.env['ab_inventory_process'].inventory_write(
                allocation, take, store.id, sign=1, status='saved')
            super(SalesStockAllocation, allocation).write({'inventory_movement_id': movement.id})
            remaining = round(remaining - take, 8)
            if not remaining:
                break


class SalesStockShortage(models.Model):
    _name = 'ab_sales_stock_shortage'
    _description = 'Sold Without Stock'
    _order = 'id desc'

    sale_id = fields.Many2one('ab_sales_header', required=True, readonly=True, ondelete='restrict', index=True)
    sale_line_id = fields.Many2one('ab_sales_line', required=True, readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    employee_id = fields.Many2one('ab_hr_employee', readonly=True, ondelete='restrict', index=True)
    product_id = fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict', index=True)
    uom_id = fields.Many2one('ab_product_uom', required=True, readonly=True, ondelete='restrict')
    unit_factor = fields.Float(required=True, readonly=True, digits=(18, 8))
    sold_qty = fields.Float(required=True, readonly=True, digits=(18, 8))
    deducted_qty = fields.Float(required=True, readonly=True, digits=(18, 8))
    shortage_qty = fields.Float(required=True, readonly=True, digits=(18, 8))
    sold_qty_smallest = fields.Float(required=True, readonly=True, digits=(24, 8))
    deducted_qty_smallest = fields.Float(required=True, readonly=True, digits=(24, 8))
    shortage_qty_smallest = fields.Float(required=True, readonly=True, digits=(24, 8))
    unit_price = fields.Float(required=True, readonly=True, digits=(18, 6))
    reason = fields.Selection([
        ('not_transferred', 'Not transferred yet from main store'),
        ('wrong_price', 'Wrong price in system'),
        ('stocktaking_error', 'Stocktaking error'),
        ('not_entered', 'Not entered by data entry yet'),
        ('promised_customer', 'Already told customer we will deliver product'),
        ('other', 'Other (please explain)'),
    ], required=True, readonly=True)
    reason_details = fields.Char(readonly=True)
    resolved_stock_qty = fields.Float(string='Resolved in stock units', readonly=True, digits=(24, 8))
    outstanding_qty = fields.Float(string='Outstanding', compute='_compute_outstanding', digits=(18, 8))
    resolution_ids = fields.One2many('ab_sales_stock_allocation', 'shortage_id', string='Resolution history')

    @api.depends('shortage_qty_smallest', 'resolved_stock_qty', 'unit_factor', 'state')
    def _compute_outstanding(self):
        for rec in self:
            rec.outstanding_qty = ((rec.shortage_qty_smallest - rec.resolved_stock_qty) / rec.unit_factor
                                   if rec.unit_factor and rec.state != 'cancelled' else 0)

    def _check_resolution_access(self):
        self.ensure_one()
        self.check_access('read')
        if not (self.env.user.has_group('base.group_system') or self.env.user.has_group('ab_sales.group_ab_sales_manager')):
            raise AccessError(_('Only sales managers can resolve stock shortages.'))
        self.env['ab_inventory_process'].with_context(ab_sales_branch_scope=False)._check_store(self.store_id.id)
        self.env['ab_sales_backend']._check_store(self.store_id.id)
        if self.store_id.company_id not in self.env.companies:
            raise AccessError(_('The shortage belongs to another company.'))

    def action_review_shortage(self):
        self._check_resolution_access()
        wizard = self.env['ab_sales_shortage_review'].create({
            'shortage_id': self.id, 'reviewed_qty': self.resolved_stock_qty,
        })
        return {'type': 'ir.actions.act_window', 'name': _('Review shortage'),
                'res_model': wizard._name, 'view_mode': 'form', 'res_id': wizard.id, 'target': 'new'}

    def _apply_resolution(self, wizard):
        self._check_resolution_access()
        key = 'shortage:%s:review:%s' % (self.id, wizard.id)
        return self._post_reviewed_issue(wizard.source_id.id, wizard.quantity, wizard.note,
                                         wizard.reviewed_qty, key)

    def _post_reviewed_issue(self, source_id, quantity, note, reviewed_qty, key, audit=None):
        self.ensure_one()
        self.sale_id.lock_for_update(allow_referencing=True)
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        allocation = self.env['ab_sales_stock_allocation']
        existing = allocation.sudo().search([('operation_key', '=', key)], limit=1)
        if existing:
            return existing
        if (self.state != 'open' or self.sale_id.status not in ('pending', 'saved') or not self.sale_id.native_posted
                or self.resolved_stock_qty != reviewed_qty):
            raise ValidationError(_('The shortage changed. Reopen the review.'))
        if not (note or '').strip():
            raise ValidationError(_('Record how the physical batch was verified.'))
        self.store_id._lock_stock_scope()
        amount = Decimal(str(quantity)) * Decimal(str(self.unit_factor))
        qty = self.product_id._validate_stock_quantity(amount.normalize())
        remaining = round(self.shortage_qty_smallest - self.resolved_stock_qty, 8)
        row = next((r for r in allocation._source_rows(self.store_id, self.product_id)
                    if r['source_id'] == source_id), None)
        if not row or qty <= 0 or qty > remaining or qty > row['qty']:
            raise ValidationError(_('The quantity exceeds the outstanding shortage or available batch stock.'))
        with self.env.cr.savepoint():
            issue = allocation._issue_batch(self.sale_line_id, dict(row, take=qty), self.unit_factor, key, self, note.strip(), audit)
            super(SalesStockShortage, self.sudo()).write({
                'resolved_stock_qty': round(self.resolved_stock_qty + qty, 8),
                'state': 'resolved' if qty == remaining else 'open',
            })

        return issue

    state = fields.Selection([('open', 'Open'), ('resolved', 'Resolved'), ('cancelled', 'Cancelled')], required=True, readonly=True, default='open')
    _sale_line_unique = models.Constraint('UNIQUE(sale_line_id)', 'Each sale line can have only one stock shortage.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Stock shortages are created only by sale approval.'))

    def write(self, vals):
        raise AccessError(_('Stock shortages cannot be changed directly.'))

    def unlink(self):
        raise AccessError(_('Stock shortages cannot be deleted.'))

    @api.model
    def _create_from_plan(self, sale, plan):
        line = plan['line']
        deducted = plan['qty'] - plan['shortage']
        employee = sale.pos_hr_employee_id if 'pos_hr_employee_id' in sale._fields else sale.employee_id
        return super(SalesStockShortage, self.sudo()).create({
            'sale_id': sale.id,
            'sale_line_id': line.id,
            'store_id': sale.store_id.id,
            'employee_id': employee.id,
            'product_id': line.product_id.id,
            'uom_id': line.uom_id.id,
            'unit_factor': plan['factor'],
            'sold_qty': line.qty,
            'deducted_qty': deducted / plan['factor'],
            'shortage_qty': plan['shortage'] / plan['factor'],
            'sold_qty_smallest': plan['qty'],
            'deducted_qty_smallest': deducted,
            'shortage_qty_smallest': plan['shortage'],
            'unit_price': line.sell_price,
            'reason': line.unavailable_reason,
            'reason_details': (line.unavailable_reason_other or '').strip() or False,
        })

    def _cancel(self):
        open_records = self.filtered(lambda rec: rec.state != 'cancelled')
        if open_records:
            super(SalesStockShortage, open_records.sudo()).write({'state': 'cancelled'})


class SalesStockReversal(models.Model):
    _name = 'ab_sales_stock_reversal'
    _description = 'Sales Stock Reversal'
    _order = 'id'

    allocation_id = fields.Many2one('ab_sales_stock_allocation', required=True, readonly=True, ondelete='restrict', index=True)
    sale_id = fields.Many2one(related='allocation_id.sale_line_id.header_id', store=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    source_id = fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
    uom_id = fields.Many2one('ab_product_uom', required=True, readonly=True, ondelete='restrict')
    qty = fields.Float(required=True, readonly=True, digits=(24, 8))
    original_movement_id = fields.Many2one('ab_inventory', required=True, readonly=True, ondelete='restrict')
    inventory_movement_id = fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')
    reversed_by_id = fields.Many2one('res.users', required=True, readonly=True)
    reversed_at = fields.Datetime(required=True, readonly=True)
    _allocation_unique = models.Constraint('UNIQUE(allocation_id)', 'Each stock allocation can be reversed only once.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Stock reversals are created only by invoice cancellation.'))

    def write(self, vals):
        raise AccessError(_('Stock reversals cannot be changed.'))

    def unlink(self):
        raise AccessError(_('Stock reversals cannot be deleted.'))

    @api.model
    def _reverse_allocation(self, allocation):
        existing = self.sudo().search([('allocation_id', '=', allocation.id)], limit=1)
        if existing:
            return existing
        reversal = super(SalesStockReversal, self.sudo()).create({
            'allocation_id': allocation.id,
            'store_id': allocation.store_id.id,
            'source_id': allocation.source_id.id,
            'uom_id': allocation.uom_id.id,
            'qty': allocation.qty_smallest or allocation.qty,
            'original_movement_id': allocation.inventory_movement_id.id,
            'reversed_by_id': self.env.uid,
            'reversed_at': fields.Datetime.now(),
        })
        movement = self.env['ab_inventory_process'].inventory_write(
            reversal, reversal.qty, reversal.store_id.id, sign=1, status='saved')
        super(SalesStockReversal, reversal).write({'inventory_movement_id': movement.id})
        return reversal


class InventoryMovement(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[
        ('ab_sales_stock_allocation', 'Sales Stock Allocation'),
        ('ab_sales_stock_reversal', 'Sales Stock Reversal'),
    ], ondelete={
        'ab_sales_stock_allocation': 'set default',
        'ab_sales_stock_reversal': 'set default',
    })


class SalesShortageReview(models.TransientModel):
    _name = 'ab_sales_shortage_review'
    _description = 'Review shortage'

    shortage_id = fields.Many2one('ab_sales_stock_shortage', required=True, readonly=True)
    reviewed_qty = fields.Float(readonly=True, digits=(24, 8))
    store_id = fields.Many2one(related='shortage_id.store_id')
    product_id = fields.Many2one(related='shortage_id.product_id')
    uom_id = fields.Many2one(related='shortage_id.uom_id')
    unit_price = fields.Float(related='shortage_id.unit_price')
    reason = fields.Selection(related='shortage_id.reason')
    reason_details = fields.Char(related='shortage_id.reason_details')
    outstanding_qty = fields.Float(related='shortage_id.outstanding_qty')
    resolution_ids = fields.One2many(related='shortage_id.resolution_ids')
    candidate_ids = fields.Many2many('ab_product_source', compute='_compute_batch')
    source_id = fields.Many2one('ab_product_source', string='Verified batch')
    expiry = fields.Date(compute='_compute_batch')
    available = fields.Float(string='Available in sale unit', compute='_compute_batch', digits=(18, 8))
    batch_price = fields.Float(string='Batch price per sale unit', compute='_compute_batch', digits=(18, 6))
    batch_cost = fields.Float(string='Batch cost per sale unit', compute='_compute_batch', digits=(18, 6))
    quantity = fields.Float(string='Quantity to resolve', digits=(18, 8))
    note = fields.Char(string='Physical verification')

    @api.constrains('shortage_id')
    def _check_shortage(self):
        for wizard in self:
            wizard.shortage_id._check_resolution_access()

    def write(self, vals):
        if {'shortage_id', 'reviewed_qty'} & vals.keys():
            raise AccessError(_('Reopen the review to change its shortage.'))
        return super().write(vals)

    @api.depends('shortage_id', 'source_id')
    def _compute_batch(self):
        for wizard in self:
            shortage = wizard.shortage_id
            rows = {}
            if shortage and shortage.state == 'open':
                shortage._check_resolution_access()
                rows = {row['source_id']: row for row in self.env['ab_sales_stock_allocation']._source_rows(
                    shortage.store_id, shortage.product_id)}
            row = rows.get(wizard.source_id.id, {})
            factor = shortage.unit_factor or 1
            wizard.candidate_ids = self.env['ab_product_source'].browse(list(rows))
            wizard.available = row.get('qty', 0) / factor
            wizard.batch_price = row.get('price', 0) * factor
            wizard.batch_cost = row.get('cost', 0) * factor
            wizard.expiry = row.get('expiry')

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        self.shortage_id._apply_resolution(self)
        return {'type': 'ir.actions.act_window_close'}
