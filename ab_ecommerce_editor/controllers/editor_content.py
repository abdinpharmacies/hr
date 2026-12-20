import hashlib
import json
import re
from copy import deepcopy
from urllib.parse import urlencode

from lxml import html

from odoo import fields, http
from odoo.http import request

from ..models.themes import custom_theme_style


FONT_FAMILIES = {
    'system': 'system-ui, sans-serif',
    'arabic': 'Abdin Editor Arabic, sans-serif',
    'monospace': 'monospace',
    'georgia': 'Georgia, serif',
}


def block_style(style):
    theme = custom_theme_style(style)
    declarations = [theme] if theme else []
    for key, css in (('color', 'color'), ('background', 'background-color')):
        if key in style:
            declarations.append(f'{css}:{style[key]}')
    if 'background' in style:
        declarations.extend([f"--ae-section-background:{style['background']}", 'background-image:none'])
    if 'weight' in style:
        declarations.append(f"font-weight:{style['weight']};--ae-font-weight:{style['weight']}")
    if style.get('italic'):
        declarations.append('font-style:italic')
    if 'border_color' in style:
        declarations.append(f"border-color:{style['border_color']};border-style:solid")
    if 'border_width' in style:
        declarations.append(f"border-width:{style['border_width']}px;border-style:solid")
    if 'mobile_size' in style:
        declarations.append(f"--ae-mobile-size:{style['mobile_size']}px")
    if 'font' in style:
        declarations.append(f"font-family:{FONT_FAMILIES[style['font']]}")
    for key, css in (('size', 'font-size'), ('padding', 'padding'), ('radius', 'border-radius')):
        if key in style:
            declarations.append(f"{css}:{style[key]}px")
    if 'align' in style:
        declarations.append(f"text-align:{style['align']}")
    return ';'.join(declarations)


