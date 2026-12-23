from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_compare


_LINE_FIELDS = frozenset({'product_id', 'purchase_uom_id', 'uom_id', 'qty', 'bonus', 'price',
                          'purchase_price', 'extra_discount_percentage', 'taxes_ids', 'exp_date',
                          'line_purchase_price', 'line_cost'})
_TOTALS = ('net_invoice', 'total_cost', 'total_tax')


class _SubmittedEdit:
    def __init__(self, header, lines):
        self.header_id = header.id
        self.user_id = header.env.uid
        self.line_ids = set(lines.ids)
        self.active = True


class PurchaseHeader(models.Model):
    _inherit = 'ab_purchase_header'

    can_edit_submitted_lines = fields.Boolean(compute='_compute_can_edit_submitted_lines')

    def _submitted_edit_role(self):
        return self.env.su or any(self.env.user.has_group(group) for group in (
            'base.group_system', 'ab_purchase.group_ab_purchase_manager',
            'ab_purchase.group_ab_purchase_data_entry'))

    @api.depends('status', 'branch_receipt_key', 'store_id', 'line_ids')
    @api.depends_context('uid')
    def _compute_can_edit_submitted_lines(self):
        eligible = self._origin.line_ids._submitted_editable_lines()
        editable_headers = eligible.header_id
        for header in self:
            header.can_edit_submitted_lines = bool(
                header._origin in editable_headers and header.status == 'pending' and not header.branch_receipt_key
                and not header._uses_store_ledger(header.store_id) and header._submitted_edit_role())

    def _submitted_edit_inventory(self, lines):
        return self.env['ab_inventory'].sudo().search(
            fields.Domain('model_ref', '=', 'ab_purchase_line') & fields.Domain('res_id', 'in', lines.ids))

    def write(self, vals):
        pending = self.filtered(lambda header: header.status != 'prepending')
        fixed = {'supplier_id', 'store_id', 'doc_code', 'doc_date', 'invoice_type', 'net_invoice',
                 'net_tax', 'total_extra_discount', 'total_extra_discount_percentage',
                 'eplus_total_disc_on_inv', 'je_header_id', 'description'}
        for header in pending:
            for name in fixed.intersection(vals):
                current = header[name]
                if header._fields[name].type == 'many2one':
                    current = current.id
                if vals[name] != current:
                    raise ValidationError(_('Submitted invoice header amounts and details cannot be changed.'))
        if 'line_ids' not in vals or not pending:
            return super().write(vals)
        if len(self) != 1:
            raise ValidationError(_('Edit one submitted invoice at a time.'))
        self.check_access('write')
        self._lock_submission_rows(self)
        self.invalidate_recordset(['can_edit_submitted_lines'])
        if not self.can_edit_submitted_lines:
            raise AccessError(_('Only authorized users may edit Pending Main purchase lines.'))
        lines = self.env['ab_purchase_line']
        for command in vals['line_ids']:
            if command[0] in (0, 2):
                raise ValidationError(_('Submitted invoice lines cannot be added or deleted.'))
            if command[0] != 1:
                raise ValidationError(_('Submitted invoice lines cannot be deleted, moved or replaced.'))
            if set(command[2]) - _LINE_FIELDS:
                raise ValidationError(_('Only ordinary purchase line fields may be edited after submission.'))
            line = self.line_ids.filtered(lambda candidate: candidate.id == command[1])
            if not line:
                raise ValidationError(_('The purchase line does not belong to this invoice.'))
            lines |= line
        moves = self._submitted_edit_inventory(lines)
        self._lock_submission_rows(moves)
        lines._check_submitted_line_editable()
        baseline = {name: self[name] for name in _TOTALS}
        token = _SubmittedEdit(self, lines)
        try:
            with self.env.cr.savepoint():
                scoped = self.with_context(_submitted_purchase_edit=token)
                result = super(PurchaseHeader, scoped).write(vals)
                changed = scoped.line_ids.filtered(lambda line: line.id in token.line_ids)
                for line in changed:
                    if line.qty < 0 or line.bonus < 0 or line.qty + line.bonus <= 0:
                        raise ValidationError(_('Purchase quantities and bonuses must be nonnegative, with a positive total on every line.'))
                    line.product_id._purchase_stock_unit(line.uom_id)
                    line.source_id._check_purchase_stock_quantity(line.qty + line.bonus)
                    line.source_id.constrains_price_cost()
                scoped.compute_totals()
                labels = {'net_invoice': _('Net Invoice'), 'total_cost': _('Total Cost'), 'total_tax': _('Total Tax')}
                for name in _TOTALS:
                    if float_compare(baseline[name], scoped[name], precision_digits=3):
                        raise ValidationError(_('%(total)s must remain unchanged after editing submitted lines.', total=labels[name]))
                by_line = scoped._submitted_edit_inventory(changed).grouped('res_id')
                for line in changed:
                    move = by_line.get(line.id)
                    scoped.sudo().inventory_write(line, line.qty + line.bonus, scoped.store_id.id,
                                                  inventory_line=move or None, status='pending_main')
                return result
        finally:
            token.active = False


