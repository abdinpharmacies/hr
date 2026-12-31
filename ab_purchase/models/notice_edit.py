from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class NoticeDraft(models.Model):
    _inherit = 'ab_purchase_notice_header'

    def _check_notice_draft_editable(self, lines=None):
        self.check_access('write')
        self._lock_submission_rows(self.sorted('id'))
        if any(notice.status != 'pending' or notice.sudo().je_header_id.is_posted for notice in self):
            raise ValidationError(_('Only pending notices with an unposted journal can have their lines or amounts changed.'))
        lines = self.line_ids if lines is None else lines
        if lines and self.env['ab_inventory'].sudo().search_count(
                fields.Domain('model_ref', '=', 'ab_purchase_notice_line')
                & fields.Domain('res_id', 'in', lines.ids), limit=1):
            raise ValidationError(_('Notice lines with posted inventory cannot be changed or removed.'))

    def btn_remove_all_line_ids(self):
        self.ensure_one()
        self._check_notice_draft_editable()
        self.line_ids.unlink()
        return True


class NoticeDraftLine(models.Model):
    _inherit = 'ab_purchase_notice_line'

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        default_header = self.env.context.get('default_header_id')
        headers = self.env['ab_purchase_notice_header'].browse(sorted({
            values.get('header_id', default_header) for values in vals_list
        } - {None, False}))
        headers._check_notice_draft_editable()
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        headers = self.header_id
        if vals.get('header_id'):
            headers |= self.env['ab_purchase_notice_header'].browse(vals['header_id'])
        headers._check_notice_draft_editable(lines=self)
        result = super().write(vals)
        if {'qty', 'bonus', 'source_id', 'header_id'}.intersection(vals):
            headers._prefill_notice_amounts()
        return result

    def unlink(self):
        self.check_access('unlink')
        self.header_id._check_notice_draft_editable(lines=self)
        return super().unlink()
