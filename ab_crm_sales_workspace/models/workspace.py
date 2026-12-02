from .timing import message_correlation
from .request_cache import cached_scope, request_cache
from contextvars import ContextVar

import phonenumbers
from psycopg2.errors import UniqueViolation

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, UserError, ValidationError
from odoo.addons.ab_crm_core.models.core import _INTERNAL
from .media import validate_workspace_attachment

_WORKSPACE = ContextVar('ab_crm_workspace', default=False)


def normalized_phone(value, country):
    if not country and not str(value or '').startswith('+'):
        return False
    try:
        number = phonenumbers.parse(value or '', country)
        if phonenumbers.is_valid_number(number):
            return phonenumbers.format_number(
                number, phonenumbers.PhoneNumberFormat.E164
            )
    except phonenumbers.NumberParseException:
        pass
    return False


def display_phone(value, country):
    canonical = normalized_phone(value, country)
    if not canonical:
        return value or ''
    number = phonenumbers.parse(canonical, None)
    if number.country_code == 20:
        return ''.join(filter(str.isdigit, phonenumbers.format_number(
            number, phonenumbers.PhoneNumberFormat.NATIONAL)))
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)


class Scoped(models.AbstractModel):
    _inherit = 'ab_crm_scoped'

    def _staff_action(self):
        if self.env.user.has_group('base.group_system') and not self.env.user.has_group(
            'ab_crm_messaging.group_service'
        ):
            return
        return super()._staff_action()


class Branch(models.Model):
    _inherit = 'ab_crm_branch'

    replica_id = fields.Many2one(
        'ab_replica_db', ondelete='restrict', string='Intake Replica'
    )
    intake_store_id = fields.Many2one(
        related='replica_id.default_sales_store_id', string='Intake Store'
    )


class Account(models.Model):
    _inherit = 'ab_crm_messaging_account'

    @api.constrains('enabled', 'branch_id')
    def _check_workspace_mapping(self):
        for record in self:
            if record.enabled and record.provider == 'telegram':
                branch = record.branch_id.sudo()
                replica = branch.replica_id
                if (
                    not replica.active
                    or not replica.default_sales_store_id
                    or not replica.default_sales_store_id.active
                    or not replica.default_sales_store_id.allow_sale
                    or not replica.allowed_sales_store_ids
                    or replica.default_sales_store_id
                    not in replica.allowed_sales_store_ids
                    or not branch.company_id.country_id
                ):
                    raise ValidationError(
                        _(
                            'Configure the intake replica, default store and company country before activation.'
                        )
                    )


class Identity(models.Model):
    _inherit = 'ab_crm_identity'

    @api.model_create_multi
    def create(self, values_list):
        if not _WORKSPACE.get():
            for values in values_list:
                channel = self.env['ab_crm_channel'].browse(values.get('channel_id'))
                channel.check_access('read')
                if channel.provider == 'telegram':
                    raise AccessError(
                        _('Use the workspace to confirm customer identity.')
                    )
        return super().create(values_list)

    def write(self, values):
        if not _WORKSPACE.get() and any(
            record.channel_id.provider == 'telegram' for record in self
        ):
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().write(values)


class MessagingAPI(models.AbstractModel):
    _inherit = 'ab_crm_messaging_api'

    def _receive_event_extra(self, account, event, message):
        result = super()._receive_event_extra(account, event, message)
        if message.telegram_contact_owned:
            message.conversation_id._resolve_ingested_contact(account, message)
        return result

    def _account(self, account_code, provider_account, *, exclusive=True):
        account = super()._account(account_code, provider_account, exclusive=exclusive)
        account._check_workspace_mapping()
        return account


class Customer(models.Model):
    _inherit = 'ab_crm_customer'

    catalog_customer_id = fields.Many2one(
        'ab_customer', ondelete='restrict', readonly=True
    )

    @api.model_create_multi
    def create(self, values_list):
        if not _WORKSPACE.get() and any(
            v.get('catalog_customer_id') for v in values_list
        ):
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().create(values_list)

    def write(self, values):
        if 'catalog_customer_id' in values and not _WORKSPACE.get():
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().write(values)


class Message(models.Model):
    _inherit = 'ab_crm_message'

    _workspace_incoming_idx = models.Index(
        "(conversation_id, id) WHERE direction = 'in' AND NOT historical")
    _workspace_preview_idx = models.Index('(conversation_id, timeline_at DESC, id DESC)')

    chatter_event_ids = fields.One2many(
        'ab_crm_messaging_event', 'message_id', string='Messaging Events', readonly=True
    )

    def _display_status(self):
        self.ensure_one()
        operation = self.messaging_operation_ids[:1].sudo()
        state = operation.state or self.delivery_state
        status = {
            'draft': 'waiting',
            'queued': 'waiting',
            'approved': 'sending',
            'leased': 'sending',
            'received': 'sending',
            'accepted': 'sent',
            'sent': 'sent',
            'delivered': 'delivered',
            'read': 'read',
            'failed': 'failed',
            'cancelled': 'failed',
            'review': 'uncertain',
            'resolved': 'uncertain',
            'unknown': 'uncertain',
        }.get(state, 'uncertain')
        if self.direction != 'out':
            status = 'received'
        elif operation.attempt > 1:
            if status in ('waiting', 'sending'):
                status = 'retrying'
            elif status == 'failed':
                status = 'retry_failed'
        if self.conversation_id.channel_id.provider != 'whatsapp' and status in (
            'delivered',
            'read',
        ):
            status = 'sent'
        explanation = ''
        if status in ('failed', 'retry_failed'):
            explanation = (
                _('This attachment couldn’t be sent. Choose another file.')
                if operation.sudo().error_code == 'media'
                else _('The message was not sent. Try again when sending is available.')
            )
        elif status == 'uncertain':
            explanation = _(
                'Sending could not be confirmed. Ask a manager to check before sending again.'
            )
        retry = bool(
            self.direction == 'out'
            and operation.state == 'failed'
            and operation.retryable
            and operation.attempt < 3
            and operation.error_code in ('rate_limit', 'unavailable')
            and not operation.provider_reference
            and not self.conversation_id._reply_eligibility()[0]
        )
        return {
            'status': status,
            'explanation': explanation,
            'retry_operation_id': operation.id if retry else False,
            'status_at': fields.Datetime.to_string(
                operation.write_date or self.write_date
            ),
        }

    @api.model_create_multi
    def create(self, values_list):
        if not _INTERNAL.get():
            for values in values_list:
                conversation = self.env['ab_crm_conversation'].browse(
                    values.get('conversation_id')
                )
                conversation.check_access('read')
                if conversation.channel_id.provider == 'telegram':
                    conversation._owned()
        return super().create(values_list)

    def write(self, values):
        if not _INTERNAL.get():
            for conversation in self.conversation_id.filtered(
                lambda record: record.channel_id.provider == 'telegram'
            ):
                conversation._owned()
        return super().write(values)

    def action_approve(self):
        for conversation in self.conversation_id.filtered(
            lambda record: record.channel_id.provider == 'telegram'
        ):
            conversation._owned()
        result = super().action_approve()
        for message in self:
            message.conversation_id._log_workspace_action(
                'reaction' if message.reaction else 'reply', message_id=message.id
            )
        return result


