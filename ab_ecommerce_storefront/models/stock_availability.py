from odoo import _, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import SQL, float_round


def _catalog_columns(model, domain, *names):
    query = model._search(domain)
    return query.subselect(*(model._field_to_sql(query.table, name, query) for name in names))


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _ab_catalog_available_ids(self, company, warehouse, exclude_order):
        if not self:
            return []
        if not warehouse or warehouse.company_id != company or company not in self.env.companies:
            return None
        variants = self.env["product.product"].sudo().with_context(
            active_test=False, warehouse_id=warehouse.id, allowed_company_ids=company.ids,
        )
        if (
            variants._ab_catalog_needs_native_quantities()
            or variants._order != "default_code, name, id"
            or variants._fields["name"].related != "product_tmpl_id.name"
        ):
            return None

        template_ids = self.ids
        visible = _catalog_columns(
            self.with_context(active_test=False),
            fields.Domain("id", "in", template_ids) & fields.Domain("ab_storefront_shortage", "=", False),
            "id",
        )
        templates_sudo = self.sudo().with_context(active_test=False)
        template_rows = _catalog_columns(
            templates_sudo, fields.Domain.TRUE,
            "id", "ab_product_id", "eplus_stock_shown_qty_value", "type",
            "is_storable", "allow_out_of_stock_order",
        )
        nonservice_sources = _catalog_columns(
            templates_sudo.env["ab_product"], fields.Domain("is_service", "=", False), "id",
        )
        variant_rows = _catalog_columns(
            variants, fields.Domain.TRUE, "id", "product_tmpl_id", "default_code",
        )
        location_domain, _incoming, _outgoing = variants._get_domain_locations()
        quants = _catalog_columns(
            variants.env["stock.quant"], location_domain, "product_id", "quantity", "reserved_quantity",
        )
        holds_model = self.env["ab_storefront_cart_hold"].sudo()
        holds = _catalog_columns(
            holds_model, holds_model._ab_active_hold_domain(company, warehouse, exclude_order),
            "product_id", "quantity",
        )
        snapshots = _catalog_columns(
            self.env["ab_eplus_stock_snapshot"].sudo(), fields.Domain("active", "=", True),
            "product_id", "itm_qty",
        )
        rows = self.env.execute_query(SQL(
            """
            WITH catalog_candidates AS MATERIALIZED %s,
                 candidates AS MATERIALIZED (
                     SELECT template.id, template.type, source.id AS source_id,
                            template.eplus_stock_shown_qty_value AS shown_quantity,
                            template.is_storable IS TRUE
                                AND template.allow_out_of_stock_order IS NOT TRUE AS stock_limited
                     FROM catalog_candidates
                     JOIN %s AS template USING (id)
                     LEFT JOIN %s AS source ON source.id = template.ab_product_id
                 ),
                 stocked_sources AS (
                     SELECT snapshot.product_id
                     FROM %s AS snapshot JOIN (
                         SELECT DISTINCT source_id FROM candidates WHERE source_id IS NOT NULL
                     ) AS sources ON sources.source_id = snapshot.product_id
                     GROUP BY snapshot.product_id
                     HAVING SUM(snapshot.itm_qty) > 0
                 ),
                 stock_required AS (
                     SELECT candidate.id
                     FROM candidates AS candidate
                     LEFT JOIN stocked_sources ON stocked_sources.product_id = candidate.source_id
                     WHERE candidate.type IS DISTINCT FROM 'service'
                       AND (
                           (candidate.source_id IS NULL AND candidate.stock_limited)
                           OR (stocked_sources.product_id IS NOT NULL AND candidate.shown_quantity > 0)
                       )
                 ),
                 first_variant AS MATERIALIZED (
                     SELECT DISTINCT ON (variant.product_tmpl_id) variant.product_tmpl_id, variant.id
                     FROM %s AS variant JOIN stock_required ON stock_required.id = variant.product_tmpl_id
                     ORDER BY variant.product_tmpl_id, variant.default_code, variant.id
                 ),
                 free_stock AS (
                     SELECT quant.product_id,
                            SUM(quant.quantity)::double precision - SUM(quant.reserved_quantity)::double precision AS quantity
                     FROM %s AS quant JOIN first_variant ON first_variant.id = quant.product_id
                     GROUP BY quant.product_id
                     HAVING SUM(quant.quantity)::double precision > SUM(quant.reserved_quantity)::double precision
                 ),
                 reserved AS (
                     SELECT hold.product_id, SUM(hold.quantity) AS quantity
                     FROM %s AS hold JOIN first_variant ON first_variant.id = hold.product_id
                     GROUP BY hold.product_id
                 )
            SELECT candidate.id, NULL, 0
            FROM candidates AS candidate
            WHERE candidate.source_id IS NULL AND NOT candidate.stock_limited
            UNION ALL
            SELECT first_variant.product_tmpl_id, free_stock.quantity, COALESCE(reserved.quantity, 0)
            FROM first_variant
            JOIN free_stock ON free_stock.product_id = first_variant.id
            LEFT JOIN reserved ON reserved.product_id = first_variant.id
            """,
            visible, template_rows, nonservice_sources, snapshots, variant_rows, quants, holds,
        ))
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        available_ids = {
            product_id for product_id, free_quantity, reserved_quantity in rows
            if free_quantity is None or float_round(free_quantity, precision_digits=precision) > reserved_quantity
        }
        return [product_id for product_id in template_ids if product_id in available_ids]


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _ab_catalog_needs_native_quantities(self):
        return (
            'bom_ids' in self._fields or 'use_expiration_date' in self._fields
            or any(key in self.env.context for key in (
                'lot_id', 'owner_id', 'owners', 'package_id', 'from_date', 'to_date',
                'with_expiration', 'suggest_based_on', 'suggest_days',
            ))
        )

    def _ab_catalog_free_quantities(self):
        context = self.env.context
        if self._ab_catalog_needs_native_quantities():
            return {
                product_id: quantities['free_qty']
                for product_id, quantities in self._compute_quantities_dict(
                    context.get('lot_id'), context.get('owner_id'), context.get('package_id'),
                    context.get('from_date'), context.get('to_date'),
                ).items()
            }
        domain, _incoming, _outgoing = self._get_domain_locations()
        domain = fields.Domain(domain) & fields.Domain('product_id', 'in', self.ids)
        rows = self.env['stock.quant'].with_context(active_test=False)._read_group(
            domain, ['product_id'], ['quantity:sum', 'reserved_quantity:sum'],
        )
        precision = self.env['decimal.precision'].precision_get('Product Unit')
        return {
            product.id: float_round(quantity - reserved, precision_digits=precision)
            for product, quantity, reserved in rows
        }

    def _get_ab_website_available_qty(self):
        quantity = super()._get_ab_website_available_qty()
        if quantity is None:
            return quantity
        website = self.env["website"].get_current_website()
        live_quantity = website._ab_live_stock_quantity(self)
        if live_quantity is not None:
            product_sudo = self.sudo()
            shown_quantity = max(product_sudo.eplus_stock_shown_qty_value or 0.0, 0.0)
            if product_sudo.eplus_stock_shown_qty_type == "percentage":
                shown_quantity = live_quantity * shown_quantity / 100.0
            quantity = min(live_quantity, shown_quantity)
        warehouse_id = self.env.context.get("warehouse_id") or website._ab_storefront_stock_warehouse_id()
        warehouse = self.env["stock.warehouse"].sudo().browse(warehouse_id).exists()
        product = self.sudo()
        if (
            not warehouse
            or warehouse.company_id != website.company_id
            or (product.company_id and product.company_id != website.company_id)
            or not product.is_storable
        ):
            return 0.0
        free_quantity = product.with_company(website.company_id).with_context(
            warehouse_id=warehouse.id,
        ).free_qty
        return min(quantity, max(free_quantity, 0.0))


