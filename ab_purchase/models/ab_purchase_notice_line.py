from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare
import json


class PurchaseNoticeLine(models.Model):
    _name = 'ab_purchase_notice_line'
    _description = 'Abdin Purchase Notice Line'

    header_id = fields.Many2one(
        'ab_purchase_notice_header', required=True, ondelete='cascade', bypass_search_access=True)

    purchase_header_num = fields.Integer(compute='_compute_purchase_header_id')

    source_id = fields.Many2one('ab_product_source', store=True, )

    product_id = fields.Many2one(related='source_id.product_id')
    available_qty = fields.Float(compute='_compute_invoice_available_qty')
    qty = fields.Float(default=0, digits=(16, 2))
    bonus = fields.Integer(default=0)
    last_inventory_id = fields.Many2one('ab_inventory', compute='_compute_last_inventory_id')
    invoice_bonus = fields.Integer(related='source_id.bonus', string="Invoice Bonus")
    invoice_qty = fields.Float(related='source_id.qty', string="Invoice Qty")
    available_bonus = fields.Integer(compute='_compute_invoice_available_bonus')
    price = fields.Float(related='source_id.price')
    line_price = fields.Float(compute='_compute_line_calc')
    line_cost = fields.Float(compute='_compute_line_calc')
    line_taxes_value = fields.Float(compute='_compute_line_taxes_value')
    unit_cost = fields.Float(related='source_id.unit_cost')
    unit_taxes_value = fields.Float(related='source_id.unit_taxes_value')
    purchase_unit_name = fields.Char(related='source_id.purchase_unit_name')
    uom_id = fields.Many2one(related='source_id.uom_id')

    source_id_domain = fields.Char(compute='_compute_source_id_domain')

    # eplus fields
    eplus_serial = fields.Integer(string="External Reference", index=True, readonly=True)

    eplus_serial_g_return = fields.Integer(string="External Goods Return Reference", index=True, readonly=True)

    last_update_date = fields.Datetime(index=True, readonly=True)

    # header related
    supplier_id = fields.Many2one(related='header_id.supplier_id')
    costcenter_id = fields.Many2one(related='supplier_id.costcenter_id')
    je_header_id = fields.Many2one(related='header_id.je_header_id')
    doc_code = fields.Char(related='header_id.doc_code')
    eplus_g_header_serial = fields.Integer(string="External Goods Notice Header Reference", related='header_id.eplus_g_header_serial')
    eplus_serial_calc = fields.Integer(string="Calculated External Reference", related='header_id.eplus_serial_calc')
    je_line_ids = fields.One2many(related='header_id.line_ids')
    related_claim_id = fields.Many2one(related='header_id.related_claim_id')
    purchase_header_id = fields.Many2one(related='header_id.purchase_header_id')
    invoice_number = fields.Char(related='purchase_header_id.doc_code', string='Invoice Number')
    pur_eplus_serial = fields.Integer(
        related='purchase_header_id.eplus_serial',
        string='External Purchase Reference'
    )

    _eplus_serial_unique = models.Constraint('unique(eplus_serial)', 'The external notice reference must be unique.')
    _eplus_serial_g_return_unique = models.Constraint('unique(eplus_serial_g_return)', 'The external goods notice reference must be unique.')

    def _get_source_id_domain(self):
        pending = self.env['ab_product_source_pending'].search([])
        return [('id', 'in', pending.ids)]

    @api.depends('source_id')
    def _compute_purchase_header_id(self):
        purchase_line_mo = self.env['ab_purchase_line'].sudo()
        for rec in self:
            purchase_line = purchase_line_mo.search([('source_id', '=', rec.source_id.id)])
            if purchase_line:
                rec.purchase_header_num = purchase_line.header_id.id
            else:
                rec.purchase_header_num = 0

    @api.depends('header_id.purchase_header_id', 'header_id.line_ids.source_id')
    def _compute_source_id_domain(self):
        for rec in self:
            domain = (fields.Domain('product_id', '!=', False) & fields.Domain('uom_id', '!=', False)
                      & fields.Domain('basis_box_factor', '>', 0) & fields.Domain('basis_unit_factor', '>', 0)
                      & fields.Domain('basis_physical_per_box', '>', 0))
            purchase_lines = rec.header_id.purchase_header_id.mapped('line_ids')
            if purchase_lines:
                source_purchase_lines = [s._origin.id if getattr(s, '_origin', None) else s.id for s in
                                         purchase_lines.mapped('source_id')]

                domain &= fields.Domain('id', 'in', source_purchase_lines)

            entered_source_ids = rec.header_id.line_ids.mapped('source_id')
            entered_source_ids = [s._origin.id if getattr(s, '_origin', None) else s.id for s in entered_source_ids]
            domain &= fields.Domain('id', 'not in', entered_source_ids)
            rec.source_id_domain = json.dumps(list(domain))

    @api.depends('source_id')
    def _compute_last_inventory_id(self):
        for rec in self:
            store = rec.header_id.purchase_header_id.store_id
            if self.env['ab_purchase_header']._uses_store_ledger(store):
                rec.last_inventory_id = self.env['ab_inventory'].sudo().search([
                    ('source_id', '=', rec.source_id.id), ('store_id', '=', store.id), ('status', '=', 'saved'),
                    ('model_ref', '=', 'ab_purchase_line'), ('native_source_unit_id', '!=', False)], limit=1)
                continue
            last_inventory = self.env['ab_inventory'].search([
                ('source_id', '=', rec.source_id.id),
                ('status', '=', 'pending_main'),
            ],
                limit=1,
                order='id desc')

            rec.last_inventory_id = last_inventory.id

    @api.depends('source_id', 'source_id.qty', 'source_id.bonus', 'source_id.unit_taxes_value',
                 'source_id.unit_cost', 'source_id.price')
    def _compute_line_calc(self):
        for rec in self:
            rec.line_cost = rec.qty * rec.unit_cost + (rec.bonus * rec.unit_taxes_value)
            rec.line_price = rec.qty * rec.price + (rec.bonus * rec.unit_taxes_value)

    @api.depends('qty', 'bonus')
    def _compute_line_taxes_value(self):
        for rec in self:
            rec.line_taxes_value = (rec.bonus + rec.qty) * rec.unit_taxes_value

    def _notice_paid_alias_pieces(self, purchase_postings=None):
        self.ensure_one()
        source = self.source_id
        # Notices use two decimal places even when the supplier invoice has more.
        if (not source or not isfinite(self.qty) or not isfinite(source.qty) or not source.qty % 1
                or float_compare(self.qty, source.qty, precision_digits=2)):
            return None
        if purchase_postings is None:
            purchase_postings = source.sudo()._purchase_postings_by_source()
        move = purchase_postings.get(source.sudo())
        return source._posted_purchase_alias_paid_pieces(move.qty) if move and len(move) == 1 else None

    def _notice_billed_quantity(self, purchase_postings=None):
        self.ensure_one()
        return self.source_id.qty if self._notice_paid_alias_pieces(purchase_postings) is not None else self.qty

    def _notice_stock_quantity(self, purchase_postings=None):
        paid = self._notice_paid_alias_pieces(purchase_postings)
        if paid is not None:
            return paid + self.source_id._to_physical(self.bonus)
        return self.source_id._check_purchase_stock_quantity(self.qty + self.bonus)

    @api.depends('product_id', 'source_id', 'uom_id')
    def _compute_invoice_available_bonus(self):
        for rec in self:
            if rec.source_id.bonus == 0:
                rec.available_bonus = 0
            else:
                purchase_notice = self.search([
                    ('source_id', '=', rec.source_id.id),
                    ('header_id.status', '=', 'saved'),
                ])

                total_return_bonus = sum(purchase_notice.mapped('bonus'))

                rec.available_bonus = rec.invoice_bonus - total_return_bonus

    @api.depends('product_id', 'source_id', 'uom_id', 'available_bonus', 'header_id.purchase_header_id.store_id',
                 'source_id.basis_box_factor', 'source_id.basis_unit_factor',
                 'source_id.basis_physical_per_box')
    def _compute_invoice_available_qty(self):
        for rec in self:
            if not rec.source_id or not rec.source_id._has_purchase_stock_basis():
                rec.available_qty = 0.0
                continue
            store = rec.header_id.purchase_header_id.store_id
            if self.env['ab_purchase_header']._uses_store_ledger(store):
                moves = self.env['ab_inventory'].sudo().search([
                    ('store_id', '=', store.id), ('source_id', '=', rec.source_id.id),
                    ('status', '=', 'saved'), ('native_source_unit_id', '!=', False)])
                physical = sum(moves.mapped('qty'))
                rec.available_qty = max(0, rec.source_id._from_physical(physical)
                                        - rec.available_bonus) if rec.product_id and rec.uom_id else 0
                continue
            inventory_pending = self.env['ab_inventory'].search(
                [('source_id', '=', rec.source_id.id), ('status', '=', 'pending_main')])

            inventory_all = self.env['ab_inventory'].search([('source_id', '=', rec.source_id.id), ])

            # get min(pending , all) qty
            # EXAMPLE OF EQUATION AT END OF FILE
            available_qty_pending_s_unit = sum(inv.qty for inv in inventory_pending)
            available_qty_all_s_unit = sum(inv.qty for inv in inventory_all)
            available_qty_s_unit = min(available_qty_pending_s_unit, available_qty_all_s_unit)

            available_qty_with_bonus = rec.source_id._from_physical(available_qty_s_unit)

            # check if this line was returned before (to define actual rest of bonus)
            rec.available_qty = available_qty_with_bonus - rec.available_bonus

    # def unlink(self):
    #     for rec in self:
    #         if rec.header_id.status == 'saved':
    #             raise ValidationError(
    #                 "Can not delete, Notice is saved")
    #         if self.env['ab_inventory'].search_count([('model_ref', '=', rec._name), ('res_id', '=', rec.id)]):
    #             raise ValidationError(
    #                 "Can not delete, Item is returned before ")
    #     return super().unlink()

# source_id	qty	status
# 123	30	saved	        pur_line
# 123  -10	store_pending	pur_notice-
# 123	10	store_pending	pur_notice+
# 123  -10	saved	        sales
# 123  -20	saved	        transfer
# 123	10	main_pending	transfer
# 123	10	store_pending	transfer
