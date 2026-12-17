from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from ..operator_permissions import (
    EMPLOYEES_CASHBOXES_ACCESS_PERMISSION,
    EMPLOYEES_READ_ACCESS_PERMISSION,
)

RouteHandler = Callable[[dict[str, Any] | None], dict[str, Any]]


_PROXIED_WRITE_ROUTE_PATHS = {
    "/api/create_card",
    "/api/create_column",
    "/api/rename_column",
    "/api/move_column",
    "/api/delete_column",
    "/api/create_cashbox",
    "/api/reorder_cashboxes",
    "/api/create_cashbox_transfer",
    "/api/mark_cashbox_notifications_seen",
    "/api/save_employee",
    "/api/toggle_employee",
    "/api/delete_employee",
    "/api/save_operator_user",
    "/api/set_operator_user_employee",
    "/api/delete_operator_user",
    "/api/create_client",
    "/api/update_client",
    "/api/delete_client",
    "/api/link_card_to_client",
    "/api/unlink_card_from_client",
    "/api/upsert_client_vehicle",
    "/api/delete_client_vehicle",
    "/api/delete_cashbox",
    "/api/delete_gateway_attestation_payment_fixture",
    "/api/create_cash_transaction",
    "/api/save_inventory_item",
    "/api/replenish_inventory_item",
    "/api/write_off_inventory_item",
    "/api/return_inventory_movement",
    "/api/create_employee_salary_transaction",
    "/api/create_employee_shift_accrual",
    "/api/reset_employee_salary_balance",
    "/api/cancel_cash_transaction",
    "/api/cancel_last_cash_transaction",
    "/api/finance_audit/apply_safe_fixes",
    "/api/create_sticky",
    "/api/autofill_repair_order",
    "/api/agent_enqueue_task",
    "/api/save_agent_scheduled_task",
    "/api/delete_agent_scheduled_task",
    "/api/pause_agent_scheduled_task",
    "/api/resume_agent_scheduled_task",
    "/api/run_agent_scheduled_task",
    "/api/run_full_card_enrichment",
    "/api/set_card_ai_autofill",
    "/api/cleanup_card_content",
    "/api/bulk_set_deadline_if_below",
    "/api/bulk_refresh_board_summaries",
    "/api/cleanup_card",
    "/api/apply_ready_unpaid_followups",
    "/api/run_manager_operation",
    "/api/rollback_manager_run",
    "/api/update_board_settings",
    "/api/save_telegram_agent_behavior",
    "/api/patch_telegram_agent_behavior",
    "/api/manager_structure/apply",
    "/api/get_repair_order",
    "/api/update_repair_order",
    "/api/correct_repair_order_number",
    "/api/set_repair_order_status",
    "/api/reopen_repair_order",
    "/api/replace_repair_order_works",
    "/api/replace_repair_order_materials",
    "/api/preview_repair_order_print_documents",
    "/api/export_repair_order_print_pdf",
    "/api/print_repair_order_documents",
    "/api/save_inspection_sheet_form",
    "/api/autofill_inspection_sheet_form",
    "/api/save_completion_act_form",
    "/api/reset_completion_act_form",
    "/api/save_print_template",
    "/api/duplicate_print_template",
    "/api/delete_print_template",
    "/api/set_default_print_template",
    "/api/save_print_module_settings",
    "/api/update_card",
    "/api/set_card_board_summary",
    "/api/mark_card_seen",
    "/api/update_sticky",
    "/api/set_card_deadline",
    "/api/start_card_timer",
    "/api/stop_card_timer",
    "/api/set_card_indicator",
    "/api/move_card",
    "/api/mark_card_ready",
    "/api/bulk_move_cards",
    "/api/move_sticky",
    "/api/archive_card",
    "/api/restore_card",
    "/api/delete_sticky",
    "/api/add_card_attachment",
    "/api/remove_card_attachment",
    "/api/upload_shared_file",
    "/api/rename_shared_file",
    "/api/delete_shared_file",
    "/api/copy_shared_file",
    "/api/paste_shared_file",
    "/api/paste_shared_files_from_clipboard",
    "/api/update_shared_file_position",
    "/api/open_card",
    "/api/automation_center/control",
    "/api/change_feed/register",
}

