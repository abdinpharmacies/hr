from odoo import api, fields, models, _
from odoo.exceptions import AccessError
from odoo.tools import SQL, LazyTranslate

_lt = LazyTranslate(__name__)

MODEL_MAP = {
    'ab_purchase_header': _lt('PURCHASE'),
    'ab_purchase_notice_header': _lt('NOTICE'),
    'ab_purchase_ob_header': _lt('OPENING BALANCE'),
    'ab_purchase_claim': _lt('CLAIM'),
}

_DRAFT_STATES = {'ab_purchase_header': 'prepending', 'ab_purchase_notice_header': 'pending'}


class _DraftJournal:
    """Limit the delegate's journal setup to the single header created for this draft."""

    def __init__(self, model):
        self.model = model
        self.journal_id = None


class AbPurchaseAccountingCommon(models.AbstractModel):
    _inherits = {'ab_accounting_je_header': 'je_header_id'}
    _name = 'ab_purchase_je_header_delegate_common'
    _inherit = ['ab_accounting_je_header_delegate_common']
    _description = 'ab_purchase_je_header_delegate_common'

    je_header_id = fields.Many2one('ab_accounting_je_header',
                                   delegate=True,
                                   ondelete='cascade', required=True, index=True)

    def _create_one_ab_accounting_accountingheadercommon(self, values):
        draft = _DRAFT_STATES.get(self._name)
        if not draft or self.env.su:
            return super()._create_one_ab_accounting_accountingheadercommon(values)
        context = self.env.context
        if (values.get('status', context.get('default_status', draft)) != draft
                or values.get('is_posted', context.get('default_is_posted'))):
            self._check_purchase_approval()
            return super()._create_one_ab_accounting_accountingheadercommon(values)
        if values.get('je_header_id', context.get('default_je_header_id')):
            raise AccessError(_('A purchase draft must use its own new journal entry.'))
        if self.env['ab_accounting_je_header'].has_access('create'):
            return super()._create_one_ab_accounting_accountingheadercommon(values)
        self.check_access('create')
        # Keep the purchase, lines and record rules under the caller's permissions.
        scoped = self.with_context(_purchase_draft=_DraftJournal(self._name))
        record = super(AbPurchaseAccountingCommon, scoped)._create_one_ab_accounting_accountingheadercommon(values)
        return record.with_env(self.env)

    def _post_purchase_journal(self, lines):
        """Keep automatic entries under their creator, but authorize the submitter."""
        self.ensure_one()
        journal = self.sudo().with_context({}).je_header_id
        # Accounting requires the header creator to create the lines and post.
        creator = journal.with_user(journal.create_uid).sudo()
        creator.write({'line_ids': lines})
        # Account permissions are computed per user but cached across environments.
        journal.line_ids.account_id.invalidate_recordset(['allow_account', 'own_account'])
        journal._check_validation()
        creator.write({'is_posted': True})
        journal.sudo_confirm_all_je()

    def _lock_submission_rows(self, records):
        """Serialize submissions, including under PostgreSQL repeatable-read.

        The no-op update creates a new row version: a concurrent transaction
        with an older snapshot must retry before evaluating stock availability.
        No business values or inventory quantities are changed here.
        """
        if not records:
            return
        records.flush_recordset()
        records.env.cr.execute(SQL(
            "SELECT id FROM %s WHERE id IN %s ORDER BY id FOR UPDATE",
            SQL.identifier(records._table), tuple(records.ids),
        ))
        records.env.cr.execute(SQL(
            "UPDATE %s SET write_date = write_date WHERE id IN %s",
            SQL.identifier(records._table), tuple(records.ids),
        ))
        records.invalidate_recordset()

    def _purchase_journal_defaults(self):
        ref = self.env.ref
        if self._name == 'ab_purchase_ob_header':
            account_id = ref('ab_accounting_base.ab_accounting_account_guide_inventory').id
        else:
            account_id = ref('ab_accounting_base.ab_accounting_account_guide_suppliers').id
        return dict(
            account_id=account_id,
            doctype_id=ref('ab_accounting.ab_accounting_doctype_auto_je').id,
            res_header_id=self.id,
            res_header_ref=self._name,
        )

    @api.model
    def default_get(self, default_fields):
        rec = super().default_get(default_fields)
        rec.update(self._purchase_journal_defaults())
        return rec

    def name_get(self):
        res = []
        for rec in self:
            model = MODEL_MAP.get(rec._name, 'UNKNOWN')

            res.append((rec.id, f"{model} - {rec.id}"))
        return res

    @api.depends_context('lang')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    def write(self, vals):
        if self._name in _DRAFT_STATES and not self.env.su:
            if vals.get('is_posted') or ('status' in vals and any(r.status != vals['status'] for r in self)):
                self._check_purchase_approval()
            if 'je_header_id' in vals and any(r.je_header_id.id != vals['je_header_id'] for r in self):
                raise AccessError(_('A purchase draft must use its own new journal entry.'))
        self = self.with_context(from_header=True)
        res = super().write(vals)
        if self._name == 'ab_purchase_header':
            self = self.with_context(sudo_confirm=True)
            pur_notice_mo = self.env['ab_purchase_notice_header'].sudo()
            self._override_pur_write(pur_notice_mo, vals)
        elif self._name == 'ab_purchase_notice_header':
            self = self.with_context(sudo_confirm=True)
            self._override_pur_notice_write(vals)
        elif self._name == 'ab_purchase_claim':
            self._override_claim_write()

        return res

    def _override_pur_notice_write(self, vals):
        self = self.sudo()
        for rec in self:
            if rec.je_header_id.mapped('line_ids'):
                je_vals = {}
                if "supplier_id" in vals:
                    je_vals.update({'costcenter_id': rec.supplier_id.costcenter_id.id})
                if "doc_code" in vals:
                    je_vals.update({'doc_no': rec.doc_code})
                if "doc_date" in vals:
                    je_vals.update({'due_date': rec.doc_date})
                if "store_id" in vals:
                    je_vals.update({'store_id': rec.store_id.id})

                if je_vals:
                    rec.je_header_id.sudo().line_ids.write(je_vals)

    def _override_pur_write(self, pur_notice_mo, vals):
        self = self.sudo()
        for rec in self:
            pur_notices = pur_notice_mo.search([('purchase_header_id', '=', rec.id)])
            je_headers_notice = pur_notices.mapped('je_header_id')
            # je_headers_pur = pur_mo.browse(rec.id).je_header_id
            je_headers = rec.je_header_id | je_headers_notice

            # if "store_id" in vals:
            #     inventory_lines = inventory.search(
            #         [("source_id", "=", rec.line_ids.mapped("source_id.id"))]
            #     )
            #     inventory_lines.store_id = rec.store_id.id
            if je_headers.mapped('line_ids'):
                je_vals = {}
                if "supplier_id" in vals:
                    pur_notices.update({'supplier_id': rec.supplier_id.id})
                    je_vals.update({'costcenter_id': rec.supplier_id.costcenter_id.id})
                if "doc_code" in vals:
                    je_vals.update({'doc_no': rec.doc_code})
                if "store_id" in vals:
                    je_vals.update({'store_id': rec.store_id.id})

                if je_vals:
                    je_headers.sudo().line_ids.write(je_vals)

                # Only change due_date of je_header_id of ab_purchase_header (exclude notices)
                if "doc_date" in vals:
                    rec.je_header_id.line_ids.sudo().write({'due_date': rec.doc_date})

    def _override_claim_write(self):
        self = self.sudo()
        for rec in self:
            supplier_account = rec.account_id

            lines_updates = []
            for line in rec.je_header_id.line_ids:
                if line.is_confirmed:
                    continue

                line_vals = {}
                if line.costcenter_id != rec.costcenter_id:
                    line_vals.update({'costcenter_id': rec.costcenter_id})

                if ((not line.claim_id)
                        and (line.account_id == supplier_account)
                        and line.auto_link_claim
                ):
                    line_vals.update({'claim_id': rec.id})
                if line.account_id != supplier_account:
                    if line.claim_id:
                        line_vals.update({'claim_id': False})
                # @todo remove hard coded stor_id
                if line.doc_no != f'CLAIM-{rec.id}':
                    line_vals.update({'doc_no': f'CLAIM-{rec.id}'})
                if not line.store_id:
                    line_vals.update({'store_id': 78})
                if not line.explain:
                    line_vals.update({'explain': rec.description})
                lines_updates.append((1, line.id, line_vals))

            rec.je_header_id.sudo().write({'line_ids': [upd for upd in lines_updates]})
