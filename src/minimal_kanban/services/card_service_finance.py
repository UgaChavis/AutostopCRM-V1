from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, tzinfo
from decimal import Decimal
from typing import Any

from .. import models as model_helpers
from ..models import (
    Card,
    CashBox,
    CashTransaction,
    business_timezone,
    format_money_minor,
    normalize_actor_name,
    normalize_cash_direction,
    normalize_money_minor,
    normalize_text,
    parse_business_datetime,
    parse_datetime,
    short_entity_id,
)
from ..repair_order import (
    REPAIR_ORDER_STATUS_CLOSED,
    REPAIR_ORDER_STATUS_OPEN,
    RepairOrder,
    RepairOrderPayment,
    RepairOrderRow,
)
from ..storage.cashbox_receipts import CashboxReceiptStoreError, cashbox_receipt_key
from ..storage.json_store import StateWriteConflictError
from .card_service_cash_journal import CardServiceCashJournalMixin
from .card_service_cashbox_cancellation import (
    _CASH_TRANSACTION_KIND_CANCELLATION,
    _CASH_TRANSACTION_KIND_CANCELLED,
)
from .cash_amounts import cash_payment_minor, next_cash_registration_seq
from .errors import ServiceError
from .finance_audit_payment_fixes import (
    TransactionReferences,
    payment_kind_safe_fixes,
    payment_protected_transaction_ids,
)
from .payroll_constants import EMPLOYEE_SHIFT_ACCRUAL_NOTE

EMPLOYEES_SETTING_KEY = "employees"
EMPLOYEE_SHIFT_ACCRUALS_SETTING_KEY = "employee_shift_accruals"
_CASH_EXPENSE_NOTE_MIN_CHARS = 10
_CASHBOX_NOTIFICATION_UNREAD_LIMIT = 500
_CASHBOX_NOTIFICATION_PREFIX_LIMIT = 100
_REGISTRATION_TIME_FLOOR = datetime.min.replace(tzinfo=UTC)
_GATEWAY_ATTESTATION_RUN_RE = re.compile(r"^AST-GWAT-\d{8}T\d{6}Z$")
_MAX_REGULAR_CASHBOXES = 6
_MAX_GATEWAY_ATTESTATION_CASHBOXES = 2