class Website(models.Model):
    _inherit = "website"

    def _ab_prefetch_catalog_card_stock(self, variants):
        self.ensure_one()
        if not variants or self.company_id not in self.env.companies:
            return
        warehouse_id = self._ab_storefront_stock_warehouse_id()
        if not warehouse_id:
            return
        stock_variants = variants.with_company(self.company_id).with_context(warehouse_id=warehouse_id)
        stock_variants.filtered(lambda variant: (
            variant.is_storable
            and (not variant.company_id or variant.company_id == self.company_id)
            and (not variant.allow_out_of_stock_order or variant._ab_website_uses_eplus_stock())
        )).mapped("free_qty")

    def _ab_storefront_stock_warehouse_id(self):
        self.ensure_one()
        website = self.sudo().with_company(self.company_id)
        warehouse = website.warehouse_id
        if not warehouse:
            defaults = website.env["ir.default"]._get_model_defaults("sale.order")
            warehouse = (
                website.env["stock.warehouse"].browse(defaults["warehouse_id"]).exists()
                if defaults.get("warehouse_id")
                else website.env.user._get_default_warehouse_id()
            )
        return warehouse.id if warehouse.company_id == website.company_id else False

    def _ab_offer_available_quantities(self, products):
        self.ensure_one()
        products.check_access("read")
        if self.company_id != self.env.company or any(
            not p.active or not p.sale_ok or (p.company_id and p.company_id != self.company_id)
            or (p.website_id and p.website_id != self) for p in products
        ):
            raise ValidationError(_("Select active saleable products for this website and company."))
        warehouse = self.env["stock.warehouse"].sudo().browse(self._ab_storefront_stock_warehouse_id())
        if not warehouse or not products:
            return {}
        tracked = products.with_context(
            {}, warehouse_id=warehouse.id, allowed_company_ids=self.company_id.ids,
        ).sudo().filtered("is_storable")
        free = tracked._compute_quantities_dict(None, None, None) if tracked else {}
        held = self.env["ab_storefront_cart_hold"]._quantities(tracked, self.company_id, warehouse)
        sources = tracked.ab_product_id.filtered(lambda source: not source.is_service)
        snapshots = self.env["ab_eplus_stock_snapshot"].sudo()
        eplus = {
            source.id: snapshots._get_odoo_inventory_target_qty(source, quantity) or 0
            for source, quantity in snapshots._read_group(
                [("active", "=", True), ("product_id", "in", sources.ids)],
                ["product_id"], ["itm_qty:sum"],
            )
        } if sources else {}
        quantities = {}
        for product in tracked:
            quantity = free[product.id]["free_qty"]
            if product.ab_product_id and not product.ab_product_id.is_service:
                reported = eplus.get(product.ab_product_id.id, 0)
                shown = product.eplus_stock_shown_qty_value
                if product.eplus_stock_shown_qty_type == "percentage":
                    shown = reported * shown / 100
                quantity = min(quantity, reported, shown)
            quantities[product.id] = max(0, quantity - held.get(product.id, 0))
        return quantities

    def _ab_offer_product_stock_issues(self, products, quantities, group_qty):
        self.ensure_one()
        unavailable = products.filtered(lambda p: quantities.get(p.id, 0) < 1)
        if unavailable:
            return {product.id: _("No available stock for this product.") for product in unavailable}
        if sum(int(quantities.get(p.id, 0)) for p in products) < group_qty:
            reason = _("Available stock is below the qualifying group size of %s.", group_qty)
            return {product.id: reason for product in products}
        return {}

    def _ab_offer_stock_issue(self, products, quantities, group_qty):
        if not products and group_qty > 0:
            return _("Available stock is below the qualifying group size of %s.", group_qty)
        issues = self._ab_offer_product_stock_issues(products, quantities, group_qty)
        if not issues:
            return ""
        unavailable = products.filtered(lambda p: quantities.get(p.id, 0) < 1)
        if unavailable:
            product_list = "\n".join(f"• {name}" for name in unavailable.mapped("display_name"))
            return "\n\n".join((
                _("This offer cannot be published yet."),
                _("No available stock for: %s", f"\n{product_list}"),
                _("Add stock for these products, then try again."),
            ))
        return next(iter(issues.values()))

    def _ab_publish_offer_products(self, products):
        self.ensure_one()
        templates = products.product_tmpl_id.with_context({}, website_id=self.id, allowed_company_ids=self.company_id.ids)
        unpublished = templates.filtered(lambda template: not template.is_published)
        if not unpublished:
            return
        if self.company_id != self.env.company or any(
            not template.sale_ok or not template.active or (template.company_id and template.company_id != self.company_id)
            or (template.website_id and template.website_id != self) for template in unpublished
        ):
            raise ValidationError(_("Select active saleable products for this website and company."))
        unpublished.check_access("read")
        if self.env.user.has_group("sales_team.group_sale_manager"):
            unpublished = unpublished.sudo()
        shared = unpublished.filtered(lambda template: not template.website_id)
        if shared:
            shared.write({"website_id": self.id, "is_published": True})
        (unpublished - shared).write({"is_published": True})

    def _get_product_available_qty(self, product, **kwargs):
        self.ensure_one()
        return super()._get_product_available_qty(
            product.with_context(
                website_id=self.id, warehouse_id=self._ab_storefront_stock_warehouse_id(),
            ),
            **kwargs,
        )


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _get_free_qty(self, product):
        self.ensure_one()
        if self.website_id:
            product = product.with_context(
                website_id=self.website_id.id,
                warehouse_id=self._get_shop_warehouse_id() or self.warehouse_id.id,
            )
        return super()._get_free_qty(product)
