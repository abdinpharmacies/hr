import logging
from datetime import date, datetime
from decimal import Decimal

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.addons.integration_queue_job.exception import RetryableJobError
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare
from odoo.tools.translate import _

_logger = logging.getLogger(__name__)


EPLUS_STOCK_SQL = """
    SELECT
        ics.itm_id,
        ic.itm_code,
        SUM(ics.itm_qty) AS itm_qty
    FROM Item_Class_Store ics
    JOIN Item_Catalog ic ON ic.itm_id = ics.itm_id
    GROUP BY ics.itm_id, ic.itm_code
"""

EPLUS_STOCK_STORE_SQL = """
    SELECT
        ics.itm_id,
        ic.itm_code,
        ics.sto_id,
        s.sto_code,
        s.sto_name_ar,
        s.sto_name_en,
        SUM(ics.itm_qty) AS itm_qty
    FROM Item_Class_Store ics
    JOIN Item_Catalog ic ON ic.itm_id = ics.itm_id
    LEFT JOIN Store s ON s.sto_id = ics.sto_id
    WHERE ics.sto_id = %s
    GROUP BY ics.itm_id, ic.itm_code, ics.sto_id, s.sto_code, s.sto_name_ar, s.sto_name_en
"""

EPLUS_STOCK_STORE_BASIC_SQL = """
    SELECT
        ics.itm_id,
        ic.itm_code,
        ics.sto_id,
        SUM(ics.itm_qty) AS itm_qty
    FROM Item_Class_Store ics
    JOIN Item_Catalog ic ON ic.itm_id = ics.itm_id
    WHERE ics.sto_id = %s
    GROUP BY ics.itm_id, ic.itm_code, ics.sto_id
"""