class Operation(models.Model):
    _inherit = 'ab_crm_messaging_operation'

    error_code = fields.Selection(
        groups='ab_crm_core.group_manager,base.group_system,ab_crm_messaging.group_service'
    )
    provider_reference = fields.Char(
        groups='ab_crm_core.group_manager,base.group_system,ab_crm_messaging.group_service'
    )

    history = fields.Json(
        groups='ab_crm_core.group_manager,base.group_system,ab_crm_messaging.group_service'
    )
    review_note = fields.Text(groups='ab_crm_core.group_manager,base.group_system')
    reviewed_by = fields.Many2one(groups='ab_crm_core.group_manager,base.group_system')
    reviewed_at = fields.Datetime(groups='ab_crm_core.group_manager,base.group_system')

    def action_close_review(self, note=None):
        if not self.env.user.has_group(
            'base.group_system'
        ) and not self.env.user.has_group('ab_crm_core.group_manager'):
            raise AccessError(_('Only managers can review uncertain sends.'))
        return super().action_close_review(note)

    def action_cancel_unsent(self, reason):
        for conversation in self.message_id.conversation_id:
            conversation._owned()
        return super().action_cancel_unsent(reason)

    def action_retry(self):
        for operation in self:
            operation.message_id.conversation_id._owned()
            operation.lock_for_update()
            operation.invalidate_recordset()
            if operation.attempt >= 3 or operation.sudo().error_code == 'media':
                raise UserError(_('This message cannot be retried.'))
        result = super().action_retry()
        for operation in self:
            operation.message_id.conversation_id._log_workspace_action(
                'retry_message', message_id=operation.message_id.id
            )
        return result


