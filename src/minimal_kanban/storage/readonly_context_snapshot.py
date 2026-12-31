"""Independent context-read models with checks against unsaved legacy identities."""

import hashlib
import json
import sys
from collections import defaultdict
from copy import copy, deepcopy
from decimal import InvalidOperation

import orjson

from ..json_safety import DEFAULT_JSON_MAX_DEPTH
from ..models import (
    AuditEvent,
    Card,
    ClientProfile,
    normalize_text,
    parse_datetime,
    short_entity_id,
)
from ..performance import MeasuredRLock, measure_timing
from ..repair_order import (
    RepairOrder,
    RepairOrderPayment,
    RepairOrderRow,
    normalize_repair_order_payments,
)
from ..services.bundle_copy import detach
from .json_store import (
    StateFileCorruptedError,
    _validate_cash_transaction_ids,
    _validate_raw_financial_references,
    _validate_snapshot_financial_fields,
)
from .state_shape import validate_state_shape


def _index(raw, *, alias=None):
    result = {}
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        key = normalize_text(item.get("id") or (item.get(alias) if alias else ""), limit=128)
        if key:
            result.setdefault(key, []).append(item)
    return result


def _require_raw_search_identities(rows, *, unique):
    """Reject invented IDs before model normalization can drop or create records."""
    if not isinstance(rows, list):
        raise StateFileCorruptedError("Снимок поиска содержит поврежденный список.")
    seen = set()
    for row in rows:
        raw_id = row.get("id") if isinstance(row, dict) else None
        if (
            not isinstance(raw_id, str)
            or not raw_id
            or raw_id != normalize_text(raw_id, limit=128)
            or (unique and raw_id in seen)
        ):
            raise StateFileCorruptedError("Недостоверный идентификатор в исходных данных поиска.")
        seen.add(raw_id)


def _safe_to_detach_shallow_json(value, *, source=None):
    """Use the fast path only when deepcopy has ample recursion headroom."""
    if (
        sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or sys.getrecursionlimit() < 1000
        or sys.gettrace() is not None
        or sys.getprofile() is not None
    ):
        return False
    try:
        sys._getframe(128)
    except ValueError:
        pass
    else:
        return False
    # Runtime and recursion checks apply even when the tree was checked earlier.
    if source is not None and source.shallow_cards is value:
        return True
    pending = value
    if isinstance(source, CommittedCardSource) and source.context_state["cards"] is value:
        pending = source.unchecked_cards
    if not _is_shallow_json(pending):
        return False
    if source is not None:
        source.shallow_cards = value
    return True


def _is_shallow_json(value):
    type_of = type
    scalar_types = (str, int, float, bool, type(None))
    root_type = type_of(value)
    if root_type is not dict and root_type is not list:
        return root_type in scalar_types
    seen = set()
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        kind = type_of(item)
        identity = id(item)
        if depth > 32 or identity in seen:
            return False
        seen.add(identity)
        next_depth = depth + 1
        if kind is dict:
            for key, child in item.items():
                if type_of(key) is not str:
                    return False
                child_type = type_of(child)
                if child_type is dict or child_type is list:
                    pending.append((child, next_depth))
                elif child_type not in scalar_types:
                    return False
        else:
            for child in item:
                child_type = type_of(child)
                if child_type is dict or child_type is list:
                    pending.append((child, next_depth))
                elif child_type not in scalar_types:
                    return False
    return True


def _search_clients(raw_clients, *, known_clients=None):
    clients = []
    for raw in raw_clients:
        client = known_clients.get(raw["id"]) if known_clients is not None else None
        if client is None:
            try:
                client = ClientProfile.from_dict(raw)
            except (OverflowError, TypeError, ValueError):
                raise StateFileCorruptedError("Исходная запись клиента повреждена.") from None
        if client.id != raw["id"]:
            raise StateFileCorruptedError("Недостоверный идентификатор клиента в поиске.")
        clients.append(client)
    return sorted(clients, key=lambda item: (item.name().casefold(), item.created_at, item.id))


_SearchClientProfiles = tuple[
    tuple[bytes, ...], list[ClientProfile] | None, dict[bytes, ClientProfile]
]


def _client_fingerprint(row: dict) -> bytes:
    # orjson maps non-finite floats to null. Preserve the distinction, as well
    # as large integers and escaped surrogates from the legacy decoder.
    try:
        encoded = orjson.dumps(row)
    except TypeError:
        encoded = None
    if encoded is None or b"null" in encoded:
        encoded = json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).digest()


