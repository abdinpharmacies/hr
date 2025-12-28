import logging

import pymssql
from odoo import api, fields, models
from odoo.exceptions import ValidationError

CUSTOMER_OFF = 76533

_logger = logging.getLogger(__name__)


class AbPromoProgram(models.Model):
    _inherit = "ab_promo_program"

    status = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("running", "Running"),
            ("finished", "Finished"),
        ],
        compute="_compute_status",
        store=True,
        default="pending",
    )

    def mssql_branch_connect(self, store_ip):
        return pymssql.connect(
            server=store_ip,
            user="repl",
            password="2020ePlu$@BC0nnect",
            database="Genius",
            charset="CP1256",
        )

    @api.depends("rule_date_from", "rule_date_to")
    def _compute_status(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.rule_date_from and rec.rule_date_to:
                if rec.rule_date_from <= now < rec.rule_date_to:
                    rec.status = "running"
                elif now >= rec.rule_date_to:
                    rec.status = "finished"
                else:
                    rec.status = "pending"
            else:
                rec.status = "pending"

    def _normalize_products(self, products=None):
        Product = self.env["ab_product"]
        if products is None:
            return self.product_ids
        if isinstance(products, models.BaseModel):
            return products
        if isinstance(products, (list, tuple, set)):
            return Product.browse(list(products))
        return Product.browse([products])

    def _normalize_stores(self, stores=None):
        Store = self.env["ab_store"]
        if stores is None:
            stores = self.store_ids
            if not stores:
                stores = Store.search([("active", "=", True)])
            return stores
        if isinstance(stores, models.BaseModel):
            return stores
        if isinstance(stores, (list, tuple, set)):
            return Store.browse(list(stores))
        return Store.browse([stores])

    def _get_product_eplus_serials(self, products=None):
        products = self._normalize_products(products)
        serials = []
        missing = self.env["ab_product"]
        for product in products:
            try:
                serial = int(product.eplus_serial or 0)
            except Exception:
                serial = 0
            if serial:
                serials.append(serial)
            else:
                missing |= product
        if missing:
            _logger.warning(
                "ab_offer_eplus_cycle: missing eplus_serial for products %s",
                missing.ids,
            )
        return serials

    def _create_msg_log(self, store, reason, action=None):
        if not store:
            return
        msg = reason if not action else f"[{action}] {reason}"
        try:
            self.env["ab_offer_log"].sudo().create(
                {
                    "store_id": store.id,
                    "msg": msg,
                }
            )
        except Exception:
            _logger.warning(
                "ab_offer_eplus_cycle: failed to log for store %s: %s",
                store.id,
                msg,
            )

    def _customer_off_add_products(self, store, product_serials):
        placeholders = ",".join(["%s"] * len(product_serials))
        sql = f"""
            insert into Customer_Items (ci_cust_id, ci_itm_id, sec_insert_uid, sec_insert_date)
            select %s, ic.itm_id, '3', getdate()
            from Item_Catalog ic
            where ic.itm_id in ({placeholders})
              and not exists (
                  select 1 from Customer_Items ci
                  where ci.ci_cust_id=%s and ci.ci_itm_id=ic.itm_id
              )
        """
        params = (CUSTOMER_OFF,) + tuple(product_serials) + (CUSTOMER_OFF,)
        with self.mssql_branch_connect(store.ip1) as cnx:
            cursor = cnx.cursor()
            cursor.execute(sql, params)
            cnx.commit()

    def _customer_off_remove_products(self, store, product_serials):
        placeholders = ",".join(["%s"] * len(product_serials))
        sql = f"""
            delete from Customer_Items
            where ci_cust_id=%s and ci_itm_id in ({placeholders})
        """
        params = (CUSTOMER_OFF,) + tuple(product_serials)
        with self.mssql_branch_connect(store.ip1) as cnx:
            cursor = cnx.cursor()
            cursor.execute(sql, params)
            cnx.commit()

    def _apply_customer_off_operation(self, stores, product_serials, action):
        if not product_serials:
            return False
        if not stores:
            _logger.warning("ab_offer_eplus_cycle: no stores configured for CUSTOMER_OFF update.")
            return False
        ok = True
        for store in stores:
            if not store.ip1:
                self._create_msg_log(store, reason="Missing store IP (ip1).", action="warning")
                ok = False
                continue
            try:
                if action == "add":
                    self._customer_off_add_products(store, product_serials)
                elif action == "remove":
                    self._customer_off_remove_products(store, product_serials)
                else:
                    raise ValueError(f"Unknown action: {action}")
                self._create_msg_log(store, reason="Customer_OFF updated.", action="success")
            except Exception:
                _logger.exception(
                    "ab_offer_eplus_cycle: failed CUSTOMER_OFF %s for store %s",
                    action,
                    store.id,
                )
                self._create_msg_log(store, reason="Customer_OFF update failed.", action="danger")
                ok = False
        return ok

    def add_products_to_customer_off(self, products=None, stores=None):
        for rec in self:
            product_serials = rec._get_product_eplus_serials(products)
            target_stores = rec._normalize_stores(stores)
            rec._apply_customer_off_operation(target_stores, product_serials, action="add")

    def remove_products_from_customer_off(self, products=None, stores=None):
        for rec in self:
            product_serials = rec._get_product_eplus_serials(products)
            target_stores = rec._normalize_stores(stores)
            rec._apply_customer_off_operation(target_stores, product_serials, action="remove")

    def cron_replicate_offers(self):
        now = fields.Datetime.now()
        OfferLog = self.env["ab_offer_log"].sudo()
        Store = self.env["ab_store"]
        stores = Store.search([("active", "=", True)])

        for store in stores:
            last_log = OfferLog.search(
                [("store_id", "=", store.id)],
                order="logged_at DESC",
                limit=1,
            )
            domain = []
            if last_log.logged_at:
                domain = [("write_date", ">", last_log.logged_at)]
            updated_offers = self.search(domain)
            if not updated_offers:
                continue
            store_offers = updated_offers.filtered(
                lambda o: not o.store_ids or store in o.store_ids
            )
            if not store_offers:
                continue

            active_offers = self.search(
                [
                    "|",
                    ("store_ids", "=", False),
                    ("store_ids", "in", store.id),
                    ("rule_date_from", "<=", now),
                    ("rule_date_to", ">", now),
                ]
            )
            active_products = active_offers.mapped("product_ids")
            for rec in store_offers:
                if rec.rule_date_from and rec.rule_date_to and rec.rule_date_from <= now < rec.rule_date_to:
                    rec.remove_products_from_customer_off(rec.product_ids, stores=store)
                elif rec.rule_date_to and now >= rec.rule_date_to:
                    products_to_block = rec.product_ids - active_products
                    if products_to_block:
                        rec.add_products_to_customer_off(products_to_block, stores=store)
            store_offers._compute_status()

    def unlink(self):
        if any(record.status != "pending" for record in self):
            raise ValidationError("Cannot delete records with status other than 'pending'.")
        return super().unlink()
