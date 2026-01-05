import logging
import re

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

            if not rec.customer_id:
                raise ValidationError(_("Please select a customer before selecting a contract."))

            if not contract.active:
                raise ValidationError(_("The selected contract is not active."))

    @api.constrains("contract_id", "customer_id")
    def _check_ab_contract_allowed(self):
        self._ab_contract_validate()

    # -------------------------------------------------------------------------
    # Copay mode mapping
    # -------------------------------------------------------------------------
    @api.model
    def _ab_contract_get_copay_mode(self, contract):
        """
        Copay mode mapping:

        Primary source: `ab_contract.copay_calc_mode` (new field, explicit).

        Backward-compatibility: if `copay_calc_mode` is empty, we reuse
        `ab_contract.discount_percentage_rule` because existing code treated rule '1'
        as "use total BEFORE discount" for copay.

        - '1' => copay BEFORE discount
        - otherwise => copay AFTER discount
        """
        if not contract:
            return "after_discount"
        if getattr(contract, "copay_calc_mode", False):
            return contract.copay_calc_mode
        return "before_discount" if contract.discount_percentage_rule == "1" else "after_discount"

    def _ab_contract_normalize_number_text(self, text):
        if not text:
            return ""
        digit_map = {
            ord("\u0660"): "0",
            ord("\u0661"): "1",
            ord("\u0662"): "2",
            ord("\u0663"): "3",
            ord("\u0664"): "4",
            ord("\u0665"): "5",
            ord("\u0666"): "6",
            ord("\u0667"): "7",
            ord("\u0668"): "8",
            ord("\u0669"): "9",
            ord("\u06F0"): "0",
            ord("\u06F1"): "1",
            ord("\u06F2"): "2",
            ord("\u06F3"): "3",
            ord("\u06F4"): "4",
            ord("\u06F5"): "5",
            ord("\u06F6"): "6",
            ord("\u06F7"): "7",
            ord("\u06F8"): "8",
            ord("\u06F9"): "9",
            ord("\u066B"): ".",
            ord("\u066C"): ",",
            ord("\u066A"): "%",
        }
        return text.translate(digit_map)

    def _ab_contract_extract_pct_from_name(self, name):
        if not name:
            return None
        cleaned = self._ab_contract_normalize_number_text(name.strip())
        match = re.search(r"\((\d+(?:[.,]\d+)?)\s*%?\)\s*$", cleaned)
        if not match:
            match = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*$", cleaned)
        if not match:
            match = re.search(r"(\d+(?:[.,]\d+)?)\s*$", cleaned)
        if not match:
            numbers = re.findall(r"\d+(?:[.,]\d+)?", cleaned)
            if numbers:
                match = re.match(r"^(?P<num>.+)$", numbers[-1])
        if not match:
            return None
        try:
            num = match.group(1).replace(",", ".")
            return float(num)
        except (TypeError, ValueError):
            return None

    def _ab_contract_get_company_base_name(self, contract):
        name = (contract.name or "").strip()
        if not name:
            return ""
        match = re.match(r"^(.*?)\s*\([^)]*\)\s*$", name)
        return (match.group(1).strip() if match else name)

    def _ab_contract_extract_pct_from_code(self, code):
        if not code:
            return None
        cleaned = self._ab_contract_normalize_number_text(code.strip())
        match = re.search(r"(\d+(?:[.,]\d+)?)\s*$", cleaned)
        if not match:
            numbers = re.findall(r"\d+(?:[.,]\d+)?", cleaned)
            if numbers:
                match = re.match(r"^(?P<num>.+)$", numbers[-1])
        if not match:
            return None
        try:
            num = match.group(1).replace(",", ".")
            return float(num)
        except (TypeError, ValueError):
            return None

    def _ab_contract_get_eplus_customer_id(self, cur):
        """
        Resolve the contract customer directly from E-Plus when Odoo mapping is missing.
        Returns an integer cust_id or None.
        """
        self.ensure_one()
        contract = self.contract_id
        cc_id = int(contract.eplus_serial or contract.id or 0) if contract else 0
        if not contract or not cc_id:
            return None

        cur.execute(
            f"SELECT cc_cust_id, cc_pay_perc FROM Customer_Contracts WHERE cc_id = {PARAM_STR}",
            (cc_id,),
        )
        row = cur.fetchone()
        if not row or not row[0]:
            return None

        parent_id = int(row[0])
        target_pct = 0.0
        if len(row) > 1 and row[1] is not None:
            try:
                target_pct = float(row[1])
            except (TypeError, ValueError):
                target_pct = 0.0
        cur.execute(
            f"""
                SELECT cust_id, cust_name_ar, cust_code
                FROM Customer
                WHERE cust_parent = {PARAM_STR}
                  AND cust_contract_id = {PARAM_STR}
            """,
            (parent_id, cc_id),
        )
        rows = cur.fetchall() or []

        for cust_id, cust_name, cust_code in rows:
            pct = self._ab_contract_extract_pct_from_code(cust_code)
            if pct is None:
                pct = self._ab_contract_extract_pct_from_name(cust_name)
            if pct is None:
                continue
            if abs(pct - target_pct) <= 0.0001:
                return int(cust_id)

        if rows:
            return int(rows[0][0])

        return None

    def _ab_contract_get_customer_eplus_id(self, cur):
        eplus_id = self._ab_contract_get_eplus_customer_id(cur)
        if eplus_id:
            return int(eplus_id)
        return None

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
        mode = header._ab_contract_get_copay_mode(contract)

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

        # 2) Determine effective copay percent.
        if paid_percentage > 0.0:
            effective_copay_pct = max(0.0, min(100.0, paid_percentage))
        elif paid_amount > 0.0:
            # Convert "fixed copay amount" into an effective percentage based on the current header lines.
            basis_total = 0.0
            for d in line_data:
                gross = d["gross"]
                discount_pct = d["discount_pct"]
                if mode == "after_discount":
                    basis_total += gross * (1.0 - (discount_pct / 100.0))
                else:
                    basis_total += gross
            effective_copay_pct = 0.0 if basis_total <= 0.0 else min(100.0, max(0.0, (paid_amount / basis_total) * 100.0))
        else:
            effective_copay_pct = 0.0

        # 3) Apply per-line pricing.
        for d in line_data:
            line = d["line"]
            gross = d["gross"]
            discount_pct = d["discount_pct"]

            # Discount always applied on gross
            discount_amount = gross * (discount_pct / 100.0)
            net = gross - discount_amount

            if mode == "before_discount":
                # Copay computed on gross, discount still on gross (matches provided examples)
                customer_amount = gross * (effective_copay_pct / 100.0)
            else:
                # Copay computed after discount
                customer_amount = net * (effective_copay_pct / 100.0)

            customer_amount = max(0.0, min(net, customer_amount))
            company_amount = net - customer_amount

            vals = {
                "discount": discount_pct,
                "ab_contract_discount_source": d["discount_source"],
                "ab_contract_copay_mode": mode,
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
                base_cust_pay = sum(rec.line_ids.mapped("ab_customer_amount"))
                base_company_pay = sum(rec.line_ids.mapped("ab_company_amount"))

                cap = float(rec.contract_id.max_bill_value or 0.0)
                if cap > 0.0 and total_after_discount > cap:
                    overage = total_after_discount - cap
                    # Customer pays their base copay + any amount above the cap
                    cust_pay = base_cust_pay + overage
                    # Company pays up to the cap minus the base customer copay share
                    company_pay = max(0.0, cap - base_cust_pay)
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
        "cust_pay",
    )
    def compute_totals(self):
        """
        Keep existing totals, but:
        - `total_price` = gross sum (before contract discounts)
        - `total_net_amount` = customer share when contract is set
        """
        for header in self:
            gross_total = 0.0
            for line in header.line_ids:
                gross_total += float(line.ab_contract_gross_amount or (float(line.qty or 0.0) * float(line.sell_price or 0.0)))

            header.total_price = gross_total
            if header.contract_id:
                header.total_net_amount = float(header.cust_pay or 0.0)
            else:
                header.total_net_amount = sum(header.line_ids.mapped("net_amount"))
            header.number_of_products = len(header.line_ids)

    # -------------------------------------------------------------------------
    # E-Plus push totals (keep DB header totals consistent when contract is set)
    # -------------------------------------------------------------------------
    def _compute_header_numbers(self):
        """
        Override `ab_sales.ab_sales_header._compute_header_numbers` to include contract discounts.

        This affects the values sent to E-Plus header columns:
        - total_bill: gross
        - total_bill_after_disc: after contract discount
        - total_bill_net: customer share when contract is set (current module has no taxes)
        - total_dis_per / total_des_mon: derived from gross vs after-discount totals
        """
        total_bill = sum(float(line.qty or 0.0) * float(line.sell_price or 0.0) for line in self.line_ids)

        if self.contract_id:
            total_bill_after_disc = sum(float(line.ab_contract_net_amount or 0.0) for line in self.line_ids)
            total_des_mon = float(total_bill - total_bill_after_disc)
            total_dis_per = 0.0 if not total_bill else (total_des_mon / total_bill) * 100.0
            total_bill_net = float(self.cust_pay or 0.0)
        else:
            total_bill_after_disc = total_bill
            total_des_mon = 0.0
            total_dis_per = 0.0
            total_bill_net = sum(float(line.net_amount or 0.0) for line in self.line_ids)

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
        sth_id = super()._insert_sales_trans_h(cur, totals, emp_code, pc_name, '5')
        if not self.contract_id:
            return sth_id

        contract = self.contract_id
        contract_serial = getattr(contract, "eplus_serial", False) or contract.id or 0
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

        contract_customer_id = self._ab_contract_get_customer_eplus_id(cur)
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

        contract_customer_id = self._ab_contract_get_customer_eplus_id(cur)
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
            batches = list(_fifo_batches_for_line(line, store_eplus=self.store_id.eplus_serial))
            if not batches:
                continue

            line_discount_pct = float(line.discount or 0.0)
            line_discount_amount = float(line.ab_contract_discount_amount or 0.0)

            batch_gross_total = sum(float(qty) * float(price or 0.0) for (_, _, qty, price, _, _) in batches) or 0.0

            for source_id, exp_date_str, qty_to_take, batch_price, batch_cost, itm_nexist in batches:
                batch_gross = float(qty_to_take) * float(batch_price or 0.0)
                allocated_dis_mon = 0.0
                if batch_gross_total > 0.0 and line_discount_amount:
                    allocated_dis_mon = (batch_gross / batch_gross_total) * line_discount_amount

                params_d = (
                    std_id,
                    int(sth_id),
                    int(line.product_id.eplus_serial),
                    int(source_id or 0),
                    exp_date_str,
                    float(qty_to_take),
                    self._to_2dec(batch_price),
                    self._to_2dec(batch_cost),
                    self._to_2dec(allocated_dis_mon),
                    self._to_2dec(line_discount_pct),
                    emp_code,
                    1,
                    self._to_2dec(line.cost or 0),
                    itm_nexist,
                    0,
                    0,
                )
                cur.execute(insert_d_sql, params_d)
                std_id += 1
                lines_count += 1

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
        if {"contract_id", "customer_id"}.intersection(vals.keys()):
            for rec in self:
                if rec.contract_id:
                    rec._ab_contract_validate()
                rec._ab_contract_recompute_lines()
        return res
