from collections import Counter, defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


_INTERNAL = object()
_SOURCE_FIELDS = frozenset({
    "ab_barcode_verified", "ab_barcode_value", "ab_barcode_product_code", "ab_barcode_eplus_serial",
})


def _internal(records):
    return records.with_context(ab_storefront_barcode_internal=_INTERNAL)


def _check_manager(env):
    from .staff_permissions import _check_operation

    _check_operation(env, "barcodes")
    if not (env.user.has_group("base.group_system") or env.user.has_group("stock.group_stock_manager")):
        raise AccessError(env._("Only inventory managers or administrators can update product barcodes."))


class BarcodeSourceError(UserError):
    pass


class StorefrontBarcodeUpdate(models.Model):
    _name = "ab_storefront_barcode_update"
    _description = "Storefront Barcode Update"
    _order = "id desc"
    _check_company_auto = True
    _rec_name = "id"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    source = fields.Selection([
        ("replica", "Abdin Products (Replication)"), ("eplus", "E-Plus"),
    ], required=True, default="replica", string="Barcode Source")
    template_ids = fields.Many2many(
        "product.template", string="Products", check_company=True, context={"active_test": False},
    )
    state = fields.Selection([
        ("draft", "Draft"), ("preview", "Preview"), ("applied", "Applied"),
    ], required=True, default="draft", readonly=True)
    line_ids = fields.One2many("ab_storefront_barcode_update_line", "update_id", readonly=True, string="Barcode Changes")
    allow_clear = fields.Boolean(string="Confirm Clearing Empty Source Barcodes")
    has_conflicts = fields.Boolean(compute="_compute_has_conflicts")
    applied_by = fields.Many2one("res.users", readonly=True, string="Applied By")
    applied_at = fields.Datetime(readonly=True, string="Applied At")

    @api.depends("line_ids.issue")
    def _compute_has_conflicts(self):
        for update in self:
            update.has_conflicts = any(update.line_ids.mapped("issue"))

    @api.model_create_multi
    def create(self, vals_list):
        _check_manager(self.env)
        if (any(set(vals) - {"template_ids", "source", "company_id", "allow_clear"} for vals in vals_list)
                or any("default_" + field in self.env.context for field in (
                    "state", "applied_by", "applied_at", "line_ids", "create_uid",
                ))):
            raise AccessError(self.env._("Barcode previews and audit fields are managed by the update action."))
        for vals in vals_list:
            self._check_target_commands(vals)
        updates = super().create(vals_list)
        updates._validate_targets(require_products=False)
        return updates

    def write(self, vals):
        self._check_target_commands(vals)
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            self._check_operator()
            if set(vals) - {"template_ids", "source", "allow_clear"} or self.filtered(lambda row: row.state == "applied"):
                raise AccessError(self.env._("Applied barcode updates and audit fields cannot be edited."))
            if set(vals) & {"template_ids", "source"} and self.filtered(lambda row: row.state != "draft"):
                raise UserError(self.env._("Open a new barcode update to change the products or source."))
        result = super().write(vals)
        if set(vals) & {"template_ids", "company_id"}:
            self._validate_targets(require_products=False)
        return result

    def _check_target_commands(self, vals):
        if any(command[0] not in (3, 4, 5, 6) for command in vals.get("template_ids", [])):
            raise AccessError(self.env._("Select existing products without creating, editing, or deleting them."))

    def unlink(self):
        raise AccessError(self.env._("Barcode update history cannot be deleted."))

    def _check_operator(self):
        _check_manager(self.env)
        self.check_access("write")
        if any(update.create_uid != self.env.user for update in self):
            raise AccessError(self.env._("Only the user who created this barcode update can apply it."))

    def _validate_targets(self, require_products=True):
        for update in self:
            if update.company_id not in self.env.companies:
                raise AccessError(self.env._("The barcode update belongs to an unavailable company."))
            templates = update.template_ids.with_context(active_test=False)
            if (require_products and not templates) or len(templates) > 100:
                raise UserError(self.env._("Select between 1 and 100 products for a barcode update."))
            templates.check_access("read")
            templates.check_access("write")
            templates.ab_product_id.check_access("read")
            all_variants = templates.product_variant_ids
            all_variants.check_access("read")
            all_variants.check_access("write")
            for template in templates:
                variants = template.with_context(active_test=False).product_variant_ids
                if not template.ab_product_id or len(variants) != 1:
                    raise UserError(self.env._("Each selected product must have one variant and a linked Abdin product."))
                if ((template.company_id and template.company_id != update.company_id)
                        or (template.website_id and template.website_id.company_id != update.company_id)):
                    raise AccessError(self.env._("Select products from the barcode update company."))

    def _source_values(self):
        self.ensure_one()
        products = self.template_ids.ab_product_id
        if self.source == "replica":
            return {product.id: {
                "code": product.code, "serial": product.eplus_serial,
                "barcodes": list(dict.fromkeys(name.strip() for name in product.barcode_ids.mapped("name") if name and name.strip())),
            } for product in products}
        codes = [code for code in products.mapped("code") if code]
        if not codes:
            return {}
        placeholders = ", ".join(["%s"] * len(codes))
        try:
            with self._connect_eplus_read(propagate_error=True) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT itm_id, itm_code, itm_int_code FROM Item_Catalog "
                        "WHERE itm_code IN (" + placeholders + ")", tuple(codes),
                    )
                    rows = cursor.fetchall()
                    values = {}
                    for product in products:
                        matches = [row for row in rows if str(row[1] or "").strip() == product.code]
                        if len(matches) == 1 and (not product.eplus_serial or int(matches[0][0]) == product.eplus_serial):
                            serial, code, barcode = matches[0]
                            values[product.id] = {
                                "code": str(code).strip(), "serial": int(serial),
                                "barcodes": [str(barcode).strip()] if barcode and str(barcode).strip() else [],
                            }
                    barcodes = [value for row in values.values() for value in row["barcodes"]]
                    if barcodes:
                        cursor.execute(
                            "SELECT itm_id, itm_code, itm_int_code FROM Item_Catalog WHERE itm_int_code IN ("
                            + ", ".join(["%s"] * len(barcodes)) + ")", tuple(barcodes),
                        )
                        counts = Counter(str(row[2]).strip() for row in cursor.fetchall())
                        for value in values.values():
                            value["duplicate"] = any(counts[barcode] != 1 for barcode in value["barcodes"])
                    return values
        except Exception as error:
            raise BarcodeSourceError(self.env._(
                "Could not read E-Plus barcodes. No products were changed. Check the connection and try again."
            )) from error

    def _connect_eplus_read(self, **kwargs):
        return self.env["ab_eplus_stock_snapshot"]._connect_eplus_read(**kwargs)

    def _build_plan(self):
        self.ensure_one()
        self._validate_targets()
        sources = self._source_values()
        source_owners = defaultdict(set)
        if self.source == "replica":
            source_barcodes = [barcode for source in sources.values() for barcode in source["barcodes"]]
            barcode_sudo = self.env["ab_product_barcode"].sudo().search(
                fields.Domain("name", "in", source_barcodes),
            )
            for barcode in barcode_sudo:
                source_owners[barcode.name].update(barcode.product_ids.ids)
        plan = []
        for template in self.template_ids:
            product = template.ab_product_id
            variant = template.with_context(active_test=False).product_variant_ids
            source = sources.get(product.id)
            issue = False
            barcodes = source["barcodes"] if source else []
            if not source or not product.code:
                issue = self.env._("No unique source product matches the product code and E-Plus ID.")
            elif len(barcodes) > 1:
                issue = self.env._("The source has multiple barcodes. Review the source before updating.")
            elif source.get("duplicate"):
                issue = self.env._("The source barcode is assigned to more than one product.")
            elif self.source == "replica" and barcodes:
                if source_owners[barcodes[0]] - {product.id}:
                    issue = self.env._("The source barcode is assigned to more than one product.")
            plan.append({
                "template_id": template.id, "product_id": variant.id,
                "product_code": product.code, "eplus_serial": source["serial"] if source else product.eplus_serial,
                "old_barcode": variant.barcode or False, "new_barcode": barcodes[0] if len(barcodes) == 1 else False,
                "source_barcodes": ", ".join(barcodes), "issue": issue,
            })
        requested = Counter(row["new_barcode"] for row in plan if row["new_barcode"])
        variants = self.template_ids.with_context(active_test=False).product_variant_ids
        barcode_domain = fields.Domain("barcode", "in", list(requested))
        outside_sudo = self.env["product.product"].sudo().with_context(active_test=False).search(
            barcode_domain & fields.Domain("id", "not in", variants.ids),
        )
        packaging_sudo = self.env["product.uom"].sudo().search(barcode_domain)
        other_companies = defaultdict(set)
        for owner in outside_sudo:
            other_companies[owner.barcode].add(owner.company_id.id)
        for owner in packaging_sudo:
            other_companies[owner.barcode].add(owner.company_id.id)
        for row in plan:
            barcode = row["new_barcode"]
            if not barcode or row["issue"]:
                continue
            variant = variants.browse(row["product_id"])
            conflicting_owner = any(
                not variant.company_id or not company_id or company_id == variant.company_id.id
                for company_id in other_companies[barcode]
            )
            if requested[barcode] > 1 or conflicting_owner:
                row["issue"] = self.env._("The barcode conflicts with another product or packaging. Include affected products or review the source.")
        return plan

    def _open(self):
        return {
            "type": "ir.actions.act_window", "name": self.env._("Update Barcodes"),
            "res_model": self._name, "res_id": self.id, "view_mode": "form", "target": "new",
        }

    def action_preview(self):
        self.ensure_one()
        self._check_operator()
        if self.state != "draft":
            raise UserError(self.env._("Open a new barcode update to refresh the preview."))
        plan = self._build_plan()
        _internal(self.env["ab_storefront_barcode_update_line"].sudo()).create([
            {"update_id": self.id, **row} for row in plan
        ])
        _internal(self).write({"state": "preview"})
        return self._open()

    def action_apply(self):
        self.ensure_one()
        self._check_operator()
        if not self.try_lock_for_update():
            raise UserError(self.env._("These products are being updated. Try again shortly."))
        self.invalidate_recordset(["state", "source", "template_ids", "allow_clear"])
        if self.state != "preview":
            raise UserError(self.env._("Preview the barcodes before applying the update."))
        self.env["ab_product"]._lock_website_sync()
        self._validate_targets()
        targets = self.template_ids.with_context(active_test=False)
        for records in (targets, targets.product_variant_ids, targets.ab_product_id):
            if len(records.try_lock_for_update()) != len(records):
                raise UserError(self.env._("These products are being updated. Try again shortly."))
            records.invalidate_recordset()
        plan = self._build_plan()
        expected = {line.template_id.id: line for line in self.line_ids}
        if set(expected) != {row["template_id"] for row in plan}:
            raise UserError(self.env._("The barcode preview is incomplete. Open a new update."))
        for row in plan:
            line = expected[row["template_id"]]
            if row["issue"]:
                raise UserError(row["issue"])
            if any(line[field] != row[field] for field in (
                "old_barcode", "new_barcode", "product_code", "eplus_serial", "source_barcodes",
            )):
                raise UserError(self.env._("The source or product changed after preview. Open a new barcode update."))
            if row["old_barcode"] and not row["new_barcode"] and not self.allow_clear:
                raise UserError(self.env._("Confirm clearing empty source barcodes before applying this update."))
        variants = self.template_ids.with_context(active_test=False).product_variant_ids
        with self.env.cr.savepoint():
            variants.filtered("barcode").write({"barcode": False})
            for row in plan:
                template = self.env["product.template"].browse(row["template_id"])
                _internal(template).write({
                    "ab_barcode_verified": self.source == "eplus",
                    "ab_barcode_value": row["new_barcode"], "ab_barcode_product_code": row["product_code"],
                    "ab_barcode_eplus_serial": row["eplus_serial"],
                })
                self.env["product.product"].browse(row["product_id"]).write({"barcode": row["new_barcode"]})
            variants._check_barcode_uniqueness()
            _internal(self).write({"state": "applied", "applied_by": self.env.uid, "applied_at": fields.Datetime.now()})
        return self._open()


