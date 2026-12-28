from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError

from ..models.ab_purchase_je_header_delegate_common import _DRAFT_STATES, _DraftJournal


class AbAccountingJeHeader(models.Model):
    _name = 'ab_accounting_je_header'
    _inherit = ['ab_accounting_je_header']

    @api.model_create_multi
    def create(self, vals_list):
        draft = self.env.context.get('_purchase_draft')
        if not isinstance(draft, _DraftJournal):
            return super().create(vals_list)
        # Never elevate caller-supplied accounting fields or context defaults.
        defaults = self.env[draft.model]._purchase_journal_defaults()
        defaults.update(is_posted=False, is_frozen=False, active=True)
        if (draft.journal_id or len(vals_list) != 1
                or any(key not in defaults or value != defaults[key] for key, value in vals_list[0].items())):
            raise AccessError(_('A purchase draft must use its own new journal entry.'))
        journal = super(AbAccountingJeHeader, self.sudo().with_context({})).create([defaults])
        draft.journal_id = journal.id
        return journal.with_env(self.env)

    def write(self, vals):
        if vals.get('is_posted') and not self.env.su and any(j.res_header_ref in _DRAFT_STATES for j in self):
            self.env['ab_purchase_header']._check_purchase_approval()
        draft = self.env.context.get('_purchase_draft')
        if isinstance(draft, _DraftJournal) and self.ids == [draft.journal_id]:
            if vals == {'res_header_ref': draft.model} or (
                    set(vals) == {'res_header_id'} and vals['res_header_id']
                    and self.env[draft.model].browse(vals['res_header_id']).je_header_id == self):
                return super(AbAccountingJeHeader, self.sudo().with_context({}, sudo_confirm=True)).write(vals)
        return super().write(vals)

    je_eplus_serial = fields.Integer(string="External Journal Entry Reference", compute='_compute_pur_eplus_serial',
                                     search='_search_pur_eplus_serial',
                                     compute_sudo=True)

    def _search_pur_eplus_serial(self, operator, val):
        # if operator not in ['=', '!='] or not isinstance(val, bool):
        #     raise UserError(_('Operation not supported'))

        pur_mo = self.env['ab_purchase_header'].sudo()
        pur_notice_mo = self.env['ab_purchase_notice_header'].sudo()
        je_pur_headers = pur_mo.search([('eplus_serial', operator, val)])
        je_notice_pur_headers = pur_notice_mo.search([('eplus_serial_calc', operator, val)])
        je_headers = je_pur_headers.mapped('je_header_id') | je_notice_pur_headers.mapped('je_header_id')
        return [('id', 'in', je_headers.ids)]

    @api.depends('res_header_ref', 'res_header_id')
    def _compute_pur_eplus_serial(self):
        for rec in self:
            eplus_serial = 0
            if rec.res_header_ref:
                res = self.env[rec.res_header_ref].browse(rec.res_header_id)
                if rec.res_header_ref == 'ab_purchase_header':
                    eplus_serial = res.eplus_serial
                elif rec.res_header_ref == 'ab_purchase_notice_header':
                    eplus_serial = res.eplus_serial_calc
                # else:
                #     eplus_serial =

            rec.je_eplus_serial = eplus_serial


