import base64
from collections import defaultdict
from datetime import date
from io import BytesIO
from math import fsum
from struct import Struct

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import SQL
from odoo.tools.misc import split_every


_EXCEL_ROWS = 1048576
# Compact staging keeps multi-million-batch selections out of the ORM cache.
_BATCH = Struct('!IIId')  # batch ID, expiry ordinal, conversion sample ID, quantity
_STATUSES = [('saved', 'Saved'), ('pending_store', 'Pending Store'), ('pending_main', 'Pending Main')]


class BranchInventoryReport(models.TransientModel):
    _name = 'ab_inventory_report'
    _description = 'Branch Inventory'
    _rec_name = 'generated_at'

    store_ids = fields.Many2many('ab_store', string='Branches', domain=[('store_type', '=', 'branch')])
    product_ids = fields.Many2many('ab_product', string='Products')
    group_ids = fields.Many2many('ab_product_group', string='Product Groups')
    batch_number = fields.Integer(string='Batch Number')
    expiry_from = fields.Date(string='Expiry From')
    expiry_to = fields.Date(string='Expiry To')
    include_saved = fields.Boolean(string='Saved', default=True)
    include_pending_store = fields.Boolean(string='Pending Store')
    include_pending_main = fields.Boolean(string='Pending Main')
    balance = fields.Selection([
        ('nonzero', 'Nonzero'), ('positive', 'Positive'), ('negative', 'Negative'),
        ('zero', 'Zero'), ('all', 'All'),
    ], string='Batch Balance', required=True, default='nonzero')
    generated_at = fields.Datetime(string='Calculated At', readonly=True)
    line_ids = fields.One2many('ab_inventory_report_line', 'report_id', string='Balances', readonly=True)
    workbook = fields.Binary(string='Excel File', compute='_compute_workbook', attachment=False)

    def _check_viewer(self):
        self.ensure_one()
        if not self.env.user.has_group('ab_inventory_report.group_report_viewer'):
            raise AccessError(_('Branch Inventory Report Viewer access is required.'))
        self.check_access('read')

    def _branches(self):
        domain = fields.Domain('store_type', '=', 'branch') & fields.Domain('active', '=', True)
        if self.store_ids:
            domain &= fields.Domain('id', 'in', self.store_ids.ids)
        stores = self.env['ab_store'].search(domain)
        if not stores or (self.store_ids and stores != self.store_ids):
            raise AccessError(_('Select active branches you are allowed to read.'))
        return stores

    def _movement_domain(self, stores):
        if self.expiry_from and self.expiry_to and self.expiry_from > self.expiry_to:
            raise ValidationError(_('Expiry From must be on or before Expiry To.'))
        if self.batch_number < 0:
            raise ValidationError(_('Enter a positive batch number.'))
        self.product_ids.check_access('read')
        self.group_ids.check_access('read')
        statuses = [key for key, _label in _STATUSES if self['include_' + key]]
        if not statuses:
            raise ValidationError(_('Select at least one inventory status.'))
        domain = fields.Domain('status', 'in', statuses) & fields.Domain('source_id', '!=', False)
        # Mirror ab_inventory_process._report_movement_domain for a set of stores.
        domain &= fields.Domain('store_id', 'in', stores.ids)
        if 'native_ledger_origin' in stores._fields:
            legacy = stores.sudo().filtered(lambda s: s.native_ledger_origin and not s.live_replica_id)
            if legacy:
                domain &= (fields.Domain('store_id', 'not in', legacy.ids)
                           | fields.Domain('native_source_unit_id', '!=', False))
        if self.product_ids:
            domain &= fields.Domain('product_id', 'in', self.product_ids.ids)
        if self.group_ids:
            domain &= fields.Domain('product_id.groups_ids', 'in', self.group_ids.ids)
        if self.batch_number:
            domain &= fields.Domain('source_id', '=', self.batch_number)
        if self.expiry_from:
            domain &= fields.Domain('source_id.exp_date', '>=', self.expiry_from)
        if self.expiry_to:
            domain &= fields.Domain('source_id.exp_date', '<=', self.expiry_to)
        return domain

    def _batch_rows(self, inventory, domain):
        # Every movement for a batch falls in the same indexed range. Apply the
        # balance filter after netting each branch/status/batch independently.
        groupby = [
            'store_id', 'status', 'source_id', 'source_id.product_id', 'source_id.exp_date:day',
            'source_id.uom_id', 'source_id.basis_box_factor', 'source_id.basis_unit_factor',
            'source_id.basis_physical_per_box',
        ]
        op = {'nonzero': '!=', 'positive': '>', 'negative': '<', 'zero': '='}.get(self.balance)
        having = fields.Domain('qty:sum', op, 0) if op else ()
        first, last, count = inventory._read_group(
            domain, [], ['source_id:min', 'source_id:max', '__count'])[0]
        if not count:
            return
        ranges = range(first, last + 1, 50000) if count > 50000 else [None]
        for start in ranges:
            scope = domain
            if start is not None:
                scope &= fields.Domain('source_id', '>=', start) & fields.Domain('source_id', '<', start + 50000)
            # Use the ORM's group expressions and access domain, taking scalar
            # IDs directly to avoid constructing millions of recordsets.
            query = inventory._search(scope)
            columns = [inventory._read_group_groupby(inventory._table, field, query) for field in groupby]
            query.groupby = SQL(', ').join(columns)
            query.having = inventory._read_group_having(list(having), query)
            quantity = inventory._read_group_select('qty:sum', query)
            yield from inventory.env.execute_query(query.select(*columns, quantity))

    def _balances(self, stores):
        domain = self._movement_domain(stores)
        inventory = self.env['ab_inventory'].sudo().with_context({})
        grouped = defaultdict(bytearray)
        samples = {}
        for store, status, source, product, expiry, unit, box, factor, physical, qty in self._batch_rows(inventory, domain):
            # Conversion eligibility depends on the product and these four batch
            # attributes. Validate each distinct basis using the inventory logic.
            sample = samples.setdefault((product, unit, box, factor, physical), source)
            grouped[store, product, status].extend(
                _BATCH.pack(source, expiry.toordinal() if expiry else 0, sample, qty))
        products = self.env['ab_product'].with_context(active_test=False).search(
            fields.Domain('id', 'in', list({key[0] for key in samples})))
        products.fetch(['code', 'name', 'uom_id', 'uom_category_id'])
        products.mapped('unit_s_id')
        products.mapped('uom_ids')
        by_id = {product.id: product for product in products}
        sources = inventory.env['ab_product_source'].browse(list(samples.values()))
        sources.fetch(['uom_id', 'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box'])
        checks = inventory.browse([
            inventory.new({'source_id': source_id, 'product_id': basis[0], 'qty': 1}).id
            for basis, source_id in samples.items() if basis[0] in by_id
        ])
        checks._compute_qty_in_sales_unit()
        valid = {move.source_id.id for move in checks if move.sales_qty_state == 'available'}
        for (store_id, product_id, status), packed in grouped.items():
            product = by_id.get(product_id)
            if not product:
                continue
            smallest = product.unit_s_id
            sales_unit = product.uom_id
            details = [{
                'number': number, 'expiry': date.fromordinal(day).isoformat() if day else False,
                'qty': qty, 'sales': qty * smallest.factor / sales_unit.factor if sample in valid else None,
            } for number, day, sample, qty in _BATCH.iter_unpack(packed)]
            packed.clear()
            available = all(batch['sales'] is not None for batch in details)
            yield {
                'report_id': self.id, 'store_id': store_id, 'product_id': product_id, 'status': status,
                'product_code': product.code, 'product_name': product.name,
                'smallest_unit': smallest.name, 'sales_unit': sales_unit.name,
                'qty': fsum(batch['qty'] for batch in details),
                'sales_qty': fsum(batch['sales'] for batch in details) if available else False,
                'conversion_ok': available,
                'batches': sorted(details, key=lambda b: (b['expiry'] or '9999-12-31', b['number'])),
            }

    def _open_report(self):
        return {
            'type': 'ir.actions.act_window', 'name': _('Branch Inventory'),
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'current',
        }

    def action_generate(self):
        self._check_viewer()
        self.check_access('write')
        stores = self._branches()
        stamp = fields.Datetime.now()
        self.sudo().line_ids.unlink()
        lines = self.env['ab_inventory_report_line'].sudo().with_context({})
        for values in split_every(500, self._balances(stores), list):
            lines.create(values).invalidate_recordset(['batches'])
        self.generated_at = stamp
        return self._open_report()

    def action_change_filters(self):
        self._check_viewer()
        self.check_access('write')
        self.sudo().line_ids.unlink()
        self.generated_at = False
        return self._open_report()

    def action_export(self):
        self._check_viewer()
        return {
            'type': 'ir.actions.act_url', 'target': 'download',
            'url': f'/web/content/{self._name}/{self.id}/workbook/branch-inventory.xlsx?download=true',
        }

    @api.depends_context('lang', 'tz', 'uid')
    @api.depends('generated_at', 'line_ids')
    def _compute_workbook(self):
        for report in self:
            report._check_viewer()
            lines = report.line_ids
            if not report.generated_at or not lines:
                report.workbook = False
                continue
            # Avoid prefetching every batch payload during access checks.
            lines.fetch(['store_id', 'product_id'])
            if lines.store_id - report._branches():
                raise AccessError(_('Select active branches you are allowed to read.'))
            lines.product_id.check_access('read')
            report.workbook = base64.b64encode(report._xlsx(lines))

    def _export_lines(self, lines):
        for ids in split_every(500, lines.ids):
            chunk = lines.browse(ids)
            yield from chunk
            chunk.invalidate_recordset(['batches'])

    def _xlsx(self, lines):
        stream = BytesIO()
        options = {'constant_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False}
        with xlsxwriter.Workbook(stream, options) as book:
            header = book.add_format({'bold': True, 'bg_color': '#175D65', 'font_color': '#FFFFFF'})
            date = book.add_format({'num_format': 'yyyy-mm-dd'})
            statuses = dict(lines.fields_get(['status'])['status']['selection'])
            columns = [_('Branch'), _('Product Code'), _('Product'), _('Status'), _('Smallest Qty'),
                       _('Smallest Unit'), _('Sales Qty'), _('Sales Unit')]
            stamp = fields.Datetime.context_timestamp(self, self.generated_at).isoformat(sep=' ')

            def worksheet(name, labels):
                sheet = book.add_worksheet(name)
                if self.env.lang.startswith('ar'):
                    sheet.right_to_left()
                sheet.write_row(0, 0, [_('Calculated At'), stamp])
                sheet.write_row(1, 0, labels, header)
                sheet.set_column(0, len(labels) - 1, 18)
                sheet.set_column(0, 0, 30)
                sheet.set_column(1, 1, 28)
                sheet.set_column(2, 2, 45)
                sheet.freeze_panes(2, 1)
                return sheet

            summary = worksheet(_('Product Totals'), columns)
            batch_columns = columns + [_('Batch Number'), _('Expiry')]
            part = 1
            batch_title = _('Batches')
            detail = worksheet(batch_title, batch_columns)
            row = 2
            missing = _('Unavailable')
            for index, line in enumerate(self._export_lines(lines), 2):
                product = [line.store_id.display_name, line.product_code or '', line.product_name,
                           statuses[line.status]]
                summary.write_row(index, 0, product + [
                    line.qty, line.smallest_unit or '', line.sales_qty if line.conversion_ok else missing,
                    line.sales_unit or '',
                ])
                for batch in line.batches:
                    if row == _EXCEL_ROWS:
                        detail.autofilter(1, 0, row - 1, len(batch_columns) - 1)
                        part += 1
                        detail = worksheet(f'{batch_title} {part}', batch_columns)
                        row = 2
                    detail.write_row(row, 0, product + [
                        batch['qty'], line.smallest_unit or '',
                        batch['sales'] if batch['sales'] is not None else missing,
                        line.sales_unit or '', batch['number'],
                    ])
                    if batch['expiry']:
                        detail.write_datetime(row, 9, fields.Date.to_date(batch['expiry']), date)
                    row += 1
            summary.autofilter(1, 0, len(lines) + 1, len(columns) - 1)
            detail.autofilter(1, 0, row - 1, len(batch_columns) - 1)
        return stream.getvalue()


class BranchInventoryReportLine(models.TransientModel):
    _name = 'ab_inventory_report_line'
    _description = 'Branch Inventory Balance'
    _order = 'store_id, product_name, product_id, status'
    _rec_name = 'product_name'

    report_id = fields.Many2one('ab_inventory_report', required=True, index=True, ondelete='cascade')
    store_id = fields.Many2one('ab_store', string='Branch', required=True)
    product_id = fields.Many2one('ab_product', string='Product Reference', required=True)
    status = fields.Selection(_STATUSES, string='Status', default='saved', required=True)
    product_code = fields.Char(string='Product Code')
    product_name = fields.Char(string='Product')
    qty = fields.Float(string='Smallest Qty', digits=(16, 6))
    smallest_unit = fields.Char(string='Smallest Unit')
    sales_qty = fields.Float(string='Sales Qty', digits=(24, 8))
    sales_unit = fields.Char(string='Sales Unit')
    conversion_ok = fields.Boolean(string='Conversion Available')
    batches = fields.Json(string='Batches')
