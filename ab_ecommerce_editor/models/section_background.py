import hashlib
import re
from urllib.parse import quote

from lxml import html
from markupsafe import Markup, escape

from odoo import _
from odoo.exceptions import ValidationError

from .card_text import card_text_fields
from .section_icon import apply_icons
from .section_gallery import apply_section_galleries


BACKGROUND_ID = re.compile(r'bg_[a-f0-9]{24}')
BACKGROUND_COLOR = re.compile(r'#[a-fA-F0-9]{6}')
PROTECTED_CLASSES = {'oe_product', 'oe_product_cart', 'ab-storefront-product-card', 'ab-storefront-category-card'}


def validate_backgrounds(values):
    if not isinstance(values, dict) or len(values) > 64 or any(
        not isinstance(key, str) or not BACKGROUND_ID.fullmatch(key)
        or not isinstance(color, str) or not BACKGROUND_COLOR.fullmatch(color)
        for key, color in values.items()
    ):
        raise ValidationError(_('This design style is not supported.'))


def validate_background_images(values):
    from .editor_document import validate_url

    if not isinstance(values, dict) or len(values) > 64:
        raise ValidationError(_('This design style is not supported.'))
    for key, value in values.items():
        if not isinstance(key, str) or not BACKGROUND_ID.fullmatch(key):
            raise ValidationError(_('This design style is not supported.'))
        validate_url(value, image=True)


def apply_background_images(root, values=None):
    values = {} if values is None else values
    validate_background_images(values)
    for node in root.iter():
        key = node.get('data-ae-background')
        if key not in values:
            continue
        source = values[key]
        image = 'url("' + quote(source, safe='/:?&=.%#@+,-_~') + '")' if source else 'none'
        node.set('style', (node.get('style') or '') + f';background-image:{image}!important;background-size:cover!important;background-position:center!important;background-repeat:no-repeat!important')
    return root


def validate_section_sizes(values):
    if not isinstance(values, dict) or len(values) > 64:
        raise ValidationError(_('This design style is not supported.'))
    for key, size in values.items():
        if not isinstance(key, str) or not BACKGROUND_ID.fullmatch(key) or not isinstance(size, dict) or set(size) != {'width', 'height'}:
            raise ValidationError(_('This design style is not supported.'))
        if type(size['width']) is not int or not 1 <= size['width'] <= 100 or type(size['height']) is not int or not 0 <= size['height'] <= 1600:
            raise ValidationError(_('A design value is outside the supported range.'))


def validate_section_images(values):
    from .editor_document import validate_url

    if not isinstance(values, dict) or len(values) > 64:
        raise ValidationError(_('This design style is not supported.'))
    for key, value in values.items():
        if not isinstance(key, str) or not re.fullmatch(r'image_[a-f0-9]{24}', key) or not value:
            raise ValidationError(_('This design style is not supported.'))
        validate_url(value, image=True)


def apply_section_design(root, sizes=None, images=None):
    sizes = {} if sizes is None else sizes
    images = {} if images is None else images
    validate_section_sizes(sizes)
    validate_section_images(images)
    tree = root.getroottree()
    prefix = tree.getpath(root)
    for node in root.iter():
        size = sizes.get(node.get('data-ae-background'))
        if size:
            classes = set((node.get('class') or '').split())
            classes.add('ae-section-resized')
            declarations = f";--ae-section-width:{size['width']}%"
            if size['height']:
                classes.add('ae-section-resized-height')
                declarations += f";--ae-section-height:{size['height']}px"
            node.set('class', ' '.join(sorted(classes)))
            node.set('style', (node.get('style') or '') + declarations)
        if node.tag != 'img' or not node.get('src'):
            continue
        source = node.get('data-ae-original-src', node.get('src'))
        identity = tree.getpath(node)[len(prefix):] + ':' + source
        key = node.get('data-ae-gallery-image') or 'image_' + hashlib.sha256(identity.encode()).hexdigest()[:24]
        node.set('data-ae-image', key)
        node.set('data-ae-original-src', source)
        for attribute in ('srcset', 'sizes', 'data-src', 'data-srcset'):
            if node.get(attribute) is not None and node.get('data-ae-original-' + attribute) is None:
                node.set('data-ae-original-' + attribute, node.get(attribute))
        picture = next((parent for parent in node.iterancestors() if parent.tag == 'picture'), None)
        for source_node in picture.iter('source') if picture is not None else []:
            if source_node.get('srcset') is not None and source_node.get('data-ae-original-srcset') is None:
                source_node.set('data-ae-original-srcset', source_node.get('srcset'))
        if key in images:
            node.set('src', images[key])
            for attribute in ('srcset', 'sizes', 'data-src', 'data-srcset'):
                node.attrib.pop(attribute, None)
            for source_node in picture.iter('source') if picture is not None else []:
                source_node.attrib.pop('srcset', None)
    return root


