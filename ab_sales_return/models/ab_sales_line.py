from collections import defaultdict

from odoo import api, fields, models
from odoo.tools.translate import _
import json

from odoo.exceptions import UserError, ValidationError
from odoo.tools import html_escape, float_round
from odoo.tools.safe_eval import safe_eval

from .ab_sales_header import PARAM_STR


class AbdinSalesLines(models.Model):
    _name = 'ab_sales_line'
    _inherit = ['abdin_et.extra_tools']
    _description = 'ab_sales_line'
    _rec_name = 'product_id'

    product_id = fields.Many2one('ab_product', required=True, index=True)
    product_code = fields.Char(related='product_id.code', string='Code')
    qty_str = fields.Char(
        string='Qty',
        required=True,
        default='1',
        help='Enter arithmetic expression, e.g. 1/3, 2.5*4, 10-3, 2*1.25',
    )

    # Computed, stored, readonly float
    qty = fields.Float(
        string='Quantity',
        digits=(18, 4),  # DB precision: 4 decimal places
        compute='_compute_qty',
        store=True,
        readonly=True,
    )

    header_id = fields.Many2one(
        'ab_sales_header', required=True, ondelete='cascade')
    inventory_json = fields.Text(store=True)
    # exp_date = fields.Date(related='source_id.exp_date')
    balance = fields.Float(compute='_compute_inventory_data', string='Total Balance', store=True, compute_sudo=True)
    price = fields.Float(compute='_compute_inventory_data', store=True, compute_sudo=True)
    available_prices = fields.Char(compute='_compute_inventory_data', store=True, compute_sudo=True)
    available_prices_html = fields.Html(compute='_compute_available_prices_html', string="Price:Balance")
    sell_price = fields.Float(compute='_compute_sell_price', store=True, readonly=False, default=0)
    target_sell_price = fields.Float()
    cost = fields.Float(compute='_compute_inventory_data', store=True, compute_sudo=True)
    net_amount = fields.Float(compute='_compute_net_amount')
    discount_amount = fields.Float()
    disc_percent = fields.Float(
        compute="_compute_discount_percentage", inverse='_compute_discount_amount')
    products_not_exist = fields.Boolean()
    header_status = fields.Selection(related='header_id.status')
    uom_id_domain = fields.Char(
        compute="_compute_uom_id_domain", readonly=True, store=False)

    inventory_table_html = fields.Html(
        string='Batches (Unique)',
        compute='_compute_inventory_table_html',
        sanitize=True,  # آمن ويعدّي عناصر الجدول
        store=False,
        readonly=True,
    )

    uom_id = fields.Many2one('ab_uom', string="UoM")
    price_subtotal = fields.Monetary(compute='_compute_amount', store=True)
    price_tax = fields.Monetary(compute='_compute_amount', store=True)
    currency_id = fields.Many2one(related='header_id.currency_id', store=True, readonly=True)
    unavailable_reason = fields.Selection([
        ('not_transferred', 'Not transferred yet from main store'),
        ('wrong_price', 'Wrong price in system'),
        ('stocktaking_error', 'Stocktaking error'),
        ('not_entered', 'Not entered by data entry yet'),
        ('promised_customer', 'Already told customer we will deliver product'),
        ('other', 'Other (please explain)'),
    ], string="Reason for selling without stock")

    unavailable_reason_other = fields.Char(
        string="Other reason (details)",
        help="Explain in more detail if you chose 'Other'.",
    )

    @api.depends('inventory_json', 'product_id', 'product_id.default_price')
    def _compute_available_prices_html(self):
        for rec in self:
            # لو مفيش برودكت أصلاً
            if not rec.product_id:
                rec.available_prices_html = ""
                continue

            # 1) اقرأ الـ JSON بأمان
            try:
                payload = json.loads(rec.inventory_json or "{}")
                rows = (payload.get("data") or []) if isinstance(payload, dict) else []
            except Exception:
                rows = []

            # 2) اجمع الكميات لكل سعر
            price_qty = defaultdict(float)
            for row in rows:
                price = row.get("price")
                qty = row.get("qty") or 0.0
                if price is None:
                    continue

                # ✨ تجاهُل الكميات الأقل من 0.01
                if float(qty) < 0.01:
                    continue

                price_qty[price] += float(qty)
            # 3) جهّز الـ default price
            default_price = rec.product_id.default_price or 0.0

            # لو فيه كمية للـ default price في الـ dict ناخدها ونشيلها من الباقي
            if default_price in price_qty:
                default_qty = price_qty.pop(default_price)
            else:
                default_qty = 0.0
            badges = []

            default_qty_txt = f"{default_qty:.3f}".rstrip('0').rstrip('.')

            default_price_txt = f"{default_price:.2f}".rstrip('0').rstrip('.')
            default_price_badge = 'badge-info' if default_qty else 'badge-danger'
            badges.append(
                f"<span class='badge {default_price_badge} text-light' "
                "style='margin-right:4px; padding:3px 8px; font-size:12px; font-weight:600;'>"
                f"{html_escape(default_price_txt)} : {html_escape(default_qty_txt)}"
                "</span>"
            )

            # 5) باقي الأسعار بألوان مختلفة من Bootstrap 4
            color_classes = [
                'text-success border border-success',
                'text-info border border-info',
                'text-warning border border-warning',
                'text-danger border border-danger',
                'text-dark border border-dark',
            ]

            # نرتب الأسعار تصاعديًّا
            other_prices = sorted(price_qty.keys())

            for idx, price in enumerate(other_prices):
                qty = price_qty[price]

                # تنسيق الكمية
                if isinstance(qty, (int, float)) and float(qty).is_integer():
                    qty_txt = f"{int(qty)}"
                else:
                    qty_txt = f"{qty:.3f}".rstrip('0').rstrip('.')

                price_txt = f"{price:.2f}".rstrip('0').rstrip('.')

                color_class = color_classes[idx % len(color_classes)]

                badges.append(
                    f"<span class='badge badge-light {color_class}' "
                    "style='margin-right:4px; padding:3px 8px; font-size:12px;'>"
                    f"{html_escape(price_txt)} : {html_escape(qty_txt)}"
                    "</span>"
                )

            if badges:
                html = "<div style='display:flex;flex-wrap:wrap;gap:4px;'>" + "".join(badges) + "</div>"
            else:
                html = ""

            rec.available_prices_html = html

    @api.depends('qty_str')
    def _compute_qty(self):
        for rec in self:
            s = (rec.qty_str or '').strip()
            if not s:
                rec.qty = 0.0
                continue
            try:
                # we assume here that validation passed (see constraints below)
                value = safe_eval(s, {'__builtins__': None}, {})
                rec.qty = float_round(float(value), precision_digits=4)
            except Exception as ex:
                rec.qty = 0.0

    # ---------------------------- Amounts ---------------------------- #
    @api.depends('sell_price', 'qty')
    def _compute_amount(self):
        for line in self:
            subtotal = (line.sell_price or 0.0) * (line.qty or 0.0)
            line.price_subtotal = subtotal

            # @todo: tax computations
            taxes = {'total_included': subtotal,
                     'total_excluded': subtotal,
                     'total_tax': 0.0}
            line.price_tax = taxes.get('total_tax', 0.0)

    # ---------------------------- Triggers ---------------------------- #
    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        # Revalidate header programs after any new line
        for r in recs:
            r.header_id._auto_apply_programs()
        return recs

    def write(self, vals):
        res = super().write(vals)
        for r in self:
            r.header_id._auto_apply_programs()
        return res

    def unlink(self):
        headers = self.mapped('header_id')
        res = super().unlink()
        for h in headers:
            h._auto_apply_programs()
        return res

    @api.depends('product_id', 'product_id.default_price')
    def _compute_sell_price(self):
        for rec in self:
            if not rec.header_id.status == 'saved':
                rec.sell_price = rec.product_id.default_price

    @api.depends('inventory_json')
    def _compute_inventory_table_html(self):
        for rec in self:
            # حمّل JSON بأمان
            items = []
            try:
                if rec.inventory_json:
                    data = json.loads(rec.inventory_json)
                    items = data['data']
            except Exception as ex:
                print(repr(ex))
                items = []

            item_d = defaultdict(float)
            for it in items:
                qty = it.get('qty')
                price = it.get('price')
                exp_date = it.get('exp_date')
                exp = exp_date and exp_date.split(' ')[0]

                item_d[(price, exp)] += qty

            unique_rows = [{
                'qty': qty,
                'price': price,
                'exp': exp,
            } for (price, exp), qty in item_d.items()]

            # ترتيب اختياري: الأحدث أولاً ثم الكمية
            unique_rows.sort(key=lambda row: (row['exp'] or '', row['qty'] or 0), reverse=True)

            # ابنِ الجدول
            if unique_rows:
                tr_html = []
                for r in unique_rows:
                    # هروب بسيط + تنسيق الأرقام
                    qty_txt = f"{int(r['qty'])}" if isinstance(r['qty'], (int, float)) and float(
                        r['qty']).is_integer() else f"{r['qty']}"
                    price_txt = f"{r['price']}"
                    exp_txt = r['exp'] or ''
                    tr_html.append(
                        "<tr>"
                        f"<td>{html_escape(price_txt)}</td>"
                        f"<td>{html_escape(exp_txt)}</td>"
                        f"<td>{html_escape(qty_txt)}</td>"
                        "</tr>"
                    )

                body = "".join(tr_html)
            else:
                body = "<tr><td colspan='3' style='text-align:center;color:#888'>No data</td></tr>"

            rec.inventory_table_html = (
                "<table class='o_list_view table table-sm' style='width:100%;'>"
                "<thead><tr>"
                "<th>Price</th><th>Exp. Date</th><th>Qty</th>"
                "</tr></thead>"
                f"<tbody>{body}</tbody>"
                "</table>"
            )

    def get_store_id(self, eplus_serial):
        return self.env['ab_store'].search([('eplus_serial', '=', eplus_serial)], limit=1).id

    def get_product_id(self, eplus_serial):
        return self.env['ab_product'].search([('eplus_serial', '=', eplus_serial)], limit=1).id

    @api.depends('product_id')
    def _compute_uom_id_domain(self):
        for rec in self:
            domain = rec._get_uom_id_domain()
            rec.uom_id_domain = json.dumps(domain)

    def _get_uom_id_domain(self):
        uom_list = [self.product_id.unit_l_id.id]
        if self.product_id.unit_m_id.unit_no > 1:
            uom_list.append(self.product_id.unit_m_id.id)
        if self.product_id.unit_s_id.unit_no > 1:
            uom_list.append(self.product_id.unit_s_id.id)

        return [('id', 'in', uom_list)]

    # @api.onchange('product_id')
    # def _fetch_eplus_inventory_data(self):
    #     if not self.header_id.store_id:
    #         return

    #     self._recompute_inventory_json()

    def _recompute_inventory_json(self, crx=None):
        store_eplus_serial = None
        if not self.header_id:
            return
        if not len(self.header_id) == 1:
            print(len(self.header_id))
            raise UserError(_("Can not get data for multiple headers"))
        if not crx:
            conn = self.header_id.get_connection()
            crx = conn.cursor()
            crx.execute("select top 1 sto_id, sto_name_ar from store where activated=1 ")
            eplus_store = crx.fetchall()
            if not eplus_store:
                raise UserError(_("No matching stores found for this sell store"))
            eplus_store = tuple(eplus_store[0])
            store_eplus_serial = eplus_store[0]
            store_eplus_name = eplus_store[1]
            odoo_eplus_serial = self.header_id.store_id.eplus_serial

            if store_eplus_serial != odoo_eplus_serial:
                raise UserError(_("Current sell store is not equal ePlus DB store!\n"
                                  "ePlus DB store is %s\n"
                                  "with serial %s") % (
                                    store_eplus_name,
                                    store_eplus_serial))
            crx = conn.cursor(as_dict=True)
        for line in self:
            if line.product_id:
                crx.execute(f"""
                            SELECT c_id source_id, 
                           ics.itm_id product_eplus_serial, 
                           ics.sto_id store_eplus_serial, 
                           ics.sell_price price, 
                           ics.itm_qty qty_in_small_unit , 
                           ics.itm_qty / ic.itm_unit1_unit3 qty , 
                           ics.pharm_price + sell_tax cost,
                           ics.itm_expiry_date exp_date
                           FROM item_class_store ics  
                           JOIN item_catalog ic on ic.itm_id = ics.itm_id
                           where ics.sto_id = {PARAM_STR} AND ics.itm_id = {PARAM_STR} AND ics.itm_qty > 0
                           """,
                            (store_eplus_serial, line.product_id.eplus_serial,))
                data = crx.fetchall()
                inventory_list = []

                for row in data:

                    qty_big = float(row['qty'])
                    # ✨ تجاهل صفوف المخزون اللي أقل من 0.01
                    if qty_big < 0.01:
                        continue

                    inventory_dict = {
                        'store_id': line.get_store_id(row['store_eplus_serial']),
                        'store_eplus_serial': int(row['store_eplus_serial']),
                        'product_id': line.get_product_id(row['product_eplus_serial']),
                        'product_eplus_serial': int(row['product_eplus_serial']),
                        'qty': qty_big,
                        'qty_in_small_unit': float(row['qty_in_small_unit']),
                        'price': float(row['price']),
                        'cost': float(row['cost']),
                        'source_id': int(row['source_id']),
                        'exp_date': str(row['exp_date']),
                    }
                    inventory_list.append(inventory_dict)

                line.inventory_json = json.dumps({"data": inventory_list})

    @api.depends('product_id', 'header_id.store_id')
    def _compute_inventory_data(self):
        for rec in self:
            balance = 0.0
            price = 0
            available_prices = ""
            cost = 0.0
            inv_json = ""
            if rec.product_id:
                inv_json = rec.inventory_json  # use rec.*, not self.*
                payload = json.loads(inv_json or "{}")

                rows = payload.get("data", []) or []
                json_prices = [str(row['price']) for row in rows]

                # Add default_price to json_prices
                json_prices.append(str(rec.product_id.default_price))

                available_prices = '  ,  '.join({price for price in json_prices})
                if rows:
                    price = rows[0]['price']
                    cost = rows[0]['cost']
                for d in rows:
                    balance += d['qty']

                # assign (rounded if you like)
            rec.inventory_json = inv_json
            rec.balance = round(balance, 3)
            rec.price = price
            rec.available_prices = available_prices
            rec.cost = cost

    @api.depends('sell_price', 'qty', 'disc_percent', 'discount_amount')
    def _compute_net_amount(self):
        for rec in self:
            rec.net_amount = rec.qty * rec.sell_price * (100 - rec.disc_percent) / 100

    @api.depends('sell_price', 'qty', 'disc_percent', 'discount_amount')
    def _compute_discount_amount(self):
        for rec in self:
            rec.discount_amount = rec.disc_percent / 100 * rec.sell_price

    @api.depends('sell_price', 'qty', 'disc_percent', 'discount_amount')
    def _compute_discount_percentage(self):
        for rec in self:
            rec.disc_percent = rec.sell_price and (rec.discount_amount / rec.sell_price) * 100 or 0.0

    # @api.onchange('qty_str')
    # def _onchange_qty_str(self):
    #     for rec in self:
    #         s = (rec.qty_str or '').strip()
    #         if not s:
    #             rec.qty = 0.0
    #             continue

    #         # 1) validate allowed characters
    #         allowed_chars = set('0123456789.+-*/ ')
    #         bad_chars = set(s) - allowed_chars
    #         if bad_chars:
    #             rec.qty_str = '1'
    #             return {
    #                 'warning': {
    #                     'title': _('Invalid input'),
    #                     'message': _(
    #                         "Only digits and operators + - * / . are allowed.\n"
    #                         "Invalid characters: %s"
    #                     ) % ''.join(sorted(bad_chars))
    #                 }
    #             }
    #         try:
    #             safe_eval(s, {'__builtins__': None}, {})
    #         except Exception:
    #             rec.qty_str = '1'
    #             return {
    #                 'warning': {
    #                     'title': _('Invalid expression'),
    #                     'message': _('Could not evaluate expression: %s') % s
    #                 }
    #             }

    @api.constrains('qty_str')
    def _check_qty_str(self):
        allowed_chars = set('0123456789.+-*/ ')

        for rec in self:
            s = (rec.qty_str or '').strip()
            if not s:
                continue  # empty = allowed, qty will be 0.0

            bad_chars = set(s) - allowed_chars
            if bad_chars:
                raise ValidationError(_(
                    "Only digits and operators + - * / . are allowed in Qty.\n"
                    "Invalid characters: %s"
                ) % ''.join(sorted(bad_chars)))

            try:
                value = safe_eval(s, {'__builtins__': None}, {})
            except Exception:
                raise ValidationError(
                    _("Could not evaluate expression: %s") % s
                )

            if not isinstance(value, (int, float)):
                raise ValidationError(
                    _("Qty expression must evaluate to a number.")
                )

    def btn_get_product_balance(self):
        html = self.product_id._get_all_stores_balance_html([self.product_id.eplus_serial])
        return self.ab_msg(title="Store Balances", message=html)
