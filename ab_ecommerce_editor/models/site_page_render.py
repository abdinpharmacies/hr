import hashlib
import re

from lxml import etree, html

from odoo import fields, models
from odoo.http import request

from .editor_document import validate_website
from .component_design import component_attributes
from .native_sections import NATIVE_TYPE, assemble_native, native_parts, page_root, preview_catalog
from .rich_text import apply_text_markup
from .section_background import apply_backgrounds
from .card_text import card_text_fields
from .site_map import SHARED_REGIONS


def normalize_native_path(path, deal=None):
    match = re.fullmatch(r'(/shop(?:/(?:category|offers))?)/page/[0-9]+', path)
    if match:
        path = match.group(1)
    return '/shop/offers' if path == '/shop/category' and deal == 'discount' else path


def editable_headings(wrap):
    for element in wrap.xpath('.//h1[not(*)] | .//h2[not(*)] | .//h3[not(*)]'):
        if any(
            set((ancestor.get('class') or '').split()) & {
                'oe_product', 'oe_product_cart', 'o_wsale_product_information',
                'ab-storefront-product-card', 'ab-storefront-products-grid',
            } or ancestor.get('itemtype') or ancestor.tag == 'form'
            for ancestor in element.iterancestors()
        ):
            continue
        text = (element.text or '').strip()
        if not text or len(text) > 4000:
            continue
        tree = element.getroottree()
        relative_path = tree.getpath(element)[len(tree.getpath(wrap)):]
        identity = relative_path + ':' + text
        yield 'text_' + hashlib.sha256(identity.encode()).hexdigest(), element


def editable_text_fields(wrap):
    excluded_tags = {'script', 'style', 'noscript', 'input', 'textarea', 'select', 'option', 'svg', 'canvas', 'i'}
    excluded_classes = {
        'oe_product', 'oe_product_cart', 'o_wsale_product_information', 'oe_currency_value',
        'ab-storefront-product-card', 'ab-storefront-products-grid', 's_website_form_mark',
        'css_quantity', 'o_not_editable',
    }
    def protected(element):
        return any(
            node.tag in excluded_tags or node.get('itemtype')
            or node.get('itemprop') in {'price', 'lowPrice', 'highPrice', 'priceCurrency', 'sku', 'gtin13', 'gtin14'}
            or node.get('id') in ('products_grid', 'products_grid_before', 'o_wsale_offcanvas')
            or set((node.get('class') or '').split()) & excluded_classes
            or node.get('aria-hidden') == 'true' or 'data-oe-readonly' in node.attrib
            or node.get('data-oe-model') not in (None, 'ir.ui.view')
            for node in [element, *element.iterancestors()]
        )
    headings = [(key, element) for key, element in editable_headings(wrap) if not protected(element)]
    heading_nodes = {element for _, element in headings}
    card_fields = card_text_fields(wrap)
    tree = wrap.getroottree()
    root_path = tree.getpath(wrap)
    fragments = []
    for element in list(wrap.iter()):
        if not isinstance(element.tag, str):
            continue
        for slot in ('text', 'tail'):
            parent = element if slot == 'text' else element.getparent()
            value = getattr(element, slot)
            if parent is None or parent is wrap or not value or not value.strip() or len(value.strip()) > 4000:
                continue
            ancestors = [parent, *parent.iterancestors()]
            if protected(parent) or any(node in heading_nodes or node.get('data-ae-card-text') for node in ancestors):
                continue
            identity = tree.getpath(element)[len(root_path):] + ':' + slot + ':' + value.strip()
            key = 'text_' + hashlib.sha256(identity.encode()).hexdigest()
            fragments.append((key, element, slot, value))
    fields = list(headings) + card_fields
    for key, element, slot, value in fragments:
        node = html.Element('span', {'class': 'ab-editor-native-text'})
        node.text = value.strip()
        prefix = value[:len(value) - len(value.lstrip())]
        suffix = value[len(value.rstrip()):]
        setattr(element, slot, prefix or None)
        node.tail = suffix or None
        if slot == 'text':
            element.insert(0, node)
        else:
            element.addnext(node)
        fields.append((key, node))
    return fields


