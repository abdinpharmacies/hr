# -*- coding: utf-8 -*-
from odoo import fields, models


class Wiz(models.TransientModel):
    _name = "sh.message.wizard"
    _description = "sh.message.wizard"

    name = fields.Text()
