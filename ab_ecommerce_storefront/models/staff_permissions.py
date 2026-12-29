from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from .staff_price_history import _price_snapshot, _record_price_changes


_INVENTORY_ACTION = object()


def _managed_staff(env):
    return not (env.su or env.user.has_group("base.group_system")) and env.user.has_group(
        "ab_ecommerce_storefront.group_staff_operations"
    )


def _check_operation(env, operation):
    if operation == "orders" and env.user.has_group("ab_ecommerce_storefront.group_staff_call_center_manager"):
        return
    if _managed_staff(env) and not env.user.has_group("ab_ecommerce_storefront.group_staff_" + operation):
        raise AccessError(env._("You are not allowed to perform this storefront operation."))


def _check_product_values(records, values, creating=False):
    protected = {"code", "default_code", "eplus_serial", "ab_product_id", "product_card_id", "barcode", "barcode_ids", "ab_barcode_verified", "ab_barcode_value", "ab_barcode_product_code", "ab_barcode_eplus_serial"}
    if not creating and protected.intersection(values) and not (
            records.env.su or records.env.user.has_group("base.group_system")
            or records.env.user.has_group("stock.group_stock_manager")):
        raise AccessError(records.env._("Only inventory managers or administrators can change product identifiers."))
    if not _managed_staff(records.env):
        return
    if records._name in {"product.template", "product.product"}:
        for product in records:
            if (product.company_id and product.company_id not in records.env.companies) or (
                    product.website_id and product.website_id.company_id not in records.env.companies):
                raise AccessError(records.env._("The product must belong to an allowed company and website."))
    image_fields = {"image_1920", "image_1024", "image_512", "image_256", "image_128",
                    "image_variant_1920", "image_variant_1024", "image_variant_512",
                    "image_variant_256", "image_variant_128", "ab_image_1920", "ab_pending_image_1920"}
    barcode_fields = {"barcode", "barcode_ids", "ab_barcode_verified", "ab_barcode_value",
                      "ab_barcode_product_code", "ab_barcode_eplus_serial"}
    if creating:
        _check_operation(records.env, "products")
        for operation, names in (("images", image_fields), ("barcodes", barcode_fields)):
            if any(values.get(name) or records.env.context.get("default_" + name) for name in names):
                _check_operation(records.env, operation)
        if records._name in {"product.template", "product.product"}:
            company_id = values.get("company_id", records.env.context.get("default_company_id"))
            website_id = values.get("website_id", records.env.context.get("default_website_id"))
            website = records.env["website"].browse(website_id)
            if ((company_id and company_id not in records.env.companies.ids)
                    or (website and website.company_id not in records.env.companies)):
                raise AccessError(records.env._("The product must belong to an allowed company and website."))
        return
    for field in values:
        operation = ("shortages" if field == "ab_storefront_shortage" else
                     "images" if field in image_fields else "barcodes" if field in barcode_fields else "products")
        _check_operation(records.env, operation)
    if records._name == "ab_product" and {"default_price", "default_cost"}.intersection(values):
        templates = records.sudo().website_sync_template_ids
        if any((template.company_id and template.company_id not in records.env.companies)
               or (template.website_id and template.website_id.company_id not in records.env.companies)
               for template in templates):
            raise AccessError(records.env._("You cannot change prices shared with an unavailable company."))


class StaffSaleOrder(models.Model):
    _inherit = "sale.order"

    def _staff_order_website(self, company_id, website_id=False):
        if company_id not in self.env.companies.ids:
            raise AccessError(self.env._("The order must belong to an allowed company, website and warehouse."))
        website = (self.env["website"].browse(website_id).exists() if website_id else
                   self.env["website"].search(fields.Domain("company_id", "=", company_id), limit=1))
        website.check_access("read")
        if not website or website.company_id.id != company_id:
            raise AccessError(self.env._("The order must belong to an allowed company, website and warehouse."))
        return website

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if _managed_staff(self.env) and "website_id" in fields_list:
            _check_operation(self.env, "orders")
            company_id = values.get("company_id") or self.env.context.get("default_company_id") or self.env.company.id
            website = self._staff_order_website(company_id, values.get("website_id") or self.env.context.get("website_id"))
            values["website_id"] = website.id
        return values

    @api.model_create_multi
    def create(self, vals_list):
        if _managed_staff(self.env):
            _check_operation(self.env, "orders")
            vals_list = [dict(values) for values in vals_list]
            for values in vals_list:
                company_id = values.get("company_id") or self.env.context.get("default_company_id") or self.env.company.id
                website = self._staff_order_website(company_id, values.get("website_id")
                    or self.env.context.get("default_website_id") or self.env.context.get("website_id"))
                values.update(company_id=company_id, website_id=website.id)
        return super().create(vals_list)

    def _check_staff_order_workflow_access(self, access_mode="write"):
        _check_operation(self.env, "orders")
        self.browse().check_access("write")
        self.check_access(access_mode)
        self.order_line.browse().check_access("write")
        self.order_line.check_access(access_mode)
        for order in self:
            if (not order.website_id or order.company_id not in self.env.companies
                    or order.website_id.company_id != order.company_id
                    or order.warehouse_id.company_id != order.company_id):
                raise AccessError(self.env._("The order must belong to an allowed company, website and warehouse."))

    def action_confirm(self):
        if not _managed_staff(self.env):
            return super().action_confirm()
        self._check_staff_order_workflow_access()
        return super(StaffSaleOrder, self.sudo()).action_confirm()

    def _action_cancel(self):
        if not _managed_staff(self.env):
            return super()._action_cancel()
        self._check_staff_order_workflow_access(access_mode="read")
        return super(StaffSaleOrder, self.sudo())._action_cancel()

    def action_draft(self):
        if not _managed_staff(self.env):
            return super().action_draft()
        self._check_staff_order_workflow_access(access_mode="read")
        return super(StaffSaleOrder, self.sudo()).action_draft()


