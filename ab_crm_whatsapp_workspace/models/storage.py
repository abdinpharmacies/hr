from odoo import fields, models, _
from odoo.exceptions import UserError


class AbWhatsAppContact(models.Model):
    _name = "ab_crm_whatsapp_profile"
    _description = "CRM WhatsApp Contact"
    _order = "last_message_at desc, id desc"

    name = fields.Char()
    wa_id = fields.Char(required=True, index=True)
    preferred_phone_number_id = fields.Char(index=True)
    last_message_at = fields.Datetime(index=True)
    last_message_preview = fields.Char()

    message_ids = fields.One2many(
        comodel_name="ab_crm_whatsapp_history",
        inverse_name="contact_id",
        string="Messages",
    )

    _uniq_wa_id = models.Constraint(
        "UNIQUE(wa_id)",
        "WhatsApp number must be unique.",
    )



class AbWhatsAppMessage(models.Model):
    _name = "ab_crm_whatsapp_history"
    _description = "CRM WhatsApp Message"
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
        comodel_name="ab_crm_whatsapp_profile",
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
    media_mime_type = fields.Char()
    media_filename = fields.Char()
    status = fields.Char(index=True)
    meta_message_id = fields.Char(index=True)
    reply_to_meta_message_id = fields.Char(index=True)
    reaction_target_meta_message_id = fields.Char(index=True)
    is_deleted = fields.Boolean(default=False, index=True)
    edited_from_text = fields.Text()
    edited_at = fields.Datetime()
    raw_payload = fields.Json(groups="base.group_system")

    def _auto_init(self):
        self.env.cr.execute("SELECT latest_version FROM ir_module_module WHERE name='ab_crm_whatsapp_workspace' AND state IN ('installed', 'to upgrade')")
        version = self.env.cr.fetchone()
        if version and version[0] and version[0].startswith(('19.0.1.', '19.0.2.')):
            self.env.cr.execute("SELECT value FROM ir_config_parameter WHERE key='ab_crm_whatsapp_workspace.isolated_storage'")
            if self.env.cr.fetchone() != ('1',):
                raise UserError(_('Run the CRM WhatsApp isolation migration before upgrading this database.'))
        return super()._auto_init()


class AbWhatsAppTemplate(models.Model):
    _name = "ab_crm_whatsapp_template"
    _description = "CRM WhatsApp Template"
    _order = "name asc, language asc, id desc"

    name = fields.Char(required=True, index=True)
    template_uid = fields.Char(required=True, index=True)
    language = fields.Char(required=True, index=True)
    status = fields.Char(index=True)
    category = fields.Char(index=True)
    quality_score = fields.Char()
    body_preview = fields.Text()
    has_placeholders = fields.Boolean(default=False, index=True)
    components_payload = fields.Json()
    raw_payload = fields.Json()
    last_synced_at = fields.Datetime(index=True)

    _uniq_template_uid = models.Constraint(
        "UNIQUE(template_uid)",
        "Template id must be unique.",
    )
