from odoo import fields, models


class AbWhatsAppMessage(models.Model):
    _name = "ab.whatsapp.message"
    _description = "AB WhatsApp Message"
    _order = "id desc"

    direction = fields.Selection(
        selection=[
            ("incoming", "Incoming"),
            ("outgoing", "Outgoing"),
        ],
        required=True,
        index=True,
    )
    contact_id = fields.Many2one(
        comodel_name="ab.whatsapp.contact",
        required=True,
        ondelete="cascade",
        index=True,
    )
    wa_id = fields.Char(
        related="contact_id.wa_id",
        store=True,
        index=True,
        readonly=True,
    )
    phone_number_id = fields.Char(index=True)
    message_type = fields.Char(required=True, default="text", index=True)
    text_content = fields.Text()
    media_id = fields.Char()
    status = fields.Char(index=True)
    meta_message_id = fields.Char(index=True)
    raw_payload = fields.Json()

