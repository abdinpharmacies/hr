from odoo import api, fields, models, _


class OdooReplicationLog(models.Model):
    _name = 'ab_odoo_replication_log'
    _description = 'ab_odoo_replication_log'
    _rec_name = 'model_name'

    model_name = fields.Char(string='Source Model', index=True)
    rec_id = fields.Integer()
    last_write_date = fields.Datetime(index=True)
    last_id = fields.Integer(index=True)
