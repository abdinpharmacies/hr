import hashlib
import json
import re

from lxml import etree

from odoo import _
from odoo.exceptions import ValidationError
from odoo.tools import file_open


with file_open('ab_ecommerce_editor/static/src/icon_catalog.json') as catalog:
    ICONS = {item['key']: item['path'] for item in json.load(catalog)}
ICON_ID = re.compile(r'(?:icon|added_icon)_[a-f0-9]{24}')


def validate_icons(values):
    if not isinstance(values, dict) or len(values) > 128 or any(
        not isinstance(key, str) or not ICON_ID.fullmatch(key)
        or not isinstance(value, str) or value not in ICONS
        for key, value in values.items()
    ):
        raise ValidationError(_('This design style is not supported.'))


def validate_icon_colors(values):
    if not isinstance(values, dict) or len(values) > 128 or any(
        not isinstance(key, str) or not ICON_ID.fullmatch(key)
        or not isinstance(color, str) or not re.fullmatch(r'#[a-fA-F0-9]{6}', color)
        for key, color in values.items()
    ):
        raise ValidationError(_('This design style is not supported.'))


def apply_icons(root, values=None, colors=None):
    values = {} if values is None else values
    validate_icons(values)
    colors = {} if colors is None else colors
    validate_icon_colors(colors)
    for row in root.xpath('.//*[@data-ae-added-icons]'):
        row.getparent().remove(row)
    tree = root.getroottree()
    prefix = tree.getpath(root)
    for node in root.xpath('.//*[local-name()="svg"]'):
        if node.xpath('.//*[local-name()="text" or local-name()="image" or local-name()="use"]'):
            continue
        key = 'icon_' + hashlib.sha256(tree.getpath(node)[len(prefix):].encode()).hexdigest()[:24]
        node.set('data-ae-icon', key)
        if key in colors:
            node.set('style', (node.get('style') or '') + f';color:{colors[key]}!important')
        if key not in values:
            continue
        for child in list(node):
            node.remove(child)
        node.text = None
        node.set('viewBox', '0 0 24 24')
        node.set('fill', 'none')
        node.set('stroke', 'currentColor')
        node.set('stroke-width', '2')
        node.set('stroke-linecap', 'round')
        node.set('stroke-linejoin', 'round')
        node.set('data-ae-icon-choice', values[key])
        etree.SubElement(node, 'path', d=ICONS[values[key]], fill='none', stroke='currentColor')
    added = [(key, value) for key, value in values.items() if key.startswith('added_icon_')]
    if added:
        row = etree.SubElement(root, 'div', {'class': 'ab-editor-added-icons', 'data-ae-added-icons': ''})
        for key, value in added:
            node = etree.SubElement(row, 'svg', {
                'viewBox': '0 0 24 24', 'fill': 'none', 'stroke': 'currentColor',
                'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round',
                'width': '32', 'height': '32', 'aria-hidden': 'true',
                'data-ae-icon': key, 'data-ae-icon-choice': value,
            })
            if key in colors:
                node.set('style', f'color:{colors[key]}')
            etree.SubElement(node, 'path', d=ICONS[value], fill='none', stroke='currentColor')
    return root
