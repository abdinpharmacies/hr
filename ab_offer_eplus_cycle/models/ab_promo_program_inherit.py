import logging

from odoo import fields, models
from odoo.exceptions import ValidationError, UserError

CUSTOMER_OFF = 76533

_logger = logging.getLogger(__name__)

PARAM_STR = '?'


class AbPromoProgram(models.Model):
    _name = "ab_promo_program"
    _inherit = ['ab_eplus_connect', "ab_promo_program"]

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
        except Exception as ex:
            _logger.error(repr(ex))
            _logger.warning(
                "ab_offer_eplus_cycle: failed to log for store %s: %s",
                store.id,
                msg,
            )

    def _customer_off_add_products(self, store, product_serials):
        placeholders = ",".join([PARAM_STR] * len(product_serials))
        sql = f"""
            insert into Customer_Items (ci_cust_id, ci_itm_id, sec_insert_uid, sec_insert_date)
            select {PARAM_STR}, ic.itm_id, '3', getdate()
            from Item_Catalog ic
            where ic.itm_id in ({placeholders})
              and not exists (
                  select 1 from Customer_Items ci
                  where ci.ci_cust_id={PARAM_STR} and ci.ci_itm_id=ic.itm_id
              )
        """
        params = (CUSTOMER_OFF,) + tuple(product_serials) + (CUSTOMER_OFF,)
        with self.connect_eplus(store.ip1, param_str=PARAM_STR) as cnx:
            cursor = cnx.cursor()
            cursor.execute(sql, params)
            cnx.commit()

    def _customer_off_remove_products(self, store, product_serials):
        placeholders = ",".join(["?"] * len(product_serials))
        sql = f"""
            delete from Customer_Items
            where ci_cust_id={PARAM_STR} and ci_itm_id in ({placeholders})
        """
        params = (CUSTOMER_OFF,) + tuple(product_serials)
        with self.connect_eplus(store.ip1, param_str=PARAM_STR) as cnx:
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
            except UserError as ex:
                _logger.warning(
                    "ab_offer_eplus_cycle: store %s CUSTOMER_OFF %s failed: %s",
                    store.id,
                    action,
                    ex,
                )
                self._create_msg_log(
                    store,
                    reason=str(ex),
                    action="connect_failed",
                    promo_program=promo_program,
                    status="failed",
                    event_type=event_type,
                )
                ok = False
            except Exception as ex:
                _logger.error(
                    "ab_offer_eplus_cycle: unexpected error for store %s CUSTOMER_OFF %s: %r",
                    store.id,
                    action,
                    ex,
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
        return ok

    def end_offer_for_customer_off(
            self,
            products=None,
            stores=None,
            status=None,
            event_type=None,
    ):
        for rec in self:
            product_serials = products and products.mapped('eplus_serial')
            target_stores = stores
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
            product_serials = products and products.mapped('eplus_serial')
            target_stores = stores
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
