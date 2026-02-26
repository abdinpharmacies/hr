from odoo.exceptions import AccessError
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
                "groups_id": [(6, 0, [group_user.id])],
            }
        )
        self.normal_user = Users.create(
            {
                "name": "Normal Telegram User",
                "login": "tg_normal_user@example.com",
                "email": "tg_normal_user@example.com",
                "password": "Pass#12345",
                "groups_id": [(6, 0, [group_user.id])],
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
