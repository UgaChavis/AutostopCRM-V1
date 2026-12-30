from __future__ import annotations

import ast
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

if __package__:
    from tests.source_path_support import prepend_source_path
else:
    from source_path_support import prepend_source_path

prepend_source_path()

from minimal_kanban.models import CashBox, CashTransaction  # noqa: E402
from minimal_kanban.services.bundle_draft import BundleDraft, DraftCards, detach_card  # noqa: E402
from minimal_kanban.services.card_service import CardService  # noqa: E402
from minimal_kanban.services.errors import ServiceError  # noqa: E402


class CardBundlePolicyTests(unittest.TestCase):
    def setUp(self):
        self.service = CardService.__new__(CardService)
        self.service._logger = Mock()
        self.source = {
            name: [{"nested": ["original"]}]
            for name in (
                "columns",
                "cashboxes",
                "cash_transactions",
                "inventory_items",
                "inventory_movements",
                "stickies",
                "events",
            )
        }
        self.source["cards"] = [
            SimpleNamespace(id=value, client_id=f"client-{value}", position=i, nested=["original"])
            for i, value in enumerate(("card", "other"))
        ]
        self.source["clients"] = [
            SimpleNamespace(id=f"client-{value}", nested=["original"])
            for value in ("card", "other")
        ]
        self.source["settings"] = {"nested": ["original"]}
        self.signature = object()
        self.service._store = Mock()
        self.service._store.read_bundle_with_signature.return_value = (self.source, self.signature)

    def read_draft(self, card_id):
        return self.service._read_card_bundle_for_update(card_id)

    def test_four_domain_policy_isolates_nested_mutations_without_writing(self):
        before = deepcopy(self.source)
        draft = self.read_draft("card")
        self.assertIsInstance(draft, BundleDraft)
        self.assertIs(draft.source, self.source)
        self.assertIs(draft.signature, self.signature)
        for domain in ("columns", "cashboxes", "cash_transactions", "inventory_items"):
            self.assertIsNot(draft[domain][0], self.source[domain][0])
            draft[domain][0]["nested"].append("uncommitted")
        draft["cards"][0].nested.append("uncommitted")
        draft["clients"][0].nested.append("uncommitted")
        draft["settings"]["nested"].append("uncommitted")
        draft["events"].append({"pending": True})
        self.assertEqual(self.source, before)
        self.service._store.read_bundle_with_signature.assert_called_once_with()
        self.assertEqual(len(self.service._store.mock_calls), 1)

    def test_ready_draft_detaches_settings_once_and_keeps_nested_aliases(self):
        copies = []

        class Extension:
            def __deepcopy__(self, memo):
                copies.append(self)
                return Extension()

        rows = [{"value": ["12.34"], "extension": Extension()}]
        settings = self.source["settings"] = {"rows": rows, "same": rows}
        settings["self"] = settings
        draft = BundleDraft(self.source, domains=("cashboxes", "cash_transactions", "settings"))
        detached = draft["settings"]
        self.assertEqual(copies, [rows[0]["extension"]])
        self.assertIs(detached["same"], detached["rows"])
        self.assertIs(detached["self"], detached)
        self.assertIsNot(detached["rows"][0]["extension"], rows[0]["extension"])
        detached["rows"][0]["value"].append("uncommitted")
        self.assertEqual(rows[0]["value"], ["12.34"])

    def test_selected_cash_domains_are_detached_without_rebuilding_money_fields(self):
        box = CashBox("box", "Counter", 1, "created", "updated")
        entry = CashTransaction(
            "tx",
            box.id,
            "expense",
            12345,
            "  exact  ",
            "created",
            "actor",
            "api",
            registration_seq=7,
        )
        self.source.update(cashboxes=[box], cash_transactions=[entry, entry])
        draft = BundleDraft(self.source, domains=("cashboxes", "cash_transactions"))
        self.assertEqual(draft["cashboxes"], deepcopy(self.source["cashboxes"]))
        self.assertEqual(draft["cash_transactions"], deepcopy(self.source["cash_transactions"]))
        self.assertIs(draft["cash_transactions"][0], draft["cash_transactions"][1])
        draft["cashboxes"][0].name = "New"
        draft["cash_transactions"][0].amount_minor = 1
        self.assertEqual((box.name, entry.amount_minor), ("Counter", 12345))

    def test_unaffected_objects_share_identity_but_lists_and_reordered_neighbors_do_not(self):
        draft = self.read_draft("card")
        for domain in ("inventory_movements", "stickies", "events"):
            self.assertIsNot(draft[domain], self.source[domain])
            self.assertIs(draft[domain][0], self.source[domain][0])
        self.assertIs(draft["cards"][1], self.source["cards"][1])
        self.assertIs(draft["clients"][1], self.source["clients"][1])
        detach_card(draft["cards"], draft["cards"][1]).position = 5
        self.assertEqual(self.source["cards"][1].position, 1)
        self.assertEqual(draft["cards"][1].position, 5)

    def test_detaching_neighbours_does_not_rescan_the_column_for_each_card(self):
        class CountedCards(DraftCards):
            visits = 0

            def __iter__(self):
                for item in super().__iter__():
                    self.visits += 1
                    yield item

        source = [SimpleNamespace(position=i) for i in range(100)]
        cards = CountedCards(source, source)
        for item in source:
            detach_card(cards, item).position += 1
        self.assertLessEqual(cards.visits, len(source))
        self.assertEqual([item.position for item in source], list(range(100)))
        self.assertEqual([item.position for item in cards], list(range(1, 101)))

    def test_detach_checks_identity_if_the_draft_was_reordered_or_shortened(self):
        first, second, last = [SimpleNamespace(position=1) for _ in range(3)]
        source = [first, second, last]
        cards = DraftCards(source, source)
        cards.reverse()
        detach_card(cards, first).position = 4
        self.assertIs(cards[0], last)
        self.assertEqual(cards[2].position, 4)
        cards.pop()
        detach_card(cards, last).position = 3
        self.assertEqual(cards[0].position, 3)
        self.assertIs(cards[1], second)
        self.assertEqual([item.position for item in source], [1, 1, 1])

    def test_card_id_error_contract_and_none_semantics_match_original_policy(self):
        for value in ("", False, 0, "unknown", " card "):
            with self.subTest(card_id=value):
                with self.assertRaises(ServiceError) as caught:
                    self.read_draft(value)
                error = caught.exception
                missing = not value
                self.assertEqual(
                    (error.code, error.message, error.status_code, error.details),
                    (
                        "validation_error" if missing else "not_found",
                        "Нужно передать card_id." if missing else "Карточка не найдена.",
                        400 if missing else 404,
                        {"field": "card_id"} if missing else {"card_id": value},
                    ),
                )
        unselected = self.read_draft(None)
        self.assertIs(unselected["cards"][0], self.source["cards"][0])
        self.assertIs(unselected["clients"][0], self.source["clients"][0])
        self.assertIsNot(unselected["cash_transactions"][0], self.source["cash_transactions"][0])

    def test_helper_forwards_original_card_id_and_exact_domains(self):
        result = object()
        self.service._read_bundle_for_update = Mock(return_value=result)
        for value in (None, False, 0, "", " card ", object()):
            with self.subTest(card_id=value):
                self.assertIs(self.read_draft(value), result)
                self.service._read_bundle_for_update.assert_called_with(
                    "columns", "cashboxes", "cash_transactions", "inventory_items", card_id=value
                )
        self.assertEqual(self.service._read_bundle_for_update.call_count, 6)

    def test_four_domain_policy_callers(self):
        expected = {
            "card_service.py": {
                "set_card_board_summary",
                "set_card_ai_autofill",
                "cleanup_card_content",
                "run_full_card_enrichment",
                "_set_card_ai_autofill_with_agent_control",
                "_run_full_card_enrichment_with_agent_control",
                "reopen_repair_order",
                "_replace_repair_order_rows",
                "set_repair_order_status",
                "autofill_repair_order",
                "start_card_timer",
                "stop_card_timer",
                "set_card_indicator",
                "archive_card",
                "restore_card",
            },
            "card_attachments.py": {
                "add_card_attachment",
                "remove_card_attachment",
                "get_attachment_download",
                "get_card_attachment",
                "read_card_attachment",
            },
        }
        directory = Path(__file__).resolve().parents[1] / "src/minimal_kanban/services"
        for filename, names in expected.items():
            tree = ast.parse((directory / filename).read_text(encoding="utf-8"))
            calls = {}
            for cls in (node for node in tree.body if isinstance(node, ast.ClassDef)):
                for method in (node for node in cls.body if isinstance(node, ast.FunctionDef)):
                    selected = [
                        node
                        for node in ast.walk(method)
                        if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "_read_card_bundle_for_update"
                    ]
                    if selected:
                        self.assertEqual(len(selected), 1)
                        calls[method.name] = selected[0]
            self.assertEqual(set(calls), names)
            for name, call in calls.items():
                expression = (
                    "card_id" if name == "get_attachment_download" else 'payload.get("card_id", "")'
                )
                self.assertEqual(
                    ast.dump(call.args[0]), ast.dump(ast.parse(expression, mode="eval").body)
                )
                self.assertEqual(call.keywords, [])

    def test_native_print_uses_fresh_event_only_draft_after_backend(self):
        directory = Path(__file__).resolve().parents[1] / "src/minimal_kanban/services"
        tree = ast.parse((directory / "card_service.py").read_text(encoding="utf-8"))
        service = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "CardService"
        )
        method = next(
            node
            for node in service.body
            if isinstance(node, ast.FunctionDef) and node.name == "print_repair_order_documents"
        )
        calls = [
            node
            for node in ast.walk(method)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        ]
        (snapshot,) = [node for node in calls if node.func.attr == "read_bundle"]
        (prepared,) = [node for node in calls if node.func.attr == "prepare_print_documents"]
        (backend,) = [node for node in calls if node.func.attr == "print_prepared_documents"]
        (draft,) = [node for node in calls if node.func.attr == "_read_bundle_for_update"]
        (saved,) = [node for node in calls if node.func.attr == "_save_bundle"]

        # Preparation reads only; the audit draft is acquired after the slow
        # backend and must not select a card which may have been deleted.
        self.assertLess(snapshot.lineno, prepared.lineno)
        self.assertLess(prepared.lineno, backend.lineno)
        self.assertLess(backend.lineno, draft.lineno)
        self.assertLess(draft.lineno, saved.lineno)
        self.assertEqual((draft.args, draft.keywords), ([], []))
        self.assertFalse(any(node.func.attr == "_read_card_bundle_for_update" for node in calls))