def _reuse_search_client_profiles(
    rows: list[dict], cached: _SearchClientProfiles | None
) -> tuple[list[ClientProfile], _SearchClientProfiles]:
    # The caller has validated detached JSON inputs. Preserve object key order
    # and JSON scalar types in each fingerprint.
    fingerprints = tuple(_client_fingerprint(row) for row in rows)
    previous = {}
    if cached is not None:
        old_fingerprints, complete_profiles, previous = cached
        if complete_profiles is not None and old_fingerprints == fingerprints:
            return complete_profiles, cached

    known = {
        row["id"]: previous[fingerprint]
        for row, fingerprint in zip(rows, fingerprints, strict=True)
        if fingerprint in previous
    }
    clients = _search_clients(rows, known_clients=known)
    by_id = {client.id: client for client in clients}
    stable = {}
    # Missing dates and vehicle IDs can be generated during legacy reads.
    for row, fingerprint in zip(rows, fingerprints, strict=True):
        if fingerprint in previous:
            stable[fingerprint] = previous[fingerprint]
            continue
        if any(
            not isinstance(row.get(key), str) or not row[key].strip()
            for key in ("created_at", "updated_at")
        ):
            continue
        vehicles = row.get("vehicles", [])
        if not isinstance(vehicles, list) or any(
            not isinstance(vehicle, dict)
            or not isinstance(vehicle.get("id"), str)
            or not vehicle["id"].strip()
            for vehicle in vehicles
        ):
            continue
        stable[fingerprint] = by_id[row["id"]]
    complete = clients if len(stable) == len(rows) else None
    return clients, (fingerprints, complete, stable)


def _search_cards_before_retention(raw_cards, columns):
    """Build a complete detached view to validate colliding identities."""
    valid_columns = {column.id for column in columns}
    try:
        return [
            Card.from_dict(
                item,
                valid_columns=valid_columns,
                default_column=columns[0].id,
                fallback_position=index,
            )
            for index, item in enumerate(raw_cards)
        ]
    except (OverflowError, TypeError, ValueError):
        raise StateFileCorruptedError("Исходная запись карточки повреждена.") from None


def _detached_events(store, rows):
    if not _safe_to_detach_shallow_json(rows):
        return store._normalize_events({"events": deepcopy(rows)})[0]
    # AuditEvent.from_dict builds a new model. Only details can retain mutable
    # input, so copy that tree after applying the shared retention policy.
    events, _ = store._normalize_events({"events": rows})
    for event in events:
        event.details = detach(event.details, {})
    return events