class CardServiceFinanceMixin(CardServiceCashJournalMixin):
    def list_cashboxes(self, payload: dict | None = None) -> dict:
        return self._finance_read_core.list_cashboxes(payload)

    def get_cashbox(self, payload: dict | None = None) -> dict:
        return self._finance_read_core.get_cashbox(payload)

    def get_cash_journal(self, payload: dict | None = None) -> dict:
        return self._finance_read_core.get_cash_journal(payload)

    def get_finance_audit(self, payload: dict | None = None) -> dict:
        return self._finance_read_core.get_finance_audit(payload)

    def mark_cashbox_notifications_seen(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        actor_key = normalize_actor_name(payload.get("actor_name"), default="").casefold()
        if not actor_key:
            self._fail(
                "validation_error",
                "Нужно определить пользователя, который просмотрел кассы.",
                details={"field": "actor_name"},
            )
        requested_transaction_id = normalize_text(payload.get("through_transaction_id"), default="")
        exact_boundary = self._validated_optional_bool(payload, "exact_boundary", default=False)
        initialize_only = self._validated_optional_bool(payload, "initialize_only", default=False)
        try:
            snapshot = self._store.read_cashbox_receipt_state()
            if not snapshot.dates_valid:
                raise CashboxReceiptStoreError("Cash transaction dates are unavailable.")
            cashbox_id = ""
            if "cashbox_id" in payload:
                cashbox_id = self._find_cashbox(snapshot.cashboxes, payload["cashbox_id"]).id
            through_transaction = None
            if requested_transaction_id:
                through_transaction = self._find_cash_transaction(
                    snapshot.transactions, requested_transaction_id, exact_only=exact_boundary
                )
                if through_transaction is None or (
                    cashbox_id and through_transaction.cashbox_id != cashbox_id
                ):
                    self._fail(
                        "not_found",
                        "Движение кассы для отметки прочтения не найдено.",
                        status_code=404,
                        details={"through_transaction_id": requested_transaction_id},
                    )
            elif not exact_boundary:
                candidates = snapshot.transactions
                if cashbox_id:
                    candidates = [item for item in candidates if item.cashbox_id == cashbox_id]
                through_transaction = self._cashbox_notification_latest_transaction(candidates)
            next_receipt = self._cashbox_notification_receipt(through_transaction)
            changed, effective_receipt = self._store.cashbox_receipts.advance(
                actor_key,
                next_receipt,
                legacy_receipt=self._registered_cashbox_receipt(
                    snapshot.transactions, snapshot.legacy_receipts.get(actor_key)
                ),
                cashbox_id=cashbox_id,
                initialize_only=initialize_only,
                resolve_legacy=lambda row: self._registered_cashbox_receipt(
                    snapshot.transactions, row
                ),
                publish_fence=lambda: self._store.fence_cashbox_receipt_state(snapshot),
            )
        except StateWriteConflictError:
            self._fail(
                "state_write_conflict",
                "Движения кассы изменились. Обновите кассы и повторите действие.",
                status_code=409,
            )
        except CashboxReceiptStoreError:
            self._fail(
                "cashbox_notification_unavailable",
                "Не удалось сохранить отметку просмотра касс.",
                status_code=503,
            )
        return {
            "notification": self._cashbox_notification_summary(
                snapshot.transactions, actor_key, effective_receipt
            ),
            "meta": {
                "changed": changed,
                "through_transaction_id": next_receipt["transaction_id"],
            },
        }

    def apply_finance_audit_safe_fixes(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            dry_run = self._validated_optional_bool(payload, "dry_run", default=True)
            requested_issue_ids = payload.get("issue_ids")
            selected_issue_ids: set[str] | None = None
            if requested_issue_ids is not None:
                if not isinstance(requested_issue_ids, list):
                    self._fail(
                        "validation_error",
                        "Поле issue_ids должно быть массивом.",
                        details={"field": "issue_ids"},
                    )
                selected_issue_ids = {
                    normalize_text(item, default="", limit=240)
                    for item in requested_issue_ids
                    if normalize_text(item, default="", limit=240)
                }
            actor_name, source = self._audit_identity(payload, default_source="api")
            bundle = self._read_bundle_for_update("cash_transactions", "cashboxes")
            audit = self._build_finance_audit(bundle)
            expected_issue_ids = payload.get("expected_issue_ids")
            current_issue_ids = [str(issue.get("id") or "") for issue in audit["issues"]]
            if expected_issue_ids is not None:
                if (
                    not isinstance(expected_issue_ids, list)
                    or any(
                        not isinstance(item, str) or not item.strip() for item in expected_issue_ids
                    )
                    or len(set(expected_issue_ids)) != len(expected_issue_ids)
                ):
                    self._fail(
                        "validation_error",
                        "Поле expected_issue_ids должно содержать упорядоченные ID проблем.",
                        details={"field": "expected_issue_ids"},
                    )
                if expected_issue_ids != current_issue_ids:
                    self._fail(
                        "finance_audit_snapshot_conflict",
                        "Финансовая сверка уже изменилась. Обновите её и повторите действие.",
                        status_code=409,
                        details={
                            "expected_count": len(expected_issue_ids),
                            "current_count": len(current_issue_ids),
                        },
                    )
            safe_issues = [
                issue
                for issue in audit["issues"]
                if issue.get("safe_fix_available")
                and (selected_issue_ids is None or str(issue.get("id") or "") in selected_issue_ids)
            ]
            planned_fixes = [issue["safe_fix"] for issue in safe_issues if issue.get("safe_fix")]
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"),
                default="",
                limit=64,
            )
            if attestation_run_id:
                selected_issue = safe_issues[0] if len(safe_issues) == 1 else None
                selected_fix = (
                    selected_issue.get("safe_fix")
                    if isinstance(selected_issue, dict)
                    and isinstance(selected_issue.get("safe_fix"), dict)
                    else {}
                )
                transaction_id = str((selected_issue or {}).get("cash_transaction_id") or "")
                transaction = next(
                    (item for item in bundle["cash_transactions"] if item.id == transaction_id),
                    None,
                )
                cashbox = next(
                    (
                        item
                        for item in bundle["cashboxes"]
                        if transaction is not None and item.id == transaction.cashbox_id
                    ),
                    None,
                )
                employee_name = str(selected_fix.get("employee_name") or "")
                if not (
                    _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                    and isinstance(requested_issue_ids, list)
                    and len(requested_issue_ids) == 1
                    and selected_issue is not None
                    and selected_issue.get("code") == "salary_transaction_missing_employee"
                    and selected_fix.get("kind") == "restore_missing_employee"
                    and employee_name.startswith(f"{attestation_run_id}-")
                    and transaction is not None
                    and cashbox is not None
                    and cashbox.name.startswith(f"{attestation_run_id}-")
                    and transaction.note.startswith(attestation_run_id)
                    and transaction.amount_minor == 100
                    and transaction.transaction_kind == "salary_payout"
                    and str(payload.get("source") or "").strip().casefold()
                    == "mcp_agent_gateway_v2"
                    and actor_name
                ):
                    self._fail(
                        "finance_audit_attestation_scope_invalid",
                        "Безопасная правка не соответствует синтетическому контуру аттестации.",
                        status_code=403,
                    )
            if dry_run:
                return {
                    "issues": audit["issues"],
                    "summary": audit["summary"],
                    "safe_fixes": planned_fixes,
                    "meta": {
                        "dry_run": True,
                        "changed": False,
                        "planned": len(planned_fixes),
                    },
                }

            transactions_by_id = {
                transaction.id: transaction for transaction in bundle["cash_transactions"]
            }
            payment_links, ambiguous_payment_ids = self._finance_payment_reference_index(
                bundle["cards"], TransactionReferences(bundle["cash_transactions"])
            )
            applied: list[dict[str, object]] = []
            changed_cashbox_ids: set[str] = set()
            for fix in planned_fixes:
                if not isinstance(fix, dict):
                    continue
                kind = normalize_text(fix.get("kind"), default="", limit=64)
                if kind == "restore_missing_employee":
                    employee_id = normalize_text(fix.get("employee_id"), default="", limit=64)
                    employee_name = normalize_text(fix.get("employee_name"), default="", limit=80)
                    if not employee_id or not employee_name:
                        continue
                    existing_employees = self._employees_from_settings(bundle["settings"])
                    if any(employee["id"] == employee_id for employee in existing_employees):
                        continue
                    restored_employee = self._normalized_employee_record(
                        {
                            "id": employee_id,
                            "name": employee_name,
                            "is_active": False,
                            "note": "Восстановлен автоматически из зарплатного движения.",
                        }
                    )
                    if restored_employee is None:
                        continue
                    next_employees = [
                        employee
                        for employee in existing_employees
                        if employee["id"] != restored_employee["id"]
                    ]
                    next_employees.append(restored_employee)
                    next_employees.sort(
                        key=lambda item: (
                            not item["is_active"],
                            item["name"].casefold(),
                            item["id"],
                        )
                    )
                    bundle["settings"][EMPLOYEES_SETTING_KEY] = next_employees
                    applied.append(
                        {
                            "kind": kind,
                            "employee_id": employee_id,
                            "employee_name": employee_name,
                            "is_active": False,
                        }
                    )
                    continue
                transaction_id = normalize_text(
                    fix.get("cash_transaction_id"), default="", limit=128
                )
                transaction = transactions_by_id.get(transaction_id)
                if (
                    transaction is None
                    or transaction_id in ambiguous_payment_ids
                    or len(payment_links.get(transaction_id, [])) != 1
                ):
                    continue
                if kind == "set_transaction_kind":
                    value = normalize_text(fix.get("value"), default="", limit=32)
                    if value != "repair_order_payment":
                        continue
                    if transaction.transaction_kind == value:
                        continue
                    before = transaction.transaction_kind
                    transaction.transaction_kind = value
                    changed_cashbox_ids.add(transaction.cashbox_id)
                    applied.append(
                        {
                            "kind": kind,
                            "cash_transaction_id": transaction.id,
                            "before": before,
                            "after": value,
                        }
                    )
                elif kind == "refresh_default_note":
                    value = normalize_text(fix.get("value"), default="", limit=240)
                    if not value or not self._is_default_repair_order_cash_transaction_note(
                        transaction.note
                    ):
                        continue
                    if transaction.note == value:
                        continue
                    before = transaction.note
                    transaction.note = value
                    changed_cashbox_ids.add(transaction.cashbox_id)
                    applied.append(
                        {
                            "kind": kind,
                            "cash_transaction_id": transaction.id,
                            "before": before,
                            "after": value,
                        }
                    )
            if applied:
                for cashbox in bundle["cashboxes"]:
                    if cashbox.id in changed_cashbox_ids:
                        self._refresh_cashbox_updated_at(cashbox, bundle["cash_transactions"])
                self._append_event(
                    bundle["events"],
                    actor_name=actor_name,
                    source=source,
                    action="finance_audit_safe_fix_applied",
                    message=f"{actor_name} применил безопасные правки финансовой сверки",
                    card_id=None,
                    details={"applied": applied, "count": len(applied)},
                )
                self._save_bundle(
                    bundle,
                    columns=bundle["columns"],
                    cards=bundle["cards"],
                    cashboxes=bundle["cashboxes"],
                    cash_transactions=bundle["cash_transactions"],
                    events=bundle["events"],
                    settings=bundle["settings"],
                )
            next_audit = self._build_finance_audit(bundle)
            return {
                "issues": next_audit["issues"],
                "summary": next_audit["summary"],
                "safe_fixes": planned_fixes,
                "applied": applied,
                "meta": {
                    "dry_run": False,
                    "changed": bool(applied),
                    "planned": len(planned_fixes),
                    "applied": len(applied),
                },
            }

    def create_cashbox(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update()
            cashboxes = self._ordered_cashboxes(bundle["cashboxes"])
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            expected_cashbox_ids = payload.get("expected_cashbox_ids")
            if expected_cashbox_ids is not None:
                if not isinstance(expected_cashbox_ids, list) or any(
                    not isinstance(item, str) or not item.strip() for item in expected_cashbox_ids
                ):
                    self._fail(
                        "validation_error",
                        "Поле expected_cashbox_ids должно содержать ID касс.",
                        details={"field": "expected_cashbox_ids"},
                    )
                current_cashbox_ids = [item.id for item in cashboxes]
                if expected_cashbox_ids != current_cashbox_ids:
                    self._fail(
                        "cashbox_snapshot_conflict",
                        "Список касс уже изменился. Обновите его и повторите создание.",
                        status_code=409,
                        details={
                            "expected_count": len(expected_cashbox_ids),
                            "current_count": len(current_cashbox_ids),
                        },
                    )
            requested_name = normalize_text(payload.get("name"), default="", limit=80)
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"),
                default="",
                limit=64,
            )
            attestation_mode = bool(
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and requested_name.startswith(f"{attestation_run_id}-")
                and source == "mcp"
                and actor_name
            )
            existing_attestation_cashboxes = [
                item for item in cashboxes if item.name.startswith(f"{attestation_run_id}-")
            ]
            attestation_capacity_available = bool(
                attestation_mode
                and len(cashboxes) < _MAX_REGULAR_CASHBOXES + _MAX_GATEWAY_ATTESTATION_CASHBOXES
                and len(existing_attestation_cashboxes) < _MAX_GATEWAY_ATTESTATION_CASHBOXES
            )
            if len(cashboxes) >= _MAX_REGULAR_CASHBOXES and not attestation_capacity_available:
                raise ValueError("Нельзя создать больше 6 касс.")
            now_iso = model_helpers.utc_now_iso()
            cashbox = CashBox(
                id=str(uuid.uuid4()),
                name=self._validated_cashbox_name(requested_name, cashboxes),
                order=len(cashboxes),
                created_at=now_iso,
                updated_at=now_iso,
            )
            cashboxes.append(cashbox)
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="cashbox_created",
                message=f"{actor_name} создал кассу",
                card_id=None,
                details={"cashbox_id": cashbox.id, "cashbox_name": cashbox.name},
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=cashboxes,
                cash_transactions=transactions,
                events=events,
            )
            return {"cashbox": self._serialize_cashbox(cashbox, transactions)}

    def reorder_cashboxes(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update("cashboxes")
            cashboxes = self._ordered_cashboxes(bundle["cashboxes"])
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            expected_cashbox_ids = payload.get("expected_cashbox_ids")
            if expected_cashbox_ids is not None:
                if (
                    not isinstance(expected_cashbox_ids, list)
                    or any(
                        not isinstance(item, str) or not item.strip()
                        for item in expected_cashbox_ids
                    )
                    or len(set(expected_cashbox_ids)) != len(expected_cashbox_ids)
                ):
                    self._fail(
                        "validation_error",
                        "Поле expected_cashbox_ids должно содержать упорядоченные ID касс.",
                        details={"field": "expected_cashbox_ids"},
                    )
                current_cashbox_ids = [item.id for item in cashboxes]
                if expected_cashbox_ids != current_cashbox_ids:
                    self._fail(
                        "cashbox_order_conflict",
                        "Порядок касс уже изменился. Обновите список и повторите действие.",
                        status_code=409,
                        details={
                            "expected_count": len(expected_cashbox_ids),
                            "current_count": len(current_cashbox_ids),
                        },
                    )
            cashbox = self._find_cashbox(cashboxes, payload.get("cashbox_id"))
            before_cashbox_id = (
                payload.get("before_cashbox_id")
                or payload.get("before_id")
                or payload.get("target_cashbox_id")
            )
            if before_cashbox_id and str(before_cashbox_id).strip() == cashbox.id:
                return {
                    "cashboxes": self._serialize_cashboxes(cashboxes, transactions),
                    "cashbox": self._serialize_cashbox(cashbox, transactions),
                    "meta": {
                        "changed": False,
                        "total": len(cashboxes),
                    },
                }
            reordered_cashboxes, changed = self._reposition_cashbox(
                cashboxes,
                cashbox,
                before_cashbox_id=before_cashbox_id,
            )
            if changed:
                before_cashbox = None
                if before_cashbox_id:
                    before_cashbox = self._find_cashbox(reordered_cashboxes, before_cashbox_id)
                self._append_event(
                    events,
                    actor_name=actor_name,
                    source=source,
                    action="cashbox_reordered",
                    message=f"{actor_name} изменил порядок касс",
                    card_id=None,
                    details={
                        "cashbox_id": cashbox.id,
                        "cashbox_name": cashbox.name,
                        "before_cashbox_id": before_cashbox.id if before_cashbox else None,
                        "before_cashbox_name": before_cashbox.name if before_cashbox else None,
                    },
                )
                self._save_bundle(
                    bundle,
                    columns=bundle["columns"],
                    cards=bundle["cards"],
                    cashboxes=reordered_cashboxes,
                    cash_transactions=transactions,
                    events=events,
                )
            return {
                "cashboxes": self._serialize_cashboxes(reordered_cashboxes, transactions),
                "cashbox": self._serialize_cashbox(cashbox, transactions),
                "meta": {
                    "changed": changed,
                    "total": len(reordered_cashboxes),
                },
            }

    def _attach_cashbox_view(self, result: dict, bundle: dict, cashbox_id: str) -> None:
        # A projection failure after commit must never turn an acknowledged
        # command into an ambiguous write. Old clients already perform a read.
        try:
            self._finance_read_core.attach_committed_view(result, bundle, cashbox_id)
        except Exception:
            self._logger.warning("cashbox_post_commit_view_unavailable")

    def create_cashbox_transfer(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            include_view = self._validated_optional_bool(
                payload, "include_cashbox_view", default=False
            )
            bundle = self._read_bundle_for_update("cashboxes")
            cashboxes = self._ordered_cashboxes(bundle["cashboxes"])
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            source_cashbox = self._find_cashbox(
                cashboxes, payload.get("from_cashbox_id") or payload.get("cashbox_id")
            )
            target_cashbox = self._find_cashbox(
                cashboxes, payload.get("to_cashbox_id") or payload.get("target_cashbox_id")
            )
            expected_from_updated_at = normalize_text(
                payload.get("expected_from_updated_at"),
                default="",
                limit=80,
            )
            expected_to_updated_at = normalize_text(
                payload.get("expected_to_updated_at"),
                default="",
                limit=80,
            )
            revision_conflicts = [
                cashbox.id
                for cashbox, expected in (
                    (source_cashbox, expected_from_updated_at),
                    (target_cashbox, expected_to_updated_at),
                )
                if expected and expected != cashbox.updated_at
            ]
            if revision_conflicts:
                self._fail(
                    "cashbox_update_conflict",
                    "Одна из касс уже изменилась. Обновите обе кассы и повторите перевод.",
                    status_code=409,
                    details={"cashbox_ids": revision_conflicts},
                )
            if source_cashbox.id == target_cashbox.id:
                self._fail(
                    "validation_error",
                    "Нельзя переместить деньги в ту же кассу.",
                    details={"field": "to_cashbox_id"},
                )
            amount_minor = self._validated_cash_amount_minor(payload)
            base_note = self._validated_cash_transaction_note(payload.get("note"))
            transfer_out_note = f"Перемещение в {target_cashbox.name}"
            transfer_in_note = f"Перемещение из {source_cashbox.name}"
            if base_note:
                transfer_out_note = f"{transfer_out_note}: {base_note}"
                transfer_in_note = f"{transfer_in_note}: {base_note}"
            transfer_created_at = (
                model_helpers.utc_now().astimezone(business_timezone()).isoformat()
            )
            transfer_group_id = str(uuid.uuid4())
            source_transaction = self._append_cash_transaction(
                transactions=transactions,
                settings=bundle["settings"],
                cashbox=source_cashbox,
                direction="expense",
                amount_minor=amount_minor,
                note=transfer_out_note,
                actor_name=actor_name,
                source=source,
                created_at=transfer_created_at,
                transfer_group_id=transfer_group_id,
            )
            target_transaction = self._append_cash_transaction(
                transactions=transactions,
                settings=bundle["settings"],
                cashbox=target_cashbox,
                direction="income",
                amount_minor=amount_minor,
                note=transfer_in_note,
                actor_name=actor_name,
                source=source,
                created_at=transfer_created_at,
                transfer_group_id=transfer_group_id,
            )
            source_transaction.related_transaction_id = target_transaction.id
            target_transaction.related_transaction_id = source_transaction.id
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="cashbox_transfer_created",
                message=f"{actor_name} переместил деньги между кассами",
                card_id=None,
                details={
                    "from_cashbox_id": source_cashbox.id,
                    "from_cashbox_name": source_cashbox.name,
                    "to_cashbox_id": target_cashbox.id,
                    "to_cashbox_name": target_cashbox.name,
                    "amount_minor": amount_minor,
                    "amount_display": format_money_minor(amount_minor),
                    "note": base_note,
                    "source_transaction_id": source_transaction.id,
                    "target_transaction_id": target_transaction.id,
                    "transfer_group_id": transfer_group_id,
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=cashboxes,
                cash_transactions=transactions,
                events=events,
            )
            result = {
                "from_cashbox": self._serialize_cashbox(source_cashbox, transactions),
                "to_cashbox": self._serialize_cashbox(target_cashbox, transactions),
                "source_transaction": self._serialize_cash_transaction(source_transaction),
                "target_transaction": self._serialize_cash_transaction(target_transaction),
            }
        if include_view:
            self._attach_cashbox_view(result, bundle, source_cashbox.id)
        return result

    def delete_cashbox(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update("cashboxes")
            cashboxes = self._ordered_cashboxes(bundle["cashboxes"])
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            cashbox = self._find_cashbox(cashboxes, payload.get("cashbox_id"))
            expected_cashbox_updated_at = self._ensure_cashbox_expected_updated_at(cashbox, payload)
            related_transactions = self._cashbox_transactions(transactions, cashbox.id)
            expected_transaction_ids = payload.get("expected_transaction_ids")
            if expected_transaction_ids is not None:
                if (
                    not isinstance(expected_transaction_ids, list)
                    or any(
                        not isinstance(item, str) or not item.strip()
                        for item in expected_transaction_ids
                    )
                    or len(set(expected_transaction_ids)) != len(expected_transaction_ids)
                ):
                    self._fail(
                        "validation_error",
                        "Поле expected_transaction_ids должно содержать ID движений кассы.",
                        details={"field": "expected_transaction_ids"},
                    )
                current_transaction_ids = [transaction.id for transaction in related_transactions]
                if expected_transaction_ids != current_transaction_ids:
                    self._fail(
                        "cashbox_transaction_snapshot_conflict",
                        "Журнал кассы уже изменился. Обновите данные и повторите действие.",
                        status_code=409,
                        details={"cashbox_id": cashbox.id},
                    )
            statistics = self._cashbox_statistics(cashbox, transactions)
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"), default="", limit=64
            )
            attestation_cleanup = bool(attestation_run_id)
            if attestation_cleanup and statistics["balance_minor"] != 0:
                self._fail(
                    "cashbox_attestation_balance_not_zero",
                    "Синтетическую кассу можно удалить только с нулевым остатком.",
                    status_code=409,
                    details={"cashbox_id": cashbox.id},
                )
            if related_transactions and not attestation_cleanup:
                raise ValueError("Нельзя удалить кассу, пока в ней есть движения.")
            if attestation_cleanup:
                self._ensure_cleanup_transactions_not_payroll(related_transactions)
                for transaction in related_transactions:
                    linked_card, _ = self._find_repair_order_payment_by_cash_transaction(
                        bundle["cards"], transaction.id, transactions
                    )
                    if linked_card is not None:
                        self._fail(
                            "repair_order_payment_cash_link_ambiguous",
                            "Движение связано с оплатой заказ-наряда. Требуется сверка.",
                            status_code=409,
                            details={"transaction_id": transaction.id},
                        )
            payment_links = self._finance_payment_links(bundle["cards"])
            related_ids = {transaction.id for transaction in related_transactions}
            linked_payment_ids = related_ids.intersection(payment_links)
            if attestation_cleanup:
                self._ensure_no_external_cleanup_links(transactions, related_transactions)
            if attestation_cleanup and not (
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and expected_cashbox_updated_at
                and isinstance(expected_transaction_ids, list)
                and cashbox.name.startswith(f"{attestation_run_id}-")
                and not linked_payment_ids
                and all(
                    transaction.amount_minor == 100 and attestation_run_id in transaction.note
                    for transaction in related_transactions
                )
                and str(payload.get("source") or "").strip().casefold() == "mcp_agent_gateway_v2"
                and actor_name
            ):
                self._fail(
                    "cashbox_delete_attestation_scope_invalid",
                    "Удаление кассы не соответствует синтетическому контуру аттестации.",
                    status_code=403,
                )
            remaining_cashboxes = self._ordered_cashboxes(
                [item for item in cashboxes if item.id != cashbox.id]
            )
            self._renumber_cashboxes(remaining_cashboxes)
            remaining_transactions = [
                item for item in transactions if item.cashbox_id != cashbox.id
            ]
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="cashbox_deleted",
                message=f"{actor_name} удалил кассу",
                card_id=None,
                details={
                    "cashbox_id": cashbox.id,
                    "cashbox_name": cashbox.name,
                    "transactions_total": len(related_transactions),
                    "balance_minor": statistics["balance_minor"],
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=remaining_cashboxes,
                cash_transactions=remaining_transactions,
                events=events,
            )
            return {
                "cashbox": self._serialize_cashbox(cashbox, transactions),
                "meta": {
                    "deleted": True,
                    "removed_transactions": len(related_transactions),
                    "attestation_cleanup": attestation_cleanup,
                },
            }

    def delete_gateway_attestation_payment_fixture(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update("cashboxes", card_id=payload.get("card_id"))
            cards = bundle["cards"]
            cashboxes = bundle["cashboxes"]
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            card = self._find_card(cards, payload.get("card_id"))
            expected_updated_at = normalize_text(
                payload.get("expected_updated_at"), default="", limit=80
            )
            if not expected_updated_at or card.updated_at != expected_updated_at:
                self._fail(
                    "card_update_conflict",
                    "Карточка уже изменилась. Обновите данные и повторите действие.",
                    status_code=409,
                    details={"card_id": card.id},
                )
            payment_id = normalize_text(payload.get("payment_id"), default="", limit=128)
            payment = next(
                (item for item in card.repair_order.payments if item.id == payment_id),
                None,
            )
            if payment is None:
                self._fail(
                    "not_found",
                    "Синтетическая оплата не найдена.",
                    status_code=404,
                    details={"card_id": card.id, "payment_id": payment_id},
                )
            if len(card.repair_order.payments) != 1:
                self._fail(
                    "repair_order_payment_cash_link_ambiguous",
                    "В заказ-наряде есть другие оплаты. Требуется сверка.",
                    status_code=409,
                    details={"card_id": card.id},
                )
            accruals = bundle["settings"].get("employee_repair_order_accruals", [])
            card_ids = {card.id.upper(), short_entity_id(card.id, prefix="C").upper()}
            if not isinstance(accruals, list) or any(
                not isinstance(item, dict)
                or len(normalize_text(item.get("card_id"), default="")) > 128
                or normalize_text(item.get("card_id"), default="").upper() in card_ids
                for item in accruals
            ):
                self._fail(
                    "repair_order_payroll_link_conflict",
                    "Заказ-наряд может быть связан с начислением. Требуется сверка.",
                    status_code=409,
                    details={"card_id": card.id},
                )
            cashbox = self._find_cashbox(cashboxes, payment.cashbox_id)
            expected_cashbox_updated_at = normalize_text(
                payload.get("expected_cashbox_updated_at"),
                default="",
                limit=80,
            )
            if not expected_cashbox_updated_at or cashbox.updated_at != expected_cashbox_updated_at:
                self._fail(
                    "cashbox_update_conflict",
                    "Касса уже изменилась. Обновите данные и повторите действие.",
                    status_code=409,
                    details={"cashbox_id": cashbox.id},
                )
            expected_transaction_ids = payload.get("expected_transaction_ids")
            if (
                not isinstance(expected_transaction_ids, list)
                or not expected_transaction_ids
                or any(
                    not isinstance(item, str) or not item.strip()
                    for item in expected_transaction_ids
                )
                or len(set(expected_transaction_ids)) != len(expected_transaction_ids)
            ):
                self._fail(
                    "validation_error",
                    "Нужен точный снимок синтетических движений.",
                    details={"field": "expected_transaction_ids"},
                )
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"), default="", limit=64
            )
            scoped_transactions = [
                item
                for item in transactions
                if item.cashbox_id == cashbox.id and attestation_run_id in item.note
            ]
            scoped_ids = {item.id for item in scoped_transactions}
            if scoped_ids != set(expected_transaction_ids):
                self._fail(
                    "cashbox_transaction_snapshot_conflict",
                    "Синтетический журнал уже изменился. Перечитайте кассу.",
                    status_code=409,
                    details={"cashbox_id": cashbox.id},
                )
            self._ensure_cleanup_transactions_not_payroll(scoped_transactions)
            self._ensure_no_external_cleanup_links(transactions, scoped_transactions)
            payment_links = self._finance_payment_links(cards)
            linked_scoped = {
                transaction_id: link
                for transaction_id, link in payment_links.items()
                if transaction_id in scoped_ids
            }
            before_balance = int(self._cashbox_statistics(cashbox, transactions)["balance_minor"])
            removed_effect_minor = sum(
                item.amount_minor if item.direction == "income" else -item.amount_minor
                for item in scoped_transactions
            )
            remaining_transactions = [item for item in transactions if item.id not in scoped_ids]
            after_balance = int(
                self._cashbox_statistics(cashbox, remaining_transactions)["balance_minor"]
            )
            current_transaction = self._find_cash_transaction(
                transactions, payment.cash_transaction_id
            )
            for transaction in scoped_transactions:
                linked_card, linked_payment = self._find_repair_order_payment_by_cash_transaction(
                    cards, transaction.id, transactions
                )
                if linked_card is not None and (
                    linked_card is not card or linked_payment is not payment
                ):
                    self._fail(
                        "repair_order_payment_cash_link_ambiguous",
                        "Движение связано с другой оплатой заказ-наряда. Требуется сверка.",
                        status_code=409,
                        details={"transaction_id": transaction.id},
                    )
            if not (
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and card.title.startswith(attestation_run_id)
                and payment.note
                in {
                    f"{attestation_run_id} synthetic payment",
                    f"{attestation_run_id} synthetic repair order payment",
                }
                and self._attestation_payment_order_is_scoped(card.repair_order, attestation_run_id)
                and current_transaction is not None
                and current_transaction.id in scoped_ids
                and current_transaction.transaction_kind == "repair_order_payment"
                and current_transaction.direction == "income"
                and current_transaction.cashbox_id == payment.cashbox_id == cashbox.id
                and current_transaction.note == payment.note
                and not current_transaction.related_transaction_id
                and not current_transaction.transfer_group_id
                and all(
                    item.amount_minor == 100
                    and attestation_run_id in item.note
                    and (
                        not item.related_transaction_id or item.related_transaction_id in scoped_ids
                    )
                    for item in scoped_transactions
                )
                and set(linked_scoped) == {current_transaction.id}
                and linked_scoped[current_transaction.id][0].id == card.id
                and linked_scoped[current_transaction.id][1].id == payment.id
                and removed_effect_minor == 100
                and before_balance - after_balance == removed_effect_minor
                and str(payload.get("source") or "").strip().casefold() == "mcp_agent_gateway_v2"
                and actor_name
            ):
                self._fail(
                    "gateway_attestation_payment_cleanup_scope_invalid",
                    "Очистка оплаты не соответствует синтетическому контуру.",
                    status_code=403,
                )
            card.repair_order = RepairOrder()
            self._touch_card(card, actor_name)
            self._refresh_cashbox_updated_at(cashbox, remaining_transactions)
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="gateway_attestation_payment_fixture_deleted",
                message=f"{actor_name} удалил синтетический финансовый контур",
                card_id=card.id,
                details={
                    "attestation_run_id": attestation_run_id,
                    "payment_id": payment.id,
                    "cashbox_id": cashbox.id,
                    "removed_transaction_ids": sorted(scoped_ids),
                    "removed_effect_minor": removed_effect_minor,
                    "balance_minor_before": before_balance,
                    "balance_minor_after": after_balance,
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=cards,
                cashboxes=cashboxes,
                cash_transactions=remaining_transactions,
                events=events,
            )
            return {
                "card": self._serialize_card(
                    card,
                    events,
                    column_labels=self._column_labels(bundle["columns"]),
                    include_removed_attachments=True,
                    operator_payload=payload,
                ),
                "cashbox": self._serialize_cashbox(cashbox, remaining_transactions),
                "meta": {
                    "deleted": True,
                    "payment_id": payment.id,
                    "cashbox_id": cashbox.id,
                    "removed_transaction_ids": sorted(scoped_ids),
                    "removed_effect_minor": removed_effect_minor,
                    "balance_minor_before": before_balance,
                    "balance_minor_after": after_balance,
                },
            }

    def _ensure_cleanup_transactions_not_payroll(self, transactions: list[CashTransaction]) -> None:
        for transaction in transactions:
            if (
                transaction.employee_id
                or transaction.employee_name
                or transaction.transaction_kind.casefold()
                in {
                    "salary_payout",
                    "payout",
                    "salary",
                    "salary_payment",
                    "salary_advance",
                    "advance",
                    "avans",
                }
            ):
                self._fail(
                    "cashbox_cleanup_payroll_conflict",
                    "Движение может относиться к зарплате. Требуется сверка.",
                    status_code=409,
                    details={"transaction_id": transaction.id},
                )

    def _ensure_no_external_cleanup_links(
        self, transactions: list[CashTransaction], removed: list[CashTransaction]
    ) -> None:
        removed_ids = {item.id for item in removed}
        candidate_ids = {
            key
            for item in removed
            for key in (item.id.upper(), short_entity_id(item.id, prefix="CT").upper())
        }
        groups = {item.transfer_group_id for item in removed if item.transfer_group_id}
        for item in removed:
            peer = self._find_cash_transaction(transactions, item.related_transaction_id)
            if peer is not None and peer.id not in removed_ids:
                self._fail(
                    "cashbox_external_transaction_link",
                    "Движение связано с операцией вне очищаемого набора. Требуется сверка.",
                    status_code=409,
                    details={"transaction_id": item.id},
                )
        for item in transactions:
            if item.id in removed_ids:
                continue
            peer = (
                self._find_cash_transaction(transactions, item.related_transaction_id)
                if item.related_transaction_id.upper() in candidate_ids
                else None
            )
            if item.transfer_group_id in groups or (peer is not None and peer.id in removed_ids):
                self._fail(
                    "cashbox_external_transaction_link",
                    "Движение связано с операцией вне очищаемого набора. Требуется сверка.",
                    status_code=409,
                    details={"transaction_id": item.id},
                )

    def _attestation_payment_order_is_scoped(self, order: RepairOrder, run_id: str) -> bool:
        try:
            if len(order.payments) != 1 or cash_payment_minor(order.payments[0].amount) != 100:
                return False
        except ServiceError:
            return False
        if len(order.works) > 1:
            return False
        if order.works:
            work = order.works[0]
            expected_work = RepairOrderRow.from_dict(
                {
                    "id": work.id,
                    "name": f"{run_id} synthetic work",
                    "quantity": "1",
                    "price": "1",
                }
            )
            if work.to_dict() != expected_work.to_dict():
                return False
        actual = order.to_storage_dict()
        expected = RepairOrder().to_storage_dict()
        for key in ("number", "date", "opened_at", "prepayment", "payments", "works"):
            actual.pop(key)
            expected.pop(key)
        return actual == expected

    def create_cash_transaction(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            include_view = self._validated_optional_bool(
                payload, "include_cashbox_view", default=False
            )
            bundle = self._read_bundle_for_update("cashboxes")
            cashboxes = bundle["cashboxes"]
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="api")
            cashbox = self._find_cashbox(cashboxes, payload.get("cashbox_id"))
            expected_updated_at = normalize_text(
                payload.get("expected_updated_at"),
                default="",
                limit=80,
            )
            if expected_updated_at and expected_updated_at != cashbox.updated_at:
                self._fail(
                    "cashbox_update_conflict",
                    "Касса уже изменилась. Обновите её и повторите операцию.",
                    status_code=409,
                    details={
                        "cashbox_id": cashbox.id,
                        "expected_updated_at": expected_updated_at,
                        "current_updated_at": cashbox.updated_at,
                    },
                )
            note = self._validated_cash_transaction_note(payload.get("note"))
            direction = normalize_cash_direction(payload.get("direction"), default="income")
            transaction_kind = normalize_text(payload.get("transaction_kind"), default="", limit=32)
            if direction == "expense" and len(note) < _CASH_EXPENSE_NOTE_MIN_CHARS:
                self._fail(
                    "validation_error",
                    "Для списания нужно указать комментарий не короче 10 символов.",
                    details={"field": "note", "min_length": _CASH_EXPENSE_NOTE_MIN_CHARS},
                )
            if (
                self._is_default_repair_order_cash_transaction_note(note)
                and transaction_kind != "repair_order_payment"
            ):
                self._fail(
                    "manual_repair_order_cash_note_blocked",
                    "Поступления вида «Заказ-наряд №...» нужно создавать через оплату заказ-наряда.",
                    details={"field": "note"},
                )
            transaction = self._append_cash_transaction(
                transactions=transactions,
                settings=bundle["settings"],
                cashbox=cashbox,
                direction=direction,
                amount_minor=self._validated_cash_amount_minor(payload),
                note=note,
                actor_name=actor_name,
                source=source,
                employee_id=normalize_text(payload.get("employee_id"), default="", limit=64),
                employee_name=normalize_text(payload.get("employee_name"), default="", limit=80),
                transaction_kind=transaction_kind,
            )
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="cash_transaction_created",
                message=f"{actor_name} добавил движение по кассе",
                card_id=None,
                details={
                    "cash_transaction_id": transaction.id,
                    "cashbox_id": cashbox.id,
                    "cashbox_name": cashbox.name,
                    "direction": transaction.direction,
                    "amount_minor": transaction.amount_minor,
                    "amount_display": format_money_minor(transaction.amount_minor),
                    "note": transaction.note,
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=cashboxes,
                cash_transactions=transactions,
                events=events,
            )
            result = {
                "cashbox": self._serialize_cashbox(cashbox, transactions),
                "transaction": self._serialize_cash_transaction(transaction),
            }
        if include_view:
            self._attach_cashbox_view(result, bundle, cashbox.id)
        return result

    def create_employee_salary_transaction(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update("cashboxes")
            cashboxes = bundle["cashboxes"]
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="ui")
            settings = bundle["settings"]
            employees = self._employees_from_settings(settings)
            employee_id, employee = self._required_employee(employees, payload.get("employee_id"))
            self._ensure_employee_expected_updated_at(employee, payload)
            kind = self._normalize_salary_transaction_kind(
                payload.get("transaction_kind") or payload.get("kind")
            )
            amount_minor = self._validated_cash_amount_minor(payload)
            requested_cashbox_id = normalize_text(
                payload.get("cashbox_id") or payload.get("cashboxId"),
                default="",
            )
            cashbox = (
                self._find_cashbox(cashboxes, requested_cashbox_id)
                if requested_cashbox_id
                else self._salary_cashbox(cashboxes)
            )
            if cashbox is None:
                self._fail(
                    "validation_error",
                    "Для выплат зарплаты нужно выбрать кассу.",
                    details={"field": "cashbox_id"},
                )
            self._ensure_cashbox_expected_updated_at(cashbox, payload)
            note_prefix = "Выплата зарплаты" if kind == "salary_payout" else "Аванс"
            note = self._validated_cash_transaction_note(
                payload.get("note") or f"{note_prefix}: {employee['name']}",
            )
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"),
                default="",
                limit=64,
            )
            if attestation_run_id and not (
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and str(employee.get("name") or "").startswith(f"{attestation_run_id}-")
                and cashbox.name.startswith(f"{attestation_run_id}-")
                and note.startswith(attestation_run_id)
                and amount_minor == 100
                and str(payload.get("source") or "").strip().casefold() == "mcp_agent_gateway_v2"
                and actor_name
            ):
                self._fail(
                    "salary_attestation_scope_invalid",
                    "Синтетическая выплата не соответствует контуру аттестации.",
                    status_code=403,
                )
            transaction = self._append_cash_transaction(
                transactions=transactions,
                settings=settings,
                cashbox=cashbox,
                direction="expense",
                amount_minor=amount_minor,
                note=note,
                actor_name=actor_name,
                source=source,
                employee_id=employee["id"],
                employee_name=employee["name"],
                transaction_kind=kind,
            )
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="employee_salary_transaction_created",
                message=f"{actor_name} провёл {'выплату зарплаты' if kind == 'salary_payout' else 'аванс'} сотруднику",
                card_id=None,
                details={
                    "employee_id": employee["id"],
                    "employee_name": employee["name"],
                    "transaction_kind": kind,
                    "cashbox_id": cashbox.id,
                    "cashbox_name": cashbox.name,
                    "amount_minor": transaction.amount_minor,
                    "amount_display": format_money_minor(transaction.amount_minor),
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=cashboxes,
                cash_transactions=transactions,
                events=events,
            )
            return {
                "cashbox": self._serialize_cashbox(cashbox, transactions),
                "transaction": self._serialize_cash_transaction(transaction),
                "employee": employee,
            }

    def create_employee_shift_accrual(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update()
            settings = dict(bundle["settings"])
            events = bundle["events"]
            actor_name, source = self._audit_identity(payload, default_source="ui")
            employees = self._employees_from_settings(settings)
            employee_id, employee = self._required_employee(employees, payload.get("employee_id"))
            self._ensure_employee_expected_updated_at(employee, payload)
            if not employee.get("is_active", True):
                self._fail(
                    "validation_error",
                    "Начисление можно добавить только активному сотруднику.",
                    details={"employee_id": employee_id},
                )
            amount_minor = self._validated_cash_amount_minor(payload)
            amount = Decimal(amount_minor) / Decimal("100")
            note = self._validated_cash_transaction_note(
                payload.get("note") or EMPLOYEE_SHIFT_ACCRUAL_NOTE
            )
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"),
                default="",
                limit=64,
            )
            if attestation_run_id and not (
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and str(employee.get("name") or "").startswith(f"{attestation_run_id}-")
                and note.startswith(attestation_run_id)
                and amount_minor == 100
                and str(payload.get("source") or "").strip().casefold() == "mcp_agent_gateway_v2"
                and actor_name
            ):
                self._fail(
                    "shift_accrual_attestation_scope_invalid",
                    "Синтетическое начисление не соответствует контуру аттестации.",
                    status_code=403,
                )
            created_at = (
                parse_business_datetime(payload.get("created_at")) or model_helpers.utc_now()
            )
            accrual = {
                "id": str(uuid.uuid4()),
                "employee_id": employee["id"],
                "employee_name": employee["name"],
                "amount": self._format_payroll_decimal(amount),
                "amount_minor": amount_minor,
                "note": note,
                "created_at": created_at.isoformat(),
                "updated_at": model_helpers.utc_now_iso(),
                "actor_name": actor_name,
                "source": source,
            }
            employees_by_id = {item["id"]: item for item in employees}
            shift_accruals = self._employee_shift_accruals_from_settings(
                settings, employees_by_id=employees_by_id
            )
            shift_accruals.append(accrual)
            shift_accruals.sort(
                key=lambda item: (
                    self._repair_order_sortable_datetime(item.get("created_at")),
                    item.get("id") or "",
                )
            )
            settings[EMPLOYEE_SHIFT_ACCRUALS_SETTING_KEY] = [
                self._employee_shift_accrual_storage_payload(item) for item in shift_accruals
            ]
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="employee_shift_accrual_created",
                message=f"{actor_name} добавил начисление за смены сотруднику",
                card_id=None,
                details={
                    "employee_id": employee["id"],
                    "employee_name": employee["name"],
                    "accrual_id": accrual["id"],
                    "amount_minor": amount_minor,
                    "amount_display": format_money_minor(amount_minor),
                    "note": note,
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                cashboxes=bundle["cashboxes"],
                cash_transactions=bundle["cash_transactions"],
                events=events,
                settings=settings,
            )
            return {
                "accrual": self._serialize_employee_shift_accrual(accrual),
                "employee": employee,
            }

    def cancel_last_cash_transaction(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            bundle = self._read_bundle_for_update("cards", "cashboxes", "cash_transactions")
            cards = bundle["cards"]
            cashboxes = bundle["cashboxes"]
            transactions = bundle["cash_transactions"]
            events = bundle["events"]
            settings = bundle["settings"]
            actor_name, source = self._audit_identity(payload, default_source="ui")
            cashbox = self._find_cashbox(cashboxes, payload.get("cashbox_id"))
            self._ensure_cashbox_expected_updated_at(cashbox, payload)
            related_transactions = self._cashbox_transactions(transactions, cashbox.id)
            if not related_transactions:
                self._fail(
                    "validation_error",
                    "В кассе нет движений для отмены.",
                    details={"field": "cashbox_id"},
                )
            latest_transaction = related_transactions[0]
            requested_transaction_id = normalize_text(payload.get("transaction_id"), default="")
            requested_transaction = (
                self._find_cash_transaction(transactions, requested_transaction_id)
                if requested_transaction_id
                else latest_transaction
            )
            if requested_transaction is None:
                self._fail(
                    "not_found",
                    "Кассовое движение не найдено.",
                    status_code=404,
                    details={
                        "cashbox_id": cashbox.id,
                        "transaction_id": requested_transaction_id,
                    },
                )
            if requested_transaction.id != latest_transaction.id:
                self._fail(
                    "validation_error",
                    "Можно отменить только последнее движение по выбранной кассе.",
                    details={
                        "field": "transaction_id",
                        "cashbox_id": cashbox.id,
                        "latest_transaction_id": latest_transaction.id,
                    },
                )
            attestation_run_id = normalize_text(
                payload.get("attestation_run_id"),
                default="",
                limit=64,
            )
            if attestation_run_id and not (
                _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
                and cashbox.name.startswith(f"{attestation_run_id}-")
                and requested_transaction.note.startswith(attestation_run_id)
                and requested_transaction.amount_minor == 100
                and not requested_transaction.transaction_kind
                and requested_transaction.source in {"api", "mcp"}
                and requested_transaction.actor_name == actor_name
                and str(payload.get("source") or "").strip().casefold() == "mcp_agent_gateway_v2"
                and actor_name
            ):
                self._fail(
                    "cancel_last_cash_transaction_attestation_scope_invalid",
                    "Синтетическая отмена последнего движения не соответствует контуру аттестации.",
                    status_code=403,
                )
            self._ensure_cash_transaction_cancellable(latest_transaction, transactions)
            if self._is_cashbox_transfer_transaction(latest_transaction):
                return self._cancel_cashbox_transfer_pair(
                    bundle=bundle,
                    cashbox=cashbox,
                    latest_transaction=latest_transaction,
                    actor_name=actor_name,
                    source=source,
                )

            linked_card, linked_payment = self._find_repair_order_payment_by_cash_transaction(
                cards, latest_transaction.id, transactions
            )
            if linked_card is not None and linked_payment is not None:
                self._ensure_repair_order_payment_cash_link(
                    cards,
                    transactions,
                    linked_payment,
                    latest_transaction,
                    owner=(linked_card.id, linked_payment.id),
                    exact_amount=True,
                )
            response_meta: dict[str, object] = {
                "cancelled": True,
                "transaction_id": latest_transaction.id,
                "cashbox_id": cashbox.id,
                "repair_order_card_id": linked_card.id if linked_card is not None else None,
            }
            linked = linked_card is not None and linked_payment is not None
            correlation_id = f"repair-order-update:{uuid.uuid4()}" if linked else ""
            details = {
                "cash_transaction_id": latest_transaction.id,
                "cashbox_id": latest_transaction.cashbox_id,
                "amount_minor": latest_transaction.amount_minor,
                "amount_display": format_money_minor(latest_transaction.amount_minor),
            }
            if linked:
                details.update(
                    repair_order_number=linked_card.repair_order.number
                    or self._next_repair_order_number(cards, exclude_card_id=linked_card.id),
                    correlation_id=correlation_id,
                )
            else:
                details.update(
                    cashbox_name=cashbox.name,
                    direction=latest_transaction.direction,
                    note=latest_transaction.note,
                )
            transactions[:] = [item for item in transactions if item.id != latest_transaction.id]
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="cash_transaction_deleted",
                message=(
                    f"{actor_name} удалил движение по кассе"
                    if linked
                    else f"{actor_name} отменил последнее движение по кассе"
                ),
                card_id=linked_card.id if linked else None,
                details=details,
            )
            if linked:
                changed = self._cancel_repair_order_cash_payment(
                    linked_card,
                    cards,
                    latest_transaction,
                    linked_payment,
                    events,
                    actor_name,
                    source,
                    settings=settings,
                    digest_correlation_id=correlation_id,
                )
                if not changed:
                    self._fail(
                        "validation_error",
                        "Не удалось отменить последнее движение по кассе.",
                        details={"transaction_id": latest_transaction.id, "cashbox_id": cashbox.id},
                    )
                self._touch_card(linked_card, actor_name)
                self._refresh_card_ai_fingerprint_if_agent_changed(linked_card, actor_name, source)

            self._refresh_cashbox_updated_at(cashbox, transactions)
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=cards,
                cashboxes=cashboxes,
                cash_transactions=transactions,
                events=events,
            )
            return {
                "cashbox": self._serialize_cashbox(cashbox, transactions),
                "cancelled_transaction": self._serialize_cash_transaction(latest_transaction),
                "meta": response_meta,
            }

    def _cancel_cashbox_transfer_pair(
        self,
        *,
        bundle: dict[str, Any],
        cashbox: CashBox,
        latest_transaction: CashTransaction,
        actor_name: str,
        source: str,
    ) -> dict:
        transactions = bundle["cash_transactions"]
        cashboxes = bundle["cashboxes"]
        events = bundle["events"]
        related_transaction = self._find_cash_transaction(
            transactions, latest_transaction.related_transaction_id
        )
        if (
            related_transaction is None
            or not latest_transaction.transfer_group_id
            or latest_transaction.transfer_group_id != related_transaction.transfer_group_id
        ):
            self._fail(
                "cashbox_transfer_pair_required",
                "Перемещение можно отменить только целиком. Для legacy-перемещения без связки нужна ручная сверка.",
                status_code=409,
                details={
                    "transaction_id": latest_transaction.id,
                    "cashbox_id": cashbox.id,
                    "related_transaction_id": latest_transaction.related_transaction_id,
                },
            )
        related_cashbox = self._find_cashbox(cashboxes, related_transaction.cashbox_id)
        related_rows = self._cashbox_transactions(transactions, related_cashbox.id)
        if not related_rows or related_rows[0].id != related_transaction.id:
            self._fail(
                "cashbox_transfer_pair_not_latest",
                "Нельзя отменить перемещение: связанное движение уже не последнее в своей кассе.",
                status_code=409,
                details={
                    "transaction_id": latest_transaction.id,
                    "related_transaction_id": related_transaction.id,
                    "related_cashbox_id": related_cashbox.id,
                },
            )
        self._ensure_transfer_has_no_payment_links(
            bundle["cards"], transactions, latest_transaction, related_transaction
        )
        removed_ids = {latest_transaction.id, related_transaction.id}
        transactions[:] = [item for item in transactions if item.id not in removed_ids]
        self._append_event(
            events,
            actor_name=actor_name,
            source=source,
            action="cashbox_transfer_cancelled",
            message=f"{actor_name} отменил перемещение между кассами",
            card_id=None,
            details={
                "cashbox_id": cashbox.id,
                "transfer_group_id": latest_transaction.transfer_group_id,
                "source_transaction_id": latest_transaction.id
                if latest_transaction.direction == "expense"
                else related_transaction.id,
                "target_transaction_id": latest_transaction.id
                if latest_transaction.direction == "income"
                else related_transaction.id,
                "amount_minor": latest_transaction.amount_minor,
                "amount_display": format_money_minor(latest_transaction.amount_minor),
            },
        )
        self._refresh_cashbox_updated_at(cashbox, transactions)
        self._refresh_cashbox_updated_at(related_cashbox, transactions)
        self._save_bundle(
            bundle,
            columns=bundle["columns"],
            cards=bundle["cards"],
            cashboxes=cashboxes,
            cash_transactions=transactions,
            events=events,
        )
        return {
            "cashbox": self._serialize_cashbox(cashbox, transactions),
            "related_cashbox": self._serialize_cashbox(related_cashbox, transactions),
            "cancelled_transaction": self._serialize_cash_transaction(latest_transaction),
            "related_cancelled_transaction": self._serialize_cash_transaction(related_transaction),
            "meta": {
                "cancelled": True,
                "cancelled_pair": True,
                "transaction_id": latest_transaction.id,
                "related_transaction_id": related_transaction.id,
                "transfer_group_id": latest_transaction.transfer_group_id,
                "cashbox_id": cashbox.id,
            },
        }

    def _append_cash_transaction(
        self,
        *,
        transactions: list[CashTransaction],
        settings: dict[str, Any],
        cashbox: CashBox,
        direction: str,
        amount_minor: int,
        note: str,
        actor_name: str,
        source: str,
        created_at: str | None = None,
        employee_id: str = "",
        employee_name: str = "",
        transaction_kind: str = "",
        transfer_group_id: str = "",
        related_transaction_id: str = "",
    ) -> CashTransaction:
        parsed_created_at = parse_datetime(created_at) if created_at else None
        transaction = CashTransaction(
            id=str(uuid.uuid4()),
            registration_seq=next_cash_registration_seq(settings, transactions),
            cashbox_id=cashbox.id,
            direction=direction,
            amount_minor=amount_minor,
            note=note,
            created_at=(parsed_created_at or model_helpers.utc_now()).isoformat(),
            actor_name=actor_name,
            source=source,
            employee_id=normalize_text(employee_id, default="", limit=64),
            employee_name=normalize_text(employee_name, default="", limit=80),
            transaction_kind=normalize_text(transaction_kind, default="", limit=32),
            transfer_group_id=normalize_text(transfer_group_id, default="", limit=128),
            related_transaction_id=normalize_text(related_transaction_id, default="", limit=128),
        )
        transactions.append(transaction)
        transactions.sort(
            key=lambda item: (
                self._cash_transaction_sortable_datetime(item.created_at),
                item.id,
            )
        )
        self._refresh_cashbox_updated_at(cashbox, transactions)
        return transaction

    def _serialize_cash_transaction(
        self,
        transaction: CashTransaction,
        *,
        repair_order_context: dict[str, object] | None = None,
    ) -> dict[str, object]:
        serialized = transaction.to_dict()
        serialized.update(self._cash_transaction_business_time_payload(transaction))
        source_label = (
            "заказ-наряд"
            if repair_order_context
            else self._cash_transaction_source_label(transaction)
        )
        serialized["source_label"] = source_label
        serialized["link_status"] = self._cash_transaction_link_status(
            transaction,
            repair_order_context=repair_order_context,
        )
        serialized.setdefault("repair_order_number", "")
        serialized.setdefault("repair_order_card_id", "")
        serialized.setdefault("repair_order_payment_id", "")
        serialized.setdefault("repair_order_vehicle", "")
        serialized["direction_label"] = (
            "Поступление" if transaction.direction == "income" else "Списание"
        )
        if repair_order_context:
            serialized.update(repair_order_context)
            if self._is_default_repair_order_cash_transaction_note(transaction.note):
                serialized["stored_note"] = transaction.note
                serialized["note"] = self._repair_order_cash_transaction_note(
                    repair_order_context.get("repair_order_number")
                )
        return serialized

    def _serialize_cash_transaction_compact(
        self,
        transaction: CashTransaction,
        *,
        repair_order_context: dict[str, object] | None = None,
    ) -> dict[str, object]:
        serialized = self._serialize_cash_transaction(
            transaction,
            repair_order_context=repair_order_context,
        )
        compact_keys = (
            "id",
            "cashbox_id",
            "direction",
            "amount_minor",
            "amount_display",
            "note",
            "created_at",
            "actor_name",
            "source",
            "transaction_kind",
            "transfer_group_id",
            "related_transaction_id",
            "business_datetime_display",
            "source_label",
            "link_status",
            "stored_note",
            "repair_order_number",
            "repair_order_card_id",
            "repair_order_payment_id",
            "repair_order_vehicle",
        )
        return {
            key: value for key in compact_keys if (value := serialized.get(key)) not in ("", None)
        }

    def _cash_transaction_business_datetime(
        self, value: str | None, *, zone: tzinfo | None = None
    ) -> datetime | None:
        parsed = parse_datetime(value)
        if parsed is None:
            return None
        return parsed.astimezone(business_timezone() if zone is None else zone)

    def _cash_transaction_business_time_payload(
        self, transaction: CashTransaction
    ) -> dict[str, str]:
        business_datetime = self._cash_transaction_business_datetime(transaction.created_at)
        parsed = parse_datetime(transaction.created_at)
        utc_datetime = parsed.astimezone(UTC) if parsed is not None else None
        if business_datetime is None:
            return {
                "business_datetime": "",
                "business_date": "",
                "business_time": "",
                "business_datetime_display": "",
                "created_at_utc": utc_datetime.isoformat() if utc_datetime is not None else "",
                "created_at_original": transaction.created_at,
            }
        return {
            "business_datetime": business_datetime.isoformat(),
            "business_date": business_datetime.date().isoformat(),
            "business_time": business_datetime.strftime("%H:%M:%S"),
            "business_datetime_display": business_datetime.strftime("%d.%m.%Y %H:%M"),
            "created_at_utc": utc_datetime.isoformat() if utc_datetime is not None else "",
            "created_at_original": transaction.created_at,
        }

    def _cash_transaction_link_status(
        self,
        transaction: CashTransaction,
        *,
        repair_order_context: dict[str, object] | None = None,
    ) -> str:
        kind = normalize_text(transaction.transaction_kind, default="", limit=32).casefold()
        if kind == _CASH_TRANSACTION_KIND_CANCELLATION:
            return "cancellation"
        if kind == _CASH_TRANSACTION_KIND_CANCELLED:
            return "cancelled"
        if repair_order_context:
            return "linked" if kind == "repair_order_payment" else "linked_legacy"
        if kind == "repair_order_payment":
            return "payment_without_order"
        if self._is_default_repair_order_cash_transaction_note(transaction.note):
            return "legacy_without_payment"
        if transaction.transfer_group_id or transaction.related_transaction_id:
            return "linked_transfer"
        return "manual"

    def _finance_payment_reference_index(
        self, cards: list[Card], references: TransactionReferences
    ) -> tuple[dict[str, list[tuple[Card, RepairOrderPayment]]], set[str]]:
        links: dict[str, list[tuple[Card, RepairOrderPayment]]] = {}
        ambiguous_ids: set[str] = set()
        for card in cards:
            for payment in card.repair_order.payments:
                matches = references.matches(payment.cash_transaction_id)
                if len(matches) > 1:
                    ambiguous_ids.update(transaction.id for transaction in matches)
                for transaction in matches:
                    links.setdefault(transaction.id, []).append((card, payment))
        return links, ambiguous_ids

    def _repair_order_transaction_context(
        self, cards: list[Card], transactions: list[CashTransaction], cashboxes: list[CashBox]
    ) -> dict[str, dict[str, object]]:
        contexts: dict[str, dict[str, object]] = {}
        references = TransactionReferences(transactions)
        links, ambiguous_ids = self._finance_payment_reference_index(cards, references)
        blocked_ids = payment_protected_transaction_ids(
            transactions, self._is_cashbox_transfer_transaction, references, set(links)
        )
        cashbox_ids = {cashbox.id for cashbox in cashboxes}
        for transaction_id, payments in links.items():
            if len(payments) != 1 or transaction_id in ambiguous_ids:
                continue
            card, payment = payments[0]
            matches = references.matches(transaction_id)
            if len(matches) != 1 or not self._is_trusted_finance_payment(
                matches[0], payment, cashbox_ids, blocked_ids
            ):
                continue
            order = card.repair_order
            contexts[transaction_id] = {
                "source_label": "заказ-наряд",
                "repair_order_number": order.number,
                "repair_order_card_id": card.id,
                "repair_order_vehicle": order.vehicle or card.vehicle,
                "repair_order_payment_id": payment.id,
            }
        return contexts

    def _is_trusted_finance_payment(
        self,
        transaction: CashTransaction,
        payment: RepairOrderPayment,
        cashbox_ids: set[str],
        blocked_ids: set[str],
    ) -> bool:
        cashbox_id = normalize_text(payment.cashbox_id, default="", limit=128)
        if (
            transaction.id in blocked_ids
            or transaction.direction != "income"
            or not cashbox_id
            or cashbox_id not in cashbox_ids
            or cashbox_id != transaction.cashbox_id
        ):
            return False
        try:
            return cash_payment_minor(payment.amount) == transaction.amount_minor
        except ServiceError:
            return False

    def _finance_payment_links(
        self, cards: list[Card]
    ) -> dict[str, tuple[Card, RepairOrderPayment]]:
        links: dict[str, tuple[Card, RepairOrderPayment]] = {}
        for card in cards:
            for payment in card.repair_order.payments:
                transaction_id = normalize_text(
                    payment.cash_transaction_id,
                    default="",
                    limit=128,
                )
                if transaction_id:
                    links[transaction_id] = (card, payment)
        return links

    def _finance_audit_issue(
        self,
        *,
        code: str,
        severity: str,
        message: str,
        card: Card | None = None,
        payment: RepairOrderPayment | None = None,
        transaction: CashTransaction | None = None,
        safe_fix: dict[str, object] | None = None,
        data: dict[str, object] | None = None,
    ) -> dict[str, object]:
        parts = [
            code,
            card.id if card is not None else "",
            payment.id if payment is not None else "",
            transaction.id if transaction is not None else "",
        ]
        issue_id = ":".join(part for part in parts if part)
        order = card.repair_order if card is not None else None
        return {
            "id": issue_id,
            "code": code,
            "severity": severity,
            "message": message,
            "card_id": card.id if card is not None else "",
            "card_archived": card.archived if card is not None else None,
            "repair_order_number": order.number if order is not None else "",
            "repair_order_vehicle": (order.vehicle or card.vehicle)
            if order is not None and card
            else "",
            "repair_order_payment_id": payment.id if payment is not None else "",
            "cash_transaction_id": transaction.id if transaction is not None else "",
            "cashbox_id": transaction.cashbox_id
            if transaction is not None
            else (payment.cashbox_id if payment is not None else ""),
            "amount_minor": transaction.amount_minor
            if transaction is not None
            else (normalize_money_minor(payment.amount) if payment is not None else 0),
            "safe_fix_available": safe_fix is not None,
            "safe_fix": safe_fix or {},
            "data": data or {},
        }

    def _build_finance_audit(self, bundle: dict[str, Any]) -> dict:
        cards = bundle["cards"]
        transactions = bundle["cash_transactions"]
        transactions_by_id = {transaction.id: transaction for transaction in transactions}
        cashboxes_by_id = {cashbox.id: cashbox for cashbox in bundle["cashboxes"]}
        references = TransactionReferences(transactions)
        payment_refs_by_transaction_id, ambiguous_payment_ids = (
            self._finance_payment_reference_index(cards, references)
        )
        blocked_ids = payment_protected_transaction_ids(
            transactions,
            self._is_cashbox_transfer_transaction,
            references,
            set(payment_refs_by_transaction_id),
        )
        payment_kind_fixes = payment_kind_safe_fixes(transactions, blocked_ids)
        cashbox_ids = set(cashboxes_by_id)
        employees = self._employees_from_settings(bundle.get("settings", {}))
        employee_ids = {employee["id"] for employee in employees}
        issues: list[dict[str, object]] = []
        checked_transfer_keys: set[str] = set()
        safe_payment_ids: set[str] = set()

        for card in cards:
            order = card.repair_order
            if order.is_empty():
                continue
            for payment in order.payments:
                transaction_id = normalize_text(payment.cash_transaction_id, default="", limit=128)
                if not transaction_id:
                    issues.append(
                        self._finance_audit_issue(
                            code="payment_without_cash_transaction_id",
                            severity="warning",
                            message="Оплата заказ-наряда не связана с движением кассы.",
                            card=card,
                            payment=payment,
                        )
                    )
                    continue
                matches = references.matches(transaction_id)
                if len(matches) != 1:
                    issues.append(
                        self._finance_audit_issue(
                            code=(
                                "payment_missing_cash_transaction"
                                if not matches
                                else "payment_cash_transaction_ambiguous"
                            ),
                            severity="error",
                            message=(
                                "Оплата заказ-наряда ссылается на отсутствующее движение кассы."
                                if not matches
                                else "Ссылка оплаты неоднозначна. Требуется сверка."
                            ),
                            card=card,
                            payment=payment,
                        )
                    )
                    continue
                transaction = matches[0]
                duplicate_payment_refs = payment_refs_by_transaction_id.get(transaction.id, [])
                if len(duplicate_payment_refs) > 1:
                    issues.append(
                        self._finance_audit_issue(
                            code="duplicate_repair_order_payment_cash_link",
                            severity="error",
                            message="Несколько оплат заказ-нарядов ссылаются на одно движение кассы.",
                            card=card,
                            payment=payment,
                            transaction=transaction,
                            data={
                                "linked_payments": [
                                    {
                                        "card_id": linked_card.id,
                                        "repair_order_number": linked_card.repair_order.number,
                                        "repair_order_payment_id": linked_payment.id,
                                    }
                                    for linked_card, linked_payment in duplicate_payment_refs
                                ],
                            },
                        )
                    )
                try:
                    exact_amount_minor = cash_payment_minor(payment.amount)
                except ServiceError:
                    exact_amount_minor = None
                expected_cashbox_id = normalize_text(payment.cashbox_id, default="", limit=128)
                mismatch_reasons: list[str] = []
                if transaction.direction != "income":
                    mismatch_reasons.append("direction")
                if exact_amount_minor is None or transaction.amount_minor != exact_amount_minor:
                    mismatch_reasons.append("amount")
                if (
                    not expected_cashbox_id
                    or expected_cashbox_id not in cashbox_ids
                    or transaction.cashbox_id != expected_cashbox_id
                ):
                    mismatch_reasons.append("cashbox")
                if mismatch_reasons:
                    issues.append(
                        self._finance_audit_issue(
                            code="linked_payment_cash_transaction_mismatch",
                            severity="error",
                            message="Связанное движение кассы не совпадает с оплатой заказ-наряда.",
                            card=card,
                            payment=payment,
                            transaction=transaction,
                            data={
                                "mismatch_reasons": mismatch_reasons,
                                "expected_direction": "income",
                                "direction": transaction.direction,
                                "expected_amount_minor": exact_amount_minor,
                                "amount_minor": transaction.amount_minor,
                                "expected_cashbox_id": expected_cashbox_id,
                                "cashbox_id": transaction.cashbox_id,
                            },
                        )
                    )
                safe_payment = (
                    len(duplicate_payment_refs) == 1
                    and transaction.id not in ambiguous_payment_ids
                    and self._is_trusted_finance_payment(
                        transaction, payment, cashbox_ids, blocked_ids
                    )
                )
                if safe_payment:
                    safe_payment_ids.add(transaction.id)
                if transaction.transaction_kind != "repair_order_payment":
                    issues.append(
                        self._finance_audit_issue(
                            code="linked_payment_transaction_missing_kind",
                            severity="warning",
                            message="Связанное движение оплаты заказ-наряда не помечено как repair_order_payment.",
                            card=card,
                            payment=payment,
                            transaction=transaction,
                            safe_fix=(payment_kind_fixes.get(transaction.id, {}).copy() or None)
                            if safe_payment
                            else None,
                        )
                    )
                expected_note = self._repair_order_cash_transaction_note(order.number)
                if (
                    self._is_default_repair_order_cash_transaction_note(transaction.note)
                    and transaction.note != expected_note
                ):
                    issues.append(
                        self._finance_audit_issue(
                            code="stale_default_repair_order_note",
                            severity="warning",
                            message="Default-note движения кассы не совпадает с текущим номером связанного заказ-наряда.",
                            card=card,
                            payment=payment,
                            transaction=transaction,
                            safe_fix={
                                "kind": "refresh_default_note",
                                "cash_transaction_id": transaction.id,
                                "value": expected_note,
                            }
                            if safe_payment and normalize_text(order.number, default="", limit=40)
                            else None,
                            data={"stored_note": transaction.note, "expected_note": expected_note},
                        )
                    )

            if order.status == REPAIR_ORDER_STATUS_CLOSED and not order.is_paid():
                summary = order.payment_summary_amounts()
                message = "Закрытый заказ-наряд имеет недоплату."
                if Decimal(summary["base_remaining"]) == 0:
                    message = "Остаток закрытого наряда связан с надбавкой за безналичную оплату."
                issues.append(
                    self._finance_audit_issue(
                        code="closed_underpaid",
                        severity="error",
                        message=message,
                        card=card,
                        data={
                            "base_total": summary["base_total"],
                            "base_remaining": summary["base_remaining"],
                            "taxes_and_fees": summary["taxes_and_fees"],
                            "due_total": summary["due_total"],
                            "paid_total": summary["total_paid"],
                            "grand_total": summary["grand_total"],
                        },
                    )
                )
            if order.prepayment_value() <= 0:
                continue
            is_open = order.status == REPAIR_ORDER_STATUS_OPEN
            if is_open or order.subtotal_value() == 0:
                issues.append(
                    self._finance_audit_issue(
                        code="open_with_payments" if is_open else "paid_zero_total",
                        severity="info" if is_open else "warning",
                        message="Открытый заказ-наряд уже имеет оплаты."
                        if is_open
                        else "В заказ-наряде есть оплаты, но нет суммы работ или материалов.",
                        card=card,
                        data={"paid_total": order.prepayment_amount()},
                    )
                )

        for transaction in transactions:
            kind = normalize_text(transaction.transaction_kind, default="", limit=32)
            kind_casefold = kind.casefold()
            if transaction.cashbox_id not in cashboxes_by_id:
                issues.append(
                    self._finance_audit_issue(
                        code="cash_transaction_missing_cashbox",
                        severity="error",
                        message="Кассовое движение ссылается на отсутствующую кассу.",
                        transaction=transaction,
                        data={"cashbox_id": transaction.cashbox_id},
                    )
                )
            if kind_casefold in {
                _CASH_TRANSACTION_KIND_CANCELLED,
                _CASH_TRANSACTION_KIND_CANCELLATION,
            }:
                continue
            if kind_casefold in {"salary_payout", "salary_advance"}:
                if transaction.direction != "expense":
                    issues.append(
                        self._finance_audit_issue(
                            code="salary_transaction_wrong_direction",
                            severity="error",
                            message="Зарплатное движение кассы должно быть расходом.",
                            transaction=transaction,
                            data={
                                "direction": transaction.direction,
                                "expected_direction": "expense",
                                "transaction_kind": kind,
                            },
                        )
                    )
                employee_id = normalize_text(transaction.employee_id, default="", limit=64)
                if not employee_id or employee_id not in employee_ids:
                    employee_name = normalize_text(
                        transaction.employee_name,
                        default="",
                        limit=80,
                    )
                    safe_fix = None
                    if employee_id and employee_name:
                        safe_fix = {
                            "kind": "restore_missing_employee",
                            "employee_id": employee_id,
                            "employee_name": employee_name,
                        }
                    issues.append(
                        self._finance_audit_issue(
                            code="salary_transaction_missing_employee",
                            severity="error",
                            message="Зарплатное движение кассы ссылается на отсутствующего сотрудника.",
                            transaction=transaction,
                            safe_fix=safe_fix,
                            data={
                                "employee_id": employee_id,
                                "employee_name": employee_name,
                                "transaction_kind": kind,
                            },
                        )
                    )
            if transaction.transfer_group_id or transaction.related_transaction_id:
                transfer_key = transaction.transfer_group_id or "|".join(
                    sorted(
                        [
                            transaction.id,
                            normalize_text(
                                transaction.related_transaction_id,
                                default="",
                                limit=128,
                            ),
                        ]
                    )
                )
                if transfer_key not in checked_transfer_keys:
                    checked_transfer_keys.add(transfer_key)
                    related_transaction = (
                        transactions_by_id.get(transaction.related_transaction_id)
                        if transaction.related_transaction_id
                        else None
                    )
                    if related_transaction is None and transaction.transfer_group_id:
                        group_peers = [
                            candidate
                            for candidate in transactions
                            if candidate.id != transaction.id
                            and candidate.transfer_group_id == transaction.transfer_group_id
                        ]
                        related_transaction = group_peers[0] if len(group_peers) == 1 else None
                    if related_transaction is None:
                        issues.append(
                            self._finance_audit_issue(
                                code="transfer_pair_missing",
                                severity="error",
                                message="Внутреннее перемещение кассы не имеет найденной парной операции.",
                                transaction=transaction,
                                data={
                                    "transfer_group_id": transaction.transfer_group_id,
                                    "related_transaction_id": transaction.related_transaction_id,
                                },
                            )
                        )
                    else:
                        mismatch_reasons: list[str] = []
                        if related_transaction.direction == transaction.direction:
                            mismatch_reasons.append("same_direction")
                        if related_transaction.amount_minor != transaction.amount_minor:
                            mismatch_reasons.append("amount")
                        if (
                            transaction.transfer_group_id
                            and related_transaction.transfer_group_id
                            and related_transaction.transfer_group_id
                            != transaction.transfer_group_id
                        ):
                            mismatch_reasons.append("transfer_group")
                        if (
                            related_transaction.related_transaction_id
                            and related_transaction.related_transaction_id != transaction.id
                        ):
                            mismatch_reasons.append("related_transaction")
                        if mismatch_reasons:
                            issues.append(
                                self._finance_audit_issue(
                                    code=(
                                        "transfer_pair_amount_mismatch"
                                        if "amount" in mismatch_reasons
                                        else "transfer_pair_mismatch"
                                    ),
                                    severity="error",
                                    message="Парные операции внутреннего перемещения кассы не совпадают.",
                                    transaction=transaction,
                                    data={
                                        "peer_cash_transaction_id": related_transaction.id,
                                        "transfer_group_id": transaction.transfer_group_id,
                                        "mismatch_reasons": mismatch_reasons,
                                        "amount_minor": transaction.amount_minor,
                                        "peer_amount_minor": related_transaction.amount_minor,
                                    },
                                )
                            )
            has_default_order_note = self._is_default_repair_order_cash_transaction_note(
                transaction.note
            )
            linked_payments = payment_refs_by_transaction_id.get(transaction.id, [])
            linked = (
                linked_payments[0]
                if len(linked_payments) == 1 and transaction.id not in ambiguous_payment_ids
                else None
            )
            if kind == "repair_order_payment" and not linked_payments:
                issues.append(
                    self._finance_audit_issue(
                        code="repair_payment_transaction_without_payment",
                        severity="error",
                        message="Кассовое движение помечено оплатой заказ-наряда, но связанная оплата не найдена.",
                        transaction=transaction,
                    )
                )
            if has_default_order_note and kind != "repair_order_payment":
                card = linked[0] if linked is not None else None
                payment = linked[1] if linked is not None else None
                safe_fix = None
                if transaction.id in safe_payment_ids:
                    safe_fix = payment_kind_fixes.get(transaction.id, {}).copy() or None
                issues.append(
                    self._finance_audit_issue(
                        code="legacy_order_note_without_kind",
                        severity="warning",
                        message="Движение с note вида «Заказ-наряд №...» не имеет transaction_kind.",
                        card=card,
                        payment=payment,
                        transaction=transaction,
                        safe_fix=safe_fix,
                    )
                )
            raw_created_at = normalize_text(transaction.created_at, default="", limit=80)
            parsed_created_at = parse_datetime(raw_created_at)
            if parsed_created_at is None or re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?",
                raw_created_at,
            ):
                issues.append(
                    self._finance_audit_issue(
                        code="suspicious_timezone_display",
                        severity="info",
                        message="У движения кассы нет явной timezone или дата не распознана.",
                        transaction=transaction,
                        data={"created_at": raw_created_at},
                    )
                )

        issues.sort(
            key=lambda item: (
                {"error": 0, "warning": 1, "info": 2}.get(str(item.get("severity")), 3),
                str(item.get("code") or ""),
                str(item.get("id") or ""),
            )
        )
        counts_by_code: dict[str, int] = {}
        for issue in issues:
            code = str(issue.get("code") or "")
            counts_by_code[code] = counts_by_code.get(code, 0) + 1
        safe_fix_count = sum(1 for issue in issues if issue.get("safe_fix_available"))
        return {
            "issues": issues,
            "summary": {
                "issues_total": len(issues),
                "safe_fix_count": safe_fix_count,
                "counts_by_code": counts_by_code,
                "payments_total": sum(len(card.repair_order.payments) for card in cards),
                "cash_transactions_total": len(transactions),
                "business_timezone": str(business_timezone()),
            },
            "meta": {
                "schema_version": "finance_audit.v1",
                "generated_at": model_helpers.utc_now_iso(),
                "read_only": True,
            },
        }

    def _repair_order_cash_transaction_note(self, repair_order_number: object) -> str:
        number = normalize_text(repair_order_number, default="", limit=40)
        return f"Заказ-наряд №{number}" if number else "Заказ-наряд"

    def _is_default_repair_order_cash_transaction_note(self, note: str | None) -> bool:
        normalized = normalize_text(note, default="", limit=240).casefold()
        return bool(re.fullmatch(r"заказ-наряд\s*№\s*\S+", normalized))

    def _cash_transaction_sortable_datetime(self, value: str | None) -> datetime:
        parsed = parse_datetime(value)
        if parsed is not None:
            return parsed.astimezone(UTC)
        return datetime.min.replace(tzinfo=UTC)

    def _cash_transaction_business_sortable_datetime(
        self, value: str | None, *, zone: tzinfo | None = None
    ) -> datetime:
        if zone is None:
            zone = business_timezone()
        parsed = self._cash_transaction_business_datetime(value, zone=zone)
        if parsed is not None:
            return parsed
        return datetime.min.replace(tzinfo=zone)

    def _cashbox_notification_transaction_key(
        self, transaction: CashTransaction
    ) -> tuple[int, datetime, str]:
        if transaction.registration_seq:
            return transaction.registration_seq, _REGISTRATION_TIME_FLOOR, transaction.id
        return (
            0,
            self._cash_transaction_business_sortable_datetime(transaction.created_at),
            transaction.id,
        )

    def _cashbox_notification_receipt(self, transaction: CashTransaction | None) -> dict:
        if transaction is None:
            return {"transaction_id": "", "created_at": "", "registration_seq": 0}
        return {
            "transaction_id": transaction.id,
            "created_at": transaction.created_at,
            "registration_seq": transaction.registration_seq,
        }

    @staticmethod
    def _registered_cashbox_receipt(transactions, receipt):
        # A legacy client can have seen a row recorded by the new ledger.
        if receipt and "registration_seq" not in receipt and receipt["transaction_id"]:
            for item in transactions:
                if (
                    item.id == receipt["transaction_id"]
                    and item.created_at == receipt["created_at"]
                ):
                    return {**receipt, "registration_seq": item.registration_seq}
        return receipt

    def _cashbox_notification_latest_transaction(
        self, transactions: Sequence[CashTransaction]
    ) -> CashTransaction | None:
        if not transactions:
            return None
        return max(transactions, key=self._cashbox_notification_transaction_key)

    def _cashbox_notification_tone(self, transaction: CashTransaction) -> str:
        if transaction.transfer_group_id:
            return "transfer"
        return "expense" if transaction.direction == "expense" else "income"

    def _cashbox_notification_summary(
        self,
        transactions: Sequence[CashTransaction],
        actor_key: str,
        receipt: dict[str, Any] | None,
    ) -> dict[str, Any]:
        global_key = cashbox_receipt_key(receipt)
        thresholds = {
            box_id: max(global_key, cashbox_receipt_key(position))
            for box_id, position in (receipt or {}).get("by_cashbox", {}).items()
        }
        latest_by_box = {}
        unseen = []
        for item in transactions:
            key = self._cashbox_notification_transaction_key(item)
            box = item.cashbox_id
            if box not in latest_by_box or key > latest_by_box[box]:
                latest_by_box[box] = key
            if receipt is not None and key > thresholds.get(box, global_key):
                if normalize_actor_name(item.actor_name, default="").casefold() != actor_key:
                    unseen.append((key, item))
        by_cashbox = {
            box: {
                "through_transaction_id": key[-1],
                "needs_ack": receipt is None or key > thresholds.get(box, global_key),
                "unread_count": 0,
                "unread_transaction_ids": [],
            }
            for box, key in latest_by_box.items()
        }
        # The browser can safely confirm a contiguous prefix of visible rows.
        # Backdated payments may be on a later page in business-date order.
        unseen.sort(key=lambda pair: pair[0])
        for _, item in unseen:
            status = by_cashbox[item.cashbox_id]
            status["unread_count"] += 1
            if status["unread_count"] <= _CASHBOX_NOTIFICATION_PREFIX_LIMIT:
                status["unread_transaction_ids"].append(item.id)
        event_keys = {
            f"transfer:{transaction.transfer_group_id}"
            if transaction.transfer_group_id
            else f"transaction:{transaction.id}"
            for _, transaction in unseen
        }
        unread_transactions = [
            {
                "transaction_id": transaction.id,
                "cashbox_id": transaction.cashbox_id,
                "tone": self._cashbox_notification_tone(transaction),
                "created_at": transaction.created_at,
                "transfer_group_id": transaction.transfer_group_id,
            }
            for _, transaction in reversed(unseen[-_CASHBOX_NOTIFICATION_UNREAD_LIMIT:])
        ]
        latest_unseen = unseen[-1][1] if unseen else None
        latest_key = max(latest_by_box.values(), default=None)
        return {
            "initialized": receipt is not None,
            "needs_ack": receipt is None or any(row["needs_ack"] for row in by_cashbox.values()),
            "has_unread": bool(unseen),
            "tone": self._cashbox_notification_tone(latest_unseen) if latest_unseen else "",
            "unread_count": len(event_keys),
            "unread_transactions": unread_transactions,
            "unread_transactions_truncated": len(unseen) > len(unread_transactions),
            "through_transaction_id": latest_key[-1] if latest_key else "",
            "by_cashbox": by_cashbox,
        }

    def _find_cash_transaction(
        self,
        transactions: Sequence[CashTransaction],
        transaction_id: str | None,
        *,
        exact_only: bool = False,
    ) -> CashTransaction | None:
        requested_id = normalize_text(transaction_id, default="")
        if not requested_id:
            return None
        if len(requested_id) > 128:
            self._fail(
                "validation_error", "Некорректный ID движения.", details={"field": "transaction_id"}
            )
        matches = [transaction for transaction in transactions if transaction.id == requested_id]
        if not matches and not exact_only:
            requested_short_id = requested_id.upper()
            matches = [
                transaction
                for transaction in transactions
                if short_entity_id(transaction.id, prefix="CT").upper() == requested_short_id
            ]
            if matches:
                matches = [
                    transaction
                    for transaction in transactions
                    if transaction.id.upper() == requested_short_id
                    or short_entity_id(transaction.id, prefix="CT").upper() == requested_short_id
                ]
        if len(matches) > 1:
            self._fail(
                "cash_transaction_ambiguous",
                "Найдено несколько кассовых движений. Укажите полный ID движения.",
                status_code=409,
                details={"transaction_id": requested_id},
            )
        return matches[0] if matches else None

    def _cashbox_transactions(
        self,
        transactions: list[CashTransaction],
        cashbox_id: str,
    ) -> list[CashTransaction]:
        matched = [item for item in transactions if item.cashbox_id == cashbox_id]
        zone = business_timezone()
        matched.sort(
            key=lambda item: (
                self._cash_transaction_business_sortable_datetime(item.created_at, zone=zone),
                item.id,
            ),
            reverse=True,
        )
        return matched

    def _cashbox_rounded_money_text(self, amount_minor: object, *, signed: bool = False) -> str:
        value = self._cash_journal_minor_value(amount_minor)
        rounded_rubles = (abs(value) + 50) // 100
        formatted = f"{rounded_rubles:,}".replace(",", " ") + " ₽"
        if rounded_rubles == 0:
            return formatted
        if signed and value > 0:
            return f"+{formatted}"
        if value < 0:
            return f"-{formatted}"
        return formatted

    def _cash_journal_money_text(self, amount_minor: int, *, signed: bool = False) -> str:
        return self._cashbox_rounded_money_text(amount_minor, signed=signed)

    def _cash_journal_minor_value(self, value: object) -> int:
        bound = model_helpers.MONEY_MINOR_ABS_MAX
        if type(value) is int and -bound <= value <= bound:
            return value
        return model_helpers.normalize_int(value, default=0, minimum=-bound, maximum=bound)

    def _cash_transaction_source_label(self, transaction: CashTransaction) -> str:
        transaction_kind = self._cash_transaction_kind_label(transaction.transaction_kind)
        if transaction_kind:
            return transaction_kind
        if transaction.transfer_group_id or transaction.related_transaction_id:
            return "перемещение"
        note = normalize_text(transaction.note, default="", limit=240)
        if note.casefold().startswith("перемещение"):
            return "перемещение"
        if "заказ-наряд" in note.casefold():
            return "заказ-наряд"
        source = normalize_text(transaction.source, default="", limit=64).casefold()
        if source == "ui":
            return "ручное"
        if source == "mcp":
            return "mcp"
        return source or "система"

    def _cash_transaction_kind_label(self, transaction_kind: str) -> str:
        normalized = normalize_text(transaction_kind, default="", limit=32).casefold()
        if normalized == "repair_order_payment":
            return "заказ-наряд"
        if normalized == "salary_payout":
            return "зарплата"
        if normalized == "salary_advance":
            return "аванс"
        if normalized == "cashbox_normalization":
            return "нормализация"
        if normalized == _CASH_TRANSACTION_KIND_CANCELLATION:
            return "отмена"
        if normalized == _CASH_TRANSACTION_KIND_CANCELLED:
            return "отменено"
        return ""

    def _normalize_salary_transaction_kind(self, value: Any) -> str:
        normalized = normalize_text(value, default="", limit=32).casefold()
        if normalized in {"salary_payout", "payout", "salary", "salary_payment"}:
            return "salary_payout"
        if normalized in {"salary_advance", "advance", "avans"}:
            return "salary_advance"
        self._fail(
            "validation_error",
            "Неверный тип операции по зарплате.",
            details={"field": "transaction_kind"},
        )

    def _salary_cashbox(self, cashboxes: list[CashBox]) -> CashBox | None:
        if not cashboxes:
            return None
        exact = [item for item in cashboxes if item.name.casefold() == "наличный"]
        if exact:
            return exact[0]
        loose = [
            item
            for item in cashboxes
            if "налич" in item.name.casefold() or "cash" in item.name.casefold()
        ]
        if loose:
            return loose[0]
        return None

    def _cash_journal_markdown(
        self,
        *,
        entries: list[dict[str, object]],
        days: list[dict[str, object]],
        weeks: list[dict[str, object]],
        months: list[dict[str, object]],
        totals: dict[str, object],
        meta: dict[str, object],
    ) -> str:
        lines = [
            "# Кассовый журнал",
            "",
            "## Итоги периода",
            f"- Период: последние {meta['months']} мес.",
            f"- Показано операций: {totals['count']} из {meta['total']}",
            f"- Реальные поступления: {totals['external_income_display']}",
            f"- Реальные списания: {totals['external_expense_display']}",
            f"- Итог периода: {totals['balance_display']}",
            f"- Внутренние перемещения: пришло {totals['transfer_income_display']} | ушло {totals['transfer_expense_display']}",
            "",
        ]
        if int(meta["total"]) > int(totals["count"]):
            lines.extend(
                [
                    "Выгрузка ограничена лимитом. Для полного журнала увеличьте лимит выгрузки.",
                    "",
                ]
            )
        if not entries:
            lines.extend(
                [
                    "## Операции",
                    "За выбранный период движений нет.",
                ]
            )
            return "\n".join(lines).strip()

        lines.extend(["## По месяцам"])
        for item in months:
            lines.append(
                f"- {item['label']}: приход {item['external_income_display']} | "
                + f"расход {item['external_expense_display']} | итог {item['balance_display']} | "
                + f"перемещения {item['transfer_income_display']}/{item['transfer_expense_display']} | "
                + f"{item['count']} оп."
            )
        lines.extend(["", "## По неделям"])
        for item in weeks:
            lines.append(
                f"- {item['label']}: приход {item['external_income_display']} | "
                + f"расход {item['external_expense_display']} | итог {item['balance_display']} | "
                + f"перемещения {item['transfer_income_display']}/{item['transfer_expense_display']} | "
                + f"{item['count']} оп."
            )
        lines.extend(["", "## Операции по дням"])
        for day in days:
            display_rows = self._cash_journal_display_rows(day["entries"])
            lines.extend(
                [
                    "",
                    f"### {day['label']}",
                    "Остаток на начало дня:",
                ]
            )
            for balance in day.get("opening_balances") or []:
                lines.append(f"- {balance['cashbox_name']}: {balance['balance_display']}")
            lines.extend(
                [
                    f"Итого: приход {day['external_income_display']} | расход {day['external_expense_display']} | "
                    + f"итог {day['balance_display']} | перемещения {day['transfer_income_display']}/{day['transfer_expense_display']} | "
                    + f"{day['count']} оп.",
                    "",
                ]
            )
            for row in display_rows:
                lines.append(str(row["line"]))
                detail = str(row.get("detail") or "")
                if detail:
                    lines.append(detail)
        return "\n".join(lines).strip()

    def _cash_journal_display_rows(self, entries: list[dict[str, object]]) -> list[dict[str, str]]:
        groups: dict[tuple[str, ...], list[dict[str, object]]] = {}
        for item in entries:
            if item.get("source_label") != "перемещение" or not item.get("id"):
                continue
            group = item.get("transfer_group_id")
            related = item.get("related_transaction_id")
            if group:
                key = ("group", str(group))
            elif related:
                key = ("pair", *sorted((str(item["id"]), str(related))))
            else:
                continue
            groups.setdefault(key, []).append(item)

        # Conflicting links or amounts must remain visible as separate postings.
        peers = {}
        for group_entries in groups.values():
            if len(group_entries) != 2:
                continue
            a, b = group_entries
            if (
                a["id"] == b["id"]
                or a["direction"] == b["direction"]
                or not a["amount_minor"]
                or a["amount_minor"] != b["amount_minor"]
                or (a.get("cashbox_id") and a["cashbox_id"] == b.get("cashbox_id"))
                or (a.get("related_transaction_id") and a["related_transaction_id"] != b["id"])
                or (b.get("related_transaction_id") and b["related_transaction_id"] != a["id"])
            ):
                continue
            peers[a["id"]] = b
            peers[b["id"]] = a

        rows: list[dict[str, str]] = []
        used_ids = set()
        for item in entries:
            if item["id"] in used_ids:
                continue
            peer = peers.get(item["id"])
            if peer is None:
                rows.append(self._cash_journal_operation_row(item))
                continue
            used_ids.add(peer["id"])
            source, target = (item, peer) if item["direction"] == "expense" else (peer, item)
            rows.append(self._cash_journal_transfer_row(source, target))
        return rows

    def _cash_journal_transfer_row(
        self, source: dict[str, object], target: dict[str, object]
    ) -> dict[str, str]:
        amount = self._cash_journal_money_text(source.get("amount_minor"))
        line = (
            f"- {source.get('time_short') or '--:--'} | перемещение {amount} | "
            + f"{source.get('cashbox_name')} → {target.get('cashbox_name')}"
        )
        return {
            "line": line,
            "detail": self._cash_journal_detail_line(
                source, prefix="  - Перемещение", include_source=False
            ),
        }

    def _cash_journal_operation_row(self, item: dict[str, object]) -> dict[str, str]:
        action = "приход" if item.get("direction") == "income" else "расход"
        line = (
            f"- {item.get('time_short') or '--:--'} | "
            + f"{item['signed_amount_display']} | {item['cashbox_name']} | "
            + f"{action}: {item['note']}"
        )
        return {"line": line, "detail": self._cash_journal_detail_line(item)}

    def _cash_journal_detail_line(
        self,
        item: dict[str, object],
        *,
        prefix: str = "  - Детали",
        include_source: bool = True,
    ) -> str:
        actor = str(item.get("actor_label") or "").strip()
        source = str(item.get("source_label") or "").strip()
        parts = []
        if actor:
            parts.append(f"оператор {actor}")
        if include_source and source and source not in {"ручное", "api", "система"}:
            parts.append(source)
        if not parts:
            return ""
        return f"{prefix}: " + ", ".join(parts)

    def _cashbox_statistics(
        self,
        cashbox: CashBox,
        transactions: list[CashTransaction],
    ) -> dict[str, object]:
        return self._cashbox_statistics_by_id([cashbox], transactions)[cashbox.id]

    def _cashbox_statistics_by_id(
        self, cashboxes: Sequence[CashBox], transactions: Sequence[CashTransaction]
    ) -> dict[str, dict[str, Any]]:
        statistics = {
            cashbox.id: {
                "transactions_total": 0,
                "income_total_minor": 0,
                "expense_total_minor": 0,
                "last_transaction_at": None,
            }
            for cashbox in cashboxes
        }
        latest_keys: dict[str, tuple[datetime, str]] = {}
        parsed_timestamps: dict[str, datetime] = {}
        zone = business_timezone()
        for item in transactions:
            summary = statistics.get(item.cashbox_id)
            if summary is None:
                continue
            summary["transactions_total"] += 1
            if item.direction in {"income", "expense"}:
                summary[f"{item.direction}_total_minor"] += item.amount_minor
            if item.created_at not in parsed_timestamps:
                parsed_timestamps[item.created_at] = (
                    self._cash_transaction_business_sortable_datetime(item.created_at, zone=zone)
                )
            key = (parsed_timestamps[item.created_at], item.id)
            if item.cashbox_id not in latest_keys or key > latest_keys[item.cashbox_id]:
                latest_keys[item.cashbox_id] = key
                summary["last_transaction_at"] = item.created_at or None
        for summary in statistics.values():
            balance_minor = summary["income_total_minor"] - summary["expense_total_minor"]
            summary["balance_minor"] = balance_minor
            summary["balance_sign"] = "negative" if balance_minor < 0 else "positive"
            for kind in ("income_total", "expense_total", "balance"):
                summary[f"{kind}_display"] = self._cashbox_rounded_money_text(
                    summary[f"{kind}_minor"]
                )
        return statistics

    def _serialize_cashboxes(
        self, cashboxes: Sequence[CashBox], transactions: Sequence[CashTransaction]
    ) -> list[dict[str, object]]:
        statistics = self._cashbox_statistics_by_id(cashboxes, transactions)
        return [
            {**cashbox.to_dict(), "statistics": statistics[cashbox.id]} for cashbox in cashboxes
        ]

    def _serialize_cashbox(
        self,
        cashbox: CashBox,
        transactions: list[CashTransaction],
    ) -> dict[str, object]:
        payload = cashbox.to_dict()
        payload["statistics"] = self._cashbox_statistics(cashbox, transactions)
        return payload

    def _ensure_cashbox_expected_updated_at(self, cashbox: CashBox, payload: dict) -> str:
        expected = normalize_text(payload.get("expected_cashbox_updated_at"), default="", limit=80)
        if expected and cashbox.updated_at != expected:
            self._fail(
                "cashbox_update_conflict",
                "Касса уже изменилась. Обновите данные и повторите действие.",
                status_code=409,
                details={"cashbox_id": cashbox.id},
            )
        return expected

    def _ordered_cashboxes(
        self,
        cashboxes: Sequence[CashBox],
        *,
        exclude_cashbox_id: str | None = None,
    ) -> list[CashBox]:
        ordered = [
            cashbox
            for cashbox in cashboxes
            if exclude_cashbox_id is None or cashbox.id != exclude_cashbox_id
        ]
        ordered.sort(
            key=lambda item: (
                item.order,
                item.created_at,
                item.updated_at,
                item.name.casefold(),
                item.id,
            )
        )
        return ordered

    def _renumber_cashboxes(self, cashboxes: list[CashBox]) -> bool:
        changed = False
        for index, cashbox in enumerate(cashboxes):
            if cashbox.order != index:
                cashbox.order = index
                changed = True
        return changed

    def _reposition_cashbox(
        self,
        cashboxes: list[CashBox],
        cashbox: CashBox,
        *,
        before_cashbox_id: str | None = None,
    ) -> tuple[list[CashBox], bool]:
        original_ids = [item.id for item in self._ordered_cashboxes(cashboxes)]
        if before_cashbox_id:
            self._find_cashbox(cashboxes, before_cashbox_id)
        ordered = self._ordered_cashboxes(cashboxes, exclude_cashbox_id=cashbox.id)
        insert_index = len(ordered)
        if before_cashbox_id:
            before_cashbox = self._find_cashbox(ordered, before_cashbox_id)
            insert_index = next(
                (index for index, item in enumerate(ordered) if item.id == before_cashbox.id),
                len(ordered),
            )
        ordered.insert(insert_index, cashbox)
        changed = [item.id for item in ordered] != original_ids
        if self._renumber_cashboxes(ordered):
            changed = True
        return ordered, changed
