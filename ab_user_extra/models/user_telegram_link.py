import secrets

from odoo import api, fields, models
from odoo.exceptions import AccessDenied, ValidationError

class AbUserTelegramLink(models.Model):
    _name = "ab.user.telegram.link"
    _description = "Telegram User Link"
    _order = "write_date desc, id desc"

    _telegram_user_id_key = models.Constraint(
        "UNIQUE(telegram_user_id)",
        "This Telegram account is already linked.",
    )
    _user_id_key = models.Constraint(
        "UNIQUE(user_id)",
        "This Odoo user is already linked to another Telegram account.",
    )

    telegram_user_id = fields.Char(required=True, index=True, copy=False)
    telegram_chat_id = fields.Char(index=True, copy=False)
    status = fields.Selection(
        [
            ("new", "New"),
            ("awaiting_email", "Awaiting Email"),
            ("awaiting_password", "Awaiting Password"),
            ("linked", "Linked"),
            ("stale", "Stale (Password Changed)"),
        ],
        required=True,
        default="new",
        index=True,
    )
    pending_email = fields.Char(copy=False)

    user_id = fields.Many2one("res.users", ondelete="set null", index=True)
    login_email = fields.Char(index=True, copy=False)
    odoo_password_hash = fields.Char(
        copy=False,
        help="Stored encrypted password hash snapshot from res.users, used to detect password changes.",
    )

    pin = fields.Char(required=True, copy=False, default=lambda self: self._generate_pin())
    pin_generated_at = fields.Datetime(copy=False)
    linked_at = fields.Datetime(copy=False)
    last_verified_at = fields.Datetime(copy=False)
    last_error = fields.Char(copy=False)
    display_name = fields.Char(compute="_compute_display_name", store=True)

    @api.constrains("pin")
    def _check_pin(self):
        for rec in self:
            if not rec.pin or len(rec.pin) != 4 or not rec.pin.isdigit():
                raise ValidationError("PIN must contain exactly 4 digits.")

    @api.depends("telegram_user_id", "user_id", "user_id.name")
    def _compute_display_name(self):
        for rec in self:
            if rec.user_id:
                rec.display_name = f"{rec.user_id.name} ({rec.telegram_user_id})"
            else:
                rec.display_name = rec.telegram_user_id or "-"

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if not vals.get("pin"):
                vals["pin"] = self._generate_pin()
            if not vals.get("pin_generated_at"):
                vals["pin_generated_at"] = now
        return super().create(vals_list)

    @api.model
    def _generate_pin(self):
        return f"{secrets.randbelow(10000):04d}"

    @staticmethod
    def _normalize_text(text):
        cleaned = (text or "").strip().lower().replace("_", " ").replace("-", " ")
        return " ".join(cleaned.split())

    @api.model
    def _default_keyboard_rows(self):
        return [
            ["Get My ID", "My PIN"],
            ["Link Odoo Account", "Help"],
        ]

    @api.model
    def _cancel_keyboard_rows(self):
        return [["Cancel"]]

    @api.model
    def _payload(self, text, note, keyboard_rows=None):
        return {
            "handled": True,
            "text": text,
            "note": note,
            "keyboard_rows": keyboard_rows if keyboard_rows is not None else self._default_keyboard_rows(),
        }

    @api.model
    def _fetch_password_hash(self, user_id):
        self.env.cr.execute("SELECT COALESCE(password, '') FROM res_users WHERE id=%s", (user_id,))
        row = self.env.cr.fetchone()
        return row[0] if row else ""

    @api.model
    def _find_user_by_email_or_login(self, email_or_login):
        login_value = (email_or_login or "").strip()
        if not login_value:
            return self.env["res.users"]

        Users = self.env["res.users"].sudo().with_context(active_test=False)
        domain = fields.Domain.OR(
            [[("login", "=", login_value)], [("email", "=", login_value)]]
        )
        return Users.search(domain, limit=1)

    @api.model
    def _validate_credentials(self, email_or_login, password):
        user = self._find_user_by_email_or_login(email_or_login)
        if not user or not user.active:
            return self.env["res.users"]
        if not password:
            return self.env["res.users"]

        credential = {"type": "password", "login": user.login, "password": password}
        try:
            user.with_user(user).sudo()._check_credentials(credential, {"interactive": False})
        except AccessDenied:
            return self.env["res.users"]
        return user

    @api.model
    def _get_or_create_link(self, telegram_user_id, telegram_chat_id):
        link = self.sudo().search([("telegram_user_id", "=", telegram_user_id)], limit=1)
        if not link:
            return self.sudo().create(
                {
                    "telegram_user_id": telegram_user_id,
                    "telegram_chat_id": telegram_chat_id or False,
                }
            )

        if telegram_chat_id and link.telegram_chat_id != telegram_chat_id:
            link.write({"telegram_chat_id": telegram_chat_id})
        return link

    def _sync_password_state(self):
        self.ensure_one()
        if self.status != "linked" or not self.user_id or not self.odoo_password_hash:
            return

        current_hash = self._fetch_password_hash(self.user_id.id)
        if current_hash and current_hash != self.odoo_password_hash:
            self.write(
                {
                    "status": "stale",
                    "pending_email": False,
                    "last_error": "password_changed",
                }
            )

    def _build_menu_text(self):
        self.ensure_one()
        if self.status == "linked" and self.user_id:
            return (
                "Telegram account is linked.\n"
                f"Odoo user: {self.user_id.login}\n"
                "Use menu options below."
            )
        if self.status == "stale":
            return (
                "Your Odoo password appears to be changed.\n"
                "Please relink your account from menu."
            )
        return "Welcome. Use the menu to link your Odoo account or get your Telegram ID."

    def _start_link_flow(self):
        self.ensure_one()
        self.write(
            {
                "status": "awaiting_email",
                "pending_email": False,
                "last_error": False,
            }
        )
        return self._payload(
            "Send your Odoo email/login.",
            note="awaiting_email",
            keyboard_rows=self._cancel_keyboard_rows(),
        )

    def _handle_pin_request(self):
        self.ensure_one()
        self._sync_password_state()
        if self.status == "linked" and self.user_id:
            self.write({"last_verified_at": fields.Datetime.now()})
            return self._payload(f"Your 4-digit PIN is: {self.pin}", note="pin_sent")

        if self.status == "stale":
            self.write({"status": "awaiting_email", "pending_email": False})
            return self._payload(
                "Your password changed. Send your Odoo email/login to relink.",
                note="awaiting_email",
                keyboard_rows=self._cancel_keyboard_rows(),
            )

        return self._payload(
            "Your account is not linked yet. Select \"Link Odoo Account\" first.",
            note="not_linked",
        )

    def _handle_email_input(self, text):
        self.ensure_one()
        email_or_login = (text or "").strip()
        if not email_or_login:
            return self._payload(
                "Invalid email/login. Please send a valid value.",
                note="awaiting_email",
                keyboard_rows=self._cancel_keyboard_rows(),
            )

        self.write(
            {
                "pending_email": email_or_login,
                "status": "awaiting_password",
                "last_error": False,
            }
        )
        return self._payload(
            "Email/login received. Now send your password.",
            note="awaiting_password",
            keyboard_rows=self._cancel_keyboard_rows(),
        )

    def _handle_password_input(self, text, telegram_chat_id):
        self.ensure_one()
        password = text or ""
        email_or_login = (self.pending_email or "").strip()
        if not email_or_login:
            self.write({"status": "awaiting_email"})
            return self._payload(
                "Email/login is missing. Send your Odoo email/login.",
                note="awaiting_email",
                keyboard_rows=self._cancel_keyboard_rows(),
            )

        user = self._validate_credentials(email_or_login, password)
        if not user:
            self.write(
                {
                    "status": "awaiting_email",
                    "pending_email": False,
                    "last_error": "invalid_credentials",
                }
            )
            return self._payload(
                "Invalid email/login or password. Send your email/login again.",
                note="invalid_credentials",
                keyboard_rows=self._cancel_keyboard_rows(),
            )

        was_linked = bool(self.linked_at)
        password_hash = self._fetch_password_hash(user.id)
        vals = {
            "status": "linked",
            "user_id": user.id,
            "login_email": user.login,
            "odoo_password_hash": password_hash,
            "pending_email": False,
            "last_error": False,
            "last_verified_at": fields.Datetime.now(),
            "telegram_chat_id": telegram_chat_id or self.telegram_chat_id,
        }
        if not self.linked_at:
            vals["linked_at"] = fields.Datetime.now()
        if not self.pin:
            vals["pin"] = self._generate_pin()
            vals["pin_generated_at"] = fields.Datetime.now()

        self.write(vals)
        if was_linked:
            message = f"Relinked successfully. Your PIN is: {self.pin}"
        else:
            message = f"Linked successfully. Your PIN is: {self.pin}"

        return self._payload(message, note="linked_success")

    @api.model
    def bot_process_message(self, telegram_user_id, telegram_chat_id, text):
        telegram_user_id = str(telegram_user_id or "").strip()
        telegram_chat_id = str(telegram_chat_id or "").strip()
        text = (text or "").strip()
        if not telegram_user_id:
            return {"handled": False}

        link = self._get_or_create_link(telegram_user_id, telegram_chat_id)
        link._sync_password_state()
        normalized = self._normalize_text(text)

        if normalized in {"cancel", "/cancel"}:
            link.write(
                {
                    "status": "new",
                    "pending_email": False,
                    "last_error": False,
                }
            )
            return self._payload("Cancelled.", note="flow_cancelled")

        if link.status == "awaiting_email":
            return link._handle_email_input(text)
        if link.status == "awaiting_password":
            return link._handle_password_input(text, telegram_chat_id)

        if normalized in {"start", "/start", "menu", "/menu"}:
            return self._payload(link._build_menu_text(), note="menu_sent")

        if normalized in {"help", "/help"}:
            return self._payload(
                (
                    "Commands:\n"
                    "- Get My ID: show Telegram user ID\n"
                    "- Link Odoo Account: start account linking\n"
                    "- My PIN: show your 4-digit PIN"
                ),
                note="help_sent",
            )

        if normalized in {"id", "/id", "my id", "get my id", "user id", "userid"}:
            return self._payload(f"Your Telegram user ID is: {telegram_user_id}", note="user_id_sent")

        if normalized in {"pin", "/pin", "my pin", "get my pin"}:
            return link._handle_pin_request()

        if normalized in {
            "link odoo account",
            "link account",
            "link",
            "/link",
            "relink",
            "/relink",
        }:
            return link._start_link_flow()

        return self._payload(link._build_menu_text(), note="menu_sent")