class ReadonlyContextSnapshot(dict):
    def __init__(
        self,
        bundle,
        state,
        *,
        source_indexes=None,
        cards_index=None,
        search_cards_need_retention=False,
        profile_clients=None,
    ):
        super().__init__(bundle)
        self.search_cards_need_retention = search_cards_need_retention
        self._raw_events = state.get("events", [])
        if source_indexes is None:
            self._cards = cards_index if cards_index is not None else _index(state.get("cards"))
            self._clients = _index(state.get("clients"))
            self._events = _index(state.get("events"))
        else:
            if cards_index is not None:
                raise ValueError("Conflicting source indexes")
            self._cards, self._clients, self._events = source_indexes
        self._link_clients = {client.id: client for client in bundle["clients"]}
        self._profile_clients = profile_clients
        # Prepared searches retain models and card relations from this snapshot.
        self.client_search_indexes = {}
        self.client_search_lock = MeasuredRLock("client_search_lock")

    def events_for_card(self, store, card_id):
        from .json_store import AUDIT_EVENT_RETENTION_LIMIT

        if not isinstance(self._raw_events, list):
            raise StateFileCorruptedError("Список событий отсутствует или поврежден.")
        # Another write may have replaced the index while this reader kept its
        # snapshot. Above the global limit, other cards can displace this card's events.
        committed = store._committed_card_source
        if (
            committed is not None
            and committed[2].context_state.get("events") is self._raw_events
            and len(self._raw_events) <= AUDIT_EVENT_RETENTION_LIMIT
        ):
            return committed[2].events_for_card(store, card_id)
        events = _detached_events(store, self._raw_events)
        return [event for event in events if event.card_id == card_id]

    def profile_client_candidates(self, store, requested_id):
        if self._profile_clients is None:
            return self["clients"]
        requested = normalize_text(requested_id, default="")
        if not requested or len(requested) > 128:
            return []
        exact = self._clients.get(requested, [])
        if exact:
            clients, _ = store._normalize_clients({"clients": exact}, compare_storage=False)
            if clients:
                return clients
        key = requested.upper()
        candidates = [
            row
            for row in self._profile_clients
            if row["id"].upper() == key or short_entity_id(row["id"], prefix="CL").upper() == key
        ]
        return store._normalize_clients({"clients": candidates}, compare_storage=False)[0]

    @staticmethod
    def _source(index, key, *, alias=None):
        rows = index.get(key, [])
        if len(rows) != 1:
            raise StateFileCorruptedError("Недостоверный идентификатор в снимке состояния.")
        source = rows[0]
        raw_id = source.get("id") or (source.get(alias) if alias else "")
        if not isinstance(raw_id, str) or raw_id != key:
            raise StateFileCorruptedError("Недостоверный идентификатор в снимке состояния.")
        return source

    def require_card_identity(self, card):
        return self._source(self._cards, card.id)

    def require_card(self, card, *, include_attachments=False):
        source = self.require_card_identity(card)
        if not parse_datetime(source.get("created_at")) or not parse_datetime(
            source.get("updated_at")
        ):
            raise StateFileCorruptedError("Недостоверная версия карточки в снимке состояния.")
        order = source.get("repair_order")
        if order is not None and not isinstance(order, dict):
            raise StateFileCorruptedError("Данные заказ-наряда повреждены.")
        if order:
            _validate_snapshot_financial_fields(order)
        for field in ("client_id", "client_vehicle_id"):
            raw_value = source.get(field)
            if raw_value not in (None, "") and raw_value != getattr(card, field):
                raise StateFileCorruptedError("Недостоверная связь карточки в снимке состояния.")
        if include_attachments:
            raw_attachments = source.get("attachments")
            if raw_attachments is None:
                raw_attachments = []
            if not isinstance(raw_attachments, list) or len(raw_attachments) != len(
                card.attachments
            ):
                raise StateFileCorruptedError("Данные вложений карточки повреждены.")
            attachments = _index(raw_attachments)
            for attachment in card.attachments:
                raw = self._source(attachments, attachment.id)
                if not parse_datetime(raw.get("created_at")):
                    raise StateFileCorruptedError("Недостоверная дата вложения в снимке состояния.")

    def require_client_identity(self, client):
        return self._source(self._clients, client.id)

    def require_client_sort_key(self, client):
        source = self.require_client_identity(client)
        created_at = source.get("created_at")
        if not isinstance(created_at, str) or not created_at or created_at != client.created_at:
            raise StateFileCorruptedError("Недостоверная версия клиента в снимке состояния.")
        return source

    def require_client_version(self, client):
        source = self.require_client_sort_key(client)
        updated_at = source.get("updated_at")
        if not isinstance(updated_at, str) or not updated_at or updated_at != client.updated_at:
            raise StateFileCorruptedError("Недостоверная версия клиента в снимке состояния.")
        return source

    def require_client(self, client):
        source = self.require_client_version(client)
        raw_vehicles = source.get("vehicles", [])
        vehicles = _index(
            raw_vehicles if isinstance(raw_vehicles, list) else [raw_vehicles],
            alias="client_vehicle_id",
        )
        for vehicle in client.vehicles:
            self._source(vehicles, vehicle.id, alias="client_vehicle_id")

    def has_other_exact_client(self, client_id, selected_id):
        """Recognize only an exact, validated stored owner, never a short alias."""
        if not client_id or client_id == selected_id or client_id not in self._clients:
            return False
        source = self._source(self._clients, client_id)
        try:
            client = ClientProfile.from_dict(source)
        except (OverflowError, TypeError, ValueError):
            raise StateFileCorruptedError("Запись связанного клиента повреждена.") from None
        self.require_client(client)
        return client.id == client_id

    def require_card_client_links(self, card):
        if not card.client_id:
            if card.client_vehicle_id:
                raise StateFileCorruptedError("Связь автомобиля не подтверждена клиентом.")
            return
        source = self._source(self._clients, card.client_id)
        client = self._link_clients.get(card.client_id)
        if client is None:
            try:
                client = ClientProfile.from_dict(source)
            except (OverflowError, TypeError, ValueError):
                raise StateFileCorruptedError("Запись связанного клиента повреждена.") from None
            self._link_clients[card.client_id] = client
        if not card.client_vehicle_id:
            return
        raw = source.get("vehicles", [])
        vehicles = _index(raw if isinstance(raw, list) else [raw], alias="client_vehicle_id")
        self._source(vehicles, card.client_vehicle_id, alias="client_vehicle_id")
        if not any(vehicle.id == card.client_vehicle_id for vehicle in client.vehicles):
            raise StateFileCorruptedError("Связь автомобиля не подтверждена клиентом.")

    def card_link_warnings(self, card):
        """Allow viewing saved card fields when its former vehicle link is absent.

        The saved IDs remain untouched. A missing target conveys no linked vehicle
        data; ambiguous or normalized identities still fail the strict checks.
        Context and transaction reads continue to use require_card_client_links.
        """
        if card.client_id and card.client_vehicle_id:
            source = self._source(self._clients, card.client_id)
            raw = source.get("vehicles", [])
            vehicles = _index(raw if isinstance(raw, list) else [raw], alias="client_vehicle_id")
            if card.client_vehicle_id not in vehicles:
                for rows in self._clients.values():
                    for other in rows:
                        raw = other.get("vehicles", [])
                        candidates = _index(
                            raw if isinstance(raw, list) else [raw], alias="client_vehicle_id"
                        )
                        if card.client_vehicle_id in candidates:
                            raise StateFileCorruptedError(
                                "Связь автомобиля принадлежит другому клиенту."
                            )
                return ["client_vehicle_link_unavailable"]
        self.require_card_client_links(card)
        return []

    def require_event(self, event):
        source = self._source(self._events, event.id)
        if not parse_datetime(source.get("timestamp")):
            raise StateFileCorruptedError("Недостоверная дата события в снимке состояния.")

    def card_warnings(self, card):
        """Describe deterministic values synthesized by legacy normalization."""
        source = self._source(self._cards, card.id)
        warnings = []
        if not parse_datetime(source.get("deadline_timestamp")):
            warnings.append("deadline_calculated_from_created_at")
        order = source.get("repair_order") or {}
        for kind, rows in (
            ("row", order.get("works", [])),
            ("row", order.get("materials", [])),
            ("payment", order.get("payments", order.get("payment_history", []))),
        ):
            if not isinstance(rows, list):
                continue
            seen = set()
            for index, raw in enumerate(rows, start=1):
                if not isinstance(raw, dict):
                    continue
                model = (
                    RepairOrderRow.from_dict(raw, fallback_id=f"row-{index}")
                    if kind == "row"
                    else RepairOrderPayment.from_dict(raw, fallback_id=f"payment-{index}")
                )
                if model.is_empty():
                    continue
                actual_id = model.id or (f"payment-{index}" if kind == "payment" else "")
                raw_id = raw.get("id")
                if (
                    not isinstance(raw_id, str)
                    or raw_id != actual_id
                    or not actual_id
                    or actual_id in seen
                ):
                    warning = f"repair_order_{kind}_identity_unverified"
                    if warning not in warnings:
                        warnings.append(warning)
                seen.add(actual_id)
        raw_payments = order.get("payments", order.get("payment_history", []))
        if not normalize_repair_order_payments(raw_payments) and card.repair_order.payments:
            warning = "repair_order_payment_identity_unverified"
            if warning not in warnings:
                warnings.append(warning)
        return warnings


