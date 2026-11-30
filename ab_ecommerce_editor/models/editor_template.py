from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .editor_document import validate_blocks, validate_style, validate_website
from .native_sections import DESIGN_KINDS


class EditorTemplate(models.Model):
    _name = 'ab_ecommerce_editor_template'
    _description = 'eCommerce Editor Reusable Block'
    _order = 'name, id'

    name = fields.Char(required=True)
    website_id = fields.Many2one('website', required=True, default=lambda self: self.env['website'].search(fields.Domain('company_id', 'in', self.env.companies.ids), limit=1))
    company_id = fields.Many2one(related='website_id.company_id', store=True)
    scope = fields.Selection([('global', 'All content'), ('page', 'Pages'), ('blog', 'Blog posts'), ('homepage', 'Homepages'), ('product_card', 'Product card designs'), ('product_list', 'Product list designs'), ('carousel', 'Carousel designs')], default='global', required=True)
    blocks = fields.Json(default=list)
    design_tokens = fields.Json(default=dict)
    active = fields.Boolean(default=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for website in records.website_id:
            validate_website(website)
        return records

    def write(self, values):
        if 'website_id' in values:
            validate_website(self.env['website'].browse(values['website_id']))
        return super().write(values)

    @api.constrains('blocks', 'design_tokens', 'scope')
    def _check_blocks(self):
        for template in self:
            validate_blocks(template.blocks or [], allow_homepage=True, allow_native=True, allow_design=template.scope in DESIGN_KINDS)
            if template.scope in DESIGN_KINDS and (len(template.blocks or []) != 1 or template.blocks[0].get('type') != 'component_design' or set(template.blocks[0].get('design', {})) != {template.scope}):
                raise ValidationError(_('This component design is not supported.'))
            validate_style(template.design_tokens or {})

    def unlink(self):
        raise AccessError(_('Archive reusable blocks instead of deleting them.'))
