from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.source_path_support import ensure_source_path, prepend_scripts_path

ensure_source_path()
prepend_scripts_path()

from manager_structure_template import build_reference
from sync_manager_structure_instructions import (
    A5_POINTER,
    canonical_instructions,
    prepare,
    retained_graph_shape,
    unchanged_scope_digest,
)
from sync_manager_structure_instructions import main as sync_main

from minimal_kanban.services.errors import ServiceError
from minimal_kanban.services.manager_structure import SCHEMA, ManagerStructureService
from tests.manager_tool_catalog_fixture import fixture_bundle


class RetainedGraphShapeTests(unittest.TestCase):
    def setUp(self):
        self.graph = json.loads(
            (Path(__file__).resolve().parents[1] / "templates/manager_structure.json").read_text(
                encoding="utf-8"
            )
        )
        self.graph["elements"] = [n for n in self.graph["elements"] if n["id"] != "K1"]
        self.graph["relations"] = [
            edge for edge in self.graph["relations"] if "K1" not in (edge["from"], edge["to"])
        ]

    def with_website(self):
        graph = copy.deepcopy(self.graph)
        graph["elements"].append({"id": "K1"})
        graph["relations"].append({"id": "website", "from": "M2", "to": "K1"})
        return graph

    def test_accepts_retained_map_and_additive_website(self):
        self.assertTrue(retained_graph_shape(self.graph))
        self.assertTrue(retained_graph_shape(self.with_website()))

    def test_rejects_missing_core_and_changed_automotive_parent(self):
        graph = copy.deepcopy(self.graph)
        graph["elements"][0]["id"] = "UNEXPECTED"
        self.assertFalse(retained_graph_shape(graph))
        graph = copy.deepcopy(self.graph)
        next(node for node in graph["elements"] if node["id"] == "E2")["parent"] = "K1"
        self.assertFalse(retained_graph_shape(graph))

    def test_rejects_website_with_wrong_parent_or_connection(self):
        graph = self.with_website()
        graph["elements"][-1]["parent"] = "E1"
        self.assertFalse(retained_graph_shape(graph))
        graph = self.with_website()
        graph["relations"][-1]["from"] = "E1"
        self.assertFalse(retained_graph_shape(graph))
        graph = self.with_website()
        graph["relations"].pop()
        self.assertFalse(retained_graph_shape(graph))


def graph_fixture() -> dict:
    return {
        "version": 7,
        "schema_version": SCHEMA,
        "canvas": {"width": 900, "height": 500},
        "elements": [
            {
                "id": "E1",
                "title": "Источник",
                "kind": "module",
                "x": 100,
                "y": 100,
                "width": 120,
                "height": 100,
                "instruction": "Старое",
                "color": "#123456",
                "indicator": "red",
                "indicator_mode": "manual",
                "indicator_state": "yellow",
            },
            {
                "id": "E2",
                "title": "Получатель",
                "kind": "module",
                "x": 500,
                "y": 100,
                "width": 120,
                "height": 100,
                "instruction": "Тоже старое",
                "parent": "E1",
            },
        ],
        "relations": [
            {
                "id": "L1",
                "from": "E1",
                "to": "E2",
                "kind": "exchange",
                "direction": "both",
                "route_mode": "manual",
                "path": "M220 150 C280 80 420 80 500 150",
                "label_mode": "manual",
                "label_x": 360,
                "label_y": 45,
                "color": "#654321",
                "auto_hidden_label": False,
            },
        ],
        "receipts": {},
        "tool_statuses": {
            "demo.inspect": {
                "state": "working",
                "updated_at": "synthetic",
                "updated_by": "synthetic-owner",
            }
        },
    }


class ManagerInstructionRefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "manager_structure.json"
        self.before = graph_fixture()
        self.file.write_text(json.dumps(self.before), encoding="utf-8")
        self.service = ManagerStructureService(self.file)
        owner = patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "ADMIN"})
        owner.start()
        self.addCleanup(owner.stop)

    def request(self, **overrides):
        return {
            "expected_version": 7,
            "idempotency_key": "instruction-test-001",
            "operation": "upsert_element",
            "element": {"id": "E2", "instruction": "Новое"},
            "_operator_session": {
                "is_admin": True,
                "username": "admin",
                "token": "synthetic-session",
            },
            **overrides,
        }

    def test_instruction_only_preserves_exact_routes_styles_statuses_and_preview(self):
        stored = self.file.read_bytes()
        with (
            patch.object(
                self.service,
                "_prepare_manual_routes",
                side_effect=AssertionError("instruction update must not reanchor"),
            ),
            patch.object(
                self.service,
                "_verify_manual_routes",
                side_effect=AssertionError("instruction update cannot change route conflicts"),
            ),
        ):
            preview = self.service.apply(self.request(preview=True))
            self.assertEqual(self.file.read_bytes(), stored)
            self.assertEqual(preview["diagram"]["relations"], self.before["relations"])
            result = self.service.apply(self.request())
            self.assertEqual(result["version"], 8)
            self.assertTrue(self.service.apply(self.request())["deduplicated"])
        saved = json.loads(self.file.read_text(encoding="utf-8"))
        expected = copy.deepcopy(self.before)
        expected["elements"][1]["instruction"] = "Новое"
        for field in ("canvas", "elements", "relations", "tool_statuses"):
            self.assertEqual(saved[field], expected[field])
        self.assertNotIn("from_anchor", saved["relations"][0])

    def test_instruction_only_keeps_rights_cas_text_and_idempotency_guards(self):
        stored = self.file.read_bytes()
        for overrides in (
            {"_operator_session": {"is_admin": False, "username": "viewer"}},
            {"expected_version": 6},
            {"element": {"id": "E2", "instruction": "x" * 30001}},
            {"element": {"id": "E99", "instruction": "missing node"}},
        ):
            with self.subTest(overrides=list(overrides)), self.assertRaises(ServiceError):
                self.service.apply(self.request(**overrides))
            self.assertEqual(self.file.read_bytes(), stored)
        self.service.apply(self.request())
        with self.assertRaisesRegex(ServiceError, "Ключ уже использован"):
            self.service.apply(self.request(element={"id": "E2", "instruction": "other"}))

    def test_other_upserts_still_prepare_manual_routes(self):
        with patch.object(
            self.service, "_prepare_manual_routes", wraps=self.service._prepare_manual_routes
        ) as prepare_routes:
            for extra in ({"x": 500}, {"parent": "E1"}):
                self.service.apply(
                    self.request(
                        preview=True, element={"id": "E2", "instruction": "Новое", **extra}
                    )
                )
        self.assertEqual(prepare_routes.call_count, 2)

    def test_retained_baseline_conflict_allows_text_only_and_keeps_normal_geometry_gate(self):
        graph = json.loads(
            (
                Path(__file__).resolve().parents[1] / "templates" / "manager_structure.json"
            ).read_text(encoding="utf-8")
        )
        graph.update(version=7, receipts={}, tool_statuses=self.before["tool_statuses"])
        self.file.write_text(json.dumps(graph), encoding="utf-8")
        self.service.apply(self.request())
        expected = copy.deepcopy(graph)
        next(n for n in expected["elements"] if n["id"] == "E2")["instruction"] = "Новое"
        saved = json.loads(self.file.read_text(encoding="utf-8"))
        for field in ("canvas", "elements", "relations", "tool_statuses"):
            self.assertEqual(saved[field], expected[field])
        with patch.object(
            self.service, "_verify_manual_routes", wraps=self.service._verify_manual_routes
        ) as verify_routes:
            self.service.apply(
                self.request(
                    expected_version=8,
                    idempotency_key="instruction-normal-002",
                    element={
                        "id": "E2",
                        "instruction": "More",
                        "x": next(node for node in graph["elements"] if node["id"] == "E2")["x"],
                    },
                )
            )
        verify_routes.assert_called_once()

    def test_builder_preserves_full_instruction_explicit_indicators_colors_and_routes(self):
        source = self.root / "blueprint.json"
        graph = graph_fixture()
        graph["elements"][0]["purpose"] = "Short purpose"
        graph["elements"][1].update(color="#abcdef", indicator="off")
        graph["relations"][0]["from_anchor"] = {"side": "right", "offset": 0.5}
        graph["relations"][0]["to_anchor"] = {"side": "left", "offset": 0.5}
        source.write_text(json.dumps(graph), encoding="utf-8")

        class LocalClient:
            def __init__(self):
                self.data = {
                    "version": 0,
                    "canvas": graph["canvas"],
                    "elements": [],
                    "relations": [],
                }

            def read(self):
                return copy.deepcopy(self.data)

            def apply(self, version, operation, **fields):
                assert version == self.data["version"]
                target = "elements" if operation == "upsert_element" else "relations"
                self.data[target].append(fields["element" if target == "elements" else "relation"])
                self.data["version"] += 1
                return {"version": self.data["version"]}

        with patch("manager_structure_template.REFERENCE", source):
            built = build_reference(LocalClient())
        expected = copy.deepcopy(graph["elements"])
        expected[0].pop("purpose")
        self.assertEqual(built["elements"], expected)
        self.assertEqual(built["relations"], graph["relations"])

    def test_offline_preparation_excludes_private_state_and_preserves_geometry(self):
        instructions = {"E1": "Canonical one", "E2": "Canonical two"}
        result = prepare(self.before, instructions)
        self.assertEqual(self.before, graph_fixture())
        self.assertEqual(result["template"]["relations"], self.before["relations"])
        self.assertEqual(result["template"]["canvas"], self.before["canvas"])
        self.assertNotIn("tool_statuses", result["template"])
        self.assertNotIn("receipts", result["blueprint"])
        self.assertNotIn("synthetic-owner", json.dumps(result))
        self.assertEqual([p["expected_version"] for p in result["patch"]["apply_requests"]], [7, 8])
        self.assertEqual(
            [p["expected_version"] for p in result["patch"]["preview_requests"]], [7, 7]
        )
        for request in result["patch"]["apply_requests"]:
            self.assertEqual(set(request["element"]), {"id", "instruction"})
        with self.assertRaisesRegex(ValueError, "exact node set"):
            prepare(self.before, {"E1": "partial"})

    def test_instruction_scope_preserves_outside_text_and_covers_it_in_digest(self):
        graph = copy.deepcopy(self.before)
        del graph["elements"][1]["instruction"]
        instructions = {"E1": "Canonical one", "E2": "Canonical two"}
        updates = {"elements": {"E2": {"lines": ["Visible summary"]}}}
        scope = {"E1"}

        result = prepare(graph, instructions, text_updates=updates, instruction_scope=scope)

        self.assertEqual(result["patch"]["instruction_scope"], ["E1"])
        changes = [request["element"] for request in result["patch"]["apply_requests"]]
        self.assertEqual(
            changes,
            [
                {"id": "E1", "instruction": "Canonical one"},
                {"id": "E2", "lines": ["Visible summary"]},
            ],
        )
        self.assertNotIn("instruction", result["template"]["elements"][1])
        expected_digest = result["patch"]["unchanged_scope_digest"]
        self.assertEqual(
            unchanged_scope_digest(
                {**graph, **result["template"]}, updates, instruction_scope=scope
            ),
            expected_digest,
        )
        graph["elements"][1]["instruction"] = "Out-of-scope edit"
        self.assertNotEqual(
            unchanged_scope_digest(graph, updates, instruction_scope=scope), expected_digest
        )
        with self.assertRaisesRegex(ValueError, "unknown modules: UNKNOWN"):
            prepare(graph, instructions, instruction_scope={"UNKNOWN"})
        with self.assertRaisesRegex(ValueError, "requested modules"):
            prepare(graph, {"E2": "Outside scope"}, instruction_scope=scope)

    def test_armtek_text_updates_match_the_portable_template_and_reference(self):
        root = Path(__file__).resolve().parents[1]
        paths = {
            "template": root / "templates/manager_structure.json",
            "blueprint": root
            / "src/minimal_kanban/web_app_assets/source/manager_infrastructure.json",
            "updates": root / "scripts/manager_structure_armtek_text_updates.json",
        }
        documents = {
            key: json.loads(path.read_text(encoding="utf-8")) for key, path in paths.items()
        }
        graph = {**documents["template"], "version": 0}
        instructions = {node["id"]: node["instruction"] for node in graph["elements"]}
        result = prepare(graph, instructions, documents["blueprint"], documents["updates"])

        self.assertEqual(result["patch"]["apply_requests"], [])
        self.assertEqual(result["template"], documents["template"])
        self.assertEqual(result["blueprint"], documents["blueprint"])
        self.assertEqual(instructions["A5"], A5_POINTER)
        for ident in ("E9", "F1", "F2", "F4"):
            with self.subTest(module=ident):
                self.assertIn("ARMTEK", instructions[ident])

    def test_resume_checks_original_values_after_partial_apply(self):
        instructions = {"E1": "Canonical one", "E2": "Canonical two"}
        initial = prepare(self.before, instructions, baseline_graph=self.before)["patch"]
        session = self.request()["_operator_session"]
        self.service.apply({**initial["apply_requests"][0], "_operator_session": session})
        self.service.apply(
            self.request(expected_version=8, element={"id": "E2", "title": "New title"})
        )

        current = json.loads(self.file.read_text(encoding="utf-8"))
        resumed = prepare(current, instructions, baseline_graph=self.before)
        self.assertEqual(resumed["template"]["elements"][1]["title"], "New title")
        self.assertEqual(resumed["patch"]["baseline_version"], 7)
        (pending,) = resumed["patch"]["apply_requests"]
        self.assertEqual(pending["expected_version"], 9)
        self.assertEqual(pending["element"], {"id": "E2", "instruction": "Canonical two"})

        self.service.apply(
            self.request(
                expected_version=9,
                idempotency_key="instruction-owner-edit",
                element={"id": "E2", "instruction": "Owner instruction"},
            )
        )
        with self.assertRaises(ServiceError) as caught:
            self.service.apply({**pending, "_operator_session": session})
        self.assertEqual(caught.exception.status_code, 409)
        current = json.loads(self.file.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, r"E2\.instruction changed since the baseline"):
            prepare(current, instructions, baseline_graph=self.before)
        self.assertEqual(current["elements"][1]["instruction"], "Owner instruction")

    def test_resume_rejects_reconnected_relation_with_pending_text(self):
        current = copy.deepcopy(self.before)
        current["relations"][0].update(
            {"from": "E2", "to": "E1", "path": "M500 150 C420 80 280 80 220 150"}
        )
        with self.assertRaisesRegex(ValueError, r"L1\.from changed since the baseline"):
            prepare(
                current,
                {node["id"]: node["instruction"] for node in self.before["elements"]},
                text_updates={"relations": {"L1": {"protocol": "Supply terms"}}},
                baseline_graph=self.before,
            )

    def test_resume_rejects_owner_restoring_value_after_confirmed_write(self):
        instructions = {"E1": "Canonical one", "E2": "Canonical two"}
        initial = prepare(self.before, instructions, baseline_graph=self.before)["patch"]
        request = initial["apply_requests"][0]
        session = self.request()["_operator_session"]
        receipt = self.service.apply({**request, "_operator_session": session})
        readback = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(readback["elements"][0]["instruction"], "Canonical one")
        applied = [
            {"request": request, "receipt": receipt, "readback_version": readback["version"]}
        ]
        resumed = prepare(
            readback, instructions, baseline_graph=self.before, applied_receipts=applied
        )
        (pending,) = resumed["patch"]["apply_requests"]
        self.assertEqual(pending["element"]["id"], "E2")

        self.service.apply(
            self.request(
                expected_version=readback["version"],
                idempotency_key="owner-restores-original-instruction",
                element={"id": "E1", "instruction": self.before["elements"][0]["instruction"]},
            )
        )
        replay = self.service.apply({**request, "_operator_session": session})
        self.assertTrue(replay["deduplicated"])
        current = json.loads(self.file.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(
            ValueError, r"E1\.instruction changed after its confirmed write"
        ):
            prepare(current, instructions, baseline_graph=self.before, applied_receipts=applied)
        self.assertEqual(
            current["elements"][0]["instruction"], self.before["elements"][0]["instruction"]
        )

        fake = copy.deepcopy(applied)
        fake[0]["receipt"]["version"] = current["version"]
        with self.assertRaisesRegex(ValueError, "Invalid applied receipt #1 request or version"):
            prepare(current, instructions, baseline_graph=self.before, applied_receipts=fake)
        fake = copy.deepcopy(applied)
        fake[0]["request"]["element"]["title"] = "Outside refresh"
        with self.assertRaisesRegex(ValueError, r"Invalid applied receipt #1 field E1\.title"):
            prepare(readback, instructions, baseline_graph=self.before, applied_receipts=fake)

    def test_armtek_relation_requires_correct_endpoints_even_with_no_change(self):
        root = Path(__file__).resolve().parents[1]
        updates = json.loads(
            (root / "scripts/manager_structure_armtek_text_updates.json").read_text(
                encoding="utf-8"
            )
        )
        graph = json.loads((root / "templates/manager_structure.json").read_text(encoding="utf-8"))
        graph["version"] = 7
        l19 = next(item for item in graph["relations"] if item["id"] == "L19")
        l19["route_mode"] = "auto"
        wrong_graph = copy.deepcopy(graph)
        wrong_l19 = next(item for item in wrong_graph["relations"] if item["id"] == "L19")
        wrong_l19["from"] = "D1"
        for current, baseline in (
            (wrong_graph, wrong_graph),
            (wrong_graph, graph),
            (graph, wrong_graph),
        ):
            with self.subTest(
                current_is_wrong=current is wrong_graph, baseline_is_wrong=baseline is wrong_graph
            ):
                with self.assertRaisesRegex(ValueError, "L19 must connect F1 → F2"):
                    prepare(
                        current,
                        {},
                        text_updates=updates,
                        instruction_scope=set(),
                        baseline_graph=baseline,
                        applied_receipts=[],
                    )

    def test_scoped_cli_preserves_custom_module_and_relation_and_requires_receipts(self):
        graph = copy.deepcopy(self.before)
        graph["elements"].append(
            {
                **graph["elements"][1],
                "id": "X1",
                "x": 700,
                "parent": None,
                "instruction": "Owner module",
            }
        )
        graph["relations"].append(
            {
                **graph["relations"][0],
                "id": "L80",
                "from": "E2",
                "to": "X1",
                "path": "M620 150 H700",
                "label_x": 660,
                "description": "Owner relation",
            }
        )
        graph["version"] += 1
        self.file.write_text(json.dumps(graph), encoding="utf-8")
        baseline = self.root / "baseline.json"
        baseline.write_text(json.dumps(self.before), encoding="utf-8")
        modules = self.root / "docs/agent/modules"
        modules.mkdir(parents=True)
        (modules / "E1.md").write_text("New instruction", encoding="utf-8")
        receipts = self.root / "receipts.json"
        receipts.write_text("[]", encoding="utf-8")
        output = self.root / "patch.json"
        base_args = ["--graph", str(self.file), "--manager-root", str(self.root)]
        args = [
            *base_args,
            "--instruction-scope",
            "E1",
            "--baseline-graph",
            str(baseline),
            "--patch-output",
            str(output),
        ]
        with patch("sys.stderr", io.StringIO()) as stderr, self.assertRaises(SystemExit):
            sync_main(args)
        self.assertIn("must be used together", stderr.getvalue())
        self.assertFalse(output.exists())
        stored = self.file.read_bytes()
        with patch("sys.stdout", io.StringIO()):
            self.assertEqual(sync_main([*args, "--applied-receipts", str(receipts)]), 0)
        plan = json.loads(output.read_text(encoding="utf-8"))
        (change,) = plan["apply_requests"]
        self.assertEqual(change["element"], {"id": "E1", "instruction": "New instruction"})
        self.assertEqual(
            plan["unchanged_scope_digest"], unchanged_scope_digest(graph, instruction_scope={"E1"})
        )
        self.assertEqual(self.file.read_bytes(), stored)
        with patch("sys.stderr", io.StringIO()) as stderr, self.assertRaises(SystemExit):
            sync_main(base_args)
        self.assertIn("Expected retained core", stderr.getvalue())

    def test_canonical_docs_bundle_parity_and_stable_a5_pointer(self):
        modules = self.root / "docs/agent/modules"
        modules.mkdir(parents=True)
        bundle = fixture_bundle()
        (self.root / "REVISION").write_text(bundle["source_revision"], encoding="utf-8")
        (modules / "E1.md").write_text("Full instruction", encoding="utf-8")
        (modules / "E2.md").write_text(bundle["modules"][0]["instruction_text"], encoding="utf-8")
        self.assertEqual(
            canonical_instructions(self.before, self.root, bundle)["E1"], "Full instruction"
        )
        (modules / "E2.md").write_text("Drift", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Pinned bundle differs"):
            canonical_instructions(self.before, self.root, bundle)
        (modules / "A5.md").write_text("Long catalog" * 4000, encoding="utf-8")
        graph = {"elements": [{"id": "A5"}]}
        self.assertEqual(canonical_instructions(graph, self.root)["A5"], A5_POINTER)

    def test_offline_role_text_patch_applies_without_touching_geometry_or_private_state(self):
        updates = {
            "elements": {
                "E1": {
                    "title": "Director",
                    "description": "Manual role",
                    "lines": ["Tasks", "Experience"],
                }
            },
            "relations": {"L1": {"description": "Task and acceptance", "protocol": "Role queue"}},
        }
        result = prepare(
            self.before, {"E1": "Canonical one", "E2": "Canonical two"}, text_updates=updates
        )
        self.assertEqual(self.before, graph_fixture())
        stored = self.file.read_bytes()
        with (
            patch.object(
                self.service, "_prepare_manual_routes", side_effect=AssertionError("route")
            ),
            patch.object(
                self.service, "_verify_manual_routes", side_effect=AssertionError("route")
            ),
        ):
            for request in result["patch"]["preview_requests"]:
                self.service.apply(
                    {**request, "_operator_session": self.request()["_operator_session"]}
                )
            self.assertEqual(self.file.read_bytes(), stored)
            for request in result["patch"]["apply_requests"]:
                self.service.apply(
                    {**request, "_operator_session": self.request()["_operator_session"]}
                )
        after = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(after["version"], 10)
        for field in ("canvas", "elements", "relations"):
            self.assertEqual(after[field], result["template"][field])
        self.assertEqual(after["tool_statuses"], self.before["tool_statuses"])
        self.assertEqual(
            unchanged_scope_digest(after, updates), result["patch"]["unchanged_scope_digest"]
        )
        after["elements"][1]["x"] += 1
        self.assertNotEqual(
            unchanged_scope_digest(after, updates), result["patch"]["unchanged_scope_digest"]
        )
        after["elements"][1]["x"] -= 1
        after["elements"][1]["description"] = "Unrelated edit"
        self.assertNotEqual(
            unchanged_scope_digest(after, updates), result["patch"]["unchanged_scope_digest"]
        )

    def test_offline_text_updates_reject_layout_and_unknown_targets(self):
        for updates in (
            {"elements": {"E1": {"x": 200}}},
            {"relations": {"L1": {"label": "Changed geometry"}}},
            {"relations": {"MISSING": {"description": "No relation"}}},
            {"elements": {"MISSING": {"description": "No node"}}},
            [],
        ):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                prepare(self.before, {"E1": "One", "E2": "Two"}, text_updates=updates)

    def test_check_saved_reports_drift_without_writing_and_checks_source_revision(self):
        graph = json.loads(
            (
                Path(__file__).resolve().parents[1] / "templates" / "manager_structure.json"
            ).read_text(encoding="utf-8")
        )
        graph.update(version=7, receipts={}, tool_statuses={})
        self.file.write_text(json.dumps(graph), encoding="utf-8")
        stored = self.file.read_bytes()
        instructions = {n["id"]: n["instruction"] for n in graph["elements"]}
        instructions["E2"] = "Changed canonical instruction"
        output = io.StringIO()
        with (
            patch(
                "sync_manager_structure_instructions.canonical_instructions",
                return_value=instructions,
            ),
            patch("sys.stdout", output),
        ):
            code = sync_main(
                ["--graph", str(self.file), "--manager-root", str(self.root), "--check-saved"]
            )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["changed_ids"], ["E2"])
        self.assertFalse(json.loads(output.getvalue())["saved_matches"])
        self.assertEqual(self.file.read_bytes(), stored)

        instructions["E3"] = "Scoped canonical instruction"
        instructions["E4"] = "Out-of-scope canonical instruction"
        output = io.StringIO()
        with (
            patch(
                "sync_manager_structure_instructions.canonical_instructions",
                return_value=instructions,
            ) as canonical,
            patch("sys.stdout", output),
        ):
            code = sync_main(
                [
                    "--graph",
                    str(self.file),
                    "--manager-root",
                    str(self.root),
                    "--check-saved",
                    "--instruction-scope",
                    "E2",
                    "--instruction-scope",
                    "E3",
                ]
            )
        self.assertEqual(canonical.call_count, 1)
        self.assertEqual(canonical.call_args.kwargs["instruction_scope"], {"E2", "E3"})
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["changed_ids"], ["E2", "E3"])
        self.assertEqual(self.file.read_bytes(), stored)

        modules = self.root / "docs/agent/modules"
        modules.mkdir(parents=True)
        bundle = fixture_bundle()
        (modules / "E1.md").write_text("Full", encoding="utf-8")
        (modules / "E2.md").write_text(bundle["modules"][0]["instruction_text"], encoding="utf-8")
        (self.root / "REVISION").write_text("f" * 40, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "source revision"):
            canonical_instructions(self.before, self.root, bundle)


if __name__ == "__main__":
    unittest.main()
