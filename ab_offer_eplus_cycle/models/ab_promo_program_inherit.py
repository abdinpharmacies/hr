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
        self.env.cr.commit()

    def _customer_off_add_products(self, store, product_serials):
        sql, params = self._customer_off_add_query(product_serials)
        with self.connect_eplus(store.ip1, param_str=PARAM_STR) as cnx:
            cursor = cnx.cursor()
            cursor.execute(sql, params)
            cnx.commit()

    def _customer_off_remove_products(self, store, product_serials):
        sql, params = self._customer_off_remove_query(product_serials)
        with self.connect_eplus(store.ip1, param_str=PARAM_STR) as cnx:
            cursor = cnx.cursor()
            cursor.execute(sql, params)
            cnx.commit()

    def _customer_off_add_query(self, product_serials):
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
        return sql, params

    def _customer_off_remove_query(self, product_serials):
        placeholders = ",".join([PARAM_STR] * len(product_serials))
        sql = f"""
            delete from Customer_Items
            where ci_cust_id={PARAM_STR} and ci_itm_id in ({placeholders})
        """
        params = (CUSTOMER_OFF,) + tuple(product_serials)
        return sql, params

    def _apply_customer_off_batch(
            self,
            store,
            offers_info,
            action,
            exclude_serials=None,
            excluded_reason=None,
    ):
        if not offers_info:
            return False

        exclude_serials = set(exclude_serials or [])
        offers_with_serials = []
        all_serials = []
        for offer, status, event_type in offers_info:
            raw_serials = [s for s in offer.product_ids.mapped('eplus_serial') if s]
            if exclude_serials:
                serials = [s for s in raw_serials if s not in exclude_serials]
            else:
                serials = raw_serials
            if not serials:
                if raw_serials and exclude_serials:
                    reason = excluded_reason or "Skipped due to running offer."
                else:
                    reason = "No products to update."
                self._create_msg_log(
                    store,
                    reason=reason,
                    action="skip",
                    promo_program=offer,
                    status=status,
                    event_type=event_type,
                )
                continue
            offers_with_serials.append((offer, status, event_type))
            all_serials.extend(serials)

        if not all_serials:
            return False
        if not store.ip1:
            for offer, status, event_type in offers_with_serials:
                self._create_msg_log(
                    store,
                    reason="Missing store IP (ip1).",
                    action="warning",
                    promo_program=offer,
                    status="failed",
                    event_type=event_type,
                )
            return False

        all_serials = list(dict.fromkeys(all_serials))
        try:
            if action == "add":
                sql, params = self._customer_off_add_query(all_serials)
            elif action == "remove":
                sql, params = self._customer_off_remove_query(all_serials)
            else:
                raise ValueError(f"Unknown action: {action}")
            with self.connect_eplus(store.ip1, param_str=PARAM_STR) as cnx:
                cursor = cnx.cursor()
                cursor.execute(sql, params)
                cnx.commit()
            for offer, status, event_type in offers_with_serials:
                self._create_msg_log(
                    store,
                    reason="Customer_OFF updated.",
                    action="success",
                    promo_program=offer,
                    status=status,
                    event_type=event_type,
                )
            return True
        except UserError as ex:
            _logger.warning(
                "ab_offer_eplus_cycle: store %s CUSTOMER_OFF %s failed: %s",
                store.id,
                action,
                ex,
            )
            for offer, status, event_type in offers_with_serials:
                self._create_msg_log(
                    store,
                    reason=str(ex),
                    action="connect_failed",
                    promo_program=offer,
                    status=status,
                    event_type=event_type,
                )
            return False
        except Exception as ex:
            _logger.error(
                "ab_offer_eplus_cycle: unexpected error for store %s CUSTOMER_OFF %s: %r",
                store.id,
                action,
                ex,
            )
            for offer, status, event_type in offers_with_serials:
                self._create_msg_log(
                    store,
                    reason="Store connection failed.",
                    action="connect_failed",
                    promo_program=offer,
                    status=status,
                    event_type=event_type,
                )
            return False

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
            running_serials = set(
                s
                for s in store_offers.filtered(lambda o: o.status == "running")
                .mapped("product_ids")
                .mapped("eplus_serial")
                if s
            )
            last_logs = OfferLog.search(
                [
                    ("store_id", "=", store.id),
                    ("promo_program_id", "in", store_offers.ids),
                    ("status", "!=", False),
                ],
                order="logged_at DESC",
            )
            last_status_by_promo = {}
            for log in last_logs:
                promo_id = log.promo_program_id.id
                if promo_id not in last_status_by_promo:
                    last_status_by_promo[promo_id] = log.status

            offers_to_start = []
            offers_to_end = []
            for rec in store_offers:
                current_status = rec.status or "pending"
                last_status = last_status_by_promo.get(rec.id)

                if current_status == "running":
                    if last_status == "running":
                        continue
                    offers_to_start.append((rec, current_status, "promo_deactivate"))
                else:
                    if last_status == current_status:
                        continue
                    offers_to_end.append((rec, current_status, "promo_activate"))

            if offers_to_start:
                self._apply_customer_off_batch(store, offers_to_start, action="remove")
            if offers_to_end:
                self._apply_customer_off_batch(
                    store,
                    offers_to_end,
                    action="add",
                    exclude_serials=running_serials,
                    excluded_reason="Skipped due to running offer.",
                )

    def unlink(self):
        if any(record.status != "pending" for record in self):
            raise ValidationError("Cannot delete records with status other than 'pending'.")
        return super().unlink()
