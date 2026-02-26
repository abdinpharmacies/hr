from odoo import api, fields, models


class AbTelegramChatMessage(models.Model):
    _name = "ab.telegram.chat.message"
    _description = "Telegram Chat Message"
    _order = "message_datetime desc, id desc"

    direction = fields.Selection(
        [("in", "User Message"), ("out", "Bot Response")],
        required=True,
        index=True,
    )
    echo_status = fields.Selection(
        [("received", "Received"), ("echoed", "Echoed"), ("skipped", "Skipped"), ("failed", "Failed")],
        required=True,
        default="received",
        index=True,
    )
    processing_note = fields.Char()
    error_message = fields.Text()

    telegram_update_id = fields.Char(index=True)
    telegram_message_id = fields.Char(index=True)
    telegram_chat_id = fields.Char(required=True, index=True)
    telegram_user_id = fields.Char(index=True)

    chat_type = fields.Selection(
        [
            ("private", "Private"),
            ("group", "Group"),
            ("supergroup", "Supergroup"),
            ("channel", "Channel"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="private",
        index=True,
    )
    username = fields.Char()
    first_name = fields.Char()
    last_name = fields.Char()
    full_name = fields.Char(compute="_compute_full_name", store=True)
    phone = fields.Char(help="Available only when Telegram contact is shared in message.")
    language_code = fields.Char()

    content_type = fields.Char(required=True, default="text")
    content_text = fields.Text()
    has_media = fields.Boolean(default=False)
    media_kinds = fields.Char(help="Detected media/update kinds, without storing file binaries.")

    message_datetime = fields.Datetime(required=True, index=True, default=fields.Datetime.now)
    response_to_message_id = fields.Many2one(
        "ab.telegram.chat.message",
        string="Response To",
        ondelete="set null",
        index=True,
    )

    @api.depends("first_name", "last_name", "username", "telegram_user_id")
    def _compute_full_name(self):
        for rec in self:
            name = " ".join(part for part in (rec.first_name, rec.last_name) if part)
            if not name and rec.username:
                name = f"@{rec.username}"
            if not name:
                name = rec.telegram_user_id or "-"
            rec.full_name = name

