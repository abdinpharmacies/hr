from odoo import _, fields, models, api


class AbVisitReport(models.Model):
    _name = "ab_visit_report_report"
    _description = "Visit Report"
    _order = "create_date desc"
    _inherit = ["abdin_telegram"]

    user_id = fields.Many2one(
        "res.users",
        string="User",
        default=lambda self: self.env.user,
        readonly=True,
        required=True,
    )

    client_ip = fields.Char(readonly=True)
    region_id = fields.Many2one("ab_hr_region", string="Region", required=True)
    store_id = fields.Many2one("ab_store", string="Store", required=True)

    open_close_on_time = fields.Boolean(
        string="Branch complies with opening/closing times",
        required=True,
    )
    open_close_noncompliance_days = fields.Text(
        string="Days of non-compliance (if any)",
        required=True,
    )
    pharmacists_union_card = fields.Boolean(
        string="Pharmacists with union card on shifts",
        required=True,
    )
    pharmacists_union_card_notes = fields.Text(
        string="If not, mention shifts and actions",
        required=True,
    )
    reserve_drugs_compliance = fields.Selection(
        [('the_branch_complies_to_the_dispensing_rules', 'The branch complies to the dispensing rules'),
         ('there_are_violations_in_dispensing_operation',
          'There are violations in the dispensing operation')],
        string="Reserve drugs compliance review by branch manager",
        required=True,
    )
    sales_vs_last_year = fields.Text(
        string="Sales vs same month last year",
        required=True,
    )
    sales_vs_prev_month = fields.Text(
        string="Sales vs previous month",
        required=True, )

    delivery_orders_growth_last_year = fields.Text(
        string="Delivery orders growth vs same month last year",
        required=True, )

    delivery_orders_growth_prev_month = fields.Text(
        string="Delivery orders growth vs previous month",
        required=True,
    )
    offers_sales_last_year = fields.Text(
        string="Offers sales vs same month last year",
        required=True,
    )
    offers_sales_prev_month = fields.Text(
        string="Offers sales vs previous month",
        required=True,
    )
    avg_invoice_value_last_year = fields.Text(
        string="Average invoice value vs same month last year",
        required=True,
    )
    avg_invoice_value_prev_month = fields.Text(
        string="Average invoice value vs previous month",
        required=True,
    )
    manager_visit_details = fields.Text(
        string="Manager clinic visits (count and details)",
        required=True,
    )
    branch_maintenance_notes = fields.Text(
        string="Branch maintenance notes",
        required=True,
    )
    supplies_and_uniforms_notes = fields.Text(
        string="Monthly supplies and uniforms/boxes availability",
        required=True,
    )
    it_issues_notes = fields.Text(
        string="IT issues/maintenance notes",
        required=True,
    )
    transfer_request_regular = fields.Boolean(
        string="Transfer requests done regularly",
        required=True,
    )
    zero_drugs_3_months = fields.Text(
        string="Drug zero items (3 months sales)",
        required=True,
    )
    zero_cosmetics_3_months = fields.Text(
        string="Cosmetics zero items (3 months sales)",
        required=True,
    )
    monthly_inventory_commitment = fields.Boolean(
        string="Monthly inventory commitment",
        required=True,
    )
    opening_balances_notes = fields.Selection([('no_problem', 'There is no problem in the opening balances'),
                                               ('there_are_problems',
                                                'There are unrealistic opening balances and currently are under review')],
                                              string="Opening balances notes",
                                              required=True, )

    legal_documents_notes = fields.Text(
        string="Legal documents availability",
        required=True,
    )
    returns_without_reason_notes = fields.Selection([('no_problem', 'Returns are in good order'),
                                                     ('there_are_problems',
                                                      'There are some unclear returns, and they are currently under review')],
                                                    string="Returns without clear reason",
                                                    required=True)
    temporary_item_clearance_value = fields.Text(
        string="Temporary item clearance before visit (value if any)",
        required=True,
    )
    high_value_returns_match = fields.Text(
        string="High-value returns (500) match with system",
        required=True,
    )
    customer_data_commitment_percent = fields.Selection(
        [
            ("0", "0%"),
            ("50", "50%"),
            ("70", "70%"),
            ("100", "100%"),
        ],
        string="Customer data coding compliance",
        required=True,
    )
    customer_calls_response = fields.Boolean(string="Customer calls/WhatsApp response",
                                             required=True, )

    branches_response = fields.Boolean(string="Response to company branches",
                                       required=True, )

    transfer_refusals_notes = fields.Text(
        string="Branches refusing transfers (actions)",
        required=True,
    )
    new_codes_count_percent = fields.Text(
        string="New codes count and rate",
        required=True,
    )
    missing_job_ids = fields.Many2many(
        "ab_hr_job",
        string="Missing staff roles",
        required=True,
    )
    attendance_tampering_notes = fields.Text(
        string="Attendance manipulation notes",
        required=True,
    )
    cleanliness_floors_score = fields.Selection(
        [
            ("bad", "Bad"),
            ("good", "Good"),
            ("very_good", "Very Good"),
            ("excellent", "Excellent"),
        ],
        string="Floor cleanliness",
        required=True,
    )
    cleanliness_shelves_score = fields.Selection(
        [
            ("bad", "Bad"),
            ("good", "Good"),
            ("very_good", "Very Good"),
            ("excellent", "Excellent"),
        ],
        string="Shelves/display cleanliness and order",
        required=True,
    )
    stock_order_score = fields.Selection(
        [
            ("bad", "Bad"),
            ("good", "Good"),
            ("very_good", "Very Good"),
            ("excellent", "Excellent"),
        ],
        string="Stock orderliness",
        required=True,
    )
    bathroom_cleanliness_score = fields.Selection(
        [
            ("bad", "Bad"),
            ("good", "Good"),
            ("very_good", "Very Good"),
            ("excellent", "Excellent"),
        ],
        string="Bathroom cleanliness (if any)",
        required=True,
    )
    delivery_service_compliance = fields.Selection([('yes', 'The branch is compliant'),
                                                    ('no',
                                                     'The branch added extra services')],
                                                   required=True)

    column_40 = fields.Text(string="Column 40", required=True)

    active = fields.Boolean(default=True)

    def btn_post_telegram(self):
        field_meta = self.fields_get(["user_id", "region_id", "store_id"])
        fields_str = {key: meta.get("string", key) for key, meta in field_meta.items()}

        title = "Visit Report"
        before = f"""<b>##### {title} #####</b>\n\n"""

        subject = f"""<div>{fields_str['user_id']}: {self.user_id.name}</div>
        <div>{fields_str['region_id']}: {self.region_id.name or ''}</div>
        <div>{fields_str['store_id']}: {self.store_id.name or ''}</div>
        """

        conf_mo = self.env["ir.config_parameter"].sudo()
        base_url = conf_mo.get_param("web.base.url")
        link = f"{base_url}/web#id={self.id}&model={self._name}&view_type=form"
        after = f"\n\nBy {self.env.user.name}\n<a href='{link}'>Goto Link -></a>"

        self.send_by_bot(
            self.get_chat_id("telegram_visit_report_group_chat_id"),
            msg=subject,
            before=before,
            after=after,
            attachment=None,
        )

        title = _("Message is posted successfully on telegram.")
        status = "success"

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "type": status,
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def name_get(self):
        res = []
        for rec in self:
            res.append((rec.id, f"{rec.store_id.name}"))
        return res

    @api.model_create_multi
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        client_ip = ""
        if hasattr(self.env.user, "_client_ip"):
            client_ip = self.env.user._client_ip()
        if client_ip:
            for vals in vals_list:
                vals.setdefault("client_ip", client_ip)
        return super().create(vals_list)
