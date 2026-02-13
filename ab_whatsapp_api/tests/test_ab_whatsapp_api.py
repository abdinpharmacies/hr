from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestAbWhatsAppApi(TransactionCase):
    def test_status_progression_is_monotonic(self):
        service = self.env["ab.whatsapp.service"].sudo()
        wa_id = "201555000111"
        meta_message_id = "wamid.TEST_STATUS_MONOTONIC_1"

        message = service._create_message(
            direction="outgoing",
            wa_id=wa_id,
            phone_number_id="965292690006920",
            message_type="text",
            text_content="status monotonic",
            status="sent",
            meta_message_id=meta_message_id,
            raw_payload={"test": True},
        )
        self.assertEqual(message.status, "sent")

        service._update_outgoing_message_status(
            meta_message_id=meta_message_id,
            status="read",
            recipient_wa_id=wa_id,
            phone_number_id="965292690006920",
        )
        service._update_outgoing_message_status(
            meta_message_id=meta_message_id,
            status="delivered",
            recipient_wa_id=wa_id,
            phone_number_id="965292690006920",
        )

        message.invalidate_recordset(["status"])
        self.assertEqual(message.status, "read")

    def test_internal_user_can_upsert_contact(self):
        company = self.env.company
        user = self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "AB WhatsApp Internal",
                "login": "ab_whatsapp_internal_user",
                "email": "ab_whatsapp_internal_user@example.com",
                "company_id": company.id,
                "company_ids": [(6, 0, [company.id])],
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )

        service = self.env["ab.whatsapp.service"].with_user(user)
        payload = service.api_upsert_contact(wa_id="201555000222", name="Contact A")

        self.assertEqual(payload["wa_id"], "201555000222")
        self.assertEqual(payload["name"], "Contact A")

