from __future__ import annotations

from dataclasses import replace

if __package__:
    from tests.source_path_support import prepend_source_path
else:
    from source_path_support import prepend_source_path

prepend_source_path()

from minimal_kanban.services.errors import ServiceError
from tests.services_case import CardServiceCase


class CashCancellationIntegrityTests(CardServiceCase):
    def setUp(self) -> None:
        super().setUp()
        self.service = self._build_service()
        self.first = self.service.create_cashbox({"name": "Synthetic first"})["cashbox"]
        self.second = self.service.create_cashbox({"name": "Synthetic second"})["cashbox"]

    def _transfer(self) -> dict:
        return self.service.create_cashbox_transfer(
            {
                "from_cashbox_id": self.first["id"],
                "to_cashbox_id": self.second["id"],
                "amount": "100",
                "note": "Synthetic transfer",
            }
        )

    def _cancel_transfer(self) -> dict:
        transferred = self._transfer()
        return self.service.cancel_cash_transaction(
            {
                "transaction_id": transferred["source_transaction"]["id"],
                "expected_related_cashbox_updated_at": transferred["to_cashbox"]["updated_at"],
                "reason": "Synthetic cancellation",
            }
        )

    def test_both_cancellations_reject_incomplete_or_inconsistent_transfers(self) -> None:
        self._transfer()
        bundle = self.store.read_bundle()
        first, second = sorted(bundle["cash_transactions"], key=lambda item: item.direction)
        third = replace(second, id="third-leg", registration_seq=0)
        cases = {
            "note only": [
                replace(item, transfer_group_id="", related_transaction_id="")
                for item in (first, second)
            ],
            "incoming only": [
                replace(first, transfer_group_id="", related_transaction_id="", note="Imported"),
                second,
            ],
            "incoming alias": [
                replace(first, transfer_group_id="", related_transaction_id="", note="Imported"),
                replace(second, related_transaction_id=first.to_dict()["short_id"].lower()),
            ],
            "other group": [first, replace(second, transfer_group_id="other")],
            "peer already reversed": [
                first,
                second,
                replace(
                    third,
                    transfer_group_id="",
                    transaction_kind="cashbox_cancellation",
                    related_transaction_id=second.to_dict()["short_id"],
                ),
            ],
            "missing peer": [first],
            "unknown id": [replace(first, related_transaction_id="missing"), second],
            "wrong return id": [first, replace(second, related_transaction_id="other")],
            "self": [replace(first, related_transaction_id=first.id), second],
            "extra leg": [first, second, third],
            "same box": [
                first,
                replace(
                    second, cashbox_id=first.cashbox_id, created_at="2000-01-01T00:00:00+00:00"
                ),
            ],
            "same direction": [first, replace(second, direction=first.direction)],
            "amount": [first, replace(second, amount_minor=second.amount_minor + 1)],
            "cancelled": [first, replace(second, transaction_kind="cashbox_cancelled")],
        }
        for case, rows in cases.items():
            for cancel in (
                self.service.cancel_cash_transaction,
                self.service.cancel_last_cash_transaction,
            ):
                with self.subTest(case=case, cancel=cancel.__name__):
                    self.store.write_bundle(**{**bundle, "cash_transactions": rows})
                    before = self.state_file.read_bytes()
                    page = self.service.get_cashbox(
                        {
                            "cashbox_id": first.cashbox_id,
                            "transaction_id": first.id,
                            "compact": True,
                        }
                    )
                    tx = page["transactions"][0]
                    self.assertTrue(tx["transfer_review_required"])
                    self.assertNotIn("transfer_peer", tx)
                    other = self.service.get_cashbox({"cashbox_id": rows[-1].cashbox_id})
                    with self.assertRaises(ServiceError) as caught:
                        cancel(
                            {
                                "cashbox_id": first.cashbox_id,
                                "transaction_id": first.id,
                                "expected_related_cashbox_updated_at": other["cashbox"][
                                    "updated_at"
                                ],
                                "reason": "Synthetic cancellation",
                            }
                        )
                    self.assertIn(
                        caught.exception.code,
                        {
                            "cashbox_transfer_pair_required",
                            "cashbox_transfer_pair_mismatch",
                            "validation_error",
                        },
                    )
                    self.assertEqual(self.state_file.read_bytes(), before)

    def test_legacy_cancel_uses_transfer_links_even_if_note_changed(self) -> None:
        self._transfer()
        bundle = self.store.read_bundle()
        rows = [replace(item, note="Imported") for item in bundle["cash_transactions"]]
        self.store.write_bundle(**{**bundle, "cash_transactions": rows})
        result = self.service.cancel_last_cash_transaction({"cashbox_id": self.second["id"]})
        self.assertTrue(result["meta"]["cancelled_pair"])
        self.assertEqual(self.store.read_bundle()["cash_transactions"], [])

    def test_reversal_accepts_an_unambiguous_group_without_ids_and_short_ids(self) -> None:
        transferred = self._transfer()
        bundle = self.store.read_bundle()
        first, second = sorted(bundle["cash_transactions"], key=lambda item: item.direction)
        for alias in (False, True):
            with self.subTest(alias=alias):
                rows = [
                    replace(
                        item, related_transaction_id=other.to_dict()["short_id"] if alias else ""
                    )
                    for item, other in ((first, second), (second, first))
                ]
                self.store.write_bundle(**{**bundle, "cash_transactions": rows})
                result = self.service.cancel_cash_transaction(
                    {
                        "transaction_id": first.id,
                        "expected_related_cashbox_updated_at": transferred["to_cashbox"][
                            "updated_at"
                        ],
                        "reason": "Synthetic cancellation",
                    }
                )
                self.assertTrue(result["meta"]["cancelled_pair"])
                self.assertEqual(len(self.store.read_bundle()["cash_transactions"]), 4)

    def test_transfer_detail_has_both_live_revisions_from_the_same_snapshot(self) -> None:
        self._transfer()
        bundle = self.store.read_bundle()
        first, second = sorted(bundle["cash_transactions"], key=lambda item: item.direction)
        for row, peer in ((first, second), (second, first)):
            with self.subTest(selected=row.direction):
                expected = self.service.get_cashbox({"cashbox_id": peer.cashbox_id})["cashbox"]
                for compact in (False, True):
                    payload = {"cashbox_id": row.cashbox_id, "compact": compact}
                    tx = self.service.get_cashbox(payload)["transactions"][0]
                    self.assertEqual(
                        tx["transfer_peer"],
                        {
                            "transaction_id": peer.id,
                            "cashbox_id": peer.cashbox_id,
                            "updated_at": expected["updated_at"],
                        },
                    )
        self.service.create_cash_transaction(
            {"cashbox_id": second.cashbox_id, "direction": "income", "amount": "1"}
        )
        current = self.service.get_cashbox({"cashbox_id": second.cashbox_id})["cashbox"]
        page = self.service.get_cashbox({"cashbox_id": first.cashbox_id, "view": "workspace"})
        self.assertEqual(
            page["detail"]["transactions"][0]["transfer_peer"]["updated_at"],
            current["updated_at"],
        )
        page["detail"]["transactions"][0]["transfer_peer"]["updated_at"] = "caller-owned"
        fresh = self.service.get_cashbox({"cashbox_id": first.cashbox_id})
        self.assertEqual(
            fresh["transactions"][0]["transfer_peer"]["updated_at"], current["updated_at"]
        )

    def _reject_legacy_cancel(self, cashbox_id: str) -> None:
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as caught:
            self.service.cancel_last_cash_transaction({"cashbox_id": cashbox_id})
        self.assertEqual(caught.exception.code, "validation_error")
        self.assertEqual(self.state_file.read_bytes(), before)
        self.assertEqual(
            self.service.get_cashbox({"cashbox_id": cashbox_id})["cashbox"]["statistics"][
                "balance_minor"
            ],
            0,
        )

    def test_legacy_cancel_cannot_delete_manual_reversal(self) -> None:
        created = self.service.create_cash_transaction(
            {"cashbox_id": self.first["id"], "direction": "income", "amount": "100"}
        )
        self.service.cancel_cash_transaction(
            {"transaction_id": created["transaction"]["id"], "reason": "Synthetic cancellation"}
        )
        self._reject_legacy_cancel(self.first["id"])
        self.assertEqual(len(self.store.read_bundle()["cash_transactions"]), 2)

    def test_legacy_cancel_cannot_delete_either_transfer_reversal(self) -> None:
        self._cancel_transfer()
        for cashbox in (self.first, self.second):
            with self.subTest(cashbox=cashbox["name"]):
                self._reject_legacy_cancel(cashbox["id"])
        self.assertEqual(len(self.store.read_bundle()["cash_transactions"]), 4)

    def test_cancelled_transfer_stays_internal_in_all_journal_totals(self) -> None:
        self._cancel_transfer()
        for compact in (False, True):
            with self.subTest(compact=compact):
                journal = self.service.get_cash_journal({"compact_groups": compact})
                groups = [
                    journal["totals"],
                    *journal["days"],
                    *journal["weeks"],
                    *journal["months"],
                ]
                for group in groups:
                    self.assertEqual(group["external_income_minor"], 0)
                    self.assertEqual(group["external_expense_minor"], 0)
                    self.assertEqual(group["transfer_income_minor"], 20000)
                    self.assertEqual(group["transfer_expense_minor"], 20000)
                    self.assertEqual(group["balance_minor"], 0)
                self.assertEqual(len(journal["entries"]), 4)
                self.assertEqual(
                    {entry["source_label"] for entry in journal["entries"]}, {"отмена", "отменено"}
                )

    def test_legacy_cancel_still_removes_ordinary_latest_movement(self) -> None:
        self.service.create_cash_transaction(
            {"cashbox_id": self.first["id"], "direction": "income", "amount": "100"}
        )
        result = self.service.cancel_last_cash_transaction({"cashbox_id": self.first["id"]})
        self.assertTrue(result["meta"]["cancelled"])
        self.assertEqual(result["cashbox"]["statistics"]["balance_minor"], 0)
        self.assertEqual(self.store.read_bundle()["cash_transactions"], [])

    def test_legacy_cancel_rejects_original_sorted_after_its_reversal(self) -> None:
        created = self.service.create_cash_transaction(
            {"cashbox_id": self.first["id"], "direction": "income", "amount": "100"}
        )["transaction"]
        self.service.cancel_cash_transaction(
            {"transaction_id": created["id"], "reason": "Synthetic cancellation"}
        )
        for kind in ("cashbox_cancelled", ""):
            with self.subTest(kind=kind):
                bundle = self.store.read_bundle()
                # A legacy row can lack its marker, or have a later business timestamp.
                transactions = [
                    replace(item, created_at="2099-01-01T00:00:00+00:00", transaction_kind=kind)
                    if item.id == created["id"]
                    else item
                    for item in bundle["cash_transactions"]
                ]
                self.store.write_bundle(**{**bundle, "cash_transactions": transactions})
                self._reject_legacy_cancel(self.first["id"])

    def test_manual_reversal_remains_external_turnover(self) -> None:
        created = self.service.create_cash_transaction(
            {"cashbox_id": self.first["id"], "direction": "income", "amount": "100"}
        )["transaction"]
        self.service.cancel_cash_transaction(
            {"transaction_id": created["id"], "reason": "Synthetic cancellation"}
        )
        totals = self.service.get_cash_journal()["totals"]
        self.assertEqual(totals["external_income_minor"], 10000)
        self.assertEqual(totals["external_expense_minor"], 10000)
        self.assertEqual(totals["transfer_income_minor"], 0)
        self.assertEqual(totals["transfer_expense_minor"], 0)