_OPERATOR_SESSION_ROUTE_PATHS = {
    "/api/logout_operator",
    "/api/get_operator_profile",
    "/api/update_personal_board_preferences",
    "/api/get_display_dashboard",
    "/api/get_telegram_agent_behavior",
    "/api/manager_structure",
    "/api/manager_structure/tool_catalog",
    "/api/manager_structure/network",
    "/api/manager_structure/qwen",
    "/api/save_telegram_agent_behavior",
    "/api/patch_telegram_agent_behavior",
    "/api/manager_structure/apply",
    "/api/open_card",
    "/api/reset_employee_salary_balance",
    "/api/automation_center/status",
}

_ADMIN_ONLY_ROUTE_PATHS = {
    "/api/list_operator_users",
    "/api/save_operator_user",
    "/api/set_operator_user_employee",
    "/api/delete_operator_user",
    "/api/get_operator_user_report",
    "/api/correct_repair_order_number",
    "/api/finance_audit/apply_safe_fixes",
    "/api/automation_center/control",
    "/api/manager_structure/apply",
}

EMPLOYEES_CASHBOXES_PERMISSION_ROUTES = frozenset(
    {
        "/api/get_cash_journal",
        "/api/finance_audit",
        "/api/finance_audit/apply_safe_fixes",
        "/api/get_cashbox",
        "/api/create_cashbox",
        "/api/reorder_cashboxes",
        "/api/create_cashbox_transfer",
        "/api/mark_cashbox_notifications_seen",
        "/api/delete_cashbox",
        "/api/create_cash_transaction",
        "/api/cancel_cash_transaction",
        "/api/cancel_last_cash_transaction",
        "/api/save_employee",
        "/api/toggle_employee",
        "/api/delete_employee",
        "/api/get_payroll_report",
        "/api/get_employee_salary_ledger",
        "/api/get_employee_salary_report",
        "/api/get_employee_salary_reconciliation",
        "/api/create_employee_salary_transaction",
        "/api/create_employee_shift_accrual",
        "/api/reset_employee_salary_balance",
    }
)

EMPLOYEES_READ_PERMISSION_ROUTES = frozenset(
    {
        "/api/get_payroll_report",
        "/api/get_employee_salary_ledger",
        "/api/get_employee_salary_report",
        "/api/get_employee_salary_reconciliation",
    }
)

_ROUTE_PERMISSION_REQUIREMENTS = {
    path: (
        EMPLOYEES_READ_ACCESS_PERMISSION
        if path in EMPLOYEES_READ_PERMISSION_ROUTES
        else EMPLOYEES_CASHBOXES_ACCESS_PERMISSION
    )
    for path in EMPLOYEES_CASHBOXES_PERMISSION_ROUTES
}

_OPERATOR_ACTIVITY_ROUTE_PATHS = {
    "/api/list_operator_activity",
    "/api/get_operator_activity_details",
    "/api/get_operator_activity_aggregates",
    "/api/export_operator_activity",
}

_READONLY_GET_ROUTE_PATHS = frozenset(
    {
        "/api/list_columns",
        "/api/get_cards",
        "/api/get_card",
        "/api/get_board_revision",
        "/api/get_board_snapshot",
        "/api/get_board_context",
        "/api/review_board",
        "/api/get_board_content",
        "/api/get_board_events",
        "/api/get_board_event_page",
        "/api/list_cashboxes",
        "/api/get_cash_journal",
        "/api/finance_audit",
        "/api/repair_order_number_audit",
        "/api/list_employees",
        "/api/list_clients",
        "/api/search_clients",
        "/api/list_clients_readonly",
        "/api/search_clients_readonly",
        "/api/get_client",
        "/api/get_client_stats",
        "/api/suggest_clients_for_card",
        "/api/get_payroll_report",
        "/api/get_display_dashboard",
        "/api/get_telegram_agent_behavior",
        "/api/manager_structure",
        "/api/manager_structure/tool_catalog",
        "/api/manager_structure/network",
        "/api/manager_structure/qwen",
        "/api/get_employee_salary_ledger",
        "/api/get_employee_salary_report",
        "/api/get_employee_salary_reconciliation",
        "/api/preview_repair_order_reopen",
        "/api/get_repair_order_cycles",
        "/api/get_cashbox",
        "/api/get_gpt_wall",
        "/api/get_ai_chat_knowledge",
        "/api/agent_status",
        "/api/agent_tasks",
        "/api/agent_actions",
        "/api/agent_scheduled_tasks",
        "/api/get_card_log",
        "/api/search_cards",
        "/api/list_archived_cards",
        "/api/list_overdue_cards",
        "/api/list_repair_orders",
        "/api/get_operator_profile",
        "/api/list_operator_users",
        "/api/get_operator_user_report",
        "/api/list_operator_activity",
        "/api/get_operator_activity_details",
        "/api/get_operator_activity_aggregates",
        "/api/export_operator_activity",
        "/api/list_shared_files",
        "/api/get_shared_file_info",
        "/api/list_inventory_items",
        "/api/get_inventory_item",
        "/api/list_inventory_movements",
        "/api/automation_center/status",
    }
)

