from __future__ import annotations

import asyncio
import sys
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, patch

from mcp.types import CallToolResult, ListToolsResult, Tool

if __package__:
    from tests.module_loader_support import load_module_from_file
    from tests.source_path_support import prepend_source_path
else:
    from module_loader_support import load_module_from_file
    from source_path_support import prepend_source_path

prepend_source_path()

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "check_agent_gateway_v2.py"


def load_script_module() -> ModuleType:
    return load_module_from_file("check_agent_gateway_v2", SCRIPT_PATH)


def tool_result(payload: dict, *, is_error: bool = False):
    return SimpleNamespace(structuredContent=payload, isError=is_error)


class ScriptSession:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[tuple[str, dict]] = []

    async def call_tool(self, name: str, arguments: dict):
        self.calls.append((name, arguments))
        return self.handler(name, arguments)


class FailingScriptSession:
    async def call_tool(self, _name: str, _arguments: dict):
        raise ConnectionError("sensitive transport detail")


def raw_write_result(executor: dict, *, check: str = "executor_contract_only"):
    return tool_result(
        {
            "ok": True,
            "status": "completed",
            "data": executor,
            "verification": {
                "schema_hash_verified": True,
                "executor_ok": True,
                "passed": True,
                "ledger_closed": True,
                "check": check,
            },
        }
    )


