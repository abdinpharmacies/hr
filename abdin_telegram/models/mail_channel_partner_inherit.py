from odoo import api, fields, models, _


class MailChannelPartner(models.Model):
    _name = 'mail.channel.partner'
    _inherit = 'mail.channel.partner'

    is_cc = fields.Boolean(default=True)
