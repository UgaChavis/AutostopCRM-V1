"""Payment alternatives and tag-only matches in the compact ready list."""

from tests.services_case import CardServiceCase


class ManagerReadyBalanceTests(CardServiceCase):
    def create_ready(self, *, total="", paid="", waiting=False):
        tags = [{"label": "Готов", "color": "green"}]
        if waiting:
            tags.append({"label": "Ждёт оплаты", "color": "yellow"})
        created = self.service.create_card(
            {"title": "Synthetic order", "tags": tags, "deadline": {"hours": 2}}
        )["card"]
        if not total:
            return created
        order = {"works": [{"name": "Synthetic", "quantity": "1", "price": total}]}
        if paid:
            cashbox = self.service.create_cashbox(
                {"name": f"Synthetic {paid}", "actor_name": "ADMIN"}
            )["cashbox"]
            order["payments"] = [
                {
                    "amount": paid,
                    "payment_method": "cash",
                    "actor_name": "ADMIN",
                    "cashbox_id": cashbox["id"],
                }
            ]
        return self.service.update_card(
            {
                "expected_updated_at": self.card_revision(created["id"]),
                "card_id": created["id"],
                "repair_order": order,
                "tags": tags,
            }
        )["card"]

    def test_partial_payment_has_two_alternative_balances_with_unchanged_ordering(self):
        partial = self.create_ready(total="20000", paid="10000", waiting=True)
        other = self.create_ready(total="12000")
        self.create_ready(total="100", paid="100")
        first = self.service.list_ready_unpaid_cards({"limit": 1})
        self.assertEqual(first["meta"]["total"], 2)
        self.assertTrue(first["meta"]["has_more"])
        self.assertEqual(first["cards"][0]["id"], other["id"])
        items = self.service.list_ready_unpaid_cards()["cards"]
        self.assertEqual([row["id"] for row in items], [other["id"], partial["id"]])
        self.assertEqual(items[1]["payment_followup_reason"], "balance_due")
        order = items[1]["repair_order"]
        self.assertEqual(order["paid_total"], "10000")
        self.assertEqual(order["due_total"], order["cash_due"])
        self.assertEqual(order["cash_due"], "10000")
        self.assertEqual(order["noncash_due"], "11764.71")
        self.assertEqual(
            order["noncash_due"], partial["repair_order"]["payment_summary"]["noncash_due"]
        )
        self.assertFalse(order["is_paid"])

    def test_tag_alone_does_not_establish_a_balance(self):
        paid = self.create_ready(total="1000", paid="1000", waiting=True)
        no_order = self.create_ready(waiting=True)
        self.create_ready()
        rows = {item["id"]: item for item in self.service.list_ready_unpaid_cards()["cards"]}
        self.assertEqual(set(rows), {paid["id"], no_order["id"]})
        for row in rows.values():
            self.assertEqual(row["payment_followup_reason"], "wait_payment_tag_only")
        actual = rows[paid["id"]]["repair_order"]
        self.assertTrue(actual["is_paid"])
        self.assertEqual((actual["cash_due"], actual["noncash_due"]), ("0", "0"))
        unknown = rows[no_order["id"]]["repair_order"]
        self.assertFalse(unknown["present"])
        self.assertEqual((unknown["cash_due"], unknown["noncash_due"]), ("", ""))
