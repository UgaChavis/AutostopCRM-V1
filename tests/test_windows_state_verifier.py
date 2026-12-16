from __future__ import annotations

# Fixture import selects this checkout before importing application modules.
# ruff: noqa: I001
import json
import os
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.services_case import CardServiceCase
from minimal_kanban.storage import json_store, readonly_context_snapshot, windows_state_verifier
from minimal_kanban.storage.file_lock import ProcessFileLock


class VerifiedWindowsFileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="synthetic-windows-state-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "state.json"
        self.payload = b'{"synthetic": "alpha"}'
        self.path.write_bytes(self.payload)

    def test_exact_bytes_and_replacement_are_checked(self):
        with patch.object(
            windows_state_verifier, "_open_read_without_writers", side_effect=lambda p: p.open("rb")
        ):
            with windows_state_verifier.verified_committed_file(
                self.path, self.payload
            ) as verified:
                self.assertIsNotNone(verified)
                self.assertTrue(verified.current())
                if sys.platform != "win32":
                    replacement = self.path.with_suffix(".new")
                    replacement.write_bytes(self.payload)
                    replacement.replace(self.path)
                    self.assertFalse(verified.current())
            with windows_state_verifier.verified_committed_file(
                self.path, b"Z" * len(self.payload)
            ) as missing:
                self.assertIsNone(missing)

    def test_unavailable_verifier_is_a_cache_miss(self):
        with patch.object(
            windows_state_verifier, "_open_read_without_writers", side_effect=OSError
        ):
            with windows_state_verifier.verified_committed_file(
                self.path, self.payload
            ) as verified:
                self.assertIsNone(verified)

    def test_path_creation_time_does_not_override_file_identity(self):
        current = self.path.stat()
        path_stat = SimpleNamespace(
            st_dev=current.st_dev,
            st_ino=current.st_ino,
            st_size=current.st_size,
            st_mtime_ns=current.st_mtime_ns,
            st_ctime_ns=current.st_ctime_ns + 1,
        )
        with (
            patch.object(
                windows_state_verifier,
                "_open_read_without_writers",
                side_effect=lambda path: path.open("rb"),
            ),
            patch.object(type(self.path), "stat", return_value=path_stat),
        ):
            with windows_state_verifier.verified_committed_file(
                self.path, self.payload
            ) as verified:
                self.assertIsNotNone(verified)
                self.assertTrue(verified.current())

    def test_verifier_checks_tail_after_full_chunks(self):
        payload = b"a" * (512 * 1024) + b"tail"
        self.path.write_bytes(payload)
        with patch.object(
            windows_state_verifier, "_open_read_without_writers", lambda p: p.open("rb")
        ):
            with windows_state_verifier.verified_committed_file(self.path, payload) as verified:
                self.assertIsNotNone(verified)
            changed = payload[:-1] + b"!"
            with windows_state_verifier.verified_committed_file(self.path, changed) as verified:
                self.assertIsNone(verified)

    def test_comparison_failure_closes_open_handle(self):
        opened = []

        def open_file(path):
            handle = path.open("rb")
            opened.append(handle)
            return handle

        with patch.object(windows_state_verifier, "_open_read_without_writers", open_file):
            with patch.object(windows_state_verifier, "_matches_payload", side_effect=MemoryError):
                with windows_state_verifier.verified_committed_file(
                    self.path, self.payload
                ) as value:
                    self.assertIsNone(value)
            self.assertTrue(opened[-1].closed)
            with patch.object(windows_state_verifier, "_matches_payload", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    with windows_state_verifier.verified_committed_file(self.path, self.payload):
                        pass
            self.assertTrue(opened[-1].closed)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_native_handle_excludes_writes_and_rename(self):
        with windows_state_verifier.verified_committed_file(self.path, self.payload) as verified:
            self.assertIsNotNone(verified)
            with self.assertRaises(OSError):
                fd = os.open(self.path, os.O_WRONLY | os.O_BINARY)
                os.close(fd)
            with self.assertRaises(OSError):
                self.path.replace(self.path.with_suffix(".moved"))
            self.assertTrue(verified.current())
        self.assertEqual(self.path.read_bytes(), self.payload)


class WindowsCommittedCardLockTests(CardServiceCase):
    def setUp(self):
        self.appdata = tempfile.TemporaryDirectory(prefix="synthetic-windows-card-")
        self.addCleanup(self.appdata.cleanup)
        env = patch.dict(os.environ, {"APPDATA": self.appdata.name})
        env.start()
        self.addCleanup(env.stop)
        super().setUp()
        self.service = self._build_service()
        self.card_id = self.service.create_card({"title": "SYNTHETIC_WINDOWS_CARD"})["card"]["id"]

    def _assert_repeated_cold_reads(self, bundle):
        self.assertIsNone(self.store._committed_card_source)
        payload = self.state_file.read_bytes()
        next(card for card in bundle["cards"] if card.id == self.card_id).title = "UNSAVED"
        with (
            patch.object(self.store, "_decode_state", wraps=self.store._decode_state) as decode,
            patch.object(
                self.store, "_write_state", side_effect=AssertionError("unexpected write")
            ),
        ):
            for _ in range(6):
                card = self.service.get_card({"card_id": self.card_id})["card"]
                self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_CARD")
                card["title"] = "CALLER_EDIT"
        self.assertEqual(decode.call_count, 1)
        self.assertIsNotNone(self.store._committed_card_source)
        self.assertEqual(self.state_file.read_bytes(), payload)

    def test_windows_cold_read_after_full_write_preserves_large_integers(self):
        bundle = self.store.read_bundle()
        bundle["settings"]["large"] = 10**100
        written = self.store.write_bundle(**bundle)
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(
                windows_state_verifier, "_open_read_without_writers", lambda path: path.open("rb")
            ),
        ):
            self._assert_repeated_cold_reads(written)
        self.assertEqual(
            self.store._committed_card_source[2].context_state["settings"]["large"], 10**100
        )

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_native_windows_reopen_reuses_validated_bytes_and_keeps_the_lock(self):
        self.store.close()
        self.store = json_store.JsonStore(self.state_file, self.logger)
        self.addCleanup(self.store.close)
        self.service = self._build_service()
        self._assert_repeated_cold_reads(self.store.read_bundle())
        self._assert_verified_read_holds_lock()

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_agent_settings_use_only_a_verified_current_source(self):
        self.service.get_card({"card_id": self.card_id})
        with patch.object(self.store, "_read_state", wraps=self.store._read_state) as read:
            initial = self.service.get_ai_board_control_settings()
            read.assert_not_called()
            state = json.loads(self.state_file.read_text(encoding="utf-8"))
            state["settings"]["ai_board_control"]["enabled"] = not initial["enabled"]
            self.state_file.write_text(json.dumps(state), encoding="utf-8")
            current = self.service.get_ai_board_control_settings()
            self.assertNotEqual(current["enabled"], initial["enabled"])
            read.assert_called_once_with(preserve_corrupted=False)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_windows_replacement_during_cold_decode_is_not_published(self):
        self.store.write_bundle(**self.store.read_bundle())
        decode = self.store._decode_state
        replacement = self.state_file.with_suffix(".new")
        replacement.write_bytes(
            self.state_file.read_bytes().replace(
                b"SYNTHETIC_WINDOWS_CARD", b"SYNTHETIC_WINDOWS_EDIT"
            )
        )

        def replace_during_decode(raw):
            if replacement.exists():
                replacement.replace(self.state_file)
            return decode(raw)

        with patch.object(self.store, "_decode_state", side_effect=replace_during_decode):
            card = self.service.get_card({"card_id": self.card_id})["card"]
        self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_EDIT")
        self.assertIsNone(self.store._committed_card_source)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_cold_source_rejects_edit_before_first_read_even_with_restored_mtime(self):
        self.store.write_bundle(**self.store.read_bundle())
        before = self.state_file.stat()
        changed = self.state_file.read_bytes().replace(
            b"SYNTHETIC_WINDOWS_CARD", b"SYNTHETIC_WINDOWS_EDIT"
        )
        self.assertEqual(len(changed), before.st_size)
        self.state_file.write_bytes(changed)
        os.utime(self.state_file, ns=(before.st_atime_ns, before.st_mtime_ns))
        card = self.service.get_card({"card_id": self.card_id})["card"]
        self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_EDIT")
        self.assertIsNone(self.store._committed_card_source)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_replacement_exceeding_depth_limit_never_uses_warmed_card(self):
        self.store.write_bundle(**self.store.read_bundle())
        self.service.get_card({"card_id": self.card_id})
        self.assertIsNotNone(self.store._committed_card_source)
        depth = json_store.DEFAULT_JSON_MAX_DEPTH
        extra = b'{"extra":' + b"[" * depth + b"0" + b"]" * depth + b","
        replacement = self.state_file.with_suffix(".new")
        invalid = extra + self.state_file.read_bytes()[1:]
        replacement.write_bytes(invalid)
        replacement.replace(self.state_file)
        with self.assertRaises(json_store.StateFileCorruptedError):
            self.service.get_card({"card_id": self.card_id})
        self.assertIsNone(self.store._committed_card_source)
        self.assertEqual(self.state_file.read_bytes(), invalid)

    def _assert_verified_read_holds_lock(self):
        cached = self.store._committed_card_source
        self.assertIsNotNone(cached)
        peer = ProcessFileLock(self.state_file.with_suffix(".lock"), timeout_seconds=0)
        original = cached[2].for_card

        def while_locked(*args):
            with self.assertRaises(TimeoutError):
                with peer.acquire(existing_only=True):
                    pass
            return original(*args)

        with (
            patch.object(cached[2], "for_card", side_effect=while_locked) as source,
            patch.object(
                self.store, "_read_state", side_effect=AssertionError("unexpected reread")
            ),
        ):
            card = self.service.get_card({"card_id": self.card_id})["card"]
        self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_CARD")
        source.assert_called_once()
        self.state_file.with_suffix(".lock").unlink()
        with self.assertRaises(FileNotFoundError):
            self.service.get_card({"card_id": self.card_id})
        self.assertFalse(self.state_file.with_suffix(".lock").exists())

    def test_simulated_windows_read_holds_existing_lock(self):
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(
                windows_state_verifier,
                "_open_read_without_writers",
                side_effect=lambda path: path.open("rb"),
            ),
        ):
            self._assert_verified_read_holds_lock()

    def test_same_size_and_mtime_edit_uses_fresh_locked_snapshot(self):
        before = self.state_file.stat()
        changed = self.state_file.read_bytes().replace(
            b"SYNTHETIC_WINDOWS_CARD", b"SYNTHETIC_WINDOWS_EDIT"
        )
        self.assertEqual(len(changed), before.st_size)
        self.state_file.write_bytes(changed)
        os.utime(self.state_file, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.state_file.stat().st_mtime_ns, before.st_mtime_ns)
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(
                windows_state_verifier,
                "_open_read_without_writers",
                side_effect=lambda path: path.open("rb"),
            ),
            patch.object(
                self.store,
                "_repair_order_file_signature",
                side_effect=AssertionError("Windows read must not trust timestamps"),
            ),
        ):
            card = self.service.get_card({"card_id": self.card_id})["card"]
        self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_EDIT")
        self.assertIsNone(self.store._committed_card_source)
        self.assertEqual(self.state_file.read_bytes(), changed)

    def test_compact_client_read_and_followup_update_preserve_external_edit(self):
        client = self.service.create_client({"display_name": "SYNTHETIC CLIENT"})["client"]
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True):
            _, before = self.store.read_bundle_with_signature()
            stat = self.store._state_signature()
            changed = self.state_file.read_bytes().replace(b"SYNTHETIC CLIENT", b"SYNTHETIC EDITED")
            self.state_file.write_bytes(changed)
            # Simulate the same Windows metadata even on POSIX.
            with patch.object(self.store, "_state_signature", return_value=stat):
                shown = self.service.list_clients({"include_stats": False})
                self.assertEqual(shown["clients"][0]["name"], "SYNTHETIC EDITED")
                bundle, after = self.store.read_bundle_with_signature()
                self.assertNotEqual(before, after)
                self.assertEqual(bundle["clients"][0].name(), "SYNTHETIC EDITED")
            self.service.update_client({"client_id": client["id"], "comment": "Changed"})
        self.assertIn(b"SYNTHETIC EDITED", self.state_file.read_bytes())

    def test_same_metadata_edit_rejects_old_draft_and_seen_receipt(self):
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True):
            draft = self.service._read_bundle_for_update(card_id=self.card_id)
            stat = self.store._state_signature()
            changed = self.state_file.read_bytes().replace(
                b"SYNTHETIC_WINDOWS_CARD", b"SYNTHETIC_WINDOWS_EDIT"
            )
            self.state_file.write_bytes(changed)
            with patch.object(self.store, "_state_signature", return_value=stat):
                with self.assertRaises(json_store.StateWriteConflictError):
                    self.store.mark_card_seen(draft["cards"][0], "X", draft.signature)
                with self.assertRaises(json_store.StateWriteConflictError):
                    self.store.write_bundle(**draft, expected_signature=draft.signature)
                with self.assertRaises(json_store.StateWriteConflictError):
                    self.store.write_cached_bundle(
                        draft.source, **draft, expected_signature=draft.signature
                    )
        self.assertEqual(changed, self.state_file.read_bytes())

    def test_unconditional_write_rejects_false_noop_but_allows_normal_replacement(self):
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True):
            bundle = self.store.write_bundle(**self.store.read_bundle())
            stat = self.store._state_signature()
            before = self.state_file.read_bytes()
            changed = before.replace(b"SYNTHETIC_WINDOWS_CARD", b"SYNTHETIC_WINDOWS_EDIT")
            self.state_file.write_bytes(changed)
            with (
                patch.object(self.store, "_state_signature", return_value=stat),
                self.assertRaises(json_store.StateWriteConflictError),
            ):
                self.store.write_bundle(**bundle)
            self.assertEqual(changed, self.state_file.read_bytes())
            self.assertFalse(self.store.change_feed_store.has_pending_state_write())

            replacement = self.state_file.with_suffix(".new")
            replacement.write_bytes(changed)
            replacement.replace(self.state_file)
            self.store.write_bundle(**bundle)
            self.assertEqual(before, self.state_file.read_bytes())

    def test_comparison_memory_error_falls_back_to_locked_read(self):
        opened = []

        def open_file(path):
            handle = path.open("rb")
            opened.append(handle)
            return handle

        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(windows_state_verifier, "_open_read_without_writers", open_file),
            patch.object(windows_state_verifier, "_matches_payload", side_effect=MemoryError),
        ):
            card = self.service.get_card({"card_id": self.card_id})["card"]
        self.assertEqual(card["title"], "SYNTHETIC_WINDOWS_CARD")
        self.assertIsNone(self.store._committed_card_source)
        self.assertTrue(opened and opened[0].closed)

    def test_unavailable_verifier_keeps_detached_responses(self):
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(windows_state_verifier, "_open_read_without_writers", side_effect=OSError),
            patch.object(self.store, "_read_state", wraps=self.store._read_state) as read,
        ):
            first = self.service.get_card({"card_id": self.card_id})
            first["card"]["title"] = "SYNTHETIC_CALLER_EDIT"
            second = self.service.get_card({"card_id": self.card_id})
        self.assertEqual(second["card"]["title"], "SYNTHETIC_WINDOWS_CARD")
        self.assertEqual(read.call_count, 2)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_native_windows_read_holds_existing_lock(self):
        self._assert_verified_read_holds_lock()

    def _assert_client_search_reuses_verified_snapshot(self):
        self.service.create_client({"display_name": "SYNTHETIC_WIN_ONE"})
        self.assertIsNotNone(self.store._committed_card_source)
        peer = ProcessFileLock(self.state_file.with_suffix(".lock"), timeout_seconds=0)
        original_verify = windows_state_verifier.verified_committed_file
        original_build = readonly_context_snapshot.build_context_snapshot

        @contextmanager
        def verify_while_locked(*args):
            with self.assertRaises(TimeoutError):
                with peer.acquire(existing_only=True):
                    pass
            with original_verify(*args) as verified:
                yield verified

        def build_without_file_lock(*args, **kwargs):
            with peer.acquire(existing_only=True):
                return original_build(*args, **kwargs)

        with (
            patch.object(windows_state_verifier, "verified_committed_file", verify_while_locked),
            patch.object(
                readonly_context_snapshot,
                "build_context_snapshot",
                side_effect=build_without_file_lock,
            ) as build,
            patch.object(self.store, "_read_state", wraps=self.store._read_state) as read,
        ):
            for search in (self.service.search_clients, self.service.search_clients_readonly):
                first = search({"query": "SYNTHETIC_WIN_ONE"})
                first["clients"][0]["name"] = "SYNTHETIC_CALLER_EDIT"
                fresh = search({"query": "SYNTHETIC_WIN_ONE"})
                self.assertEqual(fresh["clients"][0]["name"], "SYNTHETIC_WIN_ONE")
        read.assert_not_called()
        build.assert_called_once()

        lock_path = self.state_file.with_suffix(".lock")
        lock_path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.service.search_clients({"query": "SYNTHETIC_WIN_ONE"})
        self.assertFalse(lock_path.exists())

    def test_simulated_windows_client_search_reuses_verified_snapshot(self):
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(
                windows_state_verifier,
                "_open_read_without_writers",
                side_effect=lambda path: path.open("rb"),
            ),
        ):
            self._assert_client_search_reuses_verified_snapshot()

    def test_windows_client_search_rechecks_bytes_after_restored_mtime(self):
        self.service.create_client({"display_name": "SYNTHETIC_WIN_ONE"})
        old_query = {"query": "SYNTHETIC_WIN_ONE"}
        new_query = {"query": "SYNTHETIC_WIN_TWO"}
        search = self.service.search_clients_readonly
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(json_store.sys, "platform", "win32"),
            patch.object(
                windows_state_verifier,
                "_open_read_without_writers",
                side_effect=lambda path: path.open("rb"),
            ),
            patch.object(self.store, "_decode_state", wraps=self.store._decode_state) as decode,
        ):
            self.assertEqual(search(old_query)["clients"][0]["name"], "SYNTHETIC_WIN_ONE")
            decode.assert_not_called()
            previous = self.state_file.stat()
            changed = self.state_file.read_bytes().replace(
                b"SYNTHETIC_WIN_ONE", b"SYNTHETIC_WIN_TWO"
            )
            self.assertEqual(len(changed), previous.st_size)
            self.state_file.write_bytes(changed)
            os.utime(self.state_file, ns=(previous.st_atime_ns, previous.st_mtime_ns))
            self.assertEqual(self.state_file.stat().st_mtime_ns, previous.st_mtime_ns)
            self.assertEqual(search(new_query)["clients"][0]["name"], "SYNTHETIC_WIN_TWO")
            self.assertIsNone(self.store._committed_card_source)
            self.assertEqual(search(new_query)["clients"][0]["name"], "SYNTHETIC_WIN_TWO")
            decode.assert_called_once_with(changed.decode("utf-8"))
            changed = changed.replace(b"SYNTHETIC_WIN_TWO", b"SYNTHETIC_WIN_ONE")
            self.state_file.write_bytes(changed)
            os.utime(self.state_file, ns=(previous.st_atime_ns, previous.st_mtime_ns))
            self.assertEqual(search(old_query)["clients"][0]["name"], "SYNTHETIC_WIN_ONE")
            self.assertEqual(decode.call_count, 2)
        self.assertEqual(self.state_file.read_bytes(), changed)

    @unittest.skipUnless(sys.platform == "win32", "Windows share modes")
    def test_native_windows_client_search_reuses_verified_snapshot(self):
        self._assert_client_search_reuses_verified_snapshot()
