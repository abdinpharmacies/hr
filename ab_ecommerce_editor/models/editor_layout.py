from copy import deepcopy

from psycopg2.errors import UniqueViolation

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class EditorLayout(models.Model):
    _name = 'ab_ecommerce_editor_layout'
    _description = 'eCommerce Editor Layout'

    user_id = fields.Many2one('res.users', required=True, default=lambda self: self.env.user, ondelete='cascade', index=True)
    tools_open = fields.Boolean(default=True)
    layers_open = fields.Boolean(default=True)
    inspector_open = fields.Boolean(default=True)
    canvas_toolbar_open = fields.Boolean(default=True)
    dark_mode = fields.Boolean(default=False)
    tools_width = fields.Integer(default=224)
    layers_height = fields.Integer(default=180)
    inspector_width = fields.Integer(default=290)
    homepage_theme_choices = fields.Json(default=dict, readonly=True, copy=False)

    _unique_user = models.Constraint('UNIQUE(user_id)', 'Each user can have only one editor layout.')
    _valid_sizes = models.Constraint(
        'CHECK(tools_width BETWEEN 150 AND 500 AND layers_height BETWEEN 100 AND 500 AND inspector_width BETWEEN 180 AND 520)',
        'Editor panel sizes are outside the supported range.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'homepage_theme_choices' in vals or 'default_homepage_theme_choices' in self.env.context:
                raise AccessError(_('Choose the editor theme through the theme selector.'))
            vals['user_id'] = self.env.uid
        return super().create(vals_list)

    def write(self, vals):
        if 'homepage_theme_choices' in vals:
            raise AccessError(_('Choose the editor theme through the theme selector.'))
        if 'user_id' in vals and vals['user_id'] != self.env.uid:
            raise AccessError(_('You can only edit your own editor layout.'))
        return super().write(vals)

    @api.model
    def _homepage_theme_choice(self, website_id):
        layout = self.search(fields.Domain('user_id', '=', self.env.uid), limit=1)
        choices = layout.homepage_theme_choices or {}
        return layout.id or False, choices.get(str(website_id))

    @api.model
    def _select_homepage_theme(self, website_id, document_id):
        layout = self.search(fields.Domain('user_id', '=', self.env.uid), limit=1)
        if not layout:
            try:
                with self.env.cr.savepoint():
                    layout = self.create({})
            except UniqueViolation:
                layout = self.search(fields.Domain('user_id', '=', self.env.uid), limit=1)
                if not layout:
                    raise
        locked = layout.try_lock_for_update(allow_referencing=True)
        if not locked:
            raise ValidationError(_('Editor settings are changing. Try again.'))
        layout.invalidate_recordset(['homepage_theme_choices'])
        choices = deepcopy(layout.homepage_theme_choices or {})
        choices[str(website_id)] = document_id or False
        super(EditorLayout, layout).write({'homepage_theme_choices': choices})
        return layout.id
