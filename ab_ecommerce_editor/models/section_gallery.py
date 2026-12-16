import hashlib
import re
from copy import deepcopy

from lxml import html

from odoo import _
from odoo.exceptions import ValidationError


GALLERY_ID = re.compile(r'gallery_[a-f0-9]{24}')
IMAGE_ID = re.compile(r'image_[a-f0-9]{24}')
MAX_GALLERY_IMAGES = 24


def validate_section_galleries(values):
    from .editor_document import validate_url

    if not isinstance(values, dict) or len(values) > 8:
        raise ValidationError(_('This design style is not supported.'))
    for key, images in values.items():
        if not isinstance(key, str) or not GALLERY_ID.fullmatch(key) or not isinstance(images, list) or len(images) > MAX_GALLERY_IMAGES:
            raise ValidationError(_('This design style is not supported.'))
        seen = set()
        for image in images:
            if not isinstance(image, dict) or set(image) != {'key', 'src', 'alt'}:
                raise ValidationError(_('This design style is not supported.'))
            if not isinstance(image['key'], str) or not IMAGE_ID.fullmatch(image['key']) or image['key'] in seen:
                raise ValidationError(_('This design style is not supported.'))
            if not isinstance(image['alt'], str) or len(image['alt']) > 512 or not isinstance(image['src'], str) or not image['src']:
                raise ValidationError(_('This design style is not supported.'))
            validate_url(image['src'], image=True)
            seen.add(image['key'])


def apply_section_galleries(root, values=None):
    values = {} if values is None else values
    validate_section_galleries(values)
    tree = root.getroottree()
    prefix = tree.getpath(root)
    carousels = ([root] if 'carousel' in (root.get('class') or '').split() else []) + root.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " carousel ")]')
    for carousel in carousels:
        if not ('s_carousel' in (carousel.get('class') or '').split() or any('ab-storefront-hero-slider' in (parent.get('class') or '').split() for parent in carousel.iterancestors())):
            continue
        inner = next((node for node in carousel if 'carousel-inner' in (node.get('class') or '').split()), None)
        if inner is None:
            continue
        identity = tree.getpath(carousel)[len(prefix):] + ':' + (carousel.get('id') or '')
        key = carousel.get('data-ae-gallery') or 'gallery_' + hashlib.sha256(identity.encode()).hexdigest()[:24]
        carousel.set('data-ae-gallery', key)
        carousel.set('data-ae-gallery-limit', str(MAX_GALLERY_IMAGES))
        if not carousel.get('id'):
            carousel.set('id', 'ae_' + key)
        if key not in values:
            continue
        originals = {}
        for slide in inner:
            images = slide.xpath('.//img[@data-ae-image]')
            image = next((node for node in images if 'ab-storefront-banner-art' in (node.get('class') or '').split()), images[0] if images else None)
            if image is not None:
                originals[image.get('data-ae-image')] = slide
        for node in list(inner):
            inner.remove(node)
        inner.text = None
        entries = values[key]
        for index, entry in enumerate(entries):
            original = originals.get(entry['key'])
            if original is not None:
                slide = deepcopy(original)
                image = slide.xpath('.//img[@data-ae-image=$key]', key=entry['key'])[0]
            else:
                slide = html.Element('div', {'class': 'carousel-item ab-storefront-banner'})
                image = html.Element('img', {'class': 'ab-storefront-banner-art', 'loading': 'lazy'})
                slide.append(image)
            classes = [name for name in (slide.get('class') or '').split() if name not in {'active', 'carousel-item-next', 'carousel-item-prev', 'carousel-item-start', 'carousel-item-end'}]
            if index == 0:
                classes.append('active')
            slide.set('class', ' '.join(classes))
            if image.get('src') != entry['src']:
                for attribute in ('srcset', 'sizes', 'data-src', 'data-srcset'):
                    image.attrib.pop(attribute, None)
                picture = next((node for node in image.iterancestors() if node.tag == 'picture'), None)
                for source in picture.iter('source') if picture is not None else []:
                    source.attrib.pop('srcset', None)
            image.set('src', entry['src'])
            image.set('alt', entry['alt'])
            image.set('data-ae-image', entry['key'])
            image.set('data-ae-gallery-image', entry['key'])
            image.set('data-ae-original-src', entry['src'])
            inner.append(slide)
        classes = set((carousel.get('class') or '').split())
        if entries:
            classes.discard('ae-carousel-empty')
        else:
            classes.add('ae-carousel-empty')
        carousel.set('class', ' '.join(sorted(classes)))
        indicator_nodes = carousel.xpath('./*[contains(concat(" ", normalize-space(@class), " "), " carousel-indicators ")]')
        if not indicator_nodes and len(entries) > 1:
            indicators = html.Element('div', {'class': 'carousel-indicators'})
            carousel.insert(0, indicators)
            indicator_nodes.append(indicators)
        for indicators in indicator_nodes:
            for node in list(indicators):
                indicators.remove(node)
            for index, entry in enumerate(entries):
                indicator = html.Element('button', type='button')
                indicators.append(indicator)
                indicator.set('data-bs-target', '#' + (carousel.get('id') or ''))
                indicator.set('data-bs-slide-to', str(index))
                indicator.set('aria-label', entry['alt'] or str(index + 1))
                if index == 0:
                    indicator.set('class', 'active')
                    indicator.set('aria-current', 'true')
            if len(entries) < 2:
                indicators.set('hidden', 'hidden')
            else:
                indicators.attrib.pop('hidden', None)
        for control in carousel.xpath('./*[@data-bs-slide]'):
            if len(entries) < 2:
                control.set('hidden', 'hidden')
            else:
                control.attrib.pop('hidden', None)
    return root
