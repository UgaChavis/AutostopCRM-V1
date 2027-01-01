"""Detach the inputs consumed by payroll reads, under the service lock.

Card activity, attachments and unrelated settings are outside this read model.
Single-employee ledgers also omit rows known to belong to other employees.
The existing calculators own every financial rule.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..models import Card, normalize_text, parse_business_datetime
from ..repair_order import REPAIR_ORDER_STATUS_CLOSED, RepairOrder, RepairOrderRow
from .bundle_copy import detach

PAYROLL_READ_SETTING_KEYS = (
    "employees",
    "employee_shift_accruals",
    "employee_repair_order_accruals",
    "employee_salary_balance_resets",
)


@dataclass(frozen=True, slots=True)
class PayrollReadOrder:
    number: str
    status: str
    closed_at: str
    vehicle: str
    payroll_postings: list[dict[str, Any]]
    works: list[RepairOrderRow]
    materials: list[RepairOrderRow]


@dataclass(frozen=True, slots=True)
class PayrollReadCard:
    id: str
    vehicle: str
    repair_order: PayrollReadOrder


@dataclass(frozen=True, slots=True)
class SalaryReportLine:
    snapshot: dict[str, Any]
    posting: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class SalaryReportCard:
    id: str
    number: str
    closed_at: str
    vehicle: str
    license_plate: str
    registration_plate: str
    works: list[SalaryReportLine]
    materials: list[SalaryReportLine]


@dataclass(frozen=True, slots=True)
class SalaryLedgerOrder:
    number: str
    status: str
    closed_at: str
    vehicle: str
    license_plate: str
    works: list[dict[str, Any]]
    materials: list[dict[str, Any]]
    payroll_postings: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class SalaryLedgerCard:
    id: str
    vehicle: str
    display_vehicle: str
    registration_plate: str
    repair_order: SalaryLedgerOrder


@dataclass(frozen=True, slots=True)
class SalaryBalanceReadTransaction:
    employee_id: str
    transaction_kind: str
    amount_minor: int
    created_at: str


def _employee_list_order(order: RepairOrder, memo: dict[int, Any]) -> PayrollReadOrder:
    # Both calculators use the posted journal when present. Only closed legacy
    # orders contribute line accruals. Leave malformed and non-model rows to
    # the existing calculators, which own all normalization and payment rules.
    legacy = not order.payroll_postings and order.status == REPAIR_ORDER_STATUS_CLOSED
    return PayrollReadOrder(
        number=order.number,
        status=order.status,
        closed_at=order.closed_at,
        vehicle=order.vehicle,
        payroll_postings=detach(order.payroll_postings, memo),
        works=[
            detach(row, memo)
            for row in order.works
            if type(row) is not RepairOrderRow or row.salary_accrued_at != ""
        ]
        if legacy
        else [],
        materials=[
            detach(row, memo)
            for row in order.materials
            if type(row) is not RepairOrderRow or row.material_salary_accrued_at != ""
        ]
        if legacy
        else [],
    )


def detach_employee_list_inputs(bundle: dict[str, Any]) -> dict[str, Any]:
    """Copy one consistent payroll projection; the caller must hold its store lock."""
    memo: dict[int, Any] = {}
    return {
        "settings": {
            key: detach(bundle["settings"].get(key), memo) for key in PAYROLL_READ_SETTING_KEYS
        },
        "cards": [
            PayrollReadCard(card.id, card.vehicle, _employee_list_order(card.repair_order, memo))
            for card in bundle["cards"]
        ],
        # The balance-only calculator omits cashbox labels and receipt revisions.
        # Keep every transaction and every amount; only unused presentation fields
        # are excluded. Do not use this projection for the detailed salary ledger.
        "cashboxes": [],
        "cash_transactions": [
            SalaryBalanceReadTransaction(
                item.employee_id, item.transaction_kind, item.amount_minor, item.created_at
            )
            for item in bundle["cash_transactions"]
        ],
    }


def detach_salary_ledger_inputs(
    bundle: dict[str, Any],
    *,
    employee_id: str,
    revision_employee: dict[str, Any] | None = None,
    revision_shifts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Keep every order source used by this employee's ledger and its revision."""
    snapshot = detach(
        {
            "cashboxes": bundle["cashboxes"],
            "cash_transactions": [
                item for item in bundle["cash_transactions"] if item.employee_id == employee_id
            ],
            "revision_employee": revision_employee,
            "revision_shifts": revision_shifts,
        },
        {},
    )
    snapshot["cards"] = detach_salary_ledger_cards(bundle["cards"], employee_id=employee_id)
    return snapshot