def reject_deeply_nested_native_json(value):
    """Apply the state depth limit to freshly decoded JSON objects."""
    if type(value) not in (dict, list):
        return
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth >= DEFAULT_JSON_MAX_DEPTH and item:
            raise ValueError("state file JSON is too deeply nested")
        values = item.values() if type(item) is dict else item
        for child in values:
            child_type = type(child)
            if child_type is dict or child_type is list:
                pending.append((child, depth + 1))


def encoder_enforces_state_depth():
    """Only skip the depth walk when this encoder rejects over-depth JSON."""
    for container_type in (dict, list, None):
        value = 0
        for index in range(DEFAULT_JSON_MAX_DEPTH + 1):
            value = (
                {"child": value}
                if container_type is dict or (container_type is None and index % 2)
                else [value]
            )
        try:
            orjson.dumps(value)
        except (TypeError, ValueError):
            continue
        return False
    return True


_ENCODER_ENFORCES_STATE_DEPTH = encoder_enforces_state_depth()


class CommittedCardSource:
    """Detached context from a verified local write, indexed for one-card reads."""

    def __init__(self, store, state, *, previous=None, content_digest=None):
        self.content_digest = content_digest
        cards = state.get("cards")
        clients = state.get("clients", [])
        events = state.get("events", [])
        if (
            not isinstance(cards, list)
            or any(not isinstance(card, dict) for card in cards)
            or not isinstance(clients, list)
            or not isinstance(events, list)
        ):
            raise StateFileCorruptedError("Снимок состояния поврежден.")
        self.context_state = {
            name: state[name]
            for name in (
                "columns",
                "cards",
                "clients",
                "events",
                "settings",
                "stickies",
                "inventory_items",
                "inventory_movements",
            )
            if name in state
        }
        self._contexts = {}
        self.shallow_cards = None
        self.card_inputs = None
        # detached_context retains a list only after checking all of its bytes.
        # Reuse its private read indexes, never the prior projection cache.
        old = previous.context_state if previous is not None else {}
        self._cards = defaultdict(list)
        same_clients = clients is old.get("clients")
        self._clients = previous._clients if same_clients else _index(clients)
        self.client_digest = previous.client_digest if same_clients else None
        # Detached JSON batches have no shared containers with newly decoded
        # rows. Preserve the list level when checking depth on the changed rows.
        old_cards = old.get("cards", ())
        checked = previous is not None and previous.shallow_cards is old_cards
        prior_keys = previous.card_inputs[1] if previous and previous.card_inputs else ()
        self.unchecked_cards = [] if checked else cards
        self.known_card_keys = {}
        self._positions = {}
        for position, card in enumerate(cards):
            if position < len(old_cards) and card is old_cards[position]:
                if prior_keys:
                    self.known_card_keys[position] = prior_keys[position]
            elif checked:
                self.unchecked_cards.append(card)
            card_id = normalize_text(card.get("id"), limit=128)
            if card_id:
                self._cards[card_id].append(card)
                self._positions.setdefault(card_id, position)
        if events is old.get("events"):
            self._events_by_card = previous._events_by_card
        else:
            self._events_by_card = defaultdict(list)
            for event in events:
                if isinstance(event, dict):
                    card_id = normalize_text(event.get("card_id"), limit=128)
                    if card_id:
                        self._events_by_card[card_id].append(event)
        self._columns, _ = store._normalize_columns(state)
        # detached_context reuses a raw row object only after a byte-for-byte
        # comparison of its entire batch. Both generations are alive here.
        self.card_views = {}
        if previous is not None and previous._columns == self._columns and previous.card_views:
            current = {id(row) for row in cards}
            for domains, known in previous.card_views.items():
                self.card_views[domains] = {
                    key: card for key, card in known.items() if key in current
                }

    def remember_cards(self, domains, cards):
        # Keep domains independent. A fallback or repaired position must
        # be computed again from the original input on the next normalization.
        models = {}
        for card in cards:
            rows = self._cards.get(card.id)
            if not rows or len(rows) != 1:
                continue
            row = rows[0]
            if (
                type(row.get("position")) is int
                and row["position"] == card.position
                and row.get("id") == card.id
                and parse_datetime(row.get("created_at"))
                and parse_datetime(row.get("updated_at"))
            ):
                models[id(row)] = card
        # The writer can be iterating a prior mapping while building its source.
        self.card_views = {**self.card_views, domains: models}

    def for_context(self, store, domains):
        """Reuse context projections while the caller retains this verified generation."""
        snapshot = self._contexts.get(domains)
        if snapshot is None:
            snapshot = build_context_snapshot(
                store,
                self.context_state,
                domains,
                read_search_clients=store._read_search_client_profiles,
            )
            self._contexts[domains] = snapshot
        return snapshot

    def events_for_card(self, store, card_id):
        return _detached_events(store, self._events_by_card.get(card_id, []))

    def for_card(self, store, requested_id):
        key = str(requested_id) if requested_id else ""
        cards = []
        if key in self._cards:
            source = ReadonlyContextSnapshot._source(self._cards, key)
            cards.append(
                Card.from_dict(
                    deepcopy(source),
                    valid_columns={column.id for column in self._columns},
                    default_column=self._columns[0].id,
                    fallback_position=self._positions[key],
                )
            )
        events = self.events_for_card(store, key)
        return ReadonlyContextSnapshot(
            {"columns": deepcopy(self._columns), "cards": cards, "clients": [], "events": events},
            {},
            source_indexes=(self._cards, self._clients, {}),
        )