class Conversation(models.Model):
    _inherit = 'ab_crm_conversation'

    assigned_employee_id = fields.Many2one('ab_hr_employee', readonly=True, copy=False)
    order_ids = fields.One2many('ab_crm_channel_order', 'conversation_id')
    contact_evidence_id = fields.Many2one('ab_crm_message', readonly=True, copy=False)
    catalog_match_state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('matched', 'Matched'),
            ('unmatched', 'No catalog match'),
            ('ambiguous', 'Ambiguous'),
            ('invalid', 'Invalid phone'),
            ('conflict', 'Identity conflict'),
        ],
        default='pending',
        readonly=True,
        copy=False,
    )
    review_catalog_customer_id = fields.Many2one(
        'ab_customer',
        groups='ab_crm_core.group_manager,base.group_system',
        copy=False,
    )
    catalog_candidate_ids = fields.Many2many(
        'ab_customer',
        compute='_compute_catalog_candidates',
        groups='ab_crm_core.group_manager,base.group_system',
    )
    staff_read_ids = fields.One2many(
        'ab_crm_workspace_read',
        'conversation_id',
        readonly=True,
        groups='ab_crm_core.group_manager,base.group_system',
    )
    confirmed_phone = fields.Char(readonly=True, copy=False)
    phone_confirmed_by = fields.Many2one('res.users', readonly=True, copy=False)
    phone_confirmed_at = fields.Datetime(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, values_list):
        protected = {
            'assigned_employee_id',
            'confirmed_phone',
            'phone_confirmed_by',
            'phone_confirmed_at',
            'contact_evidence_id',
            'catalog_match_state',
        }
        if not _WORKSPACE.get() and not _INTERNAL.get():
            for values in values_list:
                channel = self.env['ab_crm_channel'].browse(values.get('channel_id'))
                channel.check_access('read')
                if values.get('customer_id') and channel.provider == 'telegram':
                    raise AccessError(
                        _('Use the workspace to confirm customer identity.')
                    )
        if not _WORKSPACE.get() and any(protected & v.keys() for v in values_list):
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        values_list = (
            [
                dict(
                    v,
                    **{
                        key: ('pending' if key == 'catalog_match_state' else False)
                        for key in protected
                    }
                )
                for v in values_list
            ]
            if not _WORKSPACE.get()
            else values_list
        )
        return super().create(values_list)

    def write(self, values):
        if (
            'customer_id' in values
            and not _WORKSPACE.get()
            and any(record.channel_id.provider == 'telegram' for record in self)
        ):
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        if (
            not _WORKSPACE.get()
            and {
                'assigned_employee_id',
                'confirmed_phone',
                'phone_confirmed_by',
                'phone_confirmed_at',
                'contact_evidence_id',
                'catalog_match_state',
            }
            & values.keys()
        ):
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().write(values)

    def _workspace_actor(self):
        return self.env['ab_crm_chatter_api']._session(
            self.env.context.get('ab_chatter_session_token')
        )

    @cached_scope(ignore_context=('ab_website_target', 'ab_website_channel_targets', 'ab_chatter_v2_serialization'))
    def _workspace_scope(self):
        self.ensure_one()
        self._authorize('read')
        return self.browse()._workspace_branch_scope(self.branch_id)

    @api.model
    @cached_scope(ignore_context=('ab_website_target', 'ab_website_channel_targets', 'ab_chatter_v2_serialization'))
    def _workspace_branch_scope(self, branch):
        session = self._workspace_actor()
        if branch.company_id != session.company_id:
            raise AccessError(_('The selected company or branch is not allowed.'))
        replica = branch.replica_id
        if (
            not replica.active
            or not replica.default_sales_store_id
            or not replica.default_sales_store_id.active
            or not replica.default_sales_store_id.allow_sale
            or not replica.allowed_sales_store_ids
            or replica.default_sales_store_id not in replica.allowed_sales_store_ids
            or not branch.company_id.country_id
        ):
            raise UserError(
                _(
                    'Configure the intake replica, default store and company country before activation.'
                )
            )
        stores = replica.allowed_sales_store_ids.filtered(
            lambda r: r.active and r.allow_sale
        )
        self.env['ab_crm_chatter_api']._branch_scope(session, branch)
        profile = session._get_pos_profile()
        if profile.pos_allowed_store_ids:
            stores &= profile.pos_allowed_store_ids
        user = self.env.user
        if not user.has_group('base.group_system') and not user.has_group(
            'ab_sales.group_ab_sales_manager'
        ):
            departments = user.sudo().ab_department_ids
            user_stores = (
                departments.store_id
                | user.sudo().ab_employee_ids.department_id.store_id
            )
            if user_stores:
                stores &= user_stores
            elif not user.has_group('ab_sales.group_call_center'):
                stores = stores.browse()
        stores.check_access('read')
        if not stores:
            raise AccessError(_('The selected company or branch is not allowed.'))
        return session, stores

    def _owned(self):
        self.ensure_one()
        self._authorize()
        session, stores = self._workspace_scope()
        try:
            self.messaging_account_id._lock_eligibility()
            self.lock_for_update()
        except LockError:
            raise ConcurrencyError(_('The conversation is busy. Please try again.')) from None
        return session, stores

    def action_claim(self):
        self._owned()
        return True

    def _provider_display_name(self):
        return self.telegram_profile_name or self.telegram_username

    def _customer_display_name(self):
        self.ensure_one()
        customer = self.customer_id
        names = [customer.chatter_name, customer.name, customer.catalog_customer_id.name,
                 self._provider_display_name()]
        for name in names:
            if name and name != self.external_key and not name.replace('+', '').replace(' ', '').isdigit():
                return name
        for phone in (customer.chatter_phone, self.confirmed_phone, customer.phone,
                      '+' + self.external_key if self.channel_id.provider == 'whatsapp' else ''):
            value = normalized_phone(phone, self.company_id.country_id.code)
            if value:
                return display_phone(value, self.company_id.country_id.code)
        return _('Unidentified sender')

    def _workspace_visible_domain(self):
        return [('reaction', '=', False),
                ('chatter_event_ids', 'not any', [('event_key', '=like', 'reaction:%')])]

    def _workspace_reactions(self, references):
        groups = self.env['ab_crm_message']._read_group([
            ('conversation_id', '=', self.id), ('reply_reference', 'in', references),
            '|', ('reaction', '!=', False), ('chatter_event_ids.event_key', '=like', 'reaction:%'),
        ], ['reply_reference', 'direction'], ['id:max'])
        return self.env['ab_crm_message'].browse([row[2] for row in groups])

    def _resolve_ingested_contact(self, account, message):
        self.ensure_one()
        if (
            not _INTERNAL.get()
            or account.service_user_id.id != self.env.uid
            or account.company_id not in self.env.companies
            or self.branch_id != account.branch_id
            or self.company_id != account.company_id
            or self.channel_id != account.channel_id
            or message.conversation_id != self
            or not message.telegram_contact_owned
        ):
            raise AccessError(_('The messaging account is not authorized.'))
        phone = normalized_phone(
            message.telegram_phone, self.company_id.country_id.code
        )
        token = _WORKSPACE.set(True)
        try:
            self.write({'contact_evidence_id': message.id})
            if not phone:
                self.write({'catalog_match_state': 'invalid'})
                return
            self.write({'catalog_match_state': 'pending'})
        finally:
            _WORKSPACE.reset(token)

    def _reply_eligibility(self):
        self.ensure_one()
        try:
            self._authorize()
            self._workspace_scope()
        except (AccessError, UserError) as error:
            return 'session_required', str(error)
        if self.channel_id.provider != 'telegram':
            return 'channel_deferred', _('This channel integration is deferred.')
        account = self.messaging_account_id
        if not account:
            return 'account_missing', _('Messaging is disabled for this account.')
        code, reason = account._queue_eligibility(self)
        if code:
            return code, reason
        try:
            account._eligible(self, _('Attachment'))
        except (AccessError, UserError) as error:
            return 'provider_restriction', str(error)
        return False, False

    def _valid_reply_reaction(self, reaction):
        return reaction in ('👍', '❤', '👎')

    def _validate_reply_attachment(self, attachment):
        return validate_workspace_attachment(attachment, self.env._)

    def action_reply(self, body, attachments=None, reply_id=False, reaction=False):
        self._owned()
        code, reason = self._reply_eligibility()
        if code:
            raise UserError(reason)
        self.messaging_account_id._eligible(self, body or _('Attachment'))
        attachments = attachments or []
        if (
            not isinstance(attachments, list)
            or len(attachments) > 4
            or (reaction and (attachments or not self._valid_reply_reaction(reaction)))
        ):
            raise ValidationError(_('Invalid media.'))
        reply = (
            self.env['ab_crm_message'].browse(reply_id).exists()
            if reply_id
            else self.env['ab_crm_message']
        )
        if reply_id and not reply:
            raise AccessError(_('Select a message from this conversation.'))
        if reply:
            reply.check_access('read')
            if reply.conversation_id != self or not reply.provider_reference:
                raise AccessError(_('Select a message from this conversation.'))
        if reaction and not reply:
            raise ValidationError(_('Select a message from this conversation.'))
        for attachment in attachments:
            self._validate_reply_attachment(attachment)
        if attachments and len(body or '') > 1024:
            raise ValidationError(_('Media captions must not exceed 1024 characters.'))
        ids = []
        with self.env.cr.savepoint():
            for attachment in attachments or [None]:
                token = _INTERNAL.set(True)
                try:
                    message = self.env['ab_crm_message'].create(
                        {
                            'conversation_id': self.id,
                            'branch_id': self.branch_id.id,
                            'company_id': self.company_id.id,
                            'direction': 'out',
                            'body': reaction or body or _('Attachment'),
                            'reply_reference': reply.provider_reference or '',
                            'reaction': reaction or '',
                        }
                    )
                    if attachment:
                        self.env['ab_crm_message_media'].sudo().create(
                            {
                                'message_id': message.id,
                                'branch_id': self.branch_id.id,
                                'company_id': self.company_id.id,
                                **{
                                    key: attachment[key]
                                    for key in (
                                        'kind',
                                        'name',
                                        'mimetype',
                                        'size',
                                        'data',
                                    )
                                },
                                'duration': attachment.get('duration', 0),
                                'state': 'ready',
                            }
                        )
                finally:
                    _INTERNAL.reset(token)
                message.action_approve()
                ids.append(message.id)
        return ids[0] if len(ids) == 1 else ids

    @request_cache
    def workspace_send_reply(self, body, attachments=None, reply_id=False):
        queued = self.action_reply(body, attachments=attachments, reply_id=reply_id)
        message_ids = queued if isinstance(queued, list) else [queued]
        return {'message_ids': message_ids, 'detail': self.workspace_detail(message_ids=message_ids)}

    def action_request_contact(self):
        self._owned()
        return super().action_request_contact()

    def _phone_candidates(self, phone):
        session, stores = self._workspace_scope()
        return self._catalog_phone_candidates(phone, stores)

    def _catalog_phone_candidates(self, phone, stores):
        digits = ''.join(c for c in phone if c.isdigit())[-7:]
        pattern = '%' + '%'.join(digits) + '%'
        candidates = self.env['ab_customer'].search(
            [
                ('default_store_id', 'in', stores.ids),
                '|',
                '|',
                ('mobile_phone', 'ilike', pattern),
                ('work_phone', 'ilike', pattern),
                ('delivery_phone', 'ilike', pattern),
            ],
            limit=1001,
        )
        if len(candidates) > 1000:
            raise UserError(
                _('Too many phone candidates. Review the customer catalog first.')
            )
        country = self.company_id.country_id.code
        return candidates.filtered(
            lambda r: phone
            in [
                normalized_phone(r[f], country)
                for f in ('mobile_phone', 'work_phone', 'delivery_phone')
            ]
        )

    def action_identify(self, phone=False, customer_id=False, confirmed=False):
        self._owned()
        contact = self.message_ids.filtered(lambda m: m.telegram_phone)[-1:]
        verified = bool(
            contact
            and contact.telegram_contact_owned
            and (not phone or phone == contact.telegram_phone)
        )
        phone = normalized_phone(
            phone or contact.telegram_phone, self.company_id.country_id.code
        )
        if not phone:
            raise UserError(_('Enter a valid customer phone number.'))
        if not verified and not confirmed:
            raise UserError(
                _('Confirm typed or third-party phone numbers before linking.')
            )
        candidates = self._phone_candidates(phone)
        if candidates and not customer_id:
            return {'candidates': [{'id': r.id, 'name': r.name} for r in candidates]}
        selected = (
            candidates.filtered(lambda r: r.id == customer_id)
            if customer_id
            else candidates.browse()
        )
        if customer_id and not selected:
            raise AccessError(_('Select an authorized matching customer.'))
        return self._link_contact(phone, selected, verified=verified)

    def _link_contact(self, phone, candidates, verified=False):
        self.ensure_one()
        token = _WORKSPACE.set(True)
        try:
            identity = (
                self.env['ab_crm_identity']
                .with_context(active_test=False)
                .search(
                    [
                        ('channel_id', '=', self.channel_id.id),
                        ('external_key', '=', self.external_key),
                    ],
                    limit=1,
                )
            )
            if identity and identity.customer_id.phone != phone:
                self.write({'catalog_match_state': 'conflict'})
                return {'candidates': []}
            selected = candidates if len(candidates) == 1 else candidates.browse()
            customer = identity.customer_id or self.customer_id
            if not customer or customer.phone != phone:
                customer = self.env['ab_crm_customer'].search(
                    [
                        ('branch_id', '=', self.branch_id.id),
                        ('company_id', '=', self.company_id.id),
                        ('phone', '=', phone),
                        ('catalog_customer_id', '=', selected.id),
                    ],
                    limit=1,
                )
            if not customer:
                customer = self.env['ab_crm_customer'].create(
                    {
                        'name': selected.name or phone,
                        'phone': phone,
                        'address': selected.address or False,
                        'catalog_customer_id': selected.id,
                        'branch_id': self.branch_id.id,
                        'company_id': self.company_id.id,
                    }
                )
            elif selected and not customer.catalog_customer_id:
                customer.write(
                    {
                        'catalog_customer_id': selected.id,
                        'name': selected.name,
                        'address': customer.address or selected.address,
                    }
                )
            values = {
                'customer_id': customer.id,
                'catalog_match_state': (
                    'ambiguous'
                    if len(candidates) > 1
                    else 'matched' if selected else 'unmatched'
                ),
            }
            if verified:
                values.update(
                    confirmed_phone=phone,
                    phone_confirmed_by=self.env.uid,
                    phone_confirmed_at=fields.Datetime.now(),
                )
            self.write(values)
            if verified and not identity:
                self.env['ab_crm_identity'].create(
                    {
                        'customer_id': customer.id,
                        'channel_id': self.channel_id.id,
                        'external_key': self.external_key,
                        'branch_id': self.branch_id.id,
                        'company_id': self.company_id.id,
                    }
                )
        finally:
            _WORKSPACE.reset(token)
        return {
            'customer_id': customer.id,
            'phone': phone,
            'candidates': (
                [{'id': record.id, 'name': record.name} for record in candidates]
                if len(candidates) > 1
                else []
            ),
        }

    def _compute_catalog_candidates(self):
        for record in self:
            record._authorize('read')
            stores = record.branch_id.replica_id.allowed_sales_store_ids.filtered(
                lambda store: store.active and store.allow_sale
            )
            record.catalog_candidate_ids = (
                record._catalog_phone_candidates(record.confirmed_phone, stores)
                if record.confirmed_phone
                else self.env['ab_customer']
            )

    def action_review_catalog(self):
        self.ensure_one()
        self._staff_action()
        self._authorize()
        if not self._manager():
            raise AccessError(_('Only CRM managers can review contact matches.'))
        self.messaging_account_id.lock_for_update()
        self.lock_for_update()
        phone = self.confirmed_phone
        if not phone:
            raise UserError(_('A self-shared contact is required for catalog review.'))
        stores = self.branch_id.replica_id.allowed_sales_store_ids.filtered(
            lambda store: store.active and store.allow_sale
        )
        candidates = self._catalog_phone_candidates(phone, stores)
        selected = candidates.filtered(
            lambda record: record == self.review_catalog_customer_id
        )
        if not selected:
            raise AccessError(_('Select an authorized matching customer.'))
        if (
            self.customer_id.catalog_customer_id
            and self.customer_id.catalog_customer_id != selected
        ):
            raise UserError(
                _('This Telegram identity is already linked to another contact.')
            )
        self._link_contact(phone, selected, verified=True)
        return True

    def _log_workspace_action(self, action, message_id=False):
        session, stores = self._workspace_scope()
        self.env['ab_crm_workspace_audit'].sudo().create(
            {
                'conversation_id': self.id,
                'message_id': message_id,
                'branch_id': self.branch_id.id,
                'company_id': session.company_id.id,
                'user_id': self.env.uid,
                'employee_id': session.employee_id.id,
                'action': action,
            }
        )

    def _workspace_streams(self):
        self.ensure_one()
        self._workspace_scope()
        return self

    def workspace_channel(self, conversation_id):
        self.ensure_one()
        self._workspace_scope()
        if type(conversation_id) is not int:
            raise AccessError(_('Select an authorized customer conversation.'))
        destination = self.filtered(lambda record: record.id == conversation_id)
        if not destination or not destination.messaging_account_id:
            raise AccessError(_('Select an authorized customer conversation.'))
        return destination.workspace_detail()

    def _workspace_media(self, media):
        return {
            'id': media.id, 'name': media.name, 'kind': media.kind,
            'state': media.state, 'mimetype': media.mimetype, 'size': media.size,
            'can_preview': media.state == 'ready' and (
                media.mimetype in ('image/jpeg', 'image/png', 'image/webp', 'image/gif', 'application/pdf')
                or media.mimetype.startswith(('audio/', 'video/'))
            ),
        }

    def _workspace_quote(self, message):
        media = message._current_media()
        image = media.filtered(lambda a: a.kind == 'image' and a.state == 'ready')[:1]
        body = message.body
        if media and body in ('Attachment', _('Attachment')):
            body = ''
        return {
            'available': True, 'id': message.id,
            'author': _('You') if message.direction == 'out' else self._customer_display_name(),
            'body': (body or ', '.join(media.mapped('name')) or _('Attachment'))[:160],
            'thumbnail': self._workspace_media(image) if image else False,
            'location': message._location_data(),
        }

    def _workspace_actions(self, message, send_reason):
        reason = send_reason or ('' if message.provider_reference else _('This message has no provider reference.'))
        supported = self.channel_id.provider == 'telegram'
        return {
            'reply': {'enabled': not reason, 'reason': reason},
            'react': {'enabled': not reason and supported, 'reason': reason},
            'reactions': ['👍', '❤', '👎'] if supported else [],
            'edit': {'enabled': False, 'reason': _('Editing sent messages is not supported by this channel.')},
            'delete': {'enabled': False, 'reason': _('Deleting sent messages is not supported by this channel.')},
        }

    def workspace_reply(self, message_id):
        self.ensure_one()
        self._workspace_scope()
        message = self.env['ab_crm_message'].search([
            ('id', '=', message_id), ('conversation_id', '=', self.id),
        ], limit=1)
        if not message:
            return {'available': False}
        detail = self.workspace_detail(through_id=message.id)
        return {'available': True, 'focus_message_id': message.id,
                'messages': detail['messages'], 'has_older': detail['has_older']}

    def workspace_acknowledge(self, message_id):
        self.ensure_one()
        session, stores = self._workspace_scope()
        if type(message_id) is not int:
            raise AccessError(_('Invalid read position.'))
        message = self.env['ab_crm_message'].search([
            ('id', '=', message_id), ('conversation_id', '=', self.id),
        ], limit=1)
        if not message:
            raise AccessError(_('Invalid read position.'))
        self._authorize()
        positions = self.env['ab_crm_workspace_read'].sudo()
        position = positions.search([
            ('conversation_id', '=', self.id), ('user_id', '=', self.env.uid),
            ('employee_id', '=', session.employee_id.id),
        ], limit=1)
        if not position:
            try:
                with self.env.cr.savepoint():
                    position = positions.create({
                        'conversation_id': self.id, 'user_id': self.env.uid,
                        'employee_id': session.employee_id.id, 'last_message_id': message.id,
                    })
                    position.flush_recordset()
            except UniqueViolation as error:
                if error.diag.constraint_name != 'ab_crm_workspace_read_reader_unique':
                    raise
                raise ConcurrencyError('Concurrent read position creation') from None
        elif message.id > position.last_message_id.id:
            if not position.try_lock_for_update(allow_referencing=True):
                raise ConcurrencyError('Concurrent read acknowledgement')
            position.invalidate_recordset(['last_message_id'])
            if message.id > position.last_message_id.id:
                position.write({'last_message_id': message.id})
        self._queue_read_receipt(message, session.employee_id)
        return True

    def workspace_focus(self, message_id):
        self.ensure_one()
        self._workspace_scope()
        message = self.env['ab_crm_message'].browse(message_id).exists()
        message.check_access('read')
        if not message or message.conversation_id != self or message.direction != 'in':
            raise AccessError(_('Select a message from this conversation.'))
        result = self.workspace_detail(through_id=message.id)
        result['focus_message_id'] = message.id
        return result

    def workspace_location_orders(self, message_id):
        self.ensure_one()
        session, stores = self._owned()
        message = self.env['ab_crm_message'].browse(message_id).exists()
        message.check_access('read')
        if (len(message) != 1 or message.conversation_id != self
                or message.direction != 'in' or not message._location_data()
                or message.company_id != self.company_id or message.branch_id != self.branch_id):
            raise AccessError(_('Select an incoming location from this conversation.'))
        return [
            {'id': order.id, 'name': order.display_name}
            for order in self.order_ids
            if order.state == 'draft' and (not order.store_id or order.store_id in stores)
        ]

    def action_new_order(self):
        raise AccessError(_('Legacy chatter orders are read-only. Use Sales to create orders.'))

    def _workspace_inbox_domain(self, query):
        session = self._workspace_actor()
        branches = self.env['ab_crm_chatter_api']._directory_branches(session)
        domain = [
            ('company_id', '=', session.company_id.id),
            ('branch_id', 'in', branches.ids),
        ]
        if query:
            if not isinstance(query, str) or len(query) > 200:
                raise ValidationError(_('Invalid conversation search.'))
            contacts = self.env['ab_crm_customer'].search([
                ('company_id', '=', session.company_id.id), ('branch_id', 'in', branches.ids),
            ]).filtered(lambda contact: contact._matches_directory_query(query))
            domain += [
                '|', ('customer_id', 'in', contacts.ids),
                '|',
                '|',
                '|',
                '|',
                '|',
                '|',
                ('telegram_profile_name', 'ilike', query),
                ('confirmed_phone', 'ilike', query),
                ('name', 'ilike', query),
                ('customer_id.name', 'ilike', query),
                ('customer_id.chatter_name', 'ilike', query),
                ('customer_id.chatter_phone', 'ilike', query),
                '|',
                ('customer_id.phone', 'ilike', query),
                ('customer_id.phone_ids', 'any', [('active', '=', True), ('number', 'ilike', normalized_phone(query, session.company_id.country_id.code) or query)]),
            ]
        return domain

    @api.model
    def workspace_inbox(self, query='', before_id=False):
        session = self._workspace_actor()
        domain = self._workspace_inbox_domain(query)
        if before_id:
            domain.append(('id', '<', int(before_id)))
        conversations = self.search(domain, limit=50, order='id desc')
        return conversations._workspace_inbox_rows(session)

    def _workspace_unread_domain(self, session):
        positions = self.env['ab_crm_workspace_read'].sudo().search([
            ('conversation_id', 'in', self.ids), ('user_id', '=', self.env.uid),
            ('employee_id', '=', session.employee_id.id),
            ('company_id', '=', session.company_id.id),
        ])
        seen = {row.conversation_id.id: row.last_message_id.id or 0 for row in positions}
        buckets = {}
        for cid, message_id in seen.items():
            buckets.setdefault(message_id, []).append(cid)
        unread = fields.Domain('conversation_id', 'in', (self - positions.conversation_id).ids)
        unread |= fields.Domain.OR([
            fields.Domain('conversation_id', 'in', ids) & fields.Domain('id', '>', message_id)
            for message_id, ids in buckets.items()
        ])
        return (unread & fields.Domain('direction', '=', 'in')
                & fields.Domain('historical', '=', False)
                & fields.Domain(self._workspace_visible_domain()))

    def _workspace_unread_metadata(self, session):
        domain = self._workspace_unread_domain(session)
        messages = self.env['ab_crm_message']
        return messages.search(domain, order='id', limit=1).id or False, messages.search_count(domain)

    def _workspace_unread_messages(self, session):
        return self.env['ab_crm_message'].search(self._workspace_unread_domain(session), order='id')

    def _display_destination(self):
        self.ensure_one()
        destination = self.external_key or ''
        if self.channel_id.provider == 'whatsapp' and destination.lstrip('+').isdigit():
            return display_phone('+' + destination.lstrip('+'), self.company_id.country_id.code)
        return destination

    def _workspace_inbox_rows(self, session):
        conversations = self
        groups = self.env['ab_crm_message']._read_group(
            self._workspace_unread_domain(session), ['conversation_id'], ['__count'])
        unread_counts = {conversation.id: count for conversation, count in groups}
        incoming_groups = self.env['ab_crm_message']._read_group(
            fields.Domain('conversation_id', 'in', self.ids)
            & fields.Domain('direction', '=', 'in') & fields.Domain('historical', '=', False)
            & fields.Domain(self._workspace_visible_domain()), ['conversation_id'], ['__count'])
        incoming_ids = {conversation.id for conversation, count in incoming_groups}
        timelines = {}
        if len(conversations) > 1 and all(record.channel_id.provider != 'website' for record in conversations):
            message_model = self.env['ab_crm_message']
            domain = (fields.Domain('conversation_id', 'in', conversations.ids)
                      & fields.Domain(self._workspace_visible_domain()))
            timestamps = message_model._read_group(domain, ['conversation_id'], ['timeline_at:max'])
            latest = fields.Domain.OR([fields.Domain('conversation_id', '=', record.id)
                & fields.Domain('timeline_at', '=', timestamp) for record, timestamp in timestamps])
            latest_ids = message_model._read_group(domain & latest, ['conversation_id'], ['id:max'])
            messages = message_model.browse([message_id for record, message_id in latest_ids])
            timelines = {message.conversation_id.id: message for message in messages}
        result = []
        for record in conversations:
            if timelines:
                timeline = timelines.get(record.id, self.env['ab_crm_message'])
            else:
                domain = fields.Domain('conversation_id', '=', record.id) & fields.Domain(record._workspace_visible_domain())
                timeline = self.env['ab_crm_message'].search(domain, order='timeline_at desc, id desc', limit=1)
            channels = {record.channel_id.provider} if record.id in incoming_ids else set()
            result.append(
                {
                    'id': record.id,
                    'customer_id': record.customer_id.id,
                    'destination': record.external_key,
                    'display_destination': record._display_destination(),
                    'name': record._customer_display_name(),
                    'provider': record.channel_id.provider,
                    'channels': sorted(channels),
                    'preview': timeline.body or '',
                    'unread': unread_counts.get(record.id, 0),
                }
            )
        return result

    def _workspace_stream_unread(self, session):
        counts = self.env['ab_crm_message']._read_group(
            self._workspace_unread_domain(session), ['conversation_id'], ['__count'])
        return {conversation.id: count for conversation, count in counts}

    def _workspace_updates_scope(self, target):
        self._workspace_scope()
        return self

    def _workspace_updates_domain(self):
        return fields.Domain('conversation_id', '=', self.id) & fields.Domain(self._workspace_visible_domain())

    @request_cache
    def workspace_updates(self, after_id=0, visible_ids=None, target=None, combine=False):
        self.ensure_one()
        if (type(after_id) is not int or after_id < 0 or not isinstance(visible_ids, list)
                or len(visible_ids) > 50 or type(combine) is not bool
                or any(type(value) is not int or value <= 0 for value in visible_ids)):
            raise ValidationError(_('Invalid conversation search.'))
        scoped = self._workspace_updates_scope(target)
        options = {'target': scoped.env.context.get('ab_website_target'), 'combine': False} if scoped.channel_id.provider == 'website' else {}
        new = self.env['ab_crm_message'].search(
            scoped._workspace_updates_domain() & fields.Domain('id', '>', after_id), order='id', limit=50)
        requested = list(set(new.ids + visible_ids))
        closure = scoped.channel_id.provider == 'website' and any(new.mapped('website_closure_notice'))
        if len(requested) <= 50 and not closure:
            result = scoped.workspace_detail(message_ids=requested, **options)
            serialized = result['messages']
            result['messages'] = [item for item in serialized if item['id'] in new.ids]
            result['changed_messages'] = [item for item in serialized if item['id'] in visible_ids]
        else:
            result = scoped.workspace_detail(after_id=after_id, **options)
            changed = scoped.workspace_detail(message_ids=visible_ids, **options) if visible_ids else None
            result['changed_messages'] = changed['messages'] if changed else []
        result['message_cursor'] = max(new.ids, default=after_id)
        result['has_more_updates'] = len(new) == 50
        return result

    def _workspace_serialize_messages(self, messages, send_code, send_reason):
        self.ensure_one()
        events = self.env['ab_crm_messaging_event'].search(
            [('message_id', 'in', messages.ids), ('edit_payload', '=', False)]
        )
        timestamps = {event.message_id.id: event.provider_timestamp for event in events}
        references = list(set(messages.mapped('reply_reference')) - {False, ''})
        originals = self.env['ab_crm_message'].search([
            ('conversation_id', '=', self.id),
            ('provider_reference', 'in', references), ('reaction', '=', False),
            ('chatter_event_ids', 'not any', [('event_key', '=like', 'reaction:%')]),
        ], limit=50) if references else self.env['ab_crm_message']
        quotes = {m.provider_reference: self._workspace_quote(m) for m in originals}
        reactions = self._workspace_reactions(list(set(messages.mapped('provider_reference')) - {False, ''}))
        return [
                {
                    'id': m.id,
                    'correlation_id': message_correlation(m),
                    'historical': m.historical,
                    'body': '' if m._current_media() and m.body in ('Attachment', _('Attachment')) else m.body,
                    'edited_at': (m.provider_edit_content or {}).get('date', False),
                    'direction': m.direction,
                    'location': m._location_data(),
                    **m._display_status(),
                    'timestamp': fields.Datetime.to_string(
                        m.original_timestamp or timestamps.get(m.id) or m.create_date
                    ),
                    'phone': m.telegram_phone or '',
                    'owned': m.telegram_contact_owned,
                    'author': _('You') if m.direction == 'out' else self._customer_display_name(),
                    'can_reply': bool(m.provider_reference) and not send_code,
                    'actions': self._workspace_actions(m, send_reason),
                    'quote': quotes.get(m.reply_reference, {'available': False}) if m.reply_reference else False,
                    'reactions': [{'id': r.id, 'target_message_id': m.id, 'reaction': r.reaction, **r._display_status()}
                                  for r in reactions if r.reaction and m.provider_reference and r.reply_reference == m.provider_reference],
                    'is_reply': bool(m.reply_reference),
                    'reaction': m.reaction or '',
                    'media': [
                        self._workspace_media(a)
                        for a in m._current_media()
                    ],
                }
                for m in messages
            ]

    @request_cache
    def workspace_detail(
        self, before_id=False, after_id=False, query='', mark_read=False, message_ids=None, through_id=False
    ):
        self.ensure_one()
        session, stores = self._workspace_scope()
        send_code, send_reason = self._reply_eligibility()
        visible_domain = [('conversation_id', '=', self.id)] + self._workspace_visible_domain()
        domain = list(visible_domain)
        if query:
            domain.append(('body', 'ilike', str(query)[:200]))
        search_domain = list(domain)
        if message_ids is not None:
            if not isinstance(message_ids, list) or len(message_ids) > 50 or any(type(value) is not int or value <= 0 for value in message_ids):
                raise ValidationError(_('Invalid conversation search.'))
            domain.append(('id', 'in', message_ids))
        if before_id or through_id:
            anchor = self.env['ab_crm_message'].search([
                ('id', '=', int(through_id or before_id)), ('conversation_id', '=', self.id),
            ], limit=1)
            if anchor:
                domain += ['|', ('timeline_at', '<', anchor.timeline_at), '&',
                           ('timeline_at', '=', anchor.timeline_at), ('id', '<=' if through_id else '<', anchor.id)]
            else:
                domain.append(('id', '<', int(before_id)))
        if after_id is not False:
            domain.append(('id', '>', int(after_id)))
        messages = (
            self.env['ab_crm_message']
            .search(domain, limit=50, order='id asc' if after_id is not False else 'timeline_at desc, id desc')
            .sorted(lambda m: (m.timeline_at, m.id))
        )
        has_older = bool(
            messages
            and self.env['ab_crm_message'].search_count(
                search_domain + ['|', ('timeline_at', '<', messages[0].timeline_at), '&',
                                 ('timeline_at', '=', messages[0].timeline_at), ('id', '<', messages[0].id)],
                limit=1,
            )
        )
        result = self._workspace_header(session, stores, send_code, send_reason)
        result.update(messages=self._workspace_serialize_messages(messages, send_code, send_reason),
                      has_older=has_older,
                      message_cursor=max(messages.ids, default=after_id) if after_id is not False else self.env['ab_crm_message'].search([
                          ('conversation_id', '=', self.id)], order='id desc', limit=1).id)
        return result

    def _workspace_header(self, session, stores, send_code, send_reason):
        first_unread_id, unread_count = self._workspace_unread_metadata(session)
        streams = self._workspace_streams()
        stream_unread = streams._workspace_stream_unread(session)
        updated = self.env['ab_crm_message'].search([
            ('conversation_id', '=', self.id),
        ], order='write_date desc, id desc', limit=1)
        incoming = self.env['ab_crm_message'].search([
            ('conversation_id', '=', self.id), ('direction', '=', 'in'), ('historical', '=', False),
        ], order='id desc', limit=1)
        outgoing = self.env['ab_crm_message'].search([
            ('conversation_id', '=', self.id), ('direction', '=', 'out'),
        ], order='id desc', limit=1)
        return {
            'id': self.id,
            'candidates': [],
            'can_send': not send_code,
            'send_reason_code': send_code or '',
            'send_reason': send_reason or '',
            'gateway_status': 'unknown',
            'sending_enabled': self.messaging_account_id.outgoing_enabled,
            'capabilities': {
                'media': self.channel_id.provider == 'telegram',
                'reactions': self.channel_id.provider == 'telegram',
                'customer_read': self.channel_id.provider == 'whatsapp'
                and self.messaging_account_id._status_allowed('read'),
                'customer_delivered': self.channel_id.provider == 'whatsapp'
                and self.messaging_account_id._status_allowed('delivered'),
            },
            'last_update_at': fields.Datetime.to_string(updated.write_date),
            'last_incoming_at': fields.Datetime.to_string(self.messaging_last_inbound or incoming.create_date),
            'latest_outgoing_status': outgoing._display_status()['status'] if outgoing else '',
            'first_unread_message_id': first_unread_id,
            'unread_count': unread_count,
            'streams': [
                {'id': r.id, 'provider': r.channel_id.provider, 'unread': stream_unread.get(r.id, 0),
                 'destination': r.external_key, 'display_destination': r._display_destination(),
                 'label': ' · '.join(filter(None, [r.channel_id.name, r.messaging_account_id.name]))}
                for r in streams
            ],
            'name': self._customer_display_name(),
            'contact': dict(self.customer_id._directory_data(), name=self._customer_display_name()) if self.customer_id else False,
            'branch_id': self.branch_id.id,
            'destination': self.external_key,
            'display_destination': self._display_destination(),
            'conversation_label': self.messaging_account_id.name,
            'link_review': not bool(self.customer_id and self.customer_id.active),
            'phone': self.customer_id.primary_phone_id.number
            or self.customer_id.chatter_phone
            or self.confirmed_phone
            or self.customer_id.phone
            or '',
            'owned': True,
            'provider': self.channel_id.provider,
            'stores': [{'id': r.id, 'name': r.name, 'code': r.code} for r in stores],
            'orders': [
                {
                    'id': o.id,
                    'name': o.display_name,
                    'state': o.state,
                    'revision': o.revision,
                    'conversation_id': o.conversation_id.id,
                    'provider': o.conversation_id.channel_id.provider,
                    'store_id': o.store_id.id,
                }
                for o in (self.env['ab_crm_channel_order'] if self.env.context.get('ab_chatter_inbox_only') else self._workspace_orders(streams, stores))
            ],
        }


