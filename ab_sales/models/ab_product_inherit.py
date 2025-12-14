from odoo import fields, models, api
from odoo.tools.translate import _
from odoo.tools.misc import html_escape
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

        if not rows:
            return """
                <div class="alert alert-info d-flex align-items-center gap-2 m-0" role="alert">
                    <i class="fa fa-info-circle" aria-hidden="true"></i>
                    <div>No positive balances found for the selected product(s).</div>
                </div>
            """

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
        store_map = {
            int(store['eplus_serial']): (store.get('code') or '', store.get('name') or '')
            for store in store_records
        }

        def _fmt_qty(q):
            try:
                q = float(q or 0.0)
            except Exception:
                q = 0.0
            s = f"{q:.2f}"
            return s.rstrip("0").rstrip(".")

        # Group by product serial
        rows_by_product = {}
        for prod_serial, store_serial, store_area, qty in rows:
            rows_by_product.setdefault(int(prod_serial or 0), []).append(
                (int(store_serial or 0), store_area or "", float(qty or 0.0))
            )

        cards = []
        for prod_serial in sorted(rows_by_product.keys()):
            prod_code, prod_name = prod_map.get(prod_serial, ("—", "—"))
            prod_code = html_escape(prod_code or "—")
            prod_name = html_escape(prod_name or "—")
            prod_serial_str = html_escape(str(prod_serial or "—"))

            prod_rows = rows_by_product[prod_serial]
            total_qty = sum(q for _, __, q in prod_rows)
            max_qty = max([q for _, __, q in prod_rows] or [0.0]) or 0.0

            table_rows = []
            cur_area_key = None
            for store_serial, store_area, qty in prod_rows:
                store_code, store_name = store_map.get(store_serial, ("", "—"))  # store_code unused (intentionally)
                store_name = html_escape(store_name or "—")
                area_key = (store_area or "—")
                store_area = html_escape(area_key)

                if cur_area_key is not None and area_key != cur_area_key:
                    table_rows.append(
                        """
                        <tr>
                            <td colspan="2" class="py-0">
                                <hr class="my-2"/>
                            </td>
                        </tr>
                        """
                    )
                cur_area_key = area_key
                pct = 0
                if max_qty > 0:
                    pct = max(2, int(round((qty / max_qty) * 100)))
                    pct = min(100, pct)

                qty_str = html_escape(_fmt_qty(qty))

                table_rows.append(
                    f"""
                    <tr>
                        <td>
                            <div class="d-flex flex-column">
                                <div class="fw-semibold">{store_name}</div>
                                <div class="text-muted small d-flex flex-wrap align-items-center gap-2">
                                    <span class="d-inline-flex align-items-center gap-1">
                                        <i class="fa fa-map-marker" aria-hidden="true"></i>
                                        <span>{store_area}</span>
                                    </span>
                                </div>
                            </div>
                        </td>
                        <td class="text-end" style="width: 180px;">
                            <div class="d-flex flex-column align-items-end gap-1">
                                <span class="badge text-bg-success px-2 py-1" style="font-size: 0.95rem;">
                                    {qty_str}
                                </span>
                                <div class="progress w-100" style="height: 6px; max-width: 160px;">
                                    <div class="progress-bar bg-success" role="progressbar"
                                         style="width: {pct}%;" aria-valuenow="{pct}" aria-valuemin="0" aria-valuemax="100"></div>
                                </div>
                            </div>
                        </td>
                    </tr>
                    """
                )

            cards.append(
                f"""
                <div class="card shadow-sm mb-3">
                    <div class="card-header bg-white">
                        <div class="d-flex align-items-start justify-content-between gap-3">
                            <div class="d-flex flex-column" style="min-width: 0;">
                                <div class="fw-bold text-truncate">{prod_name}</div>
                                <div class="text-muted small d-flex flex-wrap align-items-center gap-3">
                                    <span class="d-inline-flex align-items-center gap-1">
                                        <i class="fa fa-barcode" aria-hidden="true"></i>
                                        <span>{prod_code}</span>
                                    </span>
                                    <span class="d-inline-flex align-items-center gap-1">
                                        <i class="fa fa-hashtag" aria-hidden="true"></i>
                                        <span>{prod_serial_str}</span>
                                    </span>
                                </div>
                            </div>
                            <div class="text-end">
                                <div class="text-muted small mb-1">Total</div>
                                <span class="badge text-bg-primary px-3 py-2" style="font-size: 1rem;">
                                    {_fmt_qty(total_qty)}
                                </span>
                            </div>
                        </div>
                    </div>
                    <div class="table-responsive">
                        <table class="table table-sm table-hover align-middle mb-0">
                            <thead class="table-light">
                                <tr>
                                    <th>
                                        <span class="d-inline-flex align-items-center gap-2">
                                            <i class="fa fa-building-o text-muted" aria-hidden="true"></i>
                                            <span>Store</span>
                                        </span>
                                    </th>
                                    <th class="text-end">
                                        <span class="d-inline-flex align-items-center gap-2 justify-content-end w-100">
                                            <i class="fa fa-cubes text-muted" aria-hidden="true"></i>
                                            <span>Qty</span>
                                        </span>
                                    </th>
                                </tr>
                            </thead>
                            <tbody>
                                {''.join(table_rows)}
                            </tbody>
                        </table>
                    </div>
                </div>
                """
            )

        html = f"""
            <div class="o_ab_sales_balance_html" style="max-height: 70vh; overflow: auto;">
                <div class="d-flex align-items-center justify-content-between mb-2">
                    <div class="d-flex align-items-center gap-2 text-muted">
                        <i class="fa fa-line-chart" aria-hidden="true"></i>
                        <span class="small">Store balances</span>
                    </div>
                </div>
                {''.join(cards)}
            </div>
        """

        # Your ab_msg likely supports HTML rendering; if it needs a flag, add it accordingly.
        return html