def read_operator_audit_events(store) -> list[AuditEvent]:
    """Read the current audit stream for operator statistics."""
    if sys.platform == "win32":
        return store.read_bundle()["events"]
    with store._lock:
        bundle = store._read_cache_bundle
        if bundle is not None and store._current_read_bundle_cache_signature() is not None:
            return bundle["events"]
    try:
        events = store._read_context_bundle_snapshot(domains=("operator_audit_events",))["events"]
    except (FileNotFoundError, StateFileCorruptedError):
        events = None
    # Preserve the full reader's recovery and persistence for legacy events.
    return events if events is not None else store.read_bundle()["events"]


def read_posix_committed_card_snapshot(store, card_id):
    cached = store._committed_card_source
    if cached is None:
        return None
    # Keep the detached generation pinned in memory during an overlapping write.
    if cached[0] == store._repair_order_file_signature():
        snapshot = cached[2].for_card(store, card_id)
        if cached[0] == store._repair_order_file_signature():
            return snapshot
    with store._lock:
        if store._committed_card_source is cached:
            store._committed_card_source = None
    return None


def _input_digest(value, *, native=False):
    # Native commits are decoded from the exact bytes of orjson, so they
    # cannot contain non-finite floats. External files can, e.g. 1e999.
    try:
        encoded = orjson.dumps(value)
    except TypeError:
        encoded = json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")
    else:
        if not native and b"null" in encoded:
            # Validate ambiguous legacy input without changing the digest of
            # a valid record rewritten with different JSON formatting.
            json.dumps(value, allow_nan=False)
    return hashlib.sha256(encoded).digest()


def committed_source_for(store, state):
    """Only an exact detached native generation is eligible for row reuse."""
    committed = getattr(store, "_committed_card_source", None)
    if committed is not None and committed[2].context_state is state and sys.platform != "win32":
        return committed[2]
    return None


