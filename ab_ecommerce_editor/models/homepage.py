from copy import deepcopy
import uuid

from lxml import html
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .website_section import clean_section
from .homepage_content import default_home_blocks, homepage_sections
from .rich_text import apply_text_markup, link_markup, text_markup
from .section_background import background_markup
from .card_text import card_text_markup


class EditorHomepage(models.Model):
    _inherit = 'ab_ecommerce_editor_document'

    homepage_theme_name = fields.Char(readonly=True, copy=False)
    homepage_theme_selection = fields.Selection([('standard', 'Standard'), ('custom', 'Customized')], readonly=True, copy=False)

    homepage_theme_copy = fields.Boolean(readonly=True, copy=False)
    homepage_default_copy_id = fields.Many2one('ab_ecommerce_editor_document', readonly=True, copy=False, check_company=True)

    @api.model
    def homepage_theme_state(self, website_id):
        self.check_access('read')
        from .editor_document import validate_website
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        documents = self.search(fields.Domain([
            ('website_id', '=', website.id), ('kind', '=', 'homepage'), ('active', '=', True),
        ]), order='create_date, id')
        root = documents.filtered(lambda document: document.slug == 'home')[:1]
        target = root.homepage_default_copy_id or root
        active = target and target.active and target.website_id == website and target.company_id == website.company_id and target.published_revision_id
        default = 'theme_%s' % target.id if root and root.homepage_theme_selection != 'standard' and active else 'standard'
        layout_id, choice = self.env['ab_ecommerce_editor_layout']._homepage_theme_choice(website.id)
        working = documents.filtered(lambda document: document.id == choice)[:1]
        return {
            'document_id': root.id or False, 'default': default,
            'standard_name': self.env['ir.config_parameter'].sudo().get_param('ab_ecommerce_editor.standard_theme_name.%s' % website.id, ''),
            'working': 'theme_%s' % working.id if working else 'standard', 'layout_id': layout_id,
            'themes': [{'id': 'theme_%s' % document.id, 'document_id': document.id, 'name': document.homepage_theme_name or document.name} for document in documents],
        }

    @api.model
    def select_homepage_theme(self, website_id, document_id):
        self.check_access('read')
        if not self.env.user.has_group('ab_ecommerce_editor.group_editor_editor') and not self.env.user.has_group('base.group_system'):
            raise AccessError(_('You do not have permission for this editor action.'))
        from .editor_document import validate_website
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        if document_id:
            if type(document_id) is not int or document_id < 1:
                raise ValidationError(_('Choose a homepage theme for this website.'))
            document = self.browse(document_id).exists()
            document.ensure_one()
            document.check_access('read')
            if document.kind != 'homepage' or not document.active or document.website_id != website:
                raise ValidationError(_('Choose a homepage theme for this website.'))
        self.env['ab_ecommerce_editor_layout']._select_homepage_theme(website.id, document_id)
        return self.homepage_theme_state(website.id)

    @api.model
    def copy_homepage_theme(self, website_id, source_id, name):
        self.check_access('create')
        if not self.env.user.has_group('ab_ecommerce_editor.group_editor_editor') and not self.env.user.has_group('base.group_system'):
            raise AccessError(_('You do not have permission for this editor action.'))
        from .editor_document import EditorDocument, validate_website
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 160:
            raise ValidationError(_('Choose a theme name between 1 and 160 characters.'))
        if source_id and (type(source_id) is not int or source_id < 1):
            raise ValidationError(_('Choose a homepage theme for this website.'))
        source = self.browse(source_id).exists() if source_id else self.browse()
        if source_id:
            source.ensure_one()
            source.check_access('read')
            if source.kind != 'homepage' or not source.active or source.website_id != website:
                raise ValidationError(_('Choose a homepage theme for this website.'))
        root = self.with_context(active_test=False).search(fields.Domain([('website_id', '=', website.id), ('kind', '=', 'homepage'), ('slug', '=', 'home')]), limit=1)
        if root and not root.active:
            raise ValidationError(_('Choose a homepage theme for this website.'))
        snapshot = source._snapshot() if source else {}
        values = {
            'name': name.strip(), 'website_id': website.id, 'kind': 'page' if root else 'homepage',
            'slug': 'home-theme-' + uuid.uuid4().hex if root else 'home',
            'title_en': source.title_en if source else _('Homepage'), 'title_ar': source.title_ar if source else '',
            'blocks_en': deepcopy(snapshot.get('blocks', {}).get('en_US', default_home_blocks())),
            'blocks_ar': deepcopy(snapshot.get('blocks', {}).get('ar_001', default_home_blocks())),
            'design_tokens': deepcopy(snapshot.get('design_tokens', {})),
            'web_overrides': deepcopy(snapshot.get('platform_overrides', {}).get('web', {})),
            'flutter_overrides': deepcopy(snapshot.get('platform_overrides', {}).get('flutter', {})),
        }
        if source:
            for field in ('summary_en', 'summary_ar', 'seo_title_en', 'seo_title_ar', 'seo_description_en', 'seo_description_ar', 'category', 'image_url'):
                values[field] = source[field]
        document = self.create(values)
        super(EditorDocument, document).write({'kind': 'homepage', 'homepage_theme_copy': bool(root), 'homepage_theme_name': name.strip()})
        self._copy_shared_regions(website, source.id or False, document.id)
        return {'document_id': document.id, 'info': self.homepage_theme_state(website.id)}

    def prepare_homepage_theme_edit(self):
        self.ensure_one()
        self._require_role('editor')
        from .editor_document import EditorDocument, validate_website
        validate_website(self.website_id)
        if self.kind != 'homepage' or not self.active:
            raise ValidationError(_('Choose a homepage theme for this website.'))
        if self.state in ('review', 'scheduled', 'published'):
            super(EditorDocument, self).write({'state': 'draft', 'review_revision_id': False, 'scheduled_at': False, 'scheduled_by_id': False})
        return self.id

    @api.model
    def rename_standard_homepage_theme(self, website_id, name):
        self.check_access('write')
        if not self.env.user.has_group('ab_ecommerce_editor.group_editor_editor') and not self.env.user.has_group('base.group_system'):
            raise AccessError(_('You do not have permission for this editor action.'))
        from .editor_document import validate_website
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 160:
            raise ValidationError(_('Choose a theme name between 1 and 160 characters.'))
        self.env['ir.config_parameter'].sudo().set_param('ab_ecommerce_editor.standard_theme_name.%s' % website.id, name.strip())
        return self.homepage_theme_state(website.id)

    def rename_homepage_theme(self, name):
        self.ensure_one()
        self._require_role('editor')
        from .editor_document import EditorDocument, validate_website
        validate_website(self.website_id)
        if self.kind != 'homepage' or not self.active or not isinstance(name, str) or not 1 <= len(name.strip()) <= 160:
            raise ValidationError(_('Choose a theme name between 1 and 160 characters.'))
        super(EditorDocument, self).write({'homepage_theme_name': name.strip()})
        return self.homepage_theme_state(self.website_id.id)

    @api.model
    def set_standard_homepage_default(self, website_id):
        self._require_role('publisher')
        from .editor_document import validate_website
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        root = self.search(fields.Domain([
            ('website_id', '=', website.id), ('kind', '=', 'homepage'), ('slug', '=', 'home'),
            ('active', '=', True),
        ]), limit=1)
        if root:
            return root.set_homepage_theme_default('standard')
        from .site_map import SHARED_REGIONS
        shared = self.search(fields.Domain([
            ('website_id', '=', website.id), ('native_path', 'in', list(SHARED_REGIONS)),
            ('active', '=', True),
        ]), limit=1)
        if shared:
            shared._activate_shared_regions()
        return self.homepage_theme_state(website.id)

    def set_homepage_theme_default(self, theme):
        self.ensure_one()
        self._require_role('publisher')
        from .editor_document import EditorDocument, validate_website
        validate_website(self.website_id)
        if self.kind != 'homepage' or not self.active or theme not in ('standard', 'custom'):
            raise ValidationError(_('Choose a homepage theme for this website.'))
        root = self.search(fields.Domain([('website_id', '=', self.website_id.id), ('kind', '=', 'homepage'), ('slug', '=', 'home'), ('active', '=', True)]), limit=1)
        if not root:
            raise ValidationError(_('Choose a homepage theme for this website.'))
        root._require_role('publisher')
        if theme == 'custom':
            self._copy_shared_regions(self.website_id, False, self.id)
            revision = self._save_revision()
            self._check_publishable(revision.payload)
            self._publish_media(revision)
            revision._release(self.env.user)
            super(EditorDocument, self).write({'state': 'draft', 'published_revision_id': revision.id, 'published_at': fields.Datetime.now(), 'review_revision_id': False, 'scheduled_at': False, 'scheduled_by_id': False})
        super(EditorDocument, root).write({'homepage_theme_selection': theme, 'homepage_default_copy_id': self.id if theme == 'custom' and self != root else False})
        self._activate_shared_regions(self.id if theme == 'custom' else False)
        return self.homepage_theme_state(self.website_id.id)

    @api.model
    def open_homepage(self, website_id):
        info = self.homepage_theme_state(website_id)
        choice = next((theme for theme in info['themes'] if theme['id'] == info['working']), None)
        if not choice:
            return False
        target = self.browse(choice['document_id'])
        return target.prepare_homepage_theme_edit()

    @api.model
    def homepage_palette(self):
        self.check_access('read')
        sections = homepage_sections()
        for section in sections:
            label = section['label']
            section['label'] = self.env._(label)
            for field in section['fields']:
                label = field['label']
                field['label'] = self.env._(label)
                if field['kind'] == 'text':
                    field['defaults'] = {
                        language: self.with_context(lang=self.env['res.lang']._get_code(language) or 'en_US').env._(label)
                        for language in ('en_US', 'ar_001')
                    }
        return sections


