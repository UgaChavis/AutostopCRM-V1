from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..json_safety import json_safe_value as _json_safe_value
from ..mcp.client import BoardApiClient
from ..models import normalize_bool
from ..services.snapshot_service import GPT_WALL_AGENT_EVENT_LIMIT
from .automotive_tools import AutomotiveLookupService
from .store_context import StoreQuotePartContext

_AGENT_TOOL_INT_ABS_MAX = 1_000_000_000

HARD_ACTION_TOOL_NAMES = frozenset(
    {"archive_card", "create_cashbox", "delete_cashbox", "create_cash_transaction"}
)
_CONTEXTUAL_HARD_ACTION_TOOL_NAMES = frozenset(
    {
        "update_repair_order",
        "replace_repair_order_works",
        "replace_repair_order_materials",
        "set_repair_order_status",
    }
)
_REPAIR_ORDER_MONEY_FIELDS = frozenset(
    {
        "amount",
        "cost_price",
        "discount",
        "payment_method",
        "paymentmethod",
        "payments",
        "payroll_postings",
        "prepayment",
        "price",
        "published_price",
        "customer_price",
        "client_price",
        "salary_amount",
        "total",
        "tax_label",
        "taxlabel",
        "work_salary_guarantee",
        "work_salary_cost_price",
    }
)
_CLOSING_REPAIR_ORDER_STATUSES = frozenset({"closed", "archived", "archive", "закрыт", "закрыта"})


