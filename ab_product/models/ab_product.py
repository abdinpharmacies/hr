from collections import defaultdict
import re
from unicodedata import normalize

from odoo import api, fields, models, _


class AbdinProduct(models.Model):
    _inherits = {'ab_product_card': 'product_card_id'}
    _name = 'ab_product'
    _description = 'Abdin Product'

    product_card_id = fields.Many2one('ab_product_card', required=True, delegate=True, ondelete='restrict')
    product_card_name = fields.Char(related='product_card_id.name', readonly=False, string="Name")
    name = fields.Char(compute='_compute_product_name', store=True, readonly=True, string="Full Name")
    default_price = fields.Float(digits=(16, 2), default=0)
    default_cost = fields.Float(digits=(16, 2), default=0)
    tag_ids = fields.Many2many(comodel_name='ab_product_tag', relation='ab_product_product_tag', column1='product_id',
                               column2='tag_id')
    barcode_ids = fields.Many2many(comodel_name='ab_product_barcode', relation='ab_product_barcode_rel',
                                   column1='product_id', column2='barcode_id')
    unit_l_id = fields.Many2one('ab_product_uom', compute='_compute_unit_positions')
    unit_m_id = fields.Many2one('ab_product_uom', compute='_compute_unit_positions')
    unit_s_id = fields.Many2one('ab_product_uom', compute='_compute_unit_positions')
    uom_ids = fields.Many2many('ab_product_uom', compute='_compute_uom_ids')
    u_s_num = fields.Integer(default=1)
    u_s_name = fields.Char()
    uom_category_id = fields.Many2one('ab_product_uom_category', string='UoM Category')

    uom_id = fields.Many2one(
        'ab_product_uom',
        string='Default UoM In Sales',
        domain="[('category_id', '=', uom_category_id)]",
    )

    uom_pur_id = fields.Many2one(
        'ab_product_uom',
        string='Default UoM In Purchase',
        domain="[('category_id', '=', uom_category_id)]",
    )

    allow_sale = fields.Boolean(default=True)
    allow_purchase = fields.Boolean(default=True)
    active = fields.Boolean(default=True)
    code = fields.Char(index=True, copy=False)
    allow_sell_fraction = fields.Boolean(default=False)

    @api.depends('uom_category_id', 'uom_category_id.uom_ids.active')
    def _compute_uom_ids(self):
        for product in self:
            product.uom_ids = product.uom_category_id.uom_ids.filtered('active')

    @api.depends('uom_category_id', 'uom_category_id.uom_ids.factor', 'uom_category_id.uom_ids.active')
    def _compute_unit_positions(self):
        for product in self:
            units = product.uom_category_id.uom_ids.filtered('active').sorted('factor', reverse=True)
            product.unit_l_id = units[:1]
            product.unit_s_id = units[-1:] if units else False
            product.unit_m_id = units[1:2] if len(units) > 2 else False

    def btn_edit_product_main_data(self):
        self.ensure_one()
        return {
            'view_mode': 'form',
            'res_model': 'ab_product_card',
            'type': 'ir.actions.act_window',
            'target': 'new',
            'res_id': self.product_card_id.id,
            'views': [[False, 'form']]
        }

    @api.depends('product_card_id.name', 'tag_ids.name')
    def _compute_product_name(self):
        for rec in self:
            rec.name = f"{rec.product_card_id.name} {', '.join(tag.name for tag in rec.tag_ids.sorted('priority'))}"

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        args = args or []
        pattern = r"\*|  "
        new_name = re.sub(pattern, "%", name) + '%'
        domain = [('name', '=ilike', new_name)] + args
        if name:
            product_ids = self.search(
                ['|', ('barcode_ids', '=ilike', name), ('code', '=ilike', name)])
            if product_ids:
                domain = [('id', 'in', product_ids.ids)] + args
        return (self.with_user(name_get_uid) if name_get_uid else self).search(domain, limit=limit).ids

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Expose the existing search order through the Odoo 19 public API."""
        ids = self._name_search(name, args=domain, operator=operator, limit=limit)
        return [(record.id, record.display_name) for record in self.browse(ids)]

    @api.model
    def _search_display_name(self, operator, value):
        """Keep code/barcode/name matching in relational search domains too."""
        if operator in ('in', 'not in') and isinstance(value, (list, tuple)):
            domain = fields.Domain.OR(self._search_display_name('=', item) for item in value)
            return list(~domain if operator == 'not in' else domain)
        ids = self._name_search(value or '', operator=operator, limit=None)
        return [('id', 'in', ids)]

    def _update_unit_tag(self):
        for category in self.uom_category_id:
            products = self.filtered(lambda product: product.uom_category_id == category)
            tag_model = self.env['ab_product_tag']
            tag = tag_model.search([('name', '=ilike', category.name)], limit=1)
            if not tag:
                # Generate the unit tag without applying caller-provided defaults.
                tag = tag_model.sudo().with_context({}).create({'name': category.name, 'tag_type': 'unit'})
            if tag.tag_type == 'unit':
                for product in products:
                    old = product.tag_ids.filtered(lambda item: item.tag_type == 'unit') - tag
                    product.write({'tag_ids': [fields.Command.unlink(t.id) for t in old] + [fields.Command.link(tag.id)]})

    def copy_data(self, default=None):
        default = dict(default or {})
        if {"product_card_id", "product_card_name"}.intersection(default):
            return super().copy_data(default)
        # Share the original card when copying one of its products.
        vals_list = []
        for product in self:
            vals_list.extend(super(AbdinProduct, product).copy_data(
                dict(default, product_card_id=product.product_card_id.id)
            ))
        return vals_list

    def _assign_product_codes(self, vals_list, default_card_id):
        missing = [
            (index, vals.get("product_card_id", default_card_id))
            for index, vals in enumerate(vals_list)
            if not str(vals.get("code") or "").strip()
        ]
        if not missing:
            return vals_list

        self.browse().check_access("create")
        cards = self.env["ab_product_card"].browse([card_id for _, card_id in missing if card_id])
        prefixes = {}
        for card in cards:
            letters = re.sub(r"[^A-Z]", "", normalize("NFKD", card.name or "").upper())
            prefixes[card.id] = (letters[:3] or "PRD").ljust(3, "X")

        by_prefix = defaultdict(list)
        for index, card_id in missing:
            if card_id:
                by_prefix[prefixes[card_id]].append(index)
        if not by_prefix:
            return vals_list

        # Serialize allocation and first-time sequence setup under Odoo's transaction isolation.
        self.env.ref("ab_product.sequence_product_code_allocator").sudo().with_context({}).next_by_id()
        codes = self.sudo().with_context({}, active_test=False).search_fetch(
            fields.Domain.OR(fields.Domain("code", "=ilike", f"{prefix}%") for prefix in by_prefix),
            ["code"],
        )
        occupied = {code.upper() for code in codes.mapped("code")}
        occupied.update(str(vals["code"]).upper() for vals in vals_list if vals.get("code"))

        next_numbers = defaultdict(lambda: 1)
        for code in occupied:
            match = re.fullmatch(r"([A-Z]{3})([0-9]{1,9})", code)
            if match:
                prefix, serial = match.groups()
                next_numbers[prefix] = max(next_numbers[prefix], int(serial) + 1)

        sequence_model = self.env["ir.sequence"].sudo().with_context({})
        sequence_codes = {prefix: f"ab_product.product_code.{prefix}" for prefix in by_prefix}
        sequence_records = sequence_model.search(
            fields.Domain("company_id", "=", False) & fields.Domain("code", "in", list(sequence_codes.values()))
        )
        sequences = {sequence.code: sequence for sequence in sequence_records}
        prepared = list(vals_list)
        for prefix, indexes in by_prefix.items():
            sequence_code = sequence_codes[prefix]
            sequence = sequences.get(sequence_code) or sequence_model.create({
                "name": sequence_code,
                "code": sequence_code,
                "implementation": "no_gap",
                "prefix": prefix,
                "padding": 3,
                "number_next": next_numbers[prefix],
                "company_id": False,
            })
            for index in indexes:
                code = sequence.next_by_id()
                while code.upper() in occupied:
                    code = sequence.next_by_id()
                occupied.add(code.upper())
                prepared[index] = dict(prepared[index], code=code)
        return prepared

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['product_card_id', 'product_card_name'])
        cards_to_create = [
            (index, vals.get('product_card_name', defaults.get('product_card_name')))
            for index, vals in enumerate(vals_list)
            if not vals.get('product_card_id', defaults.get('product_card_id'))
            and vals.get('product_card_name', defaults.get('product_card_name'))
        ]
        if cards_to_create:
            self.check_access('create')
            # The delegate needs its name before Odoo applies the related field inverse.
            cards = self.env['ab_product_card'].create([{'name': name} for _, name in cards_to_create])
            vals_list = list(vals_list)
            for (index, _name), card in zip(cards_to_create, cards):
                vals_list[index] = dict(vals_list[index], product_card_id=card.id)
        vals_list = self._assign_product_codes(vals_list, defaults.get("product_card_id"))
        products = super().create(vals_list)
        products._update_unit_tag()
        return products

    def write(self, vals):
        changed = self.browse()
        if 'uom_category_id' in vals:
            changed = self.filtered(lambda product: product.uom_category_id.id != vals['uom_category_id'])
        result = super().write(vals)
        changed._update_unit_tag()
        return result

    @api.model
    def _ensure_uom_category_and_uoms(self, u_s_num, u_s_name):
        u_s_name = (u_s_name or '').strip()
        if not u_s_name or not u_s_num:
            return False, False, False

        category_name = f"{u_s_num} {u_s_name}"
        category_model = self.env['ab_product_uom_category'].sudo()
        uom_model = self.env['ab_product_uom'].sudo()

        category = category_model.search([('name', '=', category_name)], limit=1)
        if category:
            units = category.uom_ids.filtered('active')
            boxes = units.filtered(lambda unit: unit.name == 'BOX')
            reference = units.filtered(lambda unit: unit.uom_type == 'reference')
            if len(boxes) != 1 or len(reference) != 1:
                return False, False, False
            return category, reference, boxes

        factor = float(u_s_num)
        if factor <= 0:
            return False, False, False
        category = category_model.create({'name': category_name})
        box = uom_model.create({'name': 'BOX', 'category_id': category.id, 'factor': factor,
                                'uom_type': 'reference' if factor == 1 else 'bigger', 'rounding': 1})
        reference = box if factor == 1 else uom_model.create({
            'name': u_s_name, 'category_id': category.id, 'factor': 1,
            'uom_type': 'reference', 'rounding': 1})
        return category, reference, box

    @api.model
    def _get_uom_sync_products(self):
        return self.sudo().with_context(active_test=False).search([
            ('u_s_name', '!=', False),
            ('u_s_num', '>', 0),
            '|',
            ('uom_category_id', '=', False),
            ('uom_id', '=', False),
        ])

    @api.model
    def _cron_sync_uom_category(self):
        for product in self._get_uom_sync_products():
            u_s_name = (product.u_s_name or '').strip()
            if not u_s_name:
                continue
            if product.uom_category_id:
                boxes = product.uom_ids.filtered(lambda unit: unit.name == 'BOX')
                if not product.uom_id and len(boxes) == 1:
                    product.uom_id = boxes
                continue
            category, _reference, box = self._ensure_uom_category_and_uoms(product.u_s_num, u_s_name)
            if category:
                product.write({'uom_category_id': category.id, 'uom_id': box.id})