class EditorWebsite(models.Model):
    _inherit = 'website'

    def _ab_editor_live_shared_regions(self):
        self.ensure_one()
        from .site_map import SHARED_REGIONS
        model = self.env['ab_ecommerce_editor_document'].sudo()
        root = model.search(fields.Domain([
            ('website_id', '=', self.id), ('company_id', '=', self.company_id.id),
            ('kind', '=', 'homepage'), ('slug', '=', 'home'), ('active', '=', True),
        ]), limit=1)
        theme = root.homepage_default_copy_id or root
        if root and root.homepage_theme_selection != 'standard':
            if not theme.active or theme.website_id != self or theme.company_id != self.company_id or not theme.published_revision_id:
                return model.browse()
            theme_id = theme.id
        else:
            theme_id = False
        return model.search(fields.Domain([
            ('website_id', '=', self.id), ('company_id', '=', self.company_id.id),
            ('native_path', 'in', list(SHARED_REGIONS)), ('shared_theme_id', '=', theme_id),
            ('active', '=', True), ('published_revision_id', '!=', False),
        ]))

    def _ab_editor_home_payload(self):
        self.ensure_one()
        document = self.env['ab_ecommerce_editor_document'].sudo().search(fields.Domain([
            ('website_id', '=', self.id), ('company_id', '=', self.company_id.id),
            ('kind', '=', 'homepage'), ('slug', '=', 'home'),
            ('active', '=', True),
        ]), limit=1)
        if not document or document.homepage_theme_selection == 'standard':
            return {}
        target = document.homepage_default_copy_id or document
        if not target.active or target.website_id != self or target.company_id != self.company_id or not target.published_revision_id:
            return {}
        return deepcopy(target.published_revision_id.payload)

    def _ab_editor_home_tokens(self):
        payload = self._ab_editor_home_payload()
        return {**payload.get('design_tokens', {}), **payload.get('platform_overrides', {}).get('web', {})}

    def _ab_editor_home_blocks(self):
        payload = self._ab_editor_home_payload()
        if not payload:
            return default_home_blocks()
        language = 'ar_001' if (self.env.lang or '').startswith('ar') else 'en_US'
        return payload['blocks'][language]

    def _ab_editor_block_style(self, style):
        from ..controllers.editor_content import block_style
        return block_style(style)

    def _ab_editor_storefront_markup(self, block):
        self.ensure_one()
        markup = self.env['ir.ui.view']._render_template('ab_ecommerce_editor.homepage_preview', {
            'website': self, 'ae_home_blocks': [block], 'ae_home_style': {},
            'ae_preview_section': block['type'], 'no_header': True, 'no_footer': True,
        })
        tree = html.document_fromstring(str(markup))
        roots = tree.xpath('//*[@id="wrap"]')
        return Markup(''.join(html.tostring(child, encoding='unicode', with_tail=True) for child in roots[0])) if roots else Markup('')

    def _ab_editor_section_markup(self, block):
        markup = Markup(clean_section(block['html'], public=True))
        style = block.get('style', {})
        return background_markup(markup, icons=style['icons'], icon_colors=style.get('icon_colors')) if style.get('icons') else markup

    def _ab_editor_text_markup(self, block, key, fallback='', link=True):
        return text_markup(block, key, fallback, link=link)

    def _ab_editor_background_markup(self, markup, values=None, block=None):
        block = block or {}
        style = block.get('style', {})
        markup = background_markup(
            markup, values, style.get('icons'), style.get('icon_colors'),
            style.get('section_sizes'), style.get('section_images'),
            style.get('section_galleries'),
            style.get('background') if block.get('type') == 'home_slider' else None,
            background_images=style.get('background_images'),
        )
        if block.get('content'):
            root = html.fragment_fromstring(str(markup), create_parent='div')
            for element in root.xpath('.//*[@data-ae-field]'):
                key = element.get('data-ae-field')
                if key in block['content'] and not key.startswith('text_card_'):
                    apply_text_markup(element, block, key)
            for element in root.xpath('.//*[@data-ae-url]'):
                key = element.get('data-ae-url')
                if key in block['content']:
                    element.set('href', block['content'][key])
            markup = Markup(str(escape(root.text or '')) + ''.join(html.tostring(node, encoding='unicode', with_tail=True) for node in root))
        return link_markup(card_text_markup(markup, block), block)
