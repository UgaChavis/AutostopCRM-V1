from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from ..models import CARD_CREATE_RECEIPTS_SETTING, CASH_REGISTRATION_SEQUENCE_SETTING

_TECHNICAL_ID_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
_INTERNAL_SETTING_KEYS = frozenset(
    {
        "_cashbox_notification_seen_by_users",
        CASH_REGISTRATION_SEQUENCE_SETTING,
        CARD_CREATE_RECEIPTS_SETTING,
    }
)
OPERATOR_USER_PROJECTION_VERSION = "2"
_SOURCE_DIGEST_CACHE_MAX_ENTRIES = 8192
_SOURCE_DIGEST_CACHE_MAX_CHARS = 512
SourceKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class ProjectedEntity:
    """PII-free durable fingerprint for one CRM business entity."""

    entity_type: str
    entity_id: str
    digest: str
    routing_digest: str
    lifecycle: str


@dataclass(frozen=True, slots=True)
class ProjectedChange:
    entity_type: str
    entity_id: str
    change_type: str
    tombstone: bool

    @property
    def action(self) -> str:
        suffix = {
            "create": "created",
            "update": "updated",
            "move": "moved",
            "archive": "archived",
            "restore": "restored",
            "delete": "deleted",
        }[self.change_type]
        return f"{self.entity_type}_{suffix}"


