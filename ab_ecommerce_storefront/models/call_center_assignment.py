from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.http import get_session_max_inactivity, root


def _assignment_manager(env):
    return env.su or env.user.has_group("base.group_system") or env.user.has_group(
        "ab_ecommerce_storefront.group_staff_call_center_manager"
    )


def _notify_customer_order(record, employee):
    record.ensure_one()
    record.lock_for_update()
    record.invalidate_recordset(["ab_call_center_notified"])
    if record.sudo().ab_call_center_notified or not record.website_id:
        return
    managers = record.env["res.users"].sudo().search(
        fields.Domain("active", "=", True)
        & fields.Domain("share", "=", False)
        & fields.Domain("company_ids", "in", record.company_id.ids)
        & fields.Domain("all_group_ids", "in", record.env.ref(
            "ab_ecommerce_storefront.group_staff_call_center_manager").ids)
    )
    for recipient in employee | managers:
        document = record.with_user(recipient).with_context(allowed_company_ids=record.company_id.ids)
        if not document.has_access("read"):
            continue
        localized = document.with_context(lang=recipient.lang or "en_US")
        title = localized.env._("New Website Order")
        message = localized.env._("A new customer order is ready for follow-up: %(reference)s",
                                  reference=record.ab_public_reference or record.name)
        document.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            "mail.mail_activity_data_todo", user_id=recipient.id, summary=title, note=message,
        )
        recipient._bus_send("ab_ecommerce_storefront/order_notification", {
            "title": title, "message": message,
            "model": record._name, "res_id": record.id,
            "reference": record.ab_public_reference or record.name,
        })
    record.sudo().ab_call_center_notified = True


class CallCenterWebsite(models.Model):
    _inherit = "website"

    ab_call_center_last_user_id = fields.Many2one(
        "res.users", string="Last Assigned Follow-up Employee", copy=False,
        groups="base.group_system", readonly=True,
    )

    def _ab_call_center_employees(self):
        self.ensure_one()
        return self.env["res.users"].sudo().search(
            fields.Domain("active", "=", True)
            & fields.Domain("share", "=", False)
            & fields.Domain("company_ids", "in", self.company_id.ids)
            & fields.Domain("all_group_ids", "in", self.env.ref(
                "ab_ecommerce_storefront.group_staff_orders").ids)
            & fields.Domain("all_group_ids", "not in", (
                self.env.ref("ab_ecommerce_storefront.group_staff_call_center_manager")
                | self.env.ref("base.group_system")).ids),
            order="id",
        )

    def _ab_call_center_next_employee(self):
        self.ensure_one()
        website = self.sudo()
        employees = website._ab_call_center_logged_in_employees()
        last_id = website.ab_call_center_last_user_id.id or 0
        employee = employees.filtered(lambda user: user.id > last_id)[:1] or employees[:1]
        if employee:
            website.ab_call_center_last_user_id = employee
        return employee.id or False

    def _ab_call_center_logged_in_employees(self):
        self.ensure_one()
        employees = self._ab_call_center_employees()
        cutoff = fields.Datetime.now() - timedelta(seconds=get_session_max_inactivity(self.env))
        devices = self.env["res.device.log"].sudo().search_fetch(
            fields.Domain("user_id", "in", employees.ids)
            & fields.Domain("revoked", "=", False)
            & fields.Domain("last_activity", ">=", cutoff),
            ["user_id", "session_identifier"],
        )
        missing = root.session_store.get_missing_session_identifiers(set(devices.mapped("session_identifier")))
        logged_in_ids = {device.user_id.id for device in devices if device.session_identifier not in missing}
        return employees.filtered(lambda user: user.id in logged_in_ids)


