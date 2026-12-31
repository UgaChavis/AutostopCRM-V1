from __future__ import annotations

# ruff: noqa: I001
import unittest

if __package__:
    from tests.source_path_support import ensure_repository_root_path
else:
    from source_path_support import ensure_repository_root_path

ensure_repository_root_path()

from tests.services_case import CardServiceCase

from minimal_kanban.services.change_feed_service import ChangeFeedService  # noqa: E402


class ChangeFeedProducerIntegrationTests(CardServiceCase):
    def _feed(self, consumer_id: str) -> ChangeFeedService:
        feed = ChangeFeedService(self.store.change_feed_store)
        feed.register({"consumer_id": consumer_id, "start_at": "latest"})
        return feed

    def test_inventory_write_off_and_return_collapse_into_two_digest_groups(self) -> None:
        card = self.service.create_card(
            {"vehicle": "Lexus", "title": "Возврат материала", "deadline": {"hours": 1}}
        )["card"]
        item = self.service.save_inventory_item(
            {
                "name": "Антифриз",
                "catalog_number": "AF-G12",
                "unit": "л",
                "quantity": "10",
                "cost_price": "250",
                "sale_price": "420",
            }
        )["item"]
        feed = self._feed("inventory-return-test")
        written_off = self.service.write_off_inventory_item(
            {
                "item_id": item["id"],
                "card_id": card["id"],
                "quantity": "1.5",
                "actor_name": "ADMIN",
            }
        )
        self.service.return_inventory_movement(
            {
                "movement_id": written_off["movement"]["id"],
                "card_id": card["id"],
                "actor_name": "ADMIN",
            }
        )

        page = feed.read({"consumer_id": "inventory-return-test"})
        digest = feed.summarize({"consumer_id": "inventory-return-test", "ack": page["ack"]})

        self.assertEqual(2, digest["category_counts"]["inventory"])
        self.assertGreaterEqual(digest["raw_event_count"], 4)
        self.assertLess(digest["total_events"], digest["raw_event_count"])

    def test_cash_cancellation_and_repair_update_share_one_correlation(self) -> None:
        cashbox = self.service.create_cashbox({"name": "Безналичный", "actor_name": "ADMIN"})[
            "cashbox"
        ]
        card = self.service.create_card(
            {"vehicle": "KIA RIO", "title": "Оплата", "deadline": {"hours": 2}}
        )["card"]
        order = self.service.update_card(
            {
                "expected_updated_at": self.card_revision(card["id"]),
                "card_id": card["id"],
                "repair_order": {
                    "works": [{"name": "Диагностика", "quantity": "1", "price": "2000"}],
                    "payments": [
                        {
                            "amount": "500",
                            "paid_at": "06.04.2026 10:00",
                            "payment_method": "cashless",
                            "cashbox_id": cashbox["id"],
                            "actor_name": "ADMIN",
                        }
                    ],
                },
            }
        )["card"]["repair_order"]
        self.service.cancel_cash_transaction(
            {
                "cashbox_id": cashbox["id"],
                "transaction_id": order["payments"][0]["cash_transaction_id"],
                "reason": "Тест корреляции",
                "actor_name": "ADMIN",
            }
        )

        cancellation = next(
            event
            for event in reversed(self.store.read_events())
            if event.action == "cash_transaction_cancelled"
        )
        correlation_id = cancellation.details.get("correlation_id")
        correlated_actions = {
            event.action
            for event in self.store.read_events()
            if event.details.get("correlation_id") == correlation_id
        }

        self.assertTrue(correlation_id)
        self.assertTrue(
            {"cash_transaction_cancelled", "repair_order_updated"} <= correlated_actions
        )

    def test_manual_cash_change_is_published_once_with_its_transaction_id(self) -> None:
        box = self.service.create_cashbox({"name": "Основная"})["cashbox"]["id"]
        consumer = {"consumer_id": "cash-identity"}
        feed = self._feed(consumer["consumer_id"])
        created = self.service.create_cash_transaction(
            {"cashbox_id": box, "amount": "125", "direction": "income"}
        )["transaction"]

        page = feed.read(consumer)
        self.assertEqual(
            [created["id"]],
            [
                row["entity_id"]
                for row in page["events"]
                if row["entity_type"] == "cash_transaction"
            ],
        )
        digest = feed.summarize({**consumer, "ack": page["ack"]})
        self.assertEqual(12_500, digest["financial_totals"]["income_minor"])

    def test_transfers_affect_existing_cashboxes_and_keep_both_transaction_ids(self) -> None:
        first = self.service.create_cashbox({"name": "Источник"})["cashbox"]["id"]
        second = self.service.create_cashbox({"name": "Получатель"})["cashbox"]["id"]
        consumer = {"consumer_id": "transfer-identity"}
        feed = self._feed(consumer["consumer_id"])
        result = self.service.create_cashbox_transfer(
            {"from_cashbox_id": first, "to_cashbox_id": second, "amount": "190"}
        )
        self.service.cancel_last_cash_transaction({"cashbox_id": second})

        events = feed.read(consumer)["events"]
        boxes = [row for row in events if row["entity_type"] == "cashbox"]
        self.assertEqual([first, second], [row["entity_id"] for row in boxes])
        self.assertEqual(["update", "update"], [row["change_type"] for row in boxes])
        for change in ("create", "delete"):
            self.assertCountEqual(
                [result["source_transaction"]["id"], result["target_transaction"]["id"]],
                [
                    row["entity_id"]
                    for row in events
                    if row["entity_type"] == "cash_transaction" and row["change_type"] == change
                ],
            )

    def test_transfer_and_both_cancellations_have_known_amounts_without_external_flow(self) -> None:
        first = self.service.create_cashbox({"name": "Первая"})["cashbox"]["id"]
        second = self.service.create_cashbox({"name": "Вторая"})["cashbox"]["id"]
        consumer = {"consumer_id": "internal-transfers"}
        feed = self._feed(consumer["consumer_id"])
        request = {"from_cashbox_id": first, "to_cashbox_id": second, "amount": "37,60"}

        self.service.create_cashbox_transfer(request)
        self.service.cancel_last_cash_transaction({"cashbox_id": first})
        transfer = self.service.create_cashbox_transfer(request)
        self.service.cancel_cash_transaction(
            {
                "transaction_id": transfer["source_transaction"]["id"],
                "expected_related_cashbox_updated_at": transfer["to_cashbox"]["updated_at"],
                "reason": "Отмена перемещения",
            }
        )

        page = feed.read(consumer)
        digest = feed.summarize({**consumer, "ack": page["ack"]})
        self.assertEqual(4, digest["total_events"])
        self.assertEqual(4, digest["category_counts"]["finance"])
        self.assertEqual(0, digest["financial_totals"]["unknown_amount_events"])
        self.assertFalse(any(digest["financial_totals"].values()))

    def test_repair_payments_emit_one_correlated_finance_digest_group(self) -> None:
        supplier = self.service.create_cashbox(
            {"name": "Алексей Снабженец", "actor_name": "ADMIN"}
        )["cashbox"]
        self.service.create_cashbox({"name": "Касса наличных оплат", "actor_name": "ADMIN"})
        self.service.create_cashbox({"name": "Безналичная касса", "actor_name": "ADMIN"})
        self.service.create_cashbox({"name": "На карту", "actor_name": "ADMIN"})
        card = self.service.create_card(
            {"vehicle": "TOYOTA CAMRY", "title": "Оплата", "deadline": {"hours": 2}}
        )["card"]
        feed = self._feed("repair-payment-test")

        self.service.update_card(
            {
                "expected_updated_at": self.card_revision(card["id"]),
                "card_id": card["id"],
                "repair_order": {
                    "works": [{"name": "Работы", "quantity": "1", "price": "6000"}],
                    "payments": [
                        {
                            "amount": amount,
                            "paid_at": f"06.04.2026 10:{index}0",
                            "payment_method": method,
                            "cashbox_id": supplier["id"],
                        }
                        for index, (amount, method) in enumerate(
                            (("1000", "cash"), ("2000", "cashless"), ("3000", "card"))
                        )
                    ],
                },
            }
        )

        created = [
            event
            for event in self.store.read_events()
            if event.action == "cash_transaction_created" and event.card_id == card["id"]
        ]
        page = feed.read({"consumer_id": "repair-payment-test"})
        digest = feed.summarize({"consumer_id": "repair-payment-test", "ack": page["ack"]})

        self.assertEqual(3, len(created))
        self.assertTrue(all(event.details.get("transaction_type") == "income" for event in created))
        self.assertEqual(1, len({event.details.get("correlation_id") for event in created}))
        self.assertEqual(1, digest["category_counts"]["finance"])
        self.assertEqual(600000, digest["financial_totals"]["income_minor"])
        self.assertGreater(digest["raw_event_count"], digest["total_events"])


if __name__ == "__main__":
    unittest.main()
