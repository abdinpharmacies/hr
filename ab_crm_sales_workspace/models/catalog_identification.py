import hashlib
import json

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .customer_streams import _lock_customer_records
from .workspace import _WORKSPACE, normalized_phone


class Customer(models.Model):
    _inherit = 'ab_crm_contacts'

    is_abdine_customer = fields.Boolean(string='Is Abdin customer', compute='_compute_abdin_identification')
    external_reference = fields.Integer(string='Eplus reference', related='catalog_customer_id.eplus_serial', readonly=True, compute_sudo=False)
    ab_customer_code = fields.Char(string='Abdin customer code', related='catalog_customer_id.code', readonly=True, compute_sudo=False)

    @api.depends('catalog_customer_id')
    def _compute_abdin_identification(self):
        for customer in self:
            customer.is_abdine_customer = bool(customer.catalog_customer_id)

    def _directory_data(self):
        return dict(super()._directory_data(), is_abdine_customer=self.is_abdine_customer,
                    external_reference=self.external_reference, ab_customer_code=self.ab_customer_code)


class Identity(models.Model):
    _inherit = 'ab_crm_identity'

    is_abdine_customer = fields.Boolean(related='customer_id.is_abdine_customer', readonly=True, compute_sudo=False)
    external_reference = fields.Integer(related='customer_id.external_reference', readonly=True, compute_sudo=False)
    ab_customer_code = fields.Char(related='customer_id.ab_customer_code', readonly=True, compute_sudo=False)


