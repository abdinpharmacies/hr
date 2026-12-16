import json

from odoo.tools import file_open


with file_open('ab_ecommerce_editor/static/src/themes.json', 'r') as theme_file:
    THEMES = json.load(theme_file)


def theme_style(theme):
    if theme == 'standard' or theme not in THEMES:
        return ''
    return ';'.join(f'--ae-theme-{key}:{value}' for key, value in THEMES[theme].items())
