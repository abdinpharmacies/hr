from collections import defaultdict
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_compare, float_round


class NoticeAmounts(models.Model):
    _inherit = 'ab_purchase_notice_header'

    has_amount_suggestion = fields.Boolean(
        string='Amount Suggestion Available', compute='_compute_notice_amount_suggestion')
    suggested_total = fields.Float(
        string='Suggested Total (Including Tax)', digits=(16, 2), compute='_compute_notice_amount_suggestion')
    suggested_tax = fields.Float(
        string='Suggested Tax', digits=(16, 2), compute='_compute_notice_amount_suggestion')
    amount_suggestion_message = fields.Text(
        string='Amount Review', compute='_compute_notice_amount_suggestion')

    def _notice_reference_lines(self, line):
        domain = fields.Domain('product_id', '=', line.product_id.id)
        if self.purchase_header_id:
            domain &= fields.Domain('header_id', '=', self.purchase_header_id.id)
        else:
            domain &= fields.Domain('header_id.supplier_id', '=', self.supplier_id.id)
        candidates = self.env['ab_purchase_line'].search(domain, order='id')
        exact = candidates.filtered(lambda original: original.source_id == line.source_id)
        return exact or candidates

    def _notice_reference_profile(self, original):
        source = original.source_id
        if not source._has_purchase_stock_basis():
            raise ValueError()
        invoice_lines = original.header_id.line_ids
        invoice_lines.check_access('read')
        values = (source.purchase_price, source.extra_discount_percentage, source.unit_taxes_value,
                  original.disc_tax_no_effect_value, original.header_id.total_extra_discount)
        if not all(isfinite(value) for value in values) or source.extra_discount_percentage > 100:
            raise ValueError()
        if source.purchase_price < 0 or source.unit_taxes_value < 0:
            raise ValueError()
        line_discount = original.disc_tax_no_effect_value
        if line_discount and source.qty <= 0:
            raise ValueError()
        discount_per_paid = line_discount / source.qty if source.qty else 0
        invoice_discount = original.header_id.total_extra_discount - sum(
            invoice_lines.mapped('disc_tax_no_effect_value'))
        paid_base = source.purchase_price * (1 - source.extra_discount_percentage / 100) - discount_per_paid
        if invoice_discount:
            base = sum(item.line_cost - item.line_taxes_value - item.disc_tax_no_effect_value
                       for item in invoice_lines)
            if not isfinite(base) or base <= 0:
                raise ValueError()
            paid_base -= invoice_discount * paid_base / base
        physical_per_unit = float(source._physical_quantity(1))
        if not isfinite(physical_per_unit) or physical_per_unit <= 0 or paid_base < 0:
            raise ValueError()
        return ((paid_base + source.unit_taxes_value) / physical_per_unit,
                source.unit_taxes_value / physical_per_unit)

    def _notice_correction_suggestion(self):
        self.ensure_one()
        total = tax = 0.0
        issues = []
        quantities = defaultdict(lambda: [0.0, 0.0])
        lines = self._notice_lines_to_post()
        for position, line in enumerate(self.line_ids, 1):
            if line not in lines:
                continue
            label = _('Line %(line)s, batch %(batch)s (%(product)s)',
                      line=position, batch=line.source_id.id or '-',
                      product=line.product_id.display_name or '-')
            try:
                source = line.source_id
                if (not source or not source._has_purchase_stock_basis()
                        or not isfinite(line.qty) or line.qty < 0 or line.bonus < 0):
                    raise ValueError()
                candidates = self._notice_reference_lines(line)
                if not candidates:
                    issues.append(_('%(line)s: no readable matching invoice line. Enter or confirm the full notice amounts.',
                                    line=label))
                    continue
                profiles = [(original, self._notice_reference_profile(original)) for original in candidates]
                original, profile = profiles[0]
                if any(float_compare(value, expected, precision_digits=6)
                       for other, prices in profiles[1:] for value, expected in zip(prices, profile)):
                    issues.append(_('%(line)s: matching invoice lines have different prices, discounts or taxes. '
                                    'Enter or confirm the full notice amounts.', line=label))
                    continue
                if len(profiles) > 1:
                    issues.append(_('%(line)s: more than one invoice line matches this batch. '
                                    'Enter or confirm the full notice amounts.', line=label))
                    continue
                paid_quantity = float(source._physical_quantity(line._notice_billed_quantity()))
                bonus_quantity = float(source._physical_quantity(line.bonus))
                total += paid_quantity * profile[0] + bonus_quantity * profile[1]
                tax += (paid_quantity + bonus_quantity) * profile[1]
                original_unit = float(original.source_id._physical_quantity(1))
                quantities[original.id][0] += paid_quantity / original_unit
                quantities[original.id][1] += bonus_quantity / original_unit
            except (AccessError, ValidationError, ValueError, ArithmeticError):
                issues.append(_('%(line)s: the recorded prices or unit conversion cannot be verified. '
                                'Enter or confirm the full notice amounts.', line=label))
        if issues or not lines:
            return {'total': None, 'tax': None, 'issues': issues}
        invoice = self.purchase_header_id
        if invoice and set(quantities) == set(invoice.line_ids.ids):
            complete = all(not float_compare(quantities[item.id][0], item.qty, precision_digits=6)
                           and not float_compare(quantities[item.id][1], item.bonus, precision_digits=6)
                           for item in invoice.line_ids)
            computed = sum(invoice.line_ids.mapped('line_cost')) - invoice.total_extra_discount
            if complete and isfinite(invoice.net_invoice) and abs(invoice.net_invoice - computed) <= 0.5:
                total, tax = invoice.net_invoice, invoice.net_tax
        if not all(isfinite(value) for value in (total, tax)) or not 0 <= tax <= total:
            return {'total': None, 'tax': None, 'issues': [_(
                'The invoice amounts cannot be verified. Enter or confirm the full notice amounts.')]}
        return {'total': float_round(total, precision_digits=2),
                'tax': float_round(tax, precision_digits=2), 'issues': []}

    @api.depends('line_ids.source_id', 'line_ids.qty', 'line_ids.bonus',
                 'line_ids.source_id.basis_box_factor', 'line_ids.source_id.basis_unit_factor',
                 'line_ids.source_id.basis_physical_per_box', 'supplier_id', 'purchase_header_id',
                 'purchase_header_id.line_ids.purchase_price',
                 'purchase_header_id.line_ids.extra_discount_percentage',
                 'purchase_header_id.line_ids.unit_taxes_value',
                 'purchase_header_id.line_ids.disc_tax_no_effect_value',
                 'purchase_header_id.total_extra_discount', 'purchase_header_id.net_invoice',
                 'purchase_header_id.net_tax')
    def _compute_notice_amount_suggestion(self):
        for notice in self:
            suggestion = notice._notice_correction_suggestion()
            notice.has_amount_suggestion = suggestion['total'] is not None
            notice.suggested_total = suggestion['total'] or 0
            notice.suggested_tax = suggestion['tax'] or 0
            notice.amount_suggestion_message = '\n'.join(suggestion['issues'])

    def _notice_prefill_values(self):
        self.ensure_one()
        if (self.status != 'pending' or self.use_corrected_amounts
                or self.corrected_total or self.corrected_tax
                or not self._notice_return_review(self._notice_lines_to_post())[1]):
            return {}
        suggestion = self._notice_correction_suggestion()
        if suggestion['total'] is None:
            return {}
        return {'use_corrected_amounts': True, 'corrected_total': suggestion['total'],
                'corrected_tax': suggestion['tax']}

    def _prefill_notice_amounts(self):
        for notice in self:
            values = notice._notice_prefill_values()
            if values:
                notice.write(values)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._prefill_notice_amounts()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {'line_ids', 'purchase_header_id', 'supplier_id'}.intersection(vals):
            self._prefill_notice_amounts()
        return result

    @api.onchange('line_ids', 'purchase_header_id', 'supplier_id')
    def _onchange_notice_amount_suggestion(self):
        for notice in self:
            values = notice._notice_prefill_values()
            if values:
                notice.update(values)

    def btn_use_suggested_amounts(self):
        self.ensure_one()
        self._check_notice_draft_editable()
        suggestion = self._notice_correction_suggestion()
        if suggestion['total'] is None:
            raise ValidationError(self._notice_amount_error(_(
                'Suggested amounts are unavailable. Enter or confirm the full notice amounts.'), suggestion))
        self.write({'use_corrected_amounts': True, 'corrected_total': suggestion['total'],
                    'corrected_tax': suggestion['tax']})
        return True

    def _notice_amount_error(self, reason, suggestion=None):
        self.ensure_one()
        suggestion = suggestion or self._notice_correction_suggestion()
        message = [reason, _('Entered total: %(total)s; entered tax: %(tax)s.',
                            total=f'{self.corrected_total:.2f}', tax=f'{self.corrected_tax:.2f}')]
        if suggestion['total'] is not None:
            message.append(_('Suggested full total: %(total)s; suggested tax: %(tax)s.',
                             total=f"{suggestion['total']:.2f}", tax=f"{suggestion['tax']:.2f}"))
        else:
            message.extend(suggestion['issues'])
        message.append(_('Enter the full credit amount including tax, not the unit-cost difference.'))
        return '\n'.join(message)

    def _validate_notice_amounts(self):
        self.ensure_one()
        needs_correction = self._notice_return_review(self._notice_lines_to_post())[1]
        reason = None
        if needs_correction and not self.use_corrected_amounts:
            reason = _('Enable corrected amounts and enter or confirm the full notice total and tax.')
        elif self.use_corrected_amounts:
            if not isfinite(self.corrected_total) or not isfinite(self.corrected_tax):
                reason = _('Corrected total and tax must be finite numbers.')
            elif self.corrected_total < 0:
                reason = _('Corrected total must be nonnegative.')
            elif self.corrected_tax < 0 or self.corrected_tax > self.corrected_total:
                reason = _('Corrected tax must be nonnegative and no greater than the corrected total.')
            elif not self.corrected_total and any(
                    line.qty and line.source_id.purchase_price > 0 for line in self._notice_lines_to_post()):
                reason = _('Enter a positive corrected total for a return of paid stock.')
        if reason:
            raise ValidationError(self._notice_amount_error(reason))
