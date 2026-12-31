from __future__ import annotations

import math
import uuid
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any

from ..models import (
    InventoryItem,
    InventoryMovement,
    normalize_decimal_text,
    normalize_inventory_unit,
    normalize_text,
    utc_now_iso,
)
from ..repair_order import (
    REPAIR_ORDER_ROW_VALUE_LIMIT,
    REPAIR_ORDER_ROWS_LIMIT,
    RepairOrder,
    RepairOrderRow,
)
from ..storage import json_store


class CardServiceInventoryMixin:
    @contextmanager
    def _inventory_read_bundle(self):
        snapshot = None
        if not json_store._SNAPSHOT_REQUIRES_FILE_LOCK:
            try:
                snapshot = self._store._read_context_bundle_snapshot(domains=("inventory",))
            except (FileNotFoundError, json_store.StateFileCorruptedError):
                # The regular reader preserves the corrupt source for diagnosis.
                pass
        if snapshot is not None:
            yield snapshot
        else:
            with self._lock:
                yield self._store.read_bundle()

    def list_inventory_items(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        query = self._validated_search_query(payload.get("query"))
        limit = self._validated_limit(payload.get("limit"), default=200, maximum=500)
        with self._inventory_read_bundle() as bundle:
            items = self._filtered_inventory_items(bundle["inventory_items"], query)
            return {
                "items": [item.to_dict() for item in items[:limit]],
                "meta": {"total": len(items), "limit": limit, "query": query},
            }

    def search_inventory_items(self, payload: dict | None = None) -> dict:
        return self.list_inventory_items(payload)

    def get_inventory_item(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        with self._inventory_read_bundle() as bundle:
            item = self._find_inventory_item(bundle["inventory_items"], payload.get("item_id"))
            movements = self._inventory_movements_for_item(
                bundle["inventory_movements"],
                item.id,
                limit=50,
                movement_id=payload.get("movement_id"),
            )
            return {
                "item": item.to_dict(),
                "movements": [movement.to_dict() for movement in movements],
            }

    def list_inventory_movements(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        item_id = normalize_text(payload.get("item_id"), default="", limit=128)
        card_id = normalize_text(payload.get("card_id"), default="", limit=128)
        limit = self._validated_limit(payload.get("limit"), default=200, maximum=500)
        with self._inventory_read_bundle() as bundle:
            movements = bundle["inventory_movements"]
            if item_id or card_id:
                movements = [
                    movement
                    for movement in movements
                    if (not item_id or movement.item_id == item_id)
                    and (not card_id or movement.card_id == card_id)
                ]
            return {
                "movements": [movement.to_dict() for movement in movements[-limit:]],
                "meta": {"total": len(movements), "limit": limit},
            }

    def save_inventory_item(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            actor_name, source = self._audit_identity(payload, default_source="api")
            bundle = self._read_bundle_for_update()
            items: list[InventoryItem] = list(bundle["inventory_items"])
            movements: list[InventoryMovement] = list(bundle["inventory_movements"])
            events = bundle["events"]
            item_id = normalize_text(
                payload.get("item_id", payload.get("id", "")), default="", limit=128
            )
            existing_index = self._inventory_required_item_index(items, item_id) if item_id else -1
            existing = items[existing_index] if existing_index >= 0 else None
            if existing is not None:
                self._ensure_inventory_item_expected_updated_at(existing, payload)
            elif payload.get("expected_updated_at"):
                self._fail("validation_error", "Для версии позиции укажите ID товара.")
            item = self._build_inventory_item_from_payload(payload, existing=existing)
            if (
                existing is not None
                and item.unit != existing.unit
                and (
                    self._inventory_decimal(existing.quantity) != 0
                    or any(m.item_id == item_id for m in movements)
                )
            ):
                self._fail(
                    "validation_error",
                    "Нельзя менять единицу позиции с остатком или движениями.",
                    details={"field": "unit"},
                )
            movement: InventoryMovement | None = None
            if existing is None:
                items.append(item)
                if self._inventory_decimal(item.quantity) > 0:
                    movement = self._build_inventory_movement(
                        item=item,
                        kind="incoming",
                        quantity=item.quantity,
                        quantity_delta=item.quantity,
                        actor_name=actor_name,
                        source=source,
                        note="Создание позиции",
                    )
                    movements.append(movement)
            else:
                items[existing_index] = item

            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="inventory_item_saved",
                message=f"{actor_name} сохранил позицию склада",
                card_id=None,
                details={"item_id": item.id, "name": item.name},
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                inventory_items=items,
                inventory_movements=movements,
                events=events,
            )
            return {
                "item": item.to_dict(),
                "movement": movement.to_dict() if movement else None,
                "meta": {"created": existing is None},
            }

    def replenish_inventory_item(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            actor_name, source = self._audit_identity(payload, default_source="api")
            quantity = self._validated_inventory_quantity(payload.get("quantity"))
            bundle = self._read_bundle_for_update()
            items: list[InventoryItem] = list(bundle["inventory_items"])
            movements: list[InventoryMovement] = list(bundle["inventory_movements"])
            events = bundle["events"]
            item_index = self._inventory_required_item_index(items, payload.get("item_id"))
            item = items[item_index]
            self._ensure_inventory_item_expected_updated_at(item, payload)
            cost_price = self._optional_inventory_money(payload, "cost_price") or item.cost_price
            sale_price = self._optional_inventory_money(payload, "sale_price") or item.sale_price
            updated_item = InventoryItem(
                id=item.id,
                name=item.name,
                catalog_number=item.catalog_number,
                unit=item.unit,
                quantity=self._inventory_quantity_after(
                    self._inventory_decimal(item.quantity), quantity
                ),
                cost_price=cost_price,
                sale_price=sale_price,
                created_at=item.created_at,
                updated_at=utc_now_iso(),
            )
            movement = self._build_inventory_movement(
                item=updated_item,
                kind="incoming",
                quantity=self._inventory_decimal_text(quantity),
                quantity_delta=self._inventory_decimal_text(quantity),
                actor_name=actor_name,
                source=source,
                note=normalize_text(payload.get("note"), default="Пополнение", limit=240),
            )
            items[item_index] = updated_item
            movements.append(movement)
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="inventory_item_replenished",
                message=f"{actor_name} пополнил складскую позицию",
                card_id=None,
                details={
                    "item_id": updated_item.id,
                    "quantity": movement.quantity,
                    "unit": updated_item.unit,
                },
            )
            self._save_bundle(
                bundle,
                columns=bundle["columns"],
                cards=bundle["cards"],
                inventory_items=items,
                inventory_movements=movements,
                events=events,
            )
            return {"item": updated_item.to_dict(), "movement": movement.to_dict()}

    def write_off_inventory_item(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            actor_name, source = self._audit_identity(payload, default_source="api")
            quantity = self._validated_inventory_quantity(payload.get("quantity"))
            quantity_text = self._inventory_decimal_text(quantity)
            bundle = self._read_bundle_for_update("cashboxes", card_id=payload.get("card_id"))
            cards = bundle["cards"]
            events = bundle["events"]
            columns = bundle["columns"]
            items: list[InventoryItem] = list(bundle["inventory_items"])
            movements: list[InventoryMovement] = list(bundle["inventory_movements"])
            item_index = self._inventory_required_item_index(items, payload.get("item_id"))
            item = items[item_index]
            self._ensure_inventory_item_expected_updated_at(item, payload)
            available = self._inventory_decimal(item.quantity)
            if quantity > available:
                self._fail(
                    "validation_error",
                    "Нельзя списать больше складского остатка.",
                    details={
                        "field": "quantity",
                        "available": item.quantity,
                        "requested": quantity_text,
                    },
                )
            card = self._find_card(cards, payload.get("card_id"))
            self._ensure_not_archived(card)
            self._ensure_inventory_card_expected_updated_at(card, payload)
            movement_id = str(uuid.uuid4())
            digest_correlation_id = f"inventory-write-off:{movement_id}"
            rows = [row.to_dict() for row in card.repair_order.materials]
            row_index = self._inventory_target_row_index(payload.get("row_index"), rows)
            if row_index == len(rows) and len(rows) >= REPAIR_ORDER_ROWS_LIMIT:
                self._fail(
                    "validation_error",
                    "Достигнут лимит строк материалов заказ-наряда.",
                    details={"field": "row_index", "limit": REPAIR_ORDER_ROWS_LIMIT},
                )
            if row_index < len(rows) and rows[row_index].get("inventory_movement_id"):
                self._fail(
                    "inventory_material_movement_active",
                    "Складской материал сначала нужно вернуть отдельной складской операцией.",
                    status_code=409,
                    details={"field": "row_index", "row_index": row_index},
                )
            material_row = RepairOrderRow(
                id=str(uuid.uuid4()),
                name=item.name,
                catalog_number=item.catalog_number,
                quantity=quantity_text,
                cost_price=self._inventory_decimal_text(
                    self._inventory_decimal(item.cost_price), field="cost_price"
                ),
                price=self._inventory_decimal_text(
                    self._inventory_decimal(item.sale_price), field="sale_price"
                ),
                inventory_item_id=item.id,
                inventory_movement_id=movement_id,
                inventory_unit=item.unit,
            ).to_dict()
            if row_index >= len(rows):
                rows.append(material_row)
                row_index = len(rows) - 1
            else:
                rows[row_index] = material_row
            next_payload = card.repair_order.to_storage_dict()
            next_payload["materials"] = rows
            changed = self._update_repair_order(
                card,
                cards,
                next_payload,
                events,
                actor_name,
                source,
                cashboxes=bundle["cashboxes"],
                cash_transactions=bundle["cash_transactions"],
                settings=bundle["settings"],
                digest_correlation_id=digest_correlation_id,
                operation="inventory_write_off",
            )
            updated_item = InventoryItem(
                id=item.id,
                name=item.name,
                catalog_number=item.catalog_number,
                unit=item.unit,
                quantity=self._inventory_quantity_after(available, quantity.copy_negate()),
                cost_price=item.cost_price,
                sale_price=item.sale_price,
                created_at=item.created_at,
                updated_at=utc_now_iso(),
            )
            movement = self._build_inventory_movement(
                item=updated_item,
                kind="write_off",
                quantity=quantity_text,
                quantity_delta=self._inventory_decimal_text(quantity.copy_negate()),
                actor_name=actor_name,
                source=source,
                card_id=card.id,
                repair_order_number=card.repair_order.number,
                repair_order_row_index=row_index,
                movement_id=movement_id,
                note="Списание в заказ-наряд",
            )
            items[item_index] = updated_item
            movements.append(movement)
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="inventory_item_written_off",
                message=f"{actor_name} списал материал со склада",
                card_id=card.id,
                details={
                    "item_id": updated_item.id,
                    "movement_id": movement.id,
                    "quantity": quantity_text,
                    "unit": updated_item.unit,
                    "row_index": row_index,
                    "correlation_id": digest_correlation_id,
                },
            )
            numbering_changed = self._synchronize_repair_order_numbers(cards)
            if changed or numbering_changed:
                self._touch_card(card, actor_name)
                self._refresh_card_ai_fingerprint_if_agent_changed(card, actor_name, source)
            self._save_bundle(
                bundle,
                columns=columns,
                cards=cards,
                inventory_items=items,
                inventory_movements=movements,
                events=events,
            )
            return {
                "item": updated_item.to_dict(),
                "movement": movement.to_dict(),
                "material_row": card.repair_order.materials[row_index].to_dict(),
                "repair_order": card.repair_order.to_dict(),
                "card": self._serialize_card(
                    card,
                    events,
                    column_labels=self._column_labels(columns),
                    viewer_username=actor_name,
                    operator_payload=payload,
                ),
                "meta": {"row_index": row_index},
            }

    def return_inventory_movement(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            actor_name, source = self._audit_identity(payload, default_source="api")
            movement_id = normalize_text(
                payload.get("movement_id", payload.get("inventory_movement_id", "")),
                default="",
                limit=128,
            )
            if not movement_id:
                self._fail(
                    "validation_error",
                    "Нужно передать movement_id для возврата.",
                    details={"field": "movement_id"},
                )
            digest_correlation_id = f"inventory-return:{uuid.uuid4()}"
            bundle = self._read_bundle_for_update("cashboxes")
            cards = bundle["cards"]
            columns = bundle["columns"]
            events = bundle["events"]
            items: list[InventoryItem] = list(bundle["inventory_items"])
            movements: list[InventoryMovement] = list(bundle["inventory_movements"])
            source_movement = self._find_inventory_movement(movements, movement_id)
            if source_movement.kind != "write_off":
                self._fail(
                    "validation_error",
                    "Вернуть можно только складское списание.",
                    details={"field": "movement_id"},
                )
            if any(
                movement.kind == "return" and movement.related_movement_id == source_movement.id
                for movement in movements
            ):
                self._fail(
                    "validation_error",
                    "Это складское списание уже возвращено.",
                    details={"field": "movement_id"},
                )
            item_index = self._inventory_required_item_index(items, source_movement.item_id)
            item = items[item_index]
            self._ensure_inventory_item_expected_updated_at(item, payload)
            if item.unit != source_movement.unit:
                self._fail(
                    "validation_error",
                    "Сверьте единицу исходного движения и складской позиции.",
                    details={"field": "unit"},
                )
            quantity = self._inventory_decimal(source_movement.quantity)
            updated_item = InventoryItem(
                id=item.id,
                name=item.name,
                catalog_number=item.catalog_number,
                unit=item.unit,
                quantity=self._inventory_quantity_after(
                    self._inventory_decimal(item.quantity), quantity
                ),
                cost_price=item.cost_price,
                sale_price=item.sale_price,
                created_at=item.created_at,
                updated_at=utc_now_iso(),
            )
            card_id = (
                normalize_text(payload.get("card_id"), default="", limit=128)
                or source_movement.card_id
            )
            if source_movement.card_id and card_id != source_movement.card_id:
                self._fail(
                    "validation_error",
                    "Складское списание относится к другой карточке.",
                    details={"field": "card_id"},
                )
            card = self._find_card(cards, card_id) if card_id else None
            row_index = source_movement.repair_order_row_index
            changed = False
            if card is not None:
                self._ensure_not_archived(card)
                self._ensure_inventory_card_expected_updated_at(card, payload)
                card_index = next(index for index, item in enumerate(cards) if item is card)
                card = deepcopy(card)
                cards[card_index] = card
                rows = [row.to_dict() for row in card.repair_order.materials]
                row_index = self._inventory_row_index_by_movement(rows, source_movement.id)
                if row_index < 0 or not self._inventory_row_matches(
                    card.repair_order, card.repair_order.materials[row_index], source_movement
                ):
                    self._fail(
                        "inventory_material_movement_mismatch",
                        "Списание не подтверждено единственной строкой заказ-наряда. Проверьте движение.",
                        status_code=409,
                        details={"card_id": card.id, "movement_id": source_movement.id},
                    )
                rows[row_index] = {
                    **rows[row_index],
                    "inventory_item_id": "",
                    "inventory_movement_id": "",
                    "inventory_unit": "",
                }
                next_payload = card.repair_order.to_storage_dict()
                next_payload["materials"] = rows
                changed = self._update_repair_order(
                    card,
                    cards,
                    next_payload,
                    events,
                    actor_name,
                    source,
                    cashboxes=bundle["cashboxes"],
                    cash_transactions=bundle["cash_transactions"],
                    settings=bundle["settings"],
                    digest_correlation_id=digest_correlation_id,
                    operation="inventory_return",
                )
            movement = self._build_inventory_movement(
                item=updated_item,
                kind="return",
                quantity=source_movement.quantity,
                quantity_delta=source_movement.quantity,
                actor_name=actor_name,
                source=source,
                card_id=card.id if card is not None else source_movement.card_id,
                repair_order_number=card.repair_order.number
                if card is not None
                else source_movement.repair_order_number,
                repair_order_row_index=row_index,
                related_movement_id=source_movement.id,
                note="Возврат складского списания",
            )
            items[item_index] = updated_item
            movements.append(movement)
            self._append_event(
                events,
                actor_name=actor_name,
                source=source,
                action="inventory_write_off_returned",
                message=f"{actor_name} вернул складское списание",
                card_id=card.id if card is not None else None,
                details={
                    "item_id": updated_item.id,
                    "movement_id": movement.id,
                    "related_movement_id": source_movement.id,
                    "quantity": source_movement.quantity,
                    "correlation_id": digest_correlation_id,
                },
            )
            numbering_changed = self._synchronize_repair_order_numbers(cards)
            if card is not None and (changed or numbering_changed):
                self._touch_card(card, actor_name)
                self._refresh_card_ai_fingerprint_if_agent_changed(card, actor_name, source)
            self._save_bundle(
                bundle,
                columns=columns,
                cards=cards,
                inventory_items=items,
                inventory_movements=movements,
                events=events,
            )
            return {
                "item": updated_item.to_dict(),
                "movement": movement.to_dict(),
                "repair_order": card.repair_order.to_dict() if card is not None else None,
                "card": self._serialize_card(
                    card,
                    events,
                    column_labels=self._column_labels(columns),
                    viewer_username=actor_name,
                    operator_payload=payload,
                )
                if card is not None
                else None,
                "meta": {"row_index": row_index},
            }

    def _ensure_inventory_materials_unchanged(
        self, previous_order: RepairOrder, order: RepairOrder, *, operation: str = ""
    ) -> None:
        next_by_id = {row.id: row for row in order.materials}
        previous_by_id = {row.id: row for row in previous_order.materials}
        link_fields = ("inventory_movement_id", "inventory_item_id", "inventory_unit")
        invalid_row = None
        for previous in previous_order.materials:
            if not previous.inventory_movement_id:
                continue
            current = next_by_id.get(previous.id)
            previous_link = tuple(getattr(previous, field) for field in link_fields)
            current_link = tuple(getattr(current, field, "") for field in link_fields)
            # Only the native return can clear a link while restoring stock in
            # the same commit; otherwise a second edit could bypass this guard.
            link_allowed = current_link == previous_link or (
                operation == "inventory_return" and not any(current_link)
            )
            if current is None or current.quantity != previous.quantity or not link_allowed:
                invalid_row = previous
                break
        if operation != "inventory_write_off":
            for current in order.materials:
                previous = previous_by_id.get(current.id)
                if current.inventory_movement_id and (
                    previous is None or not previous.inventory_movement_id
                ):
                    invalid_row = current
                    break
        if invalid_row is not None:
            self._fail(
                "inventory_material_movement_active",
                "Складские связи изменяются только отдельными операциями списания и возврата.",
                status_code=409,
                details={
                    "row_id": invalid_row.id,
                    "inventory_movement_id": invalid_row.inventory_movement_id,
                },
            )

    def _build_inventory_item_from_payload(
        self, payload: dict[str, Any], *, existing: InventoryItem | None
    ) -> InventoryItem:
        now = utc_now_iso()
        name = normalize_text(
            payload.get("name", existing.name if existing else ""),
            default="",
            limit=180,
        )
        if not name:
            self._fail(
                "validation_error",
                "Нужно указать название складской позиции.",
                details={"field": "name"},
            )
        unit = normalize_inventory_unit(payload.get("unit", existing.unit if existing else "шт"))
        quantity = existing.quantity if existing else "0"
        if existing is None:
            quantity = self._validated_inventory_decimal_text(
                payload.get("quantity", "0"),
                field="quantity",
                allow_zero=True,
            )
        return InventoryItem(
            id=existing.id if existing else str(uuid.uuid4()),
            name=name,
            catalog_number=normalize_text(
                payload.get(
                    "catalog_number",
                    payload.get("catalogNumber", existing.catalog_number if existing else ""),
                ),
                default="",
                limit=120,
            ),
            unit=unit,
            quantity=quantity,
            cost_price=self._optional_inventory_money(payload, "cost_price")
            or (existing.cost_price if existing else "0"),
            sale_price=self._optional_inventory_money(payload, "sale_price")
            or (existing.sale_price if existing else "0"),
            created_at=existing.created_at if existing else now,
            updated_at=now,
        )

    def _build_inventory_movement(
        self,
        *,
        item: InventoryItem,
        kind: str,
        quantity: str,
        quantity_delta: str,
        actor_name: str,
        source: str,
        movement_id: str | None = None,
        card_id: str = "",
        repair_order_number: str = "",
        repair_order_row_index: int = -1,
        related_movement_id: str = "",
        note: str = "",
    ) -> InventoryMovement:
        return InventoryMovement.from_dict(
            {
                "id": movement_id or str(uuid.uuid4()),
                "item_id": item.id,
                "kind": kind,
                "quantity": quantity,
                "quantity_delta": quantity_delta,
                "unit": item.unit,
                "cost_price": item.cost_price,
                "sale_price": item.sale_price,
                "created_at": utc_now_iso(),
                "actor_name": actor_name,
                "source": source,
                "card_id": card_id,
                "repair_order_number": repair_order_number,
                "repair_order_row_index": repair_order_row_index,
                "related_movement_id": related_movement_id,
                "note": note,
            }
        )

    def _filtered_inventory_items(
        self, items: list[InventoryItem], query: str
    ) -> list[InventoryItem]:
        if not query:
            return list(items)
        needle = query.casefold()
        return [
            item
            for item in items
            if needle in item.name.casefold()
            or needle in item.catalog_number.casefold()
            or needle in item.id.casefold()
        ]

    def _inventory_item_index(self, items: list[InventoryItem], item_id: str) -> int:
        normalized_id = normalize_text(item_id, default="", limit=128)
        if not normalized_id:
            return -1
        for index, item in enumerate(items):
            if item.id == normalized_id:
                return index
        return -1

    def _inventory_required_item_index(self, items: list[InventoryItem], item_id: Any) -> int:
        index = self._inventory_item_index(items, normalize_text(item_id, default="", limit=128))
        if index < 0:
            self._fail(
                "not_found",
                "Складская позиция не найдена.",
                status_code=404,
                details={"field": "item_id"},
            )
        return index

    def _find_inventory_item(self, items: list[InventoryItem], item_id: Any) -> InventoryItem:
        return items[self._inventory_required_item_index(items, item_id)]

    def _ensure_inventory_item_expected_updated_at(
        self,
        item: InventoryItem,
        payload: dict[str, Any],
    ) -> None:
        expected_updated_at = normalize_text(
            payload.get("expected_updated_at"), default="", limit=80
        )
        if expected_updated_at and expected_updated_at != item.updated_at:
            self._fail(
                "inventory_item_update_conflict",
                "Складская позиция уже изменена. Обновите её и повторите действие.",
                status_code=409,
                details={
                    "item_id": item.id,
                    "expected_updated_at": expected_updated_at,
                    "current_updated_at": item.updated_at,
                },
            )

    def _ensure_inventory_card_expected_updated_at(
        self,
        card: Any,
        payload: dict[str, Any],
    ) -> None:
        expected_updated_at = normalize_text(
            payload.get("expected_card_updated_at"), default="", limit=80
        )
        if expected_updated_at and expected_updated_at != card.updated_at:
            self._fail(
                "card_update_conflict",
                "Карточка уже изменена другим оператором. Обновите карточку и повторите действие.",
                status_code=409,
                details={
                    "card_id": card.id,
                    "expected_updated_at": expected_updated_at,
                    "current_updated_at": card.updated_at,
                },
            )

    def _find_inventory_movement(
        self, movements: list[InventoryMovement], movement_id: str
    ) -> InventoryMovement:
        for movement in movements:
            if movement.id == movement_id:
                return movement
        self._fail(
            "not_found",
            "Складское движение не найдено.",
            status_code=404,
            details={"field": "movement_id"},
        )

    def _inventory_movements_for_item(
        self,
        movements: list[InventoryMovement],
        item_id: str,
        *,
        limit: int,
        movement_id: str | None = None,
    ) -> list[InventoryMovement]:
        filtered = [
            movement
            for movement in movements
            if movement.item_id == item_id and (movement_id is None or movement.id == movement_id)
        ]
        return filtered[-limit:]

    def _validated_inventory_quantity(self, value: Any) -> Decimal:
        return self._validated_inventory_decimal(value, field="quantity", allow_zero=False)

    def _validated_inventory_decimal_text(self, value: Any, *, field: str, allow_zero: bool) -> str:
        return self._inventory_decimal_text(
            self._validated_inventory_decimal(value, field=field, allow_zero=allow_zero),
            field=field,
        )

    def _validated_inventory_decimal(self, value: Any, *, field: str, allow_zero: bool) -> Decimal:
        raw = str(value if value is not None else "").strip().replace(",", ".")
        if not raw:
            raw = "0" if allow_zero else ""
        try:
            parsed = Decimal(raw)
        except (InvalidOperation, ValueError):
            self._fail(
                "validation_error",
                "Количество должно быть числом.",
                details={"field": field},
            )
        if not parsed.is_finite() or parsed < 0 or (parsed == 0 and not allow_zero):
            self._fail(
                "validation_error",
                "Количество должно быть больше нуля.",
                details={"field": field},
            )
        return parsed

    def _optional_inventory_money(self, payload: dict[str, Any], field: str) -> str:
        aliases = {
            "cost_price": ("cost_price", "costPrice", "purchase_price", "cost"),
            "sale_price": ("sale_price", "salePrice", "price"),
        }[field]
        raw_value = None
        for alias in aliases:
            if alias in payload:
                raw_value = payload.get(alias)
                break
        if raw_value in (None, ""):
            return ""
        raw = str(raw_value).strip().replace(",", ".")
        try:
            parsed = Decimal(raw)
        except (InvalidOperation, ValueError):
            self._fail(
                "validation_error",
                "Цена должна быть числом.",
                details={"field": field},
            )
        if not parsed.is_finite() or parsed < 0:
            self._fail(
                "validation_error",
                "Цена не может быть отрицательной.",
                details={"field": field},
            )
        return self._inventory_decimal_text(parsed, field=field)

    def _inventory_decimal(self, value: Any) -> Decimal:
        return Decimal(normalize_decimal_text(value, default="0"))

    def _inventory_decimal_text(self, value: Decimal, *, field: str = "quantity") -> str:
        if value == 0:
            return "0"
        # Inspect the exponent before formatting: a short input can expand enormously.
        parts = value.as_tuple()
        digits = len(parts.digits)
        exponent = int(parts.exponent)
        while digits > 1 and parts.digits[digits - 1] == 0:
            digits -= 1
            exponent += 1
        places = max(0, -exponent)
        length = max(1, digits + exponent) + (places + 1 if places else 0)
        if length > REPAIR_ORDER_ROW_VALUE_LIMIT:
            self._fail(
                "validation_error",
                "Число выходит за пределы точности складской строки заказ-наряда.",
                details={"field": field, "limit": REPAIR_ORDER_ROW_VALUE_LIMIT},
            )
        return normalize_decimal_text(value, default="0")

    def _inventory_quantity_after(self, current: Decimal, delta: Decimal) -> str:
        self._inventory_decimal_text(current)
        self._inventory_decimal_text(delta)
        with localcontext() as context:
            # Two supported fixed-point operands need at most twice the row width.
            context.prec = REPAIR_ORDER_ROW_VALUE_LIMIT * 2 + 1
            result = current + delta
        return self._inventory_decimal_text(result)

    def _inventory_target_row_index(self, value: Any, rows: list[dict[str, Any]]) -> int:
        if value in (None, ""):
            return len(rows)
        if isinstance(value, bool):
            self._fail(
                "validation_error",
                "Индекс строки материалов должен быть целым числом.",
                details={"field": "row_index"},
            )
        try:
            numeric = float(value)
        except (OverflowError, TypeError, ValueError):
            self._fail(
                "validation_error",
                "Индекс строки материалов должен быть целым числом.",
                details={"field": "row_index"},
            )
        if not math.isfinite(numeric) or not numeric.is_integer():
            self._fail(
                "validation_error",
                "Индекс строки материалов должен быть целым числом.",
                details={"field": "row_index"},
            )
        row_index = int(numeric)
        if row_index < 0 or row_index > len(rows):
            self._fail(
                "validation_error",
                "Индекс строки материалов вне диапазона.",
                details={"field": "row_index"},
            )
        return row_index

    def _inventory_row_matches(
        self, order: RepairOrder, row: RepairOrderRow, movement: InventoryMovement
    ) -> bool:
        return (
            row.inventory_item_id == movement.item_id
            and row.inventory_unit == movement.unit
            and self._inventory_decimal(row.quantity) == self._inventory_decimal(movement.quantity)
            and (not movement.repair_order_number or order.number == movement.repair_order_number)
        )

    def _inventory_row_index_by_movement(self, rows: list[dict[str, Any]], movement_id: str) -> int:
        # Stored positions are hints only. Reordering is legal, duplicate links are ambiguous.
        matches = [
            index
            for index, row in enumerate(rows)
            if isinstance(row, dict) and row.get("inventory_movement_id") == movement_id
        ]
        return matches[0] if len(matches) == 1 else -1
