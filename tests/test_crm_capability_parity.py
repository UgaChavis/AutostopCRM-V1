from __future__ import annotations

import unittest
from unittest.mock import patch

if __package__:
    from tests.source_path_support import (
        ensure_repository_root_path,
        ensure_source_path,
    )
else:
    from source_path_support import ensure_repository_root_path, ensure_source_path

ensure_repository_root_path()
ensure_source_path()

from minimal_kanban.mcp.raw_gateway import (  # noqa: E402
    RAW_API_ROUTES,
    virtual_api_route,
)
from scripts import crm_capability_parity  # noqa: E402

REVIEWED_BASELINE_GAPS = {
    "/api/copy_shared_file",
    "/api/get_ai_chat_knowledge",
    "/api/get_board_revision",
    "/api/get_display_dashboard",
    "/api/get_module_map_infrastructure",
    "/api/get_inspection_sheet_form",
    "/api/get_operator_profile",
    "/api/get_repair_order_print_workspace",
    "/api/list_employees",
    "/api/login_operator",
    "/api/logout_operator",
    "/api/reset_employee_salary_balance",
    "/api/update_personal_board_preferences",
    "/api/open_card",
    "/api/set_card_ai_autofill",
}

INTENTIONAL_HUMAN_SESSION_EXEMPTIONS = {
    "/api/manager_structure/network",
    "/api/manager_structure/qwen",
    "/api/get_module_map_infrastructure",
    "/api/get_operator_profile",
    "/api/login_operator",
    "/api/logout_operator",
    "/api/reset_employee_salary_balance",
    "/api/save_telegram_agent_behavior",
    "/api/update_personal_board_preferences",
}

CURRENT_GAPS: set[str] = set()

EXACT_RESOLVED_READBACK_CLASSES = {
    "/api/get_ai_chat_knowledge": "exact_ai_chat_knowledge",
    "/api/get_board_revision": "exact_board_revision",
    "/api/get_completion_act_form": "exact_completion_act_form",
    "/api/get_display_dashboard": "exact_display_dashboard",
    "/api/get_inspection_sheet_form": "exact_inspection_sheet_form",
    "/api/get_repair_order_print_workspace": "exact_repair_order_print_workspace",
    "/api/list_employees": "exact_employee_collection",
    "/api/open_card": "exact_operator_activity",
    "/api/set_card_ai_autofill": "exact_card_ai_autofill",
}


class CrmCapabilityParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = crm_capability_parity.load_manifest()
        cls.inventory = crm_capability_parity.build_inventory()

    def test_manifest_keeps_exact_reviewed_gap_and_exemption_decisions(self) -> None:
        self.assertEqual(REVIEWED_BASELINE_GAPS, set(self.manifest["baseline_gaps"]))
        self.assertEqual(
            INTENTIONAL_HUMAN_SESSION_EXEMPTIONS,
            set(self.manifest["intentional_exemptions"]),
        )
        self.assertEqual(
            INTENTIONAL_HUMAN_SESSION_EXEMPTIONS,
            set(crm_capability_parity.ALLOWED_INTENTIONAL_EXEMPTIONS),
        )

    def test_inventory_has_no_unexpected_uncovered_actions(self) -> None:
        self.assertTrue(self.inventory["ok"], self.inventory["issues"])
        self.assertEqual([], self.inventory["issues"])
        self.assertEqual(CURRENT_GAPS, set(self.inventory["gaps"]))
        self.assertEqual(
            INTENTIONAL_HUMAN_SESSION_EXEMPTIONS,
            set(self.inventory["intentional_exemptions"]),
        )
        self.assertEqual(15, self.inventory["summary"]["baseline_gaps"])
        self.assertEqual(9, self.inventory["summary"]["baseline_gaps_resolved"])
        self.assertTrue(self.inventory["summary"]["parity_complete"])

    def test_matrix_exposes_surfaces_reachability_readback_and_test_evidence(self) -> None:
        self.assertGreater(self.inventory["summary"]["actions"], 100)
        for row in self.inventory["matrix"]:
            with self.subTest(route=row["route"]):
                self.assertIn("ui", row["surfaces"])
                self.assertIn("backend_registered", row["surfaces"])
                if row["surfaces"]["backend_registered"]:
                    self.assertTrue(row["surfaces"]["backend_methods"])
                    self.assertIn(
                        row["surfaces"]["backend_mutation_kind"],
                        {"read", "write", "checkpoint", "render"},
                    )
                    self.assertIn(
                        row["surfaces"]["backend_auth_kind"],
                        {"bearer", "operator", "admin", "service"},
                    )
                    self.assertIn(
                        row["surfaces"]["backend_maintenance_behavior"],
                        {"allowed", "blocked", "technical"},
                    )
                self.assertIn("selected", row["reachability"])
                self.assertTrue(row["readback_class"])
                self.assertTrue(row["test_evidence"])

    def test_resolved_routes_use_exact_guarded_virtual_contracts(self) -> None:
        rows = {row["route"]: row for row in self.inventory["matrix"]}
        for route, readback_class in EXACT_RESOLVED_READBACK_CLASSES.items():
            with self.subTest(route=route):
                self.assertEqual("covered", rows[route]["status"])
                self.assertEqual(readback_class, rows[route]["readback_class"])
                self.assertEqual(
                    {
                        "kind": "guarded_virtual_api",
                        "gateway_tool": "call_raw_capability",
                        "operation": f"api:{route}",
                    },
                    rows[route]["reachability"]["selected"],
                )

    def test_only_reviewed_human_session_routes_remain_unreachable(self) -> None:
        rows = {row["route"]: row for row in self.inventory["matrix"]}
        self.assertEqual(
            INTENTIONAL_HUMAN_SESSION_EXEMPTIONS,
            {route for route, row in rows.items() if row["reachability"]["selected"] is None},
        )

    def test_salary_balance_reset_is_an_explicit_human_only_financial_boundary(self) -> None:
        route = "/api/reset_employee_salary_balance"
        rows = {row["route"]: row for row in self.inventory["matrix"]}

        self.assertNotIn(route, RAW_API_ROUTES)
        self.assertIsNone(virtual_api_route(f"api:{route}"))
        self.assertEqual("intentional_exemption", rows[route]["status"])
        self.assertEqual("human_session_boundary", rows[route]["readback_class"])
        self.assertIsNone(rows[route]["reachability"]["selected"])
        self.assertEqual(
            "human_restricted_financial_action",
            rows[route]["decision"]["kind"],
        )
        self.assertEqual(
            "interactive browser operator session with employees_cashboxes_access and "
            "salary_balance_reset permissions",
            rows[route]["decision"]["scope"],
        )

    def test_telegram_behavior_save_is_owner_only_and_absent_from_gateway(self) -> None:
        route = "/api/save_telegram_agent_behavior"
        row = {item["route"]: item for item in self.inventory["matrix"]}[route]
        self.assertNotIn(route, RAW_API_ROUTES)
        self.assertIsNone(virtual_api_route(f"api:{route}"))
        self.assertEqual("intentional_exemption", row["status"])
        self.assertEqual("human_session_boundary", row["readback_class"])
        self.assertIsNone(row["reachability"]["selected"])
        self.assertEqual("human_owner_diagram_write", row["decision"]["kind"])

    def test_binary_http_actions_have_explicit_document_coverage(self) -> None:
        rows = {row["route"]: row for row in self.inventory["matrix"]}
        for route in {"/api/attachment", "/api/fetch_shared_file", "/api/shared_file"}:
            with self.subTest(route=route):
                self.assertEqual("covered", rows[route]["status"])
                self.assertEqual("binary_document", rows[route]["readback_class"])
                self.assertIsNotNone(rows[route]["reachability"]["selected"])

    def test_new_backend_action_without_coverage_or_exemption_fails_inventory(self) -> None:
        backend_routes = crm_capability_parity.discover_backend_routes()
        backend_routes["/api/new_uncovered_action"] = {
            "registry": "service",
            "handler": "new_uncovered_action",
        }
        with patch.object(
            crm_capability_parity,
            "discover_backend_routes",
            return_value=backend_routes,
        ):
            inventory = crm_capability_parity.build_inventory()
        issue_codes = {(issue["code"], issue["action"]) for issue in inventory["issues"]}
        self.assertIn(
            ("unexpected_uncovered_action", "/api/new_uncovered_action"),
            issue_codes,
        )
        self.assertFalse(inventory["ok"])

    def test_new_ui_action_without_backend_or_gateway_coverage_fails_inventory(self) -> None:
        ui_routes, discovery_issues = crm_capability_parity.discover_ui_routes(self.manifest)
        self.assertEqual([], discovery_issues)
        ui_routes["/api/new_ui_only_action"] = ["synthetic-ui.js:1"]
        with patch.object(
            crm_capability_parity,
            "discover_ui_routes",
            return_value=(ui_routes, []),
        ):
            inventory = crm_capability_parity.build_inventory()
        issue_codes = {(issue["code"], issue["action"]) for issue in inventory["issues"]}
        self.assertIn(
            ("unexpected_uncovered_action", "/api/new_ui_only_action"),
            issue_codes,
        )
        self.assertFalse(inventory["ok"])


if __name__ == "__main__":
    unittest.main()
