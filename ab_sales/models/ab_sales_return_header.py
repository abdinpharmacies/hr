# -*- coding: utf-8 -*-
import math

from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
_RETURN_WORKFLOW = object()


class AbdinSalesReturnHeader(models.Model):
    _name = 'ab_sales_return_header'
    _description = 'Sales Return Header'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'id'
    _order = 'id desc'

    origin_header_id = fields.Integer(string="Original Sale ID", index=True)
    origin_eplus_serial = fields.Integer(
        string="Invoice Number",
        readonly=True,
        default=False,
        help="Original external invoice reference, retained for audit.",
    )

    store_id = fields.Many2one(
        'ab_store', required=True,
        domain=lambda self: self._get_allowed_store_domain(),
        default=lambda self: self._default_sales_store_id(),
    )

    sto_eplus_serial = fields.Integer(
        string="Store",
        related='store_id.eplus_serial',
        store=True,
        readonly=True,
    )

    @api.model
    def _get_allowed_store_domain(self):
        domain = [("allow_sale", "=", True)]
        store_ids = self.env['ab_sales_header']._get_allowed_store_ids()
        if store_ids:
            domain.append(("id", "in", store_ids))
        return domain

    @api.model
    def _default_sales_store_id(self):
        default_store_id = self.env['ab_sales_header']._get_default_store_id()
        return default_store_id

    # Document status.
    status = fields.Selection(
        selection=[('prepending', 'PrePending'),
                   ('unknown', 'Unknown'),
                   ('rejected', 'Rejected'),
                   ('pending', 'Pending'),
                   ('saved', 'Saved')],
        default='prepending')

    return_client_token = fields.Char(readonly=True, index=True, copy=False)
    push_message = fields.Text(readonly=True, copy=False)
    replication_posted = fields.Boolean(readonly=True, copy=False)

    _uniq_return_client_token = models.Constraint(
        'UNIQUE(return_client_token)', 'Return submission token must be unique.',
    )

    def _return_internal(self):
        return self.env.context.get('_ab_sales_return_workflow') is _RETURN_WORKFLOW

    def _return_records(self):
        return self.with_context(_ab_sales_return_workflow=_RETURN_WORKFLOW)

    def _write_return_state(self, values):
        return self._return_records().write(values)

    def _lock_return(self):
        if not self:
            return
        self.check_access('write')
        self.flush_recordset()
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute(
                    'SELECT id FROM ab_sales_return_header WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT',
                    (tuple(sorted(self.ids)),),
                )
        except Exception as exc:
            raise UserError(_('This return is being submitted by another process. Please retry in a moment.')) from exc
        self.invalidate_recordset()

    def _check_return_edit(self):
        self._check_return_store()
        self._lock_return()
        if any(rec.status != 'prepending' for rec in self):
            raise UserError(_('This return is locked. Use Retry to resolve an uncertain submission.'))

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            origin = vals.get('origin_header_id', self.env.context.get('default_origin_header_id'))
            vals['origin_eplus_serial'] = False
            if origin:
                sale = self.env['ab_sales_header'].browse(origin).exists()
                sale.check_access('read')
                vals['origin_eplus_serial'] = sale.eplus_serial or False
        if not self._return_internal():
            for vals in vals_list:
                if (vals.get('return_client_token') or vals.get('sales_return_id')
                        or vals.get('f_transaction_id') or vals.get('replication_posted')
                        or vals.get('status', 'prepending') != 'prepending'):
                    raise UserError(_('Return submission identity and state cannot be changed manually.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'origin_eplus_serial' in vals:
            raise UserError(_('Return submission identity and state cannot be changed manually.'))
        if 'origin_header_id' in vals:
            sale = self.env['ab_sales_header'].browse(vals['origin_header_id']).exists()
            sale.check_access('read')
            vals = dict(vals, origin_eplus_serial=sale.eplus_serial or False)
        if not self._return_internal():
            self._check_return_edit()
            protected = {'return_client_token', 'sales_return_id', 'f_transaction_id',
                         'status', 'push_message', 'replication_posted'}
            if protected.intersection(vals):
                raise UserError(_('Return submission identity and state cannot be changed manually.'))
            for rec in self:
                if (rec.return_client_token or rec.status != 'prepending' or rec.line_ids) and (
                    ('store_id' in vals and vals['store_id'] != rec.store_id.id)
                    or ('origin_header_id' in vals and vals['origin_header_id'] != rec.origin_header_id)
                ):
                    raise UserError(_('Return submission identity and state cannot be changed manually.'))
        return super().write(vals)

    @api.constrains('origin_header_id', 'store_id')
    def _check_origin_sale_store(self):
        for rec in self:
            if rec.origin_header_id and not rec._origin_sale():
                raise ValidationError(_('Return invoice does not match the store.'))

    def _origin_sale(self):
        self.ensure_one()
        return self.env['ab_sales_header'].search(
            fields.Domain('id', '=', self.origin_header_id) & fields.Domain('store_id', '=', self.store_id.id),
            limit=1,
        ) if self.origin_header_id else self.env['ab_sales_header']

    def copy(self, default=None):
        if any(rec.return_client_token or rec.status != 'prepending' for rec in self):
            raise UserError(_('Attempted returns cannot be copied.'))
        return super().copy(default=default)

    def unlink(self):
        self._lock_return()
        if any(rec.return_client_token or rec.status != 'prepending' for rec in self):
            raise UserError(_('Attempted returns cannot be deleted.'))
        return super().unlink()

    line_ids = fields.One2many(
        'ab_sales_return_line',
        'header_id',
        string="Return Lines",
    )

    total_return_qty = fields.Float(
        string="Total Qty",
        compute='_compute_totals',
        store=True,
    )
    total_return_value = fields.Float(
        string="Total Value",
        compute='_compute_totals',
        store=True,
    )

    # SQL output ids captured after posting.
    sales_return_id = fields.Integer(
        string="sales_return ID (sr_id)"
    )
    f_transaction_id = fields.Integer(
        string="F-Transaction_Header ID (fh_id)",
        help="Primary key from F_Transaction_Header table."
    )

    total_sales_net = fields.Float(readonly=True)

    notes = fields.Text(string="Notes")

    @api.depends('line_ids.qty', 'line_ids.sell_price', 'line_ids.max_returnable_qty', 'total_sales_net')
    def _compute_totals(self):
        for rec in self:
            qty = 0.0
            val = 0.0
            for line in rec.line_ids:
                qty += line.qty or 0.0
                val += (line.qty or 0.0) * (line.sell_price or 0.0)
            rec.total_return_qty = qty
            if rec._is_total_return_invoice():
                rec.total_return_value = float(rec.total_sales_net or 0.0)
            else:
                rec.total_return_value = val

    def _is_total_return_invoice(self):
        self.ensure_one()
        if not self.line_ids:
            return False
        return all(
            math.isclose(
                float(line.qty or 0.0),
                float(line.max_returnable_qty or 0.0),
                rel_tol=0.0,
                abs_tol=1e-4,
            )
            for line in self.line_ids
        )

    def _validate_invoice_return_window(self, sth_id, sec_insert_date=None):
        """Validate current invoice age against current replica return policy using Odoo create_date."""
        self.ensure_one()
        replica_db = self.env["ab_replica_db"].sudo().get_current_from_config()
        if replica_db and replica_db._is_invoice_excluded_from_return_window(sth_id):
            return

        allowed_days = max(1, int((replica_db.return_allowed_days if replica_db else 14) or 14))
        source_header = self._origin_sale()

        now_date = fields.Datetime.context_timestamp(self, fields.Datetime.now()).date()
        if sec_insert_date:
            invoice_date = fields.Datetime.context_timestamp(self, sec_insert_date).date()
        else:
            if not source_header or not source_header.create_date:
                raise UserError(_("Source invoice was not found in Odoo; cannot validate return period."))

            invoice_date = fields.Datetime.context_timestamp(self, source_header.create_date).date()

        invoice_age_days = max((now_date - invoice_date).days, 0)
        if invoice_age_days > allowed_days:
            raise UserError(
                _(
                    "Return not allowed. Invoice age (%s days) exceeded allowed return period (%s days)."
                ) % (invoice_age_days, allowed_days)
            )

    @staticmethod
    def _find_uom_by_factor(product, factor, preferred_uom_id=False):
        if not product:
            return False
        if preferred_uom_id:
            preferred = product.env["ab_product_uom"].browse(int(preferred_uom_id)).exists()
            if preferred and preferred.category_id == product.uom_category_id:
                return preferred
        if not product.uom_category_id:
            return product.uom_id
        candidates = product.env["ab_product_uom"].search([("category_id", "=", product.uom_category_id.id)])
        if not candidates:
            return product.uom_id
        if factor and factor > 0:
            for uom in candidates:
                if math.isclose(float(uom.factor or 0.0), float(factor), rel_tol=0.0, abs_tol=1e-5):
                    return uom
        return product.uom_id or candidates[:1]

    @staticmethod
    def _to_display_qty(qty_source, source_factor, target_factor):
        source_factor = float(source_factor or 1.0) or 1.0
        target_factor = float(target_factor or 1.0) or 1.0
        return float(qty_source or 0.0) * source_factor / target_factor

    @staticmethod
    def _to_display_price(price_source, source_factor, target_factor):
        source_factor = float(source_factor or 1.0) or 1.0
        target_factor = float(target_factor or 1.0) or 1.0
        return float(price_source or 0.0) * target_factor / source_factor

    def action_clear_lines(self):
        self._check_return_edit()
        self.line_ids.unlink()

    def action_total_return_invoice(self):
        self.ensure_one()
        self._check_return_edit()
        if not self.line_ids:
            self.action_load_lines()
        for line in self.line_ids:
            line.write({
                'qty_str': line._fmt_qty(line.max_returnable_qty or 0.0),
            })
        self._compute_totals()
        return True
