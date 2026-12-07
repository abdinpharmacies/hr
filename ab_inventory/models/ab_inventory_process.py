from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class InventoryProcess(models.AbstractModel):
    _name = 'ab_inventory_process'
    _description = 'ab_inventory_process'

    @api.model
    def _check_store(self, store_id):
        store = self.env['ab_store'].browse(store_id).exists()
        if len(store) != 1:
            raise ValidationError(_("Select a valid store."))
        user = self.env.user
        if not (self.env.is_system() or user.has_group('ab_inventory.group_inventory_manager')
                or store in user.inventory_store_ids):
            raise AccessError(_("You are not allowed to access this store's inventory."))
        return store

    @api.model
    def _report_movement_domain(self, store_id, product_id=None):
        store = self._check_store(store_id)
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
        if 'native_ledger_origin' in store._fields and store.sudo().native_ledger_origin and not store.sudo().live_replica_id:
            domain &= fields.Domain('native_source_unit_id', '!=', False)
        if product_id:
            domain &= fields.Domain('source_id.product_id', '=', product_id)
        return domain

    @api.model
    def _lock_stores(self, store_ids):
        for store_id in sorted(set(store_ids)):
            self._check_store(store_id).lock_for_update()

    def inventory_write(self, rec, qty, store_id, inventory_line=None,
                        status='pending_main',
                        sign=1):
        """
        :param rec: must have attributes
            1. source_id
            1. source_id.product_id related field
        :param qty: absolute final inventory quantity
        :param sign: 1 for inventory increase, -1 for decrease
        :param store_id: store_id of header except for transfer (from_store_id , to_store_id)
        :param inventory_line: if None -> create, else -> write
        :param status: not pending if write (not create) inventory or opening balance
        :return: on creation returns new record id, on write returns None
        """

        if rec._name == 'ab_purchase_line':
            header_ref = f"P{rec.header_id.id}"
        elif rec._name == 'ab_purchase_notice_line':
            header_ref = f"N{rec.header_id.id}"
        elif rec._name == 'ab_purchase_ob_line':
            header_ref = f"O{rec.header_id.id}"
        elif rec._name == 'ab_sales_line':
            header_ref = f"O{rec.header_id.id}"
        elif rec._name == 'ab_sales_return_line':
            header_ref = f"O{rec.header_id.id}"
        else:
            header_ref = f"OTHER{rec.id}"
        inventory_header_mo = self.env['ab_inventory_header'].sudo()
        header_id = inventory_header_mo.search([('header_ref', '=', header_ref)]).id
        if not header_id:
            header_id = inventory_header_mo.create({
                'header_ref': header_ref,
                'model_ref': getattr(rec.header_id, '_name', None),
                'res_id': rec.header_id.id,
            })

        qty_s_unit = rec.source_id._to_physical(qty)

        inventory_dict = {
            'source_id': rec.source_id.id,
            'qty': qty_s_unit * sign,
            'store_id': store_id or 78,
            'model_ref': rec._name,
            'res_id': rec.id,
            'status': status,
            'header_ref': header_ref,
            'header_id': header_id,
        }
        if inventory_line:
            inventory_line.write(inventory_dict)
        else:
            inventory = self.env['ab_inventory'].sudo()
            return inventory.create(inventory_dict)

    def change_inventory_status(self, status):
        self.status = status
