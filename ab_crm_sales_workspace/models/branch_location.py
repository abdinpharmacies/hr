import re
from uuid import UUID, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.ab_crm_core.models.core import _INTERNAL
from odoo.addons.ab_crm_messaging.models.messaging import _MUTATION
from odoo.addons.ab_crm_messaging.models.location import validate_location


def require_manager(env):
    user = env.user
    if (
        user.share
        or user.has_group('ab_crm_messaging.group_service')
        or not (
            user.has_group('base.group_system')
            or user.has_group('ab_crm_core.group_manager')
        )
    ):
        raise AccessError(env._('Branch configuration requires a manager.'))


class BranchLocation(models.Model):
    _name = 'ab_crm_branch_location'
    _description = 'Public Branch Location'
    _order = 'region, name, id'

    company_id = fields.Many2one(
        'res.company', required=True, default_export_compatible=True,
        default=lambda self: self.env.company, ondelete='restrict',
    )
    store_id = fields.Many2one(
        'ab_store', required=True, ondelete='restrict', default_export_compatible=True,
    )
    name = fields.Char(
        required=True, size=256, string='English Name', default_export_compatible=True,
    )
    name_ar = fields.Char(size=256, string='Arabic Name', default_export_compatible=True)
    address = fields.Text(
        required=True, string='English Address', default_export_compatible=True,
    )
    address_ar = fields.Text(string='Arabic Address', default_export_compatible=True)
    region = fields.Char(required=True, default_export_compatible=True)
    latitude = fields.Float(required=True, digits=(12, 8), default_export_compatible=True)
    longitude = fields.Float(required=True, digits=(12, 8), default_export_compatible=True)
    hotline = fields.Char(
        string='Shared Hotline', default='19063', default_export_compatible=True,
    )
    active = fields.Boolean(default=True, default_export_compatible=True)
    revision = fields.Integer(default=1, readonly=True, copy=False)

    _store_unique = models.Constraint(
        'UNIQUE(company_id, store_id)',
        'Only one branch profile per company and store is allowed.',
    )

    @api.model_create_multi
    def create(self, values_list):
        require_manager(self.env)
        for values in values_list:
            if 'revision' in values:
                raise AccessError(_('Branch revision is managed automatically.'))
            if 'latitude' not in values or 'longitude' not in values:
                raise ValidationError(_('Coordinates are required.'))
            validate_location({key: values[key] for key in ('latitude', 'longitude')})
        return super().create([dict(values, revision=1) for values in values_list])

    def write(self, values):
        require_manager(self.env)
        self.check_access('write')
        if 'revision' in values:
            raise AccessError(_('Branch revision is managed automatically.'))
        mapping = {'store_id', 'company_id'} & values.keys()
        for record in self:
            if any(values[key] != record[key].id for key in mapping):
                raise UserError(_('Branch mapping is immutable. Archive the profile instead.'))
        values = {key: value for key, value in values.items() if key not in mapping}
        for record in self:
            record.lock_for_update()
            record.invalidate_recordset()
            validate_location(
                {key: values.get(key, record[key]) for key in ('latitude', 'longitude')}
            )
            changed = {key: value for key, value in values.items() if record[key] != value}
            if changed:
                super(BranchLocation, record).write(dict(changed, revision=record.revision + 1))
        return True

    def unlink(self):
        raise UserError(_('Archive branch profiles instead of deleting them.'))

    @api.constrains(
        'latitude', 'longitude', 'name', 'address', 'name_ar', 'address_ar',
        'company_id', 'store_id', 'hotline', 'active', 'region',
    )
    def _validate_profile(self):
        for record in self:
            validate_location({
                'latitude': record.latitude, 'longitude': record.longitude,
                'name': record.name or '', 'address': record.address or '',
            })
            if (
                not all((record[key] or '').strip() for key in ('name', 'address', 'region'))
                or len(record.name_ar or '') > 256
                or len(record.address_ar or '') > 1024
                or record.company_id not in self.env.companies
                or (record.active and not record.store_id.active)
            ):
                raise ValidationError(_('Invalid branch profile or company.'))
            if record.hotline and not re.fullmatch(r'[0-9 +()-]{3,25}', record.hotline):
                raise ValidationError(_('Invalid shared hotline.'))

    def _preview(self, language):
        self.ensure_one()
        if language not in ('en_US', 'ar', 'ar_001'):
            raise ValidationError(_('Choose Arabic or English.'))
        arabic = language.startswith('ar')
        name = (self.name_ar if arabic else self.name) or self.name or self.name_ar
        address = (
            (self.address_ar if arabic else self.address)
            or self.address
            or self.address_ar
        )
        label_language = (
            language if self.env['res.lang']._lang_get(language) else 'en_US'
        )
        hotline_label = self.with_context(lang=label_language).env._('Shared hotline')
        return {
            'id': self.id,
            'revision': self.revision,
            'language': language,
            'name': name,
            'address': address,
            'region': self.region,
            'store_id': self.store_id.id,
            'store_code': self.store_id.code,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'hotline': self.hotline or '',
            'fallback': bool(
                arabic
                and (
                    not self.name_ar
                    or not self.address_ar
                    or (self.hotline and label_language == 'en_US')
                )
            ),
            'details': '\n'.join(
                filter(
                    None,
                    [
                        name,
                        address,
                        f'{hotline_label}: {self.hotline}' if self.hotline else '',
                    ],
                )
            ),
        }


