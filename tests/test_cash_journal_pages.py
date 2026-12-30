"""End-to-end service checks against the original full-period calculation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tests.source_path_support import prepend_source_path

prepend_source_path()

from minimal_kanban.models import CashBox, CashTransaction, business_timezone
from minimal_kanban.services.errors import ServiceError
from tests.services_case import CardServiceCase


class CashJournalPagesTests(CardServiceCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.store.close)
        self.now = datetime(2026, 4, 10, 10, tzinfo=business_timezone())
        clock = patch("minimal_kanban.services.finance_read_core.datetime")
        clock.start().now.return_value = self.now
        self.addCleanup(clock.stop)
        self.midnight = self.now.replace(day=1, hour=0)
        self.journal = self.service.get_cash_journal

    def tx(self, name, when, amount=100, *, direction="income", box="a", **kw):
        return CashTransaction(
            id=name,
            cashbox_id=box,
            direction=direction,
            amount_minor=amount,
            created_at=when.astimezone(UTC).isoformat(),
            actor_name="Test",
            source="ui",
            note=kw.pop("note", "Synthetic"),
            **kw,
        )

    def seed(self, *rows):
        bundle = self.store.read_bundle()
        stamp = self.midnight.isoformat()
        bundle["cashboxes"] = [
            CashBox(name, name.upper(), i, stamp, stamp) for i, name in enumerate(("a", "b"))
        ]
        bundle["cash_transactions"] = list(rows)
        self.store.write_bundle(**bundle)

    def test_full_and_paged_journals_reuse_dates_outside_the_visible_rows(self):
        older = self.tx("old", self.now - timedelta(days=140), 501)
        hidden = self.tx("prior", self.now - timedelta(days=1), 203)
        self.seed(
            older,
            self.tx("also-old", self.now - timedelta(days=140), 50),
            hidden,
            self.tx("latest", self.now, 105),
        )
        for options in ({"limit": 1}, {"page_size": 1}):
            with (
                self.subTest(options=options),
                patch.object(
                    self.service,
                    "_cash_transaction_business_datetime",
                    wraps=self.service._cash_transaction_business_datetime,
                ) as parse,
            ):
                result = self.journal(options)
                self.assertEqual(len(result["entries"]), 1)
                for timestamp in (older.created_at, hidden.created_at):
                    calls = [c for c in parse.call_args_list if c.args[0] == timestamp]
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(calls[0].kwargs.get("zone"), self.now.tzinfo)

    def test_equal_timestamps_opening_balance_and_complete_periods(self):
        self.seed(
            self.tx("old", self.now - timedelta(days=100), 501),
            self.tx("march", self.midnight - timedelta(seconds=1), 303, direction="expense"),
            self.tx("alpha", self.midnight),
            self.tx("beta", self.midnight),
            self.tx("gamma", self.midnight),
            self.tx("delta", self.midnight),
        )
        full = self.journal({"compact_groups": True})
        self.assertEqual(full["days"][0]["opening_total_minor"], 198)
        with patch.object(
            self.service,
            "_serialize_cash_transaction",
            wraps=self.service._serialize_cash_transaction,
        ) as hydrate:
            first = self.journal({"page_size": "2", "limit": 1})
            self.assertEqual(hydrate.call_count, 2)
        second = self.journal({"page_size": 2, "page_cursor": first["meta"]["next_cursor"]})
        third = self.journal({"page_size": 2, "page_cursor": second["meta"]["next_cursor"]})
        self.assertEqual(first["entries"] + second["entries"] + third["entries"], full["entries"])
        self.assertFalse(third["meta"]["next_cursor"])
        for field in ("days", "weeks", "months", "totals"):
            self.assertEqual(full[field], first[field])
        first["days"][0]["opening_balances"].clear()
        self.assertEqual(self.journal({"page_size": 2})["days"], full["days"])
        for kind, attr in (("day", "date"), ("week", "week_key"), ("month", "month_key")):
            for group in full[kind + "s"]:
                query = {"page_size": 2, "period_kind": kind, "period_key": group["key"]}
                entries = []
                while True:
                    page = self.journal(query)
                    self.assertEqual(page["meta"]["period_total"], group["count"])
                    entries.extend(page["entries"])
                    query["page_cursor"] = page["meta"]["next_cursor"]
                    if not query["page_cursor"]:
                        break
                    self.assertLess(len(entries), group["count"])
                self.assertEqual(
                    entries, [tx for tx in full["entries"] if tx[attr] == group["key"]]
                )
        self.assertEqual(
            self.journal({"export_markdown": True, "limit": 1})["markdown"],
            self.journal()["markdown"],
        )
        self.assertEqual(len(self.journal({"limit": 1})["entries"]), 1)

    def test_legacy_and_linked_transfer_pages_keep_both_legs(self):
        date = self.midnight
        self.seed(
            self.tx("1", date, note="Перемещение в B", direction="expense"),
            self.tx("2", date, note="Перемещение из A", box="b"),
            self.tx(
                "3",
                date + timedelta(minutes=2),
                transfer_group_id="g",
                related_transaction_id="4",
                direction="expense",
            ),
            self.tx(
                "4",
                date + timedelta(minutes=3),
                transfer_group_id="g",
                related_transaction_id="3",
                box="b",
            ),
        )
        first = self.journal({"page_size": 1})
        self.assertEqual([t["id"] for t in first["entries"]], ["4", "3"])
        second = self.journal({"page_size": 1, "page_cursor": first["meta"]["next_cursor"]})
        self.assertEqual([t["id"] for t in second["entries"]], ["2", "1"])
        self.assertEqual(first["totals"]["external_income_minor"], 0)
        self.assertEqual(first["totals"]["transfer_expense_minor"], 200)

    def test_export_preserves_both_amounts_of_inconsistent_transfers(self):
        for incoming, related in [(200, "out"), (100, "another")]:
            with self.subTest(incoming=incoming, related=related):
                self.seed(
                    self.tx(
                        "out",
                        self.midnight,
                        direction="expense",
                        transfer_group_id="g",
                        related_transaction_id="in",
                    ),
                    self.tx(
                        "in",
                        self.midnight,
                        incoming,
                        box="b",
                        transfer_group_id="g",
                        related_transaction_id=related,
                    ),
                )
                journal = self.journal({"export_markdown": True})
                self.assertNotIn("A → B", journal["markdown"])
                for entry in self.journal({"page_size": 2})["entries"]:
                    self.assertIn(f"| {entry['signed_amount_display']} |", journal["markdown"])

    def test_invalid_cursor_reset_after_update_and_period_expiration(self):
        old = self.tx("old", self.now - timedelta(days=90))
        new = self.tx("new", self.midnight)
        self.seed(old, new)
        initial = self.journal({"page_size": 1})
        query = {"page_size": 1, "page_cursor": initial["meta"]["next_cursor"]}
        with patch("minimal_kanban.services.finance_read_core.datetime") as clock:
            clock.now.return_value = self.now + timedelta(seconds=1)
            expired = self.journal(query)
        self.assertTrue(expired["meta"]["page_reset"])
        self.assertEqual(expired["meta"]["total"], 1)
        self.seed(old, new, self.tx("latest", self.now))
        fresh = self.journal(query)
        self.assertTrue(fresh["meta"]["page_reset"])
        self.assertEqual(fresh["entries"][0]["id"], "latest")
        self.assertEqual(fresh["totals"]["count"], 3)
        self.assertFalse(
            self.journal({"page_size": 5, "period_kind": "month", "period_key": "2026-02"})[
                "entries"
            ]
        )
        for bad in (
            {"page_size": 0},
            {"page_size": 251},
            {"period_kind": "day"},
            {"period_kind": "other"},
            {"period_key": 1},
            {"page_cursor": "garbage"},
            {"page_cursor": 2},
        ):
            with self.subTest(bad=bad), self.assertRaises(ServiceError):
                self.journal({"page_size": 1, **bad})