class StorefrontBarcodeUpdateLine(models.Model):
    _name = "ab_storefront_barcode_update_line"
    _description = "Storefront Barcode Change"
    _check_company_auto = True

    update_id = fields.Many2one(
        "ab_storefront_barcode_update", required=True, ondelete="restrict", index=True, check_company=True,
    )
    company_id = fields.Many2one(related="update_id.company_id", store=True, index=True)
    template_id = fields.Many2one(
        "product.template", required=True, readonly=True, ondelete="restrict", string="Product", check_company=True,
    )
    product_id = fields.Many2one(
        "product.product", required=True, readonly=True, ondelete="restrict", string="Product Variant", check_company=True,
    )
    product_code = fields.Char(readonly=True, string="Product Code")
    eplus_serial = fields.Integer(readonly=True, string="E-Plus ID")
    old_barcode = fields.Char(readonly=True, string="Current Barcode")
    new_barcode = fields.Char(readonly=True, string="Source Barcode")
    source_barcodes = fields.Char(readonly=True, string="Source Barcodes")
    issue = fields.Char(readonly=True, string="Conflict")

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Barcode preview lines are managed by the update action."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Barcode preview lines cannot be edited."))

    def unlink(self):
        raise AccessError(self.env._("Barcode update history cannot be deleted."))


