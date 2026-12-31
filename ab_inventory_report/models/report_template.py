import base64

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .pivot import calculate, report_scope


class InventoryReportTemplate(models.Model):
    _name = 'ab_inventory_report_template'
    _description = 'Branch Inventory Report'
    _order = 'name, id'

    name = fields.Char(string='Report Name', required=True)
    store_ids = fields.Many2many('ab_store', string='Branches')
    product_ids = fields.Many2many('ab_product', string='Products')
    expiry_from = fields.Date(string='Expiry From')
    expiry_to = fields.Date(string='Expiry To')
    include_saved = fields.Boolean(string='Saved', default=True)
    include_pending_store = fields.Boolean(string='Pending Store')
    include_pending_main = fields.Boolean(string='Pending Main')
    balance = fields.Selection([
        ('nonzero', 'Nonzero'), ('positive', 'Positive'), ('negative', 'Negative'),
        ('zero', 'Zero'), ('all', 'All'),
    ], string='Balance', required=True, default='nonzero')
    workbook = fields.Binary(string='Excel File', compute='_compute_workbook', attachment=False, exportable=False)

    @api.constrains('name', 'include_saved', 'include_pending_store', 'include_pending_main',
                    'expiry_from', 'expiry_to')
    def _validate_filters(self):
        for report in self:
            if not (report.name or '').strip():
                raise ValidationError(_('Enter a report name.'))
            if not (report.include_saved or report.include_pending_store or report.include_pending_main):
                raise ValidationError(_('Select at least one inventory status.'))
            if report.expiry_from and report.expiry_to and report.expiry_from > report.expiry_to:
                raise ValidationError(_('Expiry From must be on or before Expiry To.'))

    @api.constrains('store_ids')
    def _check_branches(self):
        selected = self.sudo().with_context(active_test=False).store_ids
        if selected:
            allowed = self.env['ab_store'].search(
                fields.Domain('id', 'in', selected.ids)
                & fields.Domain('active', '=', True)
                & fields.Domain('store_type', '=', 'branch'))
            if selected != allowed:
                raise AccessError(_('Select active branches you are allowed to read.'))

    def _check_viewer(self):
        self.ensure_one()
        if not self.env.user.has_group('ab_inventory_report.group_report_viewer'):
            raise AccessError(_('Branch Inventory Report Viewer access is required.'))
        self.check_access('read')

    def action_generate(self):
        self._check_viewer()
        report_scope(self)
        return {
            'type': 'ir.actions.client', 'tag': 'ab_inventory_report.pivot',
            'name': self.name, 'params': {'report_id': self.id},
        }

    def pivot_page(self, offset=0):
        return calculate(self, self.name, offset)

    def action_delete(self):
        self._check_viewer()
        self.unlink()
        return self.env['ir.actions.actions']._for_xml_id('ab_inventory_report.action_branch_inventory')

    def action_export(self):
        self._check_viewer()
        report_scope(self)
        return {
            'type': 'ir.actions.act_url', 'target': 'download',
            'url': f'/web/content/{self._name}/{self.id}/workbook/branch-inventory.xlsx?download=true',
        }

    @api.depends_context('lang', 'tz', 'uid', 'company')
    @api.depends('name', 'store_ids', 'product_ids', 'include_saved', 'include_pending_main',
                 'include_pending_store', 'expiry_from', 'expiry_to', 'balance')
    def _compute_workbook(self):
        for report in self:
            report.workbook = base64.b64encode(calculate(report, report.name, excel=True))
