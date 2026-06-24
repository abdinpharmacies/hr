from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    _SALES_PREVENT_MENU_XMLIDS = (
        "ab_sales.ab_sales_pos_menu",
        "ab_sales.ab_sales_bill_wizard_menu",
        "ab_sales.ab_sales_header_menu",
        "ab_sales.ab_sales_return_header_menu",
        "ab_sales_cashier.ab_sales_cashier_menu",
        "ab_sales_lead.ab_sales_lead_menu",
    )

    def _load_menus_blacklist(self):
        result = super()._load_menus_blacklist()
        if not self.env["ab_sales_prevent.mixin"]._sales_prevent_enabled():
            return result

        for xmlid in self._SALES_PREVENT_MENU_XMLIDS:
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu:
                result.append(menu.id)
        return result
