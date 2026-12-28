from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AbdinPurchaseDetails(models.Model):
    _inherits = {'ab_product_source': 'source_id'}
    _name = "ab_purchase_line"
    _description = "Abdin Purchase Details"
    _rec_name = "product_id"
    _inherit = ['ab_inventory_process']

    source_id = fields.Many2one(
        'ab_product_source', required=True, delegate=True, index=True, ondelete='cascade', bypass_search_access=True)

    header_id = fields.Many2one('ab_purchase_header', required=True, index=True, ondelete='cascade', bypass_search_access=True)
    price_discount = fields.Float(
        string="Price Discount (%)",
        compute="_compute_price_discount",
        inverse="_inverse_price_discount",
        store=False,
        help="Percentage deducted from Price to calculate Purchase Price.",
    )
    line_purchase_price = fields.Float(digits=(16, 3), compute="_compute_line_purchase_price",
                                       inverse="_inverse_line_purchase_price")
    line_price = fields.Float(digits=(16, 3), compute='_compute_line_price')
    line_cost = fields.Float(digits=(16, 3), compute='_compute_line_cost',
                             inverse='_inverse_line_cost')

    confirm = fields.Boolean(default=False, copy=False)
    notice_qty = fields.Char(compute='_compute_qty')
    line_taxes_value = fields.Float(digits=(10, 3), compute='_compute_line_taxes_value')
    net_qty = fields.Float(compute='_compute_qty')
    supplier_id = fields.Many2one(related='header_id.supplier_id')
    header_status = fields.Selection(related='header_id.status')

    # eplus fields
    eplus_serial = fields.Integer(string="External Reference", index=True, readonly=True, copy=False)
    eplus_serial_header = fields.Integer(related='header_id.eplus_serial', string='External Header Reference')

    last_update_date = fields.Datetime(index=True, readonly=True, copy=False)

    disc_tax_no_effect_value = fields.Float(default=0.0)
    _ab_purchase_line_eplus_serial_unique = models.Constraint('unique(eplus_serial)', 'The external reference must be unique.')

    purchase_unit_category_id = fields.Many2one(related='product_id.uom_category_id')

    @api.onchange('product_id')
    def _onchange_product(self):
        self.purchase_uom_id = self.uom_id = False
        self.price = self.purchase_price = 0.0
        self.taxes_ids = False
        try:
            self.product_id._check_purchase_allowed()
        except ValidationError as error:
            self.product_id = False
            return {'warning': {'title': _('Purchase Not Allowed'), 'message': str(error)}}
        self.purchase_uom_id = self.product_id.uom_pur_id or self.product_id.uom_id
        if self.purchase_uom_id:
            try:
                self.uom_id = self.product_id._purchase_stock_unit(self.purchase_uom_id)
            except ValidationError as error:
                self.purchase_uom_id = False
                return {'warning': {'title': _('Purchase Unit'), 'message': str(error)}}
            return self._on_change_product_id()
        if self.product_id:
            return {'warning': {'title': _('Purchase Unit'), 'message': _(
                "Select an active unit from the product unit category.")}}

    @api.onchange('purchase_uom_id')
    def _onchange_purchase_unit(self):
        if self.product_id and self.purchase_uom_id:
            stock = self.product_id._purchase_stock_unit(self.purchase_uom_id)
            if not self.uom_id or not isfinite(self.uom_id.factor) or self.uom_id.factor <= 0:
                self.uom_id = stock
                return self._on_change_product_id()
            if self.uom_id != stock:
                ratio = stock.factor / self.uom_id.factor
                self.price *= ratio
                self.purchase_price *= ratio
            self.uom_id = stock

    @api.depends('unit_taxes_value', 'bonus', 'qty')
    def _compute_line_taxes_value(self):
        for rec in self:
            rec.line_taxes_value = rec.unit_taxes_value * (rec.qty + rec.bonus)

    def name_get(self):
        res = []
        for rec in self:
            res.append((rec.id, f"[{rec.id}] - {rec.product_id.name}"))
        return res

    @api.depends('product_id')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    @api.depends('line_purchase_price', 'line_taxes_value', 'source_id.extra_discount_percentage')
    def _compute_line_cost(self):
        for rec in self:
            extra_discount_percentage = rec.source_id.extra_discount_percentage / 100

            net_purchase_price = rec.line_purchase_price * (1 - extra_discount_percentage)

            rec.line_cost = net_purchase_price + rec.line_taxes_value

    # @api.onchange("line_cost")
    def _inverse_line_cost(self):
        for rec in self:
            if rec.qty > 0:
                b = rec.bonus
                q = rec.qty
                d = rec.source_id.extra_discount_percentage
                t2 = sum(tax.percentage / 100 for tax in rec.taxes_ids if tax.apply_on_total)
                t1 = sum(tax.percentage / 100 for tax in rec.taxes_ids if not tax.apply_on_total)
                c = rec.line_cost
                p = c / (q + t1 * (b + q) + t2 * (b + q) + t1 * t2 * q * (b + q))
                net_purchase_price = p / (1 - d / 100)

                rec.purchase_price = net_purchase_price

    def _price_discount_percentage(self):
        self.ensure_one()
        if not self.price or not isfinite(self.price) or not isfinite(self.purchase_price):
            return 0.0
        return 100 * (self.price - self.purchase_price) / self.price

    @api.depends("price", "purchase_price")
    def _compute_price_discount(self):
        for line in self:
            line.price_discount = line._price_discount_percentage()

    @api.onchange("price_discount")
    def _inverse_price_discount(self):
        for line in self:
            discount = line.price_discount
            if discount == line._price_discount_percentage():
                # A price change can also trigger this onchange through the computed field.
                continue
            if not 0 <= discount <= 100:
                raise ValidationError(_("Price Discount must be between 0 and 100 percent."))
            if not isfinite(line.price) or line.price <= 0:
                raise ValidationError(_("Enter a positive Price before applying a Price Discount."))
            line.purchase_price = line.price * (1 - discount / 100)

    @api.depends("source_id.price", "source_id.qty")
    def _compute_line_price(self):
        for line in self:
            line.update({"line_price": line.source_id.qty * line.source_id.price})

    @api.depends("source_id.purchase_price", "source_id.qty")
    def _compute_line_purchase_price(self):
        for line in self:
            line.update({"line_purchase_price": line.source_id.purchase_price * line.source_id.qty})

    @api.onchange("line_purchase_price")
    def _inverse_line_purchase_price(self):
        for line in self:
            line.update({"purchase_price": line.line_purchase_price / line.source_id.qty})

    @api.depends("source_id.qty_large", "source_id.qty", "source_id.product_id")
    def _compute_qty(self):
        for rec in self:
            rec.notice_qty = 0.0  # f"{rounded_notice_qty} {notice_type}"
            rec.net_qty = 0.0  # purchase_qty + total_notice_qty

    def _price_ratio_to_purchase_unit(self, unit):
        self.ensure_one()
        if not all(isfinite(factor) and factor > 0 for factor in
                   (self.basis_box_factor, self.basis_unit_factor)):
            raise ValidationError(_(
                "Purchase line %(line)s for %(product)s has no valid recorded unit conversion.",
                line=self.id, product=self.product_id.display_name))
        box = self.source_id._batch_box_unit(self.product_id)
        return (unit.factor / box.factor) * (self.basis_box_factor / self.basis_unit_factor)

    def _last_priced_purchase(self):
        self.ensure_one()
        domain = fields.Domain('product_id', '=', self.product_id.id)
        # Filter before LIMIT. PostgreSQL also sorts NaN and +Infinity above
        # finite numbers, so a positive-factor check alone would admit them.
        for name in ('basis_box_factor', 'basis_unit_factor', 'price', 'purchase_price'):
            precision, scale = self._fields[name].get_digits(self.env)
            minimum = 10 ** -scale if name.startswith('basis_') else 0
            domain &= fields.Domain(name, '>=', minimum) & fields.Domain(name, '<', 10 ** (precision - scale))
        order = 'create_date desc, id desc'
        if self.supplier_id:
            match = self.search(domain & fields.Domain('supplier_id', '=', self.supplier_id.id), order=order, limit=1)
            if match:
                return match
        return self.search(domain, order=order, limit=1)

    @api.onchange("supplier_id")
    def _on_change_product_id(self):
        product = self.product_id
        if not product or not self.purchase_uom_id:
            return
        self.uom_id = product._purchase_stock_unit(self.purchase_uom_id)
        previous = self._last_priced_purchase()
        if previous:
            ratio = previous._price_ratio_to_purchase_unit(self.uom_id)
            self.price = previous.price * ratio
            self.purchase_price = previous.purchase_price * ratio
            self.taxes_ids = previous.taxes_ids or self.env.ref("ab_taxes.ab_tax_exempt")
            return

        self.taxes_ids = False
        self.price = self.purchase_price = 0.0
        card_unit = product.uom_id
        if card_unit in product.uom_ids and isfinite(card_unit.factor) and card_unit.factor > 0:
            ratio = self.uom_id.factor / card_unit.factor
            if isfinite(product.default_price) and product.default_price > 0:
                self.price = product.default_price * ratio
            if isfinite(product.default_cost) and product.default_cost > 0:
                self.purchase_price = product.default_cost * ratio
        if not self.price or not self.purchase_price:
            return {'warning': {'title': _('Purchase Unit'), 'message': _(
                "No usable purchase history was found for %(product)s. "
                "Enter any missing prices for the selected unit.", product=product.display_name)}}

    def _purchase_unit_values(self, values):
        source = self.env['ab_product_source'].browse(values.get('source_id')) if values.get('source_id') else self.source_id
        product = self.env['ab_product'].browse(values['product_id']) if 'product_id' in values else source.product_id
        if not product:
            raise ValidationError(_("Select a product before choosing a purchase unit."))
        if 'purchase_uom_id' in values and 'uom_id' in values and values['purchase_uom_id'] != values['uom_id']:
            raise ValidationError(_("The purchase unit and stock unit represent different quantities."))
        unit_id = values.get('purchase_uom_id', values.get('uom_id'))
        unit = self.env['ab_product_uom'].browse(unit_id) if unit_id else product.uom_pur_id or product.uom_id
        product._purchase_stock_unit(unit)
        return dict(values, purchase_uom_id=unit.id, uom_id=unit.id)

    def _check_new_line_products(self, vals_list):
        defaults = self.default_get([
            field for field in ('product_id', 'source_id', 'header_id')
            if any(field not in vals for vals in vals_list)
        ])
        sources = self.env['ab_product_source'].browse([
            source_id for vals in vals_list if (source_id := vals.get('source_id', defaults.get('source_id')))
        ])
        product_by_source = {source.id: source.product_id.id for source in sources}
        product_ids = set()
        for vals in vals_list:
            header_id = vals.get('header_id', defaults.get('header_id'))
            if (self.env.su and vals.get('eplus_serial') and header_id
                    and self.env['ab_purchase_header'].browse(header_id).eplus_serial):
                # Preserve the external invoice as originally recorded by EPlus.
                continue
            source_id = vals.get('source_id', defaults.get('source_id'))
            product_id = vals.get('product_id', product_by_source.get(source_id) or defaults.get('product_id'))
            if product_id:
                product_ids.add(product_id)
        self.env['ab_product'].browse(sorted(product_ids))._check_purchase_allowed()

    @api.model_create_multi
    def create(self, vals_list):
        self.browse().check_access('create')
        self._check_new_line_products(vals_list)
        default_header = self.env.context.get('default_header_id')
        ids = {v.get('header_id', default_header) for v in vals_list} - {False, None}
        self.env['ab_purchase_header'].browse(ids)._check_store_receipt_editable()
        prepared = []
        for vals in vals_list:
            source = self.env['ab_product_source'].browse(vals.get('source_id'))
            if source and not {'product_id', 'purchase_uom_id', 'uom_id'} & vals.keys():
                if (source.purchase_uom_id or self.sudo().search_count([('source_id', '=', source.id)], limit=1)
                        or self.env['ab_inventory'].sudo().search_count([('source_id', '=', source.id)], limit=1)):
                    # Preserve the recorded basis of an existing invoice or stock movement.
                    prepared.append(vals)
                    continue
                vals = dict(vals, uom_id=source.uom_id.id)
            prepared.append(self.browse()._purchase_unit_values(vals))
        return super().create(prepared)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_branch_receipt(self):
        self.header_id._check_store_receipt_editable()

    def write(self, vals):
        if {'product_id', 'source_id', 'header_id'}.intersection(vals):
            self.check_access('write')
            product_model = self.env['ab_product']
            if 'product_id' in vals:
                replacement = product_model.browse(vals['product_id'])
            else:
                replacement = self.env['ab_product_source'].browse(vals.get('source_id')).product_id
            products = product_model.browse([
                (replacement or line.product_id).id for line in self
                if (replacement and replacement != line.product_id)
                or (vals.get('header_id') and vals['header_id'] != line.header_id.id)
            ])
            products._check_purchase_allowed()
        headers = self.header_id
        if vals.get('header_id'):
            headers |= self.env['ab_purchase_header'].browse(vals['header_id'])
        headers._check_store_receipt_editable()
        for rec in self:
            # if "confirm" in vals:
            #     msg = f"{rec.env.user.name} Change Confirm"
            #     rec.header_id.message_post(body=msg)
            if rec.header_id.status == "saved":
                raise UserError(_("Cannot be saved because the invoice header is not saved."))
            if not rec.confirm and rec.header_id.status != "prepending" and not rec._submitted_edit_active():
                inventory = rec.env["ab_inventory"]
                inventory_line = inventory.search(
                    [('model_ref', '=', rec._name), ('res_id', '=', rec.id)]
                )
                store_id = rec.header_id.store_id.id
                if len(inventory_line) == 1:
                    qty_total = rec.source_id.qty + rec.source_id.bonus
                    rec.inventory_write(
                        rec, qty_total, store_id, inventory_line=inventory_line
                    )

        if {'purchase_uom_id', 'uom_id', 'product_id'} & vals.keys():
            for line in self:
                if line.header_id.status != 'prepending':
                    raise ValidationError(_("The unit of a submitted purchase cannot be changed."))
                unit_vals = line._purchase_unit_values(vals)
                if (unit_vals['uom_id'] != line.uom_id.id and
                        vals.get('product_id', line.product_id.id) == line.product_id.id):
                    new_unit = self.env['ab_product_uom'].browse(unit_vals['uom_id'])
                    ratio = line._price_ratio_to_purchase_unit(new_unit)
                    unit_vals.setdefault('price', line.price * ratio)
                    unit_vals.setdefault('purchase_price', line.purchase_price * ratio)
                # Delegated field inverses run one at a time. The stock unit and
                # invoice unit must pass source validation in the same write.
                line.check_access('write')
                source = self.env['ab_product_source'].browse(unit_vals.get('source_id') or line.source_id.id)
                source_vals = {key: value for key, value in unit_vals.items() if line._fields[key].inherited}
                source.write(source_vals)
                line_vals = {key: value for key, value in unit_vals.items() if key not in source_vals}
                super(AbdinPurchaseDetails, line).write(dict(line_vals, source_id=source.id))
            return True
        return super().write(vals)
