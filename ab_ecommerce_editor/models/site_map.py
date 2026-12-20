import hashlib
from urllib.parse import quote, urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .editor_document import validate_website
from .native_sections import NATIVE_TYPE, source_family

SHARED_REGIONS = {'/#top': 'header', '/#bottom': 'footer'}


class EditorSiteMap(models.Model):
    _inherit = 'ab_ecommerce_editor_document'

    native_path = fields.Char(string='Original page address', copy=False, readonly=True)
    shared_theme_id = fields.Many2one('ab_ecommerce_editor_document', string='Header/footer theme', readonly=True, copy=False, check_company=True, ondelete='restrict')
    shared_theme_scope = fields.Integer(compute='_compute_shared_theme_scope', store=True)
    _unique_native_path = models.Constraint('UNIQUE(website_id, native_path, shared_theme_scope)', 'This page already has an editor document.')

    @api.depends('shared_theme_id')
    def _compute_shared_theme_scope(self):
        for document in self:
            document.shared_theme_scope = document.shared_theme_id.id or 0

    @api.constrains('shared_theme_id', 'shared_theme_scope', 'native_path', 'website_id', 'kind')
    def _check_shared_theme(self):
        if any(document.shared_theme_scope != (document.shared_theme_id.id or 0) for document in self):
            raise ValidationError(_('Choose a homepage theme for this website.'))
        for document in self.filtered('shared_theme_id'):
            theme = document.shared_theme_id
            theme.check_access('read')
            if document.native_path not in SHARED_REGIONS or theme.kind != 'homepage' or theme.website_id != document.website_id or theme.company_id != document.company_id:
                raise ValidationError(_('Choose a homepage theme for this website.'))

    @api.constrains('native_path', 'website_id', 'kind', 'blocks_en', 'blocks_ar')
    def _check_native_page(self):
        for document in self.filtered('native_path'):
            if document.kind != 'page' or document.native_path not in set(SHARED_REGIONS) | {
                node['url'] for node in document.get_site_map(document.website_id.id, include_documents=False)['nodes']
            } or document.native_path == '/':
                raise ValidationError(_('Choose an existing storefront page.'))
            for blocks in (document.blocks_en, document.blocks_ar):
                legacy = [block for block in (blocks or []) if block['type'] == 'storefront_page']
                parts = [block for block in (blocks or []) if NATIVE_TYPE.fullmatch(block['type'])]
                if len(legacy) > 1 or legacy and parts or any(block.get('source') != source_family(document.native_path) for block in parts):
                    raise ValidationError(_('Choose sections compatible with this page.'))

    def write(self, values):
        if 'shared_theme_id' in values and any(values['shared_theme_id'] != document.shared_theme_id.id for document in self):
            raise ValidationError(_('Choose a homepage theme for this website.'))
        if any(
            ('website_id' in values and values['website_id'] != document.website_id.id)
            or ('kind' in values and values['kind'] != document.kind)
            for document in self
        ) and self.search_count(fields.Domain('shared_theme_id', 'in', self.ids)):
            raise ValidationError(_('Choose a homepage theme for this website.'))
        if 'native_path' in values and any(values['native_path'] != doc.native_path for doc in self):
            raise ValidationError(_('The original page address cannot be changed.'))
        return super().write(values)

    @api.model
    def _shared_theme_documents(self, website, theme_id=False):
        self.check_access('read')
        validate_website(website)
        if theme_id:
            theme = self.browse(theme_id).exists()
            theme.ensure_one()
            theme.check_access('read')
            if theme.kind != 'homepage' or theme.website_id != website or not theme.active:
                raise ValidationError(_('Choose a homepage theme for this website.'))
        return self.search(fields.Domain([
            ('website_id', '=', website.id), ('company_id', '=', website.company_id.id),
            ('native_path', 'in', list(SHARED_REGIONS)), ('shared_theme_id', '=', theme_id),
            ('active', '=', True),
        ]), order='id')

    @api.model
    def _copy_shared_regions(self, website, source_id, target_id):
        self._shared_theme_documents(website, target_id)
        existing = self.with_context(active_test=False).search(fields.Domain([
            ('website_id', '=', website.id), ('shared_theme_id', '=', target_id),
            ('native_path', 'in', list(SHARED_REGIONS)),
        ]))
        sources = {source.native_path: source for source in self._shared_theme_documents(website, source_id)}
        existing_paths = set(existing.mapped('native_path'))
        for path, region in SHARED_REGIONS.items():
            if path in existing_paths:
                continue
            source = sources.get(path)
            snapshot = source._snapshot() if source else {
                'blocks': {language: [{'id': 'storefront-original', 'type': 'storefront_page', 'content': {}}] for language in ('en_US', 'ar_001')},
                'design_tokens': {}, 'platform_overrides': {'web': {}, 'flutter': {}},
            }
            title = self.with_context(lang='en_US').env._('Header') if region == 'header' else self.with_context(lang='en_US').env._('Footer')
            arabic = self.with_context(lang='ar_001').env._('Header') if region == 'header' else self.with_context(lang='ar_001').env._('Footer')
            self.create({
                'name': source.name if source else title, 'title_en': source.title_en if source else title, 'title_ar': source.title_ar if source else arabic,
                'website_id': website.id, 'kind': 'page', 'native_path': path,
                'shared_theme_id': target_id, 'slug': self._shared_region_slug(path, target_id),
                'blocks_en': snapshot['blocks']['en_US'], 'blocks_ar': snapshot['blocks']['ar_001'],
                'design_tokens': snapshot['design_tokens'],
                'web_overrides': snapshot['platform_overrides']['web'],
                'flutter_overrides': snapshot['platform_overrides']['flutter'],
            })

    @api.model
    def _shared_region_slug(self, path, theme_id):
        identity = '%s:%s' % (path, theme_id) if theme_id else path
        return 'site-' + hashlib.sha256(identity.encode()).hexdigest()[:24]

    def _activate_shared_regions(self, theme_id=False):
        self.ensure_one()
        self._require_role('publisher')
        validate_website(self.website_id)
        from .editor_document import EditorDocument

        shared = self._shared_theme_documents(self.website_id, theme_id)
        for document in shared:
            document._require_role('publisher')
            if document.state == 'published':
                continue
            revision = document.review_revision_id if document.state in ('review', 'scheduled') else document._save_revision()
            if not revision or revision.document_id != document:
                raise ValidationError(_('Submit this content for review before publishing.'))
            document._check_publishable(revision.payload)
            document._publish_media(revision)
            revision._release(self.env.user)
            super(EditorDocument, document).write({
                'state': 'published', 'published_revision_id': revision.id,
                'published_at': fields.Datetime.now(), 'review_revision_id': False,
                'scheduled_at': False, 'scheduled_by_id': False,
            })

    @api.model
    def open_site_page(self, website_id, path):
        self.check_access('create')
        catalog = self.get_site_map(website_id)
        node = next((node for node in [*catalog['nodes'], *catalog['shared_nodes']] if node['url'] == path), None)
        if not node:
            raise ValidationError(_('Choose an existing storefront page.'))
        if path == '/':
            return self.open_homepage(website_id)
        if node['document_id']:
            return node['document_id']
        theme_id = node.get('theme_document_id', False) if path in SHARED_REGIONS else False
        if theme_id:
            self._copy_shared_regions(self.env['website'].browse(website_id), False, theme_id)
            created = self._shared_theme_documents(self.env['website'].browse(website_id), theme_id).filtered(lambda document: document.native_path == path)
            if created:
                return created.id
        slug = self._shared_region_slug(path, theme_id)
        existing = self.with_context(active_test=False).search(fields.Domain([
            ('website_id', '=', website_id), ('kind', '=', 'page'), ('slug', '=', slug),
        ]), limit=1)
        if existing:
            return existing.id
        titles = []
        for language in ('en_US', 'ar_001'):
            localized = self.with_context(lang=language).get_site_map(website_id, False)
            titles.append(next(item['title'] for item in [*localized['nodes'], *localized['shared_nodes']] if item['url'] == path))
        english, arabic = titles
        block = {'id': 'storefront-original', 'type': 'storefront_page', 'content': {}}
        return self.create({
            'name': english, 'title_en': english, 'title_ar': arabic, 'website_id': website_id,
            'slug': slug, 'kind': 'page', 'native_path': path,
            'shared_theme_id': theme_id,
            'blocks_en': [block], 'blocks_ar': [block],
        }).id

    @api.model
    def get_site_map(self, website_id, include_documents=True):
        self.check_access('read')
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        nodes = {}

        def add(url, title, document_id=False, kind='website'):
            parts = urlsplit(url)
            if parts.scheme or parts.netloc or not url.startswith('/') or '\\' in url:
                return
            path = parts.path.rstrip('/') or '/'
            nodes[path] = {
                'url': path, 'title': title, 'document_id': document_id, 'kind': kind,
                'preview_url': f'/editor/site-map/preview/{website.id}?path={quote(path, safe="")}',
            }

        for url, title in (
            ('/', _('Homepage')), ('/shop', _('Products')),
            ('/shop/offers', _('Offers')), ('/shop/category', _('Categories')),
            ('/prescription-order', _('Prescription order')), ('/contactus', _('Contact us')),
            ('/about-us', _('About us')), ('/branches', _('Branches')),
            ('/return-policy', _('Return policy')),
            ('/terms-and-conditions', _('Terms and conditions')),
            ('/business-partnerships', _('Business partnerships')),
            ('/track-order', _('Track order')), ('/editor/blog', _('Articles')),
        ):
            add(url, title, kind='homepage' if url == '/' else 'website')
        pages = self.env['website.page']
        if pages.has_access('read'):
            for page in pages.search(fields.Domain('website_id', 'in', [False, website.id]), order='website_id desc, id'):
                add(page.url, page.name)
        documents = self.search(fields.Domain('website_id', '=', website.id), order='kind, name, id') if include_documents else self.browse()
        homepage_theme = self.homepage_theme_state(website.id)['working'] if include_documents else 'standard'
        arabic = (self.env.lang or '').startswith('ar')
        for document in documents:
            if document.native_path in SHARED_REGIONS:
                continue
            if document.kind == 'homepage' and homepage_theme != 'theme_%s' % document.id:
                continue
            url = document.native_path or ('/' if document.kind == 'homepage' else f'/editor/{document.kind}/{document.slug}')
            add(url, (document.title_ar if arabic else document.title_en) or document.name, document.id, document.kind)
        nodes['/']['kind'] = 'homepage'
        if homepage_theme == 'standard':
            nodes['/']['preview_url'] = '/editor/theme-preview/%s/standard?lang=%s' % (website.id, self.env.lang or 'en_US')
        can_edit_shared = self.has_access('create')
        theme_id = int(homepage_theme.removeprefix('theme_')) if homepage_theme.startswith('theme_') else False
        shared_documents = {document.native_path: document.id for document in documents if document.native_path in SHARED_REGIONS and document.shared_theme_id.id == theme_id}
        shared_nodes = [{
            'url': '/#' + anchor, 'title': title, 'kind': 'shared', 'region': region,
            'document_id': shared_documents.get('/#' + anchor, False), 'editable': can_edit_shared,
            'theme_document_id': theme_id,
            'preview_url': f'/editor/site-map/region-preview/{website.id}/{region}?lang={quote(self.env.lang or "en_US")}&theme={homepage_theme}',
        } for region, anchor, title in (('header', 'top', _('Header')), ('footer', 'bottom', _('Footer')))]
        return {'nodes': list(nodes.values()), 'shared_nodes': shared_nodes, 'website_id': website.id, 'working_theme': homepage_theme}
