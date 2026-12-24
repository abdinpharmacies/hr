import math
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.ab_odoo_connect import OdooConnectionSingleton
from odoo.exceptions import AccessError, UserError


class ReplicaStockSnapshot(models.Model):
    _inherit = "ab_eplus_stock_snapshot"

    @api.model
    def _uses_replica_stock(self):
        return self.env["ir.config_parameter"].sudo().get_param(
            "ab_website_sale_product_replication.stock_source", "eplus",
        ) == "replica"

    def connect_eplus(self, *args, **kwargs):
        if self._uses_replica_stock():
            raise UserError(self.env._("Direct E-Plus access is disabled. Use the replication source."))
        return super().connect_eplus(*args, **kwargs)

    @api.model
    def _replica_stock_stores(self, requested_serials=None):
        if not self.env.su and not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators can read the replication stock source."))
        replica = self.env["ab_replica_db"].sudo().get_current_from_config()
        stores = replica.allowed_sales_store_ids if replica else self.env["ab_store"].sudo().search(
            fields.Domain("active", "=", True) & fields.Domain("allow_sale", "=", True),
        )
        stores = stores.filtered(lambda store: store.active and store.allow_sale)
        serials = stores.mapped("eplus_serial")
        if not stores or any(serial <= 0 for serial in serials) or len(set(serials)) != len(stores):
            raise UserError(self.env._("Replication stock requires unique product and branch identifiers and valid units."))
        if requested_serials is not None:
            if not set(requested_serials).issubset(serials):
                raise AccessError(self.env._("The requested branches are outside the website stock scope."))
            stores = stores.filtered(lambda store: store.eplus_serial in requested_serials)
        return stores

    @api.model
    def _replica_stock_connection(self):
        return OdooConnectionSingleton(self.env)

    @api.model
    def _replica_stock_store_map(self, connection, stores):
        rows = connection.execute_kw("ab_store", "search_read", [
            [("eplus_serial", "in", stores.mapped("eplus_serial")),
             ("active", "=", True), ("allow_sale", "=", True)],
        ], {"fields": ["code", "eplus_serial"], "context": {"active_test": False}})
        local = {store.eplus_serial: store for store in stores}
        result = {}
        seen = set()
        for row in rows:
            serial = row["eplus_serial"]
            if serial not in local or serial in seen or row["code"] != local[serial].code:
                raise UserError(self.env._("Replication stock requires unique product and branch identifiers and valid units."))
            seen.add(serial)
            result[row["id"]] = local[serial]
        if seen != set(local):
            raise UserError(self.env._("The replication source is missing an allowed branch or its stock is out of date."))
        return result

    @api.model
    def _replica_stock_marker(self, connection, store_ids):
        rows = connection.execute_kw("ab_sales_inventory", "read_group", [
            [("store_id", "in", store_ids)],
            ["write_date:max", "balance:sum"], ["store_id"],
        ], {"lazy": False})
        now = fields.Datetime.now()
        try:
            maximum_age = int(self.env["ir.config_parameter"].sudo().get_param(
                "ab_website_sale_product_replication.stock_max_age_seconds", "21600",
            ))
        except (ValueError, TypeError) as error:
            raise UserError(self.env._("The replication source is missing an allowed branch or its stock is out of date.")) from error
        if not 0 < maximum_age <= 86400:
            raise UserError(self.env._("The replication source is missing an allowed branch or its stock is out of date."))
        cutoff = now - timedelta(seconds=maximum_age)
        markers = {}
        for row in rows:
            store_id = row["store_id"][0]
            stamp = fields.Datetime.to_datetime(row.get("write_date"))
            if (store_id not in store_ids or store_id in markers or not stamp or stamp < cutoff
                    or stamp > now + timedelta(minutes=5) or not math.isfinite(row["balance"])):
                raise UserError(self.env._("The replication source is missing an allowed branch or its stock is out of date."))
            markers[store_id] = (row["__count"], row["write_date"], row["balance"])
        if set(markers) != set(store_ids):
            raise UserError(self.env._("The replication source is missing an allowed branch or its stock is out of date."))
        return markers

    @api.model
    def _replica_stock_rows(self, connection, store_map, item_ids=None):
        store_ids = sorted(store_map)
        before = self._replica_stock_marker(connection, store_ids)
        domain = [("store_id", "in", store_ids)]
        if item_ids is not None:
            domain.append(("product_eplus_serial", "in", item_ids))
        rows = connection.execute_kw("ab_sales_inventory", "read_group", [
            domain, ["balance:sum"], ["store_id", "product_eplus_serial"],
        ], {"lazy": False})
        if before != self._replica_stock_marker(connection, store_ids):
            raise UserError(self.env._("The replication stock changed during the read. Please retry."))
        serials = [row.get("product_eplus_serial") for row in rows]
        products = self.env["ab_product"].sudo().with_context(active_test=False).search(
            fields.Domain("eplus_serial", "in", serials),
        )
        by_serial = defaultdict(list)
        for product in products:
            by_serial[product.eplus_serial].append(product)
        result = []
        seen = set()
        for row in rows:
            store_id = row["store_id"][0]
            serial = row.get("product_eplus_serial")
            balance = row.get("balance")
            key = (store_id, serial)
            if (store_id not in store_map or key in seen or not serial or serial <= 0
                    or (item_ids is not None and serial not in item_ids)
                    or isinstance(balance, bool) or not isinstance(balance, (float, int))
                    or not math.isfinite(balance) or len(by_serial[serial]) != 1):
                raise UserError(self.env._("Replication stock requires unique product and branch identifiers and valid units."))
            seen.add(key)
            product = by_serial[serial][0]
            unit = product.unit_s_id
            if (not product.code or not unit or unit.unit_size != "small"
                    or not math.isfinite(unit.unit_no) or unit.unit_no <= 0):
                raise UserError(self.env._("Replication stock requires unique product and branch identifiers and valid units."))
            quantity = max(balance, 0.0) * unit.unit_no
            if not math.isfinite(quantity):
                raise UserError(self.env._("Replication stock requires unique product and branch identifiers and valid units."))
            store = store_map[store_id]
            result.append({
                "itm_id": serial, "itm_code": product.code,
                "itm_qty": quantity,
                "sto_id": store.eplus_serial, "sto_code": store.code,
                "store_name_ar": store.with_context(lang="ar_001").name,
                "store_name_en": store.with_context(lang="en_US").name,
                "extra_data": {"source": "replica", "source_write_date": before[store_id][1]},
            })
        return result

    @api.model
    def _fetch_eplus_stock_store_rows(self):
        if not self._uses_replica_stock():
            yield from super()._fetch_eplus_stock_store_rows()
            return
        stores = self._replica_stock_stores()
        connection = self._replica_stock_connection()
        store_map = self._replica_stock_store_map(connection, stores)
        for source_id, store in store_map.items():
            yield self._replica_stock_rows(connection, {source_id: store})

    @api.model
    def _fetch_eplus_stock_rows(self):
        if not self._uses_replica_stock():
            return super()._fetch_eplus_stock_rows()
        totals = {}
        for batch in self._fetch_eplus_stock_store_rows():
            for row in batch:
                entry = totals.setdefault(row["itm_id"], {
                    "itm_id": row["itm_id"], "itm_code": row["itm_code"],
                    "itm_qty": 0.0, "extra_data": {"source": "replica"},
                })
                entry["itm_qty"] += row["itm_qty"]
        return list(totals.values())

    @api.model
    def _fetch_live_stock_quantities(self, item_ids, store_ids):
        if not self._uses_replica_stock():
            return super()._fetch_live_stock_quantities(item_ids, store_ids)
        if not item_ids or not store_ids:
            return {}
        stores = self._replica_stock_stores(store_ids)
        connection = self._replica_stock_connection()
        store_map = self._replica_stock_store_map(connection, stores)
        totals = defaultdict(float)
        for row in self._replica_stock_rows(connection, store_map, item_ids):
            totals[row["itm_id"]] += row["itm_qty"]
        return dict(totals)

    @api.model
    def _fetch_eplus_catalog_names(self, itm_ids):
        if not self._uses_replica_stock():
            return super()._fetch_eplus_catalog_names(itm_ids)
        result = defaultdict(list)
        products = self.env["ab_product"].with_context(active_test=False).search(
            fields.Domain("eplus_serial", "in", itm_ids),
        )
        for product in products:
            result[product.eplus_serial].append((
                product.code, product.with_context(lang="ar_001").name,
                product.with_context(lang="en_US").name, product.active,
            ))
        return dict(result)

    @api.model
    def _fetch_image_fallback_catalog(self, codes):
        if not self._uses_replica_stock():
            return super()._fetch_image_fallback_catalog(codes)
        result = defaultdict(list)
        products = self.env["ab_product"].with_context(active_test=False).search(
            fields.Domain("code", "in", codes) & fields.Domain("eplus_serial", ">", 0),
        )
        for product in products:
            result[product.code].append({
                "item_id": product.eplus_serial, "price": product.default_price,
                "active": product.active, "name": product.name,
            })
        return dict(result)
