import json
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo import fields
from odoo.tests.common import TransactionCase


class TestUserTelegramLink(TransactionCase):
    def setUp(self):
        super().setUp()
        Users = self.env["res.users"].with_context(no_reset_password=True)
        group_user = self.env.ref("base.group_user")

        self.link_user = Users.create(
            {
                "name": "Telegram Link User",
                "login": "tg_link_user@example.com",
                "email": "tg_link_user@example.com",
                "password": "Pass#12345",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )
        self.normal_user = Users.create(
            {
                "name": "Normal Telegram User",
                "login": "tg_normal_user@example.com",
                "email": "tg_normal_user@example.com",
                "password": "Pass#12345",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )

    def test_link_flow_generates_pin_and_stores_hash(self):
        Link = self.env["ab.user.telegram.link"].sudo()
        telegram_user_id = "900001"
        telegram_chat_id = "900001"

        Link.bot_process_message(telegram_user_id, telegram_chat_id, "Link Odoo Account")
        Link.bot_process_message(telegram_user_id, telegram_chat_id, self.link_user.login)
        result = Link.bot_process_message(telegram_user_id, telegram_chat_id, "Pass#12345")

        self.assertEqual(result["note"], "linked_success")
        link = Link.search([("telegram_user_id", "=", telegram_user_id)], limit=1)
        self.assertEqual(link.user_id, self.link_user)
        self.assertEqual(link.status, "linked")
        self.assertTrue(link.pin.isdigit())
        self.assertEqual(len(link.pin), 4)
        self.assertEqual(link.odoo_password_hash, link._fetch_password_hash(self.link_user.id))

    def test_non_system_user_has_no_access(self):
        with self.assertRaises(AccessError):
            self.env["ab.user.telegram.link"].with_user(self.normal_user).search([])

    def test_linked_user_can_query_data_with_ai_flow(self):
        LinkModel = self.env["ab.user.telegram.link"].sudo()
        admin_user = self.env.ref("base.user_admin")
        link = LinkModel.create(
            {
                "telegram_user_id": "900010",
                "telegram_chat_id": "900010",
                "status": "linked",
                "user_id": admin_user.id,
                "login_email": admin_user.login,
                "odoo_password_hash": LinkModel._fetch_password_hash(admin_user.id),
                "linked_at": fields.Datetime.now(),
            }
        )

        plan_json = json.dumps(
            {
                "action": "query",
                "model": "ab.user.telegram.link",
                "domain": [["telegram_user_id", "=", "900010"]],
                "fields": ["telegram_user_id", "status", "pin"],
                "limit": 1,
            }
        )

        with (
            patch.object(
                type(LinkModel),
                "_get_openai_settings",
                return_value={
                    "api_key": "test-key",
                    "base_url": "https://api.openai.com/v1",
                    "models": ["gpt-5.2"],
                },
            ),
            patch.object(
                type(LinkModel),
                "_call_openai_with_fallback",
                side_effect=[
                    (plan_json, "gpt-5.2"),
                    ("Here is your link status from Odoo records.", "gpt-5.2"),
                ],
            ),
        ):
            result = link.bot_process_message("900010", "900010", "show my link in ab.user.telegram.link")

        self.assertEqual(result["note"], "ai_answer_sent")
        self.assertIn("Odoo records", result["text"])

    def test_ai_session_menu_status_and_new_session(self):
        LinkModel = self.env["ab.user.telegram.link"].sudo()
        ChatModel = self.env["ab_telegram_chat_message"].sudo()
        admin_user = self.env.ref("base.user_admin")
        link = LinkModel.create(
            {
                "telegram_user_id": "900020",
                "telegram_chat_id": "900020",
                "status": "linked",
                "user_id": admin_user.id,
                "login_email": admin_user.login,
                "odoo_password_hash": LinkModel._fetch_password_hash(admin_user.id),
                "linked_at": fields.Datetime.now(),
                "ai_context_token_limit": 1000,
            }
        )
        current_session = link._open_ai_session()
        current_session.write({"token_count": 300, "token_limit": 1000})

        menu_result = LinkModel.bot_process_message("900020", "900020", "AI Session")
        self.assertEqual(menu_result["note"], "ai_session_menu_sent")
        self.assertEqual(menu_result["keyboard_rows"], [["Status", "New Session"], ["Back"]])

        status_result = LinkModel.bot_process_message("900020", "900020", "Status")
        self.assertEqual(status_result["note"], "ai_status_sent")
        self.assertIn("300/1000", status_result["text"])
        self.assertIn("Remain: 700", status_result["text"])

        new_session_result = LinkModel.bot_process_message("900020", "900020", "New Session")
        self.assertEqual(new_session_result["note"], "ai_new_session_opened")

        current_session.invalidate_recordset()
        self.assertEqual(current_session.session_status, "closed")
        self.assertEqual(current_session.close_reason, "manual_new_session")

        opened_sessions = ChatModel.search(
            [
                ("telegram_user_id", "=", "900020"),
                ("linked_user_id", "=", admin_user.id),
                ("session_status", "=", "open"),
            ],
            order="id desc",
            limit=1,
        )
        self.assertTrue(opened_sessions)
