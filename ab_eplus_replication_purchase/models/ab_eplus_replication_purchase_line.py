import logging

from odoo import fields, models
from odoo.tools import ormcache, split_every

_logger = logging.getLogger(__name__)


def _get_item_discount(eplus_pur_price, eplus_tax_value, exact_tax_ratio):
    item_discount = 1 - (eplus_tax_value / (eplus_pur_price * exact_tax_ratio))
    return item_discount


class ReplicationPurchaseLine(models.AbstractModel):
    _inherit = 'ab_eplus_replication'

    def replicate_ab_purchase_line(self, replicate_all=False, update_target=None, xrows=10000, commit=False,
                                   where_extra_and="", eplus_serials=None, **kw):
        if update_target:
            return
        last_update_date = None if replicate_all or eplus_serials else self._get_last_update_date(
            model_name='ab_purchase_line')
        purchase_line = self._get_purchase_line_from_bconnect(last_update_date, xrows, where_extra_and,
                                                              eplus_serials=eplus_serials)

        # Lines can discover a missing bill, but never amend a bill already in
        # Odoo. In particular a rerun must not re-add a user's deleted line.
        missing_headers = set()
        for chunk in purchase_line:
            headers = {item['header_eplus_serial'] for item in chunk}
            missing_headers.update(headers - self._purchase_import_lookup('ab_purchase_header', headers).keys())
        for header_serials in split_every(500, sorted(missing_headers)):
            self.replicate_ab_purchase_header(eplus_serials=header_serials, commit=commit, xrows=xrows)

    def _get_purchase_line_from_bconnect(self, last_update_date, xrows, where_extra_and="", eplus_serials=None,
                                        header_serials=None):
        where_condition = self._get_where_condition(last_update_date)
        where_condition += (" and h.bill_status='0' " + where_extra_and)
        if eplus_serials:
            serials_str = ','.join(str(int(serial)) for serial in eplus_serials)
            where_condition += f" and main.serial in ({serials_str}) "
        if header_serials:
            serials_str = ','.join(str(int(serial)) for serial in header_serials)
            where_condition += f" and main.pth_id in ({serials_str}) "

        sql = f"""
        SET TRANSACTION ISOLATION LEVEL SNAPSHOT;
        SELECT main.pth_id as header_eplus_serial
                        ,main.itm_id as product_eplus_serial
                        ,main.exp_date as exp_date
                        ,main.qnty as qty
                        ,main.bonus as bonus
                        ,main.itm_sell as price
                        ,main.itm_pur_price as eplus_pur_price
                        ,main.itm_tax_price as eplus_tax_value
                        ,main.itm_extra_dis/100 as eplus_extra_disc_percent
                        ,main.serial as eplus_serial
                        ,((itm_pur_price*(100-itm_extra_dis)/100) +itm_tax_price) * qnty as eplus_line_cost
                        ,((itm_pur_price*(100-itm_extra_dis)/100)+itm_tax_price) *qnty 
                            + bonus * itm_tax_price as eplus_final_cost
                        ,COALESCE(main.sec_update_date, main.sec_insert_date) as last_update_date
                       FROM pur_trans_d main
                       join pur_trans_h h on h.pth_id = main.pth_id 
                       {where_condition}
                       order by last_update_date,h.pth_id
                       """
        yield from self._fetch_eplus_data(sql, last_update_date, xrows)

    def _purchase_import_line_values(self, item, product):
        item = dict(item, disc_tax_no_effect_value=0, taxes_ids=[
            fields.Command.set(self.env.ref("ab_taxes.ab_tax_exempt").ids)])
        self._update_item_dict_taxes(item)
        return {
            "eplus_serial": item['eplus_serial'],
            "product_id": product.id,
            "uom_id": product.unit_l_id.id,
            "exp_date": fields.Date.to_date(item['exp_date']),
            "qty": item['qty'],
            "disc_tax_no_effect_value": item['disc_tax_no_effect_value'],
            "bonus": item['bonus'],
            "purchase_price": round(item['eplus_pur_price'], 3),
            "price": item['price'],
            "extra_discount_percentage": item['eplus_extra_disc_percent'] * 100,
            "taxes_ids": item['taxes_ids'],
            "last_update_date": item['last_update_date'],
        }

    def _update_item_dict_taxes(self, item):
        eplus_pur_price = float(item['eplus_pur_price'])
        eplus_extra_disc = float(item['eplus_extra_disc_percent'])
        eplus_tax_value = float(item['eplus_tax_value'])

        if eplus_pur_price and abs(eplus_tax_value / eplus_pur_price * 100) > 1:
            qty = float(item['qty'])
            eplus_line_cost = float(item['eplus_line_cost'])
            tax_ratio = eplus_tax_value / (eplus_pur_price * (1 - eplus_extra_disc))
            exact_tax_ratio, taxes = self._get_exact_taxes(tax_ratio)

            # do not change purchase price, instead add extra discount to item
            discount = _get_item_discount(eplus_pur_price, eplus_tax_value, exact_tax_ratio)

            #
            odoo_pur_after_disc = eplus_pur_price - eplus_pur_price * discount
            odoo_cost = (odoo_pur_after_disc + odoo_pur_after_disc * exact_tax_ratio) * qty

            item['eplus_extra_disc_percent'] = discount
            item['disc_tax_no_effect_value'] = odoo_cost - eplus_line_cost
            item['taxes_ids'] = [fields.Command.set(taxes.ids)]

    def get_purchase_line(self, eplus_serial):
        return self._get_or_replicate_record(model_name='ab_purchase_line', eplus_serial=eplus_serial)

    @ormcache('tax_pur_ratio')
    def _get_exact_taxes(self, tax_pur_ratio):
        if 0.230 <= tax_pur_ratio <= 0.232:
            # 14% + 8% =  23.12%
            return 0.2312, (self.env.ref("ab_taxes.ab_tax_14") | self.env.ref("ab_taxes.ab_tax_schedule_8"))
        if 0.196 <= tax_pur_ratio <= 0.198:
            # 14% + 5% = 19.7%
            return 0.197, (self.env.ref("ab_taxes.ab_tax_14") | self.env.ref("ab_taxes.ab_tax_schedule_5"))
        if 0.139 <= tax_pur_ratio <= 0.141:
            # 14%
            return 0.14, (self.env.ref("ab_taxes.ab_tax_14"))
        if 0.079 <= tax_pur_ratio <= 0.081:
            # 8%
            return 0.08, (self.env.ref("ab_taxes.ab_tax_schedule_8"))
        if 0.049 <= tax_pur_ratio <= 0.051:
            # 5%
            return 0.05, (self.env.ref("ab_taxes.ab_tax_schedule_5"))
        if -0.001 <= tax_pur_ratio <= 0.001:
            # 0%
            return 0.0, (self.env.ref("ab_taxes.ab_tax_exempt"))

        return 0.14, (self.env.ref("ab_taxes.ab_tax_14"))

    def _get_wrong_purchase_headers(self):
        pur_mo = self.env['ab_purchase_header'].sudo()
        drafts = pur_mo.search(fields.Domain('status', '=', 'prepending') & fields.Domain('eplus_serial', '>', 0))
        return ','.join(str(pur.eplus_serial) for pur in drafts if abs(pur.total_cost - pur.net_invoice) >= 2)

    def replicate_ab_purchase_line_missing(self):
        eplus_serials_str = self._get_wrong_purchase_headers()
        if eplus_serials_str:
            _logger.warning("ePlus purchase drafts with a total mismatch need manual review: %s", eplus_serials_str)
