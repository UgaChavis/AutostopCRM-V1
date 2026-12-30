"""Read-only balance checks keep archived work separate from active orders."""

from tests.services_case import CardServiceCase


class FinanceAuditBalanceTests(CardServiceCase):
    def audit(self, *, amount, method, archived, status="closed", total="1000"):
        from minimal_kanban.models import Card

        card = Card.from_dict(
            {
                "id": "sample",
                "archived": archived,
                "repair_order": {
                    "number": "7",
                    "status": status,
                    "works": [{"name": "Работа", "quantity": "1", "price": total}] if total else [],
                    "payments": [{"amount": amount, "payment_method": method}] if amount else [],
                },
            }
        )
        before = card.to_dict()
        result = self.service._build_finance_audit(
            {"cards": [card], "cash_transactions": [], "cashboxes": [], "settings": {}}
        )
        self.assertEqual(card.to_dict(), before)
        self.assertFalse(any(row["safe_fix_available"] for row in result["issues"]))
        return {row["code"]: row for row in result["issues"]}

    def test_archived_closed_order_base_covered_with_noncash_fee(self):
        for paid, residual in (("1000", "150"), ("1100", "65")):
            with self.subTest(paid=paid):
                item = self.audit(amount=paid, method="cashless", archived=True)["closed_underpaid"]
                self.assertIs(item["card_archived"], True)
                self.assertEqual(item["severity"], "error")
                self.assertEqual(item["data"]["due_total"], residual)
                self.assertEqual(item["data"]["base_total"], "1000")
                self.assertEqual(item["data"]["base_remaining"], "0")
                self.assertIn("безнал", item["message"])

    def test_active_order_retains_base_and_noncash_components(self):
        item = self.audit(amount="800", method="cashless", archived=False)["closed_underpaid"]
        self.assertIs(item["card_archived"], False)
        self.assertEqual(item["data"]["base_remaining"], "200")
        self.assertEqual(item["data"]["taxes_and_fees"], "120")
        self.assertEqual(item["data"]["due_total"], "320")
        self.assertEqual(item["data"]["paid_total"], "800")
        self.assertEqual(item["data"]["grand_total"], "1120")
        self.assertIn("недоплату", item["message"])

    def test_closed_balance_without_payment_and_settled_cash(self):
        item = self.audit(amount="", method="cash", archived=True)["closed_underpaid"]
        self.assertEqual(item["data"]["base_remaining"], "1000")
        self.assertEqual(item["data"]["taxes_and_fees"], "0")
        settled = self.audit(amount="1000", method="cash", archived=False)
        self.assertNotIn("closed_underpaid", settled)

    def test_zero_total_keeps_status_severity_and_card_scope(self):
        for status, code, severity, archived in (
            ("closed", "paid_zero_total", "warning", True),
            ("open", "open_with_payments", "info", False),
        ):
            with self.subTest(status=status):
                issues = self.audit(
                    amount="100", method="cash", archived=archived, status=status, total=""
                )
                self.assertIs(issues[code]["card_archived"], archived)
                self.assertEqual(issues[code]["severity"], severity)
                self.assertNotEqual("paid_zero_total" in issues, "open_with_payments" in issues)
