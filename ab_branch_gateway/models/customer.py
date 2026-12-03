from uuid import UUID, uuid4

from odoo import api, models, _
from odoo.exceptions import AccessError


class GatewayCustomerPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None, request_id=None):
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('server_gateway') != 'True' or not self.env['ab_sales_backend']._is_native(store_id):
            return super().pos_customer_create(phone=phone, name=name, address=address, store_id=store_id)
        store = self.env['ab_sales_backend']._check_store(store_id)
        policy = self.env['ab_branch_gateway_request']._policies().get('ab_customer', {})
        if params.get_param('ab_branch_gateway.capture') != 'True' or policy.get('permission') != 'write':
            raise AccessError(_('This model is read only.'))
        values = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        existing = self.pos_customer_lookup(phone=values['phone'], store_id=store.id)
        if existing['status'] == 'found':
            return existing
        operation = self.env['ab_branch_gateway_request']._submit_master('ab_customer', {
            'code': 'N' + (UUID(request_id) if request_id else uuid4()).hex[:15], 'name': values['name'],
            'mobile_phone': values['phone'], 'work_phone': values['phone'], 'address': values['address'],
        }, request_id=request_id)
        return {'status': 'queued', 'request_id': operation.request_id}
