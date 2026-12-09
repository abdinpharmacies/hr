import logging
from contextlib import contextmanager
import re
from datetime import datetime, time
from decimal import Decimal, ROUND_HALF_EVEN

import json

from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import config

PARAM_STR = '?'

# An RPC context cannot reproduce this process-local capability.
_SUBMISSION_WORKFLOW = object()
_SUBMISSION_LOCK_NAMESPACE = 19419019

_logger = logging.getLogger(__name__)


class AbdinSalesHeader(models.Model):
    _name = 'ab_sales_header'
    _description = 'ab_sales_header'
    _rec_name = 'id'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    repl_db = int(config.get('repl_db', 0)) or False

    store_id = fields.Many2one(
        'ab_store', required=True,
        domain=lambda self: self._get_allowed_store_domain(),
        default=lambda self: self._default_sales_store_id(),
    )
    store_code = fields.Char(related='store_id.code', string='Store Code')
    company_id = fields.Many2one(
        'res.company', string='Company',
        index=True, default=lambda self: self.env.company
    )
    customer_id = fields.Many2one('ab_customer')
    invoice_address = fields.Char()
    customer_address = fields.Char(related='customer_id.address', string="Address")
    customer_mobile = fields.Char(related='customer_id.mobile_phone', string="Mobile")
    customer_phone = fields.Char(related='customer_id.work_phone', string="Phone")
    customer_code = fields.Char(related='customer_id.code', string="Code")

    is_delivery = fields.Boolean()
    employee_delivery_id = fields.Many2one('ab_hr_employee')
    number_of_products = fields.Integer(compute='compute_totals', compute_sudo=True, )
    total_price = fields.Float(compute='compute_totals', compute_sudo=True, )
    total_net_amount = fields.Float(compute='compute_totals', compute_sudo=True, )
    description = fields.Text()
    status = fields.Selection(
        selection=[('prepending', 'PrePending'),
                   ('unknown', 'Unknown'),
                   ('rejected', 'Rejected'),
                   ('pending', 'Pending'),
                   ('saved', 'Saved')],
        default='prepending'
    )
    is_closed = fields.Boolean()

    line_ids = fields.One2many(
        comodel_name='ab_sales_line',
        inverse_name='header_id',
        string='Details',
    )

    invoice_address_datalist = fields.Char(compute='_compute_invoice_address_datalist', compute_sudo=True, )
    eplus_serial = fields.Integer(readonly=True, copy=False, string="External Reference")
    push_state = fields.Selection(
        [('none', 'None'), ('success', 'Success'), ('error', 'Error')],
        default='none', readonly=True, copy=False
    )
    push_message = fields.Text(readonly=True, copy=False)
    submission_phase = fields.Selection(
        [('idle', 'Idle'), ('preparing', 'Preparing'), ('pushing', 'Pushing')],
        default='idle', required=True, readonly=True, copy=False,
        string="Submission Phase",
    )

    new_customer_name = fields.Char()
    new_customer_phone = fields.Char()
    new_customer_address = fields.Char()
    bill_customer_name = fields.Char()
    bill_customer_phone = fields.Char(index=True)
    bill_customer_address = fields.Char()
    customer_insurance_name = fields.Char()
    customer_insurance_number = fields.Char()
    pos_client_token = fields.Char(index=True, copy=False)
    employee_id = fields.Many2one(
        "ab_hr_employee",
        string="Actual Salesperson",
        domain=lambda self: [
            "|",
            ("user_id", "=", self.env.user.id),
            "&",
            ("user_id", "!=", False),
            ("costcenter_id.eplus_serial", "!=", False),
        ],
        default=lambda self: self._default_employee_id(),
    )

    notice_header_ids = fields.Many2many(
        'ab_sales_return_header',
        compute='_compute_notice_header_ids',
        string="Returns",
        readonly=True,
    )
    active = fields.Boolean(default=True)

    @api.model
    def _get_allowed_store_ids(self):
        replica_db = self.env["ab_replica_db"].sudo().get_current_from_config()
        if not replica_db:
            return []
        # Return the configured restriction, not just its eligible members.
        # Filtering here would turn a nonempty list of disabled stores into
        # an empty (unrestricted) list for callers.
        return replica_db.allowed_sales_store_ids.ids

    @api.model
    def _get_default_store_id(self):
        replica_db = self.env["ab_replica_db"].sudo().get_current_from_config()
        if not replica_db:
            return False
        store = replica_db.default_sales_store_id
        return store.id if store and store.allow_sale else False

    @api.model
    def _get_allowed_store_domain(self):
        domain = [("allow_sale", "=", True)]
        store_ids = self._get_allowed_store_ids()
        if store_ids:
            domain.append(("id", "in", store_ids))
        return domain

    @api.model
    def _default_sales_store_id(self):
        default_store_id = self._get_default_store_id()
        return default_store_id

    @api.constrains("store_id")
    def _check_store_allowed(self):
        store_ids = self._get_allowed_store_ids()
        for rec in self:
            if rec.store_id and (
                not rec.store_id.active or not rec.store_id.allow_sale
                or (store_ids and rec.store_id.id not in store_ids)
            ):
                raise UserError(_("Store %s is not allowed for sales.") % (rec.store_id.display_name,))

    _uniq_pos_client_token = models.Constraint(
        "UNIQUE(pos_client_token)",
        _("POS submit token must be unique."),
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_return_origin(self):
        if self.env['ab_sales_return_header'].sudo().search_count(
            fields.Domain('origin_header_id', 'in', self.ids), limit=1,
        ):
            raise UserError(_('A sale referenced by a return cannot be deleted.'))

    def _compute_notice_header_ids(self):
        ReturnHeader = self.env['ab_sales_return_header']
        for rec in self:
            if not rec.id or not ReturnHeader.has_access('read'):
                rec.notice_header_ids = ReturnHeader.browse()
                continue
            rec.notice_header_ids = ReturnHeader.search(
                [('origin_header_id', '=', rec.id), ('store_id', '=', rec.store_id.id)],
                order='id desc',
            )

    @api.model
    def _sanitize_id_domain(self, domain):
        if not domain:
            return domain

        sanitized = []
        for token in domain:
            if token in ("|", "&", "!"):
                sanitized.append(token)
                continue

            if isinstance(token, (list, tuple)) and len(token) >= 3:
                field_name, op, value = token[0], token[1], token[2]
                if field_name == "id":
                    if op in ("in", "not in"):
                        if isinstance(value, (list, tuple, set)):
                            values = value
                        else:
                            values = [value]
                        ids = []
                        for v in values:
                            try:
                                ids.append(int(v))
                            except Exception:
                                continue
                        if ids:
                            sanitized.append((field_name, op, ids))
                        else:
                            sanitized.append(("id", "!=", 0) if op == "not in" else ("id", "=", 0))
                        continue
                    if op == "=":
                        try:
                            sanitized.append((field_name, op, int(value)))
                        except Exception:
                            sanitized.append(("id", "=", 0))
                        continue
                    if op == "!=":
                        try:
                            sanitized.append((field_name, op, int(value)))
                        except Exception:
                            sanitized.append(("id", "!=", 0))
                        continue

                sanitized.append(token)
                continue

            sanitized.append(token)
        return sanitized

    @api.model
    def _search(
            self,
            domain,
            offset=0,
            limit=None,
            order=None,
            *,
            active_test=True,
            bypass_access=False,
    ):
        # Guard against virtual/invalid ids (e.g. "1v") injected by the client.
        domain = self._sanitize_id_domain(domain)
        return super()._search(
            domain,
            offset=offset,
            limit=limit,
            order=order,
            active_test=active_test,
            bypass_access=bypass_access,
        )

    def action_open_add_products(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "ab_sales.add_products",
            "name": _("Add Products"),
            "target": "new",
            "context": dict(
                self.env.context,
                active_id=self.id,
                active_ids=[self.id],
                dialog_size="large",
                pos_store_id=self.store_id.id if self.store_id else False,
                pos_store_name=self.store_id.display_name if self.store_id else "",
            ),
        }

    @api.model
    def get_sales_dashboard_payload(self):
        today = fields.Date.context_today(self)
        today_start = fields.Datetime.to_string(datetime.combine(today, time.min))

        Header = self.env["ab_sales_header"]

        pending_bills = Header.search_count([("status", "=", "pending")])
        saved_bills_today = Header.search_count([
            ("status", "=", "saved"),
            ("write_date", ">=", today_start),
        ])

        return {
            "updated_at": fields.Datetime.to_string(fields.Datetime.now()),
            "quick_actions": [
                {
                    "key": "pos",
                    "title": _("POS"),
                    "icon": "fa-shopping-cart",
                    "tone": "primary",
                    "action": "ab_sales.ab_sales_pos_action",
                },
                {
                    "key": "bill_wizard",
                    "title": _("Bill Wizard"),
                    "icon": "fa-magic",
                    "tone": "teal",
                    "action": "ab_sales.ab_sales_bill_wizard_action",
                },
                {
                    "key": "sales_details",
                    "title": _("Sales Details"),
                    "icon": "fa-list",
                    "tone": "slate",
                    "action": "ab_sales.ab_sales_line_action",
                },
            ],
            "metrics": [
                {
                    "key": "pending_bills",
                    "label": _("Pending Bills"),
                    "value": pending_bills,
                    "icon": "fa-clock-o",
                    "tone": "warning",
                    "action": {
                        "type": "ir.actions.act_window",
                        "name": _("Pending Bills"),
                        "res_model": "ab_sales_header",
                        "view_mode": "list,form",
                        "views": [[False, "list"], [False, "form"]],
                        "domain": [["status", "=", "pending"]],
                    },
                },
                {
                    "key": "saved_bills_today",
                    "label": _("Saved Bills Today"),
                    "value": saved_bills_today,
                    "icon": "fa-check-circle",
                    "tone": "success",
                    "action": {
                        "type": "ir.actions.act_window",
                        "name": _("Saved Bills Today"),
                        "res_model": "ab_sales_header",
                        "view_mode": "list,form",
                        "views": [[False, "list"], [False, "form"]],
                        "domain": [
                            ["status", "=", "saved"],
                            ["write_date", ">=", today_start],
                        ],
                    },
                },
            ],
        }

    def action_open_form_dialog(self):
        self.ensure_one()
        view_id = self.env.ref("ab_sales.ab_sales_header_view_form", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "name": _("Sales Header"),
            "res_model": "ab_sales_header",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[view_id.id if view_id else False, "form"]],
            "target": "new",
        }

    # --------------------- New customer validation --------------------- #
    def _validate_new_customer(self):
        rec = self
        flds = [
            rec.new_customer_name,
            rec.new_customer_phone,
            rec.new_customer_address
        ]

        if any(flds):
            if not all(flds):
                raise UserError(_("All 'New Customer' fields must set!"))

            # Name
            if rec.new_customer_name:
                name = rec.new_customer_name.strip()

                # Arabic only + space + - + _
                if not re.fullmatch(r'^[\u0600-\u06FF\s\-_]+$', name):
                    raise ValidationError(
                        _("Name must contain Arabic characters only. Allowed symbols: - _")
                    )

                words = name.split()

                # At least two words
                if len(words) < 2:
                    raise ValidationError(
                        _("Name must contain at least two words.")
                    )

                # Each word at least 2 chars
                if any(len(w) < 2 for w in words):
                    raise ValidationError(
                        _("Each word must contain at least 2 characters.")
                    )

            else:
                raise ValidationError(_("Name is required."))

            # Mobile
            if rec.new_customer_phone:
                if not re.fullmatch(r'01[0125]\d{8}', rec.new_customer_phone):
                    raise ValidationError(
                        _("Mobile number must be 11 digits and start with 010, 011, 012, or 015.")
                    )
            else:
                raise ValidationError(_("Mobile phone is required."))

            # Address
            if rec.new_customer_address:
                if len(rec.new_customer_address.strip()) < 2:
                    raise ValidationError(
                        _("Address must be at least 2 characters long.")
                    )
            else:
                raise ValidationError(_("Address is required."))

            return True

        return False

    def _get_bill_customer_snapshot_vals(self):
        self.ensure_one()
        name = (self.bill_customer_name or "").strip()
        phone = (self.bill_customer_phone or "").strip()
        address = (self.bill_customer_address or "").strip()

        has_new = any([
            self.new_customer_name,
            self.new_customer_phone,
            self.new_customer_address,
        ])

        if not (name or phone or address):
            if has_new:
                name = (self.new_customer_name or "").strip()
                phone = (self.new_customer_phone or "").strip()
                address = (self.new_customer_address or "").strip()
            else:
                cust = self.customer_id
                name = (cust.name or "").strip() if cust else ""
                phone = ""
                if cust:
                    phone = (cust.work_phone or "").strip() or (cust.mobile_phone or "").strip() or (
                            cust.delivery_phone or "").strip()
                address = (self.invoice_address or "").strip()
                if not address and cust:
                    address = (cust.address or "").strip()
        else:
            if has_new:
                if not name:
                    name = (self.new_customer_name or "").strip()
                if not phone:
                    phone = (self.new_customer_phone or "").strip()
                if not address:
                    address = (self.new_customer_address or "").strip()
            else:
                cust = self.customer_id
                if not name and cust:
                    name = (cust.name or "").strip()
                if not phone and cust:
                    phone = (cust.work_phone or "").strip() or (cust.mobile_phone or "").strip() or (
                            cust.delivery_phone or "").strip()
                if not address:
                    address = (self.invoice_address or "").strip()
                    if not address and cust:
                        address = (cust.address or "").strip()
        return {
            "bill_customer_name": name,
            "bill_customer_phone": phone,
            "bill_customer_address": address,
        }

    @api.model
    def _to_4dec(self, val):
        value = float(Decimal(val or 0).quantize(Decimal('0.0001'), rounding=ROUND_HALF_EVEN))
        return value

    @api.model
    def _default_employee_id(self):
        Employee = self.env["ab_hr_employee"].sudo()
        employee = Employee.search(
            [
                ("user_id", "=", self.env.user.id),
            ],
            limit=1,
        )
        return employee.id or False

    @api.model
    def _get_employee_delivery_id(self, employee=False):
        employee_delivery_id = None
        Employee = self.env["ab_hr_employee"].sudo()
        if employee:
            if hasattr(employee, "ids"):
                employee = employee.sudo().exists()[:1]
            else:
                try:
                    employee = Employee.browse(int(employee)).exists()
                except Exception:
                    employee = Employee.browse()
        else:
            employee = self.employee_delivery_id.sudo().exists()[:1] if self.employee_delivery_id else Employee.browse()

        if employee and employee.costcenter_id and employee.costcenter_id.eplus_serial:
            employee_delivery_id = employee.costcenter_id.eplus_serial
        return employee_delivery_id

    def _price_ref_from_line(self, line, ratio):
        """Convert a price per selected unit to a price per product default unit."""
        price = float(line.sell_price or 0.0)
        return price / ratio if ratio and ratio > 0.0 else price

    def _compute_header_numbers(self, cur=None):
        """Compute invoice totals in the sold units."""
        total_bill = 0.0
        total_net = 0.0
        for line in self.line_ids:
            line_total = float(line.qty or 0.0) * float(line.sell_price or 0.0)
            total_bill += line_total
            total_net += line_total
        return {
            'no_of_items': len(self.line_ids),
            'total_bill': self._to_4dec(total_bill),
            'total_bill_after_disc': self._to_4dec(total_bill),
            'total_bill_net': self._to_4dec(total_net),
            'total_dis_per': 0,
            'total_des_mon': 0,
            'total_tax': 0.0,
        }

    def _promotion_eligibility_replica(self, program):
        self.ensure_one()
        return self.env['ab_replica_db'].sudo().get_current_from_config()

    def _validate_before_push(self):
        if self.eplus_serial or self.status not in ('prepending', 'rejected') or not self.pos_client_token:
            raise ValidationError(_('Only new POS sales can use the sales stock ledger.'))
        if not self.line_ids or any(not line.active or line.qty <= 0 or line.product_id.is_service
                                    for line in self.line_ids):
            raise ValidationError(_('Sales stock posting requires positive stock item lines.'))

    def _submission_internal(self):
        return self.env.context.get("_ab_sales_submission_workflow") is _SUBMISSION_WORKFLOW

    def _submission_records(self):
        return self.with_context(_ab_sales_submission_workflow=_SUBMISSION_WORKFLOW)

    def _write_submission_state(self, vals):
        return self._submission_records().write(vals)

    def _lock_for_push(self):
        """Lock/reload before checking a state, including ordinary edits."""
        if not self:
            return
        self.check_access("write")
        state_fields = ["status", "pos_client_token", "store_id", "eplus_serial", "submission_phase"]
        self.flush_recordset(state_fields)
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute(
                    "SELECT id FROM ab_sales_header WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT",
                    (tuple(sorted(self.ids)),),
                )
        except Exception as ex:
            raise UserError(_("This bill is being submitted by another process. Please retry in a moment.")) from ex
        self.invalidate_recordset(state_fields)

    @contextmanager
    def _try_submission_lock(self):
        """Hold a session lock across commits without blocking another worker."""
        self.ensure_one()
        self.check_access("write")
        with self.env.registry.cursor() as lock_cr:
            lock_cr.execute(
                "SELECT pg_try_advisory_lock(%s, %s)",
                (_SUBMISSION_LOCK_NAMESPACE, self.id),
            )
            acquired = lock_cr.fetchone()[0]
            try:
                yield acquired
            finally:
                if acquired:
                    lock_cr.execute(
                        "SELECT pg_advisory_unlock(%s, %s)",
                        (_SUBMISSION_LOCK_NAMESPACE, self.id),
                    )

    def _submission_attempt_records(self):
        self.ensure_one()
        return self.with_context(
            _ab_sales_submission_attempt=_SUBMISSION_WORKFLOW,
            _ab_sales_submission_header_id=self.id,
        )

    def _recover_submission_phase(self):
        """Caller owns the advisory and row locks; no external writes here."""
        self.ensure_one()
        if self.submission_phase == 'idle':
            return
        vals = {"submission_phase": "idle"}
        if self.submission_phase == 'pushing' and self.status not in ('pending', 'saved'):
            vals.update({
                "status": "unknown", "push_state": "error",
                "push_message": _("The previous push was interrupted. Use Retry to check its external result."),
            })
        self._write_submission_state(vals)

    def _recover_interrupted_submission(self):
        self.ensure_one()
        if self.submission_phase != 'idle':
            with self._try_submission_lock() as acquired:
                if acquired:
                    self._lock_for_push()
                    self._recover_submission_phase()

    @contextmanager
    def _submission_attempt(self):
        """Serialize retry payload edits, preparation, push, and recovery."""
        self.ensure_one()
        if (self.env.context.get('_ab_sales_submission_attempt') is _SUBMISSION_WORKFLOW
                and self.env.context.get('_ab_sales_submission_header_id') == self.id):
            yield
            return
        with self._try_submission_lock() as acquired:
            if not acquired:
                raise UserError(_("This bill is being submitted by another process. Please retry in a moment."))
            self._lock_for_push()
            self.invalidate_recordset()
            self.mapped("line_ids").invalidate_recordset()
            self._recover_submission_phase()
            yield

    @api.model_create_multi
    def create(self, vals_list):
        if not self._submission_internal():
            for vals in vals_list:
                if vals.get("pos_client_token") and (
                    vals.get("status", "prepending") != "prepending" or vals.get("eplus_serial")
                    or vals.get("submission_phase", "idle") != "idle"
                ):
                    raise UserError(_("POS invoices must start in PrePending status."))
        return super().create(vals_list)

    def copy(self, default=None):
        if any(self.mapped("pos_client_token")):
            raise UserError(_("The invoice identity and submission state cannot be changed manually."))
        return super().copy(default=default)

    def _check_submission_editable(self):
        for rec in self:
            if rec.submission_phase != 'idle':
                raise UserError(_("Submission is in progress. Editing is temporarily disabled."))
            if rec.status == 'unknown':
                raise UserError(_("This invoice is locked until its external submission is resolved. Use Retry."))
            if rec.status in ('pending', 'saved', 'cancelled'):
                raise UserError(_("Submitted invoices cannot be edited."))

    def write(self, vals):
        if not self._submission_internal():
            self._lock_for_push()
            for rec in self:
                if rec.pos_client_token:
                    for name in ("pos_client_token", "store_id", "eplus_serial", "status", "push_state", "push_message", "submission_phase"):
                        if name in vals:
                            current = rec[name].id if name == "store_id" else rec[name]
                            if vals[name] != current:
                                raise UserError(_("The invoice identity and submission state cannot be changed manually."))
                # Ignore harmless no-op writes, including the existing HR audit wrapper.
                if (rec.status in ('unknown', 'pending', 'saved', 'cancelled') or rec.submission_phase != 'idle') and any(
                    (rec[name].id if rec._fields[name].type == 'many2one' else rec[name]) != value
                    for name, value in vals.items()
                    if not (rec.status in ('pending', 'saved') and name.startswith('pos_hr_'))
                ):
                    rec._check_submission_editable()
        return super().write(vals)

    def action_retry(self):
        """Retry an invoice without accepting changed browser data."""
        self.ensure_one()
        with self._submission_attempt():
            result = self.action_submit()
            if result is True and self.status == 'pending':
                self._deliver_sales_stock_now(retry=True)
            return result

    # ----------------- Invoice address datalist ----------------- #
    @api.depends('customer_id')
    def _compute_invoice_address_datalist(self):
        for rec in self:
            invoice_address_list = self.search(
                [('customer_id', '=', rec.customer_id.id)]
            ).mapped('invoice_address')

            invoice_address_list.append(rec.customer_id.address)
            rec.invoice_address_datalist = json.dumps(list(set(invoice_address_list)))

    @api.onchange('customer_id')
    def _onchange_clear_invoice_address(self):
        for rec in self:
            datalist = json.loads(rec.invoice_address_datalist or '[]') if rec.invoice_address_datalist else []
            if len(datalist) == 1:
                rec.invoice_address = datalist[0]
            else:
                rec.invoice_address = ''

    # ---------------------- compute_totals (اللي سألت عليها) ---------------------- #
    @api.depends('line_ids', 'store_id', 'line_ids.product_id', 'line_ids.qty', 'line_ids.sell_price', 'line_ids.net_amount')
    def compute_totals(self):
        for header in self:
            header.total_price = sum(line.qty * line.sell_price for line in header.line_ids)

            total_net_amount = sum(line.net_amount for line in header.line_ids)
            header.total_net_amount = total_net_amount

            header.number_of_products = len(header.line_ids)

    # ---------------------- delete / submit ---------------------- #
    def unlink(self):
        self._lock_for_push()
        for rec in self:
            if rec.pos_client_token or rec.status != 'prepending':
                raise UserError(_("POS invoices cannot be deleted. Their submission identity must be preserved."))
        return super().unlink()

    def action_submit(self):
        """Submit sale."""
        self.ensure_one()
        if not (self.pos_client_token or "").strip():
            raise UserError(_("Submit is only allowed for bills created from POS."))
        return self._post_sales_stock()