_CHECKPOINT_ROUTE_PATHS = {
    "/api/login_operator",
    "/api/logout_operator",
    "/api/change_feed/bootstrap",
    "/api/change_feed/ack",
}
_TECHNICAL_MAINTENANCE_ROUTE_PATHS = {
    "/api/change_feed/bootstrap",
    "/api/change_feed/ack",
}
_MAINTENANCE_SAFE_WRITE_ROUTE_PATHS = {"/api/update_personal_board_preferences"}
_POST_ONLY_READ_ROUTE_PATHS = frozenset(
    {
        "/api/audit_client_links",
        "/api/audit_repair_order_consistency",
        "/api/change_feed/read",
        "/api/change_feed/readiness",
        "/api/change_feed/summarize",
        "/api/fetch_shared_file",
        "/api/get_card_attachment",
        "/api/get_card_context",
        "/api/get_completion_act_form",
        "/api/get_inspection_sheet_form",
        "/api/get_repair_order_print_workspace",
        "/api/get_repair_order_text",
        "/api/list_card_attachments",
        "/api/list_cards_missing_manager_data",
        "/api/list_ready_unpaid_cards",
        "/api/manager_board_scan",
        "/api/read_card_attachment",
        "/api/search_inventory_items",
        "/api/triage_inbox_cards",
    }
)

_ROUTE_MUTATION_GROUPS = (
    frozenset(_PROXIED_WRITE_ROUTE_PATHS),
    frozenset(_MAINTENANCE_SAFE_WRITE_ROUTE_PATHS),
    frozenset(_CHECKPOINT_ROUTE_PATHS),
    _READONLY_GET_ROUTE_PATHS,
    _POST_ONLY_READ_ROUTE_PATHS,
)
for group_index, group in enumerate(_ROUTE_MUTATION_GROUPS):
    for other_group in _ROUTE_MUTATION_GROUPS[group_index + 1 :]:
        overlap = group & other_group
        if overlap:
            raise RuntimeError(f"Route has multiple mutation policies: {sorted(overlap)}")

# Complete, reviewed policy catalog for service, operator, and change-feed
# registries. Adding any route requires placing it in exactly one mutation
# group above; unknown names never inherit a read policy from their spelling.
ROUTE_POLICY_PATHS = frozenset().union(*_ROUTE_MUTATION_GROUPS)

RouteMutationKind = Literal["read", "write", "checkpoint", "render"]
RouteAuthKind = Literal["bearer", "operator", "admin", "service"]
RouteMaintenanceBehavior = Literal["allowed", "blocked", "technical"]
RouteResponseKind = Literal["json", "file", "html", "stream"]


@dataclass(frozen=True, slots=True)
class RouteSpec:
    path: str
    handler_name: str
    registry: str
    methods: frozenset[str]
    mutation_kind: RouteMutationKind
    auth_kind: RouteAuthKind
    maintenance_behavior: RouteMaintenanceBehavior
    response_kind: RouteResponseKind
    feed_expectation: str
    readback_class: str
    required_permission: str

    @property
    def is_write(self) -> bool:
        return self.mutation_kind in {"write", "checkpoint"}


def _route_operation(path: str) -> str:
    return path.removeprefix("/api/").replace("/", "_")


def _mutation_kind(path: str) -> RouteMutationKind:
    if path in _CHECKPOINT_ROUTE_PATHS:
        return "checkpoint"
    if path in _PROXIED_WRITE_ROUTE_PATHS or path in _MAINTENANCE_SAFE_WRITE_ROUTE_PATHS:
        return "write"
    if path in _READONLY_GET_ROUTE_PATHS or path in _POST_ONLY_READ_ROUTE_PATHS:
        return "read"
    raise ValueError(f"Route needs explicit policy metadata: {path}")


