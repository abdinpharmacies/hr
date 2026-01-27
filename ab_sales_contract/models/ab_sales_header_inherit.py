import logging

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from odoo.addons.ab_sales.models.ab_sales_header import _fifo_batches_for_line, PARAM_STR


class AbSalesHeaderContract(models.Model):
    _inherit = "ab_sales_header"

    _logger = logging.getLogger(__name__)

    contract_id = fields.Many2one("ab_contract", string="Contract")

    # Stored totals for clarity on the header.
    discount = fields.Float(
        string="Total Discount",
        compute="_compute_contract_totals",
        store=True,
        readonly=True,
    )
    total_after_discount = fields.Float(
        string="Total After Discount",
        compute="_compute_contract_totals",
        store=True,
        readonly=True,
    )
    cust_pay = fields.Float(
        string="Customer Pay",
        compute="_compute_contract_totals",
        readonly=True,
    )
    company_pay = fields.Float(
        string="Company Pay",
        compute="_compute_contract_totals",
        readonly=True,
    )

    # -------------------------------------------------------------------------
    # Contract validation
    # -------------------------------------------------------------------------
    def _ab_contract_validate(self):
        for rec in self:
            contract = rec.contract_id
            if not contract:
                continue

            if not contract.active:
                raise ValidationError(_("The selected contract is not active."))

    @api.constrains("contract_id")
    def _check_ab_contract_allowed(self):
        self._ab_contract_validate()

    # -------------------------------------------------------------------------
    # Pricing recomputation (header + lines)
    # -------------------------------------------------------------------------
    def _ab_contract_recompute_lines(self):
        """
        Update stored contract pricing fields on lines whenever contract/customer/line inputs change.

        This is invoked from:
        - header onchange(contract/customer)
        - line onchange(product/qty/price)
        - line create/write (see `ab_sales_line_inherit`)
        """
        for header in self:
            header._ab_contract_recompute_lines_single()

    def _ab_contract_recompute_lines_single(self):
        self.ensure_one()
        header = self

        contract = header.contract_id
        if not contract:
            for line in header.line_ids:
                gross = float(line.qty or 0.0) * float(line.sell_price or 0.0)
                line.with_context(ab_skip_contract_pricing=True).write({
                    "discount": 0.0,
                    "ab_contract_discount_source": "none",
                    "ab_contract_copay_mode": False,
                    "ab_contract_copay_percent": 0.0,
                    "ab_contract_gross_amount": gross,
                    "ab_contract_discount_amount": 0.0,
                    "ab_contract_net_amount": gross,
                    "ab_customer_amount": 0.0,
                    "ab_company_amount": 0.0,
                }) if line.id else line.update({
                    "discount": 0.0,
                    "ab_contract_discount_source": "none",
                    "ab_contract_copay_mode": False,
                    "ab_contract_copay_percent": 0.0,
                    "ab_contract_gross_amount": gross,
                    "ab_contract_discount_amount": 0.0,
                    "ab_contract_net_amount": gross,
                    "ab_customer_amount": 0.0,
                    "ab_company_amount": 0.0,
                })
            return

        header._ab_contract_validate()
        discount_rule = header.contract_id.discount_percentage_rule

        # 1) Resolve discount percent per line (contract table -> origin defaults -> 0).
        line_data = []
        for line in header.line_ids:
            gross = float(line.qty or 0.0) * float(line.sell_price or 0.0)
            discount_pct, discount_source = line._ab_contract_get_discount_percent(contract)
            discount_pct = max(0.0, min(100.0, float(discount_pct or 0.0)))
            line_data.append({
                "line": line,
                "gross": gross,
                "discount_pct": discount_pct,
                "discount_source": discount_source,
            })

        paid_percentage = float(contract.paid_percentage or 0.0)
        paid_amount = float(contract.paid_amount or 0.0)

        # 2) Determine effective copay percent (based on gross).
        if paid_percentage > 0.0:
            effective_copay_pct = max(0.0, min(100.0, paid_percentage))
            copay_source = "percentage"
        elif paid_amount > 0.0:
            # Convert "fixed copay amount" into an effective percentage based on the current header lines.
            basis_total = 0.0
            for d in line_data:
                basis_total += d["gross"]
            effective_copay_pct = 0.0 if basis_total <= 0.0 else min(100.0,
                                                                     max(0.0, (paid_amount / basis_total) * 100.0))
            copay_source = "amount"
        else:
            effective_copay_pct = 0.0
            copay_source = "none"

        # 3) Apply per-line pricing.
        for d in line_data:
            line = d["line"]
            gross = d["gross"]
            discount_pct = d["discount_pct"]

            # Discount always applied on gross
            discount_amount = gross * (discount_pct / 100.0)
            net = gross - discount_amount

            base_customer = gross * (effective_copay_pct / 100.0)
            base_company = gross - base_customer

            if discount_rule == "person":
                customer_amount = max(0.0, base_customer - discount_amount)
                customer_amount = min(net, customer_amount)
                company_amount = net - customer_amount
            elif discount_rule == "all":
                if copay_source == "percentage" and gross > 0.0:
                    customer_discount = discount_amount * (base_customer / gross)
                    customer_amount = max(0.0, base_customer - customer_discount)
                    customer_amount = min(net, customer_amount)
                    company_amount = net - customer_amount
                else:
                    company_amount = max(0.0, base_company - discount_amount)
                    company_amount = min(net, company_amount)
                    customer_amount = net - company_amount
            else:
                company_amount = max(0.0, base_company - discount_amount)
                company_amount = min(net, company_amount)
                customer_amount = net - company_amount

            vals = {
                "discount": discount_pct,
                "ab_contract_discount_source": d["discount_source"],
                "ab_contract_copay_mode": False,
                "ab_contract_copay_percent": effective_copay_pct,
                "ab_contract_gross_amount": gross,
                "ab_contract_discount_amount": discount_amount,
                "ab_contract_net_amount": net,
                "ab_customer_amount": customer_amount,
                "ab_company_amount": company_amount,
            }

            if line.id:
                line.with_context(ab_skip_contract_pricing=True).write(vals)
            else:
                line.update(vals)

        header.check_total_bill_vs_cust_pay()

    @api.onchange("contract_id")
    def _onchange_contract_id(self):
        self._ab_contract_recompute_lines()

    # -------------------------------------------------------------------------
    # Totals
    # -------------------------------------------------------------------------
    @api.depends(
        "contract_id",
        "contract_id.max_bill_value",
        "line_ids.ab_contract_discount_amount",
        "line_ids.ab_contract_net_amount",
        "line_ids.ab_customer_amount",
        "line_ids.ab_company_amount",
        "line_ids.qty",
        "line_ids.sell_price",
    )
    def _compute_contract_totals(self):
        for rec in self:
            if rec.contract_id:
                rec.discount = sum(rec.line_ids.mapped("ab_contract_discount_amount"))
                total_after_discount = sum(rec.line_ids.mapped("ab_contract_net_amount"))
                gross_total = sum(
                    float(l.ab_contract_gross_amount or (float(l.qty or 0.0) * float(l.sell_price or 0.0)))
                    for l in rec.line_ids
                )
                base_cust_pay = sum(rec.line_ids.mapped("ab_customer_amount"))
                base_company_pay = sum(rec.line_ids.mapped("ab_company_amount"))

                cap = float(rec.contract_id.max_bill_value or 0.0)
                if 0.0 < cap < gross_total:
                    overage = gross_total - cap
                    paid_percentage = float(rec.contract_id.paid_percentage or 0.0)
                    paid_amount = float(rec.contract_id.paid_amount or 0.0)
                    discount_rule = rec.contract_id.discount_percentage_rule or "company"

                    if paid_percentage > 0.0:
                        base_customer = cap * (paid_percentage / 100.0)
                    elif paid_amount > 0.0:
                        base_customer = min(paid_amount, cap)
                    else:
                        base_customer = 0.0

                    base_company = cap - base_customer
                    net_cap = cap - rec.discount

                    if discount_rule == "person":
                        cust_pay = max(0.0, base_customer - rec.discount)
                        cust_pay = min(net_cap, cust_pay)
                        company_pay = net_cap - cust_pay
                    elif discount_rule == "all":
                        if cap > 0.0:
                            customer_discount = rec.discount * (base_customer / cap)
                        else:
                            customer_discount = 0.0
                        cust_pay = max(0.0, base_customer - customer_discount)
                        cust_pay = min(net_cap, cust_pay)
                        company_pay = net_cap - cust_pay
                    else:
                        company_pay = max(0.0, base_company - rec.discount)
                        company_pay = min(net_cap, company_pay)
                        cust_pay = net_cap - company_pay

                    cust_pay += overage
                else:
                    cust_pay = base_cust_pay
                    company_pay = base_company_pay

                company_cap = float(rec.contract_id.max_company_to_pay or 0.0)
                if company_cap > 0.0 and company_pay > company_cap:
                    shift = company_pay - company_cap
                    cust_pay += shift
                    company_pay = company_cap

                rec.total_after_discount = total_after_discount
                rec.cust_pay = cust_pay
                rec.company_pay = company_pay
            else:
                gross_total = sum(
                    float(l.qty or 0.0) * float(l.sell_price or 0.0) for l in rec.line_ids
                )
                rec.discount = 0.0
                rec.total_after_discount = gross_total
                rec.cust_pay = 0.0
                rec.company_pay = 0.0

    @api.depends(
        "line_ids",
        "line_ids.qty",
        "line_ids.sell_price",
        "line_ids.ab_contract_gross_amount",
        "line_ids.net_amount",
        "contract_id",
        "cust_pay",
    )
    def compute_totals(self):
        super().compute_totals()
        for header in self:
            if header.contract_id:
                header.total_net_amount = float(header.cust_pay or 0.0)

    # -------------------------------------------------------------------------
    # E-Plus push totals (keep DB header totals consistent when contract is set)
    # -------------------------------------------------------------------------
    def _compute_header_numbers(self, cur=None):
        """
        Override `ab_sales.ab_sales_header._compute_header_numbers` to include
        contract discounts while honoring UoM conversion when a cursor is available.
        """
        total_bill = 0.0
        total_bill_after_disc = 0.0
        total_bill_net = 0.0

        for line in self.line_ids:
            qty = float(line.qty or 0.0)
            price_selected = float(line.sell_price or 0.0)
            scale = 1.0
            if cur and line.product_id:
                _item_factor, _uom_factor, ratio = self._get_line_uom_context(cur, line)
                price_ref = self._price_ref_from_line(line, ratio)
                price_selected = float(price_ref) * float(ratio or 1.0)
                if line.sell_price:
                    scale = price_selected / float(line.sell_price or 1.0)

            gross_line = qty * price_selected
            total_bill += gross_line

            if self.contract_id:
                net_line = float(line.ab_contract_net_amount or gross_line) * scale
                cust_line = float(line.ab_customer_amount or 0.0) * scale
                total_bill_after_disc += net_line
                total_bill_net += cust_line
            else:
                total_bill_after_disc += gross_line
                total_bill_net += gross_line

        total_des_mon = max(0.0, total_bill - total_bill_after_disc)
        total_dis_per = 0.0 if not total_bill else (total_des_mon / total_bill) * 100.0

        return {
            "no_of_items": len(self.line_ids),
            "total_bill": self._to_2dec(total_bill),
            "total_bill_after_disc": self._to_2dec(total_bill_after_disc),
            "total_bill_net": self._to_2dec(total_bill_net),
            "total_dis_per": self._to_2dec(total_dis_per),
            "total_des_mon": self._to_2dec(total_des_mon),
            "total_tax": 0.0,
        }

    def _insert_sales_trans_h(self, cur, totals, emp_code, pc_name, bill_typ):
        if self.contract_id:
            bill_typ = '5'
        sth_id = super()._insert_sales_trans_h(cur, totals, emp_code, pc_name, bill_typ)
        if not self.contract_id:
            return sth_id

        contract = self.contract_id
        contract_serial = getattr(contract, "eplus_serial", False) or contract.id or 0
        contract_customer_id = contract.eplus_cust_id
        try:
            contract_serial = int(contract_serial)
        except (TypeError, ValueError):
            contract_serial = int(contract.id or 0)

        update_sql = f"""
            UPDATE sales_trans_h
               SET fh_contract_id = {PARAM_STR},
                   fh_company_part = {PARAM_STR}
             WHERE sth_id = {PARAM_STR}
        """
        cur.execute(
            update_sql,
            (
                contract_serial,
                self._to_2dec(float(self.company_pay or 0.0)),
                int(sth_id),
            ),
        )

        if contract_customer_id:
            cur.execute(
                f"UPDATE sales_trans_h SET cust_id = {PARAM_STR} WHERE sth_id = {PARAM_STR}",
                (int(contract_customer_id), int(sth_id)),
            )

        return sth_id

    def _insert_sales_deliv_info(self, cur, sth_id, emp_code):
        super()._insert_sales_deliv_info(cur, sth_id, emp_code)
        if not self.contract_id:
            return

        contract_customer_id = self.contract_id.eplus_cust_id
        if contract_customer_id:
            cur.execute(
                f"UPDATE sales_deliv_info SET cust_id = {PARAM_STR} WHERE sth_id = {PARAM_STR}",
                (int(contract_customer_id), int(sth_id)),
            )

    def _insert_sales_trans_d(self, cur, sth_id, emp_code):
        """
        Override `ab_sales` insertion to include contract discounts on item rows when a contract is set.

        We keep the original behavior for non-contract bills.
        """
        self.ensure_one()
        if not self.contract_id:
            return super()._insert_sales_trans_d(cur, sth_id, emp_code)

        insert_d_sql = f"""
            INSERT INTO sales_trans_d (
                std_id,
                sth_id,
                itm_id,
                c_id,
                exp_date,
                qnty,
                itm_sell,
                itm_cost,
                itm_dis_mon,
                itm_dis_per,
                sec_insert_uid,
                itm_unit,
                itm_aver_cost,
                itm_nexist,
                std_itm_origin,
                itm_tax
            )
            VALUES (
                {PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},
                {PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},
                {PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR}
            )
        """

        std_id = 1
        lines_count = 0

        for line in self.line_ids:
            item_factor = self._get_item_catalog_factor(cur, line.product_id.eplus_serial)
            uom_factor = line.uom_id.factor if line.uom_id and line.uom_id.factor else item_factor
            if not uom_factor:
                uom_factor = 1.0
            use_small_unit = float(uom_factor or 0) <= 1.0
            qty_small = float(line.qty or 0) * float(uom_factor)
            qty_big_for_fifo = qty_small / float(item_factor or 1.0)
            if qty_big_for_fifo < 0.0001:
                continue

            original_qty = line.qty
            line.qty = qty_big_for_fifo
            try:
                batches = list(_fifo_batches_for_line(line, store_eplus=self.store_id.eplus_serial))
                if not batches:
                    continue

                line_discount_pct = float(line.discount or 0.0)
                line_discount_amount = 0  # float(line.ab_contract_discount_amount or 0.0)

                def _batch_unit_values(qty_to_take, batch_price, batch_cost):
                    qty_small_take = float(qty_to_take or 0) * float(item_factor or 1.0)
                    if use_small_unit:
                        qty_for_d = qty_small_take
                        itm_unit_val = 3
                        price_for_d = batch_price / float(item_factor or 1.0)
                        cost_for_d = batch_cost / float(item_factor or 1.0)
                        avg_cost_for_d = (line.cost or 0.0) / float(item_factor or 1.0)
                    else:
                        qty_for_d = float(qty_to_take or 0)
                        itm_unit_val = 1
                        price_for_d = batch_price
                        cost_for_d = batch_cost
                        avg_cost_for_d = line.cost or 0.0
                    return qty_for_d, itm_unit_val, price_for_d, cost_for_d, avg_cost_for_d

                batch_gross_total = 0.0
                for _sid, _exp, qty_to_take, batch_price, batch_cost, _nexist in batches:
                    qty_for_d, _unit_val, price_for_d, _cost_for_d, _avg_cost_for_d = _batch_unit_values(
                        qty_to_take, batch_price, batch_cost
                    )
                    batch_gross_total += float(qty_for_d) * float(price_for_d or 0.0)

                for source_id, exp_date_str, qty_to_take, batch_price, batch_cost, itm_nexist in batches:
                    qty_for_d, itm_unit_val, price_for_d, cost_for_d, avg_cost_for_d = _batch_unit_values(
                        qty_to_take, batch_price, batch_cost
                    )
                    if qty_for_d < 0.0001:
                        continue

                    batch_gross = float(qty_for_d) * float(price_for_d or 0.0)
                    allocated_dis_mon = 0.0
                    if batch_gross_total > 0.0 and line_discount_amount:
                        allocated_dis_mon = (batch_gross / batch_gross_total) * line_discount_amount

                    params_d = (
                        std_id,
                        int(sth_id),
                        int(line.product_id.eplus_serial),
                        int(source_id or 0),
                        exp_date_str,
                        round(float(qty_for_d), 4),
                        self._to_2dec(price_for_d),
                        self._to_2dec(cost_for_d),
                        self._to_2dec(allocated_dis_mon),
                        self._to_2dec(line_discount_pct),
                        emp_code,
                        itm_unit_val,
                        self._to_2dec(avg_cost_for_d),
                        itm_nexist,
                        0,
                        0,
                    )
                    cur.execute(insert_d_sql, params_d)
                    std_id += 1
                    lines_count += 1
            finally:
                line.qty = original_qty

        return lines_count

    # -------------------------------------------------------------------------
    # Safety validation
    # -------------------------------------------------------------------------
    def check_total_bill_vs_cust_pay(self):
        for record in self:
            if record.line_ids and (record.total_after_discount or 0.0) < (record.cust_pay or 0.0):
                raise ValidationError(
                    _("The total bill after discount cannot be less than the customer's liability.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.contract_id:
                rec._ab_contract_validate()
            rec._ab_contract_recompute_lines()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "contract_id" in vals:
            for rec in self:
                if rec.contract_id:
                    rec._ab_contract_validate()
                rec._ab_contract_recompute_lines()
        return res
