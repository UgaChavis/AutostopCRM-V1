from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import tempfile
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import copy
from pathlib import Path
from threading import Event
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.logging_setup import close_logger  # noqa: E402
from minimal_kanban.services import board_watch  # noqa: E402
from minimal_kanban.services import snapshot_service as snapshot_service_module  # noqa: E402
from minimal_kanban.services.card_service import CardService  # noqa: E402
from minimal_kanban.services.errors import ServiceError  # noqa: E402
from minimal_kanban.services.snapshot_cache import (  # noqa: E402
    SNAPSHOT_CACHE_MAX_ENTRIES,
    PreparedSnapshotData,
    SnapshotResponseCache,
    build_snapshot_revision,
)
from minimal_kanban.storage import json_store  # noqa: E402
from minimal_kanban.storage.json_store import JsonStore, StateWriteConflictError  # noqa: E402


class SnapshotCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.base_dir = Path(self.temp_dir.name)
        self.state_file = self.base_dir / "state.json"
        self.logger = logging.getLogger(f"test.snapshot_cache.{self._testMethodName}")
        close_logger(self.logger)
        self.addCleanup(close_logger, self.logger)
        self.logger.addHandler(logging.NullHandler())
        self.logger.propagate = False
        self.store = JsonStore(state_file=self.state_file, logger=self.logger)
        self.service = CardService(
            self.store,
            self.logger,
            attachments_dir=self.base_dir / "attachments",
            repair_orders_dir=self.base_dir / "repair-orders",
        )
        self.snapshot_service = self.service._snapshot_service

    @staticmethod
    def _compact_view(*, actor_name: str = "ALICE") -> dict[str, object]:
        return {
            "actor_name": actor_name,
            "compact": True,
            "include_archive": False,
        }

    def _create_card(self, *, title: str = "Snapshot cache card") -> str:
        result = self.service.create_card(
            {
                "title": title,
                "deadline": {"hours": 2},
                "actor_name": "ALICE",
            }
        )
        return str(result["card"]["id"])

    @contextmanager
    def _external_state_with_new_ctime(self, payload: bytes) -> Iterator[None]:
        with self.store._process_lock.acquire(existing_only=True):
            before = self.state_file.stat()
            self.assertEqual(len(payload), before.st_size)
            self.assertNotEqual(payload, self.state_file.read_bytes())
            self.state_file.write_bytes(payload)
            os.utime(self.state_file, ns=(before.st_atime_ns, before.st_mtime_ns))
            after = self.state_file.stat()
        self.assertEqual(
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns),
        )
        stat_file = Path.stat

        def stat_with_new_ctime(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            info = stat_file(path, follow_symlinks=follow_symlinks)
            if path != self.state_file:
                return info
            # Hold the supplied ctime independent of filesystem timestamp granularity.
            return os.stat_result(
                info,
                {
                    "st_atime_ns": info.st_atime_ns,
                    "st_mtime_ns": info.st_mtime_ns,
                    "st_ctime_ns": before.st_ctime_ns + 1,
                },
            )

        with patch.object(Path, "stat", stat_with_new_ctime):
            yield

    def test_compact_board_excludes_payroll_history_without_changing_reports(self) -> None:
        employee = self.service.save_employee({"name": "Board test", "salary_mode": "none"})[
            "employee"
        ]
        view = self._compact_view()
        before = self.service.get_board_revision(view)["revision"]
        self.service.create_employee_shift_accrual(
            {
                "employee_id": employee["id"],
                "amount_minor": 12345,
                "created_at": "2026-11-20T12:00:00+07:00",
            }
        )
        full = self.service.get_board_snapshot(dict(view, compact=False))
        self.assertEqual(len(full["settings"]["employee_shift_accruals"]), 1)
        board = self.service.get_board_snapshot(view)
        self.assertEqual(board["settings"]["employees"], full["settings"]["employees"])
        for key in (
            "employee_shift_accruals",
            "employee_repair_order_accruals",
            "employee_salary_balance_resets",
        ):
            self.assertNotIn(key, board["settings"])
        self.assertEqual(before, board["meta"]["revision"])
        self.assertEqual(before, self.service.get_board_revision(view)["revision"])
        report = self.service.get_employee_salary_report(
            {"employee_id": employee["id"], "month": "2026-11"}
        )
        self.assertEqual(report["totals"]["shift_accrual_total_minor"], 12345)

    def test_revision_encodes_large_views_in_batches_without_changing_the_digest(self):
        self._create_card()
        template = self.store.read_bundle()["cards"][0]
        viewer = "  ALICE "
        rows = []
        for i in range(131):
            card = copy(template)
            card.id = f"тест-{i}"
            card.seen_by_users = {"ALICE": card.updated_at} if i % 2 else {}
            rows.append(card)

        def project(row):
            return {"id": row["id"], "nested": [[[{"flag": True}]]], "amount": float("nan")}

        counts = {card.id: i for i, card in enumerate(rows)}

        def signature(card):
            return {
                "card": project(card.to_storage_dict()),
                "events_count": counts[card.id],
                "viewer_seen_at": card.seen_by_users.get("ALICE", ""),
                "has_unseen_update": card.has_unseen_update_for(viewer),
            }

        options = dict(
            columns=[],
            stickies=[],
            settings={"note": 'Проверка "}],[', "values": [1, float("inf")]},
            viewer_username=viewer,
            compact_cards=True,
            include_archive=True,
            archive_limit=150,
        )
        for split in (0, 32, 65, len(rows)):
            cards, archive = rows[:split], rows[split:]
            whole = snapshot_service_module._json_dumps(
                dict(
                    options,
                    cards=list(map(signature, cards)),
                    archive=list(map(signature, archive)),
                ),
                sort_keys=True,
                separators=(",", ":"),
            )
            lengths = []

            def dumps(value, **kwargs):
                part = snapshot_service_module._json_dumps(value, **kwargs)
                lengths.append(len(part))
                return part

            actual = build_snapshot_revision(
                **options,
                cards=cards,
                archive=archive,
                event_counts=counts,
                card_projection=project,
                json_dumps=dumps,
            )
            expected = hashlib.sha1(whole.encode(), usedforsecurity=False).hexdigest()
            self.assertEqual(actual, expected)
            self.assertLess(max(lengths), len(whole) // 2)

    def test_repeated_revision_uses_cached_revision(self) -> None:
        view = self._compact_view()

        with patch.object(
            self.snapshot_service,
            "_snapshot_revision",
            wraps=self.snapshot_service._snapshot_revision,
        ) as build_revision:
            first = self.service.get_board_revision(view)
            second = self.service.get_board_revision(view)

        self.assertEqual(first["revision"], second["revision"])
        self.assertEqual(build_revision.call_count, 1)

    def test_revision_watch_yields_to_business_writes_and_returns_new_view(self):
        view = self._compact_view()
        revision = self.service.get_board_revision(view)["revision"]
        waiting = Event()
        resume = Event()

        def pause(_):
            waiting.set()
            self.assertTrue(resume.wait(5))

        with (
            patch.object(board_watch.time, "sleep", side_effect=pause),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            pending = pool.submit(
                self.service.get_board_revision, dict(view, wait_revision=revision)
            )
            try:
                self.assertTrue(waiting.wait(5))
                self._create_card()
            finally:
                resume.set()
            result = pending.result(timeout=5)
        self.assertTrue(result["meta"]["watch_supported"])
        self.assertNotEqual(result["revision"], revision)
        self.assertEqual(result["revision"], self.service.get_board_revision(view)["revision"])

    def test_revision_watch_timeout_capacity_and_stale_version(self):
        view = self._compact_view()
        revision = self.service.get_board_revision(view)["revision"]
        watching = dict(view, wait_revision=revision)
        with patch.object(board_watch, "_BOARD_WAIT_SECONDS", 0):
            result = self.service.get_board_revision(watching)
            self.assertEqual(result["revision"], revision)
            self.assertTrue(result["meta"]["watch_supported"])
            with patch.object(board_watch._BOARD_WAITERS, "acquire", return_value=False):
                full = self.service.get_board_revision(watching)
                self.assertNotIn("watch_supported", full["meta"])
                stale = self.service.get_board_revision(dict(view, wait_revision="old"))
                self.assertEqual(stale["revision"], revision)
        self.assertNotIn("watch_supported", self.service.get_board_revision(view)["meta"])

    def test_cold_snapshot_counts_events_once_and_matches_revision_only_read(self) -> None:
        for state in ("empty", "active", "archived"):
            if state == "active":
                card_id = self._create_card()
            elif state == "archived":
                self.service.archive_card(
                    {
                        "expected_updated_at": self.service.get_card({"card_id": card_id})["card"][
                            "updated_at"
                        ],
                        "card_id": card_id,
                        "actor_name": "ALICE",
                    }
                )
            for compact in (False, True):
                for include_archive in (False, True):
                    with self.subTest(
                        state=state, compact=compact, include_archive=include_archive
                    ):
                        view = {
                            "actor_name": "ALICE",
                            "compact": compact,
                            "include_archive": include_archive,
                        }
                        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
                        with patch.object(
                            snapshot_service_module,
                            "_event_counts",
                            wraps=snapshot_service_module._event_counts,
                        ) as count_events:
                            snapshot = self.service.get_board_snapshot(view)
                        expected_passes = int(bool(snapshot["cards"] or snapshot["archive"]))
                        self.assertEqual(count_events.call_count, expected_passes)
                        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
                        revision = self.service.get_board_revision(view)
                        self.assertEqual(snapshot["meta"]["revision"], revision["revision"])

    def test_repeated_revision_skips_board_projection_on_cache_hit(self) -> None:
        view = {
            "actor_name": "ALICE",
            "compact": True,
            "include_archive": True,
            "archive_limit": 10,
        }

        with (
            patch.object(
                self.snapshot_service,
                "_visible_cards",
                wraps=self.snapshot_service._visible_cards,
            ) as visible_cards,
            patch.object(
                self.snapshot_service,
                "_archived_cards",
                wraps=self.snapshot_service._archived_cards,
            ) as archived_cards,
            patch.object(
                self.snapshot_service,
                "_stickies",
                wraps=self.snapshot_service._stickies,
            ) as stickies,
        ):
            first = self.service.get_board_revision(view)
            second = self.service.get_board_revision(view)

        self.assertEqual(first["revision"], second["revision"])
        self.assertEqual(visible_cards.call_count, 1)
        self.assertEqual(archived_cards.call_count, 1)
        self.assertEqual(stickies.call_count, 1)

    def test_warm_revision_reads_current_file_while_writer_holds_both_locks(self) -> None:
        view = self._compact_view()
        self._create_card()
        started, release = Event(), Event()

        def write():
            with self.service._lock, self.store._lock:
                started.set()
                if not release.wait(5):
                    raise TimeoutError("Synthetic writer was not released")
                self._create_card(title="Published after the wait")

        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            before = self.service.get_board_revision(view)
            writer = pool.submit(write)
            try:
                self.assertTrue(started.wait(2))
                during = pool.submit(self.service.get_board_revision, view).result(timeout=2)
            finally:
                release.set()
            writer.result(timeout=5)
            after = self.service.get_board_revision(view)

        self.assertEqual(during["revision"], before["revision"])
        self.assertEqual(during["counts"], before["counts"])
        self.assertNotEqual(after["revision"], before["revision"])
        self.assertEqual(after["counts"]["cards"], 2)

    @unittest.skipIf(sys.platform == "win32", "POSIX cached revision only")
    def test_revision_uses_cashbox_handoff_published_during_file_check(self) -> None:
        self._create_card(title="Before")
        view = self._compact_view()
        before = self.service.get_board_revision(view)
        original = self.state_file.read_bytes()
        external = original.replace(b'"title":"Before"', b'"title":"After!"').replace(
            b'"column":"inbox"', b'"column":"bogus"'
        )
        self.assertNotEqual(external, original)
        replacement = self.state_file.with_suffix(".external")
        replacement.write_bytes(external)
        stat_signature = self.store._state_signature
        published = False

        def stat_with_handoff():
            nonlocal published
            signature = stat_signature()
            if not published:
                published = True
                replacement.replace(self.state_file)
                self.store.read_cashbox_references()
            return signature

        with patch.object(self.store, "_state_signature", side_effect=stat_with_handoff):
            after = self.service.get_board_revision(view)

        self.assertNotEqual(after["revision"], before["revision"])
        card = json.loads(self.state_file.read_bytes())["cards"][0]
        self.assertEqual((card["title"], card["column"]), ("After!", "inbox"))

    def _external_title_change(self) -> tuple[JsonStore, Path]:
        self._create_card(title="Before")
        replacement = self.state_file.with_suffix(".external")
        raw = self.state_file.read_bytes()
        edited = raw.replace(b'"title":"Before"', b'"title":"After!"')
        self.assertNotEqual(edited, raw)
        replacement.write_bytes(edited)
        return JsonStore(self.state_file, self.logger), replacement

    def test_cold_read_does_not_cache_old_data_under_replacement_signature(self):
        store, replacement = self._external_title_change()
        normalize = store._normalize_clients

        def replace_during_normalization(state):
            result = normalize(state)
            replacement.replace(self.state_file)
            return result

        with patch.object(store, "_normalize_clients", side_effect=replace_during_normalization):
            bundle, signature = store.read_bundle_with_signature()
        self.assertEqual(bundle["cards"][0].title, "Before")
        self.assertNotEqual(signature, store._bundle_signature())
        self.assertEqual(store.read_bundle()["cards"][0].title, "After!")
        self.assertEqual(
            JsonStore(self.state_file, self.logger).read_bundle()["cards"][0].title, "After!"
        )

    def test_feed_does_not_tag_old_projection_with_replacement_bytes(self):
        store, replacement = self._external_title_change()
        before = len(store.change_feed_store.raw_events_for_test())
        read = json_store.read_bytes_limited

        def replace_after_read(*args, **kwargs):
            raw = read(*args, **kwargs)
            if replacement.exists():
                replacement.replace(self.state_file)
            return raw

        with patch.object(
            json_store, "read_bytes_limited", side_effect=replace_after_read
        ) as reads:
            store.reconcile_change_feed()
        self.assertEqual(reads.call_count, 1)
        store.reconcile_change_feed()
        self.assertEqual(len(store.change_feed_store.raw_events_for_test()), before + 1)
        JsonStore(self.state_file, self.logger).reconcile_change_feed()
        self.assertEqual(len(store.change_feed_store.raw_events_for_test()), before + 1)

    def test_repair_does_not_overwrite_same_metadata_replacement(self):
        store, replacement = self._external_title_change()
        raw = self.state_file.read_bytes()
        legacy = raw.replace(b'"column":"inbox"', b'"column":"bogus"')
        self.assertNotEqual(raw, legacy)
        self.state_file.write_bytes(legacy)
        signature = store._state_signature()
        normalize = store._normalize_clients

        def replace_before_repair(state):
            result = normalize(state)
            if replacement.exists():
                replacement.replace(self.state_file)
            return result

        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(store, "_state_signature", return_value=signature),
            patch.object(store, "_normalize_clients", side_effect=replace_before_repair),
        ):
            self.assertEqual(store.read_bundle()["cards"][0].title, "After!")
        self.assertFalse(store.change_feed_store.has_pending_state_write())
        self.assertEqual(store.read_bundle()["cards"][0].title, "After!")

    def test_read_retries_a_repair_conflict_only_once(self):
        store, replacement = self._external_title_change()
        legacy = self.state_file.read_bytes().replace(b'"column":"inbox"', b'"column":"bogus"')
        self.state_file.write_bytes(legacy)
        normalize = store._normalize_clients

        def replace_every_time(state):
            result = normalize(state)
            replacement.write_bytes(legacy)
            replacement.replace(self.state_file)
            return result

        with (
            patch.object(store, "_normalize_clients", side_effect=replace_every_time) as calls,
            self.assertRaises(StateWriteConflictError),
        ):
            store.read_bundle()
        self.assertEqual(calls.call_count, 2)
        self.assertFalse(store.change_feed_store.has_pending_state_write())
        self.assertEqual(self.state_file.read_bytes(), legacy)

    def test_replacement_during_temp_write_preserves_external_state_and_aborts_outbox(self):
        store, replacement = self._external_title_change()
        service = CardService(store, self.logger)
        store.read_bundle()
        write = json_store.write_synced_temp_file

        def replace_after_temp_write(*args, **kwargs):
            write(*args, **kwargs)
            replacement.replace(self.state_file)

        with (
            patch.object(
                json_store, "write_synced_temp_file", side_effect=replace_after_temp_write
            ),
            self.assertRaises(ServiceError) as changed,
        ):
            service.create_client({"display_name": "Independent client"})
        self.assertEqual(
            (changed.exception.status_code, changed.exception.code), (409, "state_write_conflict")
        )
        self.assertFalse(store.change_feed_store.has_pending_state_write())
        bundle = store.read_bundle()
        self.assertEqual(bundle["cards"][0].title, "After!")
        self.assertEqual(bundle["clients"], [])

    def test_same_size_replacement_after_commit_cannot_poison_the_next_read(self):
        self._create_card(title="Before")
        store = JsonStore(self.state_file, self.logger)
        service = CardService(store, self.logger)
        store.read_bundle()
        sync = json_store.sync_directory

        def replace_after_sync(parent):
            sync(parent)
            raw = self.state_file.read_bytes()
            edited = raw.replace(b'"title":"Before"', b'"title":"After!"')
            self.assertNotEqual(edited, raw)
            stat = self.state_file.stat()
            self.state_file.write_bytes(edited)
            os.utime(self.state_file, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        with patch.object(json_store, "sync_directory", side_effect=replace_after_sync):
            service.create_client({"display_name": "Just committed"})
        self.assertTrue(store.change_feed_store.has_pending_state_write())
        bundle = store.read_bundle()
        self.assertEqual(bundle["cards"][0].title, "After!")
        self.assertEqual([client.display_name for client in bundle["clients"]], ["Just committed"])
        self.assertFalse(store.change_feed_store.has_pending_state_write())
        count = len(store.change_feed_store.raw_events_for_test())
        JsonStore(self.state_file, self.logger).reconcile_change_feed()
        self.assertEqual(len(store.change_feed_store.raw_events_for_test()), count)

    def test_corruption_backup_never_labels_a_valid_replacement_as_corrupt(self):
        self._create_card(title="Valid")
        store = JsonStore(self.state_file, self.logger)
        raw = self.state_file.read_bytes()
        signature = store._state_signature()
        broken = raw[:-1] + b">"
        for stage in ("read", "copy"):
            with (
                self.subTest(stage=stage),
                patch.object(store, "_state_signature", return_value=signature),
            ):
                self.state_file.write_bytes(broken)
                read = json_store.read_bytes_limited
                copyfile = json_store.shutil.copyfile

                def replace_after_read(*args, **kwargs):
                    data = read(*args, **kwargs)
                    if data == broken:
                        self.state_file.write_bytes(raw)
                    return data

                def replace_before_copy(*args, **kwargs):
                    self.state_file.write_bytes(raw)
                    return copyfile(*args, **kwargs)

                hook = (
                    patch.object(json_store, "read_bytes_limited", side_effect=replace_after_read)
                    if stage == "read"
                    else patch.object(
                        json_store.shutil, "copyfile", side_effect=replace_before_copy
                    )
                )
                with hook:
                    self.assertEqual(store.read_bundle()["cards"][0].title, "Valid")
                self.assertEqual(self.state_file.read_bytes(), raw)
                self.assertFalse(list(self.base_dir.glob("*.corrupted*.json")))
                self.assertFalse(list(self.base_dir.glob(".*.tmp")))
                store = JsonStore(self.state_file, self.logger)

    def test_readback_failure_after_replace_preserves_a_single_committed_change(self):
        self._create_card()
        expected = []
        for fault in (OSError("readback"), MemoryError()):
            expected.append(type(fault).__name__)
            with patch.object(json_store, "stream_matches_payload", side_effect=fault):
                self.service.create_client({"display_name": expected[-1]})
            self.assertTrue(self.store.change_feed_store.has_pending_state_write())
            for store in (self.store, JsonStore(self.state_file, self.logger)):
                clients = store.read_bundle()["clients"]
                self.assertCountEqual([item.display_name for item in clients], expected)
                self.assertFalse(store.change_feed_store.has_pending_state_write())

    def test_ctime_change_invalidates_bundle_and_board_cache(self) -> None:
        self._create_card(title="Before")
        view = self._compact_view()
        revision = self.service.get_board_revision(view)["revision"]
        self.assertEqual(self.service.get_board_snapshot(view)["cards"][0]["title"], "Before")
        external = self.state_file.read_bytes().replace(b'"title":"Before"', b'"title":"After!"')
        with self._external_state_with_new_ctime(external):
            self.assertEqual(self.store.read_bundle()["cards"][0].title, "After!")
            self.assertEqual(self.service.get_board_snapshot(view)["cards"][0]["title"], "After!")
            self.assertNotEqual(self.service.get_board_revision(view)["revision"], revision)

    def test_windows_same_metadata_edit_invalidates_prepared_board_and_revision(self):
        view = self._compact_view()
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True):
            self._create_card(title="Before")
            original = self.service.get_board_snapshot_for_http(view)
            revision = self.service.get_board_revision(view)["revision"]
            signature = self.store._state_signature()
            raw = self.state_file.read_bytes()
            edited = raw.replace(b'"title":"Before"', b'"title":"After!"')
            self.assertNotEqual(raw, edited)
            self.state_file.write_bytes(edited)
            # Windows creation time and a restored mtime can both remain unchanged.
            with patch.object(self.store, "_state_signature", return_value=signature):
                current = self.service.get_board_revision(view)["revision"]
                prepared = self.service.get_board_snapshot_for_http(view)
                public = self.service.get_board_snapshot(view)
        self.assertNotEqual(current, revision)
        self.assertIsNot(prepared, original)
        self.assertEqual(public["meta"]["revision"], current)
        self.assertEqual(public["cards"][0]["title"], "After!")
        self.assertEqual(
            json.loads(prepared.render(generated_at=public["meta"]["generated_at"])), public
        )

    def test_ctime_change_rejects_stale_bundle_writes(self) -> None:
        for cached in (False, True):
            with self.subTest(cached=cached):
                card_id = self._create_card(title="Before")
                draft = self.service._read_bundle_for_update(card_id=card_id)
                next(card for card in draft["cards"] if card.id == card_id).title = "Draft!"
                external = self.state_file.read_bytes().replace(
                    b'"title":"Before"', b'"title":"After!"'
                )
                with (
                    self._external_state_with_new_ctime(external),
                    self.assertRaises(StateWriteConflictError),
                ):
                    if cached:
                        self.store.write_cached_bundle(
                            draft.source, **draft, expected_signature=draft.signature
                        )
                    else:
                        self.store.write_bundle(**draft, expected_signature=draft.signature)
                self.assertEqual(self.state_file.read_bytes(), external)
                self.assertFalse(self.store.change_feed_store.has_pending_state_write())

    def test_restricted_card_views_count_events_without_copying_details(self) -> None:
        card_id = self._create_card()
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        for action in ("repair_order_updated", "employee_salary_updated"):
            state["events"].append(
                {
                    "id": f"test-{action}",
                    "timestamp": state["cards"][0]["created_at"],
                    "actor_name": "TEST",
                    "source": "system",
                    "action": action,
                    "message": "Synthetic event",
                    "card_id": card_id,
                    "details": {"number": "TEST-01", "salary": "synthetic private value"},
                }
            )
        replacement = self.state_file.with_suffix(".replacement")
        replacement.write_text(json.dumps(state), encoding="utf-8")
        replacement.replace(self.state_file)

        view = {**self._compact_view(), "_operator_session": {"permissions": []}}
        with patch.object(
            snapshot_service_module,
            "visible_audit_events",
            wraps=snapshot_service_module.visible_audit_events,
        ) as project_events:
            restricted = self.service.get_board_snapshot(view)
            self.snapshot_service._snapshot_cache = SnapshotResponseCache()
            revision = self.service.get_board_revision(view)
            listed = self.service.get_cards(view)
            found = self.service.search_cards({**view, "query": "Snapshot cache card"})
            overdue = self.service.list_overdue_cards(view)
        project_events.assert_not_called()
        allowed = self.service.get_board_snapshot(self._compact_view())
        self.assertEqual(
            restricted["cards"][0]["events_count"] + 1, allowed["cards"][0]["events_count"]
        )
        self.assertEqual(revision["revision"], restricted["meta"]["revision"])
        for result in (listed, found):
            self.assertEqual(result["cards"][0]["id"], card_id)
            self.assertEqual(
                result["cards"][0]["events_count"], restricted["cards"][0]["events_count"]
            )
        self.assertEqual(overdue["cards"], [])

    def test_external_store_write_changes_signature_and_invalidates_revision(self) -> None:
        view = self._compact_view()
        _, before_signature = self.store.read_bundle_with_signature()
        external_store = JsonStore(state_file=self.state_file, logger=self.logger)
        external_service = CardService(
            external_store,
            self.logger,
            attachments_dir=self.base_dir / "external-attachments",
            repair_orders_dir=self.base_dir / "external-repair-orders",
        )

        with patch.object(
            self.snapshot_service,
            "_snapshot_revision",
            wraps=self.snapshot_service._snapshot_revision,
        ) as build_revision:
            before = self.service.get_board_revision(view)
            external_service.create_card(
                {
                    "title": "Written by another store instance",
                    "deadline": {"hours": 2},
                    "actor_name": "BOB",
                }
            )
            after = self.service.get_board_revision(view)

        _, after_signature = self.store.read_bundle_with_signature()
        self.assertNotEqual(after_signature, before_signature)
        self.assertNotEqual(after["revision"], before["revision"])
        self.assertEqual(after["counts"]["cards"], 1)
        self.assertEqual(build_revision.call_count, 2)

    def test_viewer_and_snapshot_options_have_separate_cache_entries(self) -> None:
        views = [
            self._compact_view(actor_name="ALICE"),
            self._compact_view(actor_name="BOB"),
            {"actor_name": "ALICE", "compact": False, "include_archive": False},
            {
                "actor_name": "ALICE",
                "compact": True,
                "include_archive": True,
                "archive_limit": 1,
            },
            {
                "actor_name": "ALICE",
                "compact": True,
                "include_archive": True,
                "archive_limit": 2,
            },
        ]

        with patch.object(
            self.snapshot_service,
            "_snapshot_revision",
            wraps=self.snapshot_service._snapshot_revision,
        ) as build_revision:
            first_results = [self.service.get_board_revision(view) for view in views]
            second_results = [self.service.get_board_revision(view) for view in views]

        self.assertEqual(build_revision.call_count, len(views))
        self.assertEqual(
            [item["revision"] for item in first_results],
            [item["revision"] for item in second_results],
        )
        self.assertEqual(len({item["revision"] for item in first_results}), len(views))

    def test_cache_preserves_case_sensitive_viewer_seen_state_and_revision(self) -> None:
        self.service.create_card({"title": "Viewer state", "actor_name": "Alice", "source": "ui"})
        alice = self._compact_view(actor_name="Alice")
        upper = self._compact_view(actor_name="ALICE")
        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
        cold_upper = self.service.get_board_snapshot(upper)
        cold_upper_revision = self.service.get_board_revision(upper)["revision"]
        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
        first = self.service.get_board_snapshot(alice)
        warmed_upper = self.service.get_board_snapshot(upper)
        warmed_upper_revision = self.service.get_board_revision(upper)["revision"]

        self.assertFalse(first["cards"][0]["is_unread"])
        self.assertTrue(cold_upper["cards"][0]["is_unread"])
        self.assertEqual(warmed_upper["cards"], cold_upper["cards"])
        self.assertEqual(warmed_upper["meta"]["revision"], cold_upper["meta"]["revision"])
        self.assertEqual(warmed_upper_revision, cold_upper_revision)
        self.assertNotEqual(first["meta"]["revision"], warmed_upper["meta"]["revision"])

        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
        self.service.get_board_revision(alice)
        revision_after_other_viewer = self.service.get_board_revision(upper)["revision"]
        prepared = self.snapshot_service.get_board_snapshot_for_http(upper)
        self.assertIsInstance(prepared, PreparedSnapshotData)
        prepared_snapshot = json.loads(prepared.render(generated_at="2026-01-01T00:00:00+00:00"))
        self.assertTrue(prepared_snapshot["cards"][0]["is_unread"])
        self.assertEqual(revision_after_other_viewer, cold_upper_revision)
        self.assertEqual(prepared_snapshot["meta"]["revision"], cold_upper_revision)

    def test_cache_keeps_revision_for_distinct_viewer_spellings(self) -> None:
        views = [
            self._compact_view(actor_name="Alice  Smith"),
            self._compact_view(actor_name="Alice Smith"),
        ]
        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
        cold_revision = self.service.get_board_revision(views[1])["revision"]
        self.snapshot_service._snapshot_cache = SnapshotResponseCache()
        first_revision = self.service.get_board_revision(views[0])["revision"]
        warmed_revision = self.service.get_board_revision(views[1])["revision"]
        self.assertNotEqual(first_revision, cold_revision)
        self.assertEqual(warmed_revision, cold_revision)

    def test_first_snapshot_settings_do_not_alias_store_cache(self) -> None:
        for compact in (False, True):
            with self.subTest(compact=compact):
                self.snapshot_service._snapshot_cache = SnapshotResponseCache()
                view = {"actor_name": "ALICE", "compact": compact}
                first = self.service.get_board_snapshot(view)
                original = first["settings"]["ai_board_control"]["enabled"]
                revision = first["meta"]["revision"]
                disk = self.state_file.read_bytes()
                first["settings"]["ai_board_control"]["enabled"] = not original

                self.snapshot_service._snapshot_cache = SnapshotResponseCache()
                repeated = self.service.get_board_snapshot(view)
                fresh_store = JsonStore(state_file=self.state_file, logger=self.logger)
                self.assertEqual(repeated["settings"]["ai_board_control"]["enabled"], original)
                self.assertEqual(
                    fresh_store.read_bundle()["settings"]["ai_board_control"]["enabled"], original
                )
                self.assertEqual(repeated["meta"]["revision"], revision)
                self.assertEqual(self.state_file.read_bytes(), disk)
                self.service.create_card({"title": "Unrelated write"})
                reread = JsonStore(state_file=self.state_file, logger=self.logger).read_bundle()
                self.assertEqual(reread["settings"]["ai_board_control"]["enabled"], original)

    def test_compact_snapshot_cache_does_not_expose_mutable_entry(self) -> None:
        card_id = self._create_card()
        view = self._compact_view()

        with patch.object(snapshot_service_module.time, "monotonic", return_value=100.0):
            first = self.service.get_board_snapshot(view)
            original_revision = first["meta"]["revision"]
            first["cards"][0]["title"] = "tampered"
            first["columns"].clear()
            first["settings"]["ai_board_control"]["enabled"] = True
            first["meta"]["revision"] = "tampered"

            second = self.service.get_board_snapshot(view)

        restored_card = next(card for card in second["cards"] if card["id"] == card_id)
        self.assertEqual(restored_card["title"], "Snapshot cache card")
        self.assertTrue(second["columns"])
        self.assertFalse(second["settings"]["ai_board_control"]["enabled"])
        self.assertEqual(second["meta"]["revision"], original_revision)

    def test_compact_snapshot_skips_board_projection_on_cache_hit(self) -> None:
        view = {
            "actor_name": "ALICE",
            "compact": True,
            "include_archive": True,
            "archive_limit": 10,
        }

        with (
            patch.object(
                self.snapshot_service,
                "_visible_cards",
                wraps=self.snapshot_service._visible_cards,
            ) as visible_cards,
            patch.object(
                self.snapshot_service,
                "_archived_cards",
                wraps=self.snapshot_service._archived_cards,
            ) as archived_cards,
            patch.object(
                self.snapshot_service,
                "_stickies",
                wraps=self.snapshot_service._stickies,
            ) as stickies,
            patch.object(snapshot_service_module.time, "monotonic", return_value=100.0),
        ):
            first = self.service.get_board_snapshot(view)
            second = self.service.get_board_snapshot(view)

        self.assertEqual(first["meta"]["revision"], second["meta"]["revision"])
        self.assertEqual(visible_cards.call_count, 1)
        self.assertEqual(archived_cards.call_count, 1)
        self.assertEqual(stickies.call_count, 1)

    def test_compact_http_snapshot_reuses_prepared_payload_and_preserves_public_contract(
        self,
    ) -> None:
        card_id = self._create_card()
        view = self._compact_view()

        with (
            patch.object(snapshot_service_module.time, "monotonic", return_value=100.0),
            patch.object(
                snapshot_service_module,
                "build_prepared_snapshot_data",
                wraps=snapshot_service_module.build_prepared_snapshot_data,
            ) as build_prepared,
        ):
            first = self.service.get_board_snapshot_for_http(view)
            second = self.service.get_board_snapshot_for_http(view)
            public = self.service.get_board_snapshot(view)

        self.assertIsInstance(first, PreparedSnapshotData)
        self.assertIs(first, second)
        self.assertEqual(build_prepared.call_count, 1)
        self.assertIsInstance(public, dict)
        self.assertEqual(
            json.loads(first.render(generated_at=public["meta"]["generated_at"])),
            public,
        )
        card = next(item for item in public["cards"] if item["id"] == card_id)
        self.assertEqual(card["title"], "Snapshot cache card")

    def test_http_build_keeps_one_private_copy_and_direct_reads_are_independent(self):
        self._create_card()
        view = self._compact_view()
        stored = self.store.read_bundle()
        with (
            patch.object(snapshot_service_module.time, "monotonic", return_value=100.0),
            patch.object(
                snapshot_service_module, "deepcopy", wraps=snapshot_service_module.deepcopy
            ) as clone,
        ):
            prepared = self.service.get_board_snapshot_for_http(view)
            self.assertFalse(
                any(
                    isinstance(call.args[0], dict)
                    and "cards" in call.args[0]
                    and "columns" in call.args[0]
                    for call in clone.call_args_list
                )
            )
            self.assertIsInstance(prepared, PreparedSnapshotData)
            # A later change to a mutable setting must not leak through an old cache entry.
            with patch.dict(stored["settings"]["ai_board_control"], enabled=True):
                direct = self.service.get_board_snapshot(view)
                self.assertFalse(direct["settings"]["ai_board_control"]["enabled"])
            direct["cards"][0]["vehicle_profile_compact"]["warnings"].append("tampered")
            direct["cards"][0]["tags"].append("tampered")
            direct["columns"].clear()
            direct["settings"]["ai_board_control"]["enabled"] = True
            again = self.service.get_board_snapshot(view)
            self.assertIs(prepared, self.service.get_board_snapshot_for_http(view))
            self.assertEqual(
                again, json.loads(prepared.render(generated_at=again["meta"]["generated_at"]))
            )
            self.assertFalse(stored["settings"]["ai_board_control"]["enabled"])

    def test_prepared_data_is_filtered_once_per_permission_scope_before_caching(self):
        self._create_card()
        view = self._compact_view()
        restricted = {**view, "_operator_session": {"permissions": []}}
        serialize = self.snapshot_service._serialize_cards_payload

        def with_private_fields(*args, **kwargs):
            cards = serialize(*args, **kwargs)
            for card in cards:
                card["extra"] = [{"salary_amount": "private", "name": "public"}]
            return cards

        with (
            patch.object(self.snapshot_service, "_serialize_cards_payload", with_private_fields),
            patch.object(snapshot_service_module.time, "monotonic", return_value=100.0),
            patch.object(
                snapshot_service_module,
                "project_operator_result",
                wraps=snapshot_service_module.project_operator_result,
            ) as project,
        ):
            for query in (view, restricted, view, restricted):
                prepared = self.service.get_board_snapshot_for_http(query)
                self.assertIsInstance(prepared, PreparedSnapshotData)
                direct = self.service.get_board_snapshot(query)
                body = json.loads(prepared.render(generated_at=direct["meta"]["generated_at"]))
                self.assertEqual(body, direct)
                row = {"name": "public"}
                if query is view:
                    row["salary_amount"] = "private"
                self.assertEqual(direct["cards"][0]["extra"], [row])
                direct["cards"][0]["extra"].clear()
            # Revision hashing separately filters each stored card.
            snapshots = [call for call in project.call_args_list if "cards" in call.args[1]]
            self.assertEqual([call.args[0] for call in snapshots], [view, restricted])

    def test_warm_http_snapshots_use_current_file_while_writer_holds_both_locks(self) -> None:
        self._create_card()
        full = self._compact_view()
        restricted = {**full, "_operator_session": {"permissions": []}}
        started, release = Event(), Event()

        def write():
            with self.service._lock, self.store._lock:
                started.set()
                if not release.wait(5):
                    raise TimeoutError("Synthetic writer was not released")
                self._create_card(title="Next board generation")

        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False),
            patch.object(snapshot_service_module.time, "monotonic", return_value=100.0),
            patch.object(
                snapshot_service_module, "utc_now_iso", return_value="2026-01-01T00:00:00Z"
            ),
            ThreadPoolExecutor(max_workers=3) as pool,
        ):
            read = self.service.get_board_snapshot_for_http
            full_before, restricted_before = read(full), read(restricted)
            writer = pool.submit(write)
            try:
                self.assertTrue(started.wait(2))
                full_read = pool.submit(read, full)
                restricted_read = pool.submit(read, restricted)
                self.assertIs(full_read.result(timeout=2), full_before)
                self.assertIs(restricted_read.result(timeout=2), restricted_before)
            finally:
                release.set()
            writer.result(timeout=5)
            refreshed = json.loads(read(restricted).render(generated_at="2026-01-01T00:00:00Z"))
            self.assertEqual(len(refreshed["cards"]), 2)
            self.assertIsNot(read(full), full_before)

    def test_compact_snapshot_cache_expires_after_monotonic_ttl(self) -> None:
        self._create_card()
        view = self._compact_view()

        with patch.object(
            self.snapshot_service,
            "_serialize_cards_payload",
            wraps=self.snapshot_service._serialize_cards_payload,
        ) as serialize_cards:
            with patch.object(snapshot_service_module.time, "monotonic", return_value=100.0):
                first = self.service.get_board_snapshot(view)
            with patch.object(snapshot_service_module.time, "monotonic", return_value=101.0):
                cached = self.service.get_board_snapshot(view)
            with patch.object(snapshot_service_module.time, "monotonic", return_value=102.0):
                refreshed = self.service.get_board_snapshot(view)

        self.assertEqual(first["meta"]["revision"], cached["meta"]["revision"])
        self.assertEqual(first["meta"]["revision"], refreshed["meta"]["revision"])
        self.assertEqual(serialize_cards.call_count, 4)

    def test_full_snapshot_payload_is_not_cached(self) -> None:
        self._create_card()
        view = {"actor_name": "ALICE", "compact": False, "include_archive": False}

        with (
            patch.object(
                self.snapshot_service,
                "_snapshot_revision",
                wraps=self.snapshot_service._snapshot_revision,
            ) as build_revision,
            patch.object(
                self.snapshot_service,
                "_serialize_cards_payload",
                wraps=self.snapshot_service._serialize_cards_payload,
            ) as serialize_cards,
        ):
            first = self.service.get_board_snapshot(view)
            second = self.service.get_board_snapshot(view)

        self.assertEqual(first["meta"]["revision"], second["meta"]["revision"])
        self.assertEqual(build_revision.call_count, 1)
        self.assertEqual(serialize_cards.call_count, 4)

    def test_snapshot_cache_is_bounded_by_lru_limit(self) -> None:
        for index in range(SNAPSHOT_CACHE_MAX_ENTRIES + 7):
            self.service.get_board_revision(self._compact_view(actor_name=f"VIEWER-{index}"))

        self.assertEqual(len(self.snapshot_service._snapshot_cache), SNAPSHOT_CACHE_MAX_ENTRIES)
        cached_viewers = {str(key[0]) for key in self.snapshot_service._snapshot_cache}
        self.assertNotIn("VIEWER-0", cached_viewers)
        self.assertIn(f"VIEWER-{SNAPSHOT_CACHE_MAX_ENTRIES + 6}", cached_viewers)


if __name__ == "__main__":
    unittest.main()