def _auth_kind(path: str) -> RouteAuthKind:
    if path in _ADMIN_ONLY_ROUTE_PATHS:
        return "admin"
    if path in _OPERATOR_SESSION_ROUTE_PATHS or path in _OPERATOR_ACTIVITY_ROUTE_PATHS:
        return "operator"
    return "bearer"


def _maintenance_behavior(path: str) -> RouteMaintenanceBehavior:
    if path in _TECHNICAL_MAINTENANCE_ROUTE_PATHS:
        return "technical"
    if path in _PROXIED_WRITE_ROUTE_PATHS:
        return "blocked"
    return "allowed"


def route_spec(path: str, handler: RouteHandler, *, registry: str) -> RouteSpec:
    if path not in ROUTE_POLICY_PATHS:
        raise ValueError(f"Route needs explicit policy metadata: {path}")
    mutation_kind = _mutation_kind(path)
    if mutation_kind == "write":
        feed_expectation = "coverage_required"
        readback_class = "coverage_required"
    elif mutation_kind == "checkpoint":
        feed_expectation = "reviewed_boundary"
        readback_class = "reviewed_boundary"
    else:
        feed_expectation = "not_applicable"
        readback_class = "not_applicable"
    spec = RouteSpec(
        path=path,
        handler_name=str(getattr(handler, "__name__", type(handler).__name__)),
        registry=registry,
        methods=frozenset({"GET", "POST"} if path in _READONLY_GET_ROUTE_PATHS else {"POST"}),
        mutation_kind=mutation_kind,
        auth_kind=_auth_kind(path),
        maintenance_behavior=_maintenance_behavior(path),
        response_kind="json",
        feed_expectation=feed_expectation,
        readback_class=readback_class,
        required_permission=_ROUTE_PERMISSION_REQUIREMENTS.get(path, ""),
    )
    validate_route_spec(spec)
    return spec


def validate_route_spec(spec: RouteSpec) -> None:
    if not spec.path.startswith("/api/") or "?" in spec.path:
        raise ValueError(f"Invalid API route path: {spec.path}")
    if not spec.handler_name or not spec.registry:
        raise ValueError(f"Route handler metadata is incomplete: {spec.path}")
    if "POST" not in spec.methods:
        raise ValueError(f"Registry route must retain POST compatibility: {spec.path}")
    if spec.auth_kind == "admin" and spec.path not in _ADMIN_ONLY_ROUTE_PATHS:
        raise ValueError(f"Admin route is not explicitly reviewed: {spec.path}")
    # Bearer and admin routes may carry a human-session permission overlay:
    # proxied UI requests are checked against the resolved operator while
    # trusted local integrations retain their existing service-principal contract.
    if spec.required_permission and spec.auth_kind not in {"bearer", "operator", "admin"}:
        raise ValueError(
            "Permission-scoped route must use bearer, operator, or admin authentication: "
            f"{spec.path}"
        )
    if spec.is_write and (
        spec.feed_expectation == "not_applicable" or spec.readback_class == "not_applicable"
    ):
        raise ValueError(f"Write route lacks feed/readback metadata: {spec.path}")
    if spec.maintenance_behavior == "blocked" and not spec.is_write:
        raise ValueError(f"Read route cannot be maintenance-blocked: {spec.path}")


def build_route_specs(routes: dict[str, RouteHandler], *, registry: str) -> dict[str, RouteSpec]:
    specs = {path: route_spec(path, handler, registry=registry) for path, handler in routes.items()}
    if len(specs) != len(routes):
        raise ValueError(f"Duplicate route path in {registry} registry.")
    return specs


def merge_route_specs(*registries: dict[str, RouteSpec]) -> dict[str, RouteSpec]:
    merged: dict[str, RouteSpec] = {}
    for registry in registries:
        overlap = set(merged) & set(registry)
        if overlap:
            raise ValueError(f"Route path appears in multiple registries: {sorted(overlap)}")
        merged.update(registry)
    return merged