class AgentGatewayV2SmokeScriptTests(unittest.TestCase):
    def test_loader_restores_previous_module_entry(self) -> None:
        module_name = "check_agent_gateway_v2"
        previous_module = sys.modules.get(module_name)
        had_previous_module = module_name in sys.modules
        sentinel = ModuleType(module_name)
        sys.modules[module_name] = sentinel

        try:
            loaded_module = load_script_module()

            self.assertIsNot(loaded_module, sentinel)
            self.assertIs(sys.modules[module_name], sentinel)
        finally:
            if had_previous_module:
                sys.modules[module_name] = previous_module
            else:
                sys.modules.pop(module_name, None)

    def test_expected_surface_is_exactly_24_tools(self) -> None:
        module = load_script_module()

        self.assertEqual(24, len(module.EXPECTED_TOOL_NAMES))
        self.assertFalse(module.EXPECTED_TOOL_NAMES & module.FORBIDDEN_LEGACY_TOOL_NAMES)

    def test_exhaustive_flag_is_explicit(self) -> None:
        module = load_script_module()

        standard = module.build_parser().parse_args([])
        exhaustive = module.build_parser().parse_args(["--exhaustive"])

        self.assertFalse(standard.exhaustive)
        self.assertTrue(exhaustive.exhaustive)

    def test_release_revision_and_attempt_are_required_for_maintenance_safe(self) -> None:
        module = load_script_module()
        ordinary = module.build_parser().parse_args(["--exhaustive"])
        missing_revision = module.build_parser().parse_args(["--exhaustive", "--maintenance-safe"])
        missing_attempt = module.build_parser().parse_args(
            ["--exhaustive", "--maintenance-safe", "--release-revision", "a" * 40]
        )

        with patch.dict(module.os.environ, {}, clear=True):
            ordinary_result = asyncio.run(module.check_gateway(ordinary))
            missing_revision_result = asyncio.run(module.check_gateway(missing_revision))
            missing_attempt_result = asyncio.run(module.check_gateway(missing_attempt))

        self.assertIn("token environment variable is missing", ordinary_result["error"])
        self.assertEqual(
            missing_revision_result["error"],
            "--maintenance-safe requires --release-revision",
        )
        self.assertEqual(
            missing_attempt_result["error"],
            "release attempt id must be an opaque 8-160 character identifier",
        )

    def test_release_smoke_identity_is_deterministic_and_attempt_bound(self) -> None:
        module = load_script_module()
        first = module._release_smoke_id("a" * 40, "attempt-0001")

        self.assertEqual(first, module._release_smoke_id("a" * 40, "attempt-0001"))
        self.assertNotEqual(first, module._release_smoke_id("a" * 40, "attempt-0002"))
        self.assertNotEqual(first, module._release_smoke_id("b" * 40, "attempt-0001"))
        self.assertEqual(32, len(first))
        with self.assertRaises(ValueError):
            module._release_smoke_id("not-a-revision", "attempt-0001")
        with self.assertRaises(ValueError):
            module._release_smoke_id("a" * 40, "short")

    def test_store_readiness_gate_is_explicit(self) -> None:
        module = load_script_module()

        standard = module.build_parser().parse_args([])
        required = module.build_parser().parse_args(["--require-store"])

        self.assertFalse(standard.require_store)
        self.assertTrue(required.require_store)

    def test_store_readiness_gate_does_not_advance_digest_cursor(self) -> None:
        source = SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn('"entity": "store_state"', source)
        self.assertIn('"entity": "store_sourcing_offer"', source)
        self.assertIn("STORE_OWNER_CAPABILITIES_NAME", source)
        self.assertIn("STORE_OWNER_READ_PROBE_OPERATION", source)
        self.assertIn("STORE_OWNER_REQUIRED_READ_CONTRACTS", source)
        self.assertIn('"store_owner_capability_contract_ready"', source)
        self.assertIn('"store_quote_adapter_configured"', source)
        self.assertIn('"store_quote_full_read_enabled"', source)
        self.assertIn('"store_quote_draft_write_enabled"', source)
        self.assertIn('"store_supplier_lookup_enabled"', source)
        self.assertNotIn("STORE_OWNER_API_NAME", source)
        self.assertNotIn("_store_owner_signed_safe_create_checks", source)
        self.assertNotIn('{"scope": "store"', source)

    def test_exception_group_diagnostics_expose_only_wrapped_safe_context(self) -> None:
        module = load_script_module()
        failure = ExceptionGroup(
            "transport group may be sensitive",
            [
                ConnectionError("secret transport response"),
                RuntimeError(
                    "MCP tool call failed: "
                    "call_raw_capability[api:/api/change_feed/bootstrap] (ConnectionError)"
                ),
            ],
        )

        diagnostics = module._failure_diagnostics(failure)

        self.assertEqual("ExceptionGroup", diagnostics["failure_type"])
        self.assertEqual(
            ["ConnectionError", "RuntimeError"],
            diagnostics["failure_leaf_types"],
        )
        self.assertIn("api:/api/change_feed/bootstrap", diagnostics["failure_detail"])
        serialized = str(diagnostics)
        self.assertNotIn("secret transport response", serialized)
        self.assertNotIn("transport group may be sensitive", serialized)

        unsafe = module._failure_diagnostics(
            ExceptionGroup("outer secret", [RuntimeError("SDK secret-bearing detail")])
        )
        self.assertNotIn("failure_detail", unsafe)

        owner_contract = module._failure_diagnostics(
            ExceptionGroup(
                "outer secret", [RuntimeError("store owner capability contract is invalid")]
            )
        )
        self.assertEqual(
            "store owner capability contract is invalid",
            owner_contract["failure_detail"],
        )

    def test_state_version_requires_integer_summary_value(self) -> None:
        module = load_script_module()

        self.assertEqual(7, module._state_version({"summary": {"state_version": 7}}))
        with self.assertRaisesRegex(RuntimeError, "state_version"):
            module._state_version({"summary": {}})

    def test_exhaustive_inventory_contract_includes_required_card_target(self) -> None:
        module = load_script_module()

        arguments = module._safe_inventory_contract_arguments("case-id")

        self.assertEqual("write_off", arguments["planned_changes"]["movement_type"])
        self.assertEqual("synthetic-card-target", arguments["planned_changes"]["card_id"])
        self.assertEqual("gateway-v2-contract-case-id", arguments["idempotency_key"])
        self.assertTrue(arguments["dry_run"])

    def test_change_feed_probes_require_store_and_maintenance_mode(self) -> None:
        source = SCRIPT_PATH.read_text(encoding="utf-8")
        module = load_script_module()

        self.assertFalse(
            module._change_feed_probes_enabled(require_store=False, maintenance_safe=False)
        )
        self.assertFalse(
            module._change_feed_probes_enabled(require_store=True, maintenance_safe=False)
        )
        self.assertFalse(
            module._change_feed_probes_enabled(require_store=False, maintenance_safe=True)
        )
        self.assertTrue(
            module._change_feed_probes_enabled(require_store=True, maintenance_safe=True)
        )
        self.assertEqual(3, source.count("_change_feed_probes_enabled("))