def detach_salary_ledger_cards(
    cards: Iterable[Card], *, employee_id: str | None = None
) -> list[SalaryLedgerCard]:
    """Copy order rows, postings and vehicle labels for payroll calculations."""
    results = []
    for card in cards:
        order = card.repair_order
        postings = detach(order.payroll_postings, {})
        results.append(
            SalaryLedgerCard(
                id=card.id,
                vehicle=card.vehicle,
                display_vehicle=card.vehicle_display(),
                registration_plate=card.vehicle_profile.registration_plate,
                repair_order=SalaryLedgerOrder(
                    number=order.number,
                    status=order.status,
                    closed_at=order.closed_at,
                    vehicle=order.vehicle,
                    license_plate=order.license_plate,
                    works=[]
                    if postings
                    else _salary_rows_snapshot(order.works, employee_id=employee_id),
                    materials=[]
                    if postings
                    else _salary_rows_snapshot(order.materials, employee_id=employee_id),
                    payroll_postings=postings,
                ),
            )
        )
    return results


def detach_salary_report_cards(
    cards: Iterable[Card], *, employee_id: str, period_start: datetime, period_end: datetime
) -> list[SalaryReportCard]:
    """Keep the original bill details and group corrections by posting time."""
    results: list[SalaryReportCard] = []
    for card in cards:
        order = card.repair_order
        if any(p.get("kind") == "reversal" for p in order.payroll_postings):
            results.extend(_corrected_order_rows(card, employee_id, period_start, period_end))
            continue
        if order.status != REPAIR_ORDER_STATUS_CLOSED:
            continue
        closed_at = parse_business_datetime(order.closed_at)
        if closed_at is None or not period_start <= closed_at < period_end:
            continue
        results.append(
            SalaryReportCard(
                id=card.id,
                number=order.number,
                closed_at=order.closed_at,
                vehicle=order.vehicle or card.vehicle_display(),
                license_plate=order.license_plate,
                registration_plate=card.vehicle_profile.registration_plate,
                works=[SalaryReportLine(row) for row in _salary_rows_snapshot(order.works)],
                materials=[SalaryReportLine(row) for row in _salary_rows_snapshot(order.materials)],
            )
        )
    return results


def _corrected_order_rows(
    card: Card, employee_id: str, period_start: datetime, period_end: datetime
) -> Iterable[SalaryReportCard]:
    # Posting amounts are authoritative. Quantity and unit prices are only
    # available in the immutable cycle, never infer them from the edited bill.
    order = card.repair_order
    groups: dict[tuple[str, datetime, str], list[dict[str, Any]]] = {}
    for post in order.payroll_postings:
        if (
            post.get("posting_type") == "repair_order"
            or normalize_text(post.get("employee_id"), default="", limit=64) != employee_id
        ):
            continue
        instant = parse_business_datetime(post.get("created_at"))
        if instant is None or not period_start <= instant < period_end:
            continue
        key = (post.get("cycle_id") or "", instant, post.get("kind") or "")
        groups.setdefault(key, []).append(post)
    if not groups:
        return
    snapshots = {c.get("id"): c.get("snapshot") or {} for c in order.cycles}
    for (cycle_id, instant, _), posts in groups.items():
        snapshot = snapshots.get(cycle_id) or {}
        if not isinstance(snapshot, dict):
            snapshot = {}
        lines = {
            (kind, row["id"]): row
            for kind in ("work", "material")
            for row in snapshot.get(kind + "s") or ()
            if isinstance(row, dict) and row.get("id")
        }
        works: list[SalaryReportLine] = []
        materials: list[SalaryReportLine] = []
        for post in posts:
            kind = post.get("posting_type") or "work"
            row = lines.get((kind, post.get("row_id")), {})
            target = materials if kind == "material" else works
            target.append(SalaryReportLine(detach(row, {}), detach(post, {})))
        yield SalaryReportCard(
            id=card.id,
            number=posts[0].get("repair_order_number") or order.number,
            closed_at=instant.isoformat(),
            vehicle=snapshot.get("vehicle") or order.vehicle or card.vehicle_display(),
            license_plate=snapshot.get("license_plate") or order.license_plate,
            registration_plate=card.vehicle_profile.registration_plate,
            works=works,
            materials=materials,
        )


def _salary_rows_snapshot(
    rows: Iterable[RepairOrderRow], *, employee_id: str | None = None
) -> list[dict[str, Any]]:
    # Keep both the current and historical assignments as candidates. The
    # ledger still resolves precedence. Legacy dictionaries go through intact.
    result = []
    for row in rows:
        if not isinstance(row, RepairOrderRow):
            result.append(detach(row, {}))
            continue
        if (
            employee_id is not None
            and employee_id
            not in (
                row.executor_id,
                row.work_executor_id_snapshot,
                row.material_executor_id_snapshot,
            )
            and row.has_normalized_salary_fields()
        ):
            continue
        result.append(row.to_dict())
    return result
