import hashlib
import re

from lxml import html
from markupsafe import Markup, escape

from .rich_text import apply_text_markup


CARD_TEXT_KEY = re.compile(r'text_card_[a-f0-9]{64}')
CARD_TEXT_SELECTORS = {
    'name': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-product-name ")]/a',
    'category': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-product-category ")]',
    'offer': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-card-offer-terms ")]/strong',
    'details': './/details/summary',
    'description': './/details/p',
    'badge': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-offer-badge ")]',
}


def card_text_fields(root):
    fields = []
    for card in root.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-product-card ") or contains(concat(" ", normalize-space(@class), " "), " ab-storefront-category-card ") or contains(concat(" ", normalize-space(@class), " "), " ab-storefront-testimonial-card ") or contains(concat(" ", normalize-space(@class), " "), " ab-editor-products ")]'):
        if 'ab-editor-products' in (card.get('class') or '').split():
            identifier = 'product_section'
            selectors = {
                'section_title': './div[contains(concat(" ", normalize-space(@class), " "), " container ")]/div[contains(concat(" ", normalize-space(@class), " "), " ab-editor-products__heading ")]/h2',
                'section_action': './div[contains(concat(" ", normalize-space(@class), " "), " container ")]/div[contains(concat(" ", normalize-space(@class), " "), " ab-editor-products__heading ")]/a',
                'banner_title': './div[contains(concat(" ", normalize-space(@class), " "), " container ")]/div[contains(concat(" ", normalize-space(@class), " "), " ab-editor-products__body ")]/a[contains(concat(" ", normalize-space(@class), " "), " ab-editor-products__banner ")]/strong',
            }
        elif 'ab-storefront-category-card' in (card.get('class') or '').split():
            category = re.search(r'/shop/category/(?:[^/?#]*-)?([1-9][0-9]*)/?(?:[?#].*)?$', card.get('href') or '')
            if not category:
                continue
            identifier = 'category:' + category[1]
            selectors = {
                'category_name': './div[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-category-content ")]/strong',
                'category_action': './/div[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-category-action ")]',
            }
        elif 'ab-storefront-testimonial-card' in (card.get('class') or '').split():
            images = card.xpath('.//img/@src')
            testimonial = next((match for image in images if (match := re.search(r'/web/image/ab_ecommerce_customer_testimonial/([1-9][0-9]*)/image_(?:1024|1920)(?:[?#].*)?$', image))), None)
            if not testimonial:
                continue
            identifier = 'testimonial:' + testimonial[1]
            selectors = {
                'review_platform': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-testimonial-source-badge ")]/span',
                'review_customer': './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-testimonial-source-type ")]/*[self::span or self::strong]',
            }
        else:
            identifiers = card.xpath('./input[@name="product_template_id"]/@value')
            if not identifiers or not re.fullmatch(r'[1-9][0-9]*', identifiers[0]):
                continue
            identifier = identifiers[0]
            selectors = CARD_TEXT_SELECTORS
        for role, selector in selectors.items():
            for index, node in enumerate(card.xpath(selector)):
                original = node.get('data-ae-original', node.text_content().strip())
                if not original or len(original) > 4000:
                    continue
                identity = f'{identifier}:{role}:{index}:{original}'
                key = 'text_card_' + hashlib.sha256(identity.encode()).hexdigest()
                node.set('data-ae-field', key)
                node.set('data-ae-card-text', role)
                node.set('data-ae-original', original)
                fields.append((key, node))
    return fields


def card_text_markup(markup, block):
    root = html.fragment_fromstring(str(markup), create_parent='div')
    for key, node in card_text_fields(root):
        if key in block.get('content', {}):
            apply_text_markup(node, block, key)
    return Markup(str(escape(root.text or '')) + ''.join(html.tostring(node, encoding='unicode', with_tail=True) for node in root))