class ProductTemplate(models.Model):
    _inherit = "product.template"

    ab_barcode_verified = fields.Boolean(readonly=True, copy=False, groups="base.group_user", string="Verified E-Plus Barcode")
    ab_barcode_value = fields.Char(readonly=True, copy=False, groups="base.group_user", string="Verified Barcode")
    ab_barcode_product_code = fields.Char(readonly=True, copy=False, groups="base.group_user", string="Verified Product Code")
    ab_barcode_eplus_serial = fields.Integer(readonly=True, copy=False, groups="base.group_user", string="Verified E-Plus ID")

    @api.model_create_multi
    def create(self, vals_list):
        if (any(_SOURCE_FIELDS.intersection(vals) for vals in vals_list)
                or any("default_" + field in self.env.context for field in _SOURCE_FIELDS)):
            raise AccessError(self.env._("Use the barcode update action to approve source barcodes."))
        return super().create(vals_list)

    def write(self, vals):
        if _SOURCE_FIELDS.intersection(vals) and self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Use the barcode update action to approve source barcodes."))
        return super().write(vals)

    def action_open_barcode_update(self):
        _check_manager(self.env)
        return self.env["ab_storefront_barcode_run"].action_open_console(template_ids=self.ids)

    def action_open_barcode_history(self):
        _check_manager(self.env)
        self.check_access("read")
        return {
            "type": "ir.actions.act_window", "name": self.env._("Barcode Update History"),
            "res_model": "ab_storefront_barcode_update", "view_mode": "list,form",
            "domain": [("template_ids", "in", self.ids)], "context": {"create": False},
        }


class ProductProduct(models.Model):
    _inherit = "product.product"

    def write(self, vals):
        if "barcode" in vals and self.filtered("ab_product_id"):
            _check_manager(self.env)
        return super().write(vals)


class AbProduct(models.Model):
    _inherit = "ab_product"

    def _prepare_website_product_variant_vals(self):
        vals = super()._prepare_website_product_variant_vals()
        template = self.website_product_tmpl_id
        if (template.ab_barcode_verified and template.ab_barcode_product_code == self.code
                and (not self.eplus_serial or template.ab_barcode_eplus_serial == self.eplus_serial)):
            vals["barcode"] = template.ab_barcode_value or False
        return vals

    def action_open_barcode_update(self):
        _check_manager(self.env)
        self.check_access("read")
        templates = self.website_product_tmpl_id
        if len(templates) != len(self):
            raise UserError(self.env._("Select Abdin products that already have one eCommerce product each."))
        return templates.action_open_barcode_update()