class ReadPosition(models.Model):
    _name = 'ab_crm_workspace_read'
    _description = 'Conversation Read Position'

    conversation_id = fields.Many2one(
        'ab_crm_conversation', required=True, ondelete='restrict'
    )
    user_id = fields.Many2one(
        'res.users', required=True, default=lambda self: self.env.user
    )
    branch_id = fields.Many2one(related='conversation_id.branch_id', store=True)
    company_id = fields.Many2one(related='conversation_id.company_id', store=True)
    last_message_id = fields.Many2one('ab_crm_message', ondelete='restrict')
    employee_id = fields.Many2one('ab_hr_employee', ondelete='restrict')
    read_at = fields.Datetime(default=fields.Datetime.now, readonly=True)
    _actor_scope_idx = models.Index('(user_id, employee_id, company_id, conversation_id)')
    _reader_unique = models.Constraint(
        'UNIQUE(conversation_id, user_id, employee_id)',
        'Only one read position per user is allowed.',
    )

    @api.model_create_multi
    def create(self, values_list):
        return super().create(
            [dict(values, read_at=fields.Datetime.now()) for values in values_list]
        )

    def write(self, values):
        if values.keys() - {'last_message_id', 'read_at'}:
            raise AccessError(_('Invalid read position.'))
        return super().write(dict(values, read_at=fields.Datetime.now()))

    @api.constrains('conversation_id', 'user_id', 'employee_id', 'last_message_id')
    def _check_reader(self):
        for record in self:
            record.conversation_id._authorize('read')
            session, stores = record.conversation_id._workspace_scope()
            if (
                record.employee_id != session.employee_id
                or record.user_id != self.env.user
                or (
                    record.last_message_id
                    and record.last_message_id.conversation_id != record.conversation_id
                )
            ):
                raise AccessError(_('Invalid read position.'))
