# -*- coding: utf-8 -*-
from odoo import api, models, _

PARAM_STR = "?"


class AbSalesUiStoreStatus(models.TransientModel):
    _name = "ab_sales_ui_api"
    _inherit = ["ab_sales_ui_api", "ab_eplus_connect"]

    @api.model
    def pos_store_status(self, store_id=None):
        if not store_id:
            return False
        store = self.env["ab_store"].browse(int(store_id)).exists()
        if not store or not store.ip1:
            return False
        try:
            with self.connect_eplus(
                server=store.ip1,
                param_str=PARAM_STR,
                charset="CP1256",
                validation_timeout=2,
                connect_timeout=2,
            ):
                return True
        except Exception:
            return False
