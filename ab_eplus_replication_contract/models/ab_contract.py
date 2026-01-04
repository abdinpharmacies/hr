# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models
from odoo.tools import config


_logger = logging.getLogger(__name__)

EPLUS_SERVER_IP = config.get("bconnect_ip1")
EPLUS_CONTRACT_SQL = """
select
    case c.cust_active when 1 then 1 else 0 end as active,
    concat(c.cust_name_ar, ' (', cc.cc_pay_perc, ')') as name,
    c.cust_name_ar as customer_name_ar,
    cc.*
from Customer_Contracts cc
join Customer c on cc.cc_cust_id = c.cust_id
where  c.cust_name_ar not like '%عروض%'
"""


def _to_bool(value):
    if value is None:
        return False
    try:
        return bool(int(value))
    except (TypeError, ValueError):
        return bool(value)


class AbContract(models.Model):
    _name = 'ab_contract'
    _inherit = ["ab_contract", "ab_eplus_connect"]

    eplus_serial = fields.Integer(index=True)
    last_update_date = fields.Datetime(index=True)
    eplus_create_date = fields.Datetime(index=True)

    @api.model
    def replicate_contracts_from_eplus(self, server=EPLUS_SERVER_IP, xrows=10000):
        _logger.info("Starting ePlus contract replication from %s", server)
        with self.connect_eplus(server=server, param_str="?") as conn:
            with conn.cursor(as_dict=True) as cr:
                cr.execute(EPLUS_CONTRACT_SQL)
                while True:
                    rows = cr.fetchall()
                    if not rows:
                        break
                    self._replicate_contract_rows(rows)
                    self.env.cr.commit()

        _logger.info("Completed ePlus contract replication")

    def _replicate_contract_rows(self, rows):
        for row in rows:
            values = self._prepare_contract_vals(row)
            eplus_serial = values.get("eplus_serial")
            if eplus_serial is None:
                continue

            existing = self.with_context(active_test=False).sudo().search(
                [("eplus_serial", "=", eplus_serial)],
                limit=1,
            )
            if existing:
                existing.with_context(eplus_replication=True).write(values)
            else:
                self.with_context(eplus_replication=True).create(values)

    @api.model
    def _prepare_contract_vals(self, row):
        last_update = row.get("sec_update_date") or row.get("sec_insert_date")
        disc_rule = row.get("cc_disc_rule")
        if disc_rule is not None:
            disc_rule = str(int(disc_rule))
            if disc_rule not in ("0", "1", "2"):
                disc_rule = False

        return {
            "eplus_serial": row.get("cc_id"),
            "name": row.get("name") or row.get("cc_name"),
            "max_bill_value": row.get("cc_max_bill_value"),
            "paid_percentage": row.get("cc_pay_perc"),
            "paid_amount": row.get("cc_pay_value"),
            "discount_percentage_rule": disc_rule,
            "max_company_to_pay": row.get("cc_g_p_doctor_max"),
            "local_product_discount": row.get("cc_local_items_disc"),
            "imported_product_discount": row.get("cc_imported_items_disc"),
            "local_made_product_discount": row.get("cc_local_made_items_disc"),
            "special_import_product_discount": row.get("cc_special_import_items_disc"),
            "investment_product_discount": row.get("cc_investment_items_disc"),
            "other_product_discount": row.get("cc_other_items_disc"),
            "active": _to_bool(row.get("active")),
            "last_update_date": last_update,
            "eplus_create_date": row.get("sec_insert_date"),
        }
