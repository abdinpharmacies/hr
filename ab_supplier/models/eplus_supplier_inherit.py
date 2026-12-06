from odoo import fields, models


class Supplier(models.Model):
    _name = 'ab_supplier'
    _inherit = 'ab_supplier'
    """Add eplus_serial to keep data clean when removing this module in the future"""

    eplus_serial = fields.Integer(string="External Reference", index=True)
    last_update_date = fields.Datetime(index=True)

    _ab_supplier_eplus_serial_unique = models.Constraint(
        'UNIQUE(eplus_serial)',
        'The external reference must be unique.',
    )
