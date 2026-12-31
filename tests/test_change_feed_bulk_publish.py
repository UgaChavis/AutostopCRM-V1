from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

if __package__:
    from tests.source_path_support import prepend_source_path
else:
    from source_path_support import prepend_source_path

prepend_source_path()

from minimal_kanban.storage import change_feed_projection as projection
from minimal_kanban.storage.change_feed_projection import ProjectedEntity
from minimal_kanban.storage.change_feed_store import ChangeFeedStore


class ChangeFeedBulkPublishTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.feed = ChangeFeedStore(self.directory / "feed.sqlite3")
        self.addCleanup(self.feed.close)
        self.feed.initialize_baseline([])

    @staticmethod
    def event(identity: str) -> dict:
        return {
            "source_event_id": identity,
            "occurred_at": "2026-01-01T00:00:00Z",
            "action": "card_updated",
            "entity_type": "card",
            "entity_id": identity,
            "change_type": "update",
            "tombstone": False,
            "correlation_ref": "",
            "idempotency_ref": "",
            "producer": "state_projection",
        }

    def stage(self, identities: tuple[str, ...]) -> None:
        baseline = self.snapshot(self.feed)
        self.baseline_entities = baseline["entity_state"]
        self.baseline_sources = baseline["source_state"]
        with self.feed._transaction(immediate=True) as connection:
            for identity in ("seen-retained", "seen-compacted"):
                self.feed._publish_event(connection, self.event(identity))
            connection.execute("DELETE FROM events WHERE source_event_id = 'seen-compacted'")
            self.feed._set_metadata(connection, "high_water", "7")
            self.feed._set_metadata(connection, "pending_fingerprint", "target")
            self.feed._set_metadata(connection, "committed_fingerprint", "before")
            for ordinal, identity in enumerate(identities):
                self.feed._insert_pending_event(
                    connection,
                    ordinal=ordinal * 3,
                    state_fingerprint="target",
                    event=self.event(identity),
                )
            connection.executemany(
                "INSERT INTO entity_state VALUES ('card', ?, 'old', 'route', 'active')",
                (("update",), ("delete",), ("foreign",)),
            )
            connection.executemany(
                "INSERT INTO pending_entity_changes VALUES (?, 'card', ?, ?, 'new', 'changed', 'active')",
                (
                    ("target", "update", "upsert"),
                    ("target", "delete", "delete"),
                    ("other", "foreign", "upsert"),
                    ("target", "new", "upsert"),
                ),
            )
            connection.executemany(
                "INSERT INTO source_state VALUES ('card', ?, 'old')",
                (("update",), ("delete",)),
            )
            connection.executemany(
                "INSERT INTO pending_source_changes VALUES ('card', ?, ?, 'new')",
                (("update", "upsert"), ("delete", "delete"), ("new", "upsert")),
            )
        self.feed._prepared_sources = ("target", {("card", "update"): "new"})
        self.feed._seen_baseline_cache = (("before", "7"), {"seen-retained", "seen-compacted"})

    @staticmethod
    def snapshot(feed: ChangeFeedStore) -> dict:
        with feed._connection() as connection:
            return {
                table: sorted(tuple(row) for row in connection.execute(f"SELECT * FROM {table}"))
                for table in (
                    "metadata",
                    "events",
                    "seen_sources",
                    "pending_events",
                    "entity_state",
                    "pending_entity_changes",
                    "source_state",
                    "pending_source_changes",
                )
            }

    def assert_applied_changes(self) -> None:
        state = self.snapshot(self.feed)
        self.assertEqual(
            sorted(
                [
                    *self.baseline_entities,
                    ("card", "foreign", "old", "route", "active"),
                    ("card", "new", "new", "changed", "active"),
                    ("card", "update", "new", "changed", "active"),
                ]
            ),
            state["entity_state"],
        )
        self.assertEqual(
            sorted([*self.baseline_sources, ("card", "new", "new"), ("card", "update", "new")]),
            state["source_state"],
        )
        for table in ("pending_events", "pending_entity_changes", "pending_source_changes"):
            self.assertEqual([], state[table], table)
        self.assertIn(("seen-compacted", None), state["seen_sources"])
        self.assertIn(("committed_fingerprint", "target"), state["metadata"])

    def test_projection_keeps_the_stored_json_format_and_source_fields(self) -> None:
        nested = {"кириллица": ["e\u0301", "💡", "\n", 1e-8, 2**70, False, None]}
        client = {"updated_at": "stamp", "meta": nested, "id": "c1", "vehicles": []}
        expected = json.dumps(
            {"id": "c1", "meta": nested}, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        entity = projection.project_crm_state({"clients": [client]})[("client", "c1")]
        self.assertEqual(entity.digest, hashlib.sha256(expected).hexdigest())
        self.assertEqual(client["updated_at"], "stamp")
        self.assertEqual(client["vehicles"], [])
        self.assertEqual(projection._without({1: "x", "id": "y"}, "id"), {"1": "x"})
        with self.assertRaises(ValueError):
            projection._digest({"value": float("nan")})

    def test_empty_nested_values_do_not_create_phantom_card_entities(self) -> None:
        profile = {"status": "set", "data": [None, "", False, 0, -0.0, {"payment_method": "cash"}]}
        card = {"id": "a", "vehicle_profile": profile, "repair_order": {"works": []}}
        state = {"cards": [card]}
        for value in (None, 0, "", False, True, 1, -0.5, "0", " "):
            with self.subTest(value=value):
                profile["data"][-1]["note"] = value
                entities = projection.project_crm_state(state)
                self.assertEqual(("vehicle_profile", "a") in entities, bool(value))
                self.assertNotIn(("repair_order", "a"), entities)

    def test_projection_reuses_empty_and_index_routes_without_sharing_content(self) -> None:
        state = {
            "clients": [
                {"id": f"c{i}", "vehicles": [{"id": "v1", "year": str(i)}, {"id": "v2"}]}
                for i in range(32)
            ],
            "settings": {"title": "Board"},
        }
        digest = projection._digest
        with patch.object(projection, "_digest", wraps=digest) as calls:
            entities = projection.project_crm_state(state)
        repeated = [
            call.args[0]
            for call in calls.call_args_list
            if call.args[0] in ({}, {"index": 0}, {"index": 1})
        ]
        self.assertLessEqual(len(repeated), 3)
        for i, client in enumerate(state["clients"]):
            self.assertEqual(entities[("client", f"c{i}")].routing_digest, digest({}))
            for index, vehicle in enumerate(client["vehicles"]):
                entity = entities[("client_vehicle", f"c{i}:vehicle:v{index + 1}")]
                self.assertEqual(entity.routing_digest, digest({"index": index}))
                self.assertEqual(entity.digest, digest(vehicle))

    def test_staging_keeps_audit_covered_changes_and_updates_only_modified_entities(self) -> None:
        prior = {"clients": [{"id": name} for name in ("same", "removed", "covered")]}
        self.feed.reconcile_state("one", [], state=prior)
        current = {"clients": [{"id": "created"}, {"id": "covered", "name": "new"}, {"id": "same"}]}
        with self.feed._transaction(immediate=True) as connection:
            ordinal = self.feed._stage_entity_changes(
                connection,
                state_fingerprint="two",
                transition_id="transition",
                state=current,
                audit_covered_entities={("client", "covered"): {"update"}},
                ordinal=0,
                incremental=False,
            )
            self.assertEqual(ordinal, 2)
            self.assertEqual(
                [
                    tuple(row)
                    for row in connection.execute(
                        "SELECT entity_id, operation FROM pending_entity_changes ORDER BY entity_id"
                    )
                ],
                [("covered", "upsert"), ("created", "upsert"), ("removed", "delete")],
            )
            self.assertEqual(
                [
                    tuple(row)
                    for row in connection.execute(
                        "SELECT entity_id, change_type FROM pending_events ORDER BY ordinal"
                    )
                ],
                [("created", "create"), ("removed", "delete")],
            )

    def test_order_deduplication_cache_keys_and_reference_recovery_are_equivalent(self) -> None:
        identities = ("new-z", "seen-compacted", "new-a", "seen-retained")
        self.stage(identities)
        reference_path = self.directory / "reference.sqlite3"
        with (
            closing(sqlite3.connect(self.feed.path)) as source,
            closing(sqlite3.connect(reference_path)) as destination,
        ):
            source.backup(destination)
        reference = ChangeFeedStore(reference_path)
        self.addCleanup(reference.close)
        reference.reconcile_state("target", [])

        self.assertEqual(2, self.feed.commit_state_write("target"))
        self.assertEqual(0, self.feed.commit_state_write("target"))
        self.assertEqual(self.snapshot(reference), self.snapshot(self.feed))
        rows = self.feed.raw_events_for_test()
        self.assertEqual([1, 8, 9], [row["sequence"] for row in rows])
        self.assertEqual(["seen-retained", "new-z", "new-a"], [row["event_id"] for row in rows])
        self.assert_applied_changes()
        self.assertIs(self.feed._source_baseline_cache, self.feed._prepared_sources)
        self.assertEqual((("target", "9"), set(identities)), self.feed._seen_baseline_cache)

    def test_empty_and_already_seen_batches_still_apply_state_without_allocating_sequences(
        self,
    ) -> None:
        for identities in ((), ("seen-compacted", "seen-retained")):
            with self.subTest(identities=identities):
                self.feed = ChangeFeedStore(self.directory / f"empty-{len(identities)}.sqlite3")
                self.feed.initialize_baseline([])
                self.stage(identities)
                self.assertEqual(0, self.feed.commit_state_write("target"))
                self.assertEqual(0, self.feed.commit_state_write("target"))
                self.assert_applied_changes()
                self.assertEqual(("target", "7"), self.feed._seen_baseline_cache[0])
                self.assertEqual([1], [row["sequence"] for row in self.feed.raw_events_for_test()])

    def test_fingerprint_mismatch_leaves_pending_and_published_state_untouched(self) -> None:
        self.stage(("new-z", "new-a"))
        before = self.snapshot(self.feed)
        caches = (self.feed._source_baseline_cache, self.feed._seen_baseline_cache)
        with self.assertRaisesRegex(RuntimeError, "fingerprint"):
            self.feed.commit_state_write("wrong")
        self.assertEqual(before, self.snapshot(self.feed))
        self.assertEqual(caches, (self.feed._source_baseline_cache, self.feed._seen_baseline_cache))

    def test_interrupted_reconciliation_does_not_cache_uncommitted_sources(self) -> None:
        initial = {"cards": [{"id": "one", "title": "A", "updated_at": "1"}]}
        updated = {"cards": [{"id": "one", "title": "B", "updated_at": "2"}]}
        hints = projection.project_crm_source_signatures(updated)
        self.feed.reconcile_state("a", [], state=initial)
        self.feed.prepare_state_write("b", [], state=updated, source_signatures=hints)
        self.feed.close()

        with closing(ChangeFeedStore(self.feed.path)) as recovered:
            with (
                patch.object(recovered, "_status", side_effect=OSError("interrupted")),
                self.assertRaisesRegex(OSError, "interrupted"),
            ):
                recovered.reconcile_state("b", [], state=updated)
            self.assertTrue(recovered.has_pending_state_write())
            # The file was restored to A. A fresh A -> B write must still publish B.
            recovered.reconcile_state("a", [], state=initial)
            recovered.prepare_state_write("b", [], state=updated, source_signatures=hints)
            recovered.commit_state_write("b")
            rows = recovered.raw_events_for_test()
            self.assertEqual([row["change_type"] for row in rows], ["create", "update"])
            recovered.reconcile_state("b", [], state=updated)
            self.assertEqual(rows, recovered.raw_events_for_test())

    def test_repeated_state_cycle_survives_recovery_without_republishing_audit(self) -> None:
        events = [{"id": "once", "entity_type": "card", "entity_id": "other"}]
        for step, key in enumerate(("a", "b", "a", "b", "a", "b")):
            state = {"cards": [{"id": "cycle", "title": key, "updated_at": key}]}
            if step < 4:
                self.feed.prepare_state_write(key, events, state=state)
                if step != 2:
                    self.feed.commit_state_write(key)
                else:
                    self.feed.close()
                    self.feed = ChangeFeedStore(self.feed.path)
                    self.addCleanup(self.feed.close)
            self.feed.reconcile_state(key, events, state=state)
            self.feed.reconcile_state(key, events, state=state)
        rows = self.feed.raw_events_for_test()
        self.assertEqual(1, sum(row["event_id"] == "once" for row in rows))
        changes = [row for row in rows if row["entity_id"] == "cycle"]
        self.assertEqual(["create"] + ["update"] * 5, [r["change_type"] for r in changes])
        for field in ("event_id", "correlation_ref", "idempotency_ref"):
            self.assertEqual(6, len({r[field] for r in changes}), field)

    def test_external_producer_between_prepare_and_commit_preserves_all_sequences(self) -> None:
        self.stage(("new-z", "new-a"))
        external = ChangeFeedStore(self.feed.path)
        external.initialize_external_projection("files", {})
        key = ("shared_file", "file-1")
        external.reconcile_external_projection(
            "files", {key: ProjectedEntity(*key, "first", "route", "active")}
        )
        self.assertEqual(2, self.feed.commit_state_write("target"))
        external.reconcile_external_projection(
            "files", {key: ProjectedEntity(*key, "second", "route", "active")}
        )
        rows = self.feed.raw_events_for_test()
        self.assertEqual([1, 8, 9, 10, 11], [row["sequence"] for row in rows])
        self.assertEqual(["new-z", "new-a"], [row["event_id"] for row in rows[2:4]])
        self.assertEqual(["files", "files"], [rows[1]["producer"], rows[4]["producer"]])
        self.assertEqual(("target", "10"), self.feed._seen_baseline_cache[0])

    def test_sqlite_trigger_failure_after_inserts_rolls_back_and_restarts_safely(self) -> None:
        self.stage(("new-z", "new-a"))
        with self.feed._connection() as connection:
            connection.execute(
                """CREATE TRIGGER fail_after_seen_insert AFTER INSERT ON seen_sources
                   WHEN NEW.source_event_id = 'new-a'
                   BEGIN SELECT RAISE(ABORT, 'synthetic publish failure'); END"""
            )
        before = self.snapshot(self.feed)
        caches = (self.feed._source_baseline_cache, self.feed._seen_baseline_cache)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "synthetic publish failure"):
            self.feed.commit_state_write("target")
        self.assertEqual(before, self.snapshot(self.feed))
        self.assertEqual(caches, (self.feed._source_baseline_cache, self.feed._seen_baseline_cache))
        with self.feed._connection() as connection:
            connection.execute("DROP TRIGGER fail_after_seen_insert")
        self.feed = ChangeFeedStore(self.feed.path)
        self.feed.reconcile_state("target", [])
        self.assert_applied_changes()
        self.assertEqual([1, 8, 9], [row["sequence"] for row in self.feed.raw_events_for_test()])
        self.assertEqual(0, self.feed.commit_state_write("target"))

    def test_large_publish_cache_is_local_to_the_writer(self) -> None:
        self.stage(tuple(f"new-{index}" for index in range(256)))
        apply_changes = self.feed._apply_pending_source_changes
        observed = []

        def record_cache(connection):
            observed.append(connection.execute("PRAGMA cache_size").fetchone()[0])
            apply_changes(connection)

        with self.feed._connection() as reader:
            before = reader.execute("PRAGMA cache_size").fetchone()[0]
            with patch.object(self.feed, "_apply_pending_source_changes", record_cache):
                self.assertEqual(256, self.feed.commit_state_write("target"))
            self.assertEqual([-16384], observed)
            self.assertEqual(before, reader.execute("PRAGMA cache_size").fetchone()[0])
        with self.feed._connection() as fresh:
            self.assertEqual(before, fresh.execute("PRAGMA cache_size").fetchone()[0])

    def test_large_pending_batch_has_bounded_sql_and_unchanged_transaction_mode(self) -> None:
        identities = tuple(f"new-{index:03}" for index in reversed(range(310)))
        self.stage(identities)
        with self.feed._transaction(immediate=True) as connection:
            connection.executemany(
                "INSERT INTO pending_entity_changes VALUES ('target', 'card', ?, 'upsert', 'new', 'route', 'active')",
                ((identity,) for identity in identities),
            )
            connection.executemany(
                "INSERT INTO pending_source_changes VALUES ('card', ?, 'upsert', 'new')",
                ((identity,) for identity in identities),
            )
        statements = []
        connections = []
        original_connect = self.feed._connect

        def traced_connect(*, durable=True):
            connection = original_connect(durable=durable)
            connections.append((durable, connection.execute("PRAGMA synchronous").fetchone()[0]))
            connection.set_trace_callback(statements.append)
            return connection

        with patch.object(self.feed, "_connect", side_effect=traced_connect):
            self.assertEqual(310, self.feed.commit_state_write("target"))
        self.assertEqual([(False, 1)], connections)
        self.assertEqual("BEGIN IMMEDIATE", statements[0])
        self.assertEqual(1, statements.count("BEGIN IMMEDIATE"))
        self.assertEqual(1, statements.count("COMMIT"))
        # On Linux the writer advances the WAL read mark so that the next
        # read-only request does not have to modify the shared-memory file.
        after_commit = ["SELECT 1 FROM sqlite_schema LIMIT 1"] if sys.platform == "linux" else []
        self.assertEqual(["COMMIT", *after_commit], statements[statements.index("COMMIT") :])
        self.assertLessEqual(len(statements), 24, "SQL calls must not grow per pending event")
        rows = self.feed.raw_events_for_test()[1:]
        self.assertEqual(list(identities), [row["event_id"] for row in rows])
        self.assertEqual(list(range(8, 318)), [row["sequence"] for row in rows])

    def test_prepare_queries_only_the_current_audit_window_and_rechecks_evicted_ids(self) -> None:
        events = [{"id": f"active-{i}"} for i in range(1200)]
        with self.feed._transaction(immediate=True) as connection:
            connection.executemany(
                "INSERT INTO seen_sources(source_event_id, sequence) VALUES (?, NULL)",
                ((f"unrelated-{i}",) for i in range(8000)),
            )
            connection.executemany(
                "INSERT INTO seen_sources(source_event_id, sequence) VALUES (?, NULL)",
                ((event["id"],) for event in events),
            )
            statements = []
            connection.set_trace_callback(statements.append)
            unseen = self.feed._compact_unseen_events(
                connection, [{"id": " first "}, *events, {"id": "first"}, {"id": "last"}]
            )
        self.assertEqual(["first", "last"], [event["source_event_id"] for event in unseen])
        lookups = [statement for statement in statements if "FROM seen_sources" in statement]
        self.assertTrue(lookups)
        self.assertLessEqual(len(lookups), 6)
        with self.feed._connection() as connection:
            returned = [row[0] for statement in lookups for row in connection.execute(statement)]
        self.assertCountEqual(["first", "last"], returned)
        self.assertEqual({event["id"] for event in events}, self.feed._seen_baseline_cache[1])

        self.assertEqual(1, self.feed.prepare_state_write("one", [{"id": "first"}]))
        self.assertEqual(1, self.feed.commit_state_write("one"))
        self.assertEqual({"first"}, self.feed._seen_baseline_cache[1])
        self.assertEqual(0, self.feed.prepare_state_write("two", [events[-1], {"id": "first"}]))
        self.assertEqual(0, self.feed.commit_state_write("two"))
        self.assertEqual(["first"], [row["event_id"] for row in self.feed.raw_events_for_test()])

    def test_prepare_after_abort_and_external_change_does_not_skip_unpublished_events(self) -> None:
        events = [None, {}, {"id": "new"}, {"id": " new\t"}, {"id": "other"}]
        self.assertEqual(2, self.feed.prepare_state_write("aborted", events))
        self.feed.abort_state_write("aborted")
        with self.feed._transaction(immediate=True) as connection:
            self.feed._publish_event(connection, self.event("other"))
        self.assertEqual(1, self.feed.prepare_state_write("retry", events))
        self.assertEqual(1, self.feed.commit_state_write("retry"))
        self.assertEqual(
            [(1, "other"), (2, "new")],
            [(row["sequence"], row["event_id"]) for row in self.feed.raw_events_for_test()],
        )


if __name__ == "__main__":
    unittest.main()
