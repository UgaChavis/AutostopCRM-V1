"""Format and sort monthly payroll rows after the accrual calculation."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from decimal import Decimal
from functools import lru_cache
from typing import Any


def payroll_summary_rows(
    summaries: Iterable[dict[str, Any]],
    *,
    parse_decimal: Callable[[Any], Decimal],
    format_decimal: Callable[[Decimal], str],
) -> list[dict[str, Any]]:
    summary_rows: list[dict[str, Any]] = []
    for item in summaries:
        base_salary = parse_decimal(item["base_salary"])
        base_salary_accrued_total = item["base_salary_accrued_total"]
        shift_accrued_total = item["shift_accrued_total"]
        works_total = item["works_total"]
        work_accrued_total = item["work_accrued_total"]
        materials_total = item["materials_total"]
        materials_cost_total = item["materials_cost_total"]
        materials_profit_total = item["materials_profit_total"]
        materials_accrued_total = item["materials_accrued_total"]
        repair_order_accrued_total = item.get("repair_order_accrued_total", Decimal("0"))
        accrued_total = (
            base_salary_accrued_total
            + shift_accrued_total
            + work_accrued_total
            + materials_accrued_total
            + repair_order_accrued_total
        )
        formatted_total = format_decimal(accrued_total)
        summary_rows.append(
            {
                "employee_id": item["employee_id"],
                "employee_name": item["employee_name"],
                "position": item["position"],
                "salary_mode": item["salary_mode"],
                "work_percent": item["work_percent"],
                "material_percent": item["material_percent"],
                "repair_order_percent": item.get("repair_order_percent", "0"),
                "base_salary": format_decimal(base_salary),
                "base_salary_accruals_count": item["base_salary_accruals_count"],
                "base_salary_accrued_total": format_decimal(base_salary_accrued_total),
                "shift_accruals_count": item["shift_accruals_count"],
                "shift_accrued_total": format_decimal(shift_accrued_total),
                "works_count": item["works_count"],
                "works_total": format_decimal(works_total),
                "work_accrued_total": format_decimal(work_accrued_total),
                "materials_count": item["materials_count"],
                "materials_total": format_decimal(materials_total),
                "materials_cost_total": format_decimal(materials_cost_total),
                "materials_profit_total": format_decimal(materials_profit_total),
                "materials_accrued_total": format_decimal(materials_accrued_total),
                "repair_order_accruals_count": item.get("repair_order_accruals_count", 0),
                "repair_order_accrual_reversals_count": item.get(
                    "repair_order_accrual_reversals_count", 0
                ),
                "repair_order_accrued_total": format_decimal(repair_order_accrued_total),
                "accrued_total": formatted_total,
                "total_salary": formatted_total,
            }
        )
    summary_rows.sort(
        key=lambda item: (Decimal(item["total_salary"] or "0"), item["employee_name"]),
        reverse=True,
    )
    return summary_rows


def payroll_detail_rows(
    rows: Iterable[dict[str, Any]],
    *,
    format_decimal: Callable[[Decimal], str],
    sortable_datetime: Callable[[str], str],
) -> list[dict[str, Any]]:
    detail_rows: list[dict[str, Any]] = []
    for item in rows:
        detail_rows.append(
            {
                "row_type": item["row_type"],
                "type_label": item["type_label"],
                "employee_id": item["employee_id"],
                "employee_name": item["employee_name"],
                "closed_at": item["closed_at"],
                "repair_order_number": item["repair_order_number"],
                "card_id": item["card_id"],
                "vehicle": item["vehicle"],
                "works_count": item["works_count"],
                "work_total": format_decimal(item["work_total"]),
                "materials_count": item["materials_count"],
                "material_name": item["material_name"],
                "material_total": format_decimal(item["material_total"]),
                "material_cost_total": format_decimal(item["material_cost_total"]),
                "material_profit": format_decimal(item["material_profit"]),
                "material_percent": item["material_percent"],
                "salary_amount": format_decimal(item["salary_amount"]),
                "base_amount": format_decimal(item.get("base_amount", Decimal("0"))),
                "repair_order_percent": item.get("repair_order_percent", ""),
                "accrual_id": item.get("accrual_id", ""),
                "related_accrual_id": item.get("related_accrual_id", ""),
            }
        )
    # A report can have many employees or order lines sharing one local minute.
    sort_time = lru_cache(maxsize=128)(sortable_datetime)
    detail_rows.sort(
        key=lambda item: (
            sort_time(item["closed_at"]),
            item["repair_order_number"],
            item["vehicle"],
            item["row_type"],
            item.get("material_name") or "",
        ),
        reverse=True,
    )
    return detail_rows
