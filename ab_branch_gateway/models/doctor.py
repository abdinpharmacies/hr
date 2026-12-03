from odoo import api, fields, models, _
from odoo.exceptions import UserError


class GatewayDoctorPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_create_main_doctor(self, values=None, request_id=None):
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('server_gateway') != 'True':
            return super().pos_create_main_doctor(values)
        if params.get_param('ab_branch_gateway.capture') != 'True':
            raise UserError(_('Enable model change queuing before creating a doctor.'))
        prepared = self._prepare_main_doctor_values(values or {})
        self.env['ab_doctor'].check_access('create')
        operation = self.env['ab_branch_gateway_request']._submit_master('ab_doctor', prepared, request_id=request_id)
        return {'request_id': operation.request_id, 'sync_state': 'queued'}
