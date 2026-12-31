"""Small helpers for detached, checked context responses."""

from contextlib import nullcontext
from copy import deepcopy

from ..models import normalize_actor_name, parse_datetime
from ..storage import json_store
from ..storage.json_store import StateFileCorruptedError
from .errors import ServiceError
from .operator_visibility import visible_audit_event_sources, visible_audit_events


def _retention_choice_key(card):
    if not card.archived or not card.repair_order.is_empty():
        return (0,)
    updated_at = parse_datetime(card.updated_at) or parse_datetime(card.created_at)
    if updated_at is None:
        raise StateFileCorruptedError("Недостоверная дата карточки в снимке поиска.")
    return (1, updated_at)


def _least_retention_pressure(cards):
    # The oldest plain archive entry, or a non-plain entry, leaves the most
    # archive slots available for every unrelated client simultaneously.
    selected = {}
    for card in cards:
        previous = selected.get(card.id)
        if previous is None or _retention_choice_key(card) < _retention_choice_key(previous):
            selected[card.id] = card
    return list(selected.values())


def _search_card_clients(card, related, client_ids_by_key, card_keys):
    matching = {card.client_id} if card.client_id and card.client_id in related else set()
    for key in card_keys:
        matching.update(client_ids_by_key.get(key, ()))
    return matching


def client_readonly_related_cards(
    service, bundle, clients, cards, *, include_text_on_linked_cards=False, client_index=None
):
    related = {client.id: [] for client in clients}
    if not related:
        return related

    def card_keys(card):
        if card.client_id and not include_text_on_linked_cards:
            return ()
        return service._card_client_values(card)

    by_row = None
    if client_index is None:
        client_ids_by_key = service._client_ids_by_match_key(clients)
    else:
        # Index only values present on this board. Distinct rows may share a
        # card ID until the retention and identity checks below have passed.
        by_row = {id(card): tuple(card_keys(card)) for card in cards}
        needed = {key for values in by_row.values() for key in values}
        client_ids_by_key = service._client_ids_by_match_key(
            clients, client_index=client_index, needed_keys=needed
        )

    def matching_clients(card):
        keys = card_keys(card) if by_row is None else by_row[id(card)]
        return _search_card_clients(card, related, client_ids_by_key, keys)

    if bundle.search_cards_need_retention:
        for card in cards:
            if matching_clients(card):
                bundle.require_card_identity(card)
        # Retention is pure; positions are not used by client search or stats.
        retained, _ = service._store._apply_card_retention(cards)
        least_pressure, _ = service._store._apply_card_retention(_least_retention_pressure(cards))

        def related_ids(rows):
            return {card.id for card in rows if matching_clients(card)}

        if related_ids(retained) != related_ids(least_pressure):
            raise StateFileCorruptedError("Дубли карточек влияют на результаты архива клиента.")
        cards = retained
    for card in cards:
        matching = matching_clients(card)
        if not matching:
            continue
        # Validate against every raw card with this ID before any deduplication.
        bundle.require_card_identity(card)
        for client_id in matching:
            related[client_id].append(card)
    for cards_for_client in related.values():
        cards_for_client.sort(
            key=lambda item: (item.updated_at, item.created_at, item.id), reverse=True
        )
    return related


def ranked_context_clients(service, card, clients):
    search_parts = (
        card.vehicle_profile.customer_name,
        card.vehicle_profile.customer_phone,
        *list(card.vehicle_profile.customer_phones or []),
        card.repair_order.client,
        card.repair_order.phone,
    )
    if not any(search_parts):
        return []
    return service._rank_client_matches(clients, " ".join(part for part in search_parts if part))[
        :5
    ]


def validate_context_relations(
    service, bundle, events, linked_client, matches, read_warnings, strict_links
):
    for event in events:
        bundle.require_event(event)
    clients = {
        client.id: client
        for client in [linked_client, *(client for _, client in matches)]
        if client is not None
    }
    if not clients:
        return {}
    for client in clients.values():
        bundle.require_client(client)

    related_by_client = {client_id: [] for client_id in clients}
    client_ids_by_key = service._client_ids_by_match_key(list(clients.values()))
    # Keep each raw match until validation. A duplicate card ID must not hide
    # an exact link behind a text match to a different client.
    warning = "related_card_client_match_unverified"
    for card in bundle["cards"]:
        matching = _search_card_clients(
            card, related_by_client, client_ids_by_key, service._card_client_values(card)
        )
        for client_id in matching:
            exact = card.client_id == client_id
            if not exact and warning not in read_warnings:
                read_warnings.append(warning)
            if exact or not strict_links:
                related_by_client[client_id].append(card)

    for related in related_by_client.values():
        related.sort(key=lambda item: (item.updated_at, item.created_at, item.id), reverse=True)
        for card in related:
            bundle.require_card(card)
            if strict_links:
                bundle.require_card_client_links(card)
    return related_by_client


