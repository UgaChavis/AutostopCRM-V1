from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from scripts.audit_store_shipments import audit


class StoreShipmentAuditTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "id": "r",
            "quantity": "3,00",
            "inventory_item_id": "",
            "inventory_movement_id": "",
        }
        self.card = {"id": "c", "repair_order": {"number": "123", "materials": [self.row]}}
        self.item = {"id": "i", "partId": "p", "qty": 3, "source": "local"}
        self.order = {"id": "o", "status": "COMPLETED", "items": [self.item]}
        self.shipment = {
            "id": "s",
            "kind": "SHIPMENT",
            "status": "COMPLETED",
            "orderId": "o",
            "comment": "Private\n[repair-store c 123 r i a,b]",
            "items": [{"partId": "p", "qty": 3}],
        }
        self.moves = [
            {"id": mid, "operationId": "s", "movementType": "SHIPMENT", "partId": "p", "qty": qty}
            for mid, qty in (("a", 1), ("b", 2))
        ]
        self.data = {
            "cards": [self.card],
            "orders": [self.order],
            "operations": [self.shipment],
            "movements": self.moves,
            "staffReviews": {
                "s": {"movementIds": ["a", "b"], "markers": ["[repair-store c 123 r i a,b]"]}
            },
        }

    def test_split_fifo_matches_one_row_even_when_other_purchase_has_same_name(self):
        self.order["customerName"] = self.card["customer_name"] = "Private"
        before = deepcopy(self.data)
        self.assertEqual(
            audit(self.data), {"counts": {"linked": 1}, "review": [], "reserved_lines": 0}
        )
        self.assertEqual(self.data, before)
        self.shipment["comment"] = None
        self.order["comment"] = "[repair-store c 123 r i a,b]"
        self.assertEqual(audit(self.data)["counts"], {"unclassified": 1})
        self.shipment["comment"] = "[standalone-store]"
        self.assertEqual(audit(self.data)["counts"], {"unverified_reference": 1})
        self.data["staffReviews"]["s"]["markers"] = ["[standalone-store]"]
        self.assertEqual(audit(self.data)["counts"], {"standalone": 1})

    def test_inherited_customer_markers_require_an_independent_review_after_issue(self):
        del self.data["staffReviews"]
        for marker in ("[standalone-store]", "[repair-store c 123 r i a,b]"):
            with self.subTest(marker=marker):
                self.order["comment"] = marker
                self.shipment["comment"] = self.order["comment"]
                self.shipment["staffReviewed"] = True
                self.assertEqual(
                    audit(self.data)["review"], [{"operation": 1, "status": "unverified_reference"}]
                )
                stale = {"s": {"movementIds": ["old"], "markers": [marker]}}
                self.assertEqual(
                    audit(self.data | {"staffReviews": stale})["counts"],
                    {"unverified_reference": 1},
                )

    def test_reservations_and_annulled_operations_are_not_issues(self):
        self.shipment["status"] = "ANNULLED"
        self.order["status"] = "READY"
        self.order["items"].append(self.item | {"source": "supplier", "id": "x"})
        self.moves.clear()
        self.assertEqual(audit(self.data), {"counts": {}, "review": [], "reserved_lines": 1})
        self.order["archivedAt"] = "2026-01-01"
        self.assertEqual(audit(self.data)["reserved_lines"], 0)

    def test_review_broken_links_and_double_issue_without_returning_input(self):
        for field, key, value, status in (
            ("row", "inventory_movement_id", "Private", "possible_double_issue"),
            ("row", "quantity", "1", "wrong_part_or_quantity"),
            ("row", "id", "Private", "missing_material"),
            ("shipment", "comment", "[repair-store c 123 r i b,x]", "wrong_item_or_movement"),
            ("shipment", "comment", "[repair-store c 123 r i a,a,a]", "ambiguous"),
            ("shipment", "comment", "[repair-store Private]", "invalid_reference"),
            ("item", "partId", "Private", "inconsistent_sale"),
            ("order", "status", "RETURNED", "missing_or_inactive_order"),
        ):
            with self.subTest(status=status):
                record = getattr(self, field)
                old = record[key]
                record[key] = value
                review = self.data["staffReviews"]["s"]
                markers = review["markers"]
                if key == "comment":
                    review["markers"] = [value]
                result = audit(self.data)
                record[key] = old
                review["markers"] = markers
                self.assertEqual(result["counts"], {status: 1})
                self.assertEqual(result["review"][0]["operation"], 1)
                self.assertNotIn("Private", json.dumps(result))

    def test_orphaned_movement_and_missing_operation_totals_reported_separately(self):
        self.moves[0]["operationId"] = None
        self.assertEqual(
            audit(self.data)["counts"],
            {"missing_or_inactive_shipment": 1, "missing_or_inconsistent_movements": 1},
        )
        self.moves.append(self.moves[0])
        with self.assertRaises(ValueError):
            audit(self.data)

    def test_two_complete_shipments_cannot_both_claim_one_material(self):
        self.data["orders"].append(self.order | {"id": "other", "items": [self.item | {"id": "x"}]})
        self.data["operations"].append(
            self.shipment
            | {"id": "other", "orderId": "other", "comment": "[repair-store c 123 r x z]"}
        )
        self.moves.append(self.moves[0] | {"id": "z", "operationId": "other", "qty": 3})
        self.data["staffReviews"]["other"] = {
            "movementIds": ["z"],
            "markers": ["[repair-store c 123 r x z]"],
        }
        self.assertEqual(audit(self.data)["counts"], {"ambiguous": 2})

        second = self.data["staffReviews"]["other"]["markers"][0]
        for markers in (["[repair-store broken]", second], [second, "[repair-store broken]"]):
            self.data["operations"][1]["comment"] = "\n".join(markers)
            self.data["staffReviews"]["other"] = {"movementIds": ["z"], "markers": markers}
            with self.subTest(markers=markers):
                self.assertEqual(
                    audit(self.data)["counts"], {"ambiguous": 1, "invalid_reference": 1}
                )
            del self.data["staffReviews"]["other"]
            self.assertEqual(audit(self.data)["counts"], {"linked": 1, "unverified_reference": 1})

    def test_an_incomplete_second_issue_prevents_clearance_of_same_sale(self):
        second = self.shipment | {"id": "other", "items": [{"partId": "p", "qty": 1}]}
        self.data["operations"].append(second)
        review = self.data["staffReviews"]["s"]
        for marker in (self.shipment["comment"].splitlines()[-1], "[standalone-store]"):
            self.shipment["comment"] = marker
            review["markers"] = [marker]
            for moves, problem in (
                ([], "missing_or_inconsistent_movements"),
                ([self.moves[0] | {"id": "z", "operationId": "other"}], "inconsistent_sale"),
            ):
                with self.subTest(marker=marker, problem=problem):
                    result = audit(self.data | {"movements": self.moves + moves})
                    self.assertEqual(result["counts"], {"ambiguous": 1, problem: 1})
                    self.assertEqual(
                        result["review"],
                        [
                            {"operation": 1, "status": "ambiguous", "duplicate_reference": True},
                            {"operation": 2, "status": problem, "duplicate_reference": True},
                        ],
                    )
        second["status"] = "ANNULLED"
        self.assertEqual(audit(self.data)["counts"], {"standalone": 1})

    def test_cli_redacts_input_and_rejects_missing_arrays(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.json"
            script = Path(__file__).resolve().parents[1] / "scripts" / "audit_store_shipments.py"
            for payload, code in ((self.data, 0), ({"name": "Private"}, 2)):
                path.write_text(json.dumps(payload), encoding="utf-8")
                before = path.read_bytes()
                result = subprocess.run(
                    [sys.executable, str(script), str(path)], capture_output=True, check=False
                )
                self.assertEqual(result.returncode, code)
                self.assertEqual(before, path.read_bytes())
                self.assertNotIn(b"Private", result.stdout + result.stderr)
                if not code:
                    self.assertEqual(json.loads(result.stdout)["counts"], {"linked": 1})