class Conversation(models.Model):
    _inherit = 'ab_crm_conversation'

    is_abdine_customer = fields.Boolean(related='customer_id.is_abdine_customer', readonly=True, compute_sudo=False)
    external_reference = fields.Integer(related='customer_id.external_reference', readonly=True, compute_sudo=False)
    ab_customer_code = fields.Char(related='customer_id.ab_customer_code', readonly=True, compute_sudo=False)

    def _catalog_selection_scope(self):
        self.ensure_one()
        self._staff_action()
        self._authorize()
        session, stores = self._workspace_scope()
        account = self.messaging_account_id
        account._authorize('read')
        if (not self.active or not self.channel_id.active or not self.external_key
                or not account or not account.active):
            raise UserError(_('Select a conversation to begin.'))
        if account.channel_id != self.channel_id:
            raise AccessError(_('The selected company or branch is not allowed.'))
        return session

    def action_search_abdin_customers(self, query='', offset=0, limit=20):
        self._catalog_selection_scope()
        if (not isinstance(query, str) or len(query) > 200 or type(offset) is not int
                or offset < 0 or type(limit) is not int or not 1 <= limit <= 50):
            raise ValidationError(_('Invalid contact search.'))
        query = query.strip()
        if not query:
            return {'items': [], 'has_more': False}
        domain = ['|', '|', ('name', 'ilike', query), ('mobile_phone', 'ilike', query), ('code', 'ilike', query)]
        if query.isdecimal() and len(query) <= 10 and int(query) <= 2147483647:
            domain = ['|', ('eplus_serial', '=', int(query))] + domain
        customers = self.env['ab_customer'].with_context(active_test=False).search(
            domain, offset=offset, limit=limit + 1, order='name, id')
        return {'items': [self._catalog_selection_row(customer) for customer in customers[:limit]],
                'has_more': len(customers) > limit}

    def _catalog_selection_row(self, customer):
        return {'id': customer.id, 'name': customer.name, 'mobile': customer.mobile_phone or '',
                'code': customer.code or '', 'external_reference': customer.eplus_serial or False,
                'archived': not customer.active}

    def _catalog_selection_preview(self, customer_id):
        session = self._catalog_selection_scope()
        if type(customer_id) is not int or customer_id <= 0:
            raise UserError(_('Select an Abdin customer.'))
        selected = self.env['ab_customer'].with_context(active_test=False).browse(customer_id).exists()
        selected.check_access('read')
        if not selected:
            raise UserError(_('Select an Abdin customer.'))
        identity = self.env['ab_crm_identity'].with_context(active_test=False).search([
            ('messaging_account_id', '=', self.messaging_account_id.id), ('external_key', '=', self.external_key)], limit=1)
        identity._authorize('read')
        customer = self.customer_id or identity.customer_id
        customer._authorize('write')
        if identity and (not identity.active or identity.customer_id != customer):
            raise UserError(_('The customer link changed. Preview it again.'))
        phone = self._verified_sender_phone()
        catalog_phone = normalized_phone(selected.mobile_phone, self.channel_id.country_id.code)
        if not phone or not catalog_phone or phone != catalog_phone:
            raise UserError(_('The selected mobile must match the verified conversation phone.'))
        previous = customer.catalog_customer_id
        if customer and previous != selected:
            other_identity = self.env['ab_crm_identity'].sudo().with_context(active_test=False).search_count([
                ('customer_id', '=', customer.id), ('id', '!=', identity.id)], limit=1)
            other_chat = self.env['ab_crm_conversation'].sudo().with_context(active_test=False).search_count([
                ('customer_id', '=', customer.id), ('id', '!=', self.id)], limit=1)
            if other_identity or other_chat:
                raise UserError(_('This contact is shared with another conversation. Its identification cannot be changed here.'))
        snapshot = {'conversation_id': self.id, 'conversation_version': str(self.write_date), 'channel_id': self.channel_id.id, 'channel_version': str(self.channel_id.write_date), 'account_id': self.messaging_account_id.id, 'account_version': str(self.messaging_account_id.write_date), 'identity_id': identity.id, 'identity_version': str(identity.write_date), 'customer_id': customer.id, 'customer_version': str(customer.write_date), 'previous_catalog_id': previous.id, 'selected_catalog_id': selected.id, 'catalog_version': str(selected.write_date), 'verified_phone': phone, 'catalog_phone': catalog_phone, 'evidence_id': self.contact_evidence_id.id}
        preview = dict(snapshot, customer=self._catalog_selection_row(selected),
                       requires_confirmation=bool(previous and previous != selected),
                       fingerprint=hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest())
        return session, selected, customer, identity, preview

    def action_preview_abdin_customer(self, customer_id):
        return self._catalog_selection_preview(customer_id)[-1]

    def action_confirm_abdin_customer(self, customer_id, fingerprint, replace_confirmed=False):
        with self.env.cr.savepoint():
            session, selected, customer, identity, preview = self._catalog_selection_preview(customer_id)
            for records in (self.messaging_account_id, self.channel_id, self, customer, identity, selected, self.contact_evidence_id):
                _lock_customer_records(records)
                records.invalidate_recordset()
            session, selected, customer, identity, preview = self._catalog_selection_preview(customer_id)
            if not isinstance(fingerprint, str) or preview['fingerprint'] != fingerprint:
                raise UserError(_('The customer link changed. Preview it again.'))
            if preview['requires_confirmation'] and replace_confirmed is not True:
                raise UserError(_('Confirm replacement of the selected Abdin customer.'))
            flag = _WORKSPACE.set(True)
            try:
                if not customer:
                    customer = self.env['ab_crm_contacts'].create({'name': selected.name, 'phone': preview['verified_phone']})
                customer.write({'catalog_customer_id': selected.id})
                if not identity:
                    identity = self.env['ab_crm_identity'].create({'customer_id': customer.id, 'channel_id': self.channel_id.id, 'messaging_account_id': self.messaging_account_id.id, 'external_key': self.external_key})
                if self.customer_id != customer:
                    self.write({'customer_id': customer.id})
            finally:
                _WORKSPACE.reset(flag)
            self.env['ab_crm_workspace_audit'].sudo().create({'conversation_id': self.id, 'customer_id': customer.id, 'user_id': self.env.uid, 'employee_id': session.employee_id.id, 'action': 'manual_catalog_selection', 'values': dict(preview, identity_id=identity.id, replace_confirmed=replace_confirmed is True)})
        return {'is_abdine_customer': customer.is_abdine_customer,
                'external_reference': customer.external_reference, 'ab_customer_code': customer.ab_customer_code}

    def action_review_catalog(self):
        raise UserError(_('Use Select Abdin customer in the chatter.'))
