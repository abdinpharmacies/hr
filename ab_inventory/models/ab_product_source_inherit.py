from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AbProductSource(models.Model):
    _name = 'ab_product_source'
    _inherit = 'ab_product_source'

    available_qty = fields.Float(compute='_compute_invoice_data')
    total_qty = fields.Float(compute='_compute_invoice_data')
    is_pending = fields.Boolean(compute='_compute_is_pending', search='_search_is_pending')

    def _compute_is_pending(self):
        for rec in self:
            rec.is_pending = bool(self.env['ab_product_source_pending'].browse(rec.id))

    def _search_is_pending(self, operator, val):
        # Odoo 19 canonicalizes Boolean searches to membership domains.
        if operator in ('in', 'not in'):
            values = set(val)
            if not values or values == {False, True}:
                matches_all = bool(values) == (operator == 'in')
                return [(1, '=', 1)] if matches_all else [(0, '=', 1)]
            val = True in values
            operator = '=' if operator == 'in' else '!='
        if operator not in ['=', '!='] or not isinstance(val, bool):
            raise UserError(_('Operation not supported'))

        pending = self.env['ab_product_source_pending'].search([])

        if operator != '=':  # that means it is '!='
            val = not val
        return [('id', 'in' if val else 'not in', pending.ids)]

    @api.depends('product_id', 'uom_id')
    def _compute_invoice_data(self):
        for rec in self:
            inventory_pending = self.env['ab_inventory'].search(
                [('source_id', '=', rec.id), ('status', '=', 'pending_main')])

            inventory_all = self.env['ab_inventory'].search([('source_id', '=', rec.id), ])

            # get min(pending_qty , total_qty) qty
            available_qty_pending_s_unit = sum(inv.qty for inv in inventory_pending)
            available_qty_all_s_unit = sum(inv.qty for inv in inventory_all)
            available_qty_s_unit = min(available_qty_pending_s_unit, available_qty_all_s_unit)

            available_qty = rec._from_physical(available_qty_s_unit)

            # check if this line was returned before (to define actual rest of bonus)
            rec.available_qty = available_qty
            rec.total_qty = rec._from_physical(available_qty_all_s_unit)

    def write(self, vals):
        moves = self.env['ab_inventory'].sudo()
        if {'uom_id', 'product_id'} & vals.keys():
            changing = self.filtered(lambda source:
                vals.get('uom_id', source.uom_id.id) != source.uom_id.id or
                vals.get('product_id', source.product_id.id) != source.product_id.id)
            if changing and moves.search_count([('source_id', 'in', changing.ids)], limit=1):
                raise ValidationError(_("The recorded batch conversion cannot be changed."))
        business_fields = {'qty', 'bonus', 'price', 'purchase_price', 'extra_discount_percentage',
                           'taxes_ids', 'exp_date', 'no_expiry', 'product_id', 'uom_id'}
        if business_fields.intersection(vals) and moves.search_count(
                [('source_id', 'in', self.ids), ('status', '!=', 'pending_main')], limit=1):
            raise ValidationError(_("A posted batch must be corrected through its source document."))
        result = super().write(vals)
        if {'qty', 'bonus'} & vals.keys():
            for source in self:
                postings = moves.search([('source_id', '=', source.id)], limit=2)
                if len(postings) == 1 and postings.model_ref in ('ab_purchase_line', 'ab_purchase_ob_line'):
                    quantity = source._to_physical(source.qty + source.bonus)
                    if quantity != postings.qty:
                        postings.write({'qty': quantity})
        return result
