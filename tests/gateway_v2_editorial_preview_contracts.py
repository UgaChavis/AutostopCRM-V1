from __future__ import annotations

import json
from unittest.mock import patch

from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser

from minimal_kanban.mcp.oauth_provider import OwnerAccessToken
from minimal_kanban.mcp.server import create_mcp_server


class GatewayV2EditorialPreviewContractsMixin:
    def test_virtual_preview_contracts_remain_available_without_dropping_flags(self):
        from minimal_kanban.mcp.raw_gateway import RAW_API_ROUTES, virtual_api_schema
        from minimal_kanban.mcp.workflow_guards import unsupported_raw_mode

        for route, params in (
            ("/api/finance_audit/apply_safe_fixes", {"dry_run": True}),
            ("/api/update_board_settings", {"dry_run": False}),
            ("/api/run_manager_operation", {"mode": "dry_run"}),
        ):
            self.assertFalse(unsupported_raw_mode(route, params, virtual_api_schema(route)))
        for route in (
            "/api/bulk_set_deadline_if_below",
            "/api/bulk_refresh_board_summaries",
            "/api/rollback_manager_run",
            "/api/cleanup_card",
            "/api/apply_ready_unpaid_followups",
        ):
            self.assertIn(route, RAW_API_ROUTES)
            schema = virtual_api_schema(route)
            for params in (
                {"mode": "dry_run"},
                {"apply_mode": "plan"},
                {"mode": "apply", "apply_mode": "commit"},
            ):
                with self.subTest(route=route, params=params):
                    self.assertFalse(unsupported_raw_mode(route, params, schema))
            for params in ({"dry_run": True}, {"mode": "apply", "apply_mode": "plan"}):
                self.assertTrue(unsupported_raw_mode(route, params, schema))
        self.assertTrue(
            unsupported_raw_mode(
                "/api/cleanup_card", {"content_only": True, "apply_mode": "preview"}, {}
            )
        )
        self.assertFalse(
            unsupported_raw_mode("/api/cleanup_card", {"content_only": True, "mode": "dry_run"}, {})
        )
        for route in (
            "/api/write_off_inventory_item",
            "/api/upload_shared_file",
            "/api/delete_shared_file",
        ):
            for params in ({"mode": "dry_run"}, {"dry_run": True}):
                self.assertTrue(unsupported_raw_mode(route, params, virtual_api_schema(route)))
        self.assertTrue(unsupported_raw_mode("/api/update_board_settings", {"dry_run": "true"}, {}))

    async def test_unsupported_preview_never_starts_a_run_or_calls_a_writer(self) -> None:
        from minimal_kanban.mcp import gateway_contract as gc
        from tests.gateway_v2_board_fixture import FakeBoardApi

        board = FakeBoardApi()
        server, state = self._create_store_server(board_api=board)
        item = {"item_id": "i", "expected_updated_at": "v1", "quantity": "1"}
        card = {"card_id": "c", "expected_card_updated_at": "v2"}
        cases = {
            "save_inventory_item": {**item, "name": "Synthetic"},
            "replenish_inventory_item": item,
            "write_off_inventory_item": {**item, **card},
            "return_inventory_movement": {
                **card,
                "movement_id": "m",
                "expected_updated_at": "v1",
            },
            "upload_shared_file": {"file_name": "a.txt", "content_base64": "YQ=="},
            "delete_shared_file": {"file_id": "a", "expected_updated_at": "v1"},
        }
        for operation, payload in cases.items():
            domain = "inventory" if operation in gc.INVENTORY_WORKFLOW_OPERATIONS else "document"
            tool = server._tool_manager.get_tool(f"agent_{domain}_workflow")
            for mode, extra in (
                ("dry_run", {}),
                (None, {"mode": "dry_run"}),
                ("apply", {"dry_run": True}),
            ):
                with (
                    self.subTest(operation=operation, mode=mode),
                    patch.object(board, operation, create=True) as writer,
                ):
                    result = await tool.run(
                        {
                            "operation": operation,
                            "payload": {**payload, **extra},
                            "mode": mode,
                            "idempotency_key": f"preview-{operation}-{mode}",
                        },
                        convert_result=False,
                    )
                    writer.assert_not_called()
                    self.assertFalse(state["calls"])
                    self.assertEqual("blocked", result.structuredContent["status"])
                    self.assertIn("preview_not_supported", result.structuredContent["warnings"])

            schema = await server._tool_manager.get_tool("get_raw_capability_schema").run(
                {"name": operation}, convert_result=False
            )
            raw = server._tool_manager.get_tool("call_raw_capability")
            for flag in ({"dry_run": True}, {"mode": "dry_run"}):
                with (
                    self.subTest(operation=operation, raw=flag),
                    patch.object(board, operation, create=True) as writer,
                ):
                    result = await raw.run(
                        {
                            "name": operation,
                            "arguments": payload | flag,
                            "schema_hash": schema.structuredContent["summary"]["schema_hash"],
                            "idempotency_key": f"raw-preview-{operation}",
                        },
                        convert_result=False,
                    )
                    writer.assert_not_called()
                    self.assertFalse(state["calls"])
                    self.assertEqual("blocked", result.structuredContent["status"])
                    self.assertIn("preview_not_supported", result.structuredContent["warnings"])

    async def test_store_preview_flags_never_become_implicit_comment_writes(self):
        server, state = self._create_store_server()
        tool = server._tool_manager.get_tool("agent_inventory_workflow")
        for flags in ({"dry_run": True}, {"apply_mode": "dry_run"}, {"mode": "dry_run"}):
            for nested in (False, True):
                with self.subTest(flags=flags, nested=nested):
                    changes = {"internal_comment": "Synthetic"}
                    payload = {"target_id": "quote-1", "planned_changes": changes}
                    (changes if nested else payload).update(flags)
                    result = await tool.run(
                        {"operation": "update_quote_request_comment", "payload": payload},
                        convert_result=False,
                    )
                    self.assertFalse(result.structuredContent["ok"])
                    self.assertFalse(state["calls"])

    async def test_nested_preview_on_raw_manager_never_starts_a_run(self):
        from tests.gateway_v2_board_fixture import FakeBoardApi

        board = FakeBoardApi()
        server, state = self._create_store_server(board_api=board)
        raw = server._tool_manager.get_tool("call_raw_capability")
        for name in ("run_manager_operation", "api:/api/run_manager_operation"):
            schema = await server._tool_manager.get_tool("get_raw_capability_schema").run(
                {"name": name}, convert_result=False
            )
            for flag in ({"dry_run": True}, {"mode": "preview"}, {"apply_mode": "dry_run"}):
                with (
                    self.subTest(name=name, flag=flag),
                    patch.object(board, "run_manager_operation", create=True) as writer,
                ):
                    result = await raw.run(
                        {
                            "name": name,
                            "schema_hash": schema.structuredContent["summary"]["schema_hash"],
                            "idempotency_key": "ambiguous-raw",
                            "arguments": {
                                "mode": "apply",
                                "operation": "bulk_set_deadline_if_below",
                                "payload": flag,
                            },
                        },
                        convert_result=False,
                    )
                    self.assertIn("preview_not_supported", result.structuredContent["warnings"])
                    self.assertFalse(state["calls"])
                    writer.assert_not_called()

    async def test_editorial_board_preview_preserves_fields_and_warns_if_incomplete(self) -> None:
        state = {"status": "planned"}

        def register_ledger(server, _logger):
            @server.tool(name="start_workflow")
            def start_workflow(
                workflow_id: str,
                intent: str,
                idempotency_key: str,
                query: str = "",
                actor: str = "",
                scope: dict | None = None,
                metadata: dict | None = None,
                dry_run: bool = False,
            ) -> dict:
                return {
                    "ok": True,
                    "run_id": 91,
                    "status": state["status"],
                    "summary": {"id": 91, "deduplicated": False},
                }

            @server.tool(name="workflow_transition")
            def workflow_transition(
                run_id: int,
                status: str,
                message: str = "",
                verification: dict | None = None,
                summary: str = "",
                expected_state_version: int | None = None,
            ) -> dict:
                state["status"] = status
                return {"ok": True, "run_id": run_id, "status": status, "summary": {}}

        self.manager_register.side_effect = register_ledger
        board_api = type(self.board_api)()
        long_text = "a" * 5000
        response = {
            "ok": True,
            "data": {
                "items": [
                    {
                        "planned_fields": ["title", "description"],
                        "card": {"title": "New title", "description": long_text},
                    }
                ],
                "verification": {"passed": True},
            },
        }
        server = create_mcp_server(
            board_api,
            self.logger,
            host="127.0.0.1",
            port=41838,
            path="/mcp",
            public_endpoint_url="https://crm.example/mcp",
        )
        owner_token = OwnerAccessToken(
            token="oauth-owner-token",
            client_id="test-client",
            subject="CODEX",
            family_id="test-family",
            scopes=["kanban:read", "kanban:write"],
            resource="https://crm.example/mcp",
        )
        context_token = auth_context_var.set(AuthenticatedUser(owner_token))
        try:
            with patch.object(
                board_api, "run_manager_operation", return_value=response
            ) as operation:
                result = await server._tool_manager.get_tool("agent_board_workflow").run(
                    {
                        "operation": "cleanup_card",
                        "payload": {
                            "content_only": True,
                            "card_id": "synthetic",
                            "expected_updated_at": "revision",
                            "description": long_text,
                        },
                        "idempotency_key": "preview-1",
                        "mode": "dry_run",
                    },
                    convert_result=False,
                )
            self.assertEqual(operation.call_args.kwargs["payload"]["response_mode"], "full")
            self.assertTrue(result.structuredContent["ok"])
            self.assertIn(
                '"planned_fields": ["title", "description"]', json.dumps(result.structuredContent)
            )
            self.assertIn(long_text, json.dumps(result.structuredContent))
            self.assertNotIn(
                "editorial_preview_incomplete_do_not_apply", result.structuredContent["warnings"]
            )

            state["status"] = "planned"
            response["data"]["items"][0]["card"]["description"] = "b" * 20001
            with patch.object(board_api, "run_manager_operation", return_value=response):
                truncated = await server._tool_manager.get_tool("agent_board_workflow").run(
                    {
                        "operation": "cleanup_card",
                        "payload": {
                            "content_only": True,
                            "card_id": "synthetic",
                            "expected_updated_at": "revision",
                            "description": "x",
                        },
                        "idempotency_key": "preview-2",
                        "mode": "dry_run",
                    },
                    convert_result=False,
                )
            self.assertIn(
                "editorial_preview_incomplete_do_not_apply", truncated.structuredContent["warnings"]
            )
            self.assertTrue(truncated.structuredContent["next_actions"])
        finally:
            auth_context_var.reset(context_token)
