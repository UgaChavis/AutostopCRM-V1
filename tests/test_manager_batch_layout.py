"""Batch previews preserve untouched routes and perform no writes."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.services.errors import ServiceError
from minimal_kanban.services.manager_structure import ManagerStructureService
from minimal_kanban.services.manager_structure_routing import (
    _anchor_point,
    _route_endpoints,
    route_conflicts,
    route_intersections,
)


class BatchPreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "layout.json"
        self.service = ManagerStructureService(self.path)
        self.graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text("utf-8")
        )
        self.base = copy.deepcopy(self.graph)
        self.nodes = {n["id"]: n for n in self.graph["elements"]}
        self.edges = {r["id"]: r for r in self.graph["relations"]}
        owner = patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "admin"})
        owner.start()
        self.addCleanup(owner.stop)
        self.submit(expected_version=0, preview=False, layout_batch=False)
        self.before = self.path.read_bytes()

    def submit(self, **kwargs):
        return self.service.apply(
            {
                "_operator_session": {"is_admin": True, "username": "admin", "token": "synthetic"},
                "operation": "replace",
                "expected_version": 1,
                "idempotency_key": "batch-" + str(kwargs.get("expected_version", 1)) + "-request",
                "diagram": self.graph,
                "preview": True,
                "layout_batch": True,
                **kwargs,
            }
        )

    def test_template_routes_and_anchor_positions(self):
        self.assertEqual(route_conflicts(self.graph), [])
        self.assertLessEqual(len(route_intersections(self.graph)), 5)
        visible = [
            e
            for e in self.edges.values()
            if e["id"] not in {"L17", "L18", "L20", "L21", "L23", "L31", "L32"}
        ]
        self.assertLessEqual(len(route_intersections({"relations": visible})), 2)
        for edge in self.edges.values():
            for side, point in zip(("from", "to"), _route_endpoints(edge["path"])):
                node = self.nodes[edge[side]]
                anchor = edge.get(side + "_anchor")
                if anchor:
                    expected = _anchor_point(node, anchor)
                    for a, b in zip(point, expected):
                        self.assertAlmostEqual(a, b, delta=0.001, msg=edge["id"])
                self.assertTrue(
                    point[0] in (node["x"], node["x"] + node["width"])
                    or point[1] in (node["y"], node["y"] + node["height"]),
                    edge["id"],
                )

    def test_translate_manual_routes_and_save_exact_preview(self):
        for key in ("A1", "A4", "A5"):
            self.nodes[key]["x"] += 10
        candidate = self.submit()["diagram"]
        self.assertEqual(self.before, self.path.read_bytes())
        edges = {e["id"]: e for e in candidate["relations"]}
        for key in ("L37", "L38"):
            self.assertEqual(edges[key]["label_x"], self.edges[key]["label_x"] + 10)
            self.assertEqual(edges[key]["from_anchor"], self.edges[key]["from_anchor"])
        self.assertEqual(edges["L30"], self.edges["L30"])
        self.assertEqual(edges["L25"], self.edges["L25"])
        self.assertEqual(route_conflicts(candidate), [])
        self.submit(preview=False, layout_batch=False, diagram=candidate)
        self.assertEqual(self.service.read()["relations"], candidate["relations"])

    def test_reject_overlap_removal_and_direct_batch_write(self):
        with self.assertRaises(ServiceError):
            self.submit(preview=False)
        self.nodes["A1"].update(x=self.nodes["A2"]["x"], y=self.nodes["A2"]["y"])
        with self.assertRaisesRegex(ServiceError, "A1.*A2"):
            self.submit()
        self.graph = self.base
        self.graph["relations"].pop()
        with self.assertRaisesRegex(ServiceError, "не удаляет"):
            self.submit()
        self.assertEqual(self.before, self.path.read_bytes())

    def test_copied_pair_preserves_originals(self):
        for key in ("H1", "H2"):
            node = self.nodes[key]
            self.graph["elements"].append({**node, "id": "Copy" + key, "x": node["x"] + 1600})
        edge = self.edges["L30"]
        self.graph["relations"].append(
            {
                **edge,
                "id": "CopyLink3",
                "from": "CopyH1",
                "to": "CopyH2",
                "path": "M3110 66 H3210",
                "label_x": 3160,
            }
        )
        candidate = self.submit()["diagram"]
        self.assertEqual(candidate["relations"], self.graph["relations"])
        self.assertEqual(self.before, self.path.read_bytes())
