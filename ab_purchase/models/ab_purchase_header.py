from datetime import datetime
from decimal import Decimal
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare
from odoo.tools import SQL, plaintext2html
import re
import uuid


class AbdinPurchaseHeader(models.Model):
    _name = 'ab_purchase_header'
    _description = "Abdin Purchase Header"
    _inherit = ['ab_purchase_je_header_delegate_common', "mail.thread", "mail.activity.mixin", "ab_inventory_process"]
    _rec_name = "doc_code"
    _order = "create_date desc"

    supplier_id = fields.Many2one("ab_supplier", required=True, tracking=True, index=True)
    store_id = fields.Many2one("ab_store", required=True, tracking=True, index=True, readonly=True)
    doc_code = fields.Char(required=True, tracking=True)
    doc_date = fields.Date(required=True, default=lambda self: datetime.today(), index=True, tracking=True)
    number_of_products = fields.Integer(compute="compute_totals")
    lines_count = fields.Integer(compute="compute_totals")
    total_price = fields.Float(digits=(16, 3), compute="compute_totals", string="Total Selling Price")
    total_purchase_price = fields.Float(digits=(16, 3), compute="compute_totals")
    total_cost = fields.Float(digits=(16, 3), compute="compute_totals")
    total_tax = fields.Float(digits=(16, 3), compute="compute_totals")
    total_extra_discount_percentage = fields.Float(compute="compute_total_extra_discount_percentage",
                                                   inverse="_inverse_total_extra_discount_percentage")
    net_invoice = fields.Float(digits=(16, 3))
    net_tax = fields.Float(digits=(16, 3))
    active = fields.Boolean(default=True, index=True)
    description = fields.Text(tracking=True)
    net_invoice_eq_total_cost = fields.Boolean(
        default=True,
        store=True,
        index=True,
        readonly=True,
        compute_sudo=True,
        compute='_compute_net_invoice_eq_total_cost')

    branch_receipt_key = fields.Char(copy=False, readonly=True, index=True)
    branch_receipt_confirmation = fields.Json(readonly=True, copy=False, groups='base.group_system,ab_purchase.group_ab_purchase_manager')
    _branch_receipt_key_unique = models.Constraint("UNIQUE(branch_receipt_key)", "Receipt reference must be unique.")

    @api.depends("doc_code", "supplier_id.display_name", "store_id.display_name")
    @api.depends_context("ab_purchase_notice_invoice_label", "lang")
    def _compute_display_name(self):
        if not self.env.context.get("ab_purchase_notice_invoice_label"):
            return super()._compute_display_name()
        for invoice in self:
            parts = (invoice.doc_code, invoice.supplier_id.display_name, invoice.store_id.display_name)
            invoice.display_name = " · ".join(filter(None, parts))

    def copy_data(self, default=None):
        # Suppress delegated accounting values so create initializes a new draft journal.
        default = dict(default or {}, je_header_id=False, is_posted=False, status="prepending", active=True)
        vals_list = super().copy_data(default)
        if "doc_code" not in default:
            for invoice, values in zip(self, vals_list):
                if values is not None:
                    code = re.sub(r"[^A-Za-z0-9-]", "-", invoice.doc_code or "").strip("-")
                    suffix = uuid.uuid4().hex
                    values["doc_code"] = f"{code}-{suffix}" if code else suffix
        return vals_list

    def _uses_store_ledger(self, store):
        return bool(store and 'native_ledger_origin' in store._fields and store.sudo().native_ledger_origin)

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get('branch_receipt_confirmation') or v.get('branch_receipt_key') or (v.get('status', 'prepending') != 'prepending' and
               self._uses_store_ledger(self.env['ab_store'].browse(v.get('store_id')))) for v in vals_list):
            raise ValidationError(_("Confirm physical receipt in the branch Purchase Receipts window."))
        self.browse().check_access("create")
        missing = [
            key for key in ("supplier_id", "doc_code") if any(key not in vals for vals in vals_list)
        ]
        defaults = self.default_get(missing) if missing else {}
        candidates = [
            (vals.get("supplier_id", defaults.get("supplier_id")),
             vals.get("doc_code", defaults.get("doc_code")), 0)
            for vals in vals_list
        ]
        self._lock_and_check_supplier_doc_codes(candidates)
        return super().create(vals_list)

    def _check_store_receipt_editable(self):
        pilot = self.sudo().filtered(lambda doc: self._uses_store_ledger(doc.store_id))
        if pilot:
            pilot._lock_submission_rows(pilot)
            if any(pilot.mapped('branch_receipt_key')):
                raise ValidationError(_("The submitted purchase is locked. Record a correction with a purchase notice."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_branch_receipt(self):
        self._check_store_receipt_editable()

    def write(self, vals):
        financial_fields = {'supplier_id', 'doc_code', 'doc_date', 'store_id', 'line_ids', 'invoice_type',
                            'total_extra_discount', 'total_extra_discount_percentage', 'eplus_total_disc_on_inv',
                            'net_invoice', 'net_tax', 'je_header_id'}
        if financial_fields.intersection(vals):
            self._check_store_receipt_editable()
        if ('branch_receipt_confirmation' in vals or 'branch_receipt_key' in vals or
                (('status' in vals or 'store_id' in vals) and any(r.branch_receipt_key for r in self)) or
                ('status' in vals and any(self._uses_store_ledger(r.store_id) for r in self))):
            raise ValidationError(_("Confirm physical receipt in the branch Purchase Receipts window."))
        if {"supplier_id", "doc_code"}.intersection(vals):
            self.check_access("write")
            candidates = []
            for invoice in self:
                supplier_id = vals.get("supplier_id", invoice.supplier_id.id)
                doc_code = vals.get("doc_code", invoice.doc_code)
                if (supplier_id, doc_code) != (invoice.supplier_id.id, invoice.doc_code):
                    candidates.append((supplier_id, doc_code, invoice.id))
            self._lock_and_check_supplier_doc_codes(candidates)
        return super().write(vals)

    def _branch_receipt_details(self):
        self.ensure_one()
        process = self.env['ab_inventory_process']
        details = []
        for line in self.line_ids.sorted('id'):
            unit = process._store_source_unit(self.store_id, line.source_id)
            details.append({'line_ref': line.id, 'batch': line.source_id.id, 'expiry': fields.Date.to_string(line.exp_date) or False,
                            'product': line.product_id.display_name, 'unit': unit.display_name,
                            'factor': line.basis_unit_factor, 'qty': line.qty, 'bonus': line.bonus})
        return {'key': self.branch_receipt_key, 'invoice': self.doc_code, 'store': self.store_id.code,
                'supplier': self.supplier_id.display_name, 'lines': details}

    def _post_branch_receipt(self, confirmation=None):
        self.ensure_one()
        if not self._uses_store_ledger(self.store_id) or self.status != 'pending' or not self.branch_receipt_key or not self.line_ids:
            raise ValidationError(_("This invoice is unavailable for receipt."))
        for line in self.line_ids:
            self.env['ab_inventory_process'].inventory_write(line, line.qty + line.bonus, self.store_id.id, status='saved')
        values = {'status': 'saved'}
        if confirmation:
            values['branch_receipt_confirmation'] = dict(confirmation, at=fields.Datetime.to_string(fields.Datetime.now()))
        super(AbdinPurchaseHeader, self).write(values)

    status = fields.Selection(
        selection=[
            ("prepending", "PrePending"),
            ("pending", "Pending"),
            ("saved", "Saved"),
            ("rejected", "Rejected")
        ],
        default="prepending",
        index=True,
    )

    invoice_type = fields.Selection(selection=[("medical", "Medical"), ("cosmetics", "Cosmetics"), ("bonus", "Bonus")],
                                    default="medical", required=True)
    line_ids = fields.One2many(comodel_name="ab_purchase_line", inverse_name="header_id", required=True, copy=True)

    # eplus fields
    eplus_serial = fields.Integer(string="External Reference", index=True, readonly=True, copy=False)

    eplus_total_disc_on_inv = fields.Float(string="External Invoice Discount Total", digits=(10, 2), default=0, readonly=True)

    last_update_date = fields.Datetime(index=True, readonly=True, copy=False)

    total_extra_discount = fields.Float(digits=(16, 3),
                                        store=True,
                                        readonly=False,
                                        compute='_compute_total_extra_discount')

    @api.depends('line_ids.disc_tax_no_effect_value', 'eplus_total_disc_on_inv')
    def _compute_total_extra_discount(self):
        for rec in self:
            rec.total_extra_discount = (sum(rec.line_ids.mapped('disc_tax_no_effect_value'))
                                        + rec.eplus_total_disc_on_inv)

    _ab_purchase_header_eplus_serial_unique = models.Constraint('unique(eplus_serial)', 'The external reference must be unique.')

    @api.constrains("doc_code")
    def constrains_ab_purchase_header(self):
        if self.env.context.get('eplus_replication'):
            return

        for rec in self:
            if not self.validate_doc_code(rec.doc_code):
                raise ValidationError(
                    _("The invoice number can contain numbers, letters, or dashes")
                )

    @api.depends("total_cost", "total_extra_discount")
    def compute_total_extra_discount_percentage(self):
        for rec in self:
            total_before_discount = rec.total_cost + rec.total_extra_discount
            rec.total_extra_discount_percentage = (
                rec.total_extra_discount / total_before_discount
                if total_before_discount
                else 0.0
            )

    @api.onchange("total_extra_discount_percentage")
    def _inverse_total_extra_discount_percentage(self):
        for rec in self:
            total_before_discount = rec.total_cost + rec.total_extra_discount
            rec.total_extra_discount = (
                    total_before_discount * rec.total_extra_discount_percentage
            )
            rec.update(
                {
                    "total_extra_discount": total_before_discount
                                            * rec.total_extra_discount_percentage
                }
            )

    @api.depends('status', 'net_invoice')
    def _compute_net_invoice_eq_total_cost(self):
        for rec in self:
            if rec.status == 'prepending' or abs(rec.net_invoice - rec.total_cost) <= 2:
                # set to True if (net_invoice_eq_total_cost=False)
                if not rec.net_invoice_eq_total_cost:
                    rec.net_invoice_eq_total_cost = True
            else:
                # set to False if (net_invoice_eq_total_cost=True)
                if rec.net_invoice_eq_total_cost:
                    rec.net_invoice_eq_total_cost = False

    def validate_doc_code(self, doc_code):
        is_matched = re.match(r"^[a-zA-Z0-9-]+$", doc_code)
        return is_matched

    def _lock_and_check_supplier_doc_codes(self, candidates):
        # The row version forces concurrent saves with older snapshots to retry.
        supplier_ids = sorted({supplier_id for supplier_id, _, _ in candidates if supplier_id})
        self._lock_submission_rows(self.env["ab_supplier"].browse(supplier_ids))
        self._check_supplier_doc_codes(candidates)

    def _check_supplier_doc_codes(self, candidates):
        keys = [
            SQL("(%s, %s, %s)", supplier_id, str(doc_code), invoice_id)
            for supplier_id, doc_code, invoice_id in candidates
            if supplier_id and doc_code is not None and doc_code is not False
        ]
        if not keys:
            return
        # Use the same comparison for drafts, imports, and existing invoices.
        # Only return the presence of a match, including records outside the user's view.
        conflict = self.env.execute_query(SQL(
            """
            WITH candidate(supplier_id, doc_code, invoice_id) AS (VALUES %s),
                 normalized AS (
                     SELECT supplier_id, upper(btrim(doc_code)) AS code, invoice_id FROM candidate
                 )
            SELECT 1
              FROM normalized
             GROUP BY supplier_id, code
            HAVING count(*) > 1
            UNION ALL
            SELECT 1
              FROM normalized AS candidate
              JOIN %s AS invoice ON invoice.supplier_id = candidate.supplier_id
                                AND upper(btrim(invoice.doc_code)) = candidate.code
                                AND invoice.id != candidate.invoice_id
             LIMIT 1
            """,
            SQL(", ").join(keys),
            SQL.identifier(self._table),
            to_flush=[self._fields["supplier_id"], self._fields["doc_code"]],
        ))
        if conflict:
            raise ValidationError(_("This document code is already used for this supplier."))

    @api.onchange("doc_code", "supplier_id")
    def _onchange_doc_code_supplier_id(self):
        for rec in self:
            if not rec.doc_code:
                continue
            rec._check_supplier_doc_codes([(rec.supplier_id.id, rec.doc_code, rec._origin.id or 0)])
            if not rec.validate_doc_code(rec.doc_code):
                raise ValidationError(_("The invoice number can contain numbers, letters, or dashes"))

    # def distribution_extra_discount(self):
    #     for line in self.line_ids:
    #         line.source_id.update(
    #             {
    #                 "extra_discount_percentage": self.total_extra_discount_percentage
    #                                              * 100
    #             }
    #         )
    #     self.total_extra_discount = 0.0

    def _validate_ven_invoice(self):
        self.ensure_one()
        purchase_details = self.line_ids
        if not purchase_details:
            raise UserError(_("Error: No products found on the supplier invoice."))
        for line in purchase_details:
            if line.qty < 0 or line.bonus < 0 or line.qty + line.bonus <= 0:
                raise ValidationError(_("Purchase quantities and bonuses must be nonnegative, with a positive total on every line."))
            if not line.product_id or not line.uom_id or line.uom_id not in line.product_id.uom_ids:
                raise ValidationError(_("Each purchase line must have a product and one of its units of measure."))
            line.source_id._purchase_document_stock_quantity()
        # Retain the existing 0.5 tolerance, compared at the stored precision.
        if float_compare(abs(self.total_cost - self.net_invoice), 0.5, precision_digits=3) > 0:
            raise UserError(
                _(
                    "Error: Net invoice amount does not match the total cost of the products."
                )
            )

        if float_compare(abs(self.total_tax - self.net_tax), 0.5, precision_digits=3) > 0:
            raise UserError(
                _("Error: Net tax amount does not match the total tax of the products.")
            )
        if self.total_cost > self.total_price:
            raise UserError(
                _(
                    "Error: Total cost cannot be equal to or greater than the total selling price of the products."
                )
            )

    # def btn_switch_confirm(self):
    #     for rec in self.line_ids:
    #         rec.confirm = not rec.confirm

    def action_open_pending_inventory(self):
        self.ensure_one()
        self.check_access('read')
        if self.status not in ('pending', 'saved'):
            raise UserError(_("Pending inventory is not available for this invoice yet."))
        domain = (
            fields.Domain('model_ref', '=', self._name)
            & fields.Domain('res_id', '=', self.id)
            & fields.Domain('store_id', 'in', [False, self.store_id.id])
        )
        headers = self.env['ab_inventory_header'].search(domain)
        if not headers:
            raise UserError(_("Pending inventory is not available for this invoice yet."))
        headers.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('ab_inventory.ab_inventory_header_action')
        action.update({
            'name': _("Pending Inventory"),
            'domain': list(domain),
            'target': 'current',
            'views': [(False, 'list'), (False, 'form')],
        })
        if len(headers) == 1:
            action.update({'res_id': headers.id, 'views': [(False, 'form')]})
        return action

    def _log_inventory_receipt(self, body, moves=None):
        self.ensure_one()
        domain = fields.Domain('model_ref', '=', self._name) & fields.Domain('res_id', '=', self.id)
        domain &= fields.Domain('store_id', 'in', [False, self.store_id.id])
        if moves is not None:
            domain &= fields.Domain('id', 'in', moves.mapped('header_id'))
        headers = self.env['ab_inventory_header'].sudo().search(domain)
        if not headers:
            raise UserError(_("Pending inventory is not available for this invoice yet."))
        for header in headers:
            header.with_context(mail_create_nosubscribe=True).message_post(body=plaintext2html(body), subtype_xmlid='mail.mt_note')

    def btn_to_store(self):
        self._check_purchase_approval()
        self.check_access('write')
        moves = self.env['ab_inventory'].search([
            ('model_ref', '=', 'ab_purchase_line'), ('res_id', 'in', self.line_ids.ids),
            ('status', '=', 'pending_main'),
        ])
        for move in moves:
            move.btn_pending_store()

    def btn_submit_inventory(self):
        inventory_mo = self.env["ab_inventory"].sudo()
        self.ensure_one()
        self.check_access('write')
        if self.status != 'prepending':
            raise UserError(_("Only an unsubmitted purchase invoice can be submitted."))
        self._validate_ven_invoice()
        if self._uses_store_ledger(self.store_id):
            process = self.env['ab_inventory_process']
            for line in self.line_ids:
                if line.qty < 0 or line.bonus < 0:
                    raise ValidationError(_("Purchase quantities and bonuses cannot be negative."))
                process._store_source_unit(self.store_id, line.source_id)
                amount = (Decimal(line.source_id._purchase_document_stock_quantity())
                          * Decimal(str(line.basis_box_factor)) / Decimal(str(line.basis_physical_per_box)))
                process._store_amount(line.source_id, amount)
            super(AbdinPurchaseHeader, self).write({'status': 'pending', 'branch_receipt_key': str(uuid.uuid4())})
            return True

        try:

            for rec in self.line_ids:
                inventory_line = inventory_mo.search(
                    [('model_ref', '=', rec._name), ('res_id', '=', rec.id)]
                )
                qty_total = rec.qty + rec.bonus
                store_id = self.store_id.id
                # self.inventory_write(rec, qty_total, store_id)

                if len(inventory_line) == 0:
                    self.inventory_write(rec, qty_total, store_id, inventory_line=None)
                else:
                    self.inventory_write(
                        rec, qty_total, store_id, inventory_line=inventory_line, status='pending_main'
                    )
            self.status = "pending"
            if self.line_ids:
                self._log_inventory_receipt(_('Purchase submitted for receipt.'))
        except ValidationError as ve:
            raise ValidationError(_("%(error)s\nIN INVOICE ID: %(invoice)s.", error=str(ve), invoice=self.id))

    @api.depends("line_ids", "line_ids.line_price", "line_ids.line_cost", "line_ids.line_taxes_value",
                 "line_ids.extra_discount_percentage")
    def compute_totals(self):
        for rec in self:
            rec.total_price = sum(rec.line_price for rec in rec.line_ids)
            rec.total_cost = (sum(rec.line_cost for rec in rec.line_ids) - rec.total_extra_discount)
            rec.total_tax = sum(rec.line_taxes_value for rec in rec.line_ids)
            rec.total_purchase_price = sum(
                rec.line_purchase_price * (1 - rec.extra_discount_percentage / 100) for rec in rec.line_ids)
            rec.number_of_products = sum(rec.qty for rec in rec.line_ids)
            rec.lines_count = self.env['ab_purchase_line'].sudo().search_count([('header_id', '=', rec.id)])

    # def write(self, vals):
    #     self = self.with_context(sudo_confirm=True, from_header=True)
    #     pur_mo = self.env['ab_purchase_header'].sudo()
    #     pur_notice_mo = self.env['ab_purchase_notice_header'].sudo()
    #
    #     res = super().write(vals)
    #     inventory = self.env["ab_inventory"]
    #     for rec in self:
    #         pur_notices = pur_notice_mo.search([('purchase_header_id', '=', rec.id)])
    #         je_headers_notice = pur_notices.mapped('je_header_id')
    #         je_headers_pur = pur_mo.browse(rec.id).je_header_id
    #         je_headers = je_headers_pur | je_headers_notice
    #
    #         if "store_id" in vals:
    #             inventory_lines = inventory.search(
    #                 [("source_id", "=", rec.line_ids.mapped("source_id.id"))]
    #             )
    #             inventory_lines.store_id = rec.store_id.id
    #         if je_headers.mapped('line_ids'):
    #             je_vals = {}
    #             if "supplier_id" in vals:
    #                 pur_notices.update({'supplier_id': rec.supplier_id.id})
    #                 je_vals.update({'costcenter_id': rec.supplier_id.costcenter_id.id})
    #             if "doc_code" in vals:
    #                 je_vals.update({'doc_no': rec.doc_code})
    #             if "store_id" in vals:
    #                 je_vals.update({'store_id': rec.store_id.id})
    #
    #             if je_vals:
    #                 je_headers.line_ids.write(je_vals)
    #
    #     return res
