from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from .enrollment import _STOCK_LOOKUP

SCALARS = frozenset({'char', 'text', 'html', 'boolean', 'integer', 'float', 'monetary', 'date', 'datetime', 'selection'})
FORBIDDEN = frozenset({'password', 'user_code', 'token', 'api_key', 'key', 'secret', 'create_uid', 'write_uid'})


class GatewayPolicy(models.Model):
    _name = 'ab_central_sync_policy'
    _description = 'Shared API Model Policy'
    _rec_name = 'model_name'

    model_name = fields.Char(required=True, index=True)
    model_id = fields.Many2one('ir.model', string='Model Name', compute='_compute_model_id', inverse='_inverse_model_id', readonly=False)
    eligible_model_ids = fields.Many2many('ir.model', compute='_compute_eligible_model_ids')
    readable_candidate_ids = fields.Many2many('ir.model.fields', compute='_compute_field_candidates')
    writable_candidate_ids = fields.Many2many('ir.model.fields', compute='_compute_field_candidates')
    active = fields.Boolean(default=True)
    permission = fields.Selection([('read', 'Read Only'), ('write', 'Read & Write')], required=True, default='read')
    readable_field_ids = fields.Many2many('ir.model.fields', 'ab_sync_policy_read_rel', string='Readable Fields')
    writable_field_ids = fields.Many2many('ir.model.fields', 'ab_sync_policy_write_rel', string='Writable Fields')
    scope = fields.Selection([('store', 'Branch Stores'), ('shared', 'Shared Master Data'), ('explicit', 'Assigned Records')], default='store', required=True)
    store_path = fields.Char(default='store_id')
    need_replication = fields.Boolean(string='Need Replication', default=False)
    record_scope_ids = fields.One2many('ab_central_sync_record_scope', 'policy_id', string='Assigned Records')
    _model_unique = models.Constraint('UNIQUE(model_name)', 'Only one shared policy is allowed per model.')

    @api.model
    def _is_api_model(self, name):
        return bool(name and name.startswith('ab_') and name in self.env.registry
                    and not name.startswith(('ab_central_sync', 'ab_branch_gateway'))
                    and not self.env[name]._transient and not self.env[name]._abstract)

    @api.depends('model_name')
    def _compute_model_id(self):
        definitions = self.env['ir.model'].search(fields.Domain('model', 'in', self.mapped('model_name')))
        by_name = {definition.model: definition for definition in definitions}
        for policy in self:
            policy.model_id = by_name.get(policy.model_name, False)

    def _inverse_model_id(self):
        for policy in self:
            policy.model_name = policy.model_id.model

    def _compute_eligible_model_ids(self):
        definitions = self.env['ir.model'].search(fields.Domain('model', '=like', 'ab_%'))
        eligible = definitions.filtered(lambda definition: self._is_api_model(definition.model))
        for policy in self:
            policy.eligible_model_ids = eligible

    def _picker_values(self, values):
        values = dict(values)
        if 'model_id' in values:
            definition = self.env['ir.model'].browse(values.pop('model_id') or []).exists()
            if len(definition) != 1 or not self._is_api_model(definition.model):
                raise ValidationError(_('Select an installed business model.'))
            if values.get('model_name') and values['model_name'] != definition.model:
                raise ValidationError(_('Select an installed business model.'))
            values['model_name'] = definition.model
        return values

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._picker_values(values) for values in vals_list])

    def write(self, values):
        return super().write(self._picker_values(values))

    @api.onchange('model_id')
    def _onchange_model_id(self):
        for policy in self:
            if policy.model_name != policy.model_id.model:
                policy.model_name = policy.model_id.model
                policy.readable_field_ids = [fields.Command.clear()]
                policy.writable_field_ids = [fields.Command.clear()]
                policy.record_scope_ids = [fields.Command.clear()]

    def _selectable_field_names(self, write=False):
        self.ensure_one()
        if not self._is_api_model(self.model_name):
            return []
        names = []
        for name, field in self.env[self.model_name]._fields.items():
            if field.groups or field.type not in SCALARS | {'many2one'}:
                continue
            if name in FORBIDDEN or set(name.split('_')) & {'password', 'token', 'secret', 'key'}:
                continue
            if self.model_name == 'ab_product' and name in {'balance', 'has_balance', 'qty_available', 'free_qty', 'virtual_available', 'incoming_qty', 'outgoing_qty'}:
                continue
            if write and (field.compute or field.related or name in {'id', 'create_date', 'write_date', 'is_posted', 'is_frozen', 'posted_date', 'is_confirmed', 'qty_available', 'virtual_available', 'free_qty', 'incoming_qty', 'outgoing_qty'}):
                continue
            names.append(name)
        return sorted(names)

    @api.depends('model_name')
    def _compute_field_candidates(self):
        definitions = self.env['ir.model.fields'].search(fields.Domain('model', 'in', self.mapped('model_name')))
        for policy in self:
            related = definitions.filtered(lambda definition: definition.model == policy.model_name)
            readable = set(policy._selectable_field_names())
            writable = set(policy._selectable_field_names(write=True))
            policy.readable_candidate_ids = related.filtered(lambda definition: definition.name in readable)
            policy.writable_candidate_ids = related.filtered(lambda definition: definition.name in writable)

    @api.constrains('model_name', 'readable_field_ids', 'writable_field_ids', 'scope', 'store_path')
    def _validate_policy(self):
        for policy in self:
            if not policy._is_api_model(policy.model_name):
                raise ValidationError(_('Select an installed business model.'))
            model = self.env[policy.model_name]
            if model._transient or model._abstract or policy.model_name.startswith(('ab_central_sync', 'ab_branch_gateway')):
                raise ValidationError(_('Select an installed business model.'))
            for definition in policy.readable_field_ids | policy.writable_field_ids:
                field = model._fields.get(definition.name)
                if policy.model_name == 'ab_product' and definition.name in {'balance', 'has_balance', 'qty_available', 'free_qty', 'virtual_available', 'incoming_qty', 'outgoing_qty'}:
                    raise ValidationError(_('Use the approved inventory workflow.'))
                if (definition.model != policy.model_name or not field or field.type not in SCALARS | {'many2one'}
                        or definition.name in FORBIDDEN or set(definition.name.split('_')) & {'password', 'token', 'secret', 'key'} or field.groups):
                    raise ValidationError(_('Select ordinary fields from the same model.'))
            for definition in policy.writable_field_ids:
                field = model._fields[definition.name]
                if field.compute or field.related or definition.name in ('id', 'create_date', 'write_date', 'is_posted', 'is_frozen', 'posted_date', 'is_confirmed', 'qty_available', 'virtual_available', 'free_qty', 'incoming_qty', 'outgoing_qty'):
                    raise ValidationError(_('Computed and audit fields cannot be writable.'))
            if policy.scope == 'store':
                current = model
                for part in (policy.store_path or '').split('.'):
                    field = current._fields.get(part)
                    if not field or field.type not in ('many2one', 'many2many'):
                        raise ValidationError(_('The branch scope must resolve to stores.'))
                    current = self.env[field.comodel_name]
                if current._name != 'ab_store':
                    raise ValidationError(_('The branch scope must resolve to stores.'))
            elif policy.scope == 'shared' and policy.model_name not in ('ab_doctor', 'ab_customer', 'ab_product', 'ab_product_uom', 'ab_product_uom_category', 'ab_contract', 'ab_promo_program'):
                raise ValidationError(_('This model requires an explicit branch scope.'))

    def _domain(self, binding):
        self.ensure_one()
        domain = fields.Domain.TRUE
        if self.scope == 'store':
            domain &= fields.Domain(self.store_path, 'in', binding._stores().ids)
        if self.scope == 'explicit':
            scopes = self.env['ab_central_sync_record_scope'].sudo().search(fields.Domain('policy_id', '=', self.id))
            domain &= fields.Domain('id', 'in', scopes.mapped('record_id'))
        model = self.env[self.model_name]
        for scope_field in ('allowed_store_ids', 'store_ids'):
            if self.scope == 'shared' and scope_field in model._fields:
                domain &= fields.Domain(scope_field, '=', False) | fields.Domain(scope_field, 'in', binding._stores().ids)
        if self.model_name == 'ab_accounting_je_line':
            domain &= fields.Domain('store_id', 'in', binding._stores().ids)
        if self.model_name == 'ab_accounting_je_header':
            forbidden_line = fields.Domain('store_id', '=', False) | fields.Domain('store_id', 'not in', binding._stores().ids)
            domain &= ~fields.Domain('line_ids', 'any', forbidden_line)
        if 'replica_db_ids' in model._fields:
            domain &= fields.Domain('replica_db_ids', '=', False) | fields.Domain('replica_db_ids', 'in', binding.replica_id.ids)
        if 'company_id' in model._fields:
            domain &= fields.Domain('company_id', 'in', binding.user_id.company_id.ids + [False])
        return domain

    def _allowed_names(self, write=False):
        self.ensure_one()
        definitions = self.writable_field_ids if write else self.readable_field_ids
        eligible = set(self._selectable_field_names(write=write))
        return sorted(definition.name for definition in definitions
                      if definition.model == self.model_name and definition.name in eligible)

    def _projection(self, records, requested=None, binding=None):
        self.ensure_one()
        names = requested if requested is not None else self._allowed_names()
        if not isinstance(names, list) or len(names) > 100 or any(not isinstance(n, str) or n not in records._fields for n in names):
            raise ValidationError(_('Invalid requested fields.'))
        allowed = set(self._allowed_names())
        actual = [n for n in names if n in allowed]
        rows = records.with_context(lang='en_US').read(actual, load=None)
        result = []
        for row in rows:
            values = {'id': row['id']}
            for name in names:
                if name == 'id':
                    continue
                value = row.get(name) if name in allowed else None
                field = records._fields[name]
                if value and field.type == 'many2one':
                    value = value if binding and self._relation_allowed(field.comodel_name, value, binding) else None
                values[name] = value
            result.append(values)
        return result

    def _relation_allowed(self, model_name, record_id, binding):
        if model_name == 'ab_store':
            return record_id in binding._stores().ids
        if model_name == 'res.company':
            return record_id in binding.user_id.company_id.ids
        policy = self.search(fields.Domain('model_name', '=', model_name), limit=1)
        return bool(policy and self.env[model_name].sudo().search_count(policy._domain(binding) & fields.Domain('id', '=', record_id), limit=1))