class AgentGatewayV2SmokeProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_required_store_probe_opts_in_without_changing_default_scope(self) -> None:
        from minimal_kanban.mcp.gateway_store_context import runtime_status_payload

        module = load_script_module()

        @asynccontextmanager
        async def context(value):
            yield value

        for require_store in (False, True):
            with self.subTest(require_store=require_store):
                calls = []

                async def call_tool(name, arguments):
                    calls.append((name, arguments))
                    payload = {"ok": True, "data": {}}
                    if name == "agent_board_digest":
                        payload["data"] = {"cards": [{"id": "synthetic-card", "short_id": "C-1"}]}
                    elif name == "agent_search" and arguments["entity"] == "card":
                        payload["data"] = {"items": [{"id": "synthetic-card"}]}
                    elif name == "get_runtime_status":
                        payload = runtime_status_payload(
                            {"ok": True, "data": {}},
                            {
                                "ok": True,
                                "summary": {
                                    "adapter": {"quote_configured": True},
                                    "features": {
                                        "quote_full_read_enabled": True,
                                        "quote_draft_write_enabled": True,
                                        "supplier_lookup_enabled": True,
                                    },
                                },
                            },
                            store_requested=arguments.get("include_store_context") is True,
                        )
                    return CallToolResult(content=[], structuredContent=payload)

                session = SimpleNamespace(
                    initialize=AsyncMock(),
                    list_tools=AsyncMock(
                        return_value=ListToolsResult(
                            tools=[
                                Tool(name=name, inputSchema={"type": "object"})
                                for name in sorted(module.EXPECTED_TOOL_NAMES)
                            ]
                        )
                    ),
                    call_tool=call_tool,
                )
                args = module.build_parser().parse_args(
                    ["--require-store"] if require_store else []
                )
                with (
                    patch.dict(module.os.environ, {args.token_env: "synthetic-token"}),
                    patch.object(
                        module, "_anonymous_access_probe", AsyncMock(return_value=(True, 401))
                    ),
                    patch.object(
                        module,
                        "_open_session",
                        AsyncMock(return_value=(context(None), context((None, None, None)))),
                    ),
                    patch.object(module, "ClientSession", return_value=context(session)),
                    patch.object(
                        module,
                        "_store_owner_read_checks",
                        AsyncMock(return_value={"store_owner_capability_contract_ready": True}),
                    ),
                ):
                    result = await module.check_gateway(args)

                self.assertTrue(result["ok"], result)
                runtime_calls = [
                    arguments for name, arguments in calls if name == "get_runtime_status"
                ]
                self.assertEqual(
                    [{"include_store_context": True}] if require_store else [], runtime_calls
                )
                if not require_store:
                    self.assertFalse(
                        any(
                            arguments.get("entity", "").startswith("store_")
                            for _, arguments in calls
                        )
                    )

    async def test_public_exhaustive_store_smoke_skips_technical_change_feed(self) -> None:
        module = load_script_module()

        def handler(name: str, arguments: dict):
            if name == "get_raw_capability_schema":
                return tool_result({"ok": True, "summary": {"schema_hash": "schema"}})
            if name == "start_workflow":
                return tool_result({"ok": True, "run_id": 1, "summary": {"state_version": 1}})
            if name == "workflow_cancel":
                return tool_result(
                    {"ok": True, "status": "cancelled", "summary": {"state_version": 1}}
                )
            if name.startswith("workflow_") or name == "complete_external_step":
                return tool_result(
                    {"ok": True, "status": "completed", "summary": {"state_version": 1}}
                )
            return tool_result({"ok": True, "status": "completed", "data": {}})

        session = ScriptSession(handler)
        with patch.object(
            module,
            "_run_change_feed_probes",
            side_effect=AssertionError("public smoke must not call change-feed"),
        ):
            result = await module._run_exhaustive_checks(
                session,
                {},
                smoke_id="a" * 32,
                require_store=True,
                maintenance_safe=False,
            )

        self.assertEqual({}, result["change_feed_probe"])
        self.assertEqual("cancelled", result["synthetic_terminal_status"])

    async def test_store_owner_probe_reads_one_bounded_page_from_exact_contract(self) -> None:
        module = load_script_module()
        expected_contracts = (
            (
                "list_manufacturers_api_v1_manufacturers_get",
                frozenset(),
                frozenset({"isActive", "page", "pageSize", "q"}),
            ),
            (
                "list_customer_orders_page_api_v1_customers_orders_page_get",
                frozenset(),
                frozenset({"page", "pageSize", "status", "q", "archived"}),
            ),
            (
                "get_customer_order_api_v1_customers_orders__order_id__get",
                frozenset({"order_id"}),
                frozenset({"itemLimit", "cursor"}),
            ),
            (
                "list_stock_batches_page_api_v1_warehouse_batches_page_get",
                frozenset(),
                frozenset({"page", "q", "status"}),
            ),
            (
                "get_stock_batch_api_v1_warehouse_batches__batch_id__get",
                frozenset({"batch_id"}),
                frozenset(),
            ),
            (
                "list_warehouse_stock_movements_page_api_v1_warehouse_stock_movements_page_get",
                frozenset(),
                frozenset({"page", "q", "movementType"}),
            ),
            (
                "get_warehouse_stock_movement_api_v1_warehouse_stock_movements__movement_id__get",
                frozenset({"movement_id"}),
                frozenset(),
            ),
        )
        expected_query_schemas = {
            "list_manufacturers_api_v1_manufacturers_get": {
                "isActive": {"anyOf": [{"type": "boolean"}, {"type": "null"}]},
                "page": {"maximum": 100000, "minimum": 1, "type": "integer"},
                "pageSize": {"maximum": 100, "minimum": 1, "type": "integer"},
                "q": {"anyOf": [{"maxLength": 200, "type": "string"}, {"type": "null"}]},
            },
            "list_customer_orders_page_api_v1_customers_orders_page_get": {
                "archived": {"type": "boolean"},
                "page": {"maximum": 100000, "minimum": 1, "type": "integer"},
                "pageSize": {"maximum": 50, "minimum": 1, "type": "integer"},
                "q": {"maxLength": 200, "type": "string"},
                "status": {"maxLength": 40, "minLength": 1, "type": "string"},
            },
            "get_customer_order_api_v1_customers_orders__order_id__get": {
                "cursor": {
                    "anyOf": [
                        {"maxLength": 2048, "minLength": 1, "type": "string"},
                        {"type": "null"},
                    ]
                },
                "itemLimit": {"maximum": 100, "minimum": 1, "type": "integer"},
            },
            "list_stock_batches_page_api_v1_warehouse_batches_page_get": {
                "page": {"maximum": 100000, "minimum": 1, "type": "integer"},
                "q": {"maxLength": 200, "type": "string"},
                "status": {
                    "enum": ["all", "IN_PROGRESS", "COMPLETED"],
                    "type": "string",
                },
            },
            "get_stock_batch_api_v1_warehouse_batches__batch_id__get": {},
            "list_warehouse_stock_movements_page_api_v1_warehouse_stock_movements_page_get": {
                "movementType": {
                    "enum": ["all", "RECEIPT", "SHIPMENT"],
                    "type": "string",
                },
                "page": {"maximum": 100000, "minimum": 1, "type": "integer"},
                "q": {"maxLength": 200, "type": "string"},
            },
            "get_warehouse_stock_movement_api_v1_warehouse_stock_movements__movement_id__get": {},
        }
        expected_path_schemas = {
            "list_manufacturers_api_v1_manufacturers_get": {},
            "list_customer_orders_page_api_v1_customers_orders_page_get": {},
            "get_customer_order_api_v1_customers_orders__order_id__get": {
                "order_id": {"type": "string"},
            },
            "list_stock_batches_page_api_v1_warehouse_batches_page_get": {},
            "get_stock_batch_api_v1_warehouse_batches__batch_id__get": {
                "batch_id": {"type": "string"},
            },
            "list_warehouse_stock_movements_page_api_v1_warehouse_stock_movements_page_get": {},
            "get_warehouse_stock_movement_api_v1_warehouse_stock_movements__movement_id__get": {
                "movement_id": {"type": "string"},
            },
        }
        self.assertEqual(expected_contracts, module.STORE_OWNER_REQUIRED_READ_CONTRACTS)
        self.assertEqual(
            expected_path_schemas,
            module.STORE_OWNER_REQUIRED_READ_PATH_SCHEMAS,
        )
        self.assertEqual(
            expected_query_schemas,
            module.STORE_OWNER_REQUIRED_READ_QUERY_SCHEMAS,
        )
        risks = {module.STORE_OWNER_CAPABILITIES_NAME: "read"}

        def handler(name: str, arguments: dict):
            if name == "discover_raw_capabilities":
                capability_name = arguments["query"]
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "capabilities": [
                                {"name": capability_name, "risk": risks[capability_name]}
                            ]
                        },
                    }
                )
            if name == "get_raw_capability_schema":
                capability_name = arguments["name"]
                return tool_result(
                    {
                        "ok": True,
                        "summary": {
                            "schema_hash": f"hash-{capability_name}",
                            "risk": risks[capability_name],
                        },
                        "data": {"input_schema": {"type": "object"}},
                    }
                )
            self.assertEqual("call_raw_capability", name)
            if arguments["name"] == module.STORE_OWNER_CAPABILITIES_NAME:
                operation_id = arguments["arguments"]["operation_id"]
                expected = {item[0]: (item[1], item[2]) for item in expected_contracts}
                path_fields, query_fields = expected[operation_id]
                self.assertEqual(query_fields, frozenset(expected_query_schemas[operation_id]))
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "ok": True,
                            "data_included": False,
                            "summary": {
                                "operation_id": operation_id,
                                "method": "GET",
                                "risk": "read",
                                "response_statuses": ["200"],
                                "response_content_types": ["application/json"],
                            },
                            "input_contract": {
                                "contract_version": "store-owner-input-contract-v1",
                                "path_parameters": {
                                    "type": "object",
                                    "properties": expected_path_schemas[operation_id],
                                    "required": sorted(path_fields),
                                    "additionalProperties": False,
                                },
                                "query_parameters": {
                                    "type": "object",
                                    "properties": expected_query_schemas[operation_id],
                                    "required": [],
                                    "additionalProperties": False,
                                },
                                "request_body": {"required": False, "content": []},
                            },
                        },
                    }
                )
            self.fail(f"unexpected raw capability call: {arguments['name']}")

        session = ScriptSession(handler)
        checks = await module._store_owner_read_checks(session, {})

        self.assertTrue(all(checks.values()))
        raw_calls = [
            arguments for name, arguments in session.calls if name == "call_raw_capability"
        ]
        self.assertEqual(len(module.STORE_OWNER_REQUIRED_READ_CONTRACTS), len(raw_calls))
        self.assertTrue(all(call["allow_large_output"] for call in raw_calls))
        self.assertTrue(
            all(call["name"] == module.STORE_OWNER_CAPABILITIES_NAME for call in raw_calls)
        )

        def query_drift_handler(name: str, arguments: dict):
            result = handler(name, arguments)
            if (
                name == "call_raw_capability"
                and arguments["arguments"]["operation_id"]
                == module.STORE_OWNER_READ_PROBE_OPERATION
            ):
                query = result.structuredContent["data"]["input_contract"]["query_parameters"]
                query["properties"] = {**query["properties"], "q": {"type": "string"}}
            return result

        with self.assertRaisesRegex(RuntimeError, "store owner capability contract is invalid"):
            await module._store_owner_read_checks(ScriptSession(query_drift_handler), {})

        def path_drift_handler(name: str, arguments: dict):
            result = handler(name, arguments)
            if (
                name == "call_raw_capability"
                and arguments["name"] == module.STORE_OWNER_CAPABILITIES_NAME
                and arguments["arguments"]["operation_id"]
                == "get_customer_order_api_v1_customers_orders__order_id__get"
            ):
                result.structuredContent["data"]["input_contract"]["path_parameters"]["properties"][
                    "order_id"
                ] = {"type": "integer"}
            return result

        with self.assertRaisesRegex(
            RuntimeError,
            "store owner capability contract is invalid",
        ):
            await module._store_owner_read_checks(ScriptSession(path_drift_handler), {})

    async def test_transport_failure_reports_only_fixed_capability_context(self) -> None:
        module = load_script_module()

        with self.assertRaisesRegex(
            RuntimeError,
            r"MCP tool call failed: call_raw_capability\[api:/api/change_feed/bootstrap\] "
            r"\(ConnectionError\)",
        ) as caught:
            await module._call(
                FailingScriptSession(),
                {},
                "call_raw_capability",
                {"name": "api:/api/change_feed/bootstrap", "secret": "must-not-leak"},
            )

        self.assertNotIn("sensitive transport detail", str(caught.exception))
        self.assertNotIn("must-not-leak", str(caught.exception))

    async def test_repeated_public_tool_failure_cannot_be_masked(self) -> None:
        module = load_script_module()
        results = iter([tool_result({"ok": False}), tool_result({"ok": True, "data": {}})])
        session = ScriptSession(lambda _name, _arguments: next(results))
        calls: dict[str, bool] = {}

        await module._call(session, calls, "call_raw_capability", {"case": 1})
        await module._call(session, calls, "call_raw_capability", {"case": 2})

        self.assertFalse(calls["call_raw_capability"])

    async def test_web_checks_use_available_raw_web_capabilities(self) -> None:
        module = load_script_module()
        discovery_items = {
            "search_web_multi": {"name": "search_web_multi", "risk": "read"},
            "fetch_page_excerpt": {"name": "fetch_page_excerpt", "risk": "read"},
            "fetch_page_browser": {"name": "fetch_page_browser", "risk": "read"},
            "research_drive2_cases": {"name": "research_drive2_cases", "risk": "read"},
            "research_part_public_evidence": {
                "name": "research_part_public_evidence",
                "risk": "read",
            },
        }
        raw_calls: list[dict] = []

        def handler(name: str, arguments: dict):
            if name == "discover_raw_capabilities":
                return tool_result(
                    {
                        "ok": True,
                        "data": {"capabilities": [discovery_items[arguments["query"]]]},
                    }
                )
            if name == "get_raw_capability_schema":
                return tool_result(
                    {
                        "ok": True,
                        "summary": {"schema_hash": "schema-hash", "risk": "read"},
                    }
                )
            self.assertEqual("call_raw_capability", name)
            raw_calls.append(arguments)
            if arguments["name"] == "fetch_page_browser":
                return tool_result(
                    {
                        "ok": False,
                        "data": {
                            "error": "browser_egress_isolation_required",
                            "mode": "browser",
                            "access_flags": ["browser_egress_unverified"],
                        },
                    }
                )
            return tool_result({"ok": True, "data": {}})

        checks = await module._run_web_checks(ScriptSession(handler), {})

        self.assertTrue(all(checks.values()))
        self.assertEqual(set(discovery_items), {item["name"] for item in raw_calls})
        self.assertTrue(checks["fetch_page_browser_safe_state"])
        browser_probe = next(item for item in raw_calls if item["name"] == "fetch_page_browser")
        self.assertEqual(browser_probe["arguments"]["url"], "https://example.com")
        e7_probe = next(
            item for item in raw_calls if item["name"] == "research_part_public_evidence"
        )
        self.assertEqual(e7_probe["arguments"]["max_pages"], 0)
        self.assertEqual(e7_probe["arguments"]["providers"], ["searxng"])

    def test_change_feed_page_rejects_gap_after_acked_sequence(self) -> None:
        module = load_script_module()
        page = {
            "format": "crm_change_feed_page_v1",
            "generation": "generation-gap",
            "consumer_id": module.CHANGE_FEED_SMOKE_CONSUMER_ID,
            "high_water": 6,
            "delivery_high_water": 6,
            "acked_sequence": 4,
            "from_sequence": 6,
            "through_sequence": 6,
            "events": [
                {
                    "sequence": 6,
                    "event_id": "event-6",
                    "occurred_at": "2026-07-21T00:00:00+00:00",
                    "action": "card_updated",
                    "entity_type": "card",
                    "entity_id": "card:opaque",
                    "change_type": "update",
                    "tombstone": False,
                }
            ],
            "replay_cursor": "replay-gap",
            "next_cursor": None,
            "ack": "ack-gap",
            "caught_up": True,
        }

        with self.assertRaisesRegex(RuntimeError, "sequence window"):
            module._validated_change_feed_page(
                page,
                consumer_id=module.CHANGE_FEED_SMOKE_CONSUMER_ID,
            )

    async def test_change_feed_probe_replays_exact_page_and_acks(self) -> None:
        module = load_script_module()
        risks = {
            module.CHANGE_FEED_BOOTSTRAP_NAME: "write",
            module.CHANGE_FEED_READ_NAME: "read",
            module.CHANGE_FEED_ACK_NAME: "write",
        }
        read_count = 0

        def handler(name: str, arguments: dict):
            nonlocal read_count
            if name == "discover_raw_capabilities":
                capability_name = arguments["query"]
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "capabilities": [
                                {"name": capability_name, "risk": risks[capability_name]}
                            ]
                        },
                    }
                )
            if name == "get_raw_capability_schema":
                capability_name = arguments["name"]
                return tool_result(
                    {
                        "ok": True,
                        "summary": {
                            "schema_hash": f"hash-{capability_name}",
                            "risk": risks[capability_name],
                        },
                        "data": {"input_schema": {"type": "object"}},
                    }
                )
            raw_name = arguments["name"]
            consumer_id = arguments["arguments"]["consumer_id"]
            if raw_name == module.CHANGE_FEED_BOOTSTRAP_NAME:
                return raw_write_result(
                    {
                        "ok": True,
                        "data": {
                            "format": "crm_change_feed_bootstrap_v1",
                            "generation": "generation-1",
                            "consumer_id": consumer_id,
                            "high_water": 1,
                            "acked_sequence": 0,
                            "pending_high_water": None,
                            "has_unacked": True,
                        },
                    },
                    check="exact_change_feed_bootstrap_checkpoint",
                )
            if raw_name == module.CHANGE_FEED_READ_NAME:
                read_count += 1
                event = {
                    "sequence": 1,
                    "event_id": "event-1",
                    "occurred_at": "2026-07-21T00:00:00+00:00",
                    "action": "card_updated",
                    "entity_type": "card",
                    "entity_id": "card:opaque",
                    "change_type": "update",
                    "tombstone": False,
                    "correlation_ref": "corr:opaque",
                    "idempotency_ref": "idem:opaque",
                    "producer": "audit_event",
                }
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "ok": True,
                            "data": {
                                "format": "crm_change_feed_page_v1",
                                "generation": "generation-1",
                                "consumer_id": consumer_id,
                                "high_water": 1,
                                "delivery_high_water": 1,
                                "acked_sequence": 0,
                                "from_sequence": 1,
                                "through_sequence": 1,
                                "events": [event],
                                "replay_cursor": "replay-token",
                                "next_cursor": None,
                                "ack": "ack-token",
                                "caught_up": True,
                            },
                        },
                    }
                )
            self.assertEqual(module.CHANGE_FEED_ACK_NAME, raw_name)
            return raw_write_result(
                {
                    "ok": True,
                    "data": {
                        "format": "crm_change_feed_ack_v1",
                        "generation": "generation-1",
                        "consumer_id": consumer_id,
                        "high_water": 1,
                        "acked_sequence": 1,
                        "changed": True,
                        "delivery_complete": True,
                    },
                },
                check="exact_change_feed_ack_checkpoint",
            )

        session = ScriptSession(handler)
        result = await module._run_change_feed_probes(
            session,
            {},
            smoke_id="3" * 32,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(2, read_count)
        self.assertEqual(1, result["event_count"])
        self.assertNotIn("events", result)
        read_arguments = [
            arguments["arguments"]
            for name, arguments in session.calls
            if name == "call_raw_capability" and arguments["name"] == module.CHANGE_FEED_READ_NAME
        ]
        self.assertNotIn("cursor", read_arguments[0])
        self.assertEqual("replay-token", read_arguments[1]["cursor"])

    async def test_change_feed_probe_fails_closed_on_replay_drift(self) -> None:
        module = load_script_module()
        risks = {
            module.CHANGE_FEED_BOOTSTRAP_NAME: "write",
            module.CHANGE_FEED_READ_NAME: "read",
            module.CHANGE_FEED_ACK_NAME: "write",
        }
        read_count = 0

        def handler(name: str, arguments: dict):
            nonlocal read_count
            if name == "discover_raw_capabilities":
                capability_name = arguments["query"]
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "capabilities": [
                                {"name": capability_name, "risk": risks[capability_name]}
                            ]
                        },
                    }
                )
            if name == "get_raw_capability_schema":
                capability_name = arguments["name"]
                return tool_result(
                    {
                        "ok": True,
                        "summary": {"schema_hash": "hash", "risk": risks[capability_name]},
                        "data": {"input_schema": {"type": "object"}},
                    }
                )
            raw_name = arguments["name"]
            consumer_id = arguments["arguments"]["consumer_id"]
            if raw_name == module.CHANGE_FEED_BOOTSTRAP_NAME:
                return raw_write_result(
                    {
                        "ok": True,
                        "data": {
                            "format": "crm_change_feed_bootstrap_v1",
                            "generation": "generation-1",
                            "consumer_id": consumer_id,
                            "high_water": 1,
                            "acked_sequence": 0,
                            "pending_high_water": None,
                            "has_unacked": True,
                        },
                    },
                    check="exact_change_feed_bootstrap_checkpoint",
                )
            if raw_name == module.CHANGE_FEED_READ_NAME:
                read_count += 1
                event_id = f"event-{read_count}"
                event = {
                    "sequence": 1,
                    "event_id": event_id,
                    "occurred_at": "2026-07-21T00:00:00+00:00",
                    "action": "card_updated",
                    "entity_type": "card",
                    "entity_id": "card:opaque",
                    "change_type": "update",
                    "tombstone": False,
                }
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "ok": True,
                            "data": {
                                "format": "crm_change_feed_page_v1",
                                "generation": "generation-1",
                                "consumer_id": consumer_id,
                                "high_water": 1,
                                "delivery_high_water": 1,
                                "acked_sequence": 0,
                                "from_sequence": 1,
                                "through_sequence": 1,
                                "events": [event],
                                "replay_cursor": "replay",
                                "next_cursor": None,
                                "ack": "ack",
                                "caught_up": True,
                            },
                        },
                    }
                )
            self.assertEqual(module.CHANGE_FEED_ACK_NAME, raw_name)
            return raw_write_result(
                {
                    "ok": True,
                    "data": {
                        "format": "crm_change_feed_ack_v1",
                        "generation": "generation-1",
                        "consumer_id": consumer_id,
                        "acked_sequence": 1,
                        "changed": True,
                        "delivery_complete": True,
                    },
                },
                check="exact_change_feed_ack_checkpoint",
            )

        session = ScriptSession(handler)
        with self.assertRaisesRegex(RuntimeError, "replay"):
            await module._run_change_feed_probes(
                session,
                {},
                smoke_id="4" * 32,
            )
        self.assertTrue(
            any(
                name == "call_raw_capability" and arguments["name"] == module.CHANGE_FEED_ACK_NAME
                for name, arguments in session.calls
            )
        )

    async def test_change_feed_probe_accepts_clean_caught_up_empty_page(self) -> None:
        module = load_script_module()
        risks = {
            module.CHANGE_FEED_BOOTSTRAP_NAME: "write",
            module.CHANGE_FEED_READ_NAME: "read",
            module.CHANGE_FEED_ACK_NAME: "write",
        }

        def handler(name: str, arguments: dict):
            if name == "discover_raw_capabilities":
                capability_name = arguments["query"]
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "capabilities": [
                                {"name": capability_name, "risk": risks[capability_name]}
                            ]
                        },
                    }
                )
            if name == "get_raw_capability_schema":
                capability_name = arguments["name"]
                return tool_result(
                    {
                        "ok": True,
                        "summary": {"schema_hash": "hash", "risk": risks[capability_name]},
                        "data": {"input_schema": {"type": "object"}},
                    }
                )
            raw_name = arguments["name"]
            consumer_id = arguments["arguments"]["consumer_id"]
            if raw_name == module.CHANGE_FEED_BOOTSTRAP_NAME:
                return raw_write_result(
                    {
                        "ok": True,
                        "data": {
                            "format": "crm_change_feed_bootstrap_v1",
                            "generation": "generation-empty",
                            "consumer_id": consumer_id,
                            "high_water": 7,
                            "acked_sequence": 7,
                            "pending_high_water": None,
                            "has_unacked": False,
                        },
                    },
                    check="exact_change_feed_bootstrap_checkpoint",
                )
            if raw_name == module.CHANGE_FEED_READ_NAME:
                return tool_result(
                    {
                        "ok": True,
                        "data": {
                            "ok": True,
                            "data": {
                                "format": "crm_change_feed_page_v1",
                                "generation": "generation-empty",
                                "consumer_id": consumer_id,
                                "high_water": 7,
                                "delivery_high_water": 7,
                                "acked_sequence": 7,
                                "from_sequence": None,
                                "through_sequence": None,
                                "events": [],
                                "replay_cursor": None,
                                "next_cursor": None,
                                "ack": None,
                                "caught_up": True,
                            },
                        },
                    }
                )
            raise AssertionError("ACK must not run for a clean empty page")

        session = ScriptSession(handler)
        result = await module._run_change_feed_probes(
            session,
            {},
            smoke_id="7" * 32,
        )

        self.assertEqual("caught_up_empty", result["status"])
        self.assertEqual(module.CHANGE_FEED_SMOKE_CONSUMER_ID, result["consumer_id"])
        self.assertFalse(result["replay_required"])
        self.assertFalse(result["ack_required"])
        self.assertFalse(
            any(
                name == "call_raw_capability" and arguments["name"] == module.CHANGE_FEED_ACK_NAME
                for name, arguments in session.calls
            )
        )

        checks = module._change_feed_probe_checks(result)
        self.assertTrue(all(checks.values()))

    def test_change_feed_probe_gate_rejects_inconsistent_empty_status(self) -> None:
        module = load_script_module()

        checks = module._change_feed_probe_checks(
            {
                "ok": True,
                "status": "caught_up_empty",
                "bootstrap_ledger_closed": True,
                "replay_required": True,
                "replay_exact": True,
                "ack_required": True,
                "ack_ledger_closed": True,
                "pii_free_projection": True,
            }
        )

        self.assertFalse(checks["change_feed_bootstrap_and_ack_ledgers_ok"])
        self.assertFalse(checks["change_feed_replay_exact"])

    def test_change_feed_probe_gate_accepts_bounded_partial_and_deduplicated_ack(self) -> None:
        module = load_script_module()
        base = {
            "ok": True,
            "bootstrap_ledger_closed": True,
            "replay_required": True,
            "replay_exact": True,
            "ack_required": True,
            "ack_ledger_closed": True,
            "pii_free_projection": True,
        }

        for status in ("replayed_and_acked_partial", "replayed_and_acked_deduplicated"):
            self.assertTrue(
                all(module._change_feed_probe_checks({**base, "status": status}).values())
            )


if __name__ == "__main__":
    unittest.main()
