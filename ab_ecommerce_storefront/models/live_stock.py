import logging

from odoo import fields, models


_logger = logging.getLogger(__name__)


class Website(models.Model):
    _inherit = "website"

    def _ab_live_stock_key(self, product):
        self.ensure_one()
        product.ensure_one()
        return "ab_storefront_live_stock", self.id, self.company_id.id, product.id

    def _ab_live_stock_quantity(self, product):
        return self.env.cr.cache.get(self._ab_live_stock_key(product))

    def _ab_live_stock_store_ids(self):
        self.ensure_one()
        replica_sudo = self.env["ab_replica_db"].sudo().get_current_from_config()
        stores_sudo = replica_sudo.allowed_sales_store_ids if replica_sudo else self.env["ab_store"].sudo().search(
            fields.Domain("active", "=", True)
            & fields.Domain("allow_sale", "=", True)
            & fields.Domain("eplus_serial", ">", 0)
        )
        return sorted({store.eplus_serial for store in stores_sudo
                       if store.active and store.allow_sale and store.eplus_serial > 0})

    def _ab_refresh_product_stock(self, products):
        self.ensure_one()
        self.check_access("read")
        products.check_access("read")
        if self.company_id != self.env.company or not self.has_ecommerce_access():
            return
        products = products.filtered(lambda product: (
            product.active and product.sale_ok and product.is_published
            and (not product.company_id or product.company_id == self.company_id)
            and (not product.website_id or product.website_id == self)
            and self._ab_live_stock_key(product) not in self.env.cr.cache
        ))
        if not products:
            return
        products_sudo = products.sudo().filtered(
            lambda product: product.is_storable and product._ab_website_uses_eplus_stock()
        )
        if not products_sudo:
            return
        for product in products_sudo:
            self.env.cr.cache[self._ab_live_stock_key(product)] = None
        store_ids = self._ab_live_stock_store_ids()
        if not store_ids:
            return
        snapshots_sudo = self.env["ab_eplus_stock_snapshot"].sudo()
        rows_sudo = snapshots_sudo.search(
            fields.Domain("product_id", "in", products_sudo.ab_product_id.ids)
            & fields.Domain("active", "=", True)
        )
        item_ids_by_product = {}
        for product in products_sudo:
            source_sudo = product.ab_product_id
            item_ids = {row.itm_id for row in rows_sudo
                        if row.product_id == source_sudo and row.itm_id > 0}
            if not item_ids and source_sudo.eplus_serial > 0:
                item_ids.add(source_sudo.eplus_serial)
            item_ids_by_product[product.id] = item_ids
        item_ids = sorted(set().union(*item_ids_by_product.values()))
        if not item_ids or len(item_ids) + len(store_ids) > 2000:
            return
        try:
            quantities = self._ab_fetch_product_stock(item_ids, store_ids)
        except Exception as error:
            _logger.warning("Storefront live stock read unavailable for website %s (%s)", self.id, type(error).__name__)
            return
        for product in products_sudo:
            items = item_ids_by_product[product.id]
            if not items:
                continue
            quantity = snapshots_sudo._get_odoo_inventory_target_qty(
                product.ab_product_id, sum(quantities.get(item_id, 0.0) for item_id in items),
            )
            self.env.cr.cache[self._ab_live_stock_key(product)] = quantity or 0.0

    def _ab_fetch_product_stock(self, item_ids, store_ids):
        item_placeholders = ",".join(["%s"] * len(item_ids))
        store_placeholders = ",".join(["%s"] * len(store_ids))
        connector_sudo = self.env["ab_eplus_stock_snapshot"].sudo()
        with connector_sudo.connect_eplus(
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
