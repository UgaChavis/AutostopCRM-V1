from __future__ import annotations

import unittest

import orjson

from tests.source_path_support import prepend_source_path

prepend_source_path()

from minimal_kanban.storage.committed_context import detached_context
from tests.services_case import CardServiceCase


class DetachedBatchTests(unittest.TestCase):
    def test_matches_exact_bytes_reuses_unchanged_blocks_and_detaches_writer(self):
        state = dict(
            columns=[],
            clients=[{"id": "c", "nested": ["before"]}],
            cards=[{"id": i, "field": [i]} for i in range(129)],
            events=[],
            cashboxes=[],
        )
        old = orjson.loads(orjson.dumps(state))
        state["cards"][64]["field"].append("edited")
        state["clients"][0]["nested"].append("new")
        saved = orjson.dumps(state)
        current = detached_context(saved, state, old)
        self.assertIs(current["cards"][0], old["cards"][0])
        self.assertIs(current["cards"][128], old["cards"][128])
        self.assertIsNot(current["cards"][64], old["cards"][64])
        state["cards"][64]["field"].clear()
        state["clients"].clear()
        self.assertEqual(current["cards"], orjson.loads(saved)["cards"])
        self.assertEqual(current["clients"], orjson.loads(saved)["clients"])
        self.assertNotIn("cashboxes", current)
        self.assertEqual(detached_context(saved, state, old), orjson.loads(saved))

    def test_payload_fallback_on_extra_bytes_and_reordered_or_missing_rows(self):
        saved = b'{"cards":[{"id":"a"}],"clients":[]} '
        self.assertEqual(detached_context(saved, orjson.loads(saved), {}), orjson.loads(saved))
        self.assertEqual(detached_context(saved, {}, {}), orjson.loads(saved))
        for count in (0, 1, 63, 64, 65):
            state = {"cards": [{"id": i} for i in range(count)]}
            previous = {"cards": list(reversed(state["cards"]))}
            self.assertEqual(detached_context(orjson.dumps(state), state, previous), state)

    def test_event_retention_aligns_batches_but_still_checks_nested_changes(self):
        old = {"events": [{"id": str(i), "details": [i]} for i in range(130)]}
        state = orjson.loads(orjson.dumps(old))
        events = state["events"]
        del events[:2]
        events.extend([{"id": "130"}, {"id": "131"}])
        events[65]["details"].append("edited")
        saved = orjson.dumps(state)
        current = detached_context(saved, state, old)
        events[65]["details"].clear()
        self.assertEqual(current, orjson.loads(saved))
        self.assertIs(current["events"][0], old["events"][2])
        self.assertIsNot(current["events"][65], old["events"][67])


class ColdCardTests(CardServiceCase):
    def test_private_indexes_follow_verified_rows_and_retire_changed_references(self):
        from minimal_kanban.storage.readonly_context_snapshot import CommittedCardSource

        state = {"cards": [], "clients": [{"id": "A"}], "events": [{"id": "1", "card_id": "B"}]}
        first = CommittedCardSource(self.store, orjson.loads(orjson.dumps(state)))
        state["cards"].append({"id": "B"})
        snapshot = detached_context(orjson.dumps(state), state, first.context_state)
        second = CommittedCardSource(self.store, snapshot, previous=first)
        self.assertIs(second._clients, first._clients)
        self.assertIs(second._events_by_card, first._events_by_card)
        self.assertIsNot(second._contexts, first._contexts)
        state["clients"][0]["id"] = "C"
        state["events"][0]["card_id"] = "D"
        snapshot = detached_context(orjson.dumps(state), state, second.context_state)
        third = CommittedCardSource(self.store, snapshot, previous=second)
        self.assertEqual(list(third._clients), ["C"])
        self.assertEqual(list(third._events_by_card), ["D"])
        self.assertEqual(list(second._clients), ["A"])
        self.assertEqual(list(second._events_by_card), ["B"])

    def test_validated_generation_is_detached_and_replaced_on_external_change(self):
        from unittest.mock import patch

        from minimal_kanban.storage import json_store

        card_id = self.service.create_card({"title": "COLD_01"})["card"]["id"]
        store = self.service._store
        store._invalidate_read_cache()
        bundle = store.read_bundle()
        next(c for c in bundle["cards"] if c.id == card_id).title = "UNSAVED"
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False):
            self.assertEqual(
                self.service.get_card({"card_id": card_id})["card"]["title"], "COLD_01"
            )
            self.assertIsNotNone(store._committed_card_source)
            store._state_file.write_bytes(
                store._state_file.read_bytes().replace(b"COLD_01", b"COLD_02")
            )
            self.assertEqual(
                self.service.get_card({"card_id": card_id})["card"]["title"], "COLD_02"
            )

    def test_full_write_rechecks_generation_during_cold_read(self):
        from unittest.mock import patch

        from minimal_kanban.storage import json_store
        from minimal_kanban.storage.committed_context import warm_posix_card_source

        self.service.create_card({"title": "FULL_01"})
        store = self.service._store
        store.write_bundle(**store.read_bundle())
        self.assertIsNotNone(store._cold_card_signature)
        read = json_store.read_bytes_limited

        def replace_file(*args, **kwargs):
            payload = read(*args, **kwargs)
            store._state_file.write_bytes(payload.replace(b"FULL_01", b"FULL_02"))
            return payload

        with patch.object(json_store, "read_bytes_limited", side_effect=replace_file):
            warm_posix_card_source(store)
        self.assertIsNone(store._cold_card_signature)
        self.assertIsNone(store._committed_card_source)
        self.assertIn("FULL_02", [c.title for c in store.read_bundle()["cards"]])

    def test_reuse_of_unversioned_transactions_detects_in_place_changes(self):
        from minimal_kanban.models import CashTransaction

        store = self.service._store
        tx = CashTransaction("tx", "box", "income", 1, "note", "2026-01-01", "viewer", "manual")

        def serialize():
            return store._storage_payloads(
                "cash_transactions", [tx], CashTransaction.to_storage_dict
            )[0]

        first = serialize()
        self.assertIs(first, serialize())
        tx.amount_minor = True  # compares equal to 1 but would change the encoded type
        second = serialize()
        self.assertIsNot(first, second)
        self.assertIs(type(first["amount_minor"]), int)
        tx.amount_minor = 200
        tx.registration_seq = 11
        tx.note = "revised"
        self.assertEqual(serialize(), tx.to_storage_dict())
        self.assertEqual(first["note"], "note")
        self.assertNotIn("registration_seq", second)