class Account(models.Model):
    _inherit = 'ab_crm_messaging_account'

    branch_location_enabled = fields.Boolean(
        default=False, string='Branch Locations Enabled'
    )

    def write(self, values):
        if 'branch_location_enabled' in values:
            require_manager(self.env)
        return super().write(values)


class Message(models.Model):
    _inherit = 'ab_crm_message'

    branch_share_snapshot = fields.Json(readonly=True, copy=False)
    branch_share_token = fields.Char(readonly=True, copy=False, index=True)
    _share_unique = models.Constraint(
        'UNIQUE(conversation_id, branch_share_token)',
        'This branch share was already queued.',
    )

    @api.model_create_multi
    def create(self, values_list):
        if not _MUTATION.get() and (
            any(
                {'branch_share_snapshot', 'branch_share_token'} & values.keys()
                for values in values_list
            )
            or any(
                'default_' + key in self.env.context
                for key in ('branch_share_snapshot', 'branch_share_token')
            )
        ):
            raise AccessError(_('Branch sharing evidence is immutable.'))
        return super().create(values_list)

    def write(self, values):
        if {'branch_share_snapshot', 'branch_share_token'} & values.keys() or (
            any(self.mapped('branch_share_snapshot'))
            and set(values)
            & {
                'body',
                'conversation_id',
                'branch_id',
                'company_id',
                'direction',
                'reply_reference',
                'reaction',
                'media_ids',
            }
        ):
            raise AccessError(_('Branch sharing evidence is immutable.'))
        return super().write(values)