class PurchaseLine(models.Model):
    _inherit = 'ab_purchase_line'

    can_edit_submitted_line = fields.Boolean(compute='_compute_can_edit_submitted_line')

    def _submitted_edit_active(self):
        token = self.env.context.get('_submitted_purchase_edit')
        return isinstance(token, _SubmittedEdit) and token.active and token.user_id == self.env.uid and all(
            line.header_id.id == token.header_id and line.id in token.line_ids for line in self)

    def _submitted_editable_lines(self):
        moves = self.env['ab_inventory'].sudo().search(fields.Domain('source_id', 'in', self.source_id.ids))
        by_source = moves.grouped('source_id')
        purchases = self.sudo().search(fields.Domain('source_id', 'in', self.source_id.ids)).grouped('source_id')
        notices = self.env['ab_purchase_notice_line'].sudo().search(
            fields.Domain('source_id', 'in', self.source_id.ids)).source_id
        eligible = self.browse()
        for line in self:
            source = line.source_id.sudo()
            stock = by_source.get(source, moves.browse())
            if (line.header_id.status == 'pending' and not line.header_id.branch_receipt_key
                    and len(stock) == 1 and stock.status == 'pending_main'
                    and stock.store_id == line.header_id.store_id and stock.model_ref == 'ab_purchase_line'
                    and stock.res_id == line.id and len(purchases.get(source, self.browse())) == 1
                    and source not in notices):
                eligible |= line
        return eligible

    def _check_submitted_line_editable(self):
        if self - self._submitted_editable_lines():
            raise ValidationError(_('Only lines still in Pending Main inventory may be edited.'))

    @api.depends('header_id.status', 'header_id.branch_receipt_key',
                 'header_id.can_edit_submitted_lines', 'source_id')
    @api.depends_context('uid')
    def _compute_can_edit_submitted_line(self):
        existing = self.filtered(lambda line: line._origin.id)
        eligible = existing._submitted_editable_lines()
        for line in self:
            line.can_edit_submitted_line = bool(line.header_id.can_edit_submitted_lines and line in eligible)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            header = self.env['ab_purchase_header'].browse(vals.get('header_id') or self.env.context.get('default_header_id'))
            if header and header.status != 'prepending':
                raise ValidationError(_('Submitted invoice lines cannot be added or deleted.'))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('header_id'):
            destination = self.env['ab_purchase_header'].browse(vals['header_id'])
            if destination.status != 'prepending':
                raise ValidationError(_('Submitted invoice lines cannot be added or deleted.'))
        submitted = self.filtered(lambda line: line.header_id.status != 'prepending')
        if submitted:
            if not submitted._submitted_edit_active():
                raise ValidationError(_('Save submitted line changes together from the purchase invoice.'))
            if set(vals) - _LINE_FIELDS:
                raise ValidationError(_('Only ordinary purchase line fields may be edited after submission.'))
            if {'product_id', 'purchase_uom_id', 'uom_id'}.intersection(vals):
                for line in self:
                    values = line._purchase_unit_values(vals)
                    if (values['uom_id'] != line.uom_id.id
                            and values.get('product_id', line.product_id.id) == line.product_id.id):
                        unit = self.env['ab_product_uom'].browse(values['uom_id'])
                        ratio = line._price_ratio_to_purchase_unit(unit)
                        values.setdefault('price', line.price * ratio)
                        values.setdefault('purchase_price', line.purchase_price * ratio)
                    source_values = {name: value for name, value in values.items() if line._fields[name].inherited}
                    source = line.source_id.copy(source_values)
                    super(PurchaseLine, line).write({'source_id': source.id})
                    remaining = {name: value for name, value in values.items() if name not in source_values}
                    if remaining:
                        super(PurchaseLine, line).write(remaining)
                return True
        return super().write(vals)

    def unlink(self):
        if any(line.header_id.status != 'prepending' for line in self):
            raise ValidationError(_('Submitted invoice lines cannot be deleted, moved or replaced.'))
        return super().unlink()


class PurchaseSource(models.Model):
    _inherit = 'ab_product_source'

    def write(self, vals):
        lines = self.env['ab_purchase_line'].sudo().search(fields.Domain('source_id', 'in', self.ids))
        submitted = lines.filtered(lambda line: line.header_id.status != 'prepending').with_env(self.env)
        if submitted and not submitted._submitted_edit_active():
            raise ValidationError(_('Save submitted line changes together from the purchase invoice.'))
        if vals.get('product_id') and any(line.product_id.id != vals['product_id'] for line in lines):
            self.check_access('write')
            self.env['ab_product'].browse(vals['product_id'])._check_purchase_allowed()
        return super().write(vals)


class Inventory(models.Model):
    _inherit = 'ab_inventory'

    def _lock_purchase_receipt(self):
        purchase = self.filtered(lambda move: move.model_ref == 'ab_purchase_line')
        if purchase:
            headers = self.env['ab_purchase_line'].sudo().browse(purchase.mapped('res_id')).exists().header_id
            headers._lock_submission_rows(headers)
            headers._lock_submission_rows(purchase)

    def write(self, vals):
        if 'status' in vals:
            self._lock_purchase_receipt()
        result = super().write(vals)
        if 'status' in vals:
            headers = self.env['ab_purchase_line'].sudo().browse(
                self.filtered(lambda move: move.model_ref == 'ab_purchase_line').mapped('res_id')).exists().header_id
            headers.invalidate_recordset(['can_edit_submitted_lines'])
            headers.line_ids.invalidate_recordset(['can_edit_submitted_line'])
        return result

    def btn_pending_store(self):
        self._lock_purchase_receipt()
        return super().btn_pending_store()

    def btn_pending_main(self):
        self._lock_purchase_receipt()
        return super().btn_pending_main()

    def btn_saved_store(self):
        self._lock_purchase_receipt()
        return super().btn_saved_store()
