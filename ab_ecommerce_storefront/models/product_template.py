import re
from copy import deepcopy

from odoo import _, api, fields, models
from odoo.http import request


_UNIT_LABELS = {
    "AMPOULE": "Ampoule",
    "BOTTLE": "Bottle",
    "BOX": "Box",
    "CAP": "Capsule",
    "CAPSULE": "Capsule",
    "JAR": "Jar",
    "PACK": "Pack",
    "PCS": "Piece",
    "PIECE": "Piece",
    "SACHET": "Sachet",
    "STRIP": "Strip",
    "SUPP": "Suppository",
    "SUPPOSITORY": "Suppository",
    "TAB": "Tablet",
    "TABLET": "Tablet",
    "TUBE": "Tube",
    "UNIT": "Piece",
    "VIAL": "Vial",
}

_AB_STOREFRONT_PLACEHOLDER_CHECKSUM = "85838e6e327fcf3ff85efa8cd978fe725ec5d53a"
_AB_PRODUCT_TEMPLATE_IMAGE_FIELDS = (
    "image_1920",
    "image_1024",
    "image_512",
    "image_256",
    "image_128",
)
_AB_PRODUCT_VARIANT_IMAGE_FIELDS = (
    "image_variant_1920",
    "image_variant_1024",
    "image_variant_512",
    "image_variant_256",
    "image_variant_128",
)


