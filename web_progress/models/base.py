# Part of web_progress. See LICENSE file for full copyright and licensing details.
from odoo import api, models


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.private
    def web_progress_iter(self, data, msg='', total=None, cancellable=True, log_level='info'):
        """Yield the original items unchanged; total is only a display hint."""
        return self.env['web.progress']._iterate(data, msg, total, cancellable, log_level)
