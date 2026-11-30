from copy import deepcopy

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .component_design import component_attributes, component_fields, validate_design
from .native_sections import DESIGN_KINDS


class EditorComponentDesign(models.Model):
    _inherit = 'ab_ecommerce_editor_document'

    @api.model
    def component_palette(self):
        self.check_access('read')
        return component_fields(self.env.context)

    def _resolve_component_designs(self, blocks):
        self.ensure_one()
        references = {
            values['template_id'] for block in blocks for values in block.get('design', {}).values() if values.get('template_id')
        }
        templates = self.env['ab_ecommerce_editor_template'].search(fields.Domain([
            ('id', 'in', list(references)), ('website_id', '=', self.website_id.id), ('company_id', '=', self.company_id.id),
            ('active', '=', True), ('scope', 'in', list(DESIGN_KINDS)),
        ]))
        by_id = {template.id: template for template in templates}
        result = deepcopy(blocks)
        for block in result:
            for kind, values in list(block.get('design', {}).items()):
                reference = values.pop('template_id', None)
                if reference:
                    template = by_id.get(reference)
                    if not template or template.scope != kind or len(template.blocks or []) != 1:
                        raise ValidationError(_('Choose a component design from this website.'))
                    values = {**template.blocks[0]['design'][kind], **values}
                block['design'][kind] = values
            validate_design(block.get('design', {}))
        return result


class EditorComponentWebsite(models.Model):
    _inherit = 'website'

    def _ab_editor_component_style(self, block):
        return component_attributes(block).get('style', '')
