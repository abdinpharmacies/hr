from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .card_text import CARD_TEXT_KEY


PRODUCT_SOURCES = ('best_sellers', 'selected', 'new_arrivals', 'offers', 'category')
PRODUCT_LAYOUTS = ('grid', 'carousel', 'banner', 'banner_top', 'compact')


def validate_product_section(block):
    from .editor_document import validate_style, validate_url
    from .component_design import validate_design

    if set(block) - {'layer_name', 'id', 'type', 'active', 'style', 'design', 'config', 'content', 'rich_text'}:
        raise ValidationError(_('This product section is invalid.'))
    config = block.get('config')
    if not isinstance(config, dict) or set(config) - {
        'source', 'layout', 'limit', 'product_ids', 'category_id', 'title', 'label',
        'url', 'banner_title', 'banner_image',
    }:
        raise ValidationError(_('This product section is invalid.'))
    if config.get('source') not in PRODUCT_SOURCES or config.get('layout') not in PRODUCT_LAYOUTS:
        raise ValidationError(_('This product section is invalid.'))
    if type(config.get('limit')) is not int or not 1 <= config['limit'] <= 24:
        raise ValidationError(_('Choose between 1 and 24 products.'))
    ids = config.get('product_ids', [])
    if not isinstance(ids, list) or len(ids) > 24 or any(type(item) is not int or item <= 0 for item in ids) or len(set(ids)) != len(ids):
        raise ValidationError(_('This product selection is invalid.'))
    if 'category_id' in config and (type(config['category_id']) is not int or config['category_id'] < 0):
        raise ValidationError(_('This product selection is invalid.'))
    for key in ('title', 'label', 'banner_title'):
        if key in config and (not isinstance(config[key], str) or len(config[key]) > 200):
            raise ValidationError(_('Section text must be 200 characters or fewer.'))
    for key in ('url', 'banner_image'):
        if key in config:
            validate_url(config[key], image=key == 'banner_image')
    if type(block.get('active', True)) is not bool:
        raise ValidationError(_('This product section is invalid.'))
    content = block.get('content', {})
    if not isinstance(content, dict) or len(content) > 200 or any(
        not isinstance(key, str) or not CARD_TEXT_KEY.fullmatch(key) or not isinstance(value, str) or len(value) > 4000
        for key, value in content.items()
    ):
        raise ValidationError(_('This product section is invalid.'))
    validate_style(block.get('style', {}), allow_backgrounds=True)
    validate_design(block.get('design', {}))


class EditorProductSection(models.Model):
    _inherit = 'ab_ecommerce_editor_document'

    @api.model
    def product_section_choices(self, website_id, query='', product_ids=None, categories=False):
        from .editor_document import validate_website

        self.check_access('read')
        website = self.env['website'].browse(website_id).exists()
        website.ensure_one()
        validate_website(website)
        if not isinstance(query, str) or len(query) > 100 or type(categories) is not bool:
            raise ValidationError(_('This product selection is invalid.'))
        ids = product_ids if product_ids is not None else []
        if not isinstance(ids, list) or len(ids) > 24 or any(type(item) is not int or item <= 0 for item in ids):
            raise ValidationError(_('This product selection is invalid.'))
        if categories:
            model = self.env['product.public.category'].with_context(website_id=website.id)
            domain = website.website_domain()
        else:
            model = self.env['product.template'].with_context(website_id=website.id)
            domain = website._ab_editor_product_domain()
        if ids:
            domain &= fields.Domain('id', 'in', ids)
        elif query:
            domain &= fields.Domain('name', 'ilike', query)
        return model.search_read(domain, ['name'], limit=24, order='name, id')


class EditorProductWebsite(models.Model):
    _inherit = 'website'

    def _ab_editor_product_title(self, source):
        self.ensure_one()
        return {
            'best_sellers': self.env._('Best sellers'), 'selected': self.env._('Selected products'),
            'new_arrivals': self.env._('New arrivals'), 'offers': self.env._('Current offers'),
            'category': self.env._('Category products'),
        }[source]

    def _ab_editor_product_domain(self):
        self.ensure_one()
        return (
            self.website_domain()
            & fields.Domain('company_id', 'in', [False, self.company_id.id])
            & fields.Domain('active', '=', True)
            & fields.Domain('sale_ok', '=', True)
            & fields.Domain('is_published', '=', True)
            & fields.Domain('service_tracking', 'in', self.env['product.template']._get_saleable_tracking_types())
        )

    def _ab_editor_product_catalog(self, config):
        self.ensure_one()
        website = self.with_context(website_id=self.id)
        products = website.env['product.template'].with_context(bin_size=True)
        domain = website._ab_editor_product_domain()
        limit = config['limit']
        if config['source'] == 'best_sellers':
            selected = website._ab_storefront_best_sellers(limit=limit)
        elif config['source'] == 'offers':
            selected, _prices, _has_more = website._ab_storefront_offer_catalog(limit=limit)
        elif config['source'] == 'selected':
            ids = config.get('product_ids', [])
            available = products.search(domain & fields.Domain('id', 'in', ids))
            selected = available.sorted(key=lambda product: ids.index(product.id))[:limit]
        else:
            if config['source'] == 'category':
                category = website.env['product.public.category'].search(
                    website.website_domain() & fields.Domain('id', '=', config.get('category_id', 0)), limit=1,
                )
                domain &= fields.Domain('public_categ_ids', 'child_of', category.ids) if category else fields.Domain.FALSE
            selected = products.search(domain, limit=limit, order='create_date desc, id desc' if config['source'] == 'new_arrivals' else 'website_sequence, id')
        selected = selected & products.search(domain & fields.Domain('id', 'in', selected.ids))
        prices = selected._get_sales_prices(website) if selected else {}
        variant_ids = [product._get_first_possible_variant_id() for product in selected]
        variants = website.env['product.product'].browse([item for item in variant_ids if item])
        return {
            'products': selected, 'prices': prices,
            'variants': {variant.product_tmpl_id.id: variant for variant in variants},
            'offer_product_ids': {product_id for product_id, price in prices.items() if price.get('ab_offer')},
            'wishlist_product_ids': set(website.env['product.wishlist'].current().product_id.ids),
        }
