import math

from odoo import fields, models, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from .ab_sales_header import PARAM_STR
import logging

_logger = logging.getLogger(__name__)


class InventoryEplus(models.Model):
    _name = 'ab_sales_inventory'
    _inherit = ['ab_eplus_connect']
    _description = 'ab_sales_inventory'

    product_eplus_serial = fields.Integer(index=True)
    store_id = fields.Many2one('ab_store', index=True)
    balance = fields.Float()

    def btn_update_balance_total(self):
        eInv = self.env['ab_sales_inventory'].sudo()

        stores = self.env['ab_store'].sudo().search([('allow_sale', '=', True)])
        store_eplus_serials = ','.join(map(str, stores.mapped('eplus_serial')))
        has_bal_list = []
        try:
            with self.connect_eplus(param_str=PARAM_STR, charset='CP1256') as conn:
                with conn.cursor() as crx:
                    sql = f"""
                            SELECT
                                main.itm_id AS product_eplus_serial,
                                SUM(CAST(main.itm_qty/ic.itm_unit1_unit3 AS decimal(18,2))) AS balance
                            FROM Item_Class_Store main WITH (NOLOCK)
                            JOIN item_catalog ic WITH (NOLOCK) ON main.itm_id = ic.itm_id
                            JOIN Store s on s.sto_id = main.sto_id
                            WHERE ic.itm_active=1 and main.sto_id in ({store_eplus_serials})
                            GROUP BY main.itm_id 
                            HAVING SUM(CAST(main.itm_qty/ic.itm_unit1_unit3 AS decimal(18,2))) > 0
                            ORDER BY main.itm_id, balance desc    -- order by sec_insert_date desc
                    """
                    crx.execute(sql)
                    rows = crx.fetchall()  # [(prod_eplus_ser, balance)]
                    i = 1
                    for j, (prod_eplus_ser, balance) in enumerate(rows, 1):
                        if j % 1000 == 0:
                            _logger.info(f"######### Line {i * j}")
                            i += 1

                        # do not nullify has_bal_list
                        has_bal_list.append(prod_eplus_ser)

                        inv_line = eInv.search([('product_eplus_serial', '=', prod_eplus_ser)])
                        if not inv_line:
                            inv_line = eInv.create({'product_eplus_serial': prod_eplus_ser, 'balance': balance})

                        if not math.isclose(balance, inv_line.balance, abs_tol=0.01):
                            inv_line.write({'balance': balance})

                    self.search([('product_eplus_serial', 'not in', has_bal_list)]).write({'balance': 0})
        except Exception as ex:
            _logger.error(repr(ex))
