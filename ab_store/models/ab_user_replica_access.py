from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import config

_FERNET_PREFIX = 'fernet:'


class ReplicaUserAccess(models.Model):
    _name = 'ab_user_replica_access'
    _description = 'Replica User Access'
    _rec_name = 'user_id'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string='User', required=True, ondelete='cascade', index=True)
    replica_ids = fields.Many2many('ab_replica_db', string='Replica Databases')
    active = fields.Boolean(default=True)
    expires_at = fields.Datetime(string='Expires At', readonly=True)
    reset_password = fields.Boolean(default=True)
    reset_pending = fields.Boolean(string='Password Submitted', readonly=True, copy=False)
    submission_version = fields.Integer(readonly=True, copy=False)
    password = fields.Char(groups='base.group_system', copy=False, trim=False)
    password_ciphertext = fields.Char(readonly=True, groups='base.group_system', copy=False)

    @api.model
    def _cipher(self):
        try:
            return Fernet(str(config.get('decryption_key', '')).encode())
        except ValueError:
            raise UserError(_('Configure a valid encryption key on Central.')) from None

    @api.model
    def _serialize_user_issuances(self, user_ids):
        # Updating an existing settings row forces concurrent issuances for the
        # same user to conflict under PostgreSQL's repeatable-read isolation.
        # The settings key also serializes the first issuance, without adding
        # a SQL uniqueness constraint on this model.
        params = self.env['ir.config_parameter'].sudo()
        for user_id in sorted(set(user_ids)):
            params.set_param(f'ab_store.replica_access.user_revision.{user_id}', uuid4().hex)

    @api.constrains('user_id', 'active')
    def _check_one_active_issuance(self):
        user_ids = self.filtered('active').user_id.ids
        if user_ids and any(count > 1 for _, count in self.with_context(active_test=False)._read_group(
                fields.Domain('user_id', 'in', user_ids) & fields.Domain('active', '=', True),
                ['user_id'], ['__count'],
        )):
            raise ValidationError(
                _('Archive the existing active issuance before issuing a new Branch password for this user.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        protected = self.env.ref('ab_store.group_replica_access_delivery').all_user_ids
        eligible = self.env['res.users'].search(
            fields.Domain('id', 'in', [vals.get('user_id') for vals in vals_list])
            & fields.Domain('share', '=', False)
            & fields.Domain('active', '=', True)
        ) - protected
        eligible_ids = set(eligible.ids)
        prepared = []
        for vals in vals_list:
            if vals.get('user_id') not in eligible_ids:
                raise ValidationError(
                    _('Select an active internal user who is not a delivery account.'))
            commands = vals.get('replica_ids') or []
            if any(command[0] not in (fields.Command.SET, fields.Command.LINK) for command in commands):
                raise ValidationError(_('Select existing replica databases.'))
            prepared.append({
                'user_id': vals['user_id'], 'replica_ids': commands, 'active': vals.get('active', True),
                'reset_password': vals.get('reset_password', True), 'password': vals.get('password', False),
            })
        self._serialize_user_issuances(row['user_id'] for row in prepared)
        return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        if set(vals) - {'active', 'reset_password', 'password'}:
            raise UserError(_('Archive this issuance and create a new one to change its replicas.'))
        if 'active' in vals:
            self._serialize_user_issuances(self.user_id.ids)
            if not vals['active']:
                vals = dict(vals, reset_pending=False)
        return super().write(vals)

    @api.model
    def _encrypt_password(self, password):
        if not isinstance(password, str) or not 8 <= len(password) <= 256 or password.strip() != password:
            raise ValidationError(
                _('Enter a Branch-only password of 8 to 256 characters with no surrounding whitespace.'))
        return _FERNET_PREFIX + self._cipher().encrypt(password.encode()).decode()

    @api.model
    def _decrypt_password(self, ciphertext):
        try:
            # Earlier deployed records used the same Fernet tokens without a prefix.
            return self._cipher().decrypt(ciphertext.removeprefix(_FERNET_PREFIX).encode()).decode()
        except (InvalidToken, UnicodeError):
            raise UserError(_('The Branch password could not be decrypted.')) from None

    def _check_submittable(self):
        self.ensure_one()
        self.check_access('write')
        if not self.active or self.replica_ids:
            raise UserError(_('Submit an active issuance with no replica databases selected.'))

    def action_submit_inline(self):
        if not self.env.is_system():
            raise AccessError(_('Only Settings administrators can submit a Branch password.'))
        self._check_submittable()
        self.lock_for_update()
        if self.password and self.password != self.password_ciphertext:
            ciphertext = self._encrypt_password(self.password)
        elif self.password_ciphertext:
            ciphertext = self._encrypt_password(self._decrypt_password(self.password_ciphertext))
        else:
            raise ValidationError(_('Enter an initial Branch password before submitting.'))
        super().write({
            'password': ciphertext,
            'password_ciphertext': ciphertext,
            'reset_pending': True,
            'submission_version': self.submission_version + 1,
        })
        self.user_id.write({'write_date': fields.Datetime.now()})
        return True

    def _user_write_date(self):
        self.ensure_one()
        return (self.user_id.write_date or self.user_id.create_date).isoformat(timespec='microseconds')

    @api.model
    def branch_issuances(
        self, before_id=0, issuance_id=0, submission_version=0, with_user_write_date=False, user_write_date=None,
    ):
        """Deliver only credentials explicitly intended for every Branch."""
        if not (self.env.is_system() or self.env.user.has_group('ab_store.group_replica_access_delivery')):
            raise AccessError(_('An authorized Branch delivery account is required.'))
        if (
            any(type(value) is not int or value < 0 for value in (before_id, issuance_id, submission_version))
            or type(with_user_write_date) is not bool
            or (with_user_write_date and issuance_id and not isinstance(user_write_date, str))
        ):
            raise ValidationError(_('Invalid issuance reference.'))
        domain = (
                fields.Domain('active', '=', True) & fields.Domain('reset_pending', '=', True)
                & fields.Domain('reset_password', '=', True) & fields.Domain('submission_version', '>', 0)
                & fields.Domain('user_id.active', '=', True) & fields.Domain('user_id.share', '=', False)
                & fields.Domain('replica_ids', '=', False)
        )
        scoped = self.sudo()
        delivery_accounts = self.env.ref('ab_store.group_replica_access_delivery').sudo().all_user_ids
        domain &= fields.Domain('user_id', 'not in', delivery_accounts.ids)
        if not with_user_write_date:
            # Older Branch clients reject a page containing built-in user IDs.
            domain &= fields.Domain('user_id', '>', 6)
        if issuance_id:
            issuance = scoped.search(
                domain & fields.Domain('id', '=', issuance_id)
                & fields.Domain('submission_version', '=', submission_version), limit=1,
            )
            if not issuance:
                return False
            user = issuance.user_id
            if with_user_write_date:
                if issuance._user_write_date() != user_write_date:
                    return False
            elif user.has_group('base.group_system'):
                return False
            delivery = {
                'id': issuance.id, 'submission_version': issuance.submission_version,
                'user_id': user.id, 'login': user.login,
                'password': self._decrypt_password(issuance.password_ciphertext),
            }
            if with_user_write_date:
                delivery['user_write_date'] = user_write_date
            return delivery
        if before_id:
            domain &= fields.Domain('id', '<', before_id)
        issuances = []
        for issuance in scoped.search(domain, limit=100):
            entry = {'id': issuance.id, 'user_id': issuance.user_id.id, 'submission_version': issuance.submission_version}
            if with_user_write_date:
                entry['user_write_date'] = issuance._user_write_date()
            issuances.append(entry)
        return issuances