def _mapping(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _items(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


# Reuse the stored projection format across rows. The encoder retains no row data.
_PROJECTION_JSON = json.JSONEncoder(
    ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
)


def _digest(value: object) -> str:
    payload = _PROJECTION_JSON.encode(value).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@lru_cache(maxsize=_SOURCE_DIGEST_CACHE_MAX_ENTRIES)
def _cached_source_digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _source_digest(*values: object, cacheable: bool = True) -> str:
    payload = "\x1f".join(str(value or "") for value in values)
    if cacheable and len(payload) <= _SOURCE_DIGEST_CACHE_MAX_CHARS:
        return _cached_source_digest(payload)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_EMPTY_ROUTING_DIGEST = _digest({})


@lru_cache(maxsize=64)
def _index_routing_digest(index: int) -> str:
    # Cache only list offsets, never entity content or identifiers.
    return _digest({"index": index})


def _selected(sources: set[SourceKey] | None, source_type: str, source_id: str) -> bool:
    return sources is None or (source_type, source_id) in sources


def _technical_id(value: object, *, fallback: str = "") -> str:
    raw = str(value or fallback or "").strip()
    if _TECHNICAL_ID_PATTERN.fullmatch(raw):
        return raw
    if not raw:
        return ""
    return f"ref-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:24]}"


def _without(payload: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    if type(payload) is dict and all(type(key) is str for key in payload):
        content = payload.copy()
        for key in keys:
            content.pop(key, None)
        return content
    excluded = set(keys)
    return {str(key): value for key, value in payload.items() if key not in excluded}


def _lifecycle(payload: Mapping[str, Any], *, removed_field: str = "") -> str:
    if removed_field and bool(payload.get(removed_field)):
        return "removed"
    if bool(payload.get("archived")):
        return "archived"
    return "active"


def _meaningful(value: object) -> bool:
    if value is None or type(value) in (str, int, float, bool):
        return bool(value)
    if isinstance(value, Mapping):
        return any(
            _meaningful(item)
            for key, item in value.items()
            if key not in {"status", "payment_method"}
        )
    if isinstance(value, (list, tuple)):
        return any(_meaningful(item) for item in value)
    return value not in {None, "", False, 0}


def _add(
    projected: dict[tuple[str, str], ProjectedEntity],
    *,
    entity_type: str,
    entity_id: object,
    content: object,
    routing_digest: str = _EMPTY_ROUTING_DIGEST,
    lifecycle: str = "active",
) -> None:
    technical_id = _technical_id(entity_id)
    if not technical_id:
        return
    key = (entity_type, technical_id)
    projected[key] = ProjectedEntity(
        entity_type=entity_type,
        entity_id=technical_id,
        digest=_digest(content),
        routing_digest=routing_digest,
        lifecycle=lifecycle if lifecycle in {"active", "archived", "removed"} else "active",
    )


def _project_card(
    projected: dict[tuple[str, str], ProjectedEntity],
    card: Mapping[str, Any],
    *,
    sources: set[SourceKey] | None,
) -> None:
    card_id = _technical_id(card.get("id"))
    if not card_id or not _selected(sources, "card", card_id):
        return
    _add(
        projected,
        entity_type="card",
        entity_id=card_id,
        content=_without(
            card,
            "repair_order",
            "attachments",
            "vehicle_profile",
            "column",
            "position",
            "archived",
            "updated_at",
        ),
        routing_digest=_digest({"column": card.get("column"), "position": card.get("position")}),
        lifecycle=_lifecycle(card),
    )

    vehicle_profile = _mapping(card.get("vehicle_profile"))
    if _meaningful(vehicle_profile):
        _add(
            projected,
            entity_type="vehicle_profile",
            entity_id=card_id,
            content=vehicle_profile,
        )

    repair_order = _mapping(card.get("repair_order"))
    if _meaningful(repair_order):
        _add(
            projected,
            entity_type="repair_order",
            entity_id=card_id,
            content=_without(
                repair_order,
                "works",
                "materials",
                "payments",
                "cycles",
                "payroll_postings",
            ),
        )
        for index, work in enumerate(_items(repair_order.get("works"))):
            work_id = _technical_id(work.get("id"), fallback=f"work-{index}")
            _add(
                projected,
                entity_type="repair_order_work",
                entity_id=f"{card_id}:work:{work_id}",
                content=work,
                routing_digest=_index_routing_digest(index),
            )
        for index, material in enumerate(_items(repair_order.get("materials"))):
            material_id = _technical_id(material.get("id"), fallback=f"material-{index}")
            _add(
                projected,
                entity_type="repair_order_material",
                entity_id=f"{card_id}:material:{material_id}",
                content=material,
                routing_digest=_index_routing_digest(index),
            )
        for index, cycle in enumerate(_items(repair_order.get("cycles"))):
            cycle_id = _technical_id(cycle.get("id"), fallback=f"cycle-{index}")
            _add(
                projected,
                entity_type="repair_order_cycle",
                entity_id=f"{card_id}:cycle:{cycle_id}",
                content=cycle,
                routing_digest=_index_routing_digest(index),
            )
        for index, posting in enumerate(_items(repair_order.get("payroll_postings"))):
            posting_id = _technical_id(posting.get("id"), fallback=f"posting-{index}")
            _add(
                projected,
                entity_type="repair_order_payroll_posting",
                entity_id=f"{card_id}:payroll:{posting_id}",
                content=posting,
                routing_digest=_index_routing_digest(index),
            )
        for index, payment in enumerate(_items(repair_order.get("payments"))):
            payment_id = _technical_id(payment.get("id"), fallback=f"payment-{index}")
            _add(
                projected,
                entity_type="repair_order_payment",
                entity_id=f"{card_id}:payment:{payment_id}",
                content=payment,
                routing_digest=_index_routing_digest(index),
            )

    for index, attachment in enumerate(_items(card.get("attachments"))):
        attachment_id = _technical_id(attachment.get("id"), fallback=f"attachment-{index}")
        _add(
            projected,
            entity_type="attachment",
            entity_id=f"{card_id}:attachment:{attachment_id}",
            content=_without(attachment, "removed"),
            routing_digest=_index_routing_digest(index),
            lifecycle=_lifecycle(attachment, removed_field="removed"),
        )


def _project_client(
    projected: dict[tuple[str, str], ProjectedEntity],
    client: Mapping[str, Any],
    *,
    sources: set[SourceKey] | None,
) -> None:
    client_id = _technical_id(client.get("id"))
    if not client_id or not _selected(sources, "client", client_id):
        return
    _add(
        projected,
        entity_type="client",
        entity_id=client_id,
        content=_without(client, "vehicles", "deleted_vehicle_keys", "updated_at"),
    )
    for index, vehicle in enumerate(_items(client.get("vehicles"))):
        vehicle_id = _technical_id(vehicle.get("id"), fallback=f"vehicle-{index}")
        _add(
            projected,
            entity_type="client_vehicle",
            entity_id=f"{client_id}:vehicle:{vehicle_id}",
            content=vehicle,
            routing_digest=_index_routing_digest(index),
        )


def _project_collection(
    projected: dict[tuple[str, str], ProjectedEntity],
    state: Mapping[str, Any],
    *,
    key: str,
    entity_type: str,
    routing_fields: tuple[str, ...] = (),
    sources: set[SourceKey] | None = None,
) -> None:
    if sources is not None and not any(
        source_type == entity_type for source_type, _source_id in sources
    ):
        return
    for index, item in enumerate(_items(state.get(key))):
        entity_id = _technical_id(item.get("id"), fallback=f"{entity_type}-{index}")
        if not _selected(sources, entity_type, entity_id):
            continue
        content = _without(item, *routing_fields, "updated_at")
        _add(
            projected,
            entity_type=entity_type,
            entity_id=entity_id,
            content=content,
            routing_digest=(
                _digest({field: item.get(field) for field in routing_fields})
                if routing_fields
                else _EMPTY_ROUTING_DIGEST
            ),
            lifecycle=_lifecycle(item),
        )


_SETTING_COLLECTIONS = {
    "employees": "employee",
    "employee_shift_accruals": "employee_shift_accrual",
    "employee_repair_order_accruals": "employee_repair_order_accrual",
    "employee_salary_balance_resets": "employee_salary_balance_reset",
}


def _board_settings(settings: Mapping[str, Any]) -> dict[str, Any]:
    return _without(
        settings,
        *_SETTING_COLLECTIONS,
        "ready_column_id",
        "telegram_agent_behavior",
        *_INTERNAL_SETTING_KEYS,
    )


def matches_legacy_receipt_settings(state: object, previous: ProjectedEntity | None) -> bool:
    """Recognize the old projection only if its complete content still matches."""
    settings = _mapping(_mapping(state).get("settings"))
    if previous is None or CARD_CREATE_RECEIPTS_SETTING not in settings:
        return False
    legacy = _board_settings(settings)
    legacy[CARD_CREATE_RECEIPTS_SETTING] = settings[CARD_CREATE_RECEIPTS_SETTING]
    return previous.digest == _digest(legacy)


def _project_settings(
    projected: dict[tuple[str, str], ProjectedEntity],
    settings: Mapping[str, Any],
    *,
    sources: set[SourceKey] | None,
) -> None:
    for setting_key, entity_type in _SETTING_COLLECTIONS.items():
        for index, item in enumerate(_items(settings.get(setting_key))):
            entity_id = _technical_id(item.get("id"), fallback=f"{entity_type}-{index}")
            if not _selected(sources, entity_type, entity_id):
                continue
            _add(
                projected,
                entity_type=entity_type,
                entity_id=entity_id,
                content=_without(item, "updated_at"),
                routing_digest=_index_routing_digest(index),
            )
    if _selected(sources, "board_settings", "board"):
        _add(
            projected,
            entity_type="board_settings",
            entity_id="board",
            content=_board_settings(settings),
        )


def project_crm_state(
    state: Mapping[str, Any] | object,
    *,
    sources: set[SourceKey] | None = None,
    card_cache: dict | None = None,
) -> dict[tuple[str, str], ProjectedEntity]:
    """Project all durable state entities to technical ids and irreversible digests."""

    source = state if isinstance(state, Mapping) else {}
    projected: dict[tuple[str, str], ProjectedEntity] = {}
    _project_collection(
        projected,
        source,
        key="columns",
        entity_type="column",
        routing_fields=("position",),
        sources=sources,
    )
    if sources is None or any(source_type == "card" for source_type, _source_id in sources):
        for card in _items(source.get("cards")):
            if card_cache is None:
                _project_card(projected, card, sources=sources)
            else:
                _project_cached_card(projected, card, sources=sources, cache=card_cache)
    if card_cache is not None:
        live_ids = {_technical_id(card.get("id")) for card in _items(source.get("cards"))}
        for card_id in card_cache.keys() - live_ids:
            del card_cache[card_id]
    if sources is None or any(source_type == "client" for source_type, _source_id in sources):
        for client in _items(source.get("clients")):
            _project_client(projected, client, sources=sources)
    _project_collection(
        projected,
        source,
        key="stickies",
        entity_type="sticky",
        routing_fields=("x", "y"),
        sources=sources,
    )
    _project_collection(
        projected,
        source,
        key="cashboxes",
        entity_type="cashbox",
        routing_fields=("order",),
        sources=sources,
    )
    _project_collection(
        projected,
        source,
        key="cash_transactions",
        entity_type="cash_transaction",
        sources=sources,
    )
    _project_collection(
        projected,
        source,
        key="inventory_items",
        entity_type="inventory_item",
        sources=sources,
    )
    _project_collection(
        projected,
        source,
        key="inventory_movements",
        entity_type="inventory_movement",
        sources=sources,
    )
    _project_settings(projected, _mapping(source.get("settings")), sources=sources)
    return projected


def _project_cached_card(projected: dict, card: dict, *, sources: set | None, cache: dict) -> None:
    """Cache only immutable JsonStore payloads, retaining their strong references."""
    card_id = _technical_id(card.get("id"))
    if not card_id or not _selected(sources, "card", card_id):
        return
    cached = cache.get(card_id)
    previous, entities = cached if cached is not None else ({}, {})
    if (
        cached is not None
        and previous.keys() == card.keys()
        and all(
            previous[key] is value
            for key, value in card.items()
            if key not in {"column", "position"}
        )
    ):
        entities = dict(entities)
        key = ("card", card_id)
        entities[key] = replace(
            entities[key],
            routing_digest=_digest(
                {"column": card.get("column"), "position": card.get("position")}
            ),
        )
    else:
        entities = {}
        _project_card(entities, card, sources=None)
    cache[card_id] = (card, entities)
    projected.update(entities)


def cached_crm_source_signatures(state: Mapping[str, Any], cache: dict) -> dict[SourceKey, str]:
    """Reuse signatures only for immutable storage payloads owned by JsonStore.

    This is not a revision-only shortcut: replacement payloads (including an
    external state reload with unchanged timestamps) are always recomputed.
    References are retained, so recycled Python ids cannot produce a false hit.
    """
    subset = {"settings": state.get("settings", {})}
    retained = {}
    signatures = {}
    for name in (
        "columns",
        "cards",
        "clients",
        "stickies",
        "cashboxes",
        "cash_transactions",
        "inventory_items",
        "inventory_movements",
    ):
        pending = []
        previous_items = cache.get(name, {})
        retained_items = retained[name] = {}
        for item in _items(state.get(name)):
            identity = id(item)
            old = previous_items.get(identity)
            if old is not None and old[0] is item:
                signatures[old[1]] = old[2]
                retained_items[identity] = old
            else:
                pending.append(item)
        subset[name] = pending
    fresh = project_crm_source_signatures(subset)
    signatures.update(fresh)
    entity_types = {
        "columns": "column",
        "cards": "card",
        "clients": "client",
        "stickies": "sticky",
        "cashboxes": "cashbox",
        "cash_transactions": "cash_transaction",
        "inventory_items": "inventory_item",
        "inventory_movements": "inventory_movement",
    }
    for name, entity_type in entity_types.items():
        for item in subset[name]:
            entity_id = str(item.get("id", ""))
            key = (entity_type, entity_id)
            if entity_id and key in fresh:
                retained[name][id(item)] = (item, key, fresh[key])
    cache.clear()
    cache.update(retained)
    return signatures


def project_crm_source_signatures(state: Mapping[str, Any] | object) -> dict[SourceKey, str]:
    """Return cheap mutation signatures used to limit normal commit projection work."""

    source = state if isinstance(state, Mapping) else {}
    signatures: dict[SourceKey, str] = {}
    for key, entity_type in (
        ("columns", "column"),
        ("stickies", "sticky"),
        ("cashboxes", "cashbox"),
        ("cash_transactions", "cash_transaction"),
        ("inventory_items", "inventory_item"),
        ("inventory_movements", "inventory_movement"),
    ):
        for index, item in enumerate(_items(source.get(key))):
            entity_id = _technical_id(item.get("id"), fallback=f"{entity_type}-{index}")
            if entity_type == "cash_transaction":
                # Audit repairs can change a note or kind without a new timestamp.
                # Keep movement content out of the shared string cache.
                signatures[(entity_type, entity_id)] = _digest(item)
                continue
            signatures[(entity_type, entity_id)] = _source_digest(
                item.get("updated_at"),
                item.get("created_at"),
                item.get("archived"),
                item.get("removed"),
                item.get("position"),
                item.get("order"),
                item.get("x"),
                item.get("y"),
                item.get("status"),
                item.get("cancelled_at"),
                item.get("is_cancelled"),
            )
    for card in _items(source.get("cards")):
        card_id = _technical_id(card.get("id"))
        if not card_id:
            continue
        repair_order = _mapping(card.get("repair_order"))
        attachments = _items(card.get("attachments"))
        signatures[("card", card_id)] = _source_digest(
            card.get("updated_at"),
            card.get("notification_updated_at"),
            card.get("column"),
            card.get("position"),
            card.get("archived"),
            card.get("is_unread"),
            _source_digest(
                *(
                    f"{key}:{value}"
                    for key, value in sorted(_mapping(card.get("seen_by_users")).items())
                ),
                cacheable=False,
            ),
            _digest(
                [
                    {
                        "content": _without(attachment, "removed"),
                        "routing": {"index": index},
                        "lifecycle": _lifecycle(attachment, removed_field="removed"),
                    }
                    for index, attachment in enumerate(attachments)
                ]
            ),
            len(_items(repair_order.get("works"))),
            len(_items(repair_order.get("materials"))),
            len(_items(repair_order.get("payments"))),
            repair_order.get("number"),
            repair_order.get("status"),
        )
    for client in _items(source.get("clients")):
        client_id = _technical_id(client.get("id"))
        if not client_id:
            continue
        vehicles = _items(client.get("vehicles"))
        signatures[("client", client_id)] = _source_digest(
            client.get("updated_at"),
            len(vehicles),
            ",".join(_technical_id(item.get("id")) for item in vehicles),
        )
    settings = _mapping(source.get("settings"))
    for setting_key, entity_type in (
        ("employees", "employee"),
        ("employee_shift_accruals", "employee_shift_accrual"),
        ("employee_repair_order_accruals", "employee_repair_order_accrual"),
    ):
        for index, item in enumerate(_items(settings.get(setting_key))):
            entity_id = _technical_id(item.get("id"), fallback=f"{entity_type}-{index}")
            signatures[(entity_type, entity_id)] = _source_digest(
                item.get("updated_at"),
                item.get("created_at"),
                item.get("is_active"),
                item.get("status"),
            )
    for index, item in enumerate(_items(settings.get("employee_salary_balance_resets"))):
        entity_type = "employee_salary_balance_reset"
        entity_id = _technical_id(item.get("id"), fallback=f"{entity_type}-{index}")
        signatures[(entity_type, entity_id)] = _source_digest(
            item.get("created_at"),
            item.get("employee_id"),
            item.get("employee_name"),
            item.get("amount_minor"),
            item.get("balance_before_minor"),
            item.get("balance_after_minor"),
            item.get("ledger_revision_before"),
            item.get("request_fingerprint"),
            item.get("idempotency_key"),
            item.get("actor_name"),
            item.get("source"),
            cacheable=False,
        )
    signatures[("board_settings", "board")] = _digest(_board_settings(settings))
    return signatures


def project_shared_files(files: object) -> dict[tuple[str, str], ProjectedEntity]:
    """Project the shared-file index without retaining names or file content."""

    projected: dict[tuple[str, str], ProjectedEntity] = {}
    source = {"shared_files": files if isinstance(files, list) else []}
    _project_collection(
        projected,
        source,
        key="shared_files",
        entity_type="shared_file",
        routing_fields=("x", "y"),
    )
    return projected


def project_operator_users(state: object) -> dict[tuple[str, str], ProjectedEntity]:
    """Project operator accounts while hashing usernames and excluding sessions."""

    source = state if isinstance(state, Mapping) else {}
    projected: dict[tuple[str, str], ProjectedEntity] = {}
    for index, user in enumerate(_items(source.get("users"))):
        username = str(user.get("username") or f"operator-{index}").strip()
        entity_id = f"operator-{hashlib.sha256(username.encode('utf-8')).hexdigest()[:24]}"
        _add(
            projected,
            entity_type="operator_user",
            entity_id=entity_id,
            content={
                "created_at": user.get("created_at"),
                "employee_id": user.get("employee_id"),
                "permissions": user.get("permissions"),
                "role": user.get("role"),
            },
            routing_digest=_digest({"role": user.get("role")}),
        )
    return projected


def project_print_module(
    *,
    settings: object,
    templates: object,
    inspection_sheet_forms: object,
    completion_act_forms: object = None,
) -> dict[tuple[str, str], ProjectedEntity]:
    """Project durable print configuration and drafts without retaining their content."""

    projected: dict[tuple[str, str], ProjectedEntity] = {}
    settings_payload = _mapping(settings)
    _add(
        projected,
        entity_type="print_settings",
        entity_id="print-module",
        content=settings_payload,
    )
    for index, template in enumerate(_items(templates)):
        template_id = _technical_id(template.get("id"), fallback=f"print-template-{index}")
        _add(
            projected,
            entity_type="print_template",
            entity_id=template_id,
            content=_without(template, "updated_at"),
            routing_digest=_digest({"document_type": template.get("document_type")}),
        )
    forms = inspection_sheet_forms if isinstance(inspection_sheet_forms, Mapping) else {}
    for raw_card_id, raw_form in forms.items():
        if not isinstance(raw_form, Mapping):
            continue
        _add(
            projected,
            entity_type="inspection_sheet_form",
            entity_id=raw_card_id,
            content=_without(raw_form, "updated_at"),
        )
    completion_forms = completion_act_forms if isinstance(completion_act_forms, Mapping) else {}
    for raw_cycle_key, raw_form in completion_forms.items():
        if not isinstance(raw_form, Mapping):
            continue
        _add(
            projected,
            entity_type="completion_act_form",
            entity_id=raw_cycle_key,
            content={
                "version": raw_form.get("version"),
                "source_fingerprint": raw_form.get("source_fingerprint"),
                "draft_digest": _digest(_mapping(raw_form.get("overrides"))),
                "operation": raw_form.get("operation"),
                "deleted": bool(raw_form.get("deleted")),
            },
            lifecycle="removed" if bool(raw_form.get("deleted")) else "active",
        )
    return projected


def changed_projection_keys(
    previous: Mapping[SourceKey, str | ProjectedEntity],
    current: Mapping[SourceKey, str | ProjectedEntity],
) -> set[SourceKey]:
    """Compare every value, retaining only changed, added and removed keys."""
    changed = {key for key, value in current.items() if previous.get(key) != value}
    changed.update(previous.keys() - current.keys())
    return changed


def diff_projected_entities(
    previous: Mapping[tuple[str, str], ProjectedEntity],
    current: Mapping[tuple[str, str], ProjectedEntity],
) -> list[ProjectedChange]:
    changes: list[ProjectedChange] = []
    for key in sorted(changed_projection_keys(previous, current)):
        before = previous.get(key)
        after = current.get(key)
        if before is None and after is not None:
            if after.lifecycle == "archived":
                change_type, tombstone = "archive", True
            elif after.lifecycle == "removed":
                change_type, tombstone = "delete", True
            else:
                change_type, tombstone = "create", False
        elif before is not None and after is None:
            change_type, tombstone = "delete", True
        elif before is not None and after is not None:
            if before.lifecycle != after.lifecycle:
                if after.lifecycle == "archived":
                    change_type, tombstone = "archive", True
                elif after.lifecycle == "removed":
                    change_type, tombstone = "delete", True
                else:
                    change_type, tombstone = "restore", False
            elif before.routing_digest != after.routing_digest:
                change_type, tombstone = "move", False
            else:
                change_type, tombstone = "update", False
        else:  # pragma: no cover - exhaustive guard for static analyzers
            continue
        entity = after or before
        assert entity is not None
        changes.append(
            ProjectedChange(
                entity_type=entity.entity_type,
                entity_id=entity.entity_id,
                change_type=change_type,
                tombstone=tombstone,
            )
        )
    return changes


__all__ = [
    "ProjectedChange",
    "ProjectedEntity",
    "changed_projection_keys",
    "diff_projected_entities",
    "project_crm_state",
    "project_crm_source_signatures",
    "project_operator_users",
    "project_print_module",
    "project_shared_files",
]