def _storefront_image_flags(records, original_image_field):
    attachments = records.env["ir.attachment"].sudo().search_fetch([
        ("res_model", "=", records._name),
        ("res_id", "in", records.ids),
        ("res_field", "=", original_image_field),
    ], ["res_id", "checksum"])
    flags = {}
    for attachment in attachments:
        flags.setdefault(
            attachment.res_id,
            attachment.checksum != _AB_STOREFRONT_PLACEHOLDER_CHECKSUM,
        )
    return flags


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model
    def _apply_taxes_to_price(
        self, price, currency, product_taxes, taxes, product_or_template, website=None,
    ):
        if website:
            return price
        return super()._apply_taxes_to_price(
            price, currency, product_taxes, taxes, product_or_template, website=website,
        )

    ab_storefront_has_real_image = fields.Boolean(
        string="Has Storefront Image",
        compute="_compute_ab_storefront_has_real_image",
        store=True,
        index=True,
    )

    ab_sheet_brand_id = fields.Many2one(
        "ab_product_company", string="Imported Storefront Brand", copy=False, groups="sales_team.group_sale_manager",
    )
    ab_storefront_brand_id = fields.Many2one(
        "ab_product_company",
        string="Brand",
        compute="_compute_storefront_brand",
        store=True,
        readonly=True,
        index=True,
    )

    @api.depends("ab_product_id.company_id", "ab_sheet_brand_id")
    def _compute_storefront_brand(self):
        for template in self:
            template.ab_storefront_brand_id = template.ab_product_id.company_id or template.ab_sheet_brand_id

    def _search_get_detail(self, website, order, options):
        result = super()._search_get_detail(website, order, options)
        brand_id = options.get("ab_storefront_brand_id")
        deals = options.get("ab_storefront_deals")
        if brand_id:
            result["base_domain"].append([("ab_storefront_brand_id", "=", brand_id)])
        if deals:
            result["base_domain"].append(list(website._ab_storefront_deal_candidate_domain(deals)))
        return result

    def _get_sales_prices(self, website):
        cache = request.httprequest.environ.get("ab_storefront_catalog_prices") if request else None
        cache = cache if isinstance(cache, dict) else None
        if cache is not None:
            scope = (self.env, website.env, website.id, request.pricelist.id, request.fiscal_position.id)
            cached_prices = cache.get(scope, {})
            if all(product_id in cached_prices for product_id in self.ids):
                return {product_id: deepcopy(cached_prices[product_id]) for product_id in self.ids}
        prices = super()._get_sales_prices(website)
        offers = website._ab_storefront_offer_details(self)
        for product_id, values in prices.items():
            values["ab_offer"] = offers.get(product_id, {})
            discount = values["ab_offer"].get("discount_percent")
            if discount:
                values["base_price"] = values["price_reduce"]
                values["price_reduce"] *= 1 - discount / 100
        if cache is not None:
            cache.setdefault(scope, {}).update(deepcopy(prices))
        return prices

    def _get_additionnal_combination_info(self, product_or_template, quantity, uom, date, website):
        if self.env.context.get("website_sale_stock_get_quantity") and product_or_template.is_product_variant:
            website._ab_refresh_product_stock(product_or_template)
        result = super()._get_additionnal_combination_info(product_or_template, quantity, uom, date, website)
        offer = website._ab_storefront_offer_details(self).get(self.id, {})
        discount = offer.get("discount_percent")
        if discount:
            result.update({
                "list_price": result["price"],
                "price": result["price"] * (1 - discount / 100),
                "has_discounted_price": True,
            })
        return result

    @api.depends(*_AB_PRODUCT_TEMPLATE_IMAGE_FIELDS)
    def _compute_ab_storefront_has_real_image(self):
        flags = _storefront_image_flags(self, "image_1920")
        for product in self:
            product.ab_storefront_has_real_image = flags.get(product.id, False)

    def _ab_storefront_has_real_image(self):
        self.ensure_one()
        return self.ab_storefront_has_real_image

    def _ab_storefront_sales_price(self, product=None):
        """Provide website prices where a tile caller has no batch price helper."""
        target = product or self
        target.ensure_one()
        website = target.env["website"].get_current_website()
        return target._get_sales_prices(website)[target.id]

    @staticmethod
    def _ab_normalize_unit_name(name):
        return re.sub(r"[^A-Z0-9]+", " ", (name or "").upper()).strip()

    def _ab_storefront_unit_label(self, name):
        normalized = self._ab_normalize_unit_name(name)
        source = _UNIT_LABELS.get(normalized)
        return source or name or _("Unit")

    def _ab_storefront_card_data(self, price_values=None):
        self.ensure_one()
        template = self.sudo()
        ab_product = template.ab_product_id.sudo()
        price_values = price_values or {}
        reduced_price = price_values.get("price_reduce", template.list_price)
        base_price = price_values.get("base_price", reduced_price)
        result = {
            "pack_units": [],
            "purchase_options": [{
                "key": "default",
                "label": template.uom_id.name or _("Unit"),
                "unit_code": self._ab_normalize_unit_name(template.uom_id.name),
                "uom_id": template.uom_id.id,
                "price_reduce": reduced_price,
                "base_price": base_price,
            }],
            "is_service": False,
            "is_narcotic": False,
        }
        if not ab_product:
            return result

        result.update({
            "is_service": bool(ab_product.is_service),
            "is_narcotic": bool(ab_product.is_narcotic),
        })
        large_unit = ab_product.unit_l_id
        if large_unit and large_unit.type_id:
            normalized = self._ab_normalize_unit_name(large_unit.type_id.name)
            if normalized:
                result["purchase_options"][0]["label"] = self._ab_storefront_unit_label(large_unit.type_id.name)
                result["purchase_options"][0]["unit_code"] = normalized
        return result


class ProductProduct(models.Model):
    _inherit = "product.product"

    ab_storefront_has_real_image = fields.Boolean(
        string="Has Storefront Image",
        compute="_compute_ab_storefront_has_real_image",
    )

    @api.depends(*_AB_PRODUCT_VARIANT_IMAGE_FIELDS, "product_tmpl_id.ab_storefront_has_real_image")
    def _compute_ab_storefront_has_real_image(self):
        flags = _storefront_image_flags(self, "image_variant_1920")
        templates = (self.filtered(lambda product: product.id not in flags)).product_tmpl_id
        template_flags = {template.id: template.ab_storefront_has_real_image for template in templates}
        for product in self:
            product.ab_storefront_has_real_image = (
                flags[product.id] if product.id in flags
                else template_flags.get(product.product_tmpl_id.id, False)
            )

    def _ab_storefront_has_real_image(self):
        self.ensure_one()
        return self.ab_storefront_has_real_image


class AbProductCompany(models.Model):
    _inherit = "ab_product_company"

    ab_sheet_brand_key = fields.Char(copy=False, groups="sales_team.group_sale_manager")
    _sheet_brand_unique = models.Constraint(
        "UNIQUE(ab_sheet_brand_key)", "This storefront brand has already been imported.",
    )
