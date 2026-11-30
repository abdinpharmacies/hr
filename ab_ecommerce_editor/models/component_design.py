from odoo import _
from odoo.exceptions import ValidationError

from .native_sections import DESIGN_KINDS


def component_fields(context=None):
    context = context or {'lang': 'en_US'}
    return {
        'product_card': [
            {'key': 'variant', 'label': _('Card template'), 'kind': 'select', 'default': 'standard', 'options': [('standard', _('Standard')), ('image', _('Image focus')), ('compact', _('Compact'))]},
            {'key': 'background', 'label': _('Card background'), 'kind': 'color', 'default': '#ffffff'},
            {'key': 'color', 'label': _('Text color'), 'kind': 'color', 'default': '#173c32'},
            {'key': 'accent', 'label': _('Accent color'), 'kind': 'color', 'default': '#00845a'},
            {'key': 'radius', 'label': _('Corner radius'), 'kind': 'number', 'default': 12, 'min': 0, 'max': 48},
            {'key': 'padding', 'label': _('Card padding'), 'kind': 'number', 'default': 12, 'min': 0, 'max': 40},
            {'key': 'font_size', 'label': _('Product title size'), 'kind': 'number', 'default': 15, 'min': 12, 'max': 28},
            {'key': 'image_fit', 'label': _('Image fit'), 'kind': 'select', 'default': 'contain', 'options': [('contain', _('Fit whole image')), ('cover', _('Fill image area'))]},
            {'key': 'image_ratio', 'label': _('Image ratio'), 'kind': 'select', 'default': '1 / 1', 'options': [('1 / 1', _('Square')), ('4 / 3', _('Landscape')), ('3 / 4', _('Portrait'))]},
            {'key': 'text_align', 'label': _('Text alignment'), 'kind': 'select', 'default': 'start', 'options': [('start', _('Start')), ('center', _('Center')), ('end', _('End'))]},
        ],
        'product_list': [
            {'key': 'variant', 'label': _('List layout'), 'kind': 'select', 'default': 'grid', 'options': [('grid', _('Grid')), ('list', _('List'))]},
            {'key': 'columns', 'label': _('Desktop columns'), 'kind': 'number', 'default': 3, 'min': 2, 'max': 6},
            {'key': 'mobile_columns', 'label': _('Mobile columns'), 'kind': 'number', 'default': 2, 'min': 1, 'max': 2},
            {'key': 'gap', 'label': _('Item spacing'), 'kind': 'number', 'default': 16, 'min': 0, 'max': 48},
        ],
        'carousel': [
            {'key': 'variant', 'label': _('Carousel template'), 'kind': 'select', 'default': 'standard', 'options': [('standard', _('Standard')), ('framed', _('Framed')), ('minimal', _('Minimal'))]},
            {'key': 'accent', 'label': _('Control color'), 'kind': 'color', 'default': '#00845a'},
            {'key': 'radius', 'label': _('Corner radius'), 'kind': 'number', 'default': 12, 'min': 0, 'max': 48},
            {'key': 'gap', 'label': _('Item spacing'), 'kind': 'number', 'default': 16, 'min': 0, 'max': 48},
            {'key': 'arrows', 'label': _('Show arrows'), 'kind': 'checkbox', 'default': True},
            {'key': 'dots', 'label': _('Show slide indicators'), 'kind': 'checkbox', 'default': True},
        ],
    }


def validate_design(design):
    if not isinstance(design, dict) or set(design) - set(DESIGN_KINDS):
        raise ValidationError(_('This component design is not supported.'))
    schema = component_fields()
    for kind, values in design.items():
        allowed = {field['key']: field for field in schema[kind]}
        if not isinstance(values, dict) or set(values) - (set(allowed) | {'template_id'}):
            raise ValidationError(_('This component design is not supported.'))
        for key, value in values.items():
            if key == 'template_id':
                valid = type(value) is int and value > 0
            else:
                field = allowed[key]
                valid = (
                    field['kind'] == 'checkbox' and type(value) is bool
                    or field['kind'] == 'number' and type(value) is int and field['min'] <= value <= field['max']
                    or field['kind'] == 'color' and isinstance(value, str) and len(value) == 7 and value.startswith('#') and all(char in '0123456789abcdefABCDEF' for char in value[1:])
                    or field['kind'] == 'select' and value in [option[0] for option in field['options']]
                )
            if not valid:
                raise ValidationError(_('This component design is not supported.'))


def component_attributes(block):
    result = {}
    declarations = []
    for kind, values in block.get('design', {}).items():
        prefix = kind.replace('_', '-')
        result[f'data-ae-{prefix}'] = values.get('variant', 'grid' if kind == 'product_list' else 'standard')
        for key, value in values.items():
            if key in ('variant', 'template_id'):
                continue
            if type(value) is bool:
                result[f'data-ae-{prefix}-{key}'] = '1' if value else '0'
            else:
                unit = 'px' if key in ('radius', 'padding', 'font_size', 'gap') else ''
                declarations.append(f'--ae-{prefix}-{key.replace("_", "-")}:{value}{unit}')
    if declarations:
        result['style'] = ';'.join(declarations)
    return result


