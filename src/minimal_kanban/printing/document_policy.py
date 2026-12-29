from __future__ import annotations

from ..models import Card
from ..repair_order import RepairOrder
from .errors import PrintModuleError
from .manual_documents import _normalize_text
from .models import InspectionSheetFormData

LOCKED_TEMPLATE_DOCUMENT_TYPES = frozenset(
    {
        "completion_act",
        "technical_repair_order",
    }
)


def is_template_locked(document_type: str) -> bool:
    return document_type in LOCKED_TEMPLATE_DOCUMENT_TYPES


def require_template_unlocked(document_type: str) -> None:
    if not is_template_locked(document_type):
        return
    if document_type == "completion_act":
        code = "completion_act_template_locked"
        message = "Для акта используется только встроенный стандартный шаблон."
    else:
        code = "technical_repair_order_template_locked"
        message = "Для технического заказ-наряда используется только встроенный шаблон."
    raise PrintModuleError(code, message, status_code=409)


def missing_document_fields(
    document_type: str,
    *,
    card: Card,
    order: RepairOrder,
    inspection_form: InspectionSheetFormData,
    has_works: bool,
    has_materials: bool,
) -> list[str]:
    """Return missing fields in display order, using the inspection draft only for its sheet."""
    if document_type == "inspection_sheet":
        fields = ("client", "vehicle", "complaint_summary", "findings", "recommendations")
        return [name for name in fields if not _normalize_text(getattr(inspection_form, name))]

    missing: list[str] = []
    if document_type != "technical_repair_order" and not _normalize_text(order.client):
        missing.append("client")
    if document_type in {"invoice_factura", "upd"}:
        if not has_works and not has_materials:
            missing.append("line_items")
        return missing

    if document_type != "technical_repair_order" and not _normalize_text(order.phone):
        missing.append("phone")
    if document_type != "parts_sale":
        if not _normalize_text(order.vehicle or card.vehicle_display()):
            missing.append("vehicle")
        if not _normalize_text(order.vin):
            missing.append("vin")
    if document_type in {"repair_order", "invoice", "completion_act"}:
        if not has_works:
            missing.append("works")
        if not has_materials:
            missing.append("materials")
    elif document_type == "parts_sale" and not has_materials:
        missing.append("materials")
    return missing
