from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from unittest.mock import patch

# The fixture import sets up the source path.
# ruff: noqa: I001
from tests.services_case import CardServiceCase
from minimal_kanban.models import CASH_REGISTRATION_SEQUENCE_SETTING
from minimal_kanban.services.card_service import CardService
from minimal_kanban.services.errors import ServiceError
from minimal_kanban.storage.json_store import JsonStore, _SNAPSHOT_REQUIRES_FILE_LOCK


class CashboxRevisionIntegrityTests(CardServiceCase):
    def setUp(self):
        super().setUp()
        self.cashbox = self.service.create_cashbox({"name": "Synthetic cash"})["cashbox"]["id"]
        self.card = self.service.create_card({"title": "Synthetic payment"})["card"]["id"]

    def _view(self):
        return self.service.get_cashbox({"cashbox_id": self.cashbox})

    def _payment(self, payment_id):
        return {
            "id": payment_id,
            "amount": "100",
            "cashbox_id": self.cashbox,
            "paid_at": "15.10.2026 09:00",
        }

    def _update_payments(self, payments):
        return self.service.update_repair_order(
            {
                "expected_updated_at": self.card_revision(self.card),
                "card_id": self.card,
                "repair_order": {"payments": payments, "prepayment": ""},
            }
        )

    def _assert_stale_write_rejected(self, revision):
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as error:
            self.service.create_cash_transaction(
                {
                    "cashbox_id": self.cashbox,
                    "direction": "income",
                    "amount": "1",
                    "expected_updated_at": revision,
                }
            )
        self.assertEqual(error.exception.code, "cashbox_update_conflict")
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(before, self.state_file.read_bytes())

    def test_deleting_order_payment_invalidates_cashbox_revision(self):
        self._update_payments([self._payment("one")])
        old = self._view()
        self._update_payments([])
        new = self._view()
        self.assertEqual(len(old["transactions"]), 1)
        self.assertEqual(new["transactions"], [])
        self.assertNotEqual(old["cashbox"]["updated_at"], new["cashbox"]["updated_at"])
        self._assert_stale_write_rejected(old["cashbox"]["updated_at"])

    def test_payment_link_survives_a_lagging_card_snapshot(self):
        if _SNAPSHOT_REQUIRES_FILE_LOCK:
            self.skipTest("POSIX committed file signature")
        core = self.service._finance_read_core
        previous = self.store._committed_card_source
        self.assertIsNotNone(previous)
        self._update_payments([self._payment("paid")])
        with ThreadPoolExecutor(max_workers=1) as reader:
            with self.service._lock, patch.object(self.store, "_committed_card_source", previous):
                self.assertIsNone(
                    reader.submit(core._read_committed_cashbox_details).result(timeout=2)
                )
            guarded = self._view()
            for guard in (self.store._lock, self.store._process_lock.acquire()):
                core._cashbox_details = None
                with guard:
                    self.assertEqual(reader.submit(self._view).result(timeout=2), guarded)
        (movement,) = guarded["transactions"]
        self.assertEqual(movement["repair_order_card_id"], self.card)
        self.assertEqual(movement["repair_order_payment_id"], "paid")

    def test_backdated_payments_with_same_business_time_have_distinct_revisions(self):
        first = self._update_payments([self._payment("one")])["repair_order"]["payments"]
        old = self._view()
        self._update_payments(first + [self._payment("two")])
        new = self._view()
        self.assertEqual(len(new["transactions"]), 2)
        self.assertEqual(new["transactions"][0]["created_at"], new["transactions"][1]["created_at"])
        self.assertNotEqual(old["cashbox"]["updated_at"], new["cashbox"]["updated_at"])
        self._assert_stale_write_rejected(old["cashbox"]["updated_at"])

    def test_registration_survives_backdating_removal_restart_and_legacy_rows(self):
        movement = {"cashbox_id": self.cashbox, "amount_minor": 125}
        legacy_id = self.service.create_cash_transaction(movement)["transaction"]["id"]
        legacy_state = json.loads(self.state_file.read_text(encoding="utf-8"))
        del legacy_state["cash_transactions"][0]["registration_seq"]
        del legacy_state["settings"][CASH_REGISTRATION_SEQUENCE_SETTING]
        replacement = self.state_file.with_suffix(".tmp")
        replacement.write_text(json.dumps(legacy_state), encoding="utf-8")
        replacement.replace(self.state_file)

        regular = self.service.create_cash_transaction(movement)["transaction"]["id"]
        order = self._update_payments([self._payment("backdated")])["repair_order"]
        paid = order["payments"][0]["cash_transaction_id"]
        rows = {row.id: row for row in self.store.read_cash_transactions()}
        self.assertEqual(rows[legacy_id].registration_seq, 0)
        self.assertNotIn("registration_seq", rows[legacy_id].to_storage_dict())
        self.assertEqual(rows[paid].registration_seq, rows[regular].registration_seq + 1)
        self.assertGreater(rows[regular].registration_seq, 0)
        self.assertEqual(datetime.fromisoformat(rows[paid].created_at).month, 10)
        self._update_payments([])

        with closing(JsonStore(self.state_file, self.logger)) as reopened:
            after = CardService(reopened, self.logger).create_cash_transaction(movement)
            next_id = after["transaction"]["id"]
            persisted = {row.id: row for row in reopened.read_cash_transactions()}
            self.assertNotIn(paid, persisted)
            self.assertGreater(persisted[next_id].registration_seq, rows[paid].registration_seq)
            self.assertEqual(persisted[regular].registration_seq, rows[regular].registration_seq)

    def test_deleting_latest_transaction_never_reuses_an_old_revision(self):
        self.service.create_cash_transaction(
            {"cashbox_id": self.cashbox, "direction": "income", "amount": "1"}
        )
        old = self._view()["cashbox"]["updated_at"]
        self.service.create_cash_transaction(
            {"cashbox_id": self.cashbox, "direction": "income", "amount": "2"}
        )
        self.service.cancel_last_cash_transaction({"cashbox_id": self.cashbox})
        self.assertNotEqual(self._view()["cashbox"]["updated_at"], old)
        self._assert_stale_write_rejected(old)

    def test_same_clock_tick_still_advances_revision(self):
        moment = datetime(2030, 1, 1, tzinfo=UTC)
        with patch("minimal_kanban.models.utc_now", return_value=moment):
            self.service.create_cash_transaction(
                {"cashbox_id": self.cashbox, "direction": "income", "amount": "1"}
            )
            old = self._view()["cashbox"]["updated_at"]
            self.service.create_cash_transaction(
                {"cashbox_id": self.cashbox, "direction": "income", "amount": "2"}
            )
        self.assertNotEqual(self._view()["cashbox"]["updated_at"], old)
        self._assert_stale_write_rejected(old)