def serialize_context_client(service, client, bundle, related_by_client, *, compact=False):
    if client is None:
        return None
    return service._serialize_client(
        client,
        bundle["cards"],
        include_stats=True,
        compact=compact,
        related_cards=related_by_client.get(client.id),
    )


def checked_card_warnings(bundle, card):
    bundle.require_card(card, include_attachments=True)
    bundle.require_card_client_links(card)
    return bundle.card_warnings(card)


def maybe_card_warnings(bundle, card, read_only):
    return checked_card_warnings(bundle, card) if read_only else []


def repair_order_response(
    service, card, columns, events, actor_name, *, operator_payload, created=False, read_warnings=()
):
    return deepcopy(
        {
            **({"read_warnings": read_warnings} if read_warnings else {}),
            "card_id": card.id,
            "heading": card.heading(),
            "card": service._serialize_card(
                card,
                events,
                column_labels=service._column_labels(columns),
                viewer_username=actor_name,
                operator_payload=operator_payload,
            ),
            "repair_order": card.repair_order.to_dict(),
            "meta": {"has_any_data": service._card_has_repair_order(card), "created": created},
        }
    )


def read_card_with_file_status(service, card_id, render, *, check_files=True):
    """Probe files without blocking a writer. Retry once if their metadata changed."""
    store = service._store

    def read():
        bundle = store._read_single_card_snapshot(card_id)
        card = service._find_card(bundle["cards"], card_id)
        return card, render(bundle, card)

    if not check_files:
        return read()[1]
    locked = json_store._SNAPSHOT_REQUIRES_FILE_LOCK
    signature = None if locked else store._repair_order_file_signature()
    card, result = read()
    if not card.active_attachments():
        return result
    # Files can disappear between the snapshot and the disk probe. In file-lock
    # mode a stat signature is unreliable, so recheck a negative probe directly.
    if locked:
        retry = any(
            not item.get("removed") and item.get("exists_on_disk") is False
            for item in result["card"]["attachments"]
        )
    else:
        retry = signature != store._repair_order_file_signature()
    if retry:
        with service._lock:
            return read()[1]
    return result


def get_readonly_repair_order(service, payload):
    actor_name, _ = service._audit_identity(payload, default_source="ui")

    def render(bundle, card):
        warnings = checked_card_warnings(bundle, card)
        service._ensure_repair_order_state_supported(card)
        return repair_order_response(
            service,
            card,
            bundle["columns"],
            bundle["events"],
            actor_name,
            read_warnings=warnings,
            operator_payload=payload,
        )

    return read_card_with_file_status(service, payload.get("card_id"), render)


def list_card_attachment_metadata(service, card_id, *, operator_payload, include_removed):
    def render(bundle, card):
        bundle.require_card(card, include_attachments=True)
        warnings = bundle.card_warnings(card) + bundle.card_link_warnings(card)
        data = service._serialize_card(
            card,
            bundle["events"],
            column_labels=service._column_labels(bundle["columns"]),
            operator_payload=operator_payload,
        )
        # Use the very same stat result for the detailed list and the card.
        available = {item["id"]: item["exists_on_disk"] for item in data["attachments"]}
        items = []
        for attachment in card.attachments:
            if attachment.removed and not include_removed:
                continue
            item = service._attachment_agent_dict(card.id, attachment)
            item["exists_on_disk"] = not attachment.removed and available.get(attachment.id, False)
            items.append(item)
        return {
            **detached_card_response(data, warnings),
            "attachments": items,
            "meta": {
                "card_id": card.id,
                "include_removed": include_removed,
                "total": len(items),
                "missing_on_disk": sum(not exists for exists in available.values()),
                "read_tool": "read_card_attachment",
                "metadata_tool": "get_card_attachment",
            },
        }

    return read_card_with_file_status(service, card_id, render)


