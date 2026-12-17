"""The full installed catalog must survive protected HTTP serialization exactly."""

from __future__ import annotations

import json
import logging
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from tests.source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.api.server import ApiServer, _json_response  # noqa: E402
from minimal_kanban.operator_auth import OperatorAuthService  # noqa: E402
from minimal_kanban.services.card_service import CardService  # noqa: E402
from minimal_kanban.services.manager_tool_catalog import content_hash, load_bundle  # noqa: E402
from minimal_kanban.storage.json_store import JsonStore  # noqa: E402

CATALOG_ROUTE = "/api/manager_structure/tool_catalog"


class ManagerToolCatalogWireTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.network_file = root / "manager_network.json"
        logger = logging.getLogger(f"test.catalog-wire.{self._testMethodName}")
        logger.addHandler(logging.NullHandler())
        logger.propagate = False
        store = JsonStore(state_file=root / "state.json", logger=logger)
        service = CardService(
            store, logger, attachments_dir=root / "attachments", repair_orders_dir=root / "orders"
        )
        operators = OperatorAuthService(
            store, service, users_file=root / "users.json", logger=logger
        )
        server = ApiServer(service, logger, operator_service=operators, start_port=0)
        server.start()
        self.addCleanup(server.stop)
        self.base_url = server.base_url
        status, result = self.request(
            "/api/login_operator", "POST", {"username": "admin", "password": "admin"}
        )
        self.assertEqual(status, 200)
        self.admin = {"X-Operator-Session": result["data"]["session"]["token"]}

    def request(self, route, method="GET", data=None, headers=None):
        encoded = json.dumps(data).encode() if data is not None else None
        request = urllib.request.Request(
            self.base_url + route,
            data=encoded,
            headers={"Content-Type": "application/json", **(headers or {})},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as response:
            with response:
                return response.code, json.loads(response.read())

    def assert_full_catalog(self, actual):
        expected = load_bundle()
        self.assertEqual(len(expected["modules"]), 15)
        self.assertEqual(len(expected["tools"]), 125)
        self.assertEqual(len(expected["native_schemas"]), 73)
        self.assertEqual(actual, expected)
        self.assertEqual(content_hash(actual), expected["content_hash"])
        role_action = actual["native_schemas"]["manager_role_action"]
        self.assertEqual(
            set(role_action["required"]), {"operation", "role", "actor", "idempotency_key"}
        )
        self.assertEqual(role_action["properties"]["role"]["enum"], ["M1", "M2"])
        operations = set(role_action["properties"]["operation"]["enum"])
        self.assertIn("task_claim", operations)
        self.assertTrue(
            operations.isdisjoint({"bind", "start", "stop", "stop_all", "sleep", "reconcile_turn"})
        )

    def test_full_pinned_bundle_roundtrips_get_and_post_without_schema_or_card_truncation(self):
        for method in ("GET", "POST"):
            with self.subTest(method=method):
                status, response = self.request(
                    CATALOG_ROUTE, method, {} if method == "POST" else None, self.admin
                )
                self.assertEqual(status, 200)
                self.assertTrue(response["ok"])
                self.assert_full_catalog(response["data"])

    def test_vin_research_input_and_evidence_schemas_survive_protected_http_serialization(self):
        for method in ("GET", "POST"):
            with self.subTest(method=method):
                status, response = self.request(
                    CATALOG_ROUTE, method, {} if method == "POST" else None, self.admin
                )
                self.assertEqual(status, 200)
                catalog = response["data"]
                start = catalog["native_schemas"]["j1_research_vin"]
                self.assertEqual(set(start["required"]), {"vin", "idempotency_key"})
                self.assertEqual(set(start["properties"]), {"vin", "idempotency_key"})
                self.assertEqual(start["properties"]["vin"]["type"], "string")

                facts = catalog["native_schemas"]["j1_research_record_facts"]
                self.assertEqual(
                    set(facts["required"]),
                    {"job_id", "expected_revision", "facts", "idempotency_key"},
                )
                self.assertEqual(facts["properties"]["expected_revision"]["type"], "integer")
                self.assertEqual(facts["properties"]["expected_revision"]["minimum"], 0)
                self.assertEqual(facts["properties"]["facts"]["type"], "array")
                self.assertEqual(facts["properties"]["facts"]["items"]["type"], "object")
                self.assertIs(facts["properties"]["facts"]["items"]["additionalProperties"], True)
                self.assertEqual(facts["properties"]["finalize"]["type"], "boolean")
                self.assertIs(facts["properties"]["finalize"]["default"], False)

                document = catalog["native_schemas"]["j1_research_document"]["properties"]
                self.assertIs(document["ocr"]["default"], False)
                self.assertIsNone(document["page"]["default"])
                self.assertEqual(
                    document["page"]["anyOf"],
                    [{"maximum": 1000, "minimum": 1, "type": "integer"}, {"type": "null"}],
                )
                cards = {card["tool_id"]: card for card in catalog["tools"]}
                public_research = next(
                    module for module in catalog["modules"] if module["element_id"] == "J1"
                )
                sources = catalog["native_schemas"]["j1_research_sources"]
                self.assertEqual(sources["required"], ["source_urls"])
                self.assertEqual(sources["properties"]["source_urls"]["type"], "array")
                for name in ("j1_research_sources", "j1_research_vin", "j1_research_record_facts"):
                    ident = f"manager.{name}"
                    self.assertEqual(cards[ident]["input_schema_ref"], name)
                    self.assertEqual(cards[ident]["invocation"]["tool_name"], name)
                    self.assertIn(ident, public_research["tool_ids"])

    def test_existing_service_identity_receives_full_catalog_with_view_only_graph(self):
        environment = {
            "AUTOSTOP_AGENT_GATEWAY_ENABLED": "1",
            "AUTOSTOP_AGENT_GATEWAY_RAW_ENABLED": "1",
            "AUTOSTOP_AGENT_SERVICE_IDENTITY": "catalog-test-reader",
            "MINIMAL_KANBAN_MCP_BEARER_TOKEN": "synthetic-local-service-token",
        }
        headers = {
            "X-Autostop-Agent-Identity": "catalog-test-reader",
            "X-Autostop-Agent-Token": "synthetic-local-service-token",
        }
        with patch.dict("os.environ", environment):
            status, response = self.request(
                CATALOG_ROUTE + "?source=mcp_agent_gateway_v2", headers=headers
            )
            self.assertEqual(status, 200)
            self.assert_full_catalog(response["data"])
            status, graph = self.request(
                "/api/manager_structure?source=mcp_agent_gateway_v2", headers=headers
            )
        self.assertEqual(status, 200)
        self.assertFalse(graph["data"]["can_edit"])
        self.assertFalse(graph["data"]["can_edit_tool_status"])

    def test_anonymous_reads_stay_denied_and_operator_viewer_keeps_read_only_access(self):
        status, _ = self.request(
            "/api/save_operator_user",
            "POST",
            {"username": "worker", "password": "synthetic-password"},
            self.admin,
        )
        self.assertEqual(status, 200)
        status, login = self.request(
            "/api/login_operator", "POST", {"username": "worker", "password": "synthetic-password"}
        )
        self.assertEqual(status, 200)
        worker = {"X-Operator-Session": login["data"]["session"]["token"]}
        for method in ("GET", "POST"):
            with self.subTest(method=method):
                status, response = self.request(
                    CATALOG_ROUTE, method, {} if method == "POST" else None
                )
                self.assertEqual(status, 401)
                self.assertFalse(response["ok"])
                status, response = self.request(
                    CATALOG_ROUTE, method, {} if method == "POST" else None, worker
                )
                self.assertEqual(status, 200)
                self.assert_full_catalog(response["data"])
        status, response = self.request(
            "/api/manager_structure/apply",
            "POST",
            {
                "operation": "set_tool_status",
                "tool_status": {"operation_id": "manager.decode_wmi_vpic", "state": "working"},
            },
            worker,
        )
        self.assertEqual(status, 403)
        self.assertFalse(response["ok"])

    def test_other_json_responses_keep_the_bounded_depth_guard(self):
        cyclic = {"value": 1.25}
        cyclic["self"] = cyclic
        actual = json.loads(_json_response(ok=True, data=cyclic, request_id="synthetic"))["data"]
        self.assertEqual(actual["value"], 1.25)
        for _ in range(7):
            actual = actual["self"]
        self.assertIsInstance(actual, str)

    def test_invalid_mutation_inputs_keep_native_errors_without_consuming_the_request_key(self):
        with patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "ADMIN"}):
            status, before = self.request("/api/manager_structure", headers=self.admin)
            self.assertEqual(status, 200)
            payload = {
                "operation": "set_tool_status",
                "expected_version": before["data"]["version"],
                "idempotency_key": "wire-input-validation-001",
                "tool_status": {"operation_id": "manager.decode_wmi_vpic", "state": "working"},
            }
            for fields, expected_status, expected_code in (
                ({"operation": []}, 422, "manager_structure_invalid"),
                ({"operation": {}}, 422, "manager_structure_invalid"),
                ({"operation": "unrecognized"}, 422, "manager_structure_invalid"),
                (
                    {"tool_status": {"operation_id": "manager.decode_wmi_vpic", "state": "\ud800"}},
                    400,
                    "validation_error",
                ),
                ({"idempotency_key": "wire-key-\udfff"}, 400, "validation_error"),
            ):
                with self.subTest(fields=fields):
                    status, response = self.request(
                        "/api/manager_structure/apply", "POST", {**payload, **fields}, self.admin
                    )
                    self.assertEqual(status, expected_status)
                    self.assertEqual(response["error"]["code"], expected_code)
                    status, after = self.request("/api/manager_structure", headers=self.admin)
                    self.assertEqual(status, 200)
                    self.assertEqual(after["data"], before["data"])
            status, accepted = self.request(
                "/api/manager_structure/apply", "POST", payload, self.admin
            )
            self.assertEqual(status, 200)
            self.assertFalse(accepted["data"]["deduplicated"])
            status, replay = self.request(
                "/api/manager_structure/apply", "POST", payload, self.admin
            )
            self.assertEqual(status, 200)
            self.assertTrue(replay["data"]["deduplicated"])
            self.assertEqual(replay["data"]["version"], accepted["data"]["version"])

    def test_conditional_graph_snapshot_keeps_auth_and_catalog_fresh(self):
        route = "/api/manager_structure"
        with patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "ADMIN"}):
            full = self.request(route, headers=self.admin)[1]["data"]
            poll = {"known_version": full["version"]}
            self.assertEqual(self.request(route, "POST", poll)[0], 401)
            status, result = self.request(route, "POST", poll, self.admin)
            self.assertEqual(status, 200, result)
            self.assertEqual(
                result["data"],
                {
                    "unchanged": True,
                    "version": full["version"],
                    "can_edit": True,
                    "can_edit_tool_status": True,
                    "catalog_metadata": full["catalog_metadata"],
                },
            )
            self.assertEqual(self.request(route, "POST", {}, self.admin)[1]["data"], full)
            stale = {"known_version": full["version"] + 1}
            self.assertEqual(self.request(route, "POST", stale, self.admin)[1]["data"], full)
            with patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "OTHER"}):
                fresh = self.request(route, "POST", poll, self.admin)[1]["data"]
                self.assertFalse(fresh["can_edit"])
                self.assertFalse(fresh["can_edit_tool_status"])

    def test_private_monitor_age_and_access(self):
        import time

        route = "/api/manager_structure/qwen"
        self.assertEqual(self.request(route)[0], 401)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "ADMIN"}),
        ):
            path = Path(folder) / "qwen.json"
            with patch("minimal_kanban.api.manager_structure_routes.QWEN_FILE", path):
                for age in (0, 20):
                    path.write_text(
                        json.dumps(
                            dict(
                                at=int(time.time()) - age,
                                state="ready",
                                current=None,
                                history=[],
                                gpu=None,
                                completed=0,
                                errors=0,
                                private="hidden",
                            )
                        )
                    )
                    status, body = self.request(route, headers=self.admin)
                    self.assertEqual(status, 200)
                    self.assertEqual(body["data"]["state"], "unknown" if age else "ready")
                    self.assertNotIn("private", body["data"])

    def test_network_is_optional_and_only_for_interactive_owner(self):
        route = "/api/manager_structure/network"
        self.assertEqual(self.request(route)[0], 401)
        with patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "ADMIN"}):
            self.assertEqual(self.request(route, headers=self.admin)[1]["data"], {})
            self.network_file.write_text('{"svg":"PHN2Zy8+","other":"hidden"}')
            self.assertEqual(
                self.request(route, headers=self.admin)[1]["data"],
                {"svg": "PHN2Zy8+", "devices": []},
            )
            self.assertNotIn(
                "svg", self.request("/api/manager_structure", headers=self.admin)[1]["data"]
            )
            self.network_file.write_text("malformed")
            self.assertEqual(self.request(route, headers=self.admin)[1]["data"], {})
        with patch.dict("os.environ", {"AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN": "OTHER"}):
            self.assertEqual(self.request(route, headers=self.admin)[0], 403)