class CallCenterSaleOrder(models.Model):
    _inherit = "sale.order"

    ab_call_center_notified = fields.Boolean(
        string="New Order Notification Sent", copy=False, readonly=True,
        groups="base.group_system",
    )

    def _ab_notify_new_customer_order(self):
        for order in self.filtered(lambda record: record.website_id and record.ab_checkout_submission_id.transaction_id
                                   and not record.ab_prescription_order_ids):
            order._ab_assign_customer_owner()
            _notify_customer_order(order, order.user_id.sudo())

    def _ab_assign_customer_owner(self):
        self.check_access("write")
        for order in self.filtered("website_id"):
            if order.website_id.company_id != order.company_id:
                raise ValidationError(self.env._("The order and website must belong to the same company."))
            if order.user_id not in order.website_id._ab_call_center_employees():
                order.user_id = order.website_id._ab_call_center_next_employee()

    def action_confirm(self):
        self.filtered(lambda order: order.website_id and order.ab_checkout_submission_id)._ab_assign_customer_owner()
        result = super().action_confirm()
        self._ab_notify_new_customer_order()
        return result

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for original in vals_list:
            values = dict(original)
            website_id = values.get("website_id", self.env.context.get("default_website_id"))
            if website_id:
                website = self.env["website"].browse(website_id)
                website.check_access("read")
                company_id = values.get("company_id") or self.env.company.id
                if website.company_id.id != company_id:
                    raise ValidationError(self.env._("The order and website must belong to the same company."))
                employees = website._ab_call_center_employees()
                if not self.env.user._is_internal() and self.env.su:
                    values["user_id"] = False
                elif not _assignment_manager(self.env):
                    if self.env.user not in employees:
                        raise AccessError(self.env._("Only follow-up employees or Customer Service and Order Follow-up Managers can create website orders."))
                    values["user_id"] = self.env.uid
                elif values.get("user_id") not in employees.ids:
                    values["user_id"] = website._ab_call_center_next_employee()
            prepared.append(values)
        return super().create(prepared)

    def _compute_user_id(self):
        super()._compute_user_id()
        for order in self.filtered("website_id"):
            if order.user_id and order.user_id not in order.website_id._ab_call_center_employees():
                order.user_id = False

    def write(self, values):
        if {"user_id", "company_id", "website_id"}.intersection(values):
            self.check_access("write")
            for order in self:
                website_id = values.get("website_id", order.website_id.id)
                if not (order.website_id or website_id):
                    continue
                if not _assignment_manager(self.env) and any(
                    name in values and values[name] != order[name].id
                    for name in ("user_id", "company_id", "website_id")
                ):
                    raise AccessError(self.env._("Only Customer Service and Order Follow-up Managers or administrators can reassign website orders."))
                if website_id:
                    website = self.env["website"].browse(website_id)
                    website.check_access("read")
                    if website.company_id.id != values.get("company_id", order.company_id.id):
                        raise ValidationError(self.env._("The order and website must belong to the same company."))
                    if values.get("user_id") and values["user_id"] not in website._ab_call_center_employees().ids:
                        raise ValidationError(self.env._("Select an active follow-up employee in the order company."))
        result = super().write(values)
        if "user_id" in values:
            for order in self.filtered("website_id"):
                prescriptions = order.sudo().ab_prescription_order_ids.filtered(
                    lambda prescription: prescription.ab_call_center_user_id != order.user_id
                )
                if prescriptions:
                    prescriptions.write({"ab_call_center_user_id": order.user_id.id})
        return result

    def action_ab_assign_followup(self):
        if not _assignment_manager(self.env):
            raise AccessError(self.env._("Only Customer Service and Order Follow-up Managers or administrators can reassign website orders."))
        self.check_access("write")
        for order in self:
            if not order.website_id or order.company_id not in self.env.companies:
                raise AccessError(self.env._("Select website orders in your allowed companies."))
            if order.user_id in order.website_id._ab_call_center_employees():
                continue
            employee_id = order.website_id._ab_call_center_next_employee()
            if not employee_id:
                raise ValidationError(self.env._("No active follow-up employee is available in the order company."))
            order.write({"user_id": employee_id})
        return {"type": "ir.actions.client", "tag": "reload"}


class CallCenterOrderLine(models.Model):
    _inherit = "sale.order.line"

    def write(self, values):
        if values.get("order_id"):
            self.env["sale.order"].browse(values["order_id"]).check_access("write")
        return super().write(values)


class CallCenterPrescription(models.Model):
    _inherit = "ab.prescription.order"

    ab_call_center_user_id = fields.Many2one(
        "res.users", string="Responsible Employee", tracking=True, copy=False,
        index=True,
    )
    ab_call_center_notified = fields.Boolean(
        string="New Order Notification Sent", copy=False, readonly=True,
        groups="base.group_system",
    )

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for original in vals_list:
            values = dict(original)
            website_id = values.get("website_id", self.env.context.get("default_website_id"))
            if website_id:
                website = self.env["website"].browse(website_id)
                website.check_access("read")
                if website.company_id.id != (values.get("company_id") or self.env.company.id):
                    raise ValidationError(self.env._("The order and website must belong to the same company."))
                employees = website._ab_call_center_employees()
                if not _assignment_manager(self.env):
                    if self.env.user not in employees:
                        raise AccessError(self.env._("Only follow-up employees or Customer Service and Order Follow-up Managers can create website orders."))
                    values["ab_call_center_user_id"] = self.env.uid
                elif values.get("ab_call_center_user_id") not in employees.ids:
                    values["ab_call_center_user_id"] = website._ab_call_center_next_employee()
            prepared.append(values)
        prescriptions = super().create(prepared)
        for prescription in prescriptions.filtered("website_id"):
            _notify_customer_order(prescription, prescription.ab_call_center_user_id.sudo())
        return prescriptions

    def write(self, values):
        if {"ab_call_center_user_id", "website_id", "company_id", "sale_order_id"}.intersection(values):
            self.check_access("write")
            for prescription in self:
                if not _assignment_manager(self.env) and any(
                    name in values and values[name] != prescription[name].id
                    for name in ("ab_call_center_user_id", "website_id", "company_id")
                ):
                    raise AccessError(self.env._("Only Customer Service and Order Follow-up Managers or administrators can reassign website orders."))
                website = self.env["website"].browse(values.get("website_id", prescription.website_id.id))
                if website:
                    website.check_access("read")
                    if website.company_id.id != values.get("company_id", prescription.company_id.id):
                        raise ValidationError(self.env._("The order and website must belong to the same company."))
                    if values.get("ab_call_center_user_id") and values["ab_call_center_user_id"] not in website._ab_call_center_employees().ids:
                        raise ValidationError(self.env._("Select an active follow-up employee in the order company."))
            if values.get("sale_order_id"):
                order = self.env["sale.order"].browse(values["sale_order_id"])
                order.check_access("write")
                values = dict(values, ab_call_center_user_id=order.user_id.id)
            elif "ab_call_center_user_id" in values:
                linked = self.sale_order_id.filtered(lambda order: order.user_id.id != values["ab_call_center_user_id"])
                if linked:
                    linked.write({"user_id": values["ab_call_center_user_id"]})
        return super().write(values)
