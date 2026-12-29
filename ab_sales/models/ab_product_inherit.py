from odoo import fields, models, api
from odoo.tools.translate import _
from odoo.exceptions import AccessError, UserError


class ProductPriced(models.Model):
    _name = 'ab_product_priced'
    _description = 'ab_product_priced'

    product_id = fields.Many2one('ab_product', index=True)
    product_code = fields.Char(index=True)
    is_priced = fields.Boolean(default=False, index=True)
    notes = fields.Char()
    active = fields.Boolean(default=True)


class ProductMetaData(models.Model):
    _name = 'ab_product_metadata'
    _description = 'ab_product_metadata'

    product_id = fields.Many2one('ab_product', required=True, index=True)
    product_code = fields.Char(index=True)
    is_priced = fields.Boolean(default=False, index=True)
    notes = fields.Char()
    active = fields.Boolean(default=True)

    _uniq_product_id = models.Constraint(
        "UNIQUE(product_id)",
        "Product metadata already exists for this product.",
    )

    @api.model
    def _normalize_product_code(self, code):
        return " ".join(str(code or "").strip().split())

    @api.model
    def _products_by_code(self, codes):
        normalized_codes = [self._normalize_product_code(code) for code in codes]
        normalized_codes = [code for code in normalized_codes if code]
        if not normalized_codes:
            return {}

        Product = self.env['ab_product'].sudo().with_context(active_test=False)
        products = Product.search([('code', 'in', list(set(normalized_codes)))])
        products_by_code = {}
        duplicate_codes = set()
        for product in products:
            code = self._normalize_product_code(product.code)
            if not code:
                continue
            if code in products_by_code:
                duplicate_codes.add(code)
            products_by_code[code] = product
        if duplicate_codes:
            raise UserError(
                _("Product code must be unique to import pricing flags. Duplicate code(s): %s")
                % ", ".join(sorted(duplicate_codes))
            )
        return products_by_code

    @api.model
    def _prepare_product_code_vals(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        products_by_code = self._products_by_code(
            vals.get('product_code')
            for vals in vals_list
            if 'product_code' in vals and vals.get('product_code')
        )

        product_ids = []
        for vals in vals_list:
            product_id = vals.get('product_id')
            if isinstance(product_id, (list, tuple)):
                product_id = product_id[0] if product_id else False
            try:
                product_id = int(product_id or 0)
            except Exception:
                product_id = 0
            if product_id:
                vals['product_id'] = product_id
                product_ids.append(product_id)
        products_by_id = {
            product.id: product
            for product in self.env['ab_product'].sudo().with_context(active_test=False).browse(product_ids).exists()
        } if product_ids else {}

        for vals in vals_list:
            has_code = 'product_code' in vals
            code = self._normalize_product_code(vals.get('product_code')) if has_code else ""
            if has_code:
                vals['product_code'] = code
                if code:
                    product = products_by_code.get(code)
                    if not product:
                        raise UserError(_("Product code '%s' was not found.") % code)
                    if vals.get('product_id') and vals['product_id'] != product.id:
                        raise UserError(_("Product code '%s' does not match the selected product.") % code)
                    vals['product_id'] = product.id
                elif not vals.get('product_id'):
                    vals['product_id'] = False

            if vals.get('product_id') and not vals.get('product_code'):
                product = products_by_id.get(vals['product_id'])
                if not product:
                    product = self.env['ab_product'].sudo().with_context(active_test=False).browse(
                        vals['product_id']).exists()
                vals['product_code'] = product.code if product else ""
            elif vals.get('product_id') is False:
                vals['product_code'] = ""
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(self._prepare_product_code_vals(vals_list))

    def write(self, vals):
        vals_list = [dict(vals) for _record in self]
        prepared_vals = self._prepare_product_code_vals(vals_list)
        first_vals = prepared_vals[0] if prepared_vals else {}
        if all(record_vals == first_vals for record_vals in prepared_vals):
            return super().write(first_vals)

        result = True
        for record, record_vals in zip(self, prepared_vals):
            result = super(ProductMetaData, record).write(record_vals) and result
        return result

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for rec in self:
            rec.product_code = rec.product_id.code or ""


class Product(models.Model):
    _name = 'ab_product'
    _inherit = ['abdin_et.extra_tools', 'ab_product']

    balance = fields.Float(compute='_compute_balance')
    has_balance = fields.Boolean(compute='_compute_has_balance', search='_search_has_balance')
    has_pos_balance = fields.Boolean(compute='_compute_has_pos_balance', search='_search_has_pos_balance')
    only_default_sales_uom = fields.Boolean(default=False)

    def _pos_line_message(self, message):
        self.ensure_one()
        product = f'{self.code} — {self.display_name}' if self.code else self.display_name
        return self.env._('%s: %s', product, message)

    def _pos_uses_batch_prices(self):
        self.ensure_one()
        return self.is_priced

    _pos_active_default_price_idx = models.Index("(default_price) WHERE active = TRUE")

    @api.model
    def _search_display_name(self, operator, value):
        if not self.env.context.get("ab_bill_wizard_product_search"):
            return super()._search_display_name(operator, value)

        product_query = " ".join(str(value or "").strip().split())
        if not product_query:
            return super()._search_display_name(operator, value)

        exact_code_products = self.search([("code", "=ilike", product_query)], limit=400)
        if exact_code_products:
            return [("id", "in", exact_code_products.ids)]

        query_like = "%" + product_query.replace("*", "%").replace(" ", "%") + "%"
        domain = fields.Domain("name", "=ilike", query_like)
        if "product_card_name" in self._fields:
            domain |= fields.Domain("product_card_name", "=ilike", query_like)
        return list(domain)

    def _context_pos_store_id(self):
        store_id = (
                self.env.context.get('pos_store_id')
                or self.env.context.get('store_id')
                or self.env.context.get('pos_id')
        )
        if isinstance(store_id, (list, tuple)):
            store_id = store_id and store_id[0]
        try:
            return int(store_id) if store_id else False
        except Exception:
            return False

    def _sales_display_balances(self, store_id=False, *, all_products=False):
        """Balances from saved Branch movements only; no legacy cache fallback."""
        store_id = store_id or self.env['ab_sales_header']._get_default_store_id()
        if not store_id or (not self and not all_products):
            return {}
        inventory = self.env['ab_sales_inventory']
        store = self.env['ab_store'].browse(store_id)
        try:
            return inventory._sales_local_sellable_balances(store, self, all_products=all_products)
        except AccessError:
            return {}

    def action_get_pos_products_exist(self, pos_id):
        return [('id', 'in', list(self._sales_display_balances(pos_id, all_products=True)))]

    def _compute_balance(self):
        balances = self._sales_display_balances(self._context_pos_store_id())
        for product in self:
            product.balance = balances.get(product.id, 0)

    def _compute_has_balance(self):
        for product in self:
            product.has_balance = product.balance > 0

    def _compute_has_pos_balance(self):
        store_id = self._context_pos_store_id()
        balances = self._sales_display_balances(store_id) if store_id else {}
        for product in self:
            product.has_pos_balance = product.id in balances

    def _search_has_balance(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Operation not supported'))
        present = value == (operator == '=')
        product_ids = list(self._sales_display_balances(self._context_pos_store_id(), all_products=True))
        return [('id', 'in' if present else 'not in', product_ids)]

    def _search_has_pos_balance(self, operator, value):
        return self._search_has_balance(operator, value)

    def btn_get_stores_balance(self):
        return self.ab_msg(title="Store Balances", message=self._get_all_stores_balance_html())

    def _get_all_stores_balance_html(self):
        self.check_access('read')
        api = self.env['ab_sales_pos_api']
        rows = {product.id: api.pos_store_totals(product.id) for product in self}
        return self.env['ir.qweb']._render('ab_sales.branch_store_totals', {'products': self, 'rows': rows})