def build_repair_order_cards(store, state, *, detach_order_history):
    """Validate all raw orders before retention, including reused card views."""
    raw_cards = state.get("cards")
    if not isinstance(raw_cards, list) or any(not isinstance(card, dict) for card in raw_cards):
        raise StateFileCorruptedError("Список карточек отсутствует или поврежден.")
    if any(
        card.get("repair_order") is not None and not isinstance(card.get("repair_order"), dict)
        for card in raw_cards
    ):
        raise StateFileCorruptedError("Данные заказ-наряда повреждены.")
    source = committed_source_for(store, state) if detach_order_history else None
    known = source.card_views.get(("repair_orders",), {}) if source is not None else {}
    identities: dict[str, bool] = {}
    repair_orders = []
    for card in raw_cards:
        raw_order = card.get("repair_order") or {}
        _validate_snapshot_financial_fields(raw_order)
        previous = known.get(id(card))
        try:
            order = (
                previous.repair_order if previous is not None else RepairOrder.from_dict(raw_order)
            )
            has_order = not order.is_empty()
        except (InvalidOperation, OverflowError, ValueError):
            raise StateFileCorruptedError("Данные заказ-наряда повреждены.") from None
        card_id = card.get("id")
        normalized_id = str(card_id or "").strip()[:128]
        if has_order and (
            not isinstance(card_id, str)
            or card_id != normalized_id
            or not normalized_id
            or not parse_datetime(card.get("created_at"))
            or not parse_datetime(card.get("updated_at"))
        ):
            raise StateFileCorruptedError(
                "Невозможно безопасно прочитать карточки без идентификатора или дат."
            )
        if (
            normalized_id
            and normalized_id in identities
            and (has_order or identities[normalized_id])
        ):
            raise StateFileCorruptedError("Идентификаторы карточек заказ-нарядов неоднозначны.")
        if normalized_id:
            identities[normalized_id] = identities.get(normalized_id, False) or has_order
        repair_orders.append(order)
    columns, _ = store._normalize_columns(state)
    # Detach shared history, but skip serializing every card for a repair
    # comparison: this read-only projection never consumes the repair flag.
    cards, _ = store._normalize_cards(
        state,
        columns,
        _repair_orders=repair_orders,
        _unchanged_cards=known,
        detach_order_history=detach_order_history,
        compare_storage=False,
    )
    if source is not None:
        # Plain cards affect positions too. Reuse their verified models before
        # filtering the list, even when only a different order was changed.
        source.remember_cards(("repair_orders",), cards)
    return [card for card in cards if not card.repair_order.is_empty()]


def _card_inputs(store, state):
    rows = state.get("cards")
    if not isinstance(rows, list):
        return None
    source = committed_source_for(store, state)
    if source is not None and source.card_inputs is not None:
        return source.card_inputs
    known = source.known_card_keys if source is not None else {}
    try:
        inputs = (
            _input_digest(state.get("columns")),
            tuple(
                known.get(i) or _input_digest(row, native=source is not None)
                for i, row in enumerate(rows)
            ),
        )
    except (TypeError, ValueError, RecursionError):
        return None
    if source is not None:
        source.card_inputs = inputs
        source.known_card_keys = {}
    return inputs


def _stable_card_rows(rows):
    return all(
        isinstance(row.get("id"), str)
        and row["id"]
        and parse_datetime(row.get("created_at"))
        and parse_datetime(row.get("updated_at"))
        for row in rows
    )


def _refresh_search_cards(store, previous, rows, columns):
    """Reuse detached read-only models, never the writer's mutable bundle."""
    snapshot, old_keys, new_keys = previous
    previous_rows = dict(zip(snapshot._cards, old_keys, strict=True))
    previous_cards = {card.id: card for card in snapshot["cards"]}
    valid_columns = {column.id for column in columns}
    cards = []
    for index, (row, key) in enumerate(zip(rows, new_keys, strict=True)):
        old = previous_cards.get(row["id"])
        if (
            old is not None
            and previous_rows[row["id"]] == key
            and type(row.get("position")) is int
            and row["position"] == old.position
        ):
            # Normalization may change the position even on untouched rows.
            cards.append(copy(old))
        else:
            cards.append(
                Card.from_dict(
                    deepcopy(row),
                    valid_columns=valid_columns,
                    default_column=columns[0].id,
                    fallback_position=index,
                )
            )
    cards, _ = store._apply_card_retention(cards)
    store._normalize_card_positions(cards)
    return cards


