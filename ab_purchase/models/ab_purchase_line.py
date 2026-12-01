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
    line_purchase_price = fields.Float(digits=(16, 3), compute="_compute_line_purchase_price",
                                       inverse="_inverse_line_purchase_price")
    line_price = fields.Float(digits=(16, 3), compute='_compute_line_price')
    line_cost = fields.Float(digits=(16, 3), compute='_compute_line_cost',
                             inverse='_inverse_line_cost')

    confirm = fields.Boolean(default=False)
    notice_qty = fields.Char(compute='_compute_qty')
    line_taxes_value = fields.Float(digits=(10, 3), compute='_compute_line_taxes_value')
    net_qty = fields.Float(compute='_compute_qty')
    supplier_id = fields.Many2one(related='header_id.supplier_id')
    header_status = fields.Selection(related='header_id.status')

    # eplus fields
    eplus_serial = fields.Integer(index=True, readonly=True)
    eplus_serial_header = fields.Integer(related='header_id.eplus_serial', string='ePlus Serial Header')

    last_update_date = fields.Datetime(index=True, readonly=True)

    disc_tax_no_effect_value = fields.Float(default=0.0)
    _ab_purchase_line_eplus_serial_unique = models.Constraint('unique(eplus_serial)', 'ePlus Serial CAN NOT BE DUPLICATED!')

    purchase_unit_category_id = fields.Many2one(related='product_id.uom_category_id')

    @api.onchange('product_id')
    def _onchange_product(self):
        self.purchase_uom_id = self.product_id.uom_pur_id or self.product_id.uom_id
        self.uom_id = False
        if self.purchase_uom_id:
            try:
                self.uom_id = self.product_id._purchase_stock_unit(self.purchase_uom_id)
            except ValidationError as error:
                self.purchase_uom_id = False
                self.price = self.purchase_price = 0.0
                return {'warning': {'title': _('Purchase Unit'), 'message': str(error)}}
            self._on_change_product_id()

    @api.onchange('purchase_uom_id')
    def _onchange_purchase_unit(self):
        if self.product_id and self.purchase_uom_id:
            stock = self.product_id._purchase_stock_unit(self.purchase_uom_id)
            if not self.uom_id:
                self.uom_id = stock
                self._on_change_product_id()
                return
            if self.uom_id.unit_no != stock.unit_no:
                ratio = self.uom_id.unit_no / stock.unit_no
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

    @api.onchange("supplier_id")
    def _on_change_product_id(self):
        if self.product_id and self.purchase_uom_id:
            self.uom_id = self.product_id._purchase_stock_unit(self.purchase_uom_id)
            domain = [
                ("product_id", "=", self.product_id.id),
                ("supplier_id", "=", self.supplier_id.id),
            ]
            product_last_purchase = self.search(domain, order="create_date desc", limit=1)
            if not product_last_purchase:
                domain = [("product_id", "=", self.product_id.id)]
                product_last_purchase = self.search(domain, order="create_date desc", limit=1)
            if product_last_purchase:
                ratio = product_last_purchase.uom_id.unit_no / self.uom_id.unit_no
                self.update(
                    {
                        "price": product_last_purchase.price * ratio,
                        "purchase_price": product_last_purchase.purchase_price * ratio,
                        "taxes_ids": (
                                product_last_purchase.taxes_ids
                                or self.env.ref("ab_taxes.ab_tax_exempt")
                        ),
                    }
                )

    def _purchase_unit_values(self, values):
        source = self.env['ab_product_source'].browse(values.get('source_id')) if values.get('source_id') else self.source_id
        product = self.env['ab_product'].browse(values['product_id']) if 'product_id' in values else source.product_id
        if not product:
            raise ValidationError(_("Select a product before choosing a purchase unit."))
        legacy = self.env['ab_uom'].browse(values.get('uom_id'))
        if 'purchase_uom_id' in values:
            unit = self.env['ab_product_uom'].browse(values['purchase_uom_id'])
        elif legacy:
            unit = product._purchase_unit_from_stock(legacy)
        else:
            unit = product.uom_pur_id or product.uom_id
        stock = product._purchase_stock_unit(unit)
        if legacy and (legacy not in product.uom_ids or legacy.unit_no != stock.unit_no):
            raise ValidationError(_("The purchase unit and stock unit represent different quantities."))
        return dict(values, purchase_uom_id=unit.id, uom_id=(legacy or stock).id)

    @api.model_create_multi
    def create(self, vals_list):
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
            if self.env.su and self.env.context.get('eplus_replication') and vals.get('eplus_serial') and vals.get('uom_id'):
                # Imported historical documents can precede product packaging setup.
                product = self.env['ab_product'].browse(vals.get('product_id'))
                if product and not product._purchase_unit_from_stock(self.env['ab_uom'].browse(vals['uom_id'])):
                    prepared.append(vals)
                    continue
            prepared.append(self.browse()._purchase_unit_values(vals))
        return super().create(prepared)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_branch_receipt(self):
        self.header_id._check_store_receipt_editable()

    def write(self, vals):
        headers = self.header_id
        if vals.get('header_id'):
            headers |= self.env['ab_purchase_header'].browse(vals['header_id'])
        headers._check_store_receipt_editable()
        for rec in self:
            # if "confirm" in vals:
            #     msg = f"{rec.env.user.name} Change Confirm"
            #     rec.header_id.message_post(body=msg)
            if rec.header_id.status == "saved":
                raise UserError("Cannot be saved because the invoice header is not saved.")
            if not rec.confirm and rec.header_id.status != "prepending":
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
                    ratio = line.uom_id.unit_no / self.env['ab_uom'].browse(unit_vals['uom_id']).unit_no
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
