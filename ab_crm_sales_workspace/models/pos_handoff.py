from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class PosHandoff(models.Model):
    _name = 'ab_crm_pos_handoff'
    _description = 'CRM POS Handoff'

    contact_id = fields.Many2one('ab_crm_contacts', required=True, ondelete='restrict')
    session_id = fields.Many2one('ab_crm_chatter_session', required=True, ondelete='restrict')
    user_id = fields.Many2one(related='session_id.user_id', store=True)
    employee_id = fields.Many2one(related='session_id.employee_id', store=True)


    conversation_id = fields.Many2one('ab_crm_conversation', ondelete='restrict')
    message_id = fields.Many2one('ab_crm_message', ondelete='restrict')
    phone_id = fields.Many2one('ab_crm_contact_phone', ondelete='restrict')
    draft_token = fields.Char(copy=False)

    @api.model_create_multi
    def create(self, values_list):
        raise AccessError(_('CRM handoffs are read-only.'))

    def write(self, values):
        raise AccessError(_('CRM handoffs are read-only.'))

    def unlink(self):
        raise AccessError(_('CRM handoffs cannot be deleted.'))