class GatewayBinding(models.Model):
    _name = 'ab_central_sync_binding'
    _description = 'Branch API Installation'
    _rec_name = 'replica_id'

    replica_id = fields.Many2one('ab_replica_db', required=True, ondelete='restrict')
    user_id = fields.Many2one('res.users', required=True, ondelete='restrict', index=True)
    origin = fields.Char(required=True)
    active = fields.Boolean(default=True)
    _origin_unique = models.Constraint('UNIQUE(origin)', 'An installation can have only one binding.')
    _replica_unique = models.Constraint('UNIQUE(replica_id)', 'Each branch can have only one installation.')

    @api.constrains('origin')
    def _validate_origin(self):
        for installation in self:
            try:
                UUID(installation.origin)
            except (ValueError, TypeError, AttributeError):
                raise ValidationError(_('Enter the branch database UUID.')) from None

    def _stores(self):
        self.ensure_one()
        if not self.active or not self.replica_id.active:
            raise AccessError(_('Branch API access is unavailable.'))
        stores = self.replica_id.allowed_sales_store_ids & self.user_id._central_inventory_stores(self.replica_id)
        authorized = self.env.context.get('model_api_authorized_store_ids')
        if authorized is not None:
            stores &= self.env['ab_store'].browse(authorized)
        stores = self._filter_origin_stores(stores)
        if not stores:
            raise AccessError(_('Branch API access is unavailable.'))
        return stores

    def _authenticate_stock_lookup(self, supplied, origin, replica_serial):
        return self.with_context(_stock_lookup=_STOCK_LOOKUP)._authenticate(supplied, origin, replica_serial)

    def _filter_origin_stores(self, stores):
        return stores

    def _connection_stores(self, replica, user, origin, stores):
        return stores

    @api.model
    def _for_branch(self, user, replica, origin):
        try:
            origin = str(UUID(origin))
        except (ValueError, TypeError, AttributeError):
            raise AccessError(_('Branch API access is unavailable.')) from None
        installations = self.sudo().with_context(active_test=False)
        installation = installations.search(fields.Domain('replica_id', '=', replica.id), limit=1)
        if not installation:
            replica.lock_for_update(allow_referencing=True)
            installation = installations.search(fields.Domain('replica_id', '=', replica.id), limit=1)
            if not installation:
                if installations.search_count(fields.Domain('origin', '=', origin), limit=1):
                    raise AccessError(_('Branch API access is unavailable.'))
                installation = installations.create({'replica_id': replica.id, 'user_id': user.id, 'origin': origin})
        if not installation.active or installation.origin != origin:
            raise AccessError(_('Branch API access is unavailable.'))
        if installation.user_id != user:
            installation.write({'user_id': user.id})
        installation._stores()
        return installation

    @api.model
    def _authenticate(self, supplied, origin, replica_serial):
        if type(replica_serial) is not int or replica_serial <= 0:
            raise AccessError(_('Branch API access is unavailable.'))
        replicas = self.env['ab_replica_db']
        replica, user, stores = replicas._authenticate_inventory_key(supplied, replica_serial)
        stores = self._connection_stores(replica, user, origin, stores)
        return self.with_context(model_api_authorized_store_ids=stores.ids)._for_branch(user, replica, origin)


class GatewayRecordScope(models.Model):
    _name = 'ab_central_sync_record_scope'
    _description = 'Shared API Record Scope'
    policy_id = fields.Many2one('ab_central_sync_policy', required=True, ondelete='restrict')
    record_id = fields.Integer(required=True)
    _scope_unique = models.Constraint('UNIQUE(policy_id, record_id)', 'This record is already assigned to this model.')

    @api.constrains('policy_id', 'record_id')
    def _validate_record(self):
        for scope in self:
            if scope.record_id <= 0 or not self.env[scope.policy_id.model_name].sudo().browse(scope.record_id).exists():
                raise ValidationError(_('Select an existing record for this model.'))


class GatewayPickerModel(models.Model):
    _inherit = 'ir.model'

    @api.depends('name', 'model')
    @api.depends_context('shared_api_model_picker')
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get('shared_api_model_picker'):
            for definition in self:
                definition.display_name = f'{definition.name} ({definition.model})'
