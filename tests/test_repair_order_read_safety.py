from __future__ import annotations

# Fixture import selects this checkout before importing application modules.
# ruff: noqa: I001
import json
import os
import tempfile
import threading
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from tests.services_case import CardServiceCase
from minimal_kanban.repair_order import RepairOrder
from minimal_kanban.services.bundle_draft import BundleDraft
from minimal_kanban.services.errors import ServiceError
from minimal_kanban.storage.json_store import StateFileCorruptedError


class RepairOrderReadSafetyTests(CardServiceCase):
    def setUp(self):
        self.app_data = tempfile.TemporaryDirectory(prefix="m2-repair-order-appdata-")
        self.addCleanup(self.app_data.cleanup)
        environment = patch.dict(os.environ, {"APPDATA": self.app_data.name})
        environment.start()
        self.addCleanup(environment.stop)
        super().setUp()
        self.service = self._build_service()
        card = self.service.create_card(
            {
                "title": "PRIVATE_TITLE_SENTINEL",
                "vehicle": "PRIVATE_VEHICLE_SENTINEL",
                "description": "PRIVATE_DESCRIPTION_SENTINEL",
            }
        )["card"]
        self.card_id = card["id"]
        bundle = self.store.read_bundle()
        stored = next(item for item in bundle["cards"] if item.id == self.card_id)
        stored.repair_order = RepairOrder.from_dict(
            {
                "number": "",
                "client": "PRIVATE_CLIENT_SENTINEL",
                "phone": "+79991112233",
                "vin": "TESTVIN1234567890",
                "license_plate": "A123BC24",
                "vehicle": "PRIVATE_ORDER_VEHICLE_SENTINEL",
                "reason": "PRIVATE_REASON_SENTINEL",
                "comment": "PRIVATE_COMMENT_SENTINEL",
                "note": "PRIVATE_NOTE_SENTINEL",
                "works": [{"name": "PRIVATE_WORK_SENTINEL", "quantity": "1", "price": "10"}],
            }
        )
        self.store.write_bundle(**bundle)
        self.orders = Path(self.temp_dir.name) / "repair-orders"
        self.orders.mkdir(exist_ok=True)
        (self.orders / "orphan__C-ORPHAN.txt").write_text("sentinel orphan", encoding="utf-8")
        (self.orders / "unrelated.txt").write_text("sentinel unrelated", encoding="utf-8")

    def state_and_files(self):
        roots = {"state": Path(self.temp_dir.name), "appdata": Path(self.app_data.name)}
        return {
            (label, str(path.relative_to(root))): path.read_bytes()
            for label, root in roots.items()
            for path in root.rglob("*")
            if path.is_file()
        }

    def _seed_cash(self):
        box_id = self.service.create_cashbox({"name": "Synthetic cash"})["cashbox"]["id"]
        self.service.create_cash_transaction({"cashbox_id": box_id, "amount_minor": 125})

    def test_open_new_order_still_detaches_cash_for_payment_sync(self):
        self._seed_cash()
        card_id = self.service.create_card({"title": "New order"})["card"]["id"]
        original, _ = self.store.read_bundle_with_signature()
        cash = {key: original[key] for key in ("cashboxes", "cash_transactions")}
        with patch.object(self.service, "_save_bundle", wraps=self.service._save_bundle) as save:
            result = self.service.get_repair_order({"card_id": card_id})

        self.assertTrue(result["meta"]["created"])
        for key, source in cash.items():
            self.assertTrue(source)
            current = save.call_args.kwargs[key]
            self.assertEqual(current, source)
            for previous, copied in zip(source, current, strict=True):
                self.assertIsNot(copied, previous)

    def test_reopening_unchanged_order_skips_draft_and_detaches_the_response(self):
        payload = {"card_id": self.card_id}
        opened = self.service.get_repair_order(payload)
        self.assertTrue(opened["repair_order"]["number"])
        before = self.state_file.read_bytes()
        with (
            patch("minimal_kanban.services.card_service.BundleDraft", wraps=BundleDraft) as draft,
            patch.object(self.service, "_save_bundle") as save,
        ):
            reopened = self.service.get_repair_order(payload)
            self.assertEqual(draft.call_count, 0)
            save.assert_not_called()
        self.assertEqual(reopened["repair_order"], opened["repair_order"])
        self.assertEqual(reopened["meta"], {"has_any_data": True, "created": False})
        reopened["repair_order"]["works"][0]["name"] = "Changed in response only"
        reopened["card"]["repair_order"]["works"].clear()
        self.assertEqual(
            self.service.get_repair_order(payload)["repair_order"], opened["repair_order"]
        )
        self.assertEqual(self.state_file.read_bytes(), before)

    def test_opening_numbered_order_still_numbers_other_legacy_orders(self):
        other = self.service.create_card({"title": "Neighbour"})["card"]["id"]
        first = self.service.get_repair_order({"card_id": self.card_id})["repair_order"]
        self.service.get_repair_order({"card_id": other})
        bundle = self.store.read_bundle()
        cards = deepcopy(bundle["cards"])
        next(card for card in cards if card.id == other).repair_order.number = ""
        self.store.write_bundle(**{**bundle, "cards": cards})
        cached = self.store.read_bundle()
        old = next(card for card in cached["cards"] if card.id == other)
        self.assertEqual(old.repair_order.number, "")
        result = self.service.get_repair_order({"card_id": self.card_id})
        self.assertEqual(result["repair_order"]["number"], first["number"])
        saved = self.store.read_bundle()
        assigned = next(card for card in saved["cards"] if card.id == other).repair_order.number
        self.assertTrue(assigned)
        self.assertNotEqual(assigned, first["number"])
        self.assertEqual(old.repair_order.number, "")

    def test_opening_numbered_order_syncs_vehicle_and_failed_writes_stay_isolated(self):
        payload = {"card_id": self.card_id}
        self.service.get_repair_order(payload)
        bundle = self.store.read_bundle()
        cards = deepcopy(bundle["cards"])
        next(card for card in cards if card.id == self.card_id).repair_order.vehicle = ""
        self.store.write_bundle(**{**bundle, "cards": cards})
        cached = self.store.read_bundle()
        old = next(card for card in cached["cards"] if card.id == self.card_id)
        self.assertEqual(old.repair_order.vehicle, "")
        before = self.state_file.read_bytes()
        with patch.object(self.service, "_save_bundle", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.service.get_repair_order(payload)
        self.assertEqual(old.repair_order.vehicle, "")
        self.assertEqual(self.state_file.read_bytes(), before)
        result = self.service.get_repair_order(payload)
        self.assertEqual(result["repair_order"]["vehicle"], old.vehicle_display())
        saved = self.store.read_bundle()
        self.assertEqual(
            sum(
                e.action == "repair_order_vehicle_fields_synced" and e.card_id == self.card_id
                for e in saved["events"]
            ),
            1,
        )
        self.assertEqual(old.repair_order.vehicle, "")

    def test_open_existing_order_cleans_comment_without_copying_cash_or_inventory(self):
        self._seed_cash()
        self.service.save_inventory_item({"name": "Synthetic item", "unit": "шт", "quantity": "1"})
        bundle = self.store.read_bundle()
        card = next(item for item in bundle["cards"] if item.id == self.card_id)
        card.repair_order.number = "1001"
        card.repair_order.comment = card.description
        self.store.write_bundle(**bundle)
        original, _ = self.store.read_bundle_with_signature()
        skipped = {
            key: original[key] for key in ("cashboxes", "cash_transactions", "inventory_items")
        }
        stored = next(item for item in original["cards"] if item.id == self.card_id)
        with patch.object(self.service, "_save_bundle", wraps=self.service._save_bundle) as save:
            result = self.service.get_repair_order({"card_id": self.card_id})

        self.assertFalse(result["meta"]["created"])
        self.assertEqual(result["repair_order"]["comment"], "")
        self.assertEqual(stored.repair_order.comment, card.description)
        draft = save.call_args.args[0]
        for key, source in skipped.items():
            self.assertTrue(source)
            for previous, current in zip(source, draft[key], strict=True):
                self.assertIs(current, previous)

    def test_list_handles_extreme_dates_without_writes(self):
        bundle = self.store.read_bundle()
        card = next(item for item in bundle["cards"] if item.id == self.card_id)
        extremes = ("0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00")
        with patch.dict(os.environ, {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "America/New_York"}):
            for field in ("opened_at", "closed_at", "created_at"):
                for value in extremes:
                    with self.subTest(field=field, value=value):
                        card.created_at = (
                            value if field == "created_at" else "2025-01-01T00:00:00+00:00"
                        )
                        card.repair_order.status = "closed" if field == "closed_at" else "open"
                        card.repair_order.opened_at = value if field == "opened_at" else ""
                        card.repair_order.closed_at = value if field == "closed_at" else ""
                        self.store.write_bundle(**bundle)
                        before = self.state_and_files()
                        for compact in (False, True):
                            result = self.service.list_repair_orders(
                                {"status": "all", "compact": compact}
                            )
                            self.assertEqual(len(result["repair_orders"]), 1)
                            if field == "created_at" and not compact:
                                self.assertEqual(result["repair_orders"][0]["opened_at"], "")
                                self.assertEqual(result["repair_orders"][0]["created_at"], value)
                            self.assertEqual(before, self.state_and_files())

    def test_only_sorting_by_closure_needs_the_closing_date(self):
        card = self.store.read_repair_order_cards_snapshot()[0]
        card.repair_order.closed_at = "20.02.2025 12:30"
        for field in ("opened_at", "number", "closed_at"):
            with (
                self.subTest(field=field),
                patch.object(
                    self.service,
                    "_repair_order_list_date_sort_value",
                    wraps=self.service._repair_order_list_date_sort_value,
                ) as parse,
            ):
                self.service._repair_order_list_sort_key(card, sort_by=field)
                self.assertEqual(parse.call_count, 2 if field == "closed_at" else 1)

    def test_list_sorts_extreme_dates_with_neighbors_and_text(self):
        ids = [self.card_id]
        for index in range(6):
            ids.append(self.service.create_card({"title": f"Synthetic {index}"})["card"]["id"])
        values = (
            "0001-01-01T00:00:00+14:00",
            "0001-01-01T00:00:01+14:00",
            "0001-01-02T12:00:00+00:00",
            "9999-12-30T12:00:00+00:00",
            "9999-12-31T23:59:58-12:00",
            "9999-12-31T23:59:59-12:00",
            "Дата не задана",
        )
        bundle = self.store.read_bundle()
        for card in bundle["cards"]:
            if card.id in ids:
                card.repair_order = RepairOrder.from_dict({"opened_at": values[ids.index(card.id)]})
        self.store.write_bundle(**bundle)
        before = self.state_and_files()
        with patch.dict(os.environ, {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "America/New_York"}):
            for direction, expected in (("asc", ids), ("desc", list(reversed(ids)))):
                for compact in (False, True):
                    with self.subTest(direction=direction, compact=compact):
                        result = self.service.list_repair_orders(
                            {"sort_dir": direction, "compact": compact}
                        )
                        self.assertEqual(
                            [item["card_id"] for item in result["repair_orders"]], expected
                        )
                        self.assertEqual(before, self.state_and_files())
            for value in (values[0], values[5]):
                with self.subTest(value=value), self.assertRaises(OverflowError):
                    self.service._repair_order_sortable_datetime(value)

    def test_list_propagates_unexpected_sort_overflow(self):
        # The business parser returns aware datetimes. Naive boundary years
        # would invoke the host's local-time conversion before the injected failure.
        for parsed in (
            None,
            datetime(2025, 1, 1, tzinfo=UTC),
            datetime(1, 1, 2, 12, tzinfo=UTC),
            datetime(9999, 12, 30, tzinfo=UTC),
        ):
            with (
                self.subTest(parsed=parsed),
                patch.object(
                    self.service, "_repair_order_sortable_datetime", side_effect=OverflowError
                ),
                patch.object(
                    self.service, "_parse_repair_order_business_datetime", return_value=parsed
                ),
                self.assertRaises(OverflowError),
            ):
                self.service._repair_order_list_date_sort_value("0001-unexpected")
        with (
            patch.object(
                self.service, "_parse_repair_order_business_datetime", side_effect=OverflowError
            ),
            self.assertRaises(OverflowError),
        ):
            self.service._repair_order_list_date_sort_value("0001-unexpected")

    def test_unexpected_serialize_overflow_is_not_suppressed(self):
        card = next(item for item in self.store.read_bundle()["cards"] if item.id == self.card_id)
        card.repair_order.opened_at = ""
        for value in ("2025-01-01T12:00:00+00:00", "0001-01-02T12:00:00+00:00"):
            card.created_at = value
            with (
                self.subTest(value=value),
                patch.object(
                    self.service, "_repair_order_card_datetime", side_effect=OverflowError
                ),
                self.assertRaises(OverflowError),
            ):
                self.service._serialize_repair_order_list_item(card, materialize=False)

    def test_client_profile_handles_extreme_created_at_without_writes(self):
        client = self.service.create_client({"display_name": "Synthetic client"})["client"]
        bundle = self.store.read_bundle()
        card = next(item for item in bundle["cards"] if item.id == self.card_id)
        card.client_id = client["id"]
        card.repair_order.opened_at = ""
        with patch.dict(os.environ, {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "America/New_York"}):
            for value in ("0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00"):
                with self.subTest(value=value):
                    card.created_at = value
                    self.store.write_bundle(**bundle)
                    before = self.state_and_files()
                    result = self.service.get_client({"client_id": client["id"]})
                    self.assertEqual(len(result["repair_orders"]), 1)
                    self.assertEqual(result["repair_orders"][0]["opened_at"], "")
                    self.assertEqual(result["repair_orders"][0]["created_at"], value)
                    self.assertEqual(before, self.state_and_files())

    def test_list_keeps_existing_sort_keys_for_normal_and_text_dates(self):
        for value in ("2025-03-04T12:30:00+03:00", "04.03.2025 12:30", "Дата не задана", ""):
            with self.subTest(value=value):
                self.assertEqual(
                    self.service._repair_order_list_date_sort_value(value),
                    self.service._repair_order_sortable_datetime(value),
                )
        second = self.service.create_card({"title": "Synthetic second"})["card"]["id"]
        third = self.service.create_card({"title": "Synthetic third"})["card"]["id"]
        dates = {
            self.card_id: "04.03.2025 12:30",
            second: "2025-03-05T12:30:00+03:00",
            third: "Дата не задана",
        }
        bundle = self.store.read_bundle()
        for card in bundle["cards"]:
            if card.id in dates:
                card.repair_order = RepairOrder.from_dict({"opened_at": dates[card.id]})
        self.store.write_bundle(**bundle)
        before = self.state_and_files()
        for direction, expected in (
            ("asc", [self.card_id, second, third]),
            ("desc", [third, second, self.card_id]),
        ):
            result = self.service.list_repair_orders({"sort_dir": direction})
            self.assertEqual([row["card_id"] for row in result["repair_orders"]], expected)
            self.assertEqual(before, self.state_and_files())

    def test_list_is_read_only_and_keeps_legacy_number_and_derived_files(self):
        before = self.state_and_files()
        with (
            patch.object(self.service, "_save_bundle", side_effect=AssertionError("save")),
            patch.object(
                self.service,
                "_cleanup_repair_orders_directory",
                side_effect=AssertionError("cleanup"),
            ),
            patch.object(
                self.service,
                "_ensure_repair_order_text_file",
                side_effect=AssertionError("materialize"),
            ),
        ):
            for compact in (False, True):
                for _ in range(2):
                    result = self.service.list_repair_orders({"status": "all", "compact": compact})
                    self.assertEqual(len(result["repair_orders"]), 1)
                    item = result["repair_orders"][0]
                    self.assertEqual(item["card_id"], self.card_id)
                    self.assertEqual(item["number"], "")
                    self.assertIn("file_name", item)
                    self.assertEqual(result["meta"]["status"], "all")
                    self.assertEqual(before, self.state_and_files())
            missing = self.service.list_repair_orders({"status": "all", "card_id": "missing"})
            self.assertEqual(missing["repair_orders"], [])
        self.assertEqual(before, self.state_and_files())

    def test_redact_private_applies_to_full_and_compact_without_free_text_leaks(self):
        sentinels = ("PRIVATE_", "+79991112233", "TESTVIN1234567890", "A123BC24")
        before = self.state_and_files()
        for compact in (True, False):
            with self.subTest(compact=compact):
                result = self.service.list_repair_orders(
                    {
                        "status": "all",
                        "compact": compact,
                        "redact_private": True,
                    }
                )
                item = result["repair_orders"][0]
                self.assertEqual(item["card_id"], self.card_id)
                self.assertEqual(item["number"], "")
                for text in sentinels:
                    self.assertNotIn(text, json.dumps(result, ensure_ascii=False))
                for key in ("heading", "vehicle", "file_name"):
                    self.assertEqual(item[key], "")
                if compact:
                    for key in ("client", "phone", "vin", "license_plate"):
                        self.assertNotIn(key, item)
                else:
                    for key in (
                        "client",
                        "phone",
                        "vin",
                        "license_plate",
                        "summary",
                        "reason",
                        "file_path",
                        "mileage",
                    ):
                        self.assertEqual(item[key], "")
                    for key in ("payments", "tags"):
                        self.assertEqual(item[key], [])
                self.assertEqual(before, self.state_and_files())

    def test_projection_matches_detached_reader_and_response_is_isolated(self):
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        order = next(card for card in state["cards"] if card["id"] == self.card_id)["repair_order"]
        order["payments"] = [{"amount": "1", "note": "synthetic payment"}]
        order["tags"] = [{"label": "synthetic tag"}]
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        original_project = self.store._project_repair_order_cards_snapshot
        for compact in (False, True):
            for redact in (False, True):
                payload = {
                    "status": "all",
                    "compact": compact,
                    "redact_private": redact,
                    "sort_by": "number",
                    "query": "PRIVATE_CLIENT",
                    "limit": 1,
                }
                actual = self.service.list_repair_orders(payload)
                with patch.object(
                    self.store,
                    "_project_repair_order_cards_snapshot",
                    side_effect=lambda project: original_project(
                        lambda cards: project(deepcopy(cards))
                    ),
                ):
                    expected = self.service.list_repair_orders(payload)
                self.assertEqual(actual, expected)

        result = self.service.list_repair_orders({"status": "all"})
        expected = deepcopy(result)
        result["repair_orders"][0]["payments"][0]["note"] = "mutated"
        result["repair_orders"][0]["tags"][0]["label"] = "mutated"
        detached = self.store.read_repair_order_cards_snapshot()
        detached[0].repair_order.payments[0].note = "mutated"
        self.assertEqual(self.service.list_repair_orders({"status": "all"}), expected)

    def test_invalid_filters_and_failed_storage_read_leave_state_unchanged(self):
        before = self.state_and_files()
        for invalid in ({"card_id": ""}, {"number": ""}):
            with self.subTest(invalid=invalid), self.assertRaises(ServiceError):
                self.service.list_repair_orders(invalid)
            self.assertEqual(before, self.state_and_files())
        with patch.object(
            self.store,
            "_project_repair_order_cards_snapshot",
            side_effect=OSError("synthetic read failure"),
            create=True,
        ):
            with self.assertRaises(OSError):
                self.service.list_repair_orders({"status": "all"})
        self.assertEqual(before, self.state_and_files())

    def test_corrupted_json_fails_without_creating_backup_or_touching_files(self):
        self.state_file.write_bytes(b"{not valid json")
        before = self.state_and_files()
        with self.assertRaises(StateFileCorruptedError):
            self.service.list_repair_orders({"status": "all"})
        self.assertEqual(before, self.state_and_files())

    def test_locked_snapshot_normalization_error_does_not_write_and_releases_lock(self):
        before = self.state_and_files()
        with (
            patch("minimal_kanban.storage.json_store._SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(self.store, "_normalize_cards", side_effect=ValueError("synthetic")),
        ):
            with self.assertRaisesRegex(ValueError, "synthetic"):
                self.service.list_repair_orders({"status": "all"})
        self.assertEqual(before, self.state_and_files())
        with self.store._process_lock.acquire(existing_only=True):
            pass

    def test_redacted_legacy_free_text_and_unsafe_filters_never_echo(self):
        state = json.loads(self.state_file.read_text())
        card = next(item for item in state["cards"] if item["id"] == self.card_id)
        order = card["repair_order"]
        for field in ("number", "date", "opened_at", "closed_at", "mileage", "prepayment"):
            order[field] = "PRIVATE_" + field.upper() + "_SENTINEL"
        order["tags"] = [{"id": "tag-1", "label": "PRIVATE_TAG_SENTINEL"}]
        order["payments"] = [{"id": "p1", "amount": "1", "note": "PRIVATE_PAYMENT_SENTINEL"}]
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        for compact in (False, True):
            result = self.service.list_repair_orders(
                {"status": "all", "compact": compact, "redact_private": True}
            )
            self.assertNotIn("PRIVATE_", json.dumps(result, ensure_ascii=False))
            item = result["repair_orders"][0]
            for field in ("number", "date"):
                self.assertEqual(item[field], "")
            if not compact:
                for field in ("opened_at", "closed_at", "mileage"):
                    self.assertEqual(item[field], "")
                self.assertEqual(item["tags"], [])
                self.assertEqual(item["payments"], [])
            self.assertEqual(before, self.state_and_files())
        for field in ("card_id", "number"):
            result = self.service.list_repair_orders(
                {"status": "all", "redact_private": True, field: "PRIVATE_FILTER_SENTINEL"}
            )
            self.assertNotIn("PRIVATE_FILTER_SENTINEL", json.dumps(result, ensure_ascii=False))
            self.assertEqual(result["repair_orders"], [])
            self.assertEqual(before, self.state_and_files())

    def test_redacted_normal_uuid_number_and_iso_dates_remain(self):
        state = json.loads(self.state_file.read_text())
        card = next(item for item in state["cards"] if item["id"] == self.card_id)
        order = card["repair_order"]
        order.update(
            {"number": "42", "date": "2026-10-28", "opened_at": "2026-10-28T10:30:00+07:00"}
        )
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        for compact in (False, True):
            result = self.service.list_repair_orders(
                {
                    "status": "all",
                    "compact": compact,
                    "redact_private": True,
                    "card_id": self.card_id,
                    "number": "42",
                }
            )
            item = result["repair_orders"][0]
            self.assertEqual(item["card_id"], self.card_id)
            self.assertEqual(item["number"], "42")
            self.assertEqual(item["date"], "2026-10-28")
            if not compact:
                self.assertEqual(item["opened_at"], "2026-10-28T10:30:00+07:00")
            self.assertEqual(result["meta"]["applied_filters"]["card_id"], self.card_id)
            self.assertEqual(result["meta"]["applied_filters"]["number"], "42")
            self.assertEqual(before, self.state_and_files())

    def test_snapshot_normalizes_legacy_in_memory_without_persisting(self):
        state = json.loads(self.state_file.read_text())
        state["columns"].append({"bad": "legacy"})
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        cards = self.store.read_repair_order_cards_snapshot()
        self.assertTrue(any(card.id == self.card_id for card in cards))
        self.assertEqual(before, self.state_and_files())

    def test_snapshot_matches_previous_normalization_for_legacy_and_archived_orders(self):
        state = json.loads(self.state_file.read_text())
        card = next(item for item in state["cards"] if item["id"] == self.card_id)
        archived = deepcopy(card)
        archived.update(id="synthetic-archived-order", archived=True)
        archived["repair_order"] = {
            "client": "synthetic",
            "advancePayment": "10",
            "works": [{"name": "synthetic", "qty": "2", "price": "5"}],
        }
        empty = deepcopy(card)
        empty.update(id="synthetic-empty-order", repair_order={})
        state["cards"].extend([archived, empty])
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        normalize = self.store._normalize_cards

        def previous_normalization(*args, **kwargs):
            kwargs.pop("_repair_orders", None)
            return normalize(*args, **kwargs)

        with patch.object(self.store, "_normalize_cards", side_effect=previous_normalization):
            expected = self.store._build_repair_order_cards_snapshot()
        actual = self.store._build_repair_order_cards_snapshot()
        self.assertEqual(
            [card.to_storage_dict() for card in actual],
            [card.to_storage_dict() for card in expected],
        )
        self.assertEqual(before, self.state_and_files())

    def test_snapshot_does_not_overwrite_concurrent_state_replacement(self):
        state = json.loads(self.state_file.read_text())
        replacement = json.loads(self.state_file.read_text())
        next(card for card in replacement["cards"] if card["id"] == self.card_id)["title"] = (
            "CONCURRENT_UPDATE"
        )
        normalize = self.store._normalize_cards

        def replace_after_read(*args, **kwargs):
            value = normalize(*args, **kwargs)
            tmp = self.state_file.with_suffix(".concurrent")
            tmp.write_text(json.dumps(replacement), encoding="utf-8")
            tmp.replace(self.state_file)
            return value

        with patch.object(self.store, "_normalize_cards", side_effect=replace_after_read):
            cards = self.store.read_repair_order_cards_snapshot()
        self.assertEqual(
            next(c for c in cards if c.id == self.card_id).title,
            next(c for c in state["cards"] if c["id"] == self.card_id)["title"],
        )
        self.assertEqual(json.loads(self.state_file.read_text()), replacement)
        self.assertEqual(
            next(
                c for c in self.store.read_repair_order_cards_snapshot() if c.id == self.card_id
            ).title,
            "CONCURRENT_UPDATE",
        )

    def test_missing_legacy_card_identity_or_timestamps_fails_closed_without_writes(self):
        original = json.loads(self.state_file.read_text())
        for missing in ("id", "created_at", "updated_at"):
            with self.subTest(missing=missing):
                state = json.loads(json.dumps(original))
                card = next(item for item in state["cards"] if item["id"] == self.card_id)
                del card[missing]
                self.state_file.write_text(json.dumps(state), encoding="utf-8")
                before = self.state_and_files()
                for payload in (
                    {"status": "all", "redact_private": True},
                    {"status": "all", "card_id": self.card_id},
                ):
                    for _ in range(2):
                        with self.assertRaises(StateFileCorruptedError):
                            self.service.list_repair_orders(payload)
                        self.assertEqual(before, self.state_and_files())

    def test_redacted_preserves_valid_local_calendar_dates(self):
        state = json.loads(self.state_file.read_text())
        card = next(item for item in state["cards"] if item["id"] == self.card_id)
        card["repair_order"].update(
            {
                "number": "42",
                "date": "28.10.2026",
                "opened_at": "28.10.2026 10:30",
                "closed_at": "28.10.2026 11:40",
            }
        )
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        for compact in (False, True):
            result = self.service.list_repair_orders(
                {"status": "all", "compact": compact, "redact_private": True}
            )
            item = result["repair_orders"][0]
            self.assertEqual(item["date"], "28.10.2026")
            if not compact:
                self.assertEqual(item["opened_at"], "28.10.2026 10:30")
                self.assertEqual(item["closed_at"], "28.10.2026 11:40")
            self.assertEqual(before, self.state_and_files())

    def test_unrelated_legacy_card_without_identity_does_not_block_valid_order(self):
        state = json.loads(self.state_file.read_text())
        card = next(item for item in state["cards"] if item["id"] == self.card_id)
        card["repair_order"]["number"] = "42"
        state["cards"].append({"title": "Unrelated synthetic card"})
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        before = self.state_and_files()
        for payload in (
            {"status": "all"},
            {"status": "all", "card_id": self.card_id, "number": "42"},
        ):
            for _ in range(2):
                result = self.service.list_repair_orders(payload)
                self.assertEqual(
                    [item["card_id"] for item in result["repair_orders"]], [self.card_id]
                )
                self.assertEqual(result["repair_orders"][0]["number"], "42")
                self.assertEqual(before, self.state_and_files())

    def test_windows_snapshot_requires_existing_lock_without_modification(self):
        lock_path = self.state_file.with_suffix(".lock")
        before = self.state_and_files()
        lock_stat = lock_path.stat()
        with patch("minimal_kanban.storage.json_store._SNAPSHOT_REQUIRES_FILE_LOCK", True):
            result = self.service.list_repair_orders({"status": "all"})
            self.assertEqual([item["card_id"] for item in result["repair_orders"]], [self.card_id])
            self.assertEqual(before, self.state_and_files())
            self.assertEqual(lock_path.stat().st_mtime_ns, lock_stat.st_mtime_ns)
            lock_path.unlink()
            without_lock = self.state_and_files()
            with self.assertRaises(FileNotFoundError):
                self.service.list_repair_orders({"status": "all"})
            self.assertFalse(lock_path.exists())
            self.assertEqual(without_lock, self.state_and_files())

    def test_windows_snapshot_waits_for_writer_using_same_existing_lock(self):
        before = self.state_and_files()
        waiting = threading.Event()
        entered_read = threading.Event()
        finished = threading.Event()
        outcome = []
        original_read = self.store._read_state

        def observe_read(*args, **kwargs):
            entered_read.set()
            return original_read(*args, **kwargs)

        def run_read():
            waiting.set()
            try:
                outcome.append(self.service.list_repair_orders({"status": "all"}))
            except Exception as exc:
                outcome.append(exc)
            finally:
                finished.set()

        with (
            patch("minimal_kanban.storage.json_store._SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(self.store, "_read_state", side_effect=observe_read),
        ):
            with self.store._process_lock.acquire():
                worker = threading.Thread(target=run_read)
                worker.start()
                self.assertTrue(waiting.wait(2))
                self.assertFalse(entered_read.wait(0.3))
                self.assertFalse(finished.is_set())
            self.assertTrue(finished.wait(3))
            worker.join(timeout=3)
        self.assertTrue(entered_read.is_set())
        self.assertEqual(len(outcome), 1)
        if isinstance(outcome[0], Exception):
            raise outcome[0]
        self.assertEqual([item["card_id"] for item in outcome[0]["repair_orders"]], [self.card_id])
        self.assertEqual(before, self.state_and_files())

    def test_missing_state_fails_closed_without_creating_or_changing_files(self):
        self.state_file.unlink()
        before = self.state_and_files()
        for _ in range(2):
            with self.assertRaises(FileNotFoundError):
                self.service.list_repair_orders({"status": "all"})
            self.assertFalse(self.state_file.exists())
            self.assertEqual(before, self.state_and_files())
