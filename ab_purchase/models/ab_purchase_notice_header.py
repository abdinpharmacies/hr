import datetime
from collections import Counter

import re
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class PurchaseNoticeHeader(models.Model):
    _name = 'ab_purchase_notice_header'
    _description = 'Abdin Purchase Notice Header'
    _inherit = ['ab_purchase_je_header_delegate_common',
                'mail.thread', 'mail.activity.mixin', 'ab_inventory_process']

    active = fields.Boolean(default=True)

    supplier_id = fields.Many2one("ab_supplier", required=True, tracking=True)

    related_claim_id = fields.Many2one('ab_purchase_claim', compute='_compute_related_claim_id')

    purchase_header_ids = fields.Many2many('ab_purchase_header', string='Invoice Numbers')

    purchase_header_id = fields.Many2one('ab_purchase_header', string='Invoice')
    pur_eplus_serial = fields.Integer(
        related='purchase_header_id.eplus_serial',
        string='External Purchase Reference'
    )
    eplus_serial_calc = fields.Integer(string="Calculated External Reference",
        compute='_compute_eplus_serial_calc',
        search='_search_eplus_serial_calc',
    )
    lines_count = fields.Integer(compute='compute_totals')
    total_cost = fields.Float(compute='compute_totals', digits=(12, 3))
    total_taxes_value = fields.Float(compute='compute_totals', digits=(12, 3))
    use_corrected_amounts = fields.Boolean(string="Use Corrected Amounts", copy=False, tracking=True)
    corrected_total = fields.Float(
        string="Corrected Total (Including Tax)", digits=(16, 2), copy=False, tracking=True)
    corrected_tax = fields.Float(string="Corrected Tax", digits=(16, 2), copy=False, tracking=True)
    description = fields.Text()
    doc_date = fields.Date(default=lambda self: datetime.date.today())
    doc_code = fields.Char(required=True, default='0000000000')
    invoice_number = fields.Char(related='purchase_header_id.doc_code', string='Invoice Number')
    eplus_g_header_serial = fields.Integer(string="External Goods Notice Header Reference")
    # @todo: activate 'Debit Notice'
    #    1. only on invoice(s)
    #    2. show all product_source_lines of invoice(s)
    #    3. update - or reverse - journal entries
    notice_type = fields.Selection([('credit_notice', 'Credit Notice'),
                                    ('debit_notice', 'Debit Notice'), ],
                                   required=True, default='credit_notice', readonly=True)

    status = fields.Selection(
        selection=[('pending', 'Pending'), ('saved', 'Saved')],
        default='pending',
        index=True,
    )

    line_ids = fields.One2many(comodel_name='ab_purchase_notice_line',
                               inverse_name='header_id')

    @api.depends('je_header_id')
    def _compute_related_claim_id(self):
        supplier_account = self.env.ref('ab_accounting_base.ab_accounting_account_guide_suppliers')
        for rec in self:
            claim = False

            je_supplier_line = rec.je_header_id.line_ids.filtered(lambda je: je.account_id == supplier_account)
            if je_supplier_line:
                claim = je_supplier_line[0].claim_id
            rec.related_claim_id = claim and claim.id

    def _compute_eplus_serial_calc(self):
        for rec in self:
            if rec.purchase_header_id:
                rec.eplus_serial_calc = rec.purchase_header_id.eplus_serial
            else:
                rec.eplus_serial_calc = rec.eplus_g_header_serial

    def _search_eplus_serial_calc(self, operator, val):
        ids = self.env['ab_purchase_notice_header'].search([('eplus_g_header_serial', operator, val)]).ids
        ids += self.env['ab_purchase_notice_header'].search([('pur_eplus_serial', operator, val)]).ids
        return [('id', 'in', ids)]

    @api.onchange('purchase_header_id')
    def _onchange_purchase_notice_header(self):
        if self.purchase_header_id:
            self.supplier_id = self.purchase_header_id.supplier_id.id

    def _notice_lines_to_post(self):
        return self.line_ids.filtered(lambda line: line.qty or line.bonus)

    @api.depends('status', 'line_ids.qty', 'line_ids.bonus', 'line_ids.line_cost', 'line_ids.line_taxes_value')
    def compute_totals(self):
        saved = self.filtered(lambda notice: notice.status == 'saved')
        saved_placeholders = saved.line_ids - saved._notice_lines_to_post()
        historical_line_ids = set()
        if saved_placeholders:
            # Retain the totals of historical notices that posted these rows.
            historical_line_ids = set(self.env['ab_inventory'].sudo().search(
                fields.Domain('model_ref', '=', 'ab_purchase_notice_line')
                & fields.Domain('res_id', 'in', saved_placeholders.ids)
            ).mapped('res_id'))
        purchase_postings = self.line_ids.source_id.sudo()._purchase_postings_by_source()

        def _get_pur_line_disc_diff_tax(line):
            purchase_lines = line.source_id.sudo().purchase_line_ids
            return -purchase_lines.disc_tax_no_effect_value if len(purchase_lines) == 1 else 0

        for rec in self:
            lines = rec._notice_lines_to_post()
            if historical_line_ids:
                lines |= rec.line_ids.filtered(lambda line: line.id in historical_line_ids)
            total_inv_qty = sum(line.qty + line.bonus for line in rec.purchase_header_id.line_ids)
            total_notice_qty = sum(line._notice_billed_quantity(purchase_postings) + line.bonus for line in lines)
            if (lines and rec.purchase_header_id and total_inv_qty == total_notice_qty
                    and not (lines.source_id - rec.purchase_header_id.line_ids.source_id)):
                rec.total_cost = rec.purchase_header_id.net_invoice
                rec.total_taxes_value = rec.purchase_header_id.net_tax
            else:
                rec.total_cost = sum(line.line_cost + _get_pur_line_disc_diff_tax(line) for line in lines)
                rec.total_taxes_value = sum(line.line_taxes_value for line in lines)

            rec.lines_count = len(rec.line_ids)

    # @api.depends('line_ids', 'line_ids.line_cost')
    # def compute_totals(self):
    #     for rec in self:
    #         rec.total_cost = sum(line.line_cost for line in rec.line_ids)
    #         rec.total_taxes_value = sum(line.line_taxes_value for line in rec.line_ids)
    #         rec.lines_count = len(rec.line_ids)
    #
    def btn_get_all_line_ids(self):
        self.ensure_one()
        self.check_access('write')
        if self.status != 'pending' or not self.active:
            raise UserError(_("Only an unsubmitted purchase notice can be submitted."))
        if not self.purchase_header_id:
            return True
        self._check_notice_draft_editable()
        originals = self.env['ab_purchase_line'].search([
            ('header_id', '=', self.purchase_header_id.id),
        ], order='id')
        existing = Counter(line.source_id.id for line in self.line_ids)
        values = []
        for original in originals:
            if existing[original.source_id.id]:
                existing[original.source_id.id] -= 1
            else:
                values.append(fields.Command.create({
                    'source_id': original.source_id.id, 'qty': 0, 'bonus': 0,
                }))
        if values:
            self.write({'line_ids': values})
        return True

    @api.constrains('doc_code', 'purchase_header_id', 'line_ids')
    def constrains_ab_purchase_header(self):
        for rec in self:
            # if not self.validate_doc_code(rec.doc_code):
            #     raise ValidationError(_('Notice Number must be digits and dashes.'))
            if rec.purchase_header_id:

                supplier_id = rec.purchase_header_id.supplier_id.id
                if supplier_id != rec.supplier_id.id:
                    raise ValidationError(_('Invoice supplier is not same as Notice Supplier!'))
                if rec.notice_type != 'credit_notice' and rec.line_ids:
                    purchase_lines = rec.purchase_header_id.mapped('line_ids').mapped('source_id.id')
                    entered_lines = rec.line_ids.mapped('source_id.id')
                    if set(entered_lines) - set(purchase_lines):
                        raise ValidationError(_('Source IDs not compatible with Invoice'))

    def validate_doc_code(self, doc_code):
        return re.match(r'^[a-zA-Z0-9-]+$', doc_code)

    def _validate_notice(self):
        self.ensure_one()
        if not self.active:
            raise ValidationError(_("Restore the archived notice before submitting."))
        lines = self._notice_lines_to_post()
        if not lines:
            raise ValidationError(_("Enter a quantity or bonus on at least one notice line before submitting."))
        grouped = {}
        unrelated_sources = self._unrelated_notice_sources(lines.source_id)
        purchase_postings = lines.source_id.sudo()._purchase_postings_by_source()
        for line in lines:
            if not line.source_id or not line.product_id or not line.uom_id:
                raise ValidationError(_("Every notice line must have a valid purchase source and unit."))
            if line.qty < 0 or line.bonus < 0:
                raise ValidationError(_("Notice quantities and bonuses must be nonnegative."))
            pieces = line._notice_stock_quantity(purchase_postings)
            inventory = line.last_inventory_id
            if not inventory or not inventory.store_id:
                raise ValidationError(_("No pending inventory is available for this notice source."))
            if self.purchase_header_id and inventory.store_id != self.purchase_header_id.store_id:
                raise ValidationError(_("Notice inventory must belong to the purchase invoice store."))
            key = (line.source_id, inventory.store_id)
            bucket = grouped.setdefault(key, {'stage': inventory.status, 'qty': 0.0, 'bonus': 0.0, 'pieces': 0})
            bucket['qty'] += line._notice_billed_quantity(purchase_postings)
            bucket['bonus'] += line.bonus
            bucket['pieces'] += pieces
        if len({store for source, store in grouped}) != 1:
            raise ValidationError(_("All notice lines must belong to the same store."))
        if self.notice_type != 'credit_notice':
            return lines
        for (source, store), bucket in grouped.items():
            # Read fresh, store-scoped balances after locking the source rows.
            domain = fields.Domain('source_id', '=', source.id) & fields.Domain('store_id', '=', store.id)
            if bucket['stage'] == 'saved':
                domain &= fields.Domain('status', '=', 'saved') & fields.Domain('native_source_unit_id', '!=', False)
            else:
                domain &= fields.Domain('status', 'in', ('saved', 'pending_main', 'pending_store'))
            balances = dict(self.env['ab_inventory'].sudo()._read_group(domain, ['status'], ['qty:sum']))
            available_small = balances.get('saved', 0) if bucket['stage'] == 'saved' else min(
                balances.get('pending_main', 0), sum(balances.values()))
            if float_compare(bucket['pieces'], available_small, precision_digits=6) > 0:
                raise ValidationError(_("Notice quantities exceed the available purchase quantity or bonus."))
            if source in unrelated_sources:
                continue
            prior_lines = self.env['ab_purchase_notice_line'].sudo().search([
                ('source_id', '=', source.id), ('header_id.status', '=', 'saved'),
                ('header_id', '!=', self.id),
            ])
            # A debit notice restores the paid/bonus quantity separately.
            returned_qty = sum(item._notice_billed_quantity(purchase_postings)
                               * (1 if item.header_id.notice_type == 'credit_notice' else -1)
                               for item in prior_lines)
            returned_bonus = sum(item.bonus * (1 if item.header_id.notice_type == 'credit_notice' else -1) for item in prior_lines)
            if (float_compare(bucket['qty'], source.qty - returned_qty, precision_digits=6) > 0
                    or float_compare(bucket['bonus'], source.bonus - returned_bonus, precision_digits=6) > 0):
                raise ValidationError(_("Notice quantities exceed the available purchase quantity or bonus."))
        return lines

    def btn_submit_inventory(self):
        self.ensure_one()
        self.check_access('write')
        if self.status != 'pending':
            raise UserError(_("Only an unsubmitted purchase notice can be submitted."))
        lines = self._validate_notice()
        inventory = self.env['ab_inventory']
        sign = -1 if self.notice_type == 'credit_notice' else 1
        for line in lines:
            if inventory.search_count([('model_ref', '=', line._name), ('res_id', '=', line.id)]):
                raise ValidationError(_("Product is returned before."))
            movement = line.last_inventory_id
            self.inventory_write(line, line.qty + line.bonus, movement.store_id.id,
                                 sign=sign, status=movement.status)
        self.status = 'saved'

    def write(self, vals):
        res = super().write(vals)
        if self.je_header_id.line_ids:
            je_vals = {}
            pur_doc_code = self.purchase_header_id.doc_code
            doc_code = pur_doc_code if pur_doc_code else self.doc_code
            if "supplier_id" in vals:
                je_vals.update({'costcenter_id': self.supplier_id.costcenter_id.id})
            if "doc_code" in vals:
                je_vals.update({'doc_no': doc_code})
            if je_vals:
                self.sudo().je_header_id.line_ids.write(je_vals)

        return res

    def name_get(self):
        res = []
        for rec in self:
            res.append((rec.id, f"{rec.purchase_header_id.doc_code} - [{rec.doc_code}]"))
        return res

    @api.depends('doc_code', 'purchase_header_id')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    @api.model
    def _name_search(self, name='', args=None, operator='ilike', limit=100, name_get_uid=None):
        args = list(args or [])
        args += ['|',
                 ('doc_code', operator, name),
                 ('purchase_header_id.doc_code', operator, name),
                 ]

        ids = (self.with_user(name_get_uid) if name_get_uid else self).search(args, limit=limit).ids
        return ids

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Expose the existing search order through the Odoo 19 public API."""
        ids = self._name_search(name, args=domain, operator=operator, limit=limit)
        return [(record.id, record.display_name) for record in self.browse(ids)]

    @api.model
    def _search_display_name(self, operator, value):
        """Keep code/barcode/name matching in relational search domains too."""
        if operator in ('in', 'not in') and isinstance(value, (list, tuple)):
            domain = fields.Domain.OR(self._search_display_name('=', item) for item in value)
            return list(~domain if operator == 'not in' else domain)
        ids = self._name_search(value or '', operator=operator, limit=None)
        return [('id', 'in', ids)]
