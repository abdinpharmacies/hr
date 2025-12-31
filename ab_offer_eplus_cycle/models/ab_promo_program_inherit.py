import logging

import pymssql
from odoo import fields, models
from odoo.exceptions import ValidationError

CUSTOMER_OFF = 76533

_logger = logging.getLogger(__name__)


class AbPromoProgram(models.Model):
    _inherit = "ab_promo_program"

    def mssql_branch_connect(self, store_ip):
        return pymssql.connect(
            server=store_ip,
            user="repl",
            password="2020ePlu$@BC0nnect",
            database="Genius",
            charset="CP1256",
        )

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
                stores = Store.search([("active", "=", True),('allow_sale', '=', True)])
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

    def _create_msg_log(
        self,
        store,
        reason,
        action=None,
        promo_program=None,
        status=None,
        event_type=None,
    ):
        if not store:
            return
        msg = reason if not action else f"[{action}] {reason}"
        values = {
            "store_id": store.id,
            "msg": msg,
            "logged_at": fields.Datetime.now(),
        }
        if promo_program:
            values["promo_program_id"] = promo_program.id
        if status:
            values["status"] = status
        if event_type:
            values["event_type"] = event_type
        try:
            OfferLog = self.env["ab_offer_log"].sudo()
            last_log = False
            if promo_program:
                last_log = OfferLog.search(
                    [
                        ("store_id", "=", store.id),
                        ("promo_program_id", "=", promo_program.id),
                    ],
                    order="logged_at DESC",
                    limit=1,
                )
            if last_log:
                last_log.write(values)
            else:
                OfferLog.create(values)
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

    def _apply_customer_off_operation(
        self,
        stores,
        product_serials,
        action,
        promo_program=None,
        status=None,
        event_type=None,
    ):
        if not stores:
            _logger.warning("ab_offer_eplus_cycle: no stores configured for CUSTOMER_OFF update.")
            return False
        if not product_serials:
            for store in stores:
                self._create_msg_log(
                    store,
                    reason="No products to update.",
                    action="skip",
                    promo_program=promo_program,
                    status=status,
                    event_type=event_type,
                )
            return False
        ok = True
        for store in stores:
            if not store.ip1:
                self._create_msg_log(
                    store,
                    reason="Missing store IP (ip1).",
                    action="warning",
                    promo_program=promo_program,
                    status="failed",
                    event_type=event_type,
                )
                ok = False
                continue
            try:
                if action == "add":
                    self._customer_off_add_products(store, product_serials)
                elif action == "remove":
                    self._customer_off_remove_products(store, product_serials)
                else:
                    raise ValueError(f"Unknown action: {action}")
                self._create_msg_log(
                    store,
                    reason="Customer_OFF updated.",
                    action="success",
                    promo_program=promo_program,
                    status=status,
                    event_type=event_type,
                )
            except (pymssql.InterfaceError, pymssql.OperationalError):
                _logger.exception(
                    "ab_offer_eplus_cycle: failed to connect to store %s for CUSTOMER_OFF %s",
                    store.id,
                    action,
                )
                self._create_msg_log(
                    store,
                    reason="Store connection failed.",
                    action="connect_failed",
                    promo_program=promo_program,
                    status="failed",
                    event_type=event_type,
                )
                ok = False
            except Exception:
                _logger.exception(
                    "ab_offer_eplus_cycle: failed CUSTOMER_OFF %s for store %s",
                    action,
                    store.id,
                )
                self._create_msg_log(
                    store,
                    reason="Customer_OFF update failed.",
                    action="danger",
                    promo_program=promo_program,
                    status="failed",
                    event_type=event_type,
                )
                ok = False
        return ok

    def end_offer_for_customer_off(
        self,
        products=None,
        stores=None,
        status=None,
        event_type=None,
    ):
        for rec in self:
            product_serials = rec._get_product_eplus_serials(products)
            target_stores = rec._normalize_stores(stores)
            rec._apply_customer_off_operation(
                target_stores,
                product_serials,
                action="add",
                promo_program=rec,
                status=status,
                event_type=event_type,
            )

    def start_offer_for_customer_off(
        self,
        products=None,
        stores=None,
        status=None,
        event_type=None,
    ):
        for rec in self:
            product_serials = rec._get_product_eplus_serials(products)
            target_stores = rec._normalize_stores(stores)
            rec._apply_customer_off_operation(
                target_stores,
                product_serials,
                action="remove",
                promo_program=rec,
                status=status,
                event_type=event_type,
            )

    def cron_replicate_offers(self):
        OfferLog = self.env["ab_offer_log"].sudo()
        Store = self.env["ab_store"]
        stores = Store.search([("active", "=", True), ('allow_sale', '=', True)])

        for store in stores:
            store_offers = self.search(
                [
                    "|",
                    ("store_ids", "=", False),
                    ("store_ids", "in", store.id),
                ]
            )
            if not store_offers:
                continue

            for rec in store_offers:
                current_status = rec.status or "pending"
                last_log = OfferLog.search(
                    [
                        ("store_id", "=", store.id),
                        ("promo_program_id", "=", rec.id),
                        ("status", "!=", False),
                    ],
                    order="logged_at DESC",
                    limit=1,
                )
                last_status = last_log.status if last_log else None

                if current_status == "running":
                    if last_status == "running":
                        continue
                    rec.start_offer_for_customer_off(
                        rec.product_ids,
                        stores=store,
                        status=current_status,
                        event_type="promo_deactivate",
                    )
                else:
                    if last_status == current_status:
                        continue
                    rec.end_offer_for_customer_off(
                        rec.product_ids,
                        stores=store,
                        status=current_status,
                        event_type="promo_activate",
                    )

    def unlink(self):
        if any(record.status != "pending" for record in self):
            raise ValidationError("Cannot delete records with status other than 'pending'.")
        return super().unlink()
