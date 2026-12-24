import logging
import re

from psycopg2 import IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import mute_logger


_logger = logging.getLogger(__name__)


class AbEmployeeAccess(models.Model):
    _inherit = "ab_employee_access"

    @api.model
    def _cron_sync_employee_sales_roles(self, default_pin=None):
        """Provision profiles and sync login and single-store access from HR.

        Existing roles, PINs, custom permissions, and sessions are retained.
        Empty and multiple allowed-store lists are administrator configuration.
        """
        if default_pin is not None and (
            not isinstance(default_pin, str) or not re.fullmatch(r"[0-9]{4}", default_pin)
        ):
            raise ValidationError(_("Default POS PIN must be a string containing exactly four digits."))

        profiles_model = self.sudo().with_context(active_test=False)
        employees_model = self.env["ab_hr_employee"].sudo().with_context(active_test=False)
        mappings = self.env["ab_employee_access_sales_job_role_mapping"].sudo().search(
            fields.Domain("job_id.active", "=", True) & fields.Domain("role_id.active", "=", True)
        )
        roles_by_job = {mapping.job_id.id: mapping.role_id for mapping in mappings}
        # Retain the source cron's result keys; sessions are never revoked.
        counts = dict.fromkeys(
            ("created", "assigned", "disabled", "reenabled", "revoked",
             "stores_updated", "skipped", "failures"), 0
        )
        last_id = 0
        while employees := employees_model.search(
            fields.Domain("id", ">", last_id), order="id", limit=500
        ):
            last_id = employees[-1].id
            working_ids = set(employees_model.search(
                fields.Domain("id", "in", employees.ids) & fields.Domain("is_working", "=", True)
            ).ids)
            profiles = profiles_model.search(fields.Domain("employee_id", "in", employees.ids))
            profiles_by_employee = {profile.employee_id.id: profile for profile in profiles}

            for employee in employees:
                delta = dict.fromkeys(counts, 0)
                try:
                    # Database exception parameters can contain PINs.
                    with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                        working = employee.id in working_ids
                        profile = profiles_by_employee.get(employee.id)
                        store = employee.department_id.store_id
                        if profile:
                            values = {}
                            if not working and profile.pos_allow_login:
                                values["pos_allow_login"] = False
                                delta["disabled"] = 1
                            elif (
                                working and employee.active and profile.pos_role_id.active
                                and store and not profile.pos_allow_login
                            ):
                                values["pos_allow_login"] = True
                                delta["reenabled"] = 1
                            if (
                                len(profile.pos_allowed_store_ids) == 1 and store
                                and profile.pos_allowed_store_ids != store
                            ):
                                values["pos_allowed_store_ids"] = [fields.Command.set(store.ids)]
                                delta["stores_updated"] = 1
                            if values:
                                profile.write(values)
                        elif (
                            employee.active and working
                            and (role := roles_by_job.get(employee.job_id.id))
                        ):
                            values = {
                                "employee_id": employee.id,
                                "costcenter_id": employee.costcenter_id.id,
                                "pos_role_id": role.id,
                                "pos_allowed_store_ids": [fields.Command.set(store.ids)],
                                "pos_allow_login": bool(store),
                            }
                            if default_pin is not None:
                                values["pos_pin"] = default_pin
                            profiles_model.create(values)
                            delta["created"] = 1
                            delta["assigned"] = 1
                    if not any(delta.values()):
                        delta["skipped"] = 1
                    for key, value in delta.items():
                        counts[key] += value
                except (UserError, IntegrityError) as error:
                    counts["failures"] += 1
                    _logger.warning(
                        "Employee sales access sync failed for employee %s (%s)",
                        employee.id, type(error).__name__,
                    )
        _logger.info(
            "Employee sales access sync: created=%(created)s assigned=%(assigned)s "
            "disabled=%(disabled)s reenabled=%(reenabled)s revoked=%(revoked)s "
            "stores_updated=%(stores_updated)s skipped=%(skipped)s failures=%(failures)s", counts,
        )
        return counts
