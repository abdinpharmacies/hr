import re

from lxml import html
from markupsafe import Markup, escape

from odoo import _
from odoo.exceptions import ValidationError


RUN_KEYS = {'text', 'bold', 'italic', 'underline', 'color', 'background'}
COLOR = re.compile(r'#[a-fA-F0-9]{6}')
TEXT_FIELDS = {'hero': {'title', 'body', 'label'}, 'heading': {'title'}, 'text': {'body'}, 'button': {'label'}}
FONT_FAMILIES = {
    'system': 'system-ui, sans-serif',
    'arabic': 'Abdin Editor Arabic, sans-serif',
    'monospace': 'monospace',
    'georgia': 'Georgia, serif',
}


def validate_rich_text(block):
    formatting = block.get('rich_text', {})
    content = block.get('content', {})
    if not isinstance(formatting, dict) or len(formatting) > 200:
        raise ValidationError(_('This text formatting is invalid.'))
    for key, value in formatting.items():
        native = isinstance(key, str) and key.startswith('text_') and isinstance(content, dict) and key in content
        if not native and key not in TEXT_FIELDS.get(block.get('type') if isinstance(block.get('type'), str) else '', set()):
            raise ValidationError(_('This text formatting is invalid.'))
        if not isinstance(value, dict) or set(value) - {'runs', 'align', 'font', 'href'}:
            raise ValidationError(_('This text formatting is invalid.'))
        if 'href' in value:
            from .editor_document import validate_url
            if not isinstance(value['href'], str) or not re.fullmatch(r'#[\w-]*', value['href']):
                validate_url(value['href'])
        if 'font' in value and (not isinstance(value['font'], str) or value['font'] not in FONT_FAMILIES):
            raise ValidationError(_('This text formatting is invalid.'))
        if 'align' in value and value['align'] not in ('start', 'center', 'end', 'left', 'right'):
            raise ValidationError(_('This text formatting is invalid.'))
        runs = value.get('runs')
        if not isinstance(runs, list) or len(runs) > 4000:
            raise ValidationError(_('This text formatting is invalid.'))
        for run in runs:
            if not isinstance(run, dict) or set(run) - RUN_KEYS or not isinstance(run.get('text'), str) or len(run['text']) > 4000:
                raise ValidationError(_('This text formatting is invalid.'))
            if any(key in run and type(run[key]) is not bool for key in ('bold', 'italic', 'underline')):
                raise ValidationError(_('This text formatting is invalid.'))
            if any(key in run and (not isinstance(run[key], str) or not COLOR.fullmatch(run[key])) for key in ('color', 'background')):
                raise ValidationError(_('This text formatting is invalid.'))
        text = ''.join(run['text'] for run in runs)
        if len(text) > 4000 or text != (content[key] if native else block.get(key, '')):
            raise ValidationError(_('This text formatting is invalid.'))


def text_markup(block, key, fallback='', link=True):
    text = block.get('content', {}).get(key, block.get(key, fallback))
    formatting = block.get('rich_text', {}).get(key)
    if not formatting:
        return escape(text or '')
    validate_rich_text(block)
    parts = []
    for run in formatting['runs']:
        style = []
        for name, css, enabled, disabled in (
            ('bold', 'font-weight', 'bold', 'normal'),
            ('italic', 'font-style', 'italic', 'normal'),
            ('underline', 'text-decoration', 'underline', 'none'),
        ):
            if name in run:
                style.append(f'{css}:{enabled if run[name] else disabled}')
        for name, css in (('color', 'color'), ('background', 'background-color')):
            if name in run:
                style.append(f'{css}:{run[name]}')
        parts.append(Markup('<span style="{}">{}</span>').format(';'.join(style), run['text']))
    result = Markup('').join(parts)
    wrapper_style = []
    if 'align' in formatting:
        wrapper_style.append(f'display:block;text-align:{formatting["align"]}')
    if 'font' in formatting:
        wrapper_style.append(f'font-family:{FONT_FAMILIES[formatting["font"]]}')
    if wrapper_style:
        result = Markup('<span style="{}">{}</span>').format(';'.join(wrapper_style), result)
    if link and formatting.get('href'):
        result = Markup('<a href="{}" style="color:inherit">{}</a>').format(formatting['href'], result)
    return result


def apply_text_markup(element, block, key):
    for child in list(element):
        element.remove(child)
    anchor = next((node for node in [element, *element.iterancestors()] if node.tag == 'a'), None)
    fragment = html.fragment_fromstring(str(text_markup(block, key, link=anchor is None)), create_parent='span')
    element.text = fragment.text
    element.extend(fragment)
    formatting = block.get('rich_text', {}).get(key, {})
    if anchor is not None and 'href' in formatting:
        if formatting['href']:
            anchor.set('href', formatting['href'])
        else:
            anchor.attrib.pop('href', None)


def link_markup(markup, block):
    if not any('href' in value for value in block.get('rich_text', {}).values()):
        return markup
    validate_rich_text(block)
    root = html.fragment_fromstring(str(markup), create_parent='div')
    for element in root.xpath('.//*[@data-ae-field]'):
        formatting = block.get('rich_text', {}).get(element.get('data-ae-field'), {})
        if 'href' not in formatting:
            continue
        anchor = next((node for node in [element, *element.iterancestors()] if node.tag == 'a'), None)
        if anchor is not None:
            if formatting['href']:
                anchor.set('href', formatting['href'])
            else:
                anchor.attrib.pop('href', None)
        else:
            for previous in list(element.iterdescendants('a')):
                previous.drop_tag()
            if formatting['href']:
                link = html.Element('a', href=formatting['href'], style='color:inherit')
                link.text = element.text
                element.text = None
                link.extend(list(element))
                element.append(link)
    return Markup(str(escape(root.text or '')) + ''.join(html.tostring(node, encoding='unicode', with_tail=True) for node in root))