def header_background_values(element, values):
    values = dict(values or {})
    if not values:
        return values
    apply_backgrounds(element)
    search = './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-search ")]'
    roles = (
        search,
        search + '//*[contains(concat(" ", normalize-space(@class), " "), " input-group ")]',
        search + '//*[contains(concat(" ", normalize-space(@class), " "), " oe_search_button ")]',
        './/*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-main-nav ")]//*[contains(concat(" ", normalize-space(@class), " "), " ab-storefront-location-trigger ")]',
    )
    for selector in roles:
        nodes = element.xpath(selector)
        keys = [node.get('data-ae-background') for node in nodes]
        colors = {values[key] for key in keys if key in values}
        if len(colors) == 1:
            color = colors.pop()
            for key in keys:
                if key:
                    values.setdefault(key, color)
    return values


def render_site_page(markup, snapshot, language, render_block, preview=False, section_only=False, path=None, document_id=None):
    tree = html.document_fromstring(markup)
    region = SHARED_REGIONS.get(path)
    if region:
        roots = tree.xpath(f'//*[@id="wrapwrap"]/{region}')
        wrap = roots[0] if roots else None
    else:
        wrap = page_root(tree)
    if wrap is None:
        return markup
    blocks = snapshot['blocks'][language]
    native = next((block for block in blocks if block['type'] == 'storefront_page'), None)
    parts = native_parts(wrap, path) if path else []
    available = {part['type'] for part in parts}
    if not preview and native is None and any(block.get('active', True) and NATIVE_TYPE.fullmatch(block['type']) and block['type'] not in available for block in blocks):
        return markup
    if native and not preview and not native.get('content') and not native.get('style') and len(blocks) == 1:
        return markup
    if region:
        for node in wrap.xpath('.//*[@data-ab-location-label or @data-ab-location-status or @data-ab-current-location] | .//*[contains(concat(" ", normalize-space(@class), " "), " my_cart_quantity ") or contains(concat(" ", normalize-space(@class), " "), " my_wish_quantity ") or contains(concat(" ", normalize-space(@class), " "), " ab-storefront-actions ") or contains(concat(" ", normalize-space(@class), " "), " ab-storefront-language-item ")]'):
            node.set('data-oe-readonly', '1')
    for key, element in editable_text_fields(wrap):
        element.set('data-ae-field', key)
        if preview:
            element.set('data-ae-original', element.text or '')
        if native and key in native.get('content', {}):
            apply_text_markup(element, native, key)
    if preview and parts:
        for part in parts:
            apply_backgrounds(part['element'])
            part['element'].set('data-ae-native-type', part['type'])
        preview_catalog(tree, wrap, parts, document_id)
    if native is None:
        wrap.set('class', (wrap.get('class') or '') + ' ab-editor-native-layout')
        def apply_part(element, block, part):
            element.set('data-ae-section-layout', block.get('style', {}).get('section_layout', 'standard'))
            backgrounds = block.get('style', {}).get('backgrounds')
            if region == 'header':
                backgrounds = header_background_values(element, backgrounds)
            apply_backgrounds(element, backgrounds, block.get('style', {}).get('icons'), block.get('style', {}).get('icon_colors'), block.get('style', {}).get('section_sizes'), block.get('style', {}).get('section_images'), block.get('style', {}).get('section_galleries'), block.get('style', {}).get('background_images'))
            for node in element.iter():
                key = node.get('data-ae-field')
                if key and key in block.get('content', {}):
                    apply_text_markup(node, block, key)
            attributes = component_attributes(block)
            if part['column'] == 'products':
                target = part['container']
            else:
                target = element
            for key, value in attributes.items():
                if key == 'style':
                    target.set(key, (target.get(key) or '') + ';' + value)
                else:
                    target.set(key, value)
            from ..controllers.editor_content import block_style
            element.set('style', (element.get('style') or '') + ';' + block_style(block.get('style', {})))
            element.set('class', (element.get('class') or '') + ' ae-visibility-' + block.get('style', {}).get('visibility', 'all'))
        assemble_native(wrap, parts, blocks, render_block, apply_part)
        from ..controllers.editor_content import block_style
        wrap.set('style', (wrap.get('style') or '') + ';' + block_style({**snapshot.get('design_tokens', {}), **snapshot.get('platform_overrides', {}).get('web', {})}))
    elif not section_only:
        original = list(wrap)
        original_text = wrap.text
        for child in original:
            wrap.remove(child)
        wrap.text = None
        for block in blocks:
            if block['type'] == 'storefront_page':
                if original_text and original_text.strip():
                    span = html.Element('span')
                    span.text = original_text
                    wrap.append(span)
                wrap.extend(original)
            elif block.get('active', True):
                for fragment in html.fragments_fromstring(str(render_block(block))):
                    if isinstance(fragment, etree._Element):
                        wrap.append(fragment)
    if native and native.get('style'):
        from ..controllers.editor_content import block_style
        wrap.set('style', (wrap.get('style') or '') + ';' + block_style(native['style']))
    if native:
        apply_backgrounds(wrap, native.get('style', {}).get('backgrounds'), native.get('style', {}).get('icons'), native.get('style', {}).get('icon_colors'), native.get('style', {}).get('section_sizes'), native.get('style', {}).get('section_images'), native.get('style', {}).get('section_galleries'), native.get('style', {}).get('background_images'))
    if preview:
        for image in tree.xpath('//img'):
            image.set('loading', 'eager')
        style = html.Element('style')
        hidden = '.o_frontend_to_backend_nav' if region else 'header#top,footer#bottom,.o_frontend_to_backend_nav'
        style.text = hidden + '{display:none!important}html,body,#wrapwrap{min-height:0!important}html,body{overflow:hidden!important}#wrapwrap{padding:0!important}*,*::before,*::after{animation:none!important;transition:none!important}'
        tree.find('head').append(style)
        wrap.set('data-ae-native-page', '1')
    return '<!DOCTYPE html>' + html.tostring(tree, encoding='unicode', method='html')


class EditorSitePageHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        modules = super()._get_translation_frontend_modules_name()
        return [*modules, 'ab_ecommerce_editor']

    @classmethod
    def _post_dispatch(cls, response):
        super()._post_dispatch(response)
        if not getattr(request, 'website', None) or request.httprequest.method != 'GET' or response.status_code != 200:
            return
        if response.mimetype != 'text/html':
            return
        path = request.httprequest.path.rstrip('/') or '/'
        languages = request.website.language_ids.mapped('url_code')
        parts = path.split('/', 2)
        if len(parts) > 1 and parts[1] in languages:
            path = '/' + (parts[2] if len(parts) > 2 else '')
        path = normalize_native_path(path, request.httprequest.args.get('deal'))
        preview_id = request.httprequest.args.get('ae_preview')
        model = request.env['ab_ecommerce_editor_document']
        language = 'ar_001' if (request.env.lang or '').startswith('ar') else 'en_US'

        def render_block(block):
            from ..controllers.editor_content import block_style
            return request.env['ir.ui.view']._render_template('ab_ecommerce_editor.site_page_block', {
                'block': block, 'block_style': block_style,
            })

        if not preview_id and not path.startswith(('/editor/preview/', '/editor/site-map/', '/editor/theme-preview/', '/odoo', '/web/')):
            shared = request.website._ab_editor_live_shared_regions()
            if shared:
                response.flatten()
                markup = response.get_data(as_text=True)
                for document in shared:
                    markup = render_site_page(markup, document.published_revision_id.payload, language, render_block, path=document.native_path)
                response.set_data(markup)
        domain = fields.Domain([
            ('website_id', '=', request.website.id), ('company_id', '=', request.website.company_id.id),
            ('native_path', '=', path), ('active', '=', True),
        ])
        if preview_id:
            model.check_access('read')
            validate_website(request.website)
            document = model.search(domain & fields.Domain('id', '=', int(preview_id) if preview_id.isdigit() else 0), limit=1)
            if not document:
                return
            if request.httprequest.args.get('ae_source') == '1':
                snapshot = {'blocks': {language: [{'id': 'source', 'type': 'storefront_page', 'content': {}}] for language in ('en_US', 'ar_001')}}
            else:
                snapshot = document._snapshot()
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        else:
            document = model.sudo().search(domain & fields.Domain('published_revision_id', '!=', False), limit=1)
            if not document:
                return
            snapshot = document.published_revision_id.payload
        response.flatten()
        response.set_data(render_site_page(
            response.get_data(as_text=True), snapshot, language, render_block,
            preview=bool(preview_id), section_only=bool(preview_id and request.httprequest.args.get('section')),
            path=path, document_id=document.id,
        ))