class EditorContent(http.Controller):
    def _theme_region_markup(self, markup, website, theme_id):
        from ..models.site_page_render import render_site_page

        language = 'ar_001' if (request.env.lang or '').startswith('ar') else 'en_US'
        def render_block(block):
            return request.env['ir.ui.view']._render_template('ab_ecommerce_editor.site_page_block', {'block': block, 'block_style': block_style})
        for document in request.env['ab_ecommerce_editor_document']._shared_theme_documents(website, theme_id):
            markup = render_site_page(markup, document._snapshot(), language, render_block, path=document.native_path)
        return markup

    @http.route('/editor/theme-preview/<int:website_id>/<string:variant>', type='http', auth='user', website=True, methods=['GET'], sitemap=False, multilang=False)
    def homepage_theme_preview(self, website_id, variant, lang='en_US', **kwargs):
        from ..models.homepage_content import default_home_blocks

        if website_id != request.website.id:
            return request.not_found()
        model = request.env['ab_ecommerce_editor_document']
        info = model.homepage_theme_state(website_id)
        language = request.env['res.lang'].search(fields.Domain('code', '=', lang), limit=1)
        if language:
            request.update_context(lang=language.code)
            request.lang = request.env['res.lang']._get_data(code=language.code)
        request.website = request.website.with_env(request.env)
        language = 'ar_001' if (request.env.lang or '').startswith('ar') else 'en_US'
        blocks, style = default_home_blocks(), {}
        if variant != 'standard':
            choice = next((theme for theme in info['themes'] if theme['id'] == variant), None)
            document_id = choice['document_id'] if choice else info['document_id'] if variant in ('draft', 'published') else False
            if not document_id:
                return request.not_found()
            document = request.env['ab_ecommerce_editor_document'].browse(document_id).exists()
            if not document or variant == 'published' and not document.published_revision_id:
                return request.not_found()
            snapshot = document.published_revision_id.payload if variant == 'published' else document._snapshot()
            blocks = snapshot['blocks'][language]
            style = {**snapshot.get('design_tokens', {}), **snapshot.get('platform_overrides', {}).get('web', {})}
        response = request.render('ab_ecommerce_editor.homepage_preview', {'ae_home_blocks': blocks, 'ae_home_style': style})
        response.flatten()
        response.set_data(self._theme_region_markup(response.get_data(as_text=True), request.website, document.id if variant != 'standard' else False))
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/editor/storefront-section/<int:website_id>', type='http', auth='user', website=True, methods=['GET'], sitemap=False, multilang=False)
    def storefront_section_preview(self, website_id, block='', lang='en_US', **kwargs):
        from ..models.editor_document import validate_blocks, validate_website
        from ..models.homepage_content import homepage_sections

        request.env['ab_ecommerce_editor_document'].check_access('read')
        website = request.env['website'].browse(website_id).exists()
        if not website or website != request.website or len(block) > 2000000:
            return request.not_found()
        validate_website(website)
        try:
            value = json.loads(block)
        except (ValueError, TypeError):
            return request.not_found()
        validate_blocks([value], allow_homepage=True)
        if value['type'] not in {item['type'] for item in homepage_sections()}:
            return request.not_found()
        if lang in ('en_US', 'ar_001'):
            request.update_context(lang=lang, website_id=website.id)
        request.website = request.env['website'].browse(website.id)
        value = request.env['ab_ecommerce_editor_document'].new({'website_id': website.id})._resolve_component_designs([value])[0]
        response = request.render('ab_ecommerce_editor.homepage_preview', {
            'ae_home_blocks': [value], 'ae_home_style': {}, 'ae_preview_section': value['type'],
            'no_header': True, 'no_footer': True,
        })
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/editor/product-section/<int:website_id>', type='http', auth='user', website=True, methods=['GET'], sitemap=False, multilang=False)
    def product_section_preview(self, website_id, block='', lang='en_US', **kwargs):
        from ..models.editor_document import validate_blocks, validate_website

        model = request.env['ab_ecommerce_editor_document']
        model.check_access('read')
        website = request.env['website'].browse(website_id).exists()
        if not website or request.website != website or len(block) > 2000000:
            return request.not_found()
        validate_website(website)
        try:
            value = json.loads(block)
        except (ValueError, TypeError):
            return request.not_found()
        validate_blocks([value])
        if value['type'] != 'product_section':
            return request.not_found()
        if lang in ('en_US', 'ar_001'):
            request.update_context(lang=lang, website_id=website.id)
        request.website = request.env['website'].browse(website.id)
        value = request.env['ab_ecommerce_editor_document'].new({'website_id': website.id})._resolve_component_designs([value])[0]
        response = request.render('ab_ecommerce_editor.product_section_preview', {'block': value, 'website': request.env['website'].browse(website.id), 'block_style': block_style})
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/editor/product-section/render', type='jsonrpc', auth='user', website=True, methods=['POST'])
    def product_section_render(self, website_id, block, lang='en_US'):
        from odoo.exceptions import AccessError

        if request.website.id != website_id:
            raise AccessError(request.env._('Choose a website in your allowed companies.'))
        response = self.product_section_preview(website_id, block=json.dumps(block), lang=lang)
        if response.status_code != 200:
            raise AccessError(request.env._('Choose a website in your allowed companies.'))
        response.flatten()
        request.future_response.headers['Cache-Control'] = 'private, no-store'
        return response.get_data(as_text=True)

    @http.route('/editor/template-preview/<int:template_id>', type='http', auth='user', website=True, methods=['GET'], sitemap=False, multilang=False)
    def template_preview(self, template_id, lang=None, **kwargs):
        from ..models.homepage_content import homepage_sections

        template = request.env['ab_ecommerce_editor_template'].with_context(active_test=False).search(fields.Domain([
            ('id', '=', template_id), ('website_id', '=', request.website.id),
        ]), limit=1)
        if not template:
            return request.not_found()
        if lang:
            language = request.env['res.lang'].search(fields.Domain('code', '=', lang), limit=1)
            if language:
                request.update_context(lang=language.code)
                request.lang = request.env['res.lang']._get_data(code=language.code)
                template = template.with_context(lang=language.code)
        request.website = request.website.with_env(request.env)
        blocks = request.env['ab_ecommerce_editor_document'].new({'website_id': template.website_id.id})._resolve_component_designs(template.blocks or [])
        homepage_types = {section['type'] for section in homepage_sections()}
        if any(block['type'] in homepage_types for block in blocks):
            section = kwargs.get('section')
            if section:
                candidates = [block for block in blocks if block['type'] == section]
                block_id = kwargs.get('block_id')
                blocks = [block for block in candidates if block['id'] == block_id] if block_id else candidates[:1]
                if not blocks:
                    blocks = candidates[:1]
                if not blocks:
                    return request.not_found()
            response = request.render('ab_ecommerce_editor.homepage_preview', {
                'ae_home_blocks': blocks, 'ae_home_style': template.design_tokens or {},
                'ae_preview_section': section, 'no_header': True, 'no_footer': True,
            })
            response.flatten()
            tree = html.document_fromstring(response.get_data(as_text=True))
            tree.find('body').set('data-ae-template-id', str(template.id))
            style = html.Element('style')
            style.text = 'html,body{margin:0;overflow:hidden}html,body,#wrapwrap{min-height:0!important}*,*::before,*::after{animation:none!important;transition:none!important}'
            tree.find('head').append(style)
            response.set_data('<!DOCTYPE html>' + html.tostring(tree, encoding='unicode', method='html'))
        else:
            response = request.render('ab_ecommerce_editor.template_card_preview', {
                'template': template, 'block_style': block_style, 'template_blocks': blocks,
                'website': request.website,
            })
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/editor/site-map/region-preview/<int:website_id>/<string:region>', type='http', auth='user', website=True, methods=['GET'], sitemap=False, multilang=False)
    def site_map_region_preview(self, website_id, region, lang=None, **kwargs):
        from ..models.editor_document import validate_website

        if website_id != request.website.id or region not in ('header', 'footer'):
            return request.not_found()
        request.env['ab_ecommerce_editor_document'].check_access('read')
        validate_website(request.website)
        from ..models.site_page_render import render_site_page

        model = request.env['ab_ecommerce_editor_document']
        path = '/#top' if region == 'header' else '/#bottom'
        domain = fields.Domain([
            ('website_id', '=', website_id), ('native_path', '=', path), ('active', '=', True),
        ])
        preview_id = kwargs.get('ae_preview')
        if preview_id:
            document = model.search(domain & fields.Domain('id', '=', int(preview_id) if preview_id.isdigit() else 0), limit=1)
            if not document:
                return request.not_found()
            snapshot = document._snapshot()
            if kwargs.get('ae_source') == '1':
                snapshot = {'blocks': {language: [{'id': 'source', 'type': 'storefront_page', 'content': {}}] for language in ('en_US', 'ar_001')}}
        else:
            theme = kwargs.get('theme') or model.homepage_theme_state(website_id)['working']
            if theme != 'standard' and not re.fullmatch(r'theme_[1-9][0-9]*', theme):
                return request.not_found()
            theme_id = int(theme.removeprefix('theme_')) if theme != 'standard' else False
            document = model._shared_theme_documents(request.website, theme_id).filtered(lambda record: record.native_path == path)
            snapshot = document._snapshot() if document else None
        language = request.env['res.lang'].search(fields.Domain('code', '=', lang or request.env.lang), limit=1)
        if language:
            request.update_context(lang=language.code)
            request.lang = request.env['res.lang']._get_data(code=language.code)
            request.website = request.website.with_env(request.env)
        response = request.render('ab_ecommerce_editor.homepage_preview', {
            'ae_home_blocks': [], 'ae_home_style': {},
        })
        response.flatten()
        markup = response.get_data(as_text=True)
        if snapshot:
            def render_block(block):
                return request.env['ir.ui.view']._render_template('ab_ecommerce_editor.site_page_block', {'block': block, 'block_style': block_style})
            markup = render_site_page(markup, snapshot, 'ar_001' if (request.env.lang or '').startswith('ar') else 'en_US', render_block, preview=bool(preview_id), path=path, document_id=document.id)
        tree = html.document_fromstring(markup)
        anchor = 'top' if region == 'header' else 'bottom'
        elements = tree.xpath(f'//{region}[@id="{anchor}"]')
        wrappers = tree.xpath('//*[@id="wrapwrap"]')
        if not elements or not wrappers:
            return request.not_found()
        element, wrapper = elements[0], wrappers[0]
        element.getparent().remove(element)
        for child in list(wrapper):
            wrapper.remove(child)
        wrapper.text = None
        wrapper.append(element)
        for unsafe in tree.xpath('//script[not(@id="ae-native-catalog")] | //iframe | //object | //embed | //input | //textarea | //select'):
            unsafe.getparent().remove(unsafe)
        for node in tree.iter():
            for key in list(node.attrib):
                if key.lower().startswith('on'):
                    del node.attrib[key]
        style = html.Element('style')
        style.text = 'html,body,#wrapwrap{min-height:0!important;height:auto!important}#wrapwrap{display:block!important}#wrapwrap>header,#wrapwrap>footer{position:static!important;margin:0!important}'
        tree.find('head').append(style)
        response.set_data('<!doctype html>' + html.tostring(tree, encoding='unicode'))
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/editor/site-map/preview/<int:website_id>', type='http', auth='user', website=True, methods=['GET'], sitemap=False)
    def site_map_preview(self, website_id, path='/', **kwargs):
        catalog = request.env['ab_ecommerce_editor_document'].get_site_map(website_id)
        node = next((node for node in catalog['nodes'] if node['url'] == path), None)
        if not node or request.website.id != website_id:
            return request.not_found()
        target = f"/editor/preview/{node['document_id']}" if node['document_id'] else node['preview_url'] if node['url'] == '/' else node['url']
        return request.redirect(target, code=303)

    def _document(self, kind, slug):
        return request.env['ab_ecommerce_editor_document'].sudo().search(fields.Domain([
            ('website_id', '=', request.website.id),
            ('kind', '=', kind), ('slug', '=', slug), ('native_path', '=', False),
            ('active', '=', True), ('published_revision_id', '!=', False),
        ]), limit=1)

    def _localized(self, document, platform='web', capabilities=None, snapshot=None, language=None, revision=None):
        revision = revision if revision is not None else document.published_revision_id
        payload = deepcopy(snapshot if snapshot is not None else revision.payload)
        language = language or ('ar_001' if (request.env.lang or '').startswith('ar') else 'en_US')
        blocks = [block for block in payload['blocks'][language] if block.get('active', True)]
        if platform == 'flutter':
            blocks = [{key: value for key, value in block.items() if key != 'rich_text'} for block in blocks]
            for block in blocks:
                if 'style' in block:
                    for key in ('backgrounds', 'section_sizes', 'section_images', 'section_galleries'):
                        block['style'].pop(key, None)
            blocks = [
                {**{k: v for k, v in block.items() if k != 'html'}, 'type': 'text',
                 'body': html.fragment_fromstring(block['html'], create_parent=True).text_content()[:4000]}
                if block['type'] == 'website_section' else block for block in blocks
            ]
        unsupported = []
        if capabilities is not None:
            for block in blocks:
                if block['type'] not in capabilities:
                    unsupported.append(block['type'])
            blocks = [block if block['type'] in capabilities else {
                'id': block['id'], 'type': 'unsupported', 'fallback': block.get('title') or block.get('body') or '',
            } for block in blocks]
        return {
            'schema_version': 1,
            'version': revision.number,
            'revision_id': revision.id,
            'kind': payload['kind'],
            'slug': payload['slug'],
            'language': language,
            'title': payload['title'][language],
            'summary': payload['summary'][language],
            'category': payload['category'],
            'image_url': payload['image_url'],
            'blocks': blocks,
            'design_tokens': {**payload['design_tokens'], **payload['platform_overrides'][platform]},
            'seo': {
                'title': payload['seo']['title'][language],
                'description': payload['seo']['description'][language],
            },
            'unsupported_components': sorted(set(unsupported)),
            'published_at': revision.released_at.isoformat() + 'Z' if revision.released_at else None,
        }

    @http.route('/editor/<string:kind>/<string:slug>', type='http', auth='public', website=True, sitemap=True)
    def content_page(self, kind, slug, **kwargs):
        if kind not in ('page', 'blog'):
            return request.not_found()
        document = self._document(kind, slug)
        if not document:
            return request.not_found()
        content = self._localized(document)
        return request.render('ab_ecommerce_editor.public_content', {
            'content': content,
            'block_style': block_style,
            'is_editor_preview': False,
        })

    @http.route('/editor/preview/<int:document_id>', type='http', auth='user', website=True, methods=['GET'], sitemap=False)
    def content_preview(self, document_id, **kwargs):
        document = request.env['ab_ecommerce_editor_document'].search(fields.Domain([
            ('id', '=', document_id), ('website_id', '=', request.website.id),
        ]), limit=1)
        if not document:
            return request.not_found()
        language = kwargs.get('lang')
        if language in ('en_US', 'ar_001'):
            request.update_context(lang=language)
            request.lang = request.env['res.lang']._get_data(code=language)
            request.website = request.website.with_env(request.env)
            document = document.with_context(lang=language)
        if document.native_path:
            from ..models.site_map import SHARED_REGIONS
            region = SHARED_REGIONS.get(document.native_path)
            target = f'/editor/site-map/region-preview/{document.website_id.id}/{region}' if region else '/shop/category' if document.native_path == '/shop/offers' else document.native_path
            query = urlencode({
                **({'deal': 'discount'} if document.native_path == '/shop/offers' else {}),
                'ae_preview': document.id, 'section': kwargs.get('section', ''),
                'ae_source': kwargs.get('ae_source', ''),
                'lang': kwargs.get('lang', request.env.lang), 'v': kwargs.get('v', ''),
            })
            language = request.env['res.lang'].search(fields.Domain('code', '=', kwargs.get('lang', request.env.lang)), limit=1)
            prefix = '/' + language.url_code if language and language in request.website.language_ids else ''
            return request.redirect(f'{prefix}{target}?{query}', code=303)
        if document.kind == 'homepage':
            language = 'ar_001' if (request.env.lang or '').startswith('ar') else 'en_US'
            snapshot = document._snapshot()
            blocks = snapshot['blocks'][language]
            section = kwargs.get('section')
            if section:
                block_id = kwargs.get('block_id')
                blocks = [block for block in blocks if block['type'] == section and (not block_id or block['id'] == block_id)][:1]
                if not blocks:
                    from ..models.homepage_content import homepage_sections
                    if section in {item['type'] for item in homepage_sections()}:
                        blocks = [{'id': section, 'type': section, 'active': True}]
                for block in blocks:
                    block['active'] = True
            response = request.render('ab_ecommerce_editor.homepage_preview', {
                'ae_home_style': {**snapshot['design_tokens'], **snapshot['platform_overrides']['web']},
                'ae_home_blocks': blocks, 'ae_preview_section': section, 'no_header': bool(section), 'no_footer': bool(section),
            })
            if not section:
                response.flatten()
                response.set_data(self._theme_region_markup(response.get_data(as_text=True), request.website, document.id))
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
            response.headers['X-Ab-Editor-Document'] = str(document.id)
            return response
        content = self._localized(document, snapshot=document._snapshot())
        response = request.render('ab_ecommerce_editor.public_content', {
            'content': content, 'block_style': block_style, 'is_editor_preview': True,
        })
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        response.headers['X-Ab-Editor-Document'] = str(document.id)
        return response

    @http.route('/editor/blog', type='http', auth='public', website=True, sitemap=True)
    def blog_index(self, **kwargs):
        documents = request.env['ab_ecommerce_editor_document'].sudo().search(fields.Domain([
            ('website_id', '=', request.website.id), ('kind', '=', 'blog'),
            ('active', '=', True), ('published_revision_id', '!=', False),
        ]), order='published_at desc', limit=48)
        return request.render('ab_ecommerce_editor.public_blog_index', {
            'posts': [self._localized(document) for document in documents],
        })

    @http.route([
        '/api/v1/editor/content/<string:kind>/<string:slug>',
        '/api/v1/editor/content/<string:kind>/<string:slug>/versions/<int:number>',
    ], type='http', auth='public', website=True, methods=['GET'], csrf=False, multilang=False, sitemap=False)
    def content_api(self, kind, slug, number=None, **kwargs):
        if kind not in ('page', 'blog'):
            return request.make_json_response({'error': 'not_found'}, status=404)
        document = self._document(kind, slug)
        if not document:
            return request.make_json_response({'error': 'not_found'}, status=404)
        revision = document.published_revision_id
        if number is not None:
            revision = request.env['ab_ecommerce_editor_revision'].sudo().search(fields.Domain([
                ('document_id', '=', document.id), ('number', '=', number), ('released_at', '!=', False),
            ]), limit=1)
            if not revision:
                return request.make_json_response({'error': 'not_found'}, status=404)
        requested_schema = request.httprequest.args.get('schema', '1')
        if requested_schema != '1':
            return request.make_json_response({'error': 'unsupported_schema', 'supported_schema_versions': [1]}, status=409)
        capabilities_raw = request.httprequest.args.get('components')
        capabilities = set(capabilities_raw.split(',')) if capabilities_raw is not None else None
        language = request.httprequest.args.get('lang', 'en_US')
        if language not in ('en_US', 'ar', 'ar_001'):
            return request.make_json_response({'error': 'unsupported_language'}, status=400)
        language = 'ar_001' if language.startswith('ar') else 'en_US'
        content = self._localized(document, platform='flutter', capabilities=capabilities, language=language, revision=revision)
        capability_key = 'all' if capabilities is None else 'explicit:' + ','.join(sorted(capabilities))
        capability_hash = hashlib.sha256(capability_key.encode()).hexdigest()[:12]
        headers = {
            'Cache-Control': 'public, max-age=60',
            'X-Content-Type-Options': 'nosniff',
            'ETag': f'"editor-{document.website_id.id}-{revision.id}-{language}-{capability_hash}"',
        }
        if request.httprequest.headers.get('If-None-Match') == headers['ETag']:
            return request.make_response('', headers=headers, status=304)
        return request.make_json_response({'data': content}, headers=headers)
