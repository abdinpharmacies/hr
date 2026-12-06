from odoo import api, fields, models, _


class AbdinEplusAbRegion(models.Model):
    _name = 'abdin_eplus_ab_region'
    _description = 'External Regions'

    name = fields.Char()