def _contains_repair_order_money(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            str(key).strip().casefold() in _REPAIR_ORDER_MONEY_FIELDS
            or _contains_repair_order_money(item)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return any(_contains_repair_order_money(item) for item in value)
    return False


def _requires_explicit_user_authority(tool_name: str, args: dict[str, Any]) -> bool:
    if tool_name in HARD_ACTION_TOOL_NAMES:
        return True
    if tool_name == "set_repair_order_status":
        return str(args.get("status") or "").strip().casefold() in _CLOSING_REPAIR_ORDER_STATUSES
    if tool_name == "update_repair_order":
        repair_order = args.get("repair_order")
        status = repair_order.get("status") if isinstance(repair_order, dict) else ""
        return _contains_repair_order_money(repair_order) or (
            str(status or "").strip().casefold() in _CLOSING_REPAIR_ORDER_STATUSES
        )
    if tool_name in {"replace_repair_order_works", "replace_repair_order_materials"}:
        return _contains_repair_order_money(args.get("rows"))
    return False


def _json_dumps(payload: Any) -> str:
    return json.dumps(_json_safe_value(payload), ensure_ascii=False, allow_nan=False)


@dataclass(frozen=True)
class AgentToolDefinition:
    name: str
    description: str
    args_schema: dict[str, Any]


class ExternalToolBudgetExceeded(ValueError):
    pass


class AgentToolExecutor:
    def __init__(
        self,
        board_api: BoardApiClient,
        *,
        actor_name: str = "SERVER_AGENT",
        store_context: StoreQuotePartContext | None = None,
    ) -> None:
        self._board_api = board_api
        self._actor_name = actor_name
        self._automotive = AutomotiveLookupService()
        self._store_context = (
            store_context if store_context is not None else StoreQuotePartContext()
        )
        self._external_request_budget_default = 5
        self._external_request_budget = self._external_request_budget_default
        self._tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "ping_connector": self._ping_connector,
            "review_board": self._review_board,
            "list_columns": self._list_columns,
            "get_board_snapshot": self._get_board_snapshot,
            "get_board_content": self._get_board_content,
            "get_board_events": self._get_board_events,
            "get_gpt_wall": self._get_gpt_wall,
            "search_cards": self._search_cards,
            "get_card": self._get_card,
            "get_card_context": self._get_card_context,
            "get_store_quote_part_context": self._get_store_quote_part_context,
            "create_card": self._create_card,
            "update_card": self._update_card,
            "move_card": self._move_card,
            "mark_card_ready": self._mark_card_ready,
            "archive_card": self._archive_card,
            "restore_card": self._restore_card,
            "list_repair_orders": self._list_repair_orders,
            "get_repair_order": self._get_repair_order,
            "download_repair_order_print_pdf": self._download_repair_order_print_pdf,
            "update_repair_order": self._update_repair_order,
            "replace_repair_order_works": self._replace_repair_order_works,
            "replace_repair_order_materials": self._replace_repair_order_materials,
            "set_repair_order_status": self._set_repair_order_status,
            "list_cashboxes": self._list_cashboxes,
            "get_cash_journal": self._get_cash_journal,
            "get_cashbox": self._get_cashbox,
            "create_cashbox": self._create_cashbox,
            "delete_cashbox": self._delete_cashbox,
            "create_cash_transaction": self._create_cash_transaction,
            "decode_vin": self._decode_vin,
            "find_part_numbers": self._find_part_numbers,
            "search_part_numbers": self._search_part_numbers,
            "estimate_price_ru": self._estimate_price_ru,
            "lookup_part_prices": self._lookup_part_prices,
            "decode_dtc": self._decode_dtc,
            "search_fault_info": self._search_fault_info,
            "estimate_maintenance": self._estimate_maintenance,
            "search_web_multi": self._search_web_multi,
            "search_web": self._search_web,
            "fetch_page_excerpt": self._fetch_page_excerpt,
            "fetch_page_browser": self._fetch_page_browser,
            "research_drive2_cases": self._research_drive2_cases,
            "research_part_public_evidence": self._research_part_public_evidence,
        }

    @property
    def definitions(self) -> list[AgentToolDefinition]:
        return [
            AgentToolDefinition("ping_connector", "Check local CRM/API reachability.", {}),
            AgentToolDefinition(
                "review_board",
                "Get an operational board summary with alerts and priority cards.",
                {
                    "stale_hours": "optional int",
                    "overload_threshold": "optional int",
                    "priority_limit": "optional int",
                    "recent_event_limit": "optional int",
                },
            ),
            AgentToolDefinition("list_columns", "List board columns.", {}),
            AgentToolDefinition(
                "get_board_snapshot", "Get board snapshot.", {"archive_limit": "optional int"}
            ),
            AgentToolDefinition(
                "get_board_content",
                "Get the hidden Markdown board wall with cards and archive.",
                {
                    "include_archived": "optional bool",
                    "view_mode": "optional string",
                },
            ),
            AgentToolDefinition(
                "get_board_events",
                "Get the hidden Markdown event log wall.",
                {
                    "event_limit": "optional int",
                    "include_archived": "optional bool",
                },
            ),
            AgentToolDefinition(
                "get_gpt_wall",
                "Get board content and event log together. Use only for broad dumps; the agent path keeps this compact.",
                {
                    "include_archived": "optional bool",
                    "event_limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "search_cards",
                "Search cards by text and filters.",
                {
                    "query": "optional string",
                    "include_archived": "optional bool",
                    "column": "optional string",
                    "tag": "optional string",
                    "indicator": "optional string",
                    "status": "optional string",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition("get_card", "Get one card by id.", {"card_id": "required string"}),
            AgentToolDefinition(
                "get_card_context",
                "Get one card with related context and events.",
                {
                    "card_id": "required string",
                    "event_limit": "optional int",
                    "include_repair_order_text": "optional bool",
                },
            ),
            AgentToolDefinition(
                "get_store_quote_part_context",
                "Read bounded redacted Store quote-request and part context for a relevant query or intent. Read-only: it never updates Store or sends Telegram.",
                {
                    "query": "optional string",
                    "intent": "optional string",
                    "limit": "optional int, maximum 8",
                },
            ),
            AgentToolDefinition(
                "create_card",
                "Create a new card.",
                {
                    "vehicle": "optional string",
                    "title": "required string",
                    "description": "optional string",
                    "column": "optional string",
                    "tags": "optional array",
                    "deadline": "optional object",
                    "vehicle_profile": "optional object",
                },
            ),
            AgentToolDefinition(
                "update_card",
                "Update card fields.",
                {
                    "card_id": "required string",
                    "vehicle": "optional string",
                    "title": "optional string",
                    "description": "optional string",
                    "tags": "optional array",
                    "deadline": "optional object",
                    "vehicle_profile": "optional object",
                    "expected_updated_at": "optional string",
                    "response_mode": "optional string: full or compact",
                },
            ),
            AgentToolDefinition(
                "move_card",
                "Move a card to another column or position.",
                {
                    "card_id": "required string",
                    "column": "required string",
                    "before_card_id": "optional string",
                },
            ),
            AgentToolDefinition(
                "mark_card_ready",
                "Mark a vehicle card as ready: move it to 'Готовые автомобили', add the ready tag, and move the repair order to the ready list. Use this when the operator says the car is ready.",
                {"card_id": "required string"},
            ),
            AgentToolDefinition(
                "archive_card",
                "Archive a card.",
                {"card_id": "required string", "expected_updated_at": "required string"},
            ),
            AgentToolDefinition(
                "restore_card",
                "Restore an archived card.",
                {"card_id": "required string", "column": "optional string"},
            ),
            AgentToolDefinition(
                "list_repair_orders",
                "List repair orders.",
                {
                    "limit": "optional int",
                    "status": "optional string",
                    "query": "optional string",
                    "sort_by": "optional string",
                    "sort_dir": "optional string",
                },
            ),
            AgentToolDefinition(
                "get_repair_order", "Get repair order by card id.", {"card_id": "required string"}
            ),
            AgentToolDefinition(
                "download_repair_order_print_pdf",
                "Download the CRM-generated PDF for a repair order, invoice, invoice-factura, completion act, acceptance act, parts sale document, or inspection sheet as base64.",
                {
                    "card_id": "required string",
                    "selected_document_ids": "optional array of document ids",
                    "selected_template_ids": "optional object",
                    "print_settings": "optional object",
                },
            ),
            AgentToolDefinition(
                "update_repair_order",
                "Update repair order object for a card.",
                {
                    "card_id": "required string",
                    "repair_order": "required object",
                    "expected_updated_at": "required for replacing works, materials or payments",
                },
            ),
            AgentToolDefinition(
                "replace_repair_order_works",
                "Replace repair order works rows.",
                {
                    "card_id": "required string",
                    "rows": "required array",
                    "expected_updated_at": "required string",
                },
            ),
            AgentToolDefinition(
                "replace_repair_order_materials",
                "Replace repair order material rows.",
                {
                    "card_id": "required string",
                    "rows": "required array",
                    "expected_updated_at": "required string",
                },
            ),
            AgentToolDefinition(
                "set_repair_order_status",
                "Set repair order status.",
                {"card_id": "required string", "status": "required string"},
            ),
            AgentToolDefinition("list_cashboxes", "List cashboxes.", {"limit": "optional int"}),
            AgentToolDefinition(
                "get_cash_journal",
                "Read the machine-readable cashbox journal with Markdown human report.",
                {"months": "optional int", "limit": "optional int"},
            ),
            AgentToolDefinition(
                "get_cashbox",
                "Get one cashbox with transactions.",
                {"cashbox_id": "required string", "transaction_limit": "optional int"},
            ),
            AgentToolDefinition("create_cashbox", "Create a cashbox.", {"name": "required string"}),
            AgentToolDefinition(
                "delete_cashbox", "Delete a cashbox.", {"cashbox_id": "required string"}
            ),
            AgentToolDefinition(
                "create_cash_transaction",
                "Create cashbox income or expense. Expense requires a note with at least 10 visible characters.",
                {
                    "cashbox_id": "required string",
                    "direction": "required string",
                    "amount": "required number/string",
                    "note": "required for expense, optional for income",
                },
            ),
            AgentToolDefinition(
                "decode_vin",
                "Decode a VIN using external trusted sources.",
                {"vin": "required string"},
            ),
            AgentToolDefinition(
                "find_part_numbers",
                "Find OEM/catalog part numbers with trusted whitelisted sources.",
                {
                    "query": "required string",
                    "vehicle": "optional string/object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "search_part_numbers",
                "Search OEM/catalog part numbers for a vehicle and requested part.",
                {
                    "part_query": "required string",
                    "vehicle_context": "optional object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "estimate_price_ru",
                "Estimate Russian-market part prices from trusted whitelisted sources.",
                {
                    "part_number": "required string",
                    "vehicle": "optional string/object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "lookup_part_prices",
                "Search market prices for a part number or part query.",
                {
                    "part_number_or_query": "required string",
                    "vehicle_context": "optional object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "decode_dtc",
                "Decode an OBD/DTC trouble code using trusted whitelisted sources.",
                {
                    "code": "required string",
                    "vehicle": "optional string/object",
                    "vehicle_context": "optional object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "search_fault_info",
                "Search fault symptoms and repair notes with trusted whitelisted sources.",
                {
                    "query": "required string",
                    "vehicle": "optional string/object",
                    "vehicle_context": "optional object",
                    "limit": "optional int",
                },
            ),
            AgentToolDefinition(
                "estimate_maintenance",
                "Build a preliminary maintenance plan for a vehicle.",
                {
                    "service_type": "optional string",
                    "vehicle_context": "optional object",
                },
            ),
            AgentToolDefinition(
                "search_web_multi",
                "Search the public web through configured providers: SearXNG, Marginalia, DuckDuckGo, and optional API providers.",
                {
                    "query": "required string",
                    "limit": "optional int",
                    "allowed_domains": "optional array",
                    "providers": "optional array",
                },
            ),
            AgentToolDefinition(
                "search_web",
                "Legacy DuckDuckGo HTML search by free-text query.",
                {
                    "query": "required string",
                    "limit": "optional int",
                    "allowed_domains": "optional array",
                },
            ),
            AgentToolDefinition(
                "fetch_page_excerpt",
                "Fetch a plain-text public web page excerpt through bounded HTTP requests with public-address and redirect validation.",
                {"url": "required string", "max_chars": "optional int"},
            ),
            AgentToolDefinition(
                "fetch_page_browser",
                "Browser page rendering is unavailable until a verified private-range egress-isolated renderer is deployed; use fetch_page_excerpt.",
                {
                    "url": "required string",
                    "max_chars": "optional int",
                    "wait_ms": "optional int",
                },
            ),
        ]

    def describe_for_prompt(
        self,
        *,
        task_type: str | None = None,
        context_kind: str | None = None,
    ) -> str:
        del task_type, context_kind
        lines = []
        for item in self.definitions:
            lines.append(f"- {item.name}: {item.description}")
            if item.name in HARD_ACTION_TOOL_NAMES:
                lines.append(
                    "  requires explicit user authority and confirmation=explicit_user_authority"
                )
            elif item.name in _CONTEXTUAL_HARD_ACTION_TOOL_NAMES:
                lines.append(
                    "  requires explicit user authority only for money, customer-visible price, or closing an order"
                )
            lines.append(f"  args: {_json_dumps(item.args_schema)}")
        return "\n".join(lines)

    def execute(self, tool_name: str, args: dict[str, Any] | None) -> dict[str, Any]:
        normalized_tool_name = str(tool_name or "").strip().lower()
        normalized_args = args if isinstance(args, dict) else {}
        if (
            _requires_explicit_user_authority(normalized_tool_name, normalized_args)
            and normalized_args.get("confirmation") != "explicit_user_authority"
        ):
            raise PermissionError(f"{normalized_tool_name} requires explicit user authority")
        handler = self._tools.get(normalized_tool_name)
        if handler is None:
            raise KeyError(f"Unknown agent tool: {tool_name}")
        return handler(normalized_args)

    def reset_task_budget(self) -> None:
        self._external_request_budget = self._external_request_budget_default
        reset_cache = getattr(self._automotive, "reset_task_cache", None)
        if callable(reset_cache):
            reset_cache()

    def _ping_connector(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.health()

    def _review_board(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.review_board(
            stale_hours=self._maybe_int(args.get("stale_hours")),
            overload_threshold=self._maybe_int(args.get("overload_threshold")),
            priority_limit=self._maybe_int(args.get("priority_limit")),
            recent_event_limit=self._maybe_int(args.get("recent_event_limit")),
        )

    def _list_columns(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.list_columns()

    def _get_board_snapshot(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_board_snapshot(
            archive_limit=self._maybe_int(args.get("archive_limit"))
        )

    def _get_board_content(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_board_content(
            include_archived=self._maybe_bool(args.get("include_archived"), default=True),
            view_mode=self._maybe_text(args.get("view_mode")) or "agent",
        )

    def _get_board_events(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_board_events(
            event_limit=self._maybe_int(args.get("event_limit")) or 100,
            include_archived=self._maybe_bool(args.get("include_archived"), default=True),
        )

    def _get_gpt_wall(self, args: dict[str, Any]) -> dict[str, Any]:
        event_limit = self._maybe_int(args.get("event_limit"))
        effective_event_limit = (
            GPT_WALL_AGENT_EVENT_LIMIT
            if event_limit is None
            else max(1, min(event_limit, GPT_WALL_AGENT_EVENT_LIMIT))
        )
        return self._board_api.get_gpt_wall(
            include_archived=self._maybe_bool(args.get("include_archived"), default=True),
            event_limit=effective_event_limit,
            compact=True,
        )

    def _search_cards(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.search_cards(
            query=self._maybe_text(args.get("query")),
            include_archived=self._maybe_bool(args.get("include_archived"), default=False),
            column=self._maybe_text(args.get("column")),
            tag=self._maybe_text(args.get("tag")),
            indicator=self._maybe_text(args.get("indicator")),
            status=self._maybe_text(args.get("status")),
            limit=self._maybe_int(args.get("limit")),
        )

    def _get_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_card(self._required_text(args, "card_id"))

    def _get_card_context(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_card_context(
            self._required_text(args, "card_id"),
            event_limit=self._maybe_int(args.get("event_limit")) or 20,
            include_repair_order_text=self._maybe_bool(
                args.get("include_repair_order_text"), default=True
            ),
            read_only=True,
        )

    def _get_store_quote_part_context(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._store_context.lookup(
            query=self._maybe_text(args.get("query")) or "",
            intent=self._maybe_text(args.get("intent")) or "",
            limit=self._maybe_int(args.get("limit")),
        )

    def _create_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.create_card(
            vehicle=self._maybe_text(args.get("vehicle")) or "",
            title=self._required_text(args, "title"),
            description=self._maybe_text(args.get("description")) or "",
            column=self._maybe_text(args.get("column")),
            tags=self._maybe_list(args.get("tags")),
            deadline=self._maybe_dict(args.get("deadline")),
            vehicle_profile=self._maybe_dict(args.get("vehicle_profile")),
            actor_name=self._actor_name,
        )

    def _update_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.update_card(
            card_id=self._required_text(args, "card_id"),
            vehicle=self._maybe_text(args.get("vehicle")),
            title=self._maybe_text(args.get("title")),
            description=self._maybe_exact_text(args.get("description"))
            if "description" in args
            else None,
            tags=self._maybe_list(args.get("tags")),
            deadline=self._maybe_dict(args.get("deadline")),
            vehicle_profile=self._maybe_dict(args.get("vehicle_profile")),
            actor_name=self._actor_name,
            expected_updated_at=self._maybe_text(args.get("expected_updated_at")),
            response_mode=self._maybe_text(args.get("response_mode")),
        )

    def _move_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.move_card(
            card_id=self._required_text(args, "card_id"),
            column=self._required_text(args, "column"),
            before_card_id=self._maybe_text(args.get("before_card_id")),
            actor_name=self._actor_name,
        )

    def _mark_card_ready(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.mark_card_ready(
            card_id=self._required_text(args, "card_id"), actor_name=self._actor_name
        )

    def _archive_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.archive_card(
            expected_updated_at=self._required_text(args, "expected_updated_at"),
            card_id=self._required_text(args, "card_id"),
            actor_name=self._actor_name,
        )

    def _restore_card(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.restore_card(
            card_id=self._required_text(args, "card_id"),
            column=self._maybe_text(args.get("column")),
            actor_name=self._actor_name,
        )

    def _list_repair_orders(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.list_repair_orders(
            limit=self._maybe_int(args.get("limit")),
            status=self._maybe_text(args.get("status")),
            query=self._maybe_text(args.get("query")),
            sort_by=self._maybe_text(args.get("sort_by")),
            sort_dir=self._maybe_text(args.get("sort_dir")),
        )

    def _get_repair_order(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_repair_order(self._required_text(args, "card_id"))

    def _download_repair_order_print_pdf(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.download_repair_order_print_pdf(
            card_id=self._required_text(args, "card_id"),
            selected_document_ids=self._maybe_text_list(args.get("selected_document_ids")),
            selected_template_ids=self._maybe_dict(args.get("selected_template_ids")),
            print_settings=self._maybe_dict(args.get("print_settings")),
        )

    def _update_repair_order(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.update_repair_order(
            expected_updated_at=self._maybe_text(args.get("expected_updated_at")),
            card_id=self._required_text(args, "card_id"),
            repair_order=self._required_dict(args, "repair_order"),
            actor_name=self._actor_name,
        )

    def _replace_repair_order_works(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.replace_repair_order_works(
            expected_updated_at=self._required_text(args, "expected_updated_at"),
            card_id=self._required_text(args, "card_id"),
            rows=self._required_list(args, "rows"),
            actor_name=self._actor_name,
        )

    def _replace_repair_order_materials(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.replace_repair_order_materials(
            expected_updated_at=self._required_text(args, "expected_updated_at"),
            card_id=self._required_text(args, "card_id"),
            rows=self._required_list(args, "rows"),
            actor_name=self._actor_name,
        )

    def _set_repair_order_status(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.set_repair_order_status(
            card_id=self._required_text(args, "card_id"),
            status=self._required_text(args, "status"),
            actor_name=self._actor_name,
        )

    def _list_cashboxes(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.list_cashboxes(limit=self._maybe_int(args.get("limit")))

    def _get_cash_journal(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_cash_journal(
            months=self._maybe_int(args.get("months")),
            limit=self._maybe_int(args.get("limit")),
        )

    def _get_cashbox(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.get_cashbox(
            self._required_text(args, "cashbox_id"),
            transaction_limit=self._maybe_int(args.get("transaction_limit")),
        )

    def _create_cashbox(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.create_cashbox(
            self._required_text(args, "name"), actor_name=self._actor_name
        )

    def _delete_cashbox(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._board_api.delete_cashbox(
            self._required_text(args, "cashbox_id"), actor_name=self._actor_name
        )

    def _create_cash_transaction(self, args: dict[str, Any]) -> dict[str, Any]:
        amount = args.get("amount")
        if amount is None:
            raise ValueError("amount is required")
        return self._board_api.create_cash_transaction(
            cashbox_id=self._required_text(args, "cashbox_id"),
            direction=self._required_text(args, "direction"),
            amount=amount,
            note=self._maybe_text(args.get("note")) or "",
            actor_name=self._actor_name,
        )

    def _decode_vin(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.decode_vin(self._required_text(args, "vin"))

    def _find_part_numbers(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.find_part_numbers(
            query=self._required_text(args, "query"),
            vehicle=self._vehicle_payload(args.get("vehicle") or args.get("vehicle_context")),
            limit=self._maybe_int(args.get("limit")) or 5,
        )

    def _search_part_numbers(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.search_part_numbers(
            vehicle_context=self._maybe_dict(args.get("vehicle_context")),
            part_query=self._required_text(args, "part_query"),
            limit=self._maybe_int(args.get("limit")) or 8,
        )

    def _estimate_price_ru(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.estimate_price_ru(
            part_number=self._required_text(args, "part_number"),
            vehicle=self._vehicle_payload(args.get("vehicle") or args.get("vehicle_context")),
            limit=self._maybe_int(args.get("limit")) or 5,
        )

    def _lookup_part_prices(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.lookup_part_prices(
            vehicle_context=self._maybe_dict(args.get("vehicle_context")),
            part_number_or_query=self._required_text(args, "part_number_or_query"),
            limit=self._maybe_int(args.get("limit")) or 8,
        )

    def _decode_dtc(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.decode_dtc(
            code=self._required_text(args, "code"),
            vehicle_context=self._maybe_dict(args.get("vehicle_context")),
            vehicle=self._vehicle_payload(args.get("vehicle")),
            limit=self._maybe_int(args.get("limit")) or 5,
        )

    def _search_fault_info(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.search_fault_info(
            query=self._required_text(args, "query"),
            vehicle_context=self._maybe_dict(args.get("vehicle_context")),
            vehicle=self._vehicle_payload(args.get("vehicle")),
            limit=self._maybe_int(args.get("limit")) or 5,
        )

    def _estimate_maintenance(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._automotive.estimate_maintenance(
            vehicle_context=self._maybe_dict(args.get("vehicle_context")),
            service_type=self._maybe_text(args.get("service_type")) or "ТО",
        )

    def _search_web(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.search_web(
            query=self._required_text(args, "query"),
            limit=self._maybe_int(args.get("limit")) or 5,
            allowed_domains=self._maybe_list(args.get("allowed_domains")),
        )

    def _search_web_multi(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.search_web_multi(
            query=self._required_text(args, "query"),
            limit=self._maybe_int(args.get("limit")) or 5,
            allowed_domains=self._maybe_list(args.get("allowed_domains")),
            providers=self._maybe_text_list(args.get("providers")),
        )

    def _research_part_public_evidence(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        max_pages = self._maybe_int(args.get("max_pages"))
        return self._automotive.research_part_public_evidence(
            query=self._required_text(args, "query"),
            limit=self._maybe_int(args.get("limit")) or 3,
            allowed_domains=self._maybe_list(args.get("allowed_domains")),
            providers=self._maybe_text_list(args.get("providers")),
            max_pages=max_pages if max_pages is not None else 2,
        )

    def _fetch_page_excerpt(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.fetch_page_excerpt(
            url=self._required_text(args, "url"),
            max_chars=self._maybe_int(args.get("max_chars")) or 2500,
        )

    def _fetch_page_browser(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        wait_ms = self._maybe_int(args.get("wait_ms"))
        return self._automotive.fetch_page_browser(
            url=self._required_text(args, "url"),
            max_chars=self._maybe_int(args.get("max_chars")) or 2500,
            wait_ms=wait_ms if wait_ms is not None else 750,
        )

    def _research_drive2_cases(self, args: dict[str, Any]) -> dict[str, Any]:
        self._consume_external_request_budget()
        return self._automotive.research_drive2_cases(
            query=self._required_text(args, "query"),
            vehicle=self._maybe_text(args.get("vehicle")) or "",
            engine=self._maybe_text(args.get("engine")) or "",
            transmission=self._maybe_text(args.get("transmission")) or "",
            dtc_codes=self._maybe_text_list(args.get("dtc_codes")),
            max_cases=self._maybe_int(args.get("max_cases")) or 3,
        )

    def _required_text(self, args: dict[str, Any], key: str) -> str:
        value = self._maybe_text(args.get(key))
        if not value:
            raise ValueError(f"{key} is required")
        return value

    def _required_dict(self, args: dict[str, Any], key: str) -> dict[str, Any]:
        value = self._maybe_dict(args.get(key))
        if value is None:
            raise ValueError(f"{key} is required")
        return value

    def _required_list(self, args: dict[str, Any], key: str) -> list[Any]:
        value = self._maybe_list(args.get(key))
        if value is None:
            raise ValueError(f"{key} is required")
        return value

    def _maybe_text(self, value: Any) -> str | None:
        text = str(value).strip() if value is not None else ""
        return text or None

    def _maybe_exact_text(self, value: Any) -> str | None:
        return str(value) if value is not None else None

    def _maybe_int(self, value: Any) -> int | None:
        if value is None or value == "":
            return None
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            return None
        try:
            numeric = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(numeric) or not numeric.is_integer():
            return None
        if abs(numeric) > _AGENT_TOOL_INT_ABS_MAX:
            return None
        return int(numeric)

    def _maybe_bool(self, value: Any, *, default: bool) -> bool:
        return normalize_bool(value, default=default)

    def _maybe_dict(self, value: Any) -> dict[str, Any] | None:
        return value if isinstance(value, dict) else None

    def _maybe_list(self, value: Any) -> list[Any] | None:
        return value if isinstance(value, list) else None

    def _maybe_text_list(self, value: Any) -> list[str] | None:
        items = self._maybe_list(value)
        if items is None:
            return None
        normalized = [str(item).strip() for item in items if str(item).strip()]
        return normalized or None

    def _vehicle_payload(self, value: Any) -> dict[str, Any] | None:
        if isinstance(value, dict):
            return value
        text = self._maybe_text(value)
        return {"vehicle": text} if text else None

    def _consume_external_request_budget(self) -> None:
        if self._external_request_budget <= 0:
            raise ExternalToolBudgetExceeded("External web tool budget exceeded for this task.")
        self._external_request_budget -= 1