def policy_for_route(path: str) -> RouteSpec:
    def policy_handler(_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return {}

    policy_handler.__name__ = _route_operation(path)
    return route_spec(path, policy_handler, registry="policy")


# Compatibility exports. Runtime consumers derive policy from their concrete
# RouteSpecs; these names remain stable for MCP/tests while downstream code
# migrates. Build the views through the same validated spec constructor so the
# exported classifications cannot use a second interpretation of route policy.
_COMPATIBILITY_POLICY_PATHS = ROUTE_POLICY_PATHS
_COMPATIBILITY_ROUTE_SPECS = {
    path: policy_for_route(path) for path in sorted(_COMPATIBILITY_POLICY_PATHS)
}
PROXIED_WRITE_ROUTES = frozenset(
    path
    for path, spec in _COMPATIBILITY_ROUTE_SPECS.items()
    if spec.mutation_kind == "write" and spec.maintenance_behavior == "blocked"
)
OPERATOR_SESSION_ROUTES = frozenset(
    path for path, spec in _COMPATIBILITY_ROUTE_SPECS.items() if spec.auth_kind == "operator"
)
ADMIN_ONLY_ROUTES = frozenset(
    path for path, spec in _COMPATIBILITY_ROUTE_SPECS.items() if spec.auth_kind == "admin"
)
READONLY_GET_ROUTES = frozenset(
    path for path, spec in _COMPATIBILITY_ROUTE_SPECS.items() if "GET" in spec.methods
)


def build_service_routes(
    service: Any,
    shared_files_service: Any,
    *,
    paste_shared_files_from_clipboard: RouteHandler,
) -> dict[str, RouteHandler]:
    def get_repair_order(payload: dict[str, Any] | None) -> dict[str, Any]:
        request_payload = dict(payload or {})
        request_payload.setdefault("create_if_missing", False)
        return service.get_repair_order(request_payload)

    def create_card(payload: dict[str, Any]) -> dict[str, Any]:
        return service.create_card(payload, require_client_revision=True)

    return {
        "/api/create_card": create_card,
        "/api/create_column": service.create_column,
        "/api/rename_column": service.rename_column,
        "/api/move_column": service.move_column,
        "/api/delete_column": service.delete_column,
        "/api/create_sticky": service.create_sticky,
        "/api/get_cards": service.get_cards,
        "/api/get_card": service.get_card,
        "/api/get_card_context": service.get_card_context,
        "/api/get_board_revision": service.get_board_revision,
        "/api/get_board_snapshot": service.get_board_snapshot,
        "/api/get_board_context": service.get_board_context,
        "/api/review_board": service.review_board,
        "/api/manager_board_scan": service.manager_board_scan,
        "/api/list_ready_unpaid_cards": service.list_ready_unpaid_cards,
        "/api/triage_inbox_cards": service.triage_inbox_cards,
        "/api/list_cards_missing_manager_data": service.list_cards_missing_manager_data,
        "/api/audit_repair_order_consistency": service.audit_repair_order_consistency,
        "/api/audit_client_links": service.audit_client_links,
        "/api/get_board_content": service.get_board_content,
        "/api/get_board_events": service.get_board_events,
        "/api/get_board_event_page": service.get_board_event_page,
        "/api/list_cashboxes": service.list_cashboxes,
        "/api/get_cash_journal": service.get_cash_journal,
        "/api/finance_audit": service.get_finance_audit,
        "/api/finance_audit/apply_safe_fixes": service.apply_finance_audit_safe_fixes,
        "/api/repair_order_number_audit": service.get_repair_order_number_audit,
        "/api/list_employees": service.list_employees,
        "/api/save_employee": service.save_employee,
        "/api/toggle_employee": service.toggle_employee,
        "/api/delete_employee": service.delete_employee,
        "/api/list_clients": service.list_clients,
        "/api/search_clients": service.search_clients,
        "/api/list_clients_readonly": service.list_clients_readonly,
        "/api/search_clients_readonly": service.search_clients_readonly,
        "/api/get_client": service.get_client,
        "/api/get_client_stats": service.get_client_stats,
        "/api/create_client": service.create_client,
        "/api/update_client": service.update_client,
        "/api/delete_client": service.delete_client,
        "/api/link_card_to_client": service.link_card_to_client,
        "/api/unlink_card_from_client": service.unlink_card_from_client,
        "/api/upsert_client_vehicle": service.upsert_client_vehicle,
        "/api/delete_client_vehicle": service.delete_client_vehicle,
        "/api/suggest_clients_for_card": service.suggest_clients_for_card,
        "/api/get_payroll_report": service.get_payroll_report,
        "/api/get_display_dashboard": service.get_display_dashboard,
        "/api/get_telegram_agent_behavior": service.get_telegram_agent_behavior,
        "/api/save_telegram_agent_behavior": service.save_telegram_agent_behavior,
        "/api/patch_telegram_agent_behavior": service.patch_telegram_agent_behavior,
        "/api/get_employee_salary_ledger": service.get_employee_salary_ledger,
        "/api/get_employee_salary_report": service.get_employee_salary_report,
        "/api/get_employee_salary_reconciliation": service.get_employee_salary_reconciliation,
        "/api/get_cashbox": service.get_cashbox,
        "/api/create_cashbox": service.create_cashbox,
        "/api/reorder_cashboxes": service.reorder_cashboxes,
        "/api/create_cashbox_transfer": service.create_cashbox_transfer,
        "/api/mark_cashbox_notifications_seen": service.mark_cashbox_notifications_seen,
        "/api/delete_cashbox": service.delete_cashbox,
        "/api/delete_gateway_attestation_payment_fixture": (
            service.delete_gateway_attestation_payment_fixture
        ),
        "/api/create_cash_transaction": service.create_cash_transaction,
        "/api/list_inventory_items": service.list_inventory_items,
        "/api/search_inventory_items": service.search_inventory_items,
        "/api/get_inventory_item": service.get_inventory_item,
        "/api/list_inventory_movements": service.list_inventory_movements,
        "/api/save_inventory_item": service.save_inventory_item,
        "/api/replenish_inventory_item": service.replenish_inventory_item,
        "/api/write_off_inventory_item": service.write_off_inventory_item,
        "/api/return_inventory_movement": service.return_inventory_movement,
        "/api/create_employee_salary_transaction": service.create_employee_salary_transaction,
        "/api/create_employee_shift_accrual": service.create_employee_shift_accrual,
        "/api/reset_employee_salary_balance": service.reset_employee_salary_balance,
        "/api/cancel_cash_transaction": service.cancel_cash_transaction,
        "/api/cancel_last_cash_transaction": service.cancel_last_cash_transaction,
        "/api/get_gpt_wall": service.get_gpt_wall,
        "/api/get_ai_chat_knowledge": service.get_ai_chat_knowledge,
        "/api/set_card_ai_autofill": service.set_card_ai_autofill,
        "/api/autofill_repair_order": service.autofill_repair_order,
        "/api/agent_status": service.agent_status,
        "/api/agent_tasks": service.agent_tasks,
        "/api/agent_actions": service.agent_actions,
        "/api/agent_scheduled_tasks": service.agent_scheduled_tasks,
        "/api/agent_enqueue_task": service.agent_enqueue_task,
        "/api/save_agent_scheduled_task": service.save_agent_scheduled_task,
        "/api/delete_agent_scheduled_task": service.delete_agent_scheduled_task,
        "/api/pause_agent_scheduled_task": service.pause_agent_scheduled_task,
        "/api/resume_agent_scheduled_task": service.resume_agent_scheduled_task,
        "/api/run_agent_scheduled_task": service.run_agent_scheduled_task,
        "/api/run_full_card_enrichment": service.run_full_card_enrichment,
        "/api/cleanup_card_content": service.cleanup_card_content,
        "/api/bulk_set_deadline_if_below": service.bulk_set_deadline_if_below,
        "/api/bulk_refresh_board_summaries": service.bulk_refresh_board_summaries,
        "/api/cleanup_card": service.cleanup_card,
        "/api/apply_ready_unpaid_followups": service.apply_ready_unpaid_followups,
        "/api/run_manager_operation": service.run_manager_operation,
        "/api/rollback_manager_run": service.rollback_manager_run,
        "/api/update_board_settings": service.update_board_settings,
        "/api/get_card_log": service.get_card_log,
        "/api/search_cards": service.search_cards,
        "/api/list_repair_orders": service.list_repair_orders,
        "/api/get_repair_order": get_repair_order,
        "/api/update_repair_order": service.update_repair_order,
        "/api/correct_repair_order_number": service.correct_repair_order_number,
        "/api/set_repair_order_status": service.set_repair_order_status,
        "/api/preview_repair_order_reopen": service.preview_repair_order_reopen,
        "/api/get_repair_order_cycles": service.get_repair_order_cycles,
        "/api/reopen_repair_order": service.reopen_repair_order,
        "/api/replace_repair_order_works": service.replace_repair_order_works,
        "/api/replace_repair_order_materials": service.replace_repair_order_materials,
        "/api/get_repair_order_text": service.get_repair_order_text,
        "/api/get_repair_order_print_workspace": service.get_repair_order_print_workspace,
        "/api/get_inspection_sheet_form": service.get_inspection_sheet_form,
        "/api/save_inspection_sheet_form": service.save_inspection_sheet_form,
        "/api/autofill_inspection_sheet_form": service.autofill_inspection_sheet_form,
        "/api/get_completion_act_form": service.get_completion_act_form,
        "/api/save_completion_act_form": service.save_completion_act_form,
        "/api/reset_completion_act_form": service.reset_completion_act_form,
        "/api/preview_repair_order_print_documents": service.preview_repair_order_print_documents,
        "/api/export_repair_order_print_pdf": service.export_repair_order_print_pdf,
        "/api/print_repair_order_documents": service.print_repair_order_documents,
        "/api/save_print_template": service.save_print_template,
        "/api/duplicate_print_template": service.duplicate_print_template,
        "/api/delete_print_template": service.delete_print_template,
        "/api/set_default_print_template": service.set_default_print_template,
        "/api/save_print_module_settings": service.save_print_module_settings,
        "/api/update_card": service.update_card,
        "/api/set_card_board_summary": service.set_card_board_summary,
        "/api/mark_card_seen": service.mark_card_seen,
        "/api/update_sticky": service.update_sticky,
        "/api/set_card_deadline": service.set_card_deadline,
        "/api/start_card_timer": service.start_card_timer,
        "/api/stop_card_timer": service.stop_card_timer,
        "/api/set_card_indicator": service.set_card_indicator,
        "/api/move_card": service.move_card,
        "/api/mark_card_ready": service.mark_card_ready,
        "/api/bulk_move_cards": service.bulk_move_cards,
        "/api/move_sticky": service.move_sticky,
        "/api/archive_card": service.archive_card,
        "/api/restore_card": service.restore_card,
        "/api/delete_sticky": service.delete_sticky,
        "/api/list_columns": service.list_columns,
        "/api/list_archived_cards": service.list_archived_cards,
        "/api/list_overdue_cards": service.list_overdue_cards,
        "/api/add_card_attachment": service.add_card_attachment,
        "/api/remove_card_attachment": service.remove_card_attachment,
        "/api/list_card_attachments": service.list_card_attachments,
        "/api/get_card_attachment": service.get_card_attachment,
        "/api/read_card_attachment": service.read_card_attachment,
        "/api/list_shared_files": shared_files_service.list_shared_files,
        "/api/get_shared_file_info": shared_files_service.get_shared_file_info,
        "/api/fetch_shared_file": shared_files_service.fetch_shared_file,
        "/api/upload_shared_file": shared_files_service.upload_shared_file,
        "/api/rename_shared_file": shared_files_service.rename_shared_file,
        "/api/delete_shared_file": shared_files_service.delete_shared_file,
        "/api/copy_shared_file": shared_files_service.copy_shared_file,
        "/api/paste_shared_file": shared_files_service.paste_shared_file,
        "/api/paste_shared_files_from_clipboard": paste_shared_files_from_clipboard,
        "/api/update_shared_file_position": shared_files_service.update_shared_file_position,
    }


def build_operator_routes(operator_service: Any) -> dict[str, RouteHandler]:
    return {
        "/api/login_operator": operator_service.login,
        "/api/logout_operator": operator_service.logout,
        "/api/get_operator_profile": operator_service.get_profile,
        "/api/update_personal_board_preferences": operator_service.update_personal_board_preferences,
        "/api/list_operator_users": operator_service.list_users,
        "/api/save_operator_user": operator_service.save_user,
        "/api/set_operator_user_employee": operator_service.set_user_employee,
        "/api/delete_operator_user": operator_service.delete_user,
        "/api/get_operator_user_report": operator_service.get_user_report,
        "/api/list_operator_activity": operator_service.list_activity,
        "/api/get_operator_activity_details": operator_service.get_activity_details,
        "/api/get_operator_activity_aggregates": operator_service.get_activity_aggregates,
        "/api/export_operator_activity": operator_service.export_activity,
        "/api/open_card": operator_service.open_card,
    }