class AbAccountingJeLine(models.Model):
    _name = 'ab_accounting_je_line'
    _inherit = ['ab_accounting_je_line', 'abdin_et.extra_tools']

    je_eplus_serial = fields.Integer(string="External Journal Entry Reference", related='header_id.je_eplus_serial')
    auto_link_claim = fields.Boolean(default=True)
    claim_id = fields.Many2one('ab_purchase_claim', index=True, readonly=True)

    def btn_check_valid_invoice(self):
        msg = self._check_invoice_valid()
        if msg:
            return self.ab_msg(title=_("Not Valid ❌"), message=msg)
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Valid ✔"),
                    'message': _("Valid ✔✔✔"),
                    'type': 'success',  # types: success,warning,danger,info
                    'sticky': True,  # True/False will display for few seconds if false
                },
            }

    def _check_invoice_valid(self, ):
        try:
            msg = ''
            # Get bill details from BeConnect
            supplier_account = self.env.ref('ab_accounting_base.ab_accounting_account_guide_suppliers')

            je_line_mo = self.env['ab_accounting_je_line'].sudo()
            je_lines = je_line_mo.search([
                ('account_id', '=', supplier_account.id),
                ('id', '!=', self.id),
                '|',
                ('je_eplus_serial', '=', self.doc_no),
                '&',
                ('doc_no', '=', self.doc_no),
                ('je_eplus_serial', '=', 0),
            ])

            supplier_lines = je_lines.filtered(lambda line: line.costcenter_id == self.costcenter_id)
            total_prev_balance = sum(line.net_val * -1 for line in supplier_lines)
            if not supplier_lines and je_lines:
                actual_suppliers = je_lines.mapped('costcenter_id')
                msg += _("<br/>Invoice for another supplier %(suppliers)s", suppliers=[(sup.code, sup.name) for sup in actual_suppliers])
            else:
                current_balance = total_prev_balance - self.debit_val + self.credit_val
                if current_balance >= 0.1:
                    msg += _(
                        "<br/>This is a partial payment. <br/>Available payment is %(balance)s",
                        balance=total_prev_balance)
                    # if not (self.explain and self.explain.find(self.costcenter_id.code) != -1):
                    # msg += _(
                    #     f"<br/>This is a partial payment, write vendor code "
                    #     f"{self.costcenter_id.code} "
                    #     f"in Explain to confirm!"
                    #     f"<br/>Available payment is {(total_jes - self.net_val) * -1}")
                elif current_balance <= -0.1:
                    msg += _("<br/>Entered value more than available payment, available payment =%(balance)s", balance=total_prev_balance)
                if any(line.claim_id for line in supplier_lines):
                    claims = [claim.id for claim in supplier_lines.mapped('claim_id') if claim]
                    msg += _("<br/>Invoice already closed in claim(s): %(claims)s", claims=claims)
                if total_prev_balance < 0.1:
                    msg += _('<br/>Previous Balance is less than 0.1 LE, may be this bill is fully returned!')
                all_supplier_lines = je_line_mo.search([
                    ('account_id', '=', supplier_account.id),
                    ('costcenter_id', '=', self.costcenter_id.id),
                ])

                total_supplier_balance = round(sum(line.net_val * -1 for line in all_supplier_lines), 2)
                if total_supplier_balance < 0.1:
                    msg += _("<br/>Supplier Balance is not enough. <br/>... Previous Balance is: %(balance)s",
                             balance=total_supplier_balance + self.net_val)
        except Exception as ex:
            raise UserError(_("Unknown Error (%(error)s)", error=repr(ex)))

        return msg

    def btn_unlink_claim_id(self):
        if self.claim_id:
            self.claim_id = False

    def unlink(self):
        # if rec.claim_id:
        #     raise ValidationError(_("JE is linked with Claim id %s" % rec.claim_id.id))
        # if rec.res_header_ref:
        #     raise ValidationError(_("JE is linked with id %s" % rec.claim_id.id))
        res = super().unlink()
        return res

    @api.constrains('claim_id', 'costcenter_id', 'account_id')
    def _constrains_je_line_claim(self):
        for rec in self:
            if rec.claim_id:
                # account must be 'supplier_account', and costcenter must be 'claim_costcenter'
                if rec.costcenter_id != rec.claim_id.costcenter_id and rec.account_id != rec.claim_id.account_id.id:
                    raise ValidationError(
                        _("Error in Claim-%(claim)s:\nAccount Must Be Supplier Account %(account)s, "
                          "\nand costcenter must be 'Claim Costcenter' %(costcenter)s",
                          claim=rec.claim_id.id, account=rec.account_id.name, costcenter=rec.costcenter_id.name))


class AbAccountingJeLineQry(models.Model):
    _name = 'ab_accounting_je_line_qry'
    _inherit = 'ab_accounting_je_line_qry'

    eplus_serial = fields.Integer(string="External Reference", related='header_id.je_eplus_serial')
    claim_id = fields.Many2one(related='je_line_id.claim_id')