def detached_card_response(card, read_warnings):
    result = {"card": card}
    if read_warnings:
        result["read_warnings"] = read_warnings
    return deepcopy(result)


def card_sample(cards, payload, validated_limit):
    """Bound card projection while retaining the full visible total."""
    total = len(cards)
    offset = 0
    page = {"total": total}
    if payload.get("limit") is not None:
        limit = validated_limit(payload["limit"], default=20, maximum=100)
        offset = payload.get("offset", 0)
        try:
            if isinstance(offset, str) and offset.isdecimal():
                offset = int(offset)
            if type(offset) is not int or offset < 0:
                raise ValueError
        except ValueError:
            raise ServiceError(
                "validation_error",
                "Смещение должно быть неотрицательным целым числом.",
                details={"field": "offset"},
            ) from None
        cards = cards[offset : offset + limit]
        page["offset"] = offset
    page.update(returned=len(cards), has_more=offset + len(cards) < total)
    return cards, page


def get_card_context(service, payload):
    payload = payload or {}
    event_limit = service._validated_limit(payload.get("event_limit"), default=20, maximum=200)
    include_repair_order_text = service._validated_optional_bool(
        payload, "include_repair_order_text", default=True
    )
    read_only = service._validated_optional_bool(payload, "read_only", default=False)
    strict_links = service._validated_optional_bool(payload, "strict_client_links", default=False)
    snapshot_read = read_only or strict_links or not include_repair_order_text
    # The detached read path never materializes the repair order on disk.
    with nullcontext() if snapshot_read else service._lock:
        bundle = (
            service._store._read_context_bundle_snapshot(
                domains=("clients", "stickies", "events", "settings")
            )
            if snapshot_read
            else service._store.read_bundle()
        )
        card = service._find_card(bundle["cards"], payload.get("card_id"))
        read_warnings = maybe_card_warnings(bundle, card, snapshot_read)
        column_labels = service._column_labels(bundle["columns"])
        board_context_payload = service._build_board_context_payload(
            bundle["columns"],
            bundle["cards"],
            bundle["stickies"],
            bundle["settings"],
        )
        card_events = visible_audit_event_sources(
            payload,
            service._events_for_card(bundle["events"], card.id),
        )
        recent_events = visible_audit_events(payload, card_events[:event_limit])
        events = [event.to_dict() for event in recent_events]
        active_attachments = [attachment.to_dict() for attachment in card.active_attachments()]
        removed_attachments = [
            attachment.to_dict() for attachment in card.attachments if attachment.removed
        ]
        viewer_username = normalize_actor_name(payload.get("actor_name"), default="") or None
        has_repair_order = service._card_has_repair_order(card)
        linked_client = service._find_client_or_none(bundle["clients"], card.client_id)
        matches = ranked_context_clients(service, card, bundle["clients"])
        related_by_client = {}
        if snapshot_read:
            related_by_client = validate_context_relations(
                service,
                bundle,
                recent_events,
                linked_client,
                matches,
                read_warnings,
                strict_links,
            )
        return deepcopy(
            {
                **({"read_warnings": read_warnings} if read_warnings else {}),
                "card": service._serialize_card(
                    card,
                    column_labels=column_labels,
                    event_counts={card.id: len(card_events)},
                    include_removed_attachments=True,
                    viewer_username=viewer_username,
                ),
                "events": events,
                "attachments": active_attachments,
                "removed_attachments": removed_attachments,
                "client": serialize_context_client(
                    service, linked_client, bundle, related_by_client
                ),
                "client_suggestions": [
                    serialize_context_client(
                        service, client, bundle, related_by_client, compact=True
                    )
                    for _, client in matches
                ],
                "repair_order_text": (
                    service._repair_order_text_payload(
                        card, operator_payload=payload, read_only=snapshot_read
                    )
                    if include_repair_order_text and has_repair_order
                    else None
                ),
                "board_context": {
                    "context": board_context_payload["context"],
                    "text": board_context_payload["text"],
                },
                "meta": {
                    "event_limit": event_limit,
                    "events_total": len(card_events),
                    "events_returned": len(events),
                    "has_more_events": len(card_events) > len(events),
                    "attachments_total": len(active_attachments),
                    "removed_attachments_total": len(removed_attachments),
                    "has_repair_order": has_repair_order,
                },
            }
        )
