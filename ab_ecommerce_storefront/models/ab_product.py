from odoo import api, fields, models


class AbProduct(models.Model):
    _inherit = "ab_product"

    website_image_file_found = fields.Boolean(groups="base.group_system")
    website_image_file_path = fields.Char(groups="base.group_system")

    ab_staff_can_edit_images = fields.Boolean(string="Can Edit Product Images", compute="_compute_staff_can_edit_images")

    @api.depends_context("uid")
    def _compute_staff_can_edit_images(self):
        allowed = self.env.user.has_group("base.group_system") or self.env.user.has_group(
            "ab_ecommerce_storefront.group_staff_images"
        )
        for product in self:
            product.ab_staff_can_edit_images = allowed

    ab_image_1920 = fields.Image(
        string="Product Image",
        related="website_product_tmpl_id.image_1920",
        readonly=False,
        compute_sudo=False,
        groups="base.group_user",
    )
    ab_pending_image_1920 = fields.Image(
        string="Pending Product Image",
        max_width=1920,
        max_height=1920,
        copy=False,
        groups="base.group_user",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("ab_pending_image_1920") for vals in vals_list):
            self.env["product.template"].check_access("write")
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("ab_pending_image_1920"):
            self.check_access("write")
            self.env["product.template"].check_access("write")
            self.website_product_tmpl_id.check_access("write")
        return super().write(vals)

    def _prepare_website_product_template_vals(self, sync_cache=None, publish_requested=False):
        vals = super()._prepare_website_product_template_vals(
            sync_cache=sync_cache, publish_requested=publish_requested,
        )
        if self.ab_pending_image_1920:
            vals["image_1920"] = self.with_context(bin_size=False).ab_pending_image_1920
        return vals

    def _sync_website_product_batch(self, outcomes=None, create_missing=False, publish_requested=False):
        templates = super()._sync_website_product_batch(
            outcomes=outcomes, create_missing=create_missing, publish_requested=publish_requested,
        )
        synced_products = self.browse(templates.ab_product_id.ids)
        pending_products = synced_products.filtered("ab_pending_image_1920")
        if pending_products:
            pending_products.write({"ab_pending_image_1920": False})
        return templates