class StaffAbProduct(models.Model):
    _inherit = "ab_product"

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            _check_product_values(self, values, creating=True)
        return super().create(vals_list)

    def write(self, values):
        _check_product_values(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result

    def unlink(self):
        if _managed_staff(self.env):
            raise AccessError(_("Archive products instead of deleting them."))
        return super().unlink()

    def action_sync_website_product(self):
        _check_operation(self.env, "products")
        self.check_access("write")
        return super().action_sync_website_product()

    def action_check_website_product_image(self):
        _check_operation(self.env, "images")
        return super().action_check_website_product_image()

    def action_refresh_eplus_stock_items(self):
        _check_operation(self.env, "inventory")
        return super().action_refresh_eplus_stock_items()

    def btn_edit_product_main_data(self):
        _check_operation(self.env, "products")
        return super().btn_edit_product_main_data()


class StaffProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            _check_product_values(self, values, creating=True)
        return super().create(vals_list)

    def write(self, values):
        _check_product_values(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result

    def unlink(self):
        if _managed_staff(self.env):
            raise AccessError(_("Archive products instead of deleting them."))
        return super().unlink()

    def action_refresh_eplus_stock_items(self):
        _check_operation(self.env, "inventory")
        return super().action_refresh_eplus_stock_items()


class StaffProductVariant(models.Model):
    _inherit = "product.product"

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            _check_product_values(self, values, creating=True)
        return super().create(vals_list)

    def write(self, values):
        _check_product_values(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result

    def unlink(self):
        if _managed_staff(self.env):
            raise AccessError(_("Archive products instead of deleting them."))
        return super().unlink()


class StaffProductCard(models.Model):
    _inherit = "ab_product_card"

    @api.model_create_multi
    def create(self, vals_list):
        _check_operation(self.env, "products")
        return super().create(vals_list)

    def write(self, values):
        _check_operation(self.env, "products")
        return super().write(values)


class StaffProductBarcode(models.Model):
    _inherit = "ab_product_barcode"

    @api.model_create_multi
    def create(self, vals_list):
        from .barcode_update import _check_manager

        _check_manager(self.env)
        return super().create(vals_list)

    def write(self, values):
        from .barcode_update import _check_manager

        _check_manager(self.env)
        return super().write(values)


class StaffPublicationWizard(models.TransientModel):
    _inherit = "ab.website.sale.add.many.by.codes.wizard"

    def action_sync_codes(self):
        _check_operation(self.env, "products")
        return super().action_sync_codes()


class StaffImageService(models.AbstractModel):
    _inherit = "ab.website.product.image.sync.service"

    @api.model
    def check_image_sync_access(self):
        if self.env.user.has_group("ab_ecommerce_storefront.group_staff_images"):
            return
        return super().check_image_sync_access()

    @api.model
    def scan_image_root(self, directory_path=None):
        if _managed_staff(self.env):
            raise AccessError(_("Use the image upload screen to synchronize product images."))
        return super().scan_image_root(directory_path)

    @api.model
    def apply_sync_plan(self, plan, batch_size=100, replace_existing=True, publish_requested=False):
        if _managed_staff(self.env):
            raise AccessError(_("Use the image upload screen to synchronize product images."))
        return super().apply_sync_plan(
            plan, batch_size=batch_size, replace_existing=replace_existing, publish_requested=publish_requested,
        )


class StaffInventorySnapshot(models.Model):
    _inherit = "ab_eplus_stock_snapshot"

    def _check_staff_inventory(self):
        _check_operation(self.env, "inventory")
        if not (self.env.su or self.env.user.has_group("base.group_system")
                or self.env.user.has_group("stock.group_stock_manager")):
            raise AccessError(_("You are not allowed to perform this storefront operation."))
        self.check_access("read")

    def action_refresh_from_eplus(self):
        if _managed_staff(self.env):
            self._check_staff_inventory()
            self.sudo()._refresh_from_eplus()
            return {"type": "ir.actions.client", "tag": "reload"}
        return super().action_refresh_from_eplus()

    def action_refresh_branch_stock_from_eplus(self):
        self._check_staff_inventory()
        return super().action_refresh_branch_stock_from_eplus()

    def action_sync_to_odoo_inventory(self):
        self._check_staff_inventory()
        return super().action_sync_to_odoo_inventory()

    def action_start_full_inventory_sync(self):
        self._check_staff_inventory()
        return self.env["ab_eplus_inventory_sync_job"].action_open_full_sync_console()


class StaffInventoryStoreSnapshot(models.Model):
    _inherit = "ab_eplus_stock_snapshot_store"

    def action_refresh_branch_stock_from_eplus(self):
        self.env["ab_eplus_stock_snapshot"]._check_staff_inventory()
        return super().action_refresh_branch_stock_from_eplus()


class StaffInventoryJob(models.Model):
    _inherit = "ab_eplus_inventory_sync_job"

    def action_open_eplus_stock(self):
        _check_operation(self.env, "inventory")
        return super().action_open_eplus_stock()

    @api.model_create_multi
    def create(self, vals_list):
        if _managed_staff(self.env):
            _check_operation(self.env, "inventory")
            allowed = {"name", "warehouse_id", "location_id", "batch_size", "last_message"}
            if (any(set(values) - allowed for values in vals_list)
                    or any("default_" + name in self.env.context for name in self._fields if name not in allowed)):
                raise AccessError(_("Use the inventory synchronization actions to change job results."))
        jobs = super().create(vals_list)
        if _managed_staff(self.env):
            jobs._check_staff_inventory_job()
        return jobs

    def write(self, values):
        if _managed_staff(self.env):
            self._check_staff_inventory_job()
            if self.env.context.get("ab_staff_inventory_action") is not _INVENTORY_ACTION:
                if set(values) - {"name", "warehouse_id", "location_id", "batch_size"} or any(
                        job.state != "draft" for job in self):
                    raise AccessError(_("Use the inventory synchronization actions to change job results."))
        result = super().write(values)
        if _managed_staff(self.env):
            self._check_staff_inventory_job()
        return result

    def _check_staff_inventory_job(self):
        self.env["ab_eplus_stock_snapshot"]._check_staff_inventory()
        self.check_access("write")
        for job in self:
            if (job.warehouse_id.company_id not in self.env.companies
                    or job.location_id.company_id not in self.env.companies
                    or job.location_id.parent_path[:len(job.warehouse_id.view_location_id.parent_path)]
                    != job.warehouse_id.view_location_id.parent_path):
                raise AccessError(_("The inventory job must belong to an allowed company and warehouse."))

    @api.model
    def action_open_full_sync_console(self):
        self.env["ab_eplus_stock_snapshot"]._check_staff_inventory()
        return super().action_open_full_sync_console()

    def action_start_full_sync(self):
        self._check_staff_inventory_job()
        return super().action_start_full_sync()

    def action_process_next_batch(self):
        self._check_staff_inventory_job()
        return super().action_process_next_batch()

    def action_process_to_completion(self):
        self._check_staff_inventory_job()
        return super().action_process_to_completion()

    def action_cancel(self):
        self._check_staff_inventory_job()
        return super(StaffInventoryJob, self.with_context(ab_staff_inventory_action=_INVENTORY_ACTION)).action_cancel()

    @api.model
    def cron_process_inventory_sync_jobs(self):
        if not (self.env.su or self.env.user.has_group("base.group_system")):
            raise AccessError(_("Only administrators can run scheduled inventory synchronization."))
        return super().cron_process_inventory_sync_jobs()


class StaffModelAccess(models.Model):
    _inherit = "ir.model.access"

    @api.model
    def _get_allowed_models(self, mode="read"):
        allowed = super()._get_allowed_models(mode)
        if not _managed_staff(self.env):
            return allowed
        product_models = {"ab_product", "ab_product_card", "product.template", "product.product"}
        denied = set()
        if not (self.env.user.has_group("ab_website_seo_optimization.group_ab_website_seo_optimization_manager")
                or self.env.user.has_group("ab_ecommerce_storefront.group_staff_seo_add")
                or self.env.user.has_group("ab_ecommerce_storefront.group_staff_seo_review")):
            denied.update(model for model in allowed if model.startswith(("ab.product.seo", "ab.seo.")))
        elif (mode == "create"
                and not self.env.user.has_group("ab_website_seo_optimization.group_ab_website_seo_optimization_manager")
                and not self.env.user.has_group("ab_ecommerce_storefront.group_staff_seo_add")):
            denied.add("ab.product.seo")
        if mode == "unlink" or (mode == "create" and not self.env.user.has_group(
                "ab_ecommerce_storefront.group_staff_products")):
            denied |= product_models
        if mode in ("create", "write", "unlink") and not self.env.user.has_group(
                "ab_ecommerce_storefront.group_staff_barcodes"):
            denied.add("ab_product_barcode")
        if mode in ("create", "write", "unlink"):
            if not self.env.user.has_group("ab_ecommerce_storefront.group_staff_inventory"):
                denied.update(model for model in allowed if model.startswith("stock."))
            if not self.env.user.has_group("ab_ecommerce_storefront.group_staff_website_tools"):
                denied.update({"ir.ui.view", "website", "website.page", "website.menu", "website.rewrite"})
        if not (self.env.user.has_group("ab_ecommerce_storefront.group_staff_website_tools")
                or self.env.user.has_group("ab_ecommerce_storefront.group_staff_sales_reports")):
            denied.add("sale.report")
        if not self.env.user.has_group("ab_ecommerce_storefront.group_staff_website_tools"):
            if mode in ("create", "write", "unlink"):
                denied.update({"product.pricelist", "product.pricelist.item"})
        if not self.env.user.has_group("ab_ecommerce_storefront.group_staff_offers"):
            denied.update({
                "ab_storefront_offer", "ab_storefront_offer_collection_product", "ab_storefront_offer_use",
                "ab_storefront_offer_overview", "ab_storefront_offer_draft", "ab_storefront_offer_sheet",
                "ab_storefront_offer_sheet_line",
            })
            if mode != "read" or not (self.env.user.has_group("ab_ecommerce_storefront.group_staff_orders") or self.env.user.has_group("ab_ecommerce_storefront.group_staff_call_center_manager")):
                denied.update({"loyalty.program", "loyalty.rule", "loyalty.reward"})
        return allowed - denied


class StaffSeoRecord(models.Model):
    _inherit = "ab.product.seo"

    def _check_staff_seo_state(self, values):
        if _managed_staff(self.env):
            if values.get("state") in ("approved", "rejected"):
                self._require_group("ab_website_seo_optimization.group_ab_website_seo_optimization_reviewer")
            elif values.get("state") == "published":
                self._require_group("ab_website_seo_optimization.group_ab_website_seo_optimization_manager")

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            self._check_staff_seo_state(values)
        self._check_staff_seo_state({"state": self.env.context.get("default_state")})
        return super().create(vals_list)

    def write(self, values):
        self._check_staff_seo_state(values)
        return super().write(values)

    def _require_group(self, group_xmlid):
        if not self.env.user.has_group("ab_website_seo_optimization.group_ab_website_seo_optimization_manager"):
            operation = "seo_review" if group_xmlid.endswith("_reviewer") else "seo_add"
            _check_operation(self.env, operation)
        return super()._require_group(group_xmlid)

    def _optimize_single_published_product(self):
        if _managed_staff(self.env):
            self._require_group("ab_website_seo_optimization.group_ab_website_seo_optimization_manager")
            self.check_access("write")
        return super()._optimize_single_published_product()


class StaffProductImage(models.Model):
    _inherit = "product.image"

    @api.model_create_multi
    def create(self, vals_list):
        _check_operation(self.env, "images")
        return super().create(vals_list)

    def write(self, values):
        _check_operation(self.env, "images")
        return super().write(values)

    def unlink(self):
        _check_operation(self.env, "images")
        return super().unlink()


class StaffOperationGroups(models.Model):
    _inherit = "res.groups"

    @api.constrains("user_ids", "implied_ids")
    def _check_storefront_exclusive_roles(self):
        employee = self.env.ref("ab_ecommerce_storefront.group_staff_orders", raise_if_not_found=False)
        manager = self.env.ref("ab_ecommerce_storefront.group_staff_call_center_manager", raise_if_not_found=False)
        if employee and manager:
            users = self.env["res.users"].sudo().with_context(active_test=False).search(
                fields.Domain("all_group_ids", "in", employee.ids)
                & fields.Domain("all_group_ids", "in", manager.ids), limit=1,
            )
            users._check_storefront_call_center_roles()

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        result = super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        if self.env.context.get("ab_storefront_operation_choices"):
            priority = {
                self.env.ref("ab_ecommerce_storefront.group_staff_" + key).id: index
                for index, key in enumerate(("homepage", "sales_reports"))
            }
            result.sort(key=lambda row: priority.get(row[0], len(priority)))
        return result