class Conversation(models.Model):
    _inherit = 'ab_crm_conversation'

    def _branch_owner(self, session):
        if (
            not self.env.user.has_group('base.group_system')
            and not self.env.user.has_group('ab_crm_core.group_manager')
            and (
                (self.assigned_id and self.assigned_id != self.env.user)
                or (
                    self.assigned_employee_id
                    and self.assigned_employee_id != session.employee_id
                )
            )
        ):
            raise AccessError(_('This conversation is already assigned.'))

    def _branch_profiles(self):
        session, _stores = self._owned()
        self._branch_owner(session)
        code, reason = self._reply_eligibility()
        if code:
            raise UserError(reason)
        if self.channel_id.provider not in ('telegram', 'whatsapp'):
            raise AccessError(_('Branch sharing is available only in Telegram and WhatsApp.'))
        return (
            self.env['ab_crm_branch_location']
            .sudo()
            .search(
                [
                    ('company_id', '=', session.company_id.id),
                    ('store_id.active', '=', True),
                    ('active', '=', True),
                ]
            )
        )

    def workspace_branch_directory(self, query='', language='en_US'):
        if not isinstance(query, str) or len(query) > 200:
            raise ValidationError(_('Invalid branch search.'))
        profiles = self._branch_profiles()
        needle = query.casefold().strip()
        profiles = profiles.filtered(
            lambda p: not needle
            or needle
            in ' '.join(
                filter(
                    None,
                    [
                        p.name,
                        p.name_ar,
                        p.address,
                        p.address_ar,
                        p.region,
                        p.store_id.code,
                    ],
                )
            ).casefold()
        )
        return [profile._preview(language) for profile in profiles[:100]]

    def workspace_branch_preview(self, profile_id, language='en_US'):
        profiles = self._branch_profiles().filtered(lambda p: p.id == profile_id)
        if len(profiles) != 1:
            raise AccessError(_('Select an authorized active branch.'))
        return dict(profiles._preview(language), provider=self.channel_id.provider)

    def action_send_branch_location(self, profile_id, revision, language, token):
        return self._send_branch(profile_id, revision, language, token, 'location')

    def action_send_branch_details(self, profile_id, revision, language, token):
        return self._send_branch(profile_id, revision, language, token, 'details')

    def action_share_branch(self, profile_id, revision, language, token, include_details=False):
        if type(include_details) is not bool:
            raise ValidationError(_('Invalid branch preview.'))
        with self.env.cr.savepoint():
            location_id = self._send_branch(profile_id, revision, language, token, 'location', include_details)
            details_id = self._send_branch(
                profile_id, revision, language, str(uuid5(UUID(token), 'details')), 'details'
            ) if include_details else False
        return {'location_id': location_id, 'details_id': details_id}

    def _send_branch(self, profile_id, revision, language, token, kind, include_details=None):
        session, stores = self._owned()
        self._branch_owner(session)
        if (
            type(profile_id) is not int
            or type(revision) is not int
            or language not in ('en_US', 'ar', 'ar_001')
        ):
            raise ValidationError(_('Invalid branch preview.'))
        try:
            if not isinstance(token, str) or str(UUID(token)) != token:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ValidationError(_('Invalid branch send token.')) from None
        request = {
            'profile_id': profile_id,
            'revision': revision,
            'language': language,
            'kind': kind,
        }
        if include_details is not None:
            request['include_details'] = include_details
        existing = self.env['ab_crm_message'].search(
            [('conversation_id', '=', self.id), ('branch_share_token', '=', token)],
            limit=1,
        )
        if existing:
            if (
                existing.branch_share_snapshot['request'] != request
                or existing.branch_share_snapshot['employee_id']
                != session.employee_id.id
                or existing.branch_share_snapshot['actor'] != self.env.uid
            ):
                raise ValidationError(
                    _('A send token cannot be reused for different content.')
                )
            return existing.id
        profiles = self._branch_profiles().filtered(lambda p: p.id == profile_id)
        if len(profiles) != 1:
            raise AccessError(_('Select an authorized active branch.'))
        profiles.lock_for_update()
        profiles.invalidate_recordset()
        if (
            profiles.revision != revision
            or not profiles.active
        ):
            raise ValidationError(_('This branch preview is stale. Preview it again.'))
        if kind == 'location' and not self.messaging_account_id.branch_location_enabled:
            raise UserError(_('Branch location sending is not enabled.'))
        preview = profiles._preview(language)
        at = fields.Datetime.to_string(fields.Datetime.now())
        location = {
            key: preview[key] for key in ('latitude', 'longitude', 'name', 'address')
        }
        snapshot = dict(
            preview,
            request=request,
            actor=self.env.uid,
            employee_id=session.employee_id.id,
            at=at,
        )
        internal, mutation = _INTERNAL.set(True), _MUTATION.set(True)
        try:
            message = self.env['ab_crm_message'].create(
                {
                    'conversation_id': self.id,
                    'branch_id': self.branch_id.id,
                    'company_id': self.company_id.id,
                    'direction': 'out',
                    'body': (
                        preview['details']
                        if kind == 'details'
                        else '\n'.join(
                            [
                                preview['name'],
                                preview['address'],
                                f"{preview['latitude']}, {preview['longitude']}",
                            ]
                        )
                    ),
                    'location_snapshot': (
                        dict(location, timestamp=at, is_live_snapshot=False)
                        if kind == 'location'
                        else False
                    ),
                    'branch_share_token': token,
                    'branch_share_snapshot': snapshot,
                }
            )
        finally:
            _INTERNAL.reset(internal)
            _MUTATION.reset(mutation)
        message.action_approve()
        self._log_workspace_action('branch_' + kind, message_id=message.id)
        return message.id


class MessagingAPI(models.AbstractModel):
    _inherit = 'ab_crm_messaging_api'

    @api.model
    def authorize_send(self, account_code, provider_account, token, attempt, receipt):
        allowed = super().authorize_send(
            account_code, provider_account, token, attempt, receipt
        )
        if not allowed:
            return allowed
        account = self._account(account_code, provider_account, exclusive=False)
        operation = self._operation(account, token, attempt)
        return bool(
            not (operation.content or {}).get('location')
            or (account.provider in ('telegram', 'whatsapp') and account.branch_location_enabled)
        )
