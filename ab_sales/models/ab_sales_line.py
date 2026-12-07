import math
from collections import defaultdict

from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import html_escape

from .ab_sales_header import PARAM_STR


class AbdinSalesLines(models.Model):
    _name = 'ab_sales_line'
    _inherit = ['ab_product_qty', 'abdin_et.extra_tools']
    _description = 'ab_sales_line'
    _rec_name = 'product_id'

    def _check_submission_edit(self, headers):
        if self.env["ab_sales_header"]._submission_internal():
            return
        headers._lock_for_push()
        headers._check_submission_editable()
        # Version the locked parent too: PostgreSQL repeatable-read submissions
        # must detect line edits committed after their earlier validation reads.
        if headers:
            headers._write_submission_state({"write_date": fields.Datetime.now()})

    @api.model_create_multi
    def create(self, vals_list):
        headers = self.env["ab_sales_header"].browse(list({
            int(vals["header_id"]) for vals in vals_list if vals.get("header_id")
        }))
        self._check_submission_edit(headers)
        return super().create(vals_list)

    def write(self, vals):
        headers = self.mapped("header_id")
        if vals.get("header_id"):
            headers |= self.env["ab_sales_header"].browse(int(vals["header_id"]))
        self._check_submission_edit(headers)
        return super().write(vals)

    def unlink(self):
        self._check_submission_edit(self.mapped("header_id"))
        return super().unlink()

    product_id = fields.Many2one('ab_product', required=True, index=True)
    product_code = fields.Char(related='product_id.code', string='Code')

    header_id = fields.Many2one(
        'ab_sales_header', required=True, ondelete='cascade', index=True
    )

    # Json field نظيف – مفيش legacy strings
    inventory_json = fields.Json(
        string="Inventory JSON",
        store=True,
        default=lambda self: {},
        help="Structured inventory data: {'data': [...]}",
    )

    customer_id = fields.Many2one(related='header_id.customer_id')
    customer_phone = fields.Char(related='header_id.customer_phone')
    customer_address = fields.Char(related='header_id.bill_customer_address')
    customer_name = fields.Char(related='header_id.bill_customer_name')
    invoice_number = fields.Integer(related='header_id.eplus_serial')
    employee_id = fields.Many2one(related='header_id.employee_id')

    balance = fields.Float(
        compute='_compute_inventory_data',
        string='Total Balance',
        store=True,
        compute_sudo=True,
    )
    price = fields.Float(
        compute='_compute_inventory_data',
        store=True,
        compute_sudo=True,
    )
    available_prices = fields.Char(
        compute='_compute_inventory_data', store=True, compute_sudo=True
    )
    available_prices_html = fields.Html(
        compute='_compute_available_prices_html',
        string="Price:Balance",
    )
    sell_price = fields.Float(
        compute='_compute_sell_price',
        store=True,
        readonly=False,
        default=0,
    )
    target_sell_price = fields.Float()
    cost = fields.Float(
        compute='_compute_inventory_data',
        store=True,
        compute_sudo=True,
    )
    net_amount = fields.Float(compute='_compute_net_amount')
    products_not_exist = fields.Boolean()
    header_status = fields.Selection(related='header_id.status')

    inventory_table_html = fields.Html(
        string='Batches (Unique)',
        compute='_compute_inventory_table_html',
        sanitize=True,
        store=False,
        readonly=True,
    )

    uom_id = fields.Many2one(
        'ab_product_uom',
        string="UoM",
        domain="[('category_id', '=', product_uom_category_id)]",
    )
    product_uom_category_id = fields.Many2one(
        related='product_id.uom_category_id',
        readonly=True,
        store=False,
    )
    price_subtotal = fields.Float(compute='_compute_amount', store=True)
    price_tax = fields.Float(compute='_compute_amount', store=True)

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

    active = fields.Boolean(default=True)

    def _price_badge_allowed_sell_prices(self):
        self.ensure_one()
        if not self.product_id:
            return []

        return [row["price"] for row in self._price_options_in_sale_unit()]

    def _price_options_in_sale_unit(self):
        self.ensure_one()
        badges = self.env["ab_sales_pos_api"]._available_prices_from_inventory(self.product_id, self.inventory_json)
        default_factor = self.product_id.uom_id.factor or 1.0
        ratio = (self.uom_id.factor or default_factor) / default_factor
        return [dict(row, price=row["price"] * ratio, qty=row["qty"] / ratio) for row in badges]

    def _matches_sale_price(self, price):
        # Compare in the selling unit. Rounding a reference-unit price to cents
        # can make two different box prices indistinguishable.
        return math.isclose(self.sell_price, price, rel_tol=1e-12)

    def _sell_price_matches_price_badges(self):
        return any(self._matches_sale_price(price) for price in self._price_badge_allowed_sell_prices())

    @api.constrains('sell_price', 'product_id', 'inventory_json', 'uom_id')
    def _check_sell_price_in_available_prices(self):
        for line in self:
            if not line.product_id:
                continue
            line._validate_sale_price(line._price_badge_allowed_sell_prices())

    def _validate_sale_price(self, prices):
        self.ensure_one()
        if not any(self._matches_sale_price(price) for price in prices):
            raise ValidationError(
                _("Sell price %(price).2f for product %(product)s must be one of the available prices: %(prices)s.")
                % {
                    "price": self.sell_price,
                    "product": self.product_id.display_name,
                    "prices": ", ".join(f"{price:g}" for price in prices) or _("none"),
                }
            )

    # ------------------------------------------------------------------ #
    # HTML of available prices
    # ------------------------------------------------------------------ #
    @api.depends('inventory_json', 'product_id.default_price', 'product_id.is_priced',
                 'product_id.uom_id.factor', 'uom_id.factor')
    def _compute_available_prices_html(self):
        for line in self:
            badges = []
            for row in line._price_options_in_sale_unit() if line.product_id else []:
                color = 'text-bg-info' if row['qty'] else 'text-bg-danger'
                price = f"{row['price']:.2f}"
                qty = f"{row['qty']:.8f}".rstrip('0').rstrip('.')
                badges.append(f"<span class='badge {color} px-2 py-1'>{price} : {qty}</span>")
            line.available_prices_html = ("<div class='d-flex flex-wrap gap-1'>" + "".join(badges) + "</div>"
                                          if badges else "")

    # ---------------------------- Amounts ---------------------------- #
    @api.depends('sell_price', 'qty')
    def _compute_amount(self):
        for line in self:
            subtotal = (line.sell_price or 0.0) * (line.qty or 0.0)
            line.price_subtotal = subtotal
            taxes = {
                'total_included': subtotal,
                'total_excluded': subtotal,
                'total_tax': 0.0,
            }
            line.price_tax = taxes.get('total_tax', 0.0)

    @api.depends('product_id', 'product_id.default_price')
    def _compute_sell_price(self):
        for rec in self:
            if rec.header_id.status not in ('saved', 'pending', 'unknown'):
                rec.sell_price = rec.product_id.default_price

    # ------------------- Inventory table HTML ------------------------ #
    @api.depends('inventory_json')
    def _compute_inventory_table_html(self):
        for rec in self:
            payload = rec.inventory_json or {}
            if not isinstance(payload, dict):
                payload = {}
            items = payload.get('data') or []

            item_d = defaultdict(float)
            for it in items:
                qty = it.get('qty') or 0.0
                price = it.get('price')
                exp_date = it.get('exp_date')
                exp = exp_date and str(exp_date).split(' ')[0]
                item_d[(price, exp)] += qty

            unique_rows = [{
                'qty': qty,
                'price': price,
                'exp': exp,
            } for (price, exp), qty in item_d.items()]

            unique_rows.sort(
                key=lambda row: (row['exp'] or '', row['qty'] or 0),
                reverse=True,
            )

            if unique_rows:
                tr_html = []
                for r in unique_rows:
                    if isinstance(r['qty'], (int, float)) and float(r['qty']).is_integer():
                        qty_txt = f"{int(r['qty'])}"
                    else:
                        qty_txt = f"{r['qty']}"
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
                body = (
                    "<tr><td colspan='3' "
                    "style='text-align:center;color:#888'>No data</td></tr>"
                )

            rec.inventory_table_html = (
                "<table class='o_list_view table table-sm' style='width:100%;'>"
                "<thead><tr>"
                "<th>Price</th><th>Exp. Date</th><th>Qty</th>"
                "</tr></thead>"
                f"<tbody>{body}</tbody>"
                "</table>"
            )

    # ----------------------- E-Plus helpers -------------------------- #
    def get_store_id(self, eplus_serial):
        return self.env['ab_store'].search(
            [('eplus_serial', '=', eplus_serial)], limit=1
        ).id

    def get_product_id(self, eplus_serial):
        return self.env['ab_product'].search(
            [('eplus_serial', '=', eplus_serial)], limit=1
        ).id

    # ---------------------- Inventory recompute ---------------------- #
    def _recompute_inventory_json(self, crx=None):
        store_eplus_serial = self.header_id.store_id.eplus_serial
        if not self.header_id:
            return
        if len(self.header_id) != 1:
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
                raise UserError(_(
                    "The selected store does not match the external database store.\n"
                    "External database store: %s\n"
                    "with serial %s"
                ) % (store_eplus_name, store_eplus_serial))
            crx = conn.cursor(as_dict=True)

        for line in self:
            if line.product_id:
                self._update_default_price(crx, line.product_id, self.header_id.store_id)
                crx.execute(
                    f"""
                        SELECT c_id source_id,
                               ics.itm_id product_eplus_serial,
                               ics.sto_id store_eplus_serial,
                               ics.sell_price price,
                               ics.itm_qty qty_in_small_unit,
                               ics.itm_qty / ic.itm_unit1_unit3 qty,
                               ics.pharm_price + sell_tax cost,
                               ics.itm_expiry_date exp_date
                        FROM item_class_store ics
                        JOIN item_catalog ic on ic.itm_id = ics.itm_id
                        where ics.sto_id = {PARAM_STR}
                          AND ics.itm_id = {PARAM_STR}
                          AND ics.itm_qty > 0
                    """,
                    (store_eplus_serial, line.product_id.eplus_serial,)
                )
                data = crx.fetchall()
                inventory_list = []

                for row in data:
                    qty_big = float(row['qty'])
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

                line.inventory_json = {"data": inventory_list}

    def _update_default_price(self, crx, product_id, store_id=None):
        prod_eplus_serial = product_id.eplus_serial
        store = store_id
        if isinstance(store_id, models.BaseModel):
            store = store_id.exists()
        elif store_id:
            store = self.env["ab_store"].browse(int(store_id)).exists()
        store_id = store.id if store else False

        crx.execute(
            f"""
                SELECT itm_def_sell_price
                FROM item_catalog
                WHERE itm_id = {PARAM_STR}
            """,
            (prod_eplus_serial,)
        )
        data = crx.fetchone()
        if not data or not store_id:
            return
        if isinstance(data, dict):
            itm_def_sell_price = data.get("itm_def_sell_price")
        else:
            itm_def_sell_price = data[0]
        try:
            itm_def_sell_price = float(itm_def_sell_price or 0.0)
        except Exception:
            itm_def_sell_price = 0.0

        Inventory = self.env["ab_sales_inventory"].sudo()
        inv_line = Inventory.search([
            ("store_id", "=", store_id),
            ("product_eplus_serial", "=", int(prod_eplus_serial or 0)),
        ], limit=1)
        curr_default_price = float(inv_line.default_price or 0.0) if inv_line else 0.0
        if not math.isclose(itm_def_sell_price, curr_default_price, abs_tol=0.01):
            if inv_line:
                inv_line.write({"default_price": itm_def_sell_price})
            else:
                Inventory.create({
                    "store_id": store_id,
                    "product_eplus_serial": int(prod_eplus_serial or 0),
                    "balance": 0.0,
                    "default_price": itm_def_sell_price,
                })

    # ---------------------- Inventory data compute ------------------- #
    @api.depends('product_id', 'header_id.store_id', 'inventory_json')
    def _compute_inventory_data(self):
        for rec in self:
            balance = 0.0
            price = 0.0
            available_prices = ""
            cost = 0.0

            if rec.product_id:
                payload = rec.inventory_json or {}
                if not isinstance(payload, dict):
                    payload = {}
                rows = payload.get("data") or []

                json_prices = [str(row.get('price')) for row in rows if 'price' in row]
                json_prices.append(str(rec.product_id.default_price))
                available_prices = '  ,  '.join(sorted(set(json_prices)))

                if rows:
                    price = rows[0].get('price', 0.0)
                    cost = rows[0].get('cost', 0.0)

                for d in rows:
                    balance += d.get('qty', 0.0)

            rec.balance = round(balance, 3)
            rec.price = price
            rec.available_prices = available_prices
            rec.cost = cost

    # ---------------------- Net & discount --------------------------- #
    @api.depends('sell_price', 'qty')
    def _compute_net_amount(self):
        for rec in self:
            rec.net_amount = rec.qty * rec.sell_price

    # ---------------------- Button helpers --------------------------- #
    def btn_get_product_balance(self):
        html = self.product_id._get_all_stores_balance_html([self.product_id.eplus_serial])
        return self.ab_msg(title="Store Balances", message=html)

    @api.onchange('product_id')
    def _fetch_eplus_inventory_data(self):
        if not self.header_id.store_id:
            return
        if self.product_id and self.product_id.uom_id:
            self.uom_id = self.product_id.uom_id
        else:
            self.uom_id = False
        self._recompute_inventory_json()
