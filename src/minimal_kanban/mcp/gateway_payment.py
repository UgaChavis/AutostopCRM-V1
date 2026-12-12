"""Record a repair payment and verify the exact transaction on both sides."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

from ..repair_order import repair_order_payment_method_from_cashbox_name
from .agent_gateway_support import _decimal_text, _positive_decimal
from .raw_gateway import request_fingerprint as _request_fingerprint

_GATEWAY_ATTESTATION_RUN_RE = re.compile(r"^AST-GWAT-\d{8}T\d{6}Z$")


async def _record_repair_order_payment(
    payload: dict[str, Any],
    *,
    idempotency_key: str,
    invoke: Callable[..., Awaitable[dict[str, Any]]],
    actor: str,
) -> dict[str, Any]:
    card_id = str(payload.get("card_id") or "").strip()
    cashbox_id = str(payload.get("cashbox_id") or "").strip()
    expected_updated_at = str(payload.get("expected_updated_at") or "").strip()
    expected_cashbox_updated_at = str(payload.get("expected_cashbox_updated_at") or "").strip()
    attestation_run_id = str(payload.get("attestation_run_id") or "").strip()
    payment_method = str(payload.get("payment_method") or "").strip().casefold()
    amount = _positive_decimal(payload.get("amount"))
    if amount is None and payload.get("amount_minor") is not None:
        minor = _positive_decimal(payload.get("amount_minor"))
        amount = minor / Decimal(100) if minor is not None else None
    missing = [
        name
        for name, value in (
            ("card_id", card_id),
            ("cashbox_id", cashbox_id),
            ("expected_updated_at", expected_updated_at),
            ("expected_cashbox_updated_at", expected_cashbox_updated_at),
            ("payment_method", payment_method),
            ("amount", amount),
        )
        if not value
    ]
    if missing or payment_method not in {"cash", "cashless", "card"}:
        return {
            "ok": False,
            "error": {
                "code": "payment_preflight_failed",
                "message": "missing_or_invalid_payment_fields",
                "fields": missing
                + ([] if payment_method in {"cash", "cashless", "card"} else ["payment_method"]),
            },
        }

    order_read = await invoke("get_repair_order", {"card_id": card_id})
    cashbox_read = await invoke("get_cashbox", {"cashbox_id": cashbox_id, "transaction_limit": 10})
    if not bool(order_read.get("ok")) or not bool(cashbox_read.get("ok")):
        return {
            "ok": False,
            "error": {
                "code": "payment_preflight_read_failed",
                "order_ok": bool(order_read.get("ok")),
                "cashbox_ok": bool(cashbox_read.get("ok")),
            },
        }
    order_data = order_read.get("data") if isinstance(order_read.get("data"), dict) else {}
    repair_order = (
        order_data.get("repair_order") if isinstance(order_data.get("repair_order"), dict) else {}
    )
    card = order_data.get("card") if isinstance(order_data.get("card"), dict) else {}
    cashbox_data = cashbox_read.get("data") if isinstance(cashbox_read.get("data"), dict) else {}
    cashbox = cashbox_data.get("cashbox") if isinstance(cashbox_data.get("cashbox"), dict) else {}
    if attestation_run_id and not (
        _GATEWAY_ATTESTATION_RUN_RE.fullmatch(attestation_run_id)
        and str(card.get("title") or "").startswith(attestation_run_id)
        and str(cashbox.get("name") or "").startswith(f"{attestation_run_id}-")
        and str(payload.get("note") or "").startswith(attestation_run_id)
    ):
        return {
            "ok": False,
            "error": {
                "code": "payment_attestation_scope_invalid",
                "message": "attestation_card_cashbox_and_note_must_match_the_run",
            },
        }
    resolved_cashbox_method = repair_order_payment_method_from_cashbox_name(
        cashbox.get("name"),
        default=payment_method,
    )
    if resolved_cashbox_method != payment_method:
        return {
            "ok": False,
            "error": {
                "code": "payment_cashbox_method_mismatch",
                "message": "select_a_cashbox_matching_the_requested_payment_method",
                "requested_payment_method": payment_method,
                "cashbox_payment_method": resolved_cashbox_method,
            },
        }
    current_updated_at = str(card.get("updated_at") or "").strip()
    if not current_updated_at or current_updated_at != expected_updated_at:
        return {
            "ok": False,
            "error": {
                "code": "payment_revision_conflict",
                "message": "reread_the_repair_order_before_retry",
            },
        }
    current_cashbox_updated_at = str(cashbox.get("updated_at") or "").strip()
    if not current_cashbox_updated_at or current_cashbox_updated_at != expected_cashbox_updated_at:
        return {
            "ok": False,
            "error": {
                "code": "cashbox_update_conflict",
                "message": "reread_the_cashbox_before_retry",
            },
        }
    payment_summary = (
        repair_order.get("payment_summary")
        if isinstance(repair_order.get("payment_summary"), dict)
        else {}
    )
    due_key = "noncash_due" if payment_method == "cashless" else "cash_due"
    outstanding = _positive_decimal(payment_summary.get(due_key))
    if outstanding is None:
        return {
            "ok": False,
            "error": {"code": "payment_debt_unavailable", "field": due_key},
        }
    if amount > outstanding and payload.get("allow_overpayment") is not True:
        return {
            "ok": False,
            "error": {
                "code": "payment_overpayment_blocked",
                "amount": _decimal_text(amount),
                "outstanding": _decimal_text(outstanding),
            },
        }

    payment_id = f"agent-payment-{_request_fingerprint({'key': idempotency_key})[:16]}"
    payment: dict[str, Any] = {
        "id": payment_id,
        "amount": _decimal_text(amount),
        "note": str(payload.get("note") or "").strip(),
        "payment_method": payment_method,
        "cashbox_id": cashbox_id,
    }
    paid_at = str(payload.get("paid_at") or "").strip()
    if paid_at:
        payment["paid_at"] = paid_at
    write_result = await invoke(
        "update_repair_order",
        {
            "card_id": card_id,
            "repair_order": {"append_payment": payment},
            "expected_updated_at": expected_updated_at,
            "expected_cashbox_id": cashbox_id,
            "expected_cashbox_updated_at": expected_cashbox_updated_at,
            "attestation_run_id": attestation_run_id,
            "actor_name": actor,
        },
    )
    if not bool(write_result.get("ok")):
        return write_result

    order_readback = await invoke("get_repair_order", {"card_id": card_id})
    order_data = order_readback.get("data") or {}
    actual_payments = (order_data.get("repair_order") or {}).get("payments") or []
    matching = [p for p in actual_payments if isinstance(p, dict) and p.get("id") == payment_id]
    recorded_payment = matching[0] if len(matching) == 1 else None
    transaction_id = str((recorded_payment or {}).get("cash_transaction_id") or "").strip()
    final_cashbox_id = str((recorded_payment or {}).get("cashbox_id") or "").strip()
    final_payment_method = (
        str((recorded_payment or {}).get("payment_method") or "").strip().casefold()
    )
    cashbox_readback = await invoke(
        "get_cashbox",
        {"cashbox_id": cashbox_id, "transaction_id": transaction_id, "transaction_limit": 2},
    )
    cash_data = cashbox_readback.get("data") or {}
    cashbox_after = cash_data.get("cashbox") or {}
    rows = cash_data.get("transactions") or []
    checks = {
        "repair_order_reread": bool(order_readback.get("ok"))
        and (order_data.get("card") or {}).get("id") == card_id,
        "cashbox_reread": bool(cashbox_readback.get("ok")),
        "payment_id_present": recorded_payment is not None,
        "amount_exact": str((recorded_payment or {}).get("amount") or "") == _decimal_text(amount),
        "payment_method_exact": final_payment_method == payment_method,
        "cashbox_exact": final_cashbox_id == cashbox_id,
        "cash_transaction_linked": bool(transaction_id),
        "cash_journal_entry_present": bool(transaction_id)
        and cashbox_after.get("id") == cashbox_id
        and len(rows) == 1
        and isinstance(rows[0], dict)
        and rows[0].get("id") == transaction_id
        and rows[0].get("cashbox_id") == cashbox_id
        and rows[0].get("direction") == "income"
        and rows[0].get("amount_minor") == amount * 100,
        "cashbox_revision_changed": bool(cashbox_after.get("updated_at"))
        and cashbox_after["updated_at"] != expected_cashbox_updated_at,
    }
    return {
        "ok": all(checks.values()),
        "executor_applied": True,
        "data": {
            "card_id": card_id,
            "payment_id": payment_id,
            "cash_transaction_id": transaction_id or None,
            "amount": _decimal_text(amount),
            "payment_method": payment_method,
            "cashbox_id": cashbox_id,
            "outstanding_before": _decimal_text(outstanding),
        },
        "verification": checks,
        "error": None if all(checks.values()) else {"code": "payment_readback_failed"},
    }
