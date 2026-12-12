from __future__ import annotations

# Fixture import selects the source checkout.
# ruff: noqa: I001
import sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

from tests.services_case import CardServiceCase
from minimal_kanban.services.card_service import CardService
from minimal_kanban.services.errors import ServiceError
from minimal_kanban.storage.json_store import JsonStore


class CardReceiptsTests(CardServiceCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.store.close)
        self.card = self.service.create_card(
            {"title": "Synthetic notification", "actor_name": "Creator", "mark_unread": True}
        )["card"]
        self.request = {
            "card_id": self.card["id"],
            "expected_updated_at": self.card["updated_at"],
            "actor_name": "Viewer",
        }

    def test_same_notification_is_written_once_across_process_stores_and_keeps_read_cache(self):
        board = {"actor_name": " Viewer ", "compact": True}
        initial = self.service.get_board_snapshot(board)
        self.assertTrue(initial["cards"][0]["is_unread"])
        lower = {"actor_name": "viewer", "compact": True}
        other = self.service.get_board_revision(lower)
        original = self.state_file.read_bytes()
        before = self.store.change_feed_store.raw_events_for_test()
        with closing(JsonStore(self.state_file)) as peer, ThreadPoolExecutor(max_workers=2) as pool:
            services = (self.service, CardService(peer, self.logger))
            results = list(pool.map(lambda svc: svc.mark_card_seen(self.request), services))
            self.assertCountEqual([item["meta"]["changed"] for item in results], [False, True])
            self.assertFalse(services[1].get_card(self.request)["card"]["is_unread"])
        self.assertEqual(self.state_file.read_bytes(), original)
        self.assertEqual(len(self.store.change_feed_store.raw_events_for_test()), len(before) + 1)
        self.assertFalse(self.service.get_board_snapshot(board)["cards"][0]["is_unread"])
        self.assertNotEqual(
            self.service.get_board_revision(board)["meta"]["revision"], initial["meta"]["revision"]
        )
        self.assertTrue(self.service.get_board_snapshot(lower)["cards"][0]["is_unread"])
        self.assertEqual(
            self.service.get_board_revision(lower)["meta"]["revision"], other["meta"]["revision"]
        )
        self.store.close()
        with closing(JsonStore(self.state_file)) as reopened:
            self.assertFalse(
                CardService(reopened, self.logger).get_card(self.request)["card"]["is_unread"]
            )

    def test_new_text_cannot_be_acknowledged_by_old_view_or_another_viewer(self):
        self.service.mark_card_seen(self.request)
        newer = self.service.update_card(
            {"card_id": self.card["id"], "actor_name": "Creator", "description": "New text"}
        )["card"]
        with self.assertRaises(ServiceError) as stale:
            self.service.mark_card_seen(self.request)
        self.assertEqual(stale.exception.code, "card_update_conflict")
        self.assertTrue(self.service.get_card(self.request)["card"]["has_unseen_update"])
        new_request = self.request | {"expected_updated_at": newer["updated_at"]}
        with ThreadPoolExecutor(max_workers=2) as pool, closing(JsonStore(self.state_file)) as peer:
            other = new_request | {"actor_name": "Other"}
            first = pool.submit(self.service.mark_card_seen, new_request)
            second = pool.submit(CardService(peer, self.logger).mark_card_seen, other)
            for receipt in (first.result(), second.result()):
                self.assertTrue(receipt["meta"]["changed"])
                self.assertFalse(receipt["card"]["is_unread"])
                self.assertFalse(receipt["card"]["has_unseen_update"])
        for request in (new_request, other):
            self.assertFalse(self.service.mark_card_seen(request)["meta"]["changed"])

    def test_search_and_no_op_save_keep_the_personal_receipt(self):
        self.service.mark_card_seen(self.request)
        result = self.service.search_cards({"actor_name": "Viewer", "query": "Synthetic"})
        self.assertFalse(result["cards"][0]["is_unread"])
        unchanged = self.service.update_card(self.request | {"title": self.card["title"]})
        self.assertFalse(unchanged["card"]["is_unread"])

    def test_release_backup_restores_receipt_even_when_json_did_not_change(self):
        from scripts.agent_release_backup import (
            create_backup,
            restore_crm_state_and_feed,
            verify_backup,
        )

        root = self.state_file.parent
        manager_db = root / "synthetic.sqlite3"
        with closing(sqlite3.connect(manager_db)) as db:
            db.execute("CREATE TABLE queue(id INTEGER)")
        self.service.mark_card_seen(self.request)
        created = create_backup(
            output_root=root / "backups",
            crm_data_dir=root,
            manager_db=manager_db,
            backup_id="receipts",
        )
        backup = Path(created["backup_dir"])
        self.assertIn("change_feed_sqlite", verify_backup(backup)["verified_artifacts"])
        other = self.request | {"actor_name": "Other"}
        self.service.mark_card_seen(other)
        self.assertFalse(self.service.get_card(other)["card"]["is_unread"])
        self.store.close()
        restore_crm_state_and_feed(backup)
        with closing(JsonStore(self.state_file)) as reopened:
            service = CardService(reopened, self.logger)
            self.assertFalse(service.get_card(self.request)["card"]["is_unread"])
            self.assertTrue(service.get_card(other)["card"]["is_unread"])

    def test_failed_event_does_not_publish_personal_receipt(self):
        with (
            patch.object(self.store.change_feed_store, "_publish_event", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            self.service.mark_card_seen(self.request)
        self.assertTrue(self.service.get_card(self.request)["card"]["is_unread"])
