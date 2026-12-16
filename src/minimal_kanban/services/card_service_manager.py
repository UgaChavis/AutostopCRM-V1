"""Shared validation and card projections for Manager operations."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from ..models import Card, normalize_text, short_entity_id, utc_now

_MANAGER_DEFAULT_LIMIT = 50


def _board_mode(value: Any) -> str | None:
    mode = normalize_text(value, default="dry_run", limit=40).casefold().replace("-", "_")
    if mode in {"dry_run", "dryrun", "preview", "plan"}:
        return "dry_run"
    if mode in {"apply", "write", "commit"}:
        return "apply"
    return None


def manager_operation_mode(*sources: Mapping[str, Any]) -> str | None:
    """Only mode and apply_mode are supported. Never discard a preview flag."""
    if any("dry_run" in source for source in sources):
        return None
    modes = {
        _board_mode(source[field])
        for source in sources
        for field in ("mode", "apply_mode")
        if field in source
    }
    if not modes:
        return "dry_run"
    return modes.pop() if len(modes) == 1 else None


class CardServiceManagerMixin:
    def _manager_operation_mode(self, payload):
        mode = manager_operation_mode(payload)
        if mode is None:
            self._fail(
                "validation_error",
                "Поле mode должно быть dry_run или apply.",
                details={"field": "mode"},
            )
        return mode

    def _validate_manager_operation_modes(self, payload, operation_payload):
        if "apply_mode" in payload or manager_operation_mode(payload, operation_payload) is None:
            self._fail(
                "validation_error",
                "Режимы операции и вложенных данных должны совпадать.",
                details={"field": "mode"},
            )

    def audit_client_links(self, payload: dict | None = None) -> dict:
        with self._lock:
            payload = payload or {}
            limit = self._validated_limit(
                payload.get("limit"), default=_MANAGER_DEFAULT_LIMIT, maximum=200
            )
            candidate_limit = self._validated_numeric_limit(
                payload.get("candidate_limit"),
                field="candidate_limit",
                default=3,
                maximum=10,
            )
            redact_private = self._validated_optional_bool(payload, "redact_private", default=True)
            bundle = self._store.read_bundle()
            cards = bundle["cards"]
            clients = bundle["clients"]
            column_labels = self._column_labels(bundle["columns"])
            now = utc_now()
            items = []
            clients_by_id = {client.id: client for client in clients}
            counts = Counter()
            offset = self._validated_integral_number(payload.get("offset", 0), field="offset")
            if offset < 0:
                self._fail("validation_error", "Смещение не может быть отрицательным.")
            candidates = {}
            for card in cards:
                issues = self._client_role_issues(card, clients_by_id.get(card.client_id))
                if not issues:
                    continue
                counts.update(issues)
                # Only an unlinked active card can have actionable candidates.
                query = (
                    self._manager_client_link_query(card)
                    if not (card.archived or card.client_id)
                    else ""
                )
                if query:
                    candidates[query] = []
                items.append((card, issues, query))

            # Match each distinct query once. Even off-page matches affect the sort.
            if candidates:
                client_search_index = self._client_search_index_for(clients)
                related_fields_by_client_id = self._client_related_vehicle_fields_index_for(
                    clients, cards
                )
                related_search_index_by_client_id = self._client_related_search_index(
                    related_fields_by_client_id
                )
                for query in candidates:
                    ranked = self._rank_client_matches(
                        clients,
                        query,
                        cards,
                        client_search_index=client_search_index,
                        related_fields_by_client_id=related_fields_by_client_id,
                        related_search_index_by_client_id=related_search_index_by_client_id,
                    )
                    candidates[query] = [
                        (score, client) for score, client in ranked[:candidate_limit] if score > 1
                    ]

            items.sort(key=lambda row: (row[0].archived, not candidates.get(row[2])))
            page = []
            for card, issues, query in items[offset : offset + limit]:
                item = self._manager_card_item(card, column_labels, now=now)
                if redact_private:
                    for field in ("heading", "title", "vehicle", "column_label"):
                        item[field] = self._manager_redact_private_text(item[field])
                    item["tags"] = [
                        self._manager_redact_private_text(label) for label in item["tags"]
                    ]
                item["archived"] = card.archived
                item["issues"] = issues
                item["client_link_query"] = self._manager_redact_private_text(query)
                item["candidates"] = [
                    {
                        "score": score,
                        "client": self._manager_client_candidate_item(
                            client, redact_private=redact_private
                        ),
                    }
                    for score, client in candidates.get(query, ())
                ]
                page.append(item)
            return {
                "cards": page,
                "meta": {
                    "limit": limit,
                    "candidate_limit": candidate_limit,
                    "total": len(items),
                    "offset": offset,
                    "issue_counts": dict(counts),
                    "returned": len(page),
                    "has_more": len(items) > offset + limit,
                    "redact_private": redact_private,
                    "response_mode": "client_link_audit",
                    "view_mode": "compact",
                },
            }

    def _manager_card_item(
        self,
        card: Card,
        column_labels: dict[str, str],
        *,
        now: datetime | None = None,
        viewer_username: str | None = None,
    ) -> dict[str, Any]:
        now = now or utc_now()
        return {
            "id": card.id,
            "short_id": short_entity_id(card.id, prefix="C"),
            "heading": card.heading(),
            "vehicle": card.vehicle_display(),
            "title": card.title,
            "column": card.column,
            "column_label": column_labels.get(card.column, card.column),
            "tags": card.tag_labels(),
            "status": card.status(now),
            "indicator": card.indicator(now),
            "remaining_seconds": card.remaining_seconds(now),
            "deadline_total_seconds": card.deadline_total_seconds,
            "deadline_timestamp": card.deadline_timestamp,
            "timer_state": card.timer_state,
            "timer_active": card.timer_is_running(),
            "updated_at": card.updated_at,
            "is_unread": card.is_unread_for(viewer_username),
            "has_unseen_update": card.has_unseen_update_for(viewer_username),
            "board_summary_present": bool(card.board_summary),
            "board_summary_stale": card.board_summary_stale(),
            "has_repair_order": self._card_has_repair_order(card),
            "client_linked": bool(card.client_id),
            "vin_present": bool(self._manager_card_vin(card)),
            "missing": self._manager_missing_kinds(card),
        }
