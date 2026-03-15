from types import SimpleNamespace
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestAbSalesReturnPromo(TransactionCase):
    def setUp(self):
        super().setUp()
        self.return_header = self.env["ab_sales_return_header"].new({})

    def test_partial_group_return_is_rejected(self):
        payload = {
            "program": SimpleNamespace(display_name="Promo 1+1", name="Promo 1+1"),
            "need": 2,
            "groups": [
                [{"selected": True}, {"selected": False}],
                [{"selected": False}, {"selected": False}],
            ],
        }
        with patch.object(type(self.return_header), "_promo_return_group_payload", return_value=payload):
            with self.assertRaises(UserError):
                self.return_header._promo_return_validate_group_selection()

    def test_return_adjustments_use_promo_net_value(self):
        payload = {
            "program": SimpleNamespace(display_name="Promo 1+1", name="Promo 1+1"),
            "selected_scope_gross": 90.0,
            "selected_scope_net": 50.0,
        }
        with patch.object(type(self.return_header), "_promo_return_group_payload", return_value=payload):
            adjustments = self.return_header._get_return_adjustments(
                cur=None,
                sth_id=1001,
                total_value=120.0,
                net_return=120.0,
            )

        self.assertEqual(adjustments["total_bill_after_disc_delta"], 80.0)
        self.assertEqual(adjustments["total_bill_net_delta"], 80.0)
        self.assertEqual(adjustments["fcs_current_balance_delta"], 80.0)
        self.assertEqual(adjustments["fh_value_delta"], 80.0)
        self.assertEqual(adjustments["sales_return_payment_value"], -80.0)
