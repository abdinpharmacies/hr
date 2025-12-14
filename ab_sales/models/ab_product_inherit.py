from odoo import fields, models, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from .ab_sales_header import PARAM_STR
import logging

_logger = logging.getLogger(__name__)


class AbProduct(models.Model):
    _name = 'ab_product'
    _inherit = ['abdin_et.extra_tools', 'ab_eplus_connect', 'ab_product']

    balance = fields.Float(compute='_compute_balance')
    has_balance = fields.Boolean(compute='_compute_has_balance', search='_search_has_balance')

    def action_get_pos_products_exist(self, pos_id):
        self.env.cr.execute("""
                            select product_eplus_serial
                            from ab_sales_inventory
                            where balance > 0
                              and store_id = %s
                            """, (pos_id,))
        eplus_serials = [row[0] for row in self.env.cr.fetchall()]

        return [('eplus_serial', 'in', eplus_serials)]

    def _compute_balance(self):
        eInv = self.env['ab_sales_inventory'].sudo()
        for rec in self:
            rec.balance = eInv.search([
                ('product_eplus_serial', '=', rec.eplus_serial),
                ('store_id', '=', False),
            ], limit=1).balance or 0

    def _compute_has_balance(self):
        for rec in self:
            rec.has_balance = bool(rec.balance)

    def _search_has_balance(self, operator, val):
        if operator not in ['=', '!='] or not isinstance(val, bool):
            raise UserError(_('Operation not supported'))

        self.env.cr.execute("""
                            select product_eplus_serial
                            from ab_sales_inventory
                            where balance > 0
                              and store_id is null
                            """)
        eplus_serials = [row[0] for row in self.env.cr.fetchall()]

        if operator != '=':  # that means it is '!='
            val = not val
        return [('eplus_serial', 'in' if val else 'not in', eplus_serials)]

    def btn_get_stores_balance(self):
        html = self._get_all_stores_balance_html([self.eplus_serial])
        return self.ab_msg(title="Store Balances", message=html)

    @api.model
    def _get_all_stores_balance_html(self, product_serials=None):
        if not product_serials:
            return ""

        stores = self.env['ab_store'].sudo().search([('allow_sale', '=', True)])
        store_eplus_serials = ','.join(map(str, stores.mapped('eplus_serial')))

        prod_placeholders = ','.join(len(product_serials) * [PARAM_STR])

        with self.connect_eplus(param_str=PARAM_STR, charset='CP1256') as conn:
            with conn.cursor() as crx:
                sql = f"""
                    SELECT
                        main.itm_id AS product_eplus_serial,
                        main.sto_id AS store_eplus_serial,
                        s.sto_tel AS store_area,
                        SUM(CAST(main.itm_qty/ic.itm_unit1_unit3 AS decimal(18,2))) AS qty
                    FROM Item_Class_Store main WITH (NOLOCK)
                    JOIN item_catalog ic WITH (NOLOCK) ON main.itm_id = ic.itm_id
                    JOIN store s on main.sto_id = s.sto_id
                    WHERE main.itm_id IN ({prod_placeholders}) and main.sto_id in ({store_eplus_serials})
                    GROUP BY main.itm_id, main.sto_id, s.sto_tel
                    HAVING SUM(CAST(main.itm_qty/ic.itm_unit1_unit3 AS decimal(18,2))) > 0
                    ORDER BY main.itm_id, s.sto_tel, qty desc                    
                """
                crx.execute(sql, tuple(product_serials))
                rows = crx.fetchall()  # [(prod_serial, store_serial, qty)]

        # ---- Build lookup maps from Odoo for names by eplus_serial ----
        # product map: eplus_serial -> name
        prod_serial_set = {int(p[0]) for p in rows}
        store_serial_set = {int(p[1]) for p in rows}

        prod_records = self.env['ab_product'].sudo().search_read(
            [('eplus_serial', 'in', list(prod_serial_set))],
            ['eplus_serial', 'code', 'name']
        )
        store_records = self.env['ab_store'].sudo().search_read(
            [('eplus_serial', 'in', list(store_serial_set))],
            ['eplus_serial', 'code', 'name']
        )

        prod_map = {int(prod['eplus_serial']): (prod['code'], prod['name']) for prod in prod_records}
        store_map = {int(store['eplus_serial']): store['name'] for store in store_records}

        body_rows = []
        cur_prod_serial = None
        cur_store_area = None
        for prod_serial, store_serial, store_area, qty in rows:
            prod = prod_map.get(prod_serial)
            prod_code = prod and prod[0] or "—"
            prod_name = prod and prod[1] or "—"
            store_name = store_map.get(store_serial) or "—"
            qty_str = f"{qty:.2f}"
            if prod_serial != cur_prod_serial:
                body_rows.append(f"""
                    <tr>
                        <td colspan="5" class="bg-dark text-light text-center h5">
                            {prod_name}
                        </td>
                    </tr>
                """)
                cur_prod_serial = prod_serial

            if store_area != cur_store_area:
                store_area = store_area or "Unknown"
                body_rows.append(f"""
                                <tr>
                                <td colspan="1"></td>
                                <td colspan="2" class="bg-info text-light text-center h5">{store_area}</td>
                                <td colspan="1"></td>
                                </tr>
                            """)
                cur_store_area = store_area

            body_rows.append(f"""
                <tr>
                <td>{prod_code}</td>
                <td>{prod_name}</td>
                <td>{store_name}</td>
                <td class='num'>{qty_str}</td>
                </tr>
            """
                             )

        html = (
            f"""
            <div style='max-height:70vh;overflow:auto'>
                <table class='table'>
                    <thead>
                        <tr>
                            <th>Code</th>
                            <th>Product</th>
                            <th>Store</th>
                            <th>Qty</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(body_rows)}
                    </tbody>
                </table>
            </div>
            """
        )

        # Your ab_msg likely supports HTML rendering; if it needs a flag, add it accordingly.
        return html
