from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AbInventoryHeader(models.Model):
    _name = 'ab_inventory_header'
    _description = 'ab_inventory_header'
    _inherit = 'ab_inventory_process'
    _rec_name = 'header_ref'

    header_id = fields.Integer(index=True, readonly=True)
    model_ref = fields.Char(readonly=True, index=True)
    res_id = fields.Integer(readonly=True, index=True)
    header_ref = fields.Char(index=True, readonly=True)
    store_id = fields.Many2one('ab_store', readonly=True, index=True)
    to_store_id = fields.Many2one('ab_store', readonly=True, ondelete='restrict', index=True)

    pending_main_count = fields.Integer(compute='_compute_pending')
    pending_store_count = fields.Integer(compute='_compute_pending')
    has_pending_main = fields.Boolean(compute='_compute_pending', search='_search_has_pending_main')
    has_pending_store = fields.Boolean(compute='_compute_pending', search='_search_has_pending_store')

    line_ids = fields.One2many('ab_inventory', 'header_id', string='Lines', readonly=True)

    def btn_open_header(self):
        if self.model_ref:
            return {
                "name": 'Source Header',
                "type": "ir.actions.act_window",
                "res_model": self.model_ref,
                "views": [[False, "form"]],
                "res_id": self.res_id,
                # "target": "main",
            }

    @api.depends('line_ids.status')
    def _compute_pending(self):
        inventory_mo = self.env['ab_inventory'].sudo()
        for rec in self:
            rec.pending_main_count = inventory_mo.search_count(
                [('header_id', '=', rec.id), ('status', '=', 'pending_main')])
            rec.has_pending_main = rec.pending_main_count > 0

            rec.pending_store_count = inventory_mo.search_count(
                [('header_id', '=', rec.id), ('status', '=', 'pending_store')])
            rec.has_pending_store = rec.pending_store_count > 0

    def _search_has_pending_main(self, operator, val):
        # Odoo 19 canonicalizes Boolean searches to membership domains.
        if operator in ('in', 'not in'):
            values = set(val)
            if not values or values == {False, True}:
                matches_all = bool(values) == (operator == 'in')
                return [(1, '=', 1)] if matches_all else [(0, '=', 1)]
            val = True in values
            operator = '=' if operator == 'in' else '!='
        inventory_mo = self.env['ab_inventory'].sudo()
        if operator not in ['=', '!='] or not isinstance(val, bool):
            raise UserError(_('Operation not supported'))

        ids = inventory_mo.search([('status', '=', 'pending_main')]).mapped('header_id')

        if operator != '=':  # that means it is '!='
            val = not val
        return [('id', 'in' if val else 'not in', ids)]

    def _search_has_pending_store(self, operator, val):
        # Odoo 19 canonicalizes Boolean searches to membership domains.
        if operator in ('in', 'not in'):
            values = set(val)
            if not values or values == {False, True}:
                matches_all = bool(values) == (operator == 'in')
                return [(1, '=', 1)] if matches_all else [(0, '=', 1)]
            val = True in values
            operator = '=' if operator == 'in' else '!='
        inventory_mo = self.env['ab_inventory'].sudo()
        if operator not in ['=', '!='] or not isinstance(val, bool):
            raise UserError(_('Operation not supported'))

        ids = inventory_mo.search([('status', '=', 'pending_store')]).mapped('header_id')

        if operator != '=':  # that means it is '!='
            val = not val
        return [('id', 'in' if val else 'not in', ids)]

    @api.model
    def _pending_store_movements(self, store, header_ids=None):
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'pending_store')
        if header_ids is not None:
            domain &= fields.Domain('header_id', 'in', header_ids)
        return self.env['ab_inventory'].search(domain, order='id')

    @api.model
    def _pending_store_inventory_rows(self, movements):
        """Project already scoped pending movements, including those without a header."""
        batches = movements.grouped(lambda move: (move.header_id or False, move.source_id))
        balances = {
            key: round(sum(batch.mapped('qty')), 6)
            for key, batch in batches.items()
        }
        # An integer header link can be absent even when there is a ledger reference.
        header_ids = {header_id for (header_id, _source), qty in balances.items() if header_id and qty > 0}
        headers = self.sudo().browse(sorted(header_ids)).exists()
        references = {header.id: header.header_ref for header in headers}
        rows = {}
        for (header_id, source), pieces in balances.items():
            if pieces <= 0:
                continue
            row = rows.setdefault(header_id, dict(header_id=header_id, reference=references.get(header_id), lines=[]))
            unit = source.uom_id
            quantity = None
            if unit and 'basis_box_factor' in source._fields:
                if min(source.basis_box_factor, source.basis_physical_per_box, source.basis_unit_factor) > 0:
                    quantity = round(source._from_physical(pieces), 8)
            elif unit and 'sales_reference_per_piece' in source._fields and unit.factor > 0:
                per_piece = source.sudo().sales_reference_per_piece
                if per_piece > 0:
                    quantity = round(pieces * per_piece / unit.factor, 8)
            row['lines'].append(dict(
                batch_id=source.id, product=source.product_id.display_name, product_code=source.product_id.code,
                expiry=fields.Date.to_string(source.exp_date) if source.exp_date else False,
                pieces=pieces, unit=unit.display_name if quantity is not None else False, quantity=quantity,
            ))
        for row in rows.values():
            row['lines'].sort(key=lambda line: line['batch_id'] or 0)
        return sorted(rows.values(), key=lambda row: (not row['header_id'], row['header_id']))

    @api.model
    def _pending_unit_prices(self, product, reference_price, currency):
        """Selling quotes in the product's largest and smallest units."""
        if not product or type(reference_price) not in (int, float) or not isfinite(reference_price) or reference_price < 0:
            return {}
        units = {'large': product.unit_l_id, 'small': product.unit_s_id}
        return {
            key: dict(unit=unit.display_name, amount=currency.round(reference_price * unit.factor))
            for key, unit in units.items()
            if unit and unit.category_id == product.uom_category_id and unit.factor > 0
        }
