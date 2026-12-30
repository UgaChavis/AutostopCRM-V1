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
    def test_only_verified_generation_shares_card_inputs_across_readers(self):
        from unittest.mock import patch

        from minimal_kanban.storage import readonly_context_snapshot as snapshots

        data = {"cards": [{"id": "a", "values": [1]}], "columns": [{"id": "one"}]}

        def commit(previous=None):
            payload = orjson.dumps(data)
            source = snapshots.CommittedCardSource(
                self.store, orjson.loads(payload), previous=previous
            )
            self.store._committed_card_source = (None, payload, source)
            return source

        inputs = snapshots._card_inputs
        self.enterContext(patch.object(snapshots.sys, "platform", "linux"))
        first = commit()
        with patch.object(snapshots, "_input_digest", wraps=snapshots._input_digest) as digest:
            original = inputs(self.store, first.context_state)
            self.assertIs(inputs(self.store, first.context_state), original)
            self.assertEqual(digest.call_count, 2)
            self.assertEqual(inputs(self.store, data), original)
            self.assertEqual(digest.call_count, 4)
            data["cards"][0]["values"][0] = True
            self.assertNotEqual(inputs(self.store, data), original)
            second = commit(first)
            changed = inputs(self.store, second.context_state)
            self.assertIsNotNone(changed)
            self.assertNotEqual(changed[1], original[1])
            self.assertEqual(inputs(self.store, first.context_state), original)
            data["columns"][0]["id"] = "two"
            third = commit(second)
            self.assertNotEqual(inputs(self.store, third.context_state)[0], original[0])
            with patch.object(snapshots.sys, "platform", "win32"):
                before = digest.call_count
                inputs(self.store, third.context_state)
                self.assertEqual(digest.call_count, before + 2)

    def test_search_reuses_only_the_verified_client_list_between_writes(self):
        from unittest.mock import patch

        from minimal_kanban.storage import readonly_context_snapshot as snapshots

        self.enterContext(patch.object(snapshots.sys, "platform", "linux"))
        self.service.create_client({"display_name": "Before"})
        self.service.create_card({"title": "Initial"})
        data = orjson.loads(self.state_file.read_bytes())

        def read(previous=None):
            raw = detached_context(
                orjson.dumps(data), data, previous.context_state if previous else {}
            )
            source = snapshots.CommittedCardSource(self.store, raw, previous=previous)
            with (
                patch.object(self.store, "_committed_card_source", (None, None, source)),
                patch.object(snapshots, "_input_digest", wraps=snapshots._input_digest) as digest,
            ):
                view = snapshots.build_search_snapshot(self.store, source.context_state)
            checks = sum(call.args[0] is raw["clients"] for call in digest.call_args_list)
            return source, view, checks

        first, before, checks = read()
        self.assertEqual(checks, 1)
        data["cards"][0]["title"] = "Edited"
        second, current, checks = read(first)
        self.assertEqual(checks, 0)
        self.assertEqual(current["cards"][0].title, "Edited")
        data["clients"][0]["display_name"] = "After"
        third, changed, checks = read(second)
        self.assertEqual(checks, 1)
        self.assertEqual(changed["clients"][0].display_name, "After")
        self.assertEqual(before["clients"][0].display_name, "Before")
        self.assertEqual(current["clients"][0].display_name, "Before")
        self.assertEqual(read(third)[2], 0)
        self.assertEqual(read()[2], 1)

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

    def test_only_unchanged_batches_reuse_detached_orders_and_card_views(self):
        from unittest.mock import patch

        from minimal_kanban.models import Card
        from minimal_kanban.storage import readonly_context_snapshot as snapshots

        self.enterContext(patch.object(snapshots.sys, "platform", "linux"))
        self.enterContext(
            patch.object(snapshots, "_safe_to_detach_shallow_json", return_value=True)
        )
        self.service.create_card({"title": "SYNTHETIC"})
        initial = orjson.loads(self.state_file.read_bytes())
        template = initial["cards"][0]
        initial["cards"] = [
            dict(
                template,
                id=f"card-{i}",
                position=i,
                repair_order={"number": str(i), "reason": "before"},
            )
            for i in range(129)
        ]

        # A plain card still participates in normalization and positions.
        initial["cards"][-1]["repair_order"] = {}

        def view(source, domain):
            with patch.object(self.store, "_committed_card_source", (None, None, source)):
                state = source.context_state
                if domain == "orders":
                    return self.store._build_repair_order_cards_snapshot(
                        state, detach_order_history=True
                    )
                return snapshots.build_context_snapshot(self.store, state, (domain,))["cards"]

        first = snapshots.CommittedCardSource(self.store, orjson.loads(orjson.dumps(initial)))
        domains = ("orders", "client_profile", "events")
        prior = [view(first, domain) for domain in domains]
        self.assertEqual([len(rows) for rows in prior], [128, 129, 129])
        # No ID or timestamp changes. Do not reuse the affected batch.
        initial["cards"][68]["repair_order"]["reason"] = "after"
        saved = orjson.dumps(initial)
        committed = detached_context(saved, initial, first.context_state)
        second = snapshots.CommittedCardSource(self.store, committed, previous=first)
        with (
            patch.object(self.store, "_committed_card_source", (None, None, second)),
            patch.object(snapshots, "_input_digest", wraps=snapshots._input_digest) as digest,
        ):
            inputs = snapshots._card_inputs(self.store, second.context_state)
        self.assertEqual(inputs, snapshots._card_inputs(self.store, initial))
        self.assertEqual(digest.call_count, 65)  # Columns and one changed batch.
        for index, domain in enumerate(domains):
            with (
                self.subTest(domain=domain),
                patch.object(Card, "from_dict", wraps=Card.from_dict) as parse,
            ):
                current = view(second, domain)
                self.assertEqual(parse.call_count, 64)
                self.assertIsNot(current[0], prior[index][0])
                self.assertEqual(current[68].repair_order.reason, "after")
                self.assertEqual(prior[index][68].repair_order.reason, "before")
                self.assertEqual([card.id for card in current], [card.id for card in prior[index]])
        self.assertIsNot(prior[0][0].repair_order, prior[1][0].repair_order)
        self.assertIsNot(prior[1][0].repair_order, prior[2][0].repair_order)
        # A new order on the same plain card must become visible without an ID change.
        initial["cards"][-1]["repair_order"] = {"number": "new"}
        updated = detached_context(orjson.dumps(initial), initial, second.context_state)
        saved = snapshots.CommittedCardSource(self.store, updated, previous=second)
        self.assertEqual(view(saved, "orders")[-1].repair_order.number, "new")
        initial["columns"][0]["label"] = "NEW LABEL"
        changed = detached_context(orjson.dumps(initial), initial, saved.context_state)
        third = snapshots.CommittedCardSource(self.store, changed, previous=saved)
        with patch.object(Card, "from_dict", wraps=Card.from_dict) as parse:
            view(third, "orders")
            self.assertEqual(parse.call_count, 129)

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

    def test_external_replacement_releases_the_superseded_source_for_each_projection(self):
        from unittest.mock import patch

        from minimal_kanban.storage import json_store

        self.enterContext(patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False))
        self.service.create_card({"title": "EXTERNAL_0"})
        store = self.service._store
        for index, orders in enumerate((False, True)):
            with self.subTest(orders=orders):
                store._invalidate_read_cache()
                store.read_bundle()
                previous = store._read_context_bundle_snapshot(domains=("events",))
                self.assertIsNotNone(store._committed_card_source)
                original = f"EXTERNAL_{index}"
                new = f"EXTERNAL_{index + 1}"
                temp = store._state_file.with_suffix(".replacement")
                temp.write_bytes(
                    store._state_file.read_bytes().replace(original.encode(), new.encode())
                )
                temp.replace(store._state_file)
                if orders:
                    store.read_repair_order_cards_snapshot()
                else:
                    store._read_context_bundle_snapshot(domains=("events",))
                self.assertIsNone(store._committed_card_source)
                current = store._read_context_bundle_snapshot(domains=("events",))
                self.assertEqual(previous["cards"][0].title, original)
                self.assertEqual(current["cards"][0].title, new)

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