def apply_backgrounds(root, values=None, icons=None, icon_colors=None, sizes=None, images=None, galleries=None, background_images=None):
    apply_icons(root, icons, icon_colors)
    values = {} if values is None else values
    validate_backgrounds(values)
    card_text_fields(root)
    tree = root.getroottree()
    prefix = tree.getpath(root)
    for node in root.iter():
        if node.get('data-ae-card-text'):
            key = 'bg_' + hashlib.sha256(node.get('data-ae-field').encode()).hexdigest()[:24]
            node.set('data-ae-background', key)
            if key in values:
                node.set('style', (node.get('style') or '') + f';background-color:{values[key]}!important;background-image:none!important')
            continue
        if 'ab-storefront-product-card' in (node.get('class') or '').split():
            identifiers = node.xpath('./input[@name="product_template_id"]/@value')
            if identifiers and re.fullmatch(r'[1-9][0-9]*', identifiers[0]):
                scope = next((ancestor for ancestor in node.iterancestors() if ancestor.tag == 'section' and (ancestor is root or root in ancestor.iterancestors())), root)
                identity = f'product_card:{tree.getpath(scope)[len(prefix):]}:{identifiers[0]}'
                key = 'bg_' + hashlib.sha256(identity.encode()).hexdigest()[:24]
                node.set('data-ae-background', key)
                node.set('data-ae-background-kind', 'product_card')
                if key in values:
                    node.set('style', (node.get('style') or '') + f';--ae-card-background:{values[key]};background-color:{values[key]}!important;background-image:none!important')
            continue
        if node.tag not in ('section', 'article', 'div', 'a', 'button'):
            continue
        if any(
            PROTECTED_CLASSES.intersection((ancestor.get('class') or '').split())
            or ancestor.get('data-oe-model') not in (None, 'ir.ui.view')
            for ancestor in [node, *node.iterancestors()]
            if ancestor is root or root in ancestor.iterancestors()
        ):
            continue
        path = tree.getpath(node)[len(prefix):]
        key = 'bg_' + hashlib.sha256(path.encode()).hexdigest()[:24]
        node.set('data-ae-background', key)
        if key in values:
            node.set('style', (node.get('style') or '') + f';background-color:{values[key]}!important;background-image:none!important')
            if 'carousel' in (node.get('class') or '').split() or node.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " carousel ")]'):
                node.set('class', (node.get('class') or '') + ' ae-carousel-background')
                node.set('style', node.get('style') + f';--ae-carousel-background:{values[key]}')
    return apply_background_images(apply_section_galleries(apply_section_design(root, sizes, images), galleries), background_images)


def apply_carousel_background(root, color=None):
    if color is None:
        return root
    if not isinstance(color, str) or not BACKGROUND_COLOR.fullmatch(color):
        raise ValidationError(_('This design style is not supported.'))
    for node in root.iter():
        if not {'ab-storefront-hero-slider', 'carousel', 'carousel-inner', 'carousel-item'}.intersection((node.get('class') or '').split()):
            continue
        node.set('style', (node.get('style') or '') + f';background-color:{color}!important;background-image:none!important;--ae-carousel-background:{color}!important;--ae-section-background:{color}!important')
    return root


def background_markup(markup, values=None, icons=None, icon_colors=None, sizes=None, images=None, galleries=None, carousel_background=None, background_images=None):
    root = html.fragment_fromstring(str(markup), create_parent='div')
    apply_backgrounds(root, values, icons, icon_colors, sizes, images, galleries, background_images)
    apply_carousel_background(root, carousel_background)
    return Markup(str(escape(root.text or '')) + ''.join(html.tostring(node, encoding='unicode', with_tail=True) for node in root))
