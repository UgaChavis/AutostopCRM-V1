"""Exercise a full offline upgrade against isolated CRM storage."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.source_path_support import ensure_source_path, prepend_scripts_path

ensure_source_path()
prepend_scripts_path()

from manager_structure_template import portable
from preview_manager_map_upgrade import LAYOUT_V1, checked_template, prepare_upgrade

from minimal_kanban.services.errors import ServiceError
from minimal_kanban.services.manager_structure import ManagerStructureService


class MapUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.graph = checked_template()
        self.nodes = {n["id"]: n for n in self.graph["elements"]}
        self.edges = {e["id"]: e for e in self.graph["relations"]}
        self.graph.update(
            version=281,
            receipts={},
            tool_statuses={
                "demo.test": {
                    "state": "working",
                    "updated_at": "synthetic",
                    "updated_by": "synthetic-owner",
                }
            },
        )

    def test_current_map_noop_and_custom_changes(self):
        self.assertEqual(prepare_upgrade(self.graph)["changes"], [])
        self.nodes["A1"]["instruction"] = "Примечание"
        self.assertEqual(prepare_upgrade(self.graph)["retained_notes"], ["A1"])
        self.edges["L30"]["path"] = "M862.667 1042 V1132 H863 V1133"
        with self.assertRaisesRegex(ValueError, "L30.path"):
            prepare_upgrade(self.graph)

    @patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "admin"})
    def test_upgrade_preview_apply_replay_and_rollback(self):
        layout = json.loads(LAYOUT_V1.read_text(encoding="utf-8"))
        for row in self.graph["elements"] + self.graph["relations"]:
            row.update(layout[row["id"]])
        first = prepare_upgrade(self.graph)
        self.assertEqual(first["apply"]["diagram"], checked_template())
        self.assertEqual(first["rollback"]["diagram"], portable(self.graph))
        self.nodes["H2"]["y"] = 1113
        self.edges["L30"].update(
            path="M862.667 1042 V1097 H891.667 V1058 H901 V1113", label_y=1069.5
        )
        self.edges["L22"]["label"] = "HTTPS / Web Research v1"
        self.nodes["E9"]["instruction"] = "Заметка владельца"
        self.nodes["B4"]["indicator"] = "red"
        plan = prepare_upgrade(self.graph)
        self.assertEqual(plan["retained_notes"], ["E9"])
        self.assertNotIn("synthetic-owner", json.dumps(plan))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manager_structure.json"
            original = json.dumps(self.graph).encode()
            path.write_bytes(original)
            service = ManagerStructureService(path)

            def invoke(key):
                session = {"is_admin": True, "username": "admin", "token": "synthetic"}
                return service.apply({**plan[key], "_operator_session": session})

            preview = invoke("preview")
            self.assertEqual(path.read_bytes(), original)
            invoke("apply")
            self.assertTrue(invoke("apply")["deduplicated"])
            after = service.read()
            self.assertEqual(after["tool_statuses"], self.graph["tool_statuses"])
            self.assertEqual(portable(preview["diagram"]), portable(after))
            nodes = {n["id"]: n for n in after["elements"]}
            self.assertEqual(nodes["B4"]["indicator"], "red")
            self.assertEqual(nodes["E9"]["instruction"], "Заметка владельца")
            self.assertEqual(prepare_upgrade(after)["changes"], [])
            invoke("rollback")
            self.assertEqual(portable(service.read()), portable(self.graph))
            plan["apply"]["idempotency_key"] = "another-upgrade-attempt"
            with self.assertRaises(ServiceError):
                invoke("apply")
