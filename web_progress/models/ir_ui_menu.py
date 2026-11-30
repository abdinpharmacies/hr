from odoo import models


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def load_web_menus(self, debug):
        menus = super().load_web_menus(debug)
        # Adapt only the already-visible, known menu/action pair. Don't change
        # the stored menu, require the optional addon, or intercept action RPCs.
        ids = self.env['ir.model.data']._xmlid_to_res_id
        menu_id = ids('ab_eplus_replication_purchase.eplus_replicate_menu')
        menu = menus.get(menu_id)
        if (menu and menu['actionModel'] == 'ir.actions.server'
                and menu['actionID'] == ids('ab_eplus_replication_purchase.eplus_replicate_action')):
            launcher = ids('web_progress.action_replication_progress')
            if launcher:
                return {**menus, menu_id: {**menu, 'actionID': launcher,
                                           'actionModel': 'ir.actions.client', 'actionPath': False}}
        return menus
