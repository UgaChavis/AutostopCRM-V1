"""A repeated search or profile read must never borrow a stale customer or card."""
# Import the fixture first so tests execute the checked out application.
# ruff: noqa: I001

from __future__ import annotations

import json
from unittest.mock import patch

from tests.services_case import CardServiceCase

from minimal_kanban.models import Card
from minimal_kanban.storage import json_store, readonly_context_snapshot


class ClientSnapshotRefreshTests(CardServiceCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False))
        self.enterContext(
            patch.object(
                readonly_context_snapshot, "_safe_to_detach_shallow_json", return_value=True
            )
        )
        self.client = self.service.create_client({"display_name": "SYNTHETIC CUSTOMER"})["client"]
        self.query = {"query": "SYNTHETIC CUSTOMER"}
        self.profile = {"client_id": self.client["id"]}
        self.card = self.service.create_card(
            {"title": "FIRST", "vehicle": "ALPHA", **self.profile}
        )["card"]
        self.service.create_card({"title": "SECOND"})

    def replace(self, state):
        replacement = self.state_file.with_suffix(".replacement")
        replacement.write_text(json.dumps(state), encoding="utf-8")
        replacement.replace(self.state_file)

    def test_native_fingerprints_match_external_input_without_merging_legacy_scalars(self):
        digest = readonly_context_snapshot._input_digest
        row = {"value": None, "vehicle": "АВТО", "nested": [1, 2.0, True]}
        self.assertEqual(digest(row), digest(row, native=True))
        self.assertNotEqual(digest(row), digest(dict(reversed(row.items()))))
        values = [None, 1, 1.0, True, 2**90, "\ud800", "null", "1"]
        self.assertEqual(len({digest({"v": value}) for value in values}), len(values))
        for value in (float("inf"), float("-inf"), float("nan")):
            with self.assertRaises(ValueError):
                digest({"nested": [{"v": value}]})

    def test_changed_card_reuses_other_models_and_rebuilds_vehicle_matches(self):
        search = self.service.search_clients
        self.assertEqual(search({"query": "ALPHA"})["clients"][0]["id"], self.client["id"])
        old = self.store._search_snapshot[1]
        state = json.loads(self.state_file.read_bytes())
        row = next(item for item in state["cards"] if item["id"] == self.card["id"])
        row["vehicle"] = "SYNTHETICNEWVEHICLE"
        self.replace(state)
        with patch.object(Card, "from_dict", wraps=Card.from_dict) as normalize:
            self.assertEqual(search({"query": "ALPHA"})["clients"], [])
            self.assertEqual(
                search({"query": row["vehicle"]})["clients"][0]["id"], self.client["id"]
            )
        self.assertEqual(
            [call.args[0]["id"] for call in normalize.call_args_list], [self.card["id"]]
        )
        self.assertEqual(next(c for c in old["cards"] if c.id == self.card["id"]).vehicle, "ALPHA")
        self.assertEqual(
            self.store._search_snapshot[1]["cards"][0].position, old["cards"][0].position
        )

    def test_comment_keeps_card_views_and_search_terms_with_new_client_version(self):
        self.service.search_clients(self.query)
        self.service.get_client(self.profile)
        terms = self.service._client_search_index_cache[1]
        saved = self.service.update_client({**self.profile, "comment": "CHECKED"})["client"]
        with patch.object(self.store, "_normalize_cards", side_effect=AssertionError):
            profile = self.service.get_client(self.profile)
            search = self.service.search_clients(self.query)
        self.assertEqual(profile["client"]["comment"], "CHECKED")
        self.assertEqual(profile["client"]["updated_at"], saved["updated_at"])
        self.assertEqual(search["clients"][0]["updated_at"], saved["updated_at"])
        self.assertIs(terms, self.service._client_search_index_cache[1])

    def test_changed_link_and_column_invalidate_profile_and_search(self):
        self.service.search_clients(self.query)
        before = self.service.get_client(self.profile)
        self.assertEqual(before["client"]["stats"]["cards_total"], 1)
        state = json.loads(self.state_file.read_bytes())
        state["cards"] = [row for row in state["cards"] if row["id"] != self.card["id"]]
        state["columns"][0]["label"] = "NEW COLUMN"
        self.replace(state)
        with patch.object(
            self.store, "_normalize_cards", wraps=self.store._normalize_cards
        ) as parse:
            current = self.service.get_client(self.profile)
            search = self.service.search_clients(self.query)
        self.assertEqual(parse.call_count, 2)
        self.assertEqual(current["client"]["stats"]["cards_total"], 0)
        self.assertEqual(search["clients"][0]["stats"]["cards_total"], 0)
        self.assertEqual(before["client"]["stats"]["cards_total"], 1)

    def test_profile_and_search_card_history_are_independent_after_refresh(self):
        state = json.loads(self.state_file.read_bytes())
        row = next(item for item in state["cards"] if item["id"] == self.card["id"])
        row["repair_order"]["cycles"] = [{"nested": ["SYNTHETIC"]}]
        self.replace(state)
        read = self.store._read_context_bundle_snapshot
        domains = ("client_search", "client_search_cards", "clients")
        read(domains=domains)
        read(domains=("client_profile",))
        self.service.update_client({**self.profile, "comment": "UPDATED"})

        def history(view):
            card = next(card for card in view["cards"] if card.id == self.card["id"])
            return card.repair_order.cycles[0]["nested"]

        search = history(read(domains=domains))
        profile = history(read(domains=("client_profile",)))
        profile.append("PROFILE")
        self.assertEqual(search, ["SYNTHETIC"])
        search.append("SEARCH")
        self.assertEqual(profile, ["SYNTHETIC", "PROFILE"])
        self.assertEqual(history(read(domains=("events",))), ["SYNTHETIC"])
