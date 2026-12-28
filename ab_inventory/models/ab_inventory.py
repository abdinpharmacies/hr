from decimal import Decimal
from math import isclose, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


STOCK_PIECE_STEP = Decimal('0.000001')


def stock_piece_quantity(value):
    if type(value) not in (int, float, Decimal):
        raise ValueError('Invalid inventory quantity')
    qty = Decimal(str(value))
    if not qty.is_finite() or not -2**31 <= qty < 2**31 or qty != qty.quantize(STOCK_PIECE_STEP):
        raise ValueError('Invalid inventory quantity')
    return qty


def stock_piece_payload(value):
    """Maintain the whole-piece representation for peers with integer ledgers."""
    qty = Decimal(str(value))
    return int(qty) if qty == qty.to_integral_value() else float(qty)


_BRANCH_MOVEMENT_SYNC = object()


class AbdinInventory(models.Model):
    _name = 'ab_inventory'
    _description = 'ab_inventory'
    _order = 'id desc'

    header_id = fields.Integer(index=True)
    store_id = fields.Many2one('ab_store', required=True, index=True, readonly=True)
    source_id = fields.Many2one('ab_product_source', index=True, readonly=True, bypass_search_access=True)
    product_id = fields.Many2one(related='source_id.product_id', store=True)
    product_code = fields.Char(related='product_id.code', string='Product Code', store=False, readonly=True)
    batch_id = fields.Integer(related='source_id.id', string='Batch Number', store=False, readonly=True)
    price = fields.Float(related='source_id.price', store=True)
    unit_cost = fields.Float(related='source_id.unit_cost')
    unit_taxes_value = fields.Float(related='source_id.unit_taxes_value')

    qty = fields.Float(digits=(16, 6), required=True, readonly=True)
    source_uom_id = fields.Many2one(related='source_id.uom_id', string='UOM')
    qty_in_source_unit = fields.Float(compute='_compute_qty_in_source_unit', string='Quantity')
    sales_uom_id = fields.Many2one(
        related='product_id.uom_id', string='Sales Unit', store=False, readonly=True,
    )
    qty_in_sales_unit = fields.Float(
        string='Quantity (Sales Unit)', compute='_compute_qty_in_sales_unit',
        digits=(24, 8), store=False, readonly=True,
    )
    sales_qty_state = fields.Selection(
        [('available', 'Available'), ('unavailable', 'Unavailable')],
        string='Unit Conversion', compute='_compute_qty_in_sales_unit',
        store=False, readonly=True,
    )
    location = fields.Char()
    model_ref = fields.Selection(selection=[('ab_inventory', 'Inventory Line')],
                                 default="ab_inventory",
                                 required=True, index=True)

    res_id = fields.Integer(index=True, required=True, default=0, readonly=True)
    db_serial = fields.Integer(string='Branch Database Serial', readonly=True, copy=False)

    _branch_movement_unique = models.UniqueIndex(
        '(db_serial, res_id) WHERE db_serial > 0',
        'A movement with this Branch database serial and movement ID already exists.',
    )

    header_ref = fields.Char(index=True, required=True, readonly=True)

    serial = fields.Float(digits=(11, 0), readonly=True)

    status = fields.Selection(
        selection=[
            ('pending_main', 'Pending Main'),
            ('pending_store', 'Pending Store'),
            ('saved', 'Saved Store')],
        default='pending_main',
        required=True,
        index=True, readonly=True
    )
    source_id_balance = fields.Float(compute='_compute_source_id_balance')

    # UNIQUE(model_ref,res_id,store_id,status)
    _ab_inventory_model_ref_store_id_unique = models.Constraint('Check(1=1)', _('A record with this store and entry reference already exists.'))

    def _compute_qty_in_source_unit(self):
        for rec in self:
            rec.qty_in_source_unit = rec.source_id._from_physical(rec.qty) if rec.source_id else 0

    @api.depends(
        'qty', 'source_id', 'source_id.uom_id', 'source_id.uom_id.factor',
        'source_id.uom_id.category_id', 'source_id.basis_box_factor',
        'source_id.basis_unit_factor', 'source_id.basis_physical_per_box',
        'product_id', 'product_id.uom_id', 'product_id.uom_id.factor',
        'product_id.uom_id.category_id', 'product_id.uom_category_id',
        'product_id.uom_category_id.uom_ids.factor',
        'product_id.uom_category_id.uom_ids.active',
        'product_id.uom_category_id.uom_ids.name',
    )
    def _compute_qty_in_sales_unit(self):
        boxes = {}
        for movement in self:
            movement.qty_in_sales_unit = 0.0
            movement.sales_qty_state = 'unavailable'
            source = movement.source_id
            product = movement.product_id
            unit = product.uom_id
            if (not source or not product or not unit or unit not in product.uom_ids
                    or source.uom_id.category_id != product.uom_category_id):
                continue
            if product not in boxes:
                try:
                    boxes[product] = source._batch_box_unit(product)
                except ValidationError:
                    boxes[product] = False
            box = boxes[product]
            smallest = product.unit_s_id
            if not box or not smallest:
                continue
            factors = (
                source.basis_box_factor, source.basis_unit_factor,
                source.basis_physical_per_box, source.uom_id.factor,
                box.factor, smallest.factor, unit.factor,
            )
            if not isfinite(movement.qty) or not all(isfinite(value) and value > 0 for value in factors):
                continue
            if not isclose(box.factor / smallest.factor, source.basis_physical_per_box,
                           rel_tol=1e-9, abs_tol=1e-9):
                continue
            if not isclose(source.uom_id.factor / box.factor,
                           source.basis_unit_factor / source.basis_box_factor,
                           rel_tol=1e-9, abs_tol=1e-9):
                continue
            movement.qty_in_sales_unit = movement.qty * smallest.factor / unit.factor
            movement.sales_qty_state = 'available'

    @api.depends('source_id', 'product_id', 'store_id')
    def _compute_source_id_balance(self):
        for rec in self:
            if rec:
                inventory = self.search(
                    [('store_id', '=', rec.store_id.id), ('product_id', '=', rec.product_id.id),
                     ('source_id', '=', rec.source_id.id), ('status', '=', 'saved')])
                rec.source_id_balance = sum(inv.qty for inv in inventory)
            else:
                rec.source_id_balance = 0.0

    def name_get(self):
        res = []
        for rec in self:
            exp_date = "No Exp-Date" if rec.source_id.exp_date == False else rec.source_id.exp_date
            source = rec.source_id
            if source and (source.basis_unit_factor <= 0 or source.basis_box_factor <= 0):
                # Legacy batches without a recorded conversion have no reliable box price.
                label = f'{exp_date}_ {rec.header_ref or rec.id}'
            else:
                label = f'{exp_date}_ {self._get_price_large_unit(rec)} EGP'
            res.append((rec.id, label))
        return res

    @api.depends('product_id', 'source_id', 'source_id_balance')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    def _get_price_large_unit(self, rec):
        return rec.source_id.convert_price('large') if rec.source_id else 0.0

    @api.model
    def _mirror_branch_movements(self, db_serial, vals_list):
        """Store saved movements from an already authenticated and scoped caller."""
        if not self.env.su or type(db_serial) is not int or not 0 < db_serial < 2**31:
            raise ValidationError(_('Invalid Branch stock movement reference.'))
        by_id = {}
        required = {'res_id', 'model_ref', 'qty', 'store_id', 'source_id'}
        for vals in vals_list:
            if (not required <= vals.keys() or vals.keys() - required - {'header_id', 'header_ref'}
                    or any(type(vals[key]) is not int or not 0 < vals[key] < 2**31
                           for key in ('res_id', 'store_id', 'source_id'))
                    or vals['res_id'] in by_id):
                raise ValidationError(_('Invalid Branch stock movement reference.'))
            try:
                qty = stock_piece_quantity(vals['qty'])
            except ValueError:
                raise ValidationError(_('Invalid Branch stock movement reference.')) from None
            if not qty:
                raise ValidationError(_('Invalid Branch stock movement reference.'))
            by_id[vals['res_id']] = dict(vals, qty=qty)
        if not by_id:
            return self.browse()
        existing = self.search(fields.Domain('db_serial', '=', db_serial)
                               & fields.Domain('res_id', 'in', list(by_id)))
        for move in existing:
            vals = by_id[move.res_id]
            if (move.store_id.id, move.source_id.id, move.model_ref, stock_piece_quantity(move.qty)) != (
                    vals['store_id'], vals['source_id'], vals['model_ref'], vals['qty']):
                raise ValidationError(_('A Branch stock movement was received with different data.'))
        received_ids = set(existing.mapped('res_id'))
        pending = [dict(vals, db_serial=db_serial, status='saved',
                        header_ref=vals.get('header_ref') or f'branch-movement/{db_serial}/{move_id}')
                   for move_id, vals in by_id.items() if move_id not in received_ids]
        created = self.with_context(_branch_movement_sync=_BRANCH_MOVEMENT_SYNC).create(pending)
        local_ids = {move.res_id: move.id for move in existing | created}
        return self.browse([local_ids[move_id] for move_id in by_id])

    @api.model_create_multi
    def create(self, vals_list):
        default_serial = (self.default_get(['db_serial']).get('db_serial')
                          if any('db_serial' not in vals for vals in vals_list) else False)
        for vals in vals_list:
            serial = vals.get('db_serial', default_serial)
            if serial and (not self.env.su or self.env.context.get('_branch_movement_sync') is not _BRANCH_MOVEMENT_SYNC
                           or not vals.get('res_id') or vals.get('status') != 'saved'):
                raise ValidationError(_('Invalid Branch stock movement reference.'))
        records = self.browse()
        for values in vals_list:
            records |= self._create_one_ab_inventory_abdininventory(values)
        return records

    @api.model
    def _fractional_quantity_reports_ready(self):
        period = ('opening_qty', 'incoming_qty', 'outgoing_qty', 'closing_qty')
        return all(self.env[model]._fields[name].type == 'float' for model, names in (
            ('ab_inventory_balance_report_line', ('balance_qty',)),
            ('ab_inventory_period_report_line', period),
            ('ab_inventory_period_movement_line', period),
        ) for name in names)

    def _create_one_ab_inventory_abdininventory(self, vals):
        try:
            qty = stock_piece_quantity(vals.get('qty'))
            if qty != qty.to_integral_value() and not self._fractional_quantity_reports_ready():
                raise ValueError('Inventory reports require whole pieces')
        except ValueError:
            raise ValidationError(_("Invalid quantity Or Part of quantity.")) from None

        return super(AbdinInventory, self).create(vals)

    def write(self, vals):
        if 'db_serial' in vals or any(self.mapped('db_serial')):
            raise ValidationError(_('Mirrored Branch stock movements cannot be edited or deleted.'))
        return super().write(vals)

    def unlink(self):
        if any(self.mapped('db_serial')):
            raise ValidationError(_('Mirrored Branch stock movements cannot be edited or deleted.'))
        return super().unlink()

    def btn_saved_store(self):
        try:
            self.ensure_one()
            if self.status == 'pending_main':
                raise ValidationError(_("You Can Not Save 'Rejected Line'"))
            if self.status != 'saved':
                self.status = 'saved'
        except Exception as ex:
            raise UserError(_("Action For One Record Only"))

    def btn_pending_main(self):
        try:
            self.ensure_one()
            if self.status == 'saved':
                raise ValidationError(_("You Can not Modify 'Saved Line'"))
            if self.status == 'pending_store':
                self.status = 'pending_main'
        except Exception as ex:
            raise UserError(_("Action For One Record Only"))

    def btn_pending_store(self):
        try:
            self.ensure_one()
            if self.status == 'saved':
                raise ValidationError(_("You Can not Modify 'Saved Line'"))
            if self.status == 'pending_main':
                self.status = 'pending_store'
        except Exception as ex:
            raise UserError(_("Action For One Record Only"))