def read_file_locked_context_snapshot(store, domain_key, *, for_search):
    from .json_store import _CLIENT_SEARCH_DOMAINS
    from .windows_state_verifier import verified_committed_file

    with store._snapshot_lock:
        with store._lock, store._process_lock.acquire(existing_only=True):
            source = None
            cached = store._committed_card_source
            native_context = "client_search" in domain_key or domain_key in {
                ("events",),
                ("settings",),
            }
            if cached is not None and sys.platform == "win32" and native_context:
                with verified_committed_file(store._state_file, cached[1]) as verified:
                    if verified is not None and verified.current():
                        source = cached[2]
                if source is None:
                    store._committed_card_source = None
            if source is None:
                if for_search or domain_key == _CLIENT_SEARCH_DOMAINS:
                    return read_locked_search_snapshot(store, domain_key)
                return build_context_snapshot(
                    store,
                    store._read_state(preserve_corrupted=False),
                    domain_key,
                    read_search_clients=store._read_search_client_profiles,
                )
        # The verified source is detached from subsequent writes.
        return source.for_context(store, domain_key)


def read_locked_search_snapshot(store, domains):
    """The caller holds the file lock. Windows timestamps alone cannot prove freshness."""
    from . import json_store

    try:
        raw = json_store.read_bytes_limited(
            store._state_file, max_bytes=json_store.JSON_STORE_STATE_MAX_BYTES, label="state file"
        )
        digest = hashlib.sha256(raw).digest()
        cached = store._locked_search_snapshot
        if cached is None or cached[0] != digest:
            store._locked_search_snapshot = None
            projections = {}
        else:
            projections = cached[1]
            if domains in projections:
                return projections[domains]
        del cached
        state = store._decode_state(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise StateFileCorruptedError("Файл состояния поврежден.") from None
    snapshot = build_context_snapshot(
        store, state, domains, read_search_clients=store._read_search_client_profiles
    )
    projections[domains] = snapshot
    store._locked_search_snapshot = digest, projections
    return snapshot


def _client_input_digest(store, state):
    source = committed_source_for(store, state)
    if source is None:
        return _input_digest(state.get("clients"))
    if source.client_digest is None:
        source.client_digest = _input_digest(state.get("clients"))
    return source.client_digest


@measure_timing("client_search_snapshot")
def build_search_snapshot(store, state):
    card_inputs = _card_inputs(store, state)
    try:
        digest = (_client_input_digest(store, state), card_inputs) if card_inputs else None
    except (TypeError, ValueError, RecursionError):
        digest = None
    cached = store._search_snapshot
    if digest and cached is not None and digest == cached[0]:
        # Suggestions also return current event counts. Keep the old view
        # immutable for readers still serving its generation.
        snapshot = copy(cached[1])
        snapshot._raw_events = state.get("events", [])
        snapshot._events = _index(snapshot._raw_events)
        store._search_snapshot = digest, snapshot
        return snapshot
    known_clients = None
    previous_cards = None
    if cached is not None and digest:
        (old_clients, old_cards), previous = cached
        if old_clients == digest[0]:
            known_clients = previous["clients"]
        if not previous.search_cards_need_retention and old_cards[0] == card_inputs[0]:
            previous_cards = previous, old_cards[1], card_inputs[1]
    store._search_snapshot = None
    snapshot = build_context_snapshot(
        store,
        state,
        ("client_search", "client_search_cards", "clients"),
        read_search_clients=store._read_search_client_profiles,
        known_clients=known_clients,
        previous_cards=previous_cards,
    )
    profiles = store._search_client_profiles
    if (
        digest
        and profiles
        and profiles[1] is snapshot["clients"]
        and _stable_card_rows(state["cards"])
    ):
        store._search_snapshot = digest, snapshot
    return snapshot


def build_context_snapshot(
    store, state, domains, *, read_search_clients=None, known_clients=None, previous_cards=None
):
    if domains == ("settings",):
        return {"settings": store._normalize_settings(state)[0]}
    if domains == ("inventory",):
        try:
            validate_state_shape(state)
        except ValueError:
            return None
        _validate_raw_financial_references(state)
        _validate_cash_transaction_ids(state)
        raw_inventory = (state.get("inventory_items", []), state.get("inventory_movements", []))
        cached = store._inventory_context_source
        if cached is not None and cached[0] == raw_inventory:
            return cached[1]
        items, _ = store._normalize_inventory_items(state)
        movements, _ = store._normalize_inventory_movements(state)
        # Legacy rows keep the regular reader's migration and identity handling.
        if [item.to_storage_dict() for item in items] != raw_inventory[0]:
            return None
        if [row.to_storage_dict() for row in movements] != raw_inventory[1]:
            return None
        snapshot = {"inventory_items": items, "inventory_movements": movements}
        # A board-only commit may change the file signature without changing stock.
        store._inventory_context_source = raw_inventory, snapshot
        return snapshot
    if domains == ("operator_audit_events",):
        try:
            validate_state_shape(state)
        except ValueError:
            return {"events": None}
        _validate_raw_financial_references(state)
        _validate_cash_transaction_ids(state)
        events, repaired = store._normalize_events(state)
        return {"events": None if repaired else events}
    needs_cards = "client_search" not in domains or "client_search_cards" in domains
    raw_cards = state.get("cards") if needs_cards else None
    if needs_cards and (
        not isinstance(raw_cards, list) or any(not isinstance(card, dict) for card in raw_cards)
    ):
        raise StateFileCorruptedError("Список карточек отсутствует или поврежден.")
    for name in ("clients", "stickies", "events"):
        if name not in domains and not (name == "clients" and "client_profile" in domains):
            continue
        if name in state and not isinstance(state[name], list):
            raise StateFileCorruptedError("Снимок состояния содержит поврежденный список.")
    raw_clients = state.get("clients", [])
    cards_index = None if needs_cards else {}
    search_cards_need_retention = False
    clients = []
    profile_clients = None
    if known_clients is not None:
        clients = known_clients
    elif "client_search" in domains:
        _require_raw_search_identities(raw_clients, unique=True)
        if not _safe_to_detach_shallow_json(raw_clients):
            # Tracing can require a copy even when JSON fingerprints remain safe.
            # Keep deep or unusual inputs on the uncached reader.
            if read_search_clients is not None and not _is_shallow_json(raw_clients):
                read_search_clients = None
            raw_clients = deepcopy(raw_clients)
        clients = (read_search_clients or _search_clients)(raw_clients)
    if "client_search_cards" in domains:
        _require_raw_search_identities(raw_cards, unique=False)
        # Capture collisions from the unnormalized source, including entries that
        # card retention may omit from the normalized snapshot.
        cards_index = _index(raw_cards)
    if needs_cards:
        columns, _ = store._normalize_columns(state)
        profile_key = _card_inputs(store, state) if domains == ("client_profile",) else None
        profile_cache = getattr(store, "_profile_cards", None)
        if cards_index is not None and any(len(rows) > 1 for rows in cards_index.values()):
            # Check candidate relations against the complete source before retention
            # can remove one side of a collision.
            cards = _search_cards_before_retention(deepcopy(raw_cards), columns)
            search_cards_need_retention = True
        elif previous_cards and previous_cards[1] == previous_cards[2]:
            cards = previous_cards[0]["cards"]
        elif profile_key and profile_cache is not None and profile_key == profile_cache[0]:
            cards = profile_cache[1]
        elif _safe_to_detach_shallow_json(raw_cards, source=committed_source_for(store, state)):
            cards = (
                _refresh_search_cards(store, previous_cards, raw_cards, columns)
                if previous_cards
                else None
            )
            if cards is None:
                # Client suggestions already have their own digest-based refresh.
                source = (
                    committed_source_for(store, state) if "client_search" not in domains else None
                )
                cards, _ = store._normalize_cards(
                    {"cards": raw_cards},
                    columns,
                    detach_order_history=True,
                    compare_storage=False,
                    _unchanged_cards=source.card_views.get(domains) if source is not None else None,
                )
                if source is not None:
                    source.remember_cards(domains, cards)
            if profile_key and _stable_card_rows(raw_cards):
                store._profile_cards = profile_key, cards
        else:
            cards, _ = store._normalize_cards(
                {"cards": deepcopy(raw_cards)}, columns, compare_storage=False
            )
    else:
        columns, cards = [], []
    if "clients" in domains and "client_search" not in domains:
        clients = store._normalize_clients({"clients": raw_clients}, compare_storage=False)[0]
    if "client_profile" in domains:
        seen = set()
        for row in raw_clients:
            raw_id = row.get("id") if isinstance(row, dict) else None
            if (
                not isinstance(raw_id, str)
                or not raw_id
                or raw_id != normalize_text(raw_id, limit=128)
                or raw_id in seen
            ):
                clients = store._normalize_clients({"clients": raw_clients}, compare_storage=False)[
                    0
                ]
                break
            seen.add(raw_id)
        else:
            profile_clients = raw_clients
    stickies = store._normalize_stickies(state)[0] if "stickies" in domains else []
    events = _detached_events(store, state.get("events", [])) if "events" in domains else []
    settings = store._normalize_settings(state)[0] if "settings" in domains else {}
    if domains == ("client_search", "clients"):
        # The compact client list never uses or indexes historical events.
        state = {"clients": raw_clients}
    # Profiles validate card and client identities but never read events.
    # Reuse only raw indexes from this exact generation, not mutable models.
    profile_source = committed_source_for(store, state) if domains == ("client_profile",) else None
    return ReadonlyContextSnapshot(
        {
            "columns": columns,
            "cards": cards,
            "clients": clients,
            "stickies": stickies,
            "events": events,
            "settings": settings,
        },
        state,
        source_indexes=(
            (profile_source._cards, profile_source._clients, {})
            if profile_source is not None
            else None
        ),
        cards_index=cards_index,
        search_cards_need_retention=search_cards_need_retention,
        profile_clients=profile_clients,
    )
