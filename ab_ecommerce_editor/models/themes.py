import json
import re

from odoo import _
from odoo.exceptions import ValidationError

from odoo.tools import file_open


with file_open('ab_ecommerce_editor/static/src/themes.json', 'r') as theme_file:
    THEMES = json.load(theme_file)


def theme_style(theme):
    if theme == 'standard' or theme not in THEMES:
        return ''
    return ';'.join(f'--ae-theme-{key}:{value}' for key, value in THEMES[theme].items())


def validate_theme_options(style):
    palette = style.get('palette', {})
    seasonal = style.get('seasonal', {})
    valid = isinstance(palette, dict) and isinstance(seasonal, dict)
    if valid:
        valid = not set(palette) - set(THEMES['standard']) and not set(seasonal) - {
            'enabled', 'snow', 'santa', 'garland', 'message_en', 'message_ar', 'position',
        }
    if valid:
        valid = all(
            isinstance(value, str) and bool(re.fullmatch(r'#[0-9a-fA-F]{6}', value))
            if key != 'radius' else type(value) is int and 0 <= value <= 48
            for key, value in palette.items()
        )
        valid = valid and all(type(seasonal[key]) is bool for key in ('enabled', 'santa', 'garland') if key in seasonal)
        valid = valid and seasonal.get('snow', 'light') in ('none', 'light', 'dense')
        valid = valid and seasonal.get('position', 'end') in ('start', 'end')
        valid = valid and all(isinstance(seasonal[key], str) and len(seasonal[key]) <= 180 for key in ('message_en', 'message_ar') if key in seasonal)
    if not valid:
        raise ValidationError(_('These theme settings are not supported.'))


def custom_theme_style(style):
    palette = style.get('palette', {})
    base = theme_style(style.get('theme'))
    if palette and not base:
        base = ';'.join(f'--ae-theme-{key}:{value}' for key, value in THEMES['standard'].items())
    overrides = ';'.join(f'--ae-theme-{key}:{value}{"px" if key == "radius" else ""}' for key, value in palette.items())
    return ';'.join(filter(None, (base, overrides)))
