import re
from typing import Any

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools import config

from .common import _BRIDGE


class Service(models.AbstractModel):
    _name = 'ab_crm_whatsapp_service'
    _description = 'CRM WhatsApp Service'

    _TEMPLATE_PLACEHOLDER_REGEX = re.compile(r"\{\{\d+\}\}")

    def _settings(self):
        version = self._config_value('whatsapp_api_version', 'v26.0')
        if version != 'v26.0':
            raise UserError(_('WhatsApp requires the validated Graph API version v26.0.'))
        return {'token': self._config_value('whatsapp_token'),
                'default_phone_number_id': self._config_value('whatsapp_phone_number_id'),
                'waba_id': self._config_value('whatsapp_business_account_id'),
                'api_version': version}

    def _normalize_wa_id(self, value):
        if _BRIDGE.get() and isinstance(value, str) and 1 <= len(value) <= 256 and value.isascii() and all(33 <= ord(char) <= 126 for char in value):
            return value
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
            raise UserError(_('Unsupported WhatsApp identity requires review.'))
        return value

    def _validate_phone_number_id(self, phone_number_id, recipient_wa_id=None):
        normalized = self._normalize_wa_id(phone_number_id)
        if recipient_wa_id and normalized == self._normalize_wa_id(recipient_wa_id):
            raise UserError(_('Phone Number ID is incorrect. Use Meta Phone Number ID (sender object id), not recipient number.'))
        return normalized

    @api.model
    def _config_value(self, key: str, default: str = "") -> str:
        return (config.get(key, default) or "").strip()


    @api.model
    def _require_token(self) -> str:
        token = self._settings()["token"]
        if not token:
            raise UserError(
                _(
                    "Missing whatsapp_token in Odoo config. "
                    "Set it in odoo.conf and restart Odoo."
                )
            )
        return token


    @api.model
    def _graph_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}


    @api.model
    def _extract_graph_error(self, response: requests.Response) -> str:
        try:
            payload = response.json()
        except Exception:
            payload = {"error": {"message": response.text}}
        message = (payload.get("error") or {}).get("message") or "Unknown Meta API error"
        return f"HTTP {response.status_code}: {message}"


    @api.model
    def _get_graph_json(
        self,
        url: str,
        headers: dict[str, str],
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=30,
            )
        except requests.RequestException as exc:
            raise UserError(_("Network error while calling Meta API: %s") % exc) from exc

        if not response.ok:
            raise UserError(self._extract_graph_error(response))
        return response.json()


    @api.model
    def _preview_for_message(self, message_type: str, text_content: str | None) -> str:
        if message_type == "reaction":
            emoji = (text_content or "").strip()
            return f"[reaction] {emoji}" if emoji else "[reaction]"
        if message_type == "deleted":
            return "[deleted]"
        if text_content:
            return text_content[:120]
        return f"[{message_type}]"


    @api.model
    def _template_body_preview(self, components: list[dict[str, Any]] | None) -> str:
        for component in components or []:
            if (component.get("type") or "").upper() != "BODY":
                continue
            text = (component.get("text") or "").strip()
            if text:
                return text
        return ""


    @api.model
    def _template_has_placeholders(self, components: list[dict[str, Any]] | None) -> bool:
        for component in components or []:
            text = component.get("text")
            if isinstance(text, str) and self._TEMPLATE_PLACEHOLDER_REGEX.search(text):
                return True
            example = component.get("example")
            if isinstance(example, dict):
                for value in example.values():
                    if isinstance(value, str) and self._TEMPLATE_PLACEHOLDER_REGEX.search(value):
                        return True
                    if isinstance(value, list):
                        for row in value:
                            if isinstance(row, str) and self._TEMPLATE_PLACEHOLDER_REGEX.search(row):
                                return True
                            if isinstance(row, list):
                                for item in row:
                                    if isinstance(item, str) and self._TEMPLATE_PLACEHOLDER_REGEX.search(item):
                                        return True
        return False


    @api.model
    def _template_placeholder_indexes(self, body_text: str) -> list[int]:
        indexes = {int(item) for item in re.findall(r"\{\{(\d+)\}\}", body_text or "")}
        return sorted(indexes)


    @api.model
    def _template_required_placeholder_indexes(self, template) -> list[int]:
        components = template.components_payload
        if isinstance(components, list):
            for component in components:
                if (component.get("type") or "").upper() != "BODY":
                    continue
                text = component.get("text")
                if isinstance(text, str):
                    indexes = self._template_placeholder_indexes(text)
                    if indexes:
                        return indexes
        return self._template_placeholder_indexes(template.body_preview or "")


    @api.model
    def _touch_contact_message_meta(self, contact, preview: str, at_datetime):
        contact.sudo().write(
            {
                "last_message_at": at_datetime,
                "last_message_preview": preview,
            }
        )


    @api.model
    def _find_or_create_contact(
        self,
        wa_id: str,
        name: str | None = None,
        preferred_phone_number_id: str | None = None,
    ):
        Contact = self.env["ab_crm_whatsapp_profile"].sudo()
        contact = Contact.search([("wa_id", "=", wa_id)], limit=1)

        vals: dict[str, Any] = {}
        clean_name = (name or "").strip()
        clean_phone_number_id = (preferred_phone_number_id or "").strip()

        if clean_name:
            vals["name"] = clean_name
        if clean_phone_number_id:
            vals["preferred_phone_number_id"] = clean_phone_number_id

        if contact:
            if vals:
                contact.write(vals)
            return contact

        return Contact.create(
            {
                "wa_id": wa_id,
                **vals,
            }
        )


    @api.model
    def _create_message(
        self,
        direction: str,
        wa_id: str,
        message_type: str,
        phone_number_id: str | None = None,
        text_content: str | None = None,
        media_id: str | None = None,
        media_mime_type: str | None = None,
        media_filename: str | None = None,
        status: str | None = None,
        meta_message_id: str | None = None,
        reply_to_meta_message_id: str | None = None,
        reaction_target_meta_message_id: str | None = None,
        is_deleted: bool = False,
        edited_from_text: str | None = None,
        edited_at=None,
        raw_payload: dict[str, Any] | list[Any] | None = None,
        contact_name: str | None = None,
    ):
        if not _BRIDGE.get():
            raise AccessError(_("Use the durable gateway for WhatsApp sending."))
        normalized_wa_id = self._normalize_wa_id(wa_id)
        if not normalized_wa_id:
            raise UserError(_("Contact WhatsApp number is missing."))

        normalized_phone_number_id = (phone_number_id or "").strip() or None
        contact = self._find_or_create_contact(
            wa_id=normalized_wa_id,
            name=contact_name,
            preferred_phone_number_id=normalized_phone_number_id,
        )

        message = self.env["ab_crm_whatsapp_history"].sudo().create(
            {
                "direction": direction,
                "contact_id": contact.id,
                "phone_number_id": normalized_phone_number_id,
                "message_type": message_type or "text",
                "text_content": text_content,
                "media_id": media_id,
                "media_mime_type": (media_mime_type or "").strip() or None,
                "media_filename": (media_filename or "").strip() or None,
                "status": (status or "").strip().lower() or None,
                "meta_message_id": (meta_message_id or "").strip() or None,
                "reply_to_meta_message_id": (reply_to_meta_message_id or "").strip() or None,
                "reaction_target_meta_message_id": (reaction_target_meta_message_id or "").strip() or None,
                "is_deleted": bool(is_deleted),
                "edited_from_text": edited_from_text,
                "edited_at": edited_at,
                "raw_payload": raw_payload or {},
            }
        )

        preview = self._preview_for_message(message.message_type, message.text_content)
        self._touch_contact_message_meta(contact, preview, message.create_date)
        return message
