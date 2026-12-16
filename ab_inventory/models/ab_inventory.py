from decimal import Decimal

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


class AbdinInventory(models.Model):
    _name = 'ab_inventory'
    _description = 'ab_inventory'
    _order = 'source_id,qty DESC'

    header_id = fields.Integer(index=True)
    store_id = fields.Many2one('ab_store', required=True, index=True, readonly=True)
    source_id = fields.Many2one('ab_product_source', index=True, readonly=True, bypass_search_access=True)
    product_id = fields.Many2one(related='source_id.product_id')
    price = fields.Float(related='source_id.price')
    unit_cost = fields.Float(related='source_id.unit_cost')
    unit_taxes_value = fields.Float(related='source_id.unit_taxes_value')

    qty = fields.Float(digits=(16, 6), required=True, readonly=True)
    source_uom_id = fields.Many2one(related='source_id.uom_id', string='UOM')
    qty_in_source_unit = fields.Float(compute='_compute_qty_in_source_unit', string='Quantity')
    location = fields.Char()
    model_ref = fields.Selection(selection=[('ab_inventory', 'Inventory Line')],
                                 default="ab_inventory",
                                 required=True, index=True)

    res_id = fields.Integer(index=True, required=True, default=0, readonly=True)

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
            price_large_unit = self._get_price_large_unit(rec)
            exp_date = "No Exp-Date" if rec.source_id.exp_date == False else rec.source_id.exp_date
            res.append(
                (rec.id,
                 f'{exp_date}_ {price_large_unit} EGP',
                 )
            )
        return res

    @api.depends('product_id', 'source_id', 'source_id_balance')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    def _get_price_large_unit(self, rec):
        return rec.source_id.convert_price('large') if rec.source_id else 0.0

    @api.model_create_multi
    def create(self, vals_list):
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

    # def write(self, vals):
    #     store_id = vals.get('store_id')
    #     model_ref = vals.get('model_ref')
    #     res_id = vals.get('res_id')
    #     saved_record = self.search(
    #         [('store_id', '=', store_id), ('model_ref', '=', model_ref), ('res_id', '=', res_id),
    #          ('status', '=', 'saved')])
    #     if saved_record:
    #         raise ValidationError(
    #             _("A record with this store and references has been saved. You cannot edit the saved inventory record."))
    #     return super().write(vals)

    # def unlink(self):
    #     store_id = vals.get('store_id')
    #     model_ref = vals.get('model_ref')
    #     saved_record = self.search(
    #         [('store_id', '=', store_id), ('model_ref', '=', model_ref), ('status', '=', 'saved')])
    #     if saved_record:
    #         raise ValidationError(
    #             _("A record with this store and entry reference has been saved. You cannot delete the saved inventory record."))
    #     return super(AbdinInventory, self).unlink()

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