class EplusStockSnapshot(models.Model):
    _name = "ab_eplus_stock_snapshot"
    _inherit = ["ab_eplus_connect"]
    _description = "Eplus Stock Snapshot"
    _order = "itm_code, itm_id"

    @api.model
    def _uses_replica_stock(self):
        return False

    @api.model
    def _fetch_live_stock_quantities(self, item_ids, store_ids):
        if not item_ids or not store_ids:
            return {}
        item_placeholders = ",".join(["%s"] * len(item_ids))
        store_placeholders = ",".join(["%s"] * len(store_ids))
        with self.connect_eplus(
            propagate_error=True, connect_timeout=2, validation_timeout=2, port_timeout=0.5,
        ) as connection:
            driver = connection._cn
            driver = getattr(driver, "_conn", driver)
            timeout_attribute = "query_timeout" if hasattr(driver, "query_timeout") else "timeout"
            previous_timeout = getattr(driver, timeout_attribute)
            setattr(driver, timeout_attribute, 2)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT ics.itm_id, SUM(CAST(ics.itm_qty AS decimal(28,6))) "
                        "FROM dbo.Item_Class_Store ics WITH (READCOMMITTED) "
                        "WHERE ics.itm_id IN (" + item_placeholders + ") "
                        "AND ics.sto_id IN (" + store_placeholders + ") GROUP BY ics.itm_id",
                        tuple(item_ids) + tuple(store_ids),
                    )
                    return {int(item_id): float(quantity or 0.0) for item_id, quantity in cursor.fetchall()}
            finally:
                setattr(driver, timeout_attribute, previous_timeout)

    itm_id = fields.Integer(string="Eplus Item ID", required=True, index=True, readonly=True)
    itm_code = fields.Char(string="Item Code", index=True, readonly=True)
    itm_qty = fields.Float(string="Eplus Quantity", readonly=True)
    extra_data = fields.Json(string="Additional Attributes", readonly=True)
    product_id = fields.Many2one("ab_product", string="Abdin Product", index=True, readonly=True)
    product_code = fields.Char(related="product_id.code", string="Product Code", readonly=True)
    product_name = fields.Char(related="product_id.name", string="Product Name", readonly=True)
    matched_by = fields.Selection(
        selection=[
            ("eplus_serial", "Eplus ID"),
            ("code", "Item Code"),
            ("barcode", "Barcode"),
            ("none", "Not Matched"),
        ],
        default="none",
        required=True,
        readonly=True,
    )
    last_sync_date = fields.Datetime(string="Last Refresh", readonly=True)
    active = fields.Boolean(default=True, index=True)

    _itm_id_unique = models.UniqueIndex(
        "(itm_id)",
        "Each Eplus item can only appear once in the eCommerce stock snapshot.",
    )

    def action_refresh_from_eplus(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can import Eplus products."))
        result = self.sudo()._refresh_from_eplus()
        queued_count = self._enqueue_eplus_catalog_import()
        message = _("Eplus stock refreshed: %(total)s rows, %(matched)s matched, %(unmatched)s unmatched.") % {
            "total": result["total"],
            "matched": result["matched"],
            "unmatched": result["unmatched"],
        }
        message += " " + _(
            "Queued %(count)s items for unpublished website product creation."
        ) % {"count": queued_count}
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Eplus Stock"),
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_refresh_branch_stock_from_eplus(self):
        result = self.sudo()._refresh_branch_stock_from_eplus()
        message = _("Eplus branch stock refreshed: %(total)s rows, %(matched)s matched, %(unmatched)s unmatched.") % {
            "total": result["total"],
            "matched": result["matched"],
            "unmatched": result["unmatched"],
        }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Eplus Branch Stock"),
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_sync_to_odoo_inventory(self):
        if not self:
            raise UserError(_("Select one or more Eplus stock rows to sync to Odoo Inventory."))

        result = self.sudo()._sync_to_odoo_inventory()
        message = _(
            "Odoo inventory synced from Eplus: %(updated)s updated, %(unchanged)s unchanged, "
            "%(skipped)s skipped."
        ) % {
            "updated": result["updated"],
            "unchanged": result["unchanged"],
            "skipped": result["skipped"],
        }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Eplus Stock"),
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_start_full_inventory_sync(self):
        return self.env["ab_eplus_inventory_sync_job"].sudo().action_open_full_sync_console()

    def action_open_eplus_branch_stock(self):
        records = self.sudo().filtered(lambda record: record.active)
        if not records:
            raise UserError(_("Select active Eplus stock rows to inspect branch quantities."))
        domain = [("active", "=", True), ("itm_id", "in", records.mapped("itm_id"))]
        return {
            "type": "ir.actions.act_window",
            "name": _("Eplus Branch Stock"),
            "res_model": "ab_eplus_stock_snapshot_store",
            "view_mode": "list,pivot,form",
            "domain": domain,
            "context": {"search_default_group_by_store": 1},
        }

    @api.model
    def _refresh_from_eplus(self):
        rows = self._fetch_eplus_stock_rows()
        now = fields.Datetime.now()
        itm_ids = [row["itm_id"] for row in rows]
        itm_codes = [row["itm_code"] for row in rows if row["itm_code"]]

        products_by_serial = self._get_products_by_eplus_serial(itm_ids)
        products_by_code = self._get_products_by_code(itm_codes)
        existing_by_itm_id = {
            rec.itm_id: rec
            for rec in self.with_context(active_test=False).search([("itm_id", "in", itm_ids)])
        }

        vals_to_create = []
        seen_itm_ids = set()
        matched_count = 0
        unmatched_count = 0

        for row in rows:
            itm_id = row["itm_id"]
            itm_code = row["itm_code"]
            product = products_by_serial.get(itm_id)
            matched_by = "eplus_serial" if product else "none"
            if not product and itm_code:
                product = products_by_code.get(itm_code)
                matched_by = "code" if product else "none"

            if product:
                matched_count += 1
            else:
                unmatched_count += 1

            vals = {
                "itm_id": itm_id,
                "itm_code": itm_code,
                "itm_qty": row["itm_qty"],
                "extra_data": row["extra_data"],
                "product_id": product.id if product else False,
                "matched_by": matched_by,
                "last_sync_date": now,
                "active": True,
            }
            existing = existing_by_itm_id.get(itm_id)
            if existing:
                existing.write(vals)
            else:
                vals_to_create.append(vals)
            seen_itm_ids.add(itm_id)

        if vals_to_create:
            self.create(vals_to_create)

        stale_domain = [("active", "=", True)]
        if seen_itm_ids:
            stale_domain.append(("itm_id", "not in", list(seen_itm_ids)))
        stale_records = self.search(stale_domain)
        if stale_records:
            stale_records.write({"active": False, "last_sync_date": now})

        _logger.info(
            "Eplus stock snapshot refreshed: total=%s matched=%s unmatched=%s stale=%s",
            len(rows),
            matched_count,
            unmatched_count,
            len(stale_records),
        )
        return {
            "total": len(rows),
            "matched": matched_count,
            "unmatched": unmatched_count,
            "stale": len(stale_records),
        }

    @api.model
    def _enqueue_eplus_catalog_import(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can import Eplus products."))
        unmatched = self.sudo().search([
            ("active", "=", True),
            ("product_id", "=", False),
            ("itm_code", "!=", False),
        ])
        products_without_website = self.env["ab_product"].sudo().with_context(active_test=False).search([
            ("website_product_tmpl_id", "=", False),
        ])
        rows = unmatched | self.sudo().search([
            ("active", "=", True),
            ("product_id", "in", products_without_website.ids),
        ])
        for offset in range(0, len(rows), 100):
            batch = rows[offset:offset + 100].with_user(self.env.user)
            batch.with_delay(
                identity_key="eplus-catalog-import:%s:%s" % (batch[0].id, batch[-1].id),
                description=_("Import Eplus product drafts"),
                max_retries=5,
            )._import_eplus_catalog_batch()
        return len(rows)

    def _import_eplus_catalog_batch(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can import Eplus products."))
        self.env["ab_product"]._lock_website_sync()
        self.invalidate_recordset(["product_id"])
        pending_products = self.sudo().filtered(
            lambda row: row.active and row.product_id
            and not row.product_id.website_product_tmpl_id
        ).mapped("product_id")
        snapshots = self.sudo().filtered(lambda row: row.active and not row.product_id and row.itm_code)
        if not snapshots:
            if pending_products:
                pending_products._sync_website_products(create_missing=True)
            return 0

        names_by_id = self._fetch_eplus_catalog_names(snapshots.mapped("itm_id"))
        source_codes = set(snapshots.mapped("itm_code"))
        all_rows_with_codes = self.sudo().search([
            ("active", "=", True), ("itm_code", "in", list(source_codes)),
        ])
        source_ids_by_code = {}
        for row in all_rows_with_codes:
            source_ids_by_code.setdefault(row.itm_code, set()).add(row.itm_id)

        Product = self.env["ab_product"].sudo().with_context(active_test=False)
        existing = Product.search(
            fields.Domain("eplus_serial", "in", snapshots.mapped("itm_id"))
            | fields.Domain("code", "in", list(source_codes))
            | fields.Domain("barcode_ids.name", "in", list(source_codes))
        )
        candidates_by_serial = {}
        candidates_by_code = {}
        for product in existing:
            if product.eplus_serial:
                candidates_by_serial.setdefault(product.eplus_serial, set()).add(product.id)
            if product.code:
                candidates_by_code.setdefault(product.code, set()).add(product.id)
            for barcode in product.barcode_ids:
                if barcode.name in source_codes:
                    candidates_by_code.setdefault(barcode.name, set()).add(product.id)

        created = 0
        linked = 0
        skipped = 0
        new_drafts = Product.browse()
        linked_products = Product.browse()
        for row in snapshots:
            source = names_by_id.get(row.itm_id, [])
            if (
                len(source) != 1
                or source[0][0] != row.itm_code
                or not (source[0][1] or source[0][2])
                or not source[0][3]
            ):
                skipped += 1
                continue
            if len(source_ids_by_code.get(row.itm_code, ())) != 1:
                skipped += 1
                continue
            candidates = (
                candidates_by_serial.get(row.itm_id, set())
                | candidates_by_code.get(row.itm_code, set())
            )
            if len(candidates) > 1:
                skipped += 1
                continue
            if candidates:
                product = Product.browse(next(iter(candidates)))
                if product.eplus_serial and product.eplus_serial != row.itm_id:
                    skipped += 1
                    continue
                matched_by = (
                    "eplus_serial" if product.eplus_serial == row.itm_id
                    else "code" if product.code == row.itm_code
                    else "barcode"
                )
                if not product.eplus_serial:
                    product.write({"eplus_serial": row.itm_id})
                row.write({"product_id": product.id, "matched_by": matched_by})
                if not product.website_product_tmpl_id:
                    linked_products |= product
                linked += 1
                continue
            name = source[0][2] or source[0][1]
            try:
                with self.env.cr.savepoint():
                    product = Product.create({
                        "name": name,
                        "product_card_name": name,
                        "code": row.itm_code,
                        "eplus_serial": row.itm_id,
                        "active": True,
                        "allow_sale": False,
                        "allow_purchase": False,
                        "website_sale_available": False,
                        "eplus_catalog_draft": True,
                    })
                    row.write({"product_id": product.id, "matched_by": "eplus_serial"})
                    created += 1
                    new_drafts |= product
                    candidates_by_serial.setdefault(row.itm_id, set()).add(product.id)
                    candidates_by_code.setdefault(row.itm_code, set()).add(product.id)
            except AccessError:
                _logger.warning("Eplus item %s requires import on the product master before replication", row.itm_id)
                skipped += 1
            except (IntegrityError, ValidationError):
                _logger.exception("Eplus catalog draft import failed for itm_id=%s", row.itm_id)
                skipped += 1
        drafts_to_sync = pending_products | linked_products | new_drafts
        if drafts_to_sync:
            drafts_to_sync._sync_website_products(create_missing=True)
        _logger.info(
            "Eplus catalog draft import: created=%s linked=%s skipped=%s",
            created, linked, skipped,
        )
        return created

    @api.model
    def _fetch_image_fallback_catalog(self, codes):
        catalog = {}
        with self._connect_eplus_read(charset="CP1256", propagate_error=True) as conn:
            with conn.cursor() as cursor:
                for offset in range(0, len(codes), 200):
                    batch = codes[offset:offset + 200]
                    placeholders = ",".join(["%s"] * len(batch))
                    cursor.execute(
                        "SELECT ic.itm_id, ic.itm_code, ic.itm_def_sell_price, ic.itm_active, "
                        "n.itm_name_en, n.itm_name_ar FROM Item_Catalog ic "
                        "LEFT JOIN m_name n ON n.itm_id = ic.itm_id "
                        "WHERE ic.itm_code IN (%s)" % placeholders,
                        tuple(batch),
                    )
                    for item_id, code, price, active, name_en, name_ar in cursor.fetchall():
                        catalog.setdefault(str(code or "").strip(), []).append({
                            "item_id": int(item_id), "price": float(price or 0),
                            "active": bool(active), "name": str(name_en or name_ar or "").strip(),
                        })
        return catalog

    @api.model
    def _fetch_eplus_catalog_names(self, itm_ids):
        names_by_id = {}
        try:
            with self._connect_eplus_read(charset="CP1256", propagate_error=True) as conn:
                with conn.cursor() as cursor:
                    for offset in range(0, len(itm_ids), 200):
                        batch = itm_ids[offset:offset + 200]
                        placeholders = ",".join(["%s"] * len(batch))
                        cursor.execute(
                            "SELECT n.itm_id, n.itm_code, n.itm_name_ar, n.itm_name_en, ic.itm_active "
                            "FROM m_name n JOIN Item_Catalog ic ON ic.itm_id = n.itm_id "
                            "WHERE n.itm_id IN (%s)" % placeholders,
                            tuple(batch),
                        )
                        for itm_id, code, name_ar, name_en, active in cursor.fetchall():
                            names_by_id.setdefault(int(itm_id), []).append((
                                str(code or "").strip(),
                                str(name_ar or "").strip(),
                                str(name_en or "").strip(),
                                bool(active),
                            ))
        except UserError as error:
            raise RetryableJobError(str(error), seconds=60) from error
        return names_by_id

    @api.model
    def _refresh_branch_stock_from_eplus(self):
        Store = self.env["ab_eplus_stock_snapshot_store"].sudo()
        sync_date = fields.Datetime.now()
        result = {"total": 0, "matched": 0, "unmatched": 0, "stale": 0}
        with self.env.cr.savepoint():
            while records := Store.search([("active", "=", True)], limit=1000):
                records.write({"active": False, "last_sync_date": sync_date})
                self.env.invalidate_all()
            for rows in self._fetch_eplus_stock_store_rows():
                batch = Store._refresh_from_eplus_rows(
                    rows,
                    products_by_serial=self._get_products_by_eplus_serial([row["itm_id"] for row in rows]),
                    products_by_code=self._get_products_by_code([row["itm_code"] for row in rows if row["itm_code"]]),
                    sync_date=sync_date,
                    archive_stale=False,
                )
                for key in ("total", "matched", "unmatched"):
                    result[key] += batch[key]
                self.env.invalidate_all()
            result["stale"] = Store.with_context(active_test=False).search_count([
                ("active", "=", False), ("last_sync_date", "=", sync_date),
            ])
        return result

    @api.model
    def _get_inventory_sync_stock_groups(self):
        quantities = {}
        for product, active, quantity in self.with_context(active_test=False)._read_group(
            [("product_id", "!=", False)],
            groupby=["product_id", "active"],
            aggregates=["itm_qty:sum"],
        ):
            quantities[product] = quantities.get(product, 0.0) + ((quantity or 0.0) if active else 0.0)
        return list(quantities.items())

    @api.model
    def _get_odoo_inventory_target_qty(self, ab_product, eplus_qty):
        small_unit = ab_product.unit_s_id
        if not small_unit or small_unit.unit_size != "small" or small_unit.unit_no <= 0:
            _logger.warning("Skipping Eplus inventory sync for product %s without a valid small-unit conversion", ab_product.id)
            return None
        return ab_product.qty_from_small(max(eplus_qty or 0.0, 0.0), "large")

    def _sync_to_odoo_inventory(self):
        warehouse = self._get_inventory_sync_warehouse()
        location = warehouse.lot_stock_id
        if not location:
            raise UserError(_("The selected warehouse has no stock location."))

        selected_records = self.sudo().filtered(lambda record: record.active and record.product_id)
        if not selected_records:
            raise UserError(_("Select matched active Eplus stock rows to sync."))

        groups = self.sudo()._read_group(
            [("id", "in", selected_records.ids), ("active", "=", True), ("product_id", "!=", False)],
            groupby=["product_id"],
            aggregates=["itm_qty:sum"],
        )
        if not groups:
            raise UserError(_("No matched Eplus stock rows are available to sync."))

        products_by_ab_product = self._get_inventory_sync_products(groups)
        Quant = self.env["stock.quant"].sudo().with_context(inventory_mode=True)
        products = self.env["product.product"].sudo().browse([
            product.id for product in products_by_ab_product.values()
        ])
        current_qty_by_product = self._get_inventory_sync_current_quantities(products, location)
        base_quant_by_product = self._get_inventory_sync_base_quants(products, location)
        quants_to_apply = Quant.browse()
        create_vals = []
        updated_count = 0
        unchanged_count = 0
        skipped_count = 0

        for ab_product, eplus_qty in groups:
            product = products_by_ab_product.get(ab_product.id)
            if not product or product.type == "service":
                skipped_count += 1
                continue

            target_qty = self._get_odoo_inventory_target_qty(ab_product, eplus_qty)
            if target_qty is None:
                skipped_count += 1
                continue
            current_qty = current_qty_by_product.get(product.id, 0.0)
            rounding = product.uom_id.rounding
            if float_compare(current_qty, target_qty, precision_rounding=rounding) == 0:
                unchanged_count += 1
                continue

            base_quant = base_quant_by_product.get(product.id)
            delta_qty = target_qty - current_qty
            if base_quant:
                target_base_qty = base_quant.quantity + delta_qty
                base_quant.inventory_quantity = target_base_qty
                quants_to_apply |= base_quant
            else:
                create_vals.append({
                    "product_id": product.id,
                    "location_id": location.id,
                    "inventory_quantity": delta_qty,
                })
            updated_count += 1

        if create_vals:
            quants_to_apply |= Quant.create(create_vals)
        if quants_to_apply:
            quants_to_apply.action_apply_inventory()

        _logger.info(
            "Eplus stock synced to Odoo inventory: warehouse=%s updated=%s unchanged=%s skipped=%s",
            warehouse.display_name,
            updated_count,
            unchanged_count,
            skipped_count,
        )
        return {
            "warehouse": warehouse.display_name,
            "updated": updated_count,
            "unchanged": unchanged_count,
            "skipped": skipped_count,
        }

    @api.model
    def _get_inventory_sync_warehouse(self):
        Warehouse = self.env["stock.warehouse"].sudo()
        warehouse = Warehouse.search([
            ("company_id", "=", self.env.company.id),
            ("name", "=", "ABDIN PHARMACIES"),
        ], limit=1)
        if not warehouse:
            warehouse = Warehouse.search([("company_id", "=", self.env.company.id)], limit=1)
        if not warehouse:
            raise UserError(_("No warehouse is configured for this company."))
        return warehouse

    @api.model
    def _get_inventory_sync_products(self, stock_groups):
        ab_products = self.env["ab_product"].sudo().browse([
            ab_product.id for ab_product, __qty in stock_groups if ab_product
        ])
        templates = self.env["product.template"].sudo().with_context(active_test=False).search([
            ("ab_product_id", "in", ab_products.ids),
        ])
        products_by_ab_product = {}
        for template in templates:
            product = template.product_variant_id or template.product_variant_ids[:1]
            if product:
                products_by_ab_product[template.ab_product_id.id] = product.sudo()
        return products_by_ab_product

    @api.model
    def _get_inventory_sync_current_quantities(self, products, location):
        if not products:
            return {}
        groups = self.env["stock.quant"].sudo()._read_group(
            [
                ("product_id", "in", products.ids),
                ("location_id", "child_of", location.id),
            ],
            groupby=["product_id"],
            aggregates=["quantity:sum"],
        )
        return {product.id: quantity or 0.0 for product, quantity in groups}

    @api.model
    def _get_inventory_sync_base_quants(self, products, location):
        if not products:
            return {}
        quants = self.env["stock.quant"].sudo().with_context(active_test=False).search([
            ("product_id", "in", products.ids),
            ("location_id", "=", location.id),
            ("lot_id", "=", False),
            ("package_id", "=", False),
            ("owner_id", "=", False),
        ])
        return {quant.product_id.id: quant for quant in quants}

    @api.model
    def _fetch_eplus_stock_rows(self):
        try:
            with self._connect_eplus_read(charset="CP1256", propagate_error=True) as conn:
                with conn.cursor() as cursor:
                    cursor.execute(EPLUS_STOCK_SQL)
                    columns = [column[0] for column in (cursor.description or [])]
                    return [self._normalize_eplus_row(row, columns=columns) for row in cursor.fetchall()]
        except Exception as error:
            _logger.exception("Eplus stock refresh failed")
            raise UserError(self.env._(
                "Could not refresh Eplus stock. The connection or source query failed. "
                "The previous snapshot has been kept. Please try again or contact support."
            )) from error

    @api.model
    def _fetch_eplus_stock_store_rows(self):
        try:
            with self._connect_eplus_read(charset="CP1256", propagate_error=True) as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT sto_id FROM Store ORDER BY sto_id")
                    store_ids = [row[0] for row in cursor.fetchall()]
                    for store_id in store_ids:
                        started = False
                        try:
                            for rows in self._execute_eplus_stock_store_query(
                                cursor, EPLUS_STOCK_STORE_SQL, (store_id,),
                            ):
                                started = True
                                yield rows
                        except Exception as error:
                            if started or not any(
                                marker in str(error).lower()
                                for marker in ("42s22", "invalid column name")
                            ):
                                raise
                            _logger.warning("Eplus branch metadata columns unavailable; loading stock without names.")
                            yield from self._execute_eplus_stock_store_query(
                                cursor, EPLUS_STOCK_STORE_BASIC_SQL, (store_id,),
                            )
        except Exception as error:
            _logger.exception("Eplus branch stock refresh failed")
            raise UserError(self.env._(
                "Could not refresh Eplus branch stock. The connection or source query failed. "
                "The previous snapshot has been kept. Please try again or contact support."
            )) from error

    @api.model
    def _execute_eplus_stock_store_query(self, cursor, sql, parameters):
        cursor.execute(sql, parameters)
        columns = [column[0] for column in (cursor.description or [])]
        while rows := cursor.fetchmany(1000):
            yield [self._normalize_eplus_store_row(row, columns=columns) for row in rows]

    @api.model
    def _normalize_eplus_row(self, row, columns=None):
        if not isinstance(row, dict):
            columns = columns or ["itm_id", "itm_code", "itm_qty"]
            row = dict(zip(columns, row))

        normalized_row = {
            str(key).lower(): value
            for key, value in row.items()
        }
        itm_id = normalized_row.get("itm_id")
        itm_code = normalized_row.get("itm_code")
        itm_qty = normalized_row.get("itm_qty")
        extra_data = {
            key: self._json_safe_value(value)
            for key, value in normalized_row.items()
            if key not in {"itm_id", "itm_code", "itm_qty"}
        }
        return {
            "itm_id": int(itm_id or 0),
            "itm_code": str(itm_code or "").strip(),
            "itm_qty": float(itm_qty or 0.0),
            "extra_data": extra_data,
        }

    @api.model
    def _normalize_eplus_store_row(self, row, columns=None):
        if not isinstance(row, dict):
            columns = columns or ["itm_id", "itm_code", "sto_id", "itm_qty"]
            row = dict(zip(columns, row))

        normalized_row = {
            str(key).lower(): value
            for key, value in row.items()
        }
        itm_id = normalized_row.get("itm_id")
        itm_code = normalized_row.get("itm_code")
        sto_id = normalized_row.get("sto_id")
        itm_qty = normalized_row.get("itm_qty")
        extra_data = {
            key: self._json_safe_value(value)
            for key, value in normalized_row.items()
            if key not in {"itm_id", "itm_code", "sto_id", "sto_code", "sto_name_ar", "sto_name_en", "itm_qty"}
        }
        return {
            "itm_id": int(itm_id or 0),
            "itm_code": str(itm_code or "").strip(),
            "sto_id": int(sto_id or 0),
            "sto_code": str(normalized_row.get("sto_code") or "").strip(),
            "store_name_ar": str(normalized_row.get("sto_name_ar") or "").strip(),
            "store_name_en": str(normalized_row.get("sto_name_en") or "").strip(),
            "itm_qty": float(itm_qty or 0.0),
            "extra_data": extra_data,
        }

    @api.model
    def _json_safe_value(self, value):
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        return value

    @api.model
    def _get_products_by_eplus_serial(self, itm_ids):
        products = self.env["ab_product"].sudo().with_context(active_test=False).search([
            ("eplus_serial", "in", itm_ids),
        ])
        products_by_serial = {}
        for product in products:
            products_by_serial.setdefault(int(product.eplus_serial or 0), product)
        return products_by_serial

    @api.model
    def _get_products_by_code(self, itm_codes):
        products = self.env["ab_product"].sudo().with_context(active_test=False).search([
            ("code", "in", itm_codes),
        ])
        products_by_code = {}
        for product in products:
            code = (product.code or "").strip()
            if code:
                products_by_code.setdefault(code, product)
        return products_by_code


class EplusStockSnapshotStore(models.Model):
    _name = "ab_eplus_stock_snapshot_store"
    _description = "Eplus Branch Stock Snapshot"
    _order = "itm_code, itm_id, sto_id"

    itm_id = fields.Integer(string="Eplus Item ID", required=True, index=True, readonly=True)
    itm_code = fields.Char(string="Item Code", index=True, readonly=True)
    sto_id = fields.Integer(string="Eplus Store ID", required=True, index=True, readonly=True)
    sto_code = fields.Char(string="Store Code", index=True, readonly=True)
    store_name_ar = fields.Char(string="Store Name Arabic", readonly=True)
    store_name_en = fields.Char(string="Store Name English", readonly=True)
    itm_qty = fields.Float(string="Eplus Quantity", readonly=True)
    extra_data = fields.Json(string="Additional Attributes", readonly=True)
    product_id = fields.Many2one("ab_product", string="Abdin Product", index=True, readonly=True)
    product_code = fields.Char(related="product_id.code", string="Product Code", readonly=True)
    product_name = fields.Char(related="product_id.name", string="Product Name", readonly=True)
    matched_by = fields.Selection(
        selection=[
            ("eplus_serial", "Eplus ID"),
            ("code", "Item Code"),
            ("none", "Not Matched"),
        ],
        default="none",
        required=True,
        readonly=True,
    )
    last_sync_date = fields.Datetime(string="Last Refresh", readonly=True)
    active = fields.Boolean(default=True, index=True)

    _itm_store_unique = models.UniqueIndex(
        "(itm_id, sto_id)",
        "Each Eplus item can only appear once per branch in the eCommerce branch stock snapshot.",
    )

    def action_refresh_branch_stock_from_eplus(self):
        return self.env["ab_eplus_stock_snapshot"].sudo().action_refresh_branch_stock_from_eplus()

    @api.model
    def _refresh_from_eplus_rows(self, rows, products_by_serial=None, products_by_code=None, sync_date=None, archive_stale=True):
        rows = rows or []
        now = sync_date or fields.Datetime.now()
        products_by_serial = products_by_serial or {}
        products_by_code = products_by_code or {}
        keys = [(row["itm_id"], row["sto_id"]) for row in rows]
        existing_by_key = {
            (rec.itm_id, rec.sto_id): rec
            for rec in self.with_context(active_test=False).search([
                ("itm_id", "in", [key[0] for key in keys] or [0]),
                ("sto_id", "in", [key[1] for key in keys] or [0]),
            ])
        }

        vals_to_create = []
        touched_ids = []
        matched_count = 0
        unmatched_count = 0

        for row in rows:
            itm_id = row["itm_id"]
            itm_code = row["itm_code"]
            product = products_by_serial.get(itm_id)
            matched_by = "eplus_serial" if product else "none"
            if not product and itm_code:
                product = products_by_code.get(itm_code)
                matched_by = "code" if product else "none"

            if product:
                matched_count += 1
            else:
                unmatched_count += 1

            vals = {
                "itm_id": itm_id,
                "itm_code": itm_code,
                "sto_id": row["sto_id"],
                "sto_code": row["sto_code"],
                "store_name_ar": row["store_name_ar"],
                "store_name_en": row["store_name_en"],
                "itm_qty": row["itm_qty"],
                "extra_data": row["extra_data"],
                "product_id": product.id if product else False,
                "matched_by": matched_by,
                "last_sync_date": now,
                "active": True,
            }
            key = (itm_id, row["sto_id"])
            existing = existing_by_key.get(key)
            if existing:
                existing.write(vals)
                touched_ids.append(existing.id)
            else:
                vals_to_create.append(vals)

        if vals_to_create:
            touched_ids.extend(self.create(vals_to_create).ids)

        stale_domain = [("active", "=", True)]
        if touched_ids:
            stale_domain.append(("id", "not in", touched_ids))
        stale_records = self.search(stale_domain) if archive_stale else self.browse()
        if stale_records:
            stale_records.write({"active": False, "last_sync_date": now})

        return {
            "total": len(rows),
            "matched": matched_count,
            "unmatched": unmatched_count,
            "stale": len(stale_records),
        }
