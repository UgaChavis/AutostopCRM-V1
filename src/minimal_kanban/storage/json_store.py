from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import sys
import time
from collections.abc import Callable, Iterable
from contextlib import contextmanager, nullcontext
from copy import copy, deepcopy
from dataclasses import fields
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from logging import Logger
from pathlib import Path
from threading import Lock, RLock
from typing import TYPE_CHECKING, Any, NamedTuple
from uuid import uuid4

import orjson

from ..config import get_app_data_dir, get_state_file
from ..json_safety import DEFAULT_JSON_MAX_DEPTH, reject_deeply_nested_json
from ..json_safety import json_safe_storage_value as _json_safe_value
from ..models import (
    ARCHIVED_CARD_RETENTION_LIMIT,
    AUDIT_EVENT_RETENTION_DAYS,
    AUDIT_EVENT_RETENTION_LIMIT,
    CASHBOX_NAME_LIMIT,
    DEFAULT_COLUMN_IDS,
    POSITION_MAX_VALUE,
    AuditEvent,
    Card,
    CashBox,
    CashTransaction,
    ClientProfile,
    Column,
    InventoryItem,
    InventoryMovement,
    StickyNote,
    normalize_text,
    parse_business_datetime,
    parse_datetime,
    utc_now,
)
from ..performance import MeasuredRLock, record_timing
from ..repair_order import (
    REPAIR_ORDER_PAYMENTS_LIMIT,
    REPAIR_ORDER_ROW_VALUE_LIMIT,
    REPAIR_ORDER_ROWS_LIMIT,
    RepairOrder,
    normalize_repair_order_payments,
)
from ..services.parts_store_column import ensure_parts_store_column
from ..services.ready_column import ensure_ready_column
from ..texts import COLUMN_LABELS_RU
from .cashbox_receipts import (
    CASHBOX_NOTIFICATION_SEEN_SETTING_KEY,
    CashboxReceiptStore,
    cash_transactions_digest,
    normalize_legacy_cashbox_receipts,
)
from .change_feed_projection import cached_crm_source_signatures
from .change_feed_store import ChangeFeedPendingWriteError, ChangeFeedStore
from .file_lock import ProcessFileLock
from .limited_io import (
    files_have_same_content,
    read_bytes_limited,
    stream_matches_payload,
    sync_directory,
    write_synced_temp_file,
)
from .state_shape import validate_state_shape
from .write_cache import sort_if_needed, trusted_versions, unversioned_rows

if TYPE_CHECKING:
    from .readonly_context_snapshot import CommittedCardSource, _SearchClientProfiles

SLOW_STORAGE_OPERATION_MS = 250.0
JSON_STORE_STATE_MAX_BYTES = 100 * 1024 * 1024
_SNAPSHOT_REQUIRES_FILE_LOCK = sys.platform == "win32"
_CLIENT_SEARCH_DOMAINS = ("client_search", "client_search_cards", "clients")
_CARD_CONTENT_FIELDS = tuple(
    field.name for field in fields(Card) if field.name not in {"column", "position"}
)


def default_columns() -> list[Column]:
    columns: list[Column] = []
    for position, column_id in enumerate(DEFAULT_COLUMN_IDS):
        columns.append(Column(id=column_id, label=COLUMN_LABELS_RU[column_id], position=position))
    return columns


def _json_safe_dict(value: Any) -> dict[str, Any]:
    safe = _json_safe_value(value)
    return safe if isinstance(safe, dict) else {}


def _json_safe_state(state: dict[str, Any]) -> dict[str, Any]:
    reject_deeply_nested_json(state, message="state file JSON is too deeply nested")
    return _json_safe_value(state, depth=DEFAULT_JSON_MAX_DEPTH + 1)


def _serialized_state(
    state: dict[str, Any],
    *,
    already_safe: bool = False,
    fast_serializer: bool = False,
    trusted_safe: bool = False,
    serializer_provenance: list[bool] | None = None,
    committed_source: tuple[StateFileSignature, bytes, CommittedCardSource] | None = None,
) -> tuple[dict[str, Any], bytes, str]:
    safe_state = state if already_safe else _json_safe_state(state)
    used_orjson = False
    if fast_serializer and (trusted_safe or _has_only_finite_json_values(safe_state)):
        try:
            payload = orjson.dumps(safe_state)
            used_orjson = True
        except TypeError:
            payload = _stdlib_state_payload(safe_state)
    else:
        payload = _stdlib_state_payload(safe_state)
    if len(payload) > JSON_STORE_STATE_MAX_BYTES:
        raise ValueError("state file is too large")
    if serializer_provenance is not None:
        serializer_provenance.append(used_orjson)
    # A committed source owns the original bytes and their verified digest.
    # Compare the entire serialization, even on a nominally unchanged bundle.
    if (
        committed_source is not None
        and committed_source[2].content_digest is not None
        and committed_source[1] == payload
    ):
        return safe_state, payload, committed_source[2].content_digest
    return safe_state, payload, hashlib.sha256(payload).hexdigest()


def _stdlib_state_payload(state: dict[str, Any]) -> bytes:
    return json.dumps(
        state,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _has_only_finite_json_values(value: Any) -> bool:
    # Queue containers only. Most state values are scalars and can be checked in place.
    pending: list[dict | list | tuple] = [(value,)]
    while pending:
        group = pending.pop()
        for item in group.values() if type(group) is dict else group:
            item_type = type(item)
            if item_type is str or item_type is int or item is None or item_type is bool:
                continue
            if item_type is float:
                if not math.isfinite(item):
                    return False
            elif item_type is dict or item_type is list or item_type is tuple:
                pending.append(item)
            else:
                return False
    return True


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Unsupported JSON constant: {value}")


def _domain_items(value: Any, expected_type: type) -> list[Any]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, expected_type)]


DEFAULT_STATE = {
    "schema_version": 9,
    "columns": [column.to_dict() for column in default_columns()],
    "cards": [],
    "clients": [],
    "stickies": [],
    "cashboxes": [],
    "cash_transactions": [],
    "inventory_items": [],
    "inventory_movements": [],
    "events": [],
    "settings": {
        "has_seen_onboarding": False,
        "board_scale": 1.0,
        "ai_board_control": {
            "enabled": False,
            "interval_minutes": 20,
            "cooldown_minutes": 60,
        },
        "ready_column_id": "",
    },
}


class StateFileCorruptedError(RuntimeError):
    """Raised when state.json cannot be decoded without silently resetting data."""


def _cash_transaction_ids_are_ambiguous(values: Iterable[Any]) -> bool:
    seen: set[str] = set()
    for value in values:
        transaction_id = normalize_text(value, default="", limit=128)
        if not transaction_id:
            continue
        if transaction_id in seen:
            return True
        seen.add(transaction_id)
    return False


def _validate_cash_transaction_ids(state: dict[str, Any]) -> None:
    if _cash_transaction_ids_are_ambiguous(
        item.get("id") for item in state.get("cash_transactions", [])
    ):
        raise StateFileCorruptedError("Идентификаторы кассовых движений неоднозначны.")


def _validate_cash_transaction_write_ids(transactions: Any) -> None:
    if isinstance(transactions, list) and _cash_transaction_ids_are_ambiguous(
        item.id for item in transactions if isinstance(item, CashTransaction)
    ):
        raise ValueError("Идентификаторы кассовых движений неоднозначны.")


def _validate_financial_reference(
    value: Any, *, required: bool = False, single_line: bool = False
) -> None:
    text = value.strip() if isinstance(value, str) else str(value or "").strip()
    if required and not text:
        raise StateFileCorruptedError("Финансовый идентификатор поврежден.")
    if len(text) > 128 and (not single_line or len(" ".join(text.split())) > 128):
        raise StateFileCorruptedError("Финансовый идентификатор поврежден.")


def _validate_payment_reference_lengths(order: dict[str, Any]) -> None:
    payments = order.get("payments", order.get("payment_history"))
    if not isinstance(payments, list):
        return
    for payment in payments:
        if not isinstance(payment, dict):
            continue
        for name, alias in (
            ("cashbox_id", "cashboxId"),
            ("cash_transaction_id", "cashTransactionId"),
        ):
            value = payment.get(name, payment.get(alias))
            _validate_financial_reference(value, single_line=True)


def _validate_cashbox_identities(values: Iterable[tuple[Any, Any]]) -> None:
    ids: set[str] = set()
    names: set[str] = set()
    for raw_id, raw_name in values:
        cashbox_id = normalize_text(raw_id, default="", limit=128)
        name = normalize_text(raw_name, default="")
        if len(name) > CASHBOX_NAME_LIMIT:
            raise StateFileCorruptedError("Имя кассы превышает допустимую длину.")
        name = name.casefold()
        if not cashbox_id or not name or cashbox_id in ids or name in names:
            raise StateFileCorruptedError("Идентификаторы или имена касс неоднозначны.")
        ids.add(cashbox_id)
        names.add(name)


def _validate_cash_registration_seq(value: Any) -> None:
    if type(value) is not int or value < 0:
        raise StateFileCorruptedError("Некорректный номер регистрации кассового движения.")


def _validate_raw_financial_references(state: dict[str, Any]) -> None:
    for transaction in state.get("cash_transactions", []):
        _validate_cash_registration_seq(transaction.get("registration_seq", 0))
        for name in ("id", "cashbox_id", "related_transaction_id", "transfer_group_id"):
            _validate_financial_reference(
                transaction.get(name), required=name in {"id", "cashbox_id"}
            )
    for cashbox in state.get("cashboxes", []):
        _validate_financial_reference(cashbox.get("id"), required=True)
    _validate_cashbox_identities(
        (cashbox.get("id"), cashbox.get("name")) for cashbox in state.get("cashboxes", [])
    )
    for card in state.get("cards", []):
        order = card.get("repair_order")
        if isinstance(order, dict):
            _validate_payment_reference_lengths(order)


def _validate_financial_write_references(cards: Any, cashboxes: Any, transactions: Any) -> None:
    try:
        for item in transactions or []:
            if isinstance(item, CashTransaction):
                _validate_cash_registration_seq(item.registration_seq)
                for name in ("id", "cashbox_id", "related_transaction_id", "transfer_group_id"):
                    _validate_financial_reference(
                        getattr(item, name), required=name in {"id", "cashbox_id"}
                    )
        for item in cashboxes or []:
            if isinstance(item, CashBox):
                _validate_financial_reference(item.id, required=True)
        _validate_cashbox_identities(
            (item.id, item.name) for item in cashboxes or [] if isinstance(item, CashBox)
        )
        for card in cards or []:
            if isinstance(card, Card):
                for payment in card.repair_order.payments:
                    _validate_financial_reference(payment.cashbox_id, single_line=True)
                    _validate_financial_reference(payment.cash_transaction_id, single_line=True)
    except StateFileCorruptedError as exc:
        raise ValueError(str(exc)) from None


def _snapshot_financial_value_is_valid(value: Any) -> bool:
    """Reject values which a repair-order normalizer would truncate or lose."""
    if value is None:
        return True
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return False
    text = " ".join(str(value).strip().split())
    if not text:
        return True
    if len(text) > REPAIR_ORDER_ROW_VALUE_LIMIT:
        return False
    try:
        return Decimal(text.replace(" ", "").replace(",", ".")).is_finite()
    except InvalidOperation:
        return False


def _validate_snapshot_financial_fields(order: dict[str, Any]) -> None:
    _validate_payment_reference_lengths(order)
    payments = order.get("payments", order.get("payment_history"))
    for name, rows in (
        ("works", order.get("works")),
        ("materials", order.get("materials")),
        ("payments", payments),
    ):
        if rows is None:
            continue
        limit = (
            REPAIR_ORDER_ROWS_LIMIT
            if name in {"works", "materials"}
            else REPAIR_ORDER_PAYMENTS_LIMIT
        )
        if (
            not isinstance(rows, list)
            or len(rows) > limit
            or any(not isinstance(row, dict) for row in rows)
        ):
            raise StateFileCorruptedError("Данные работ, материалов или оплат повреждены.")
        field_aliases = (
            (("quantity", "qty"), ("price",), ("total", "sum"))
            if name in {"works", "materials"}
            else (("amount", "value"),)
        )
        if any(
            not _snapshot_financial_value_is_valid(
                next((row[field] for field in aliases if field in row), None)
            )
            for row in rows
            for aliases in field_aliases
        ):
            raise StateFileCorruptedError("Суммы заказ-наряда повреждены.")
    if not normalize_repair_order_payments(payments):
        legacy_prepayment = next(
            (
                order[field]
                for field in ("prepayment", "advance_payment", "advancePayment")
                if field in order
            ),
            None,
        )
        if not _snapshot_financial_value_is_valid(legacy_prepayment):
            raise StateFileCorruptedError("Суммы заказ-наряда повреждены.")


class StateWriteConflictError(RuntimeError):
    """Raised when a cached bundle no longer matches the on-disk state."""


StateFileSignature = tuple[int, int, int, int, int] | tuple[int, int, int, int, int, str]


class CashboxReceiptVersion(NamedTuple):
    signature: StateFileSignature
    content_digest: str | None


class CashboxReceiptState(NamedTuple):
    version: CashboxReceiptVersion
    cashboxes: tuple[CashBox, ...]
    transactions: tuple[CashTransaction, ...]
    transactions_digest: bytes
    dates_valid: bool
    legacy_receipts: dict[str, dict[str, str]]


class JsonStore:
    def close(self) -> None:
        """Release this store's idle SQLite keeper without changing persisted data."""
        self._change_feed_store.close()

    def __init__(self, state_file: Path | None = None, logger: Logger | None = None) -> None:
        self._state_file = state_file or get_state_file()
        self._logger = logger
        self._lock = MeasuredRLock("store_lock")
        # Serialize independent snapshot builds without blocking live writers.
        self._snapshot_lock = RLock()
        self._process_lock = ProcessFileLock(
            self._state_file.with_suffix(".lock"), metric_name="file_lock"
        )
        self.cashbox_receipts = CashboxReceiptStore(self._state_file)
        self._cashbox_receipt_snapshot_lock = RLock()
        self._cashbox_receipt_snapshot: CashboxReceiptState | None = None
        self._cashbox_references: tuple[CashboxReceiptVersion, tuple[CashBox, ...]] | None = None
        self._cashbox_handoff_lock = Lock()
        self._pending_cashbox_state: tuple[CashboxReceiptVersion, dict, str] | None = None
        self._cashbox_receipt_source: tuple[CashboxReceiptVersion, dict] | None = None
        self._committed_state_digest: str | None = None
        self._change_feed_store = ChangeFeedStore(self._state_file.with_name("change_feed.sqlite3"))
        self._change_feed_initialized = False
        self._change_feed_state_signature: StateFileSignature | None = None
        self._read_cache_signature: StateFileSignature | None = None
        self._read_cache_bundle: dict[str, Any] | None = None
        self._repair_order_snapshot_signature: StateFileSignature | None = None
        self._repair_order_snapshot_cards: list[Card] | None = None
        self._context_snapshot_signature: StateFileSignature | None = None
        self._context_snapshots: dict[tuple[str, ...], tuple[StateFileSignature, Any]] = {}
        self._context_snapshot_state: dict | None = None
        self._inventory_context_source = None
        self._search_snapshot = None
        self._locked_search_snapshot = None
        self._profile_cards = None
        self._cold_card_signature = None
        self._cold_card_digest = None
        self._search_client_profiles: _SearchClientProfiles | None = None
        self._committed_card_source = None
        self._pending_committed_payload = None
        self._validated_state_signature: StateFileSignature | None = None
        self._validated_state_digest: str | None = None
        self._trusted_card_versions: dict[str, tuple[int, str]] = {}
        self._trusted_client_versions: dict[str, tuple[int, str]] = {}
        self._trusted_sticky_versions: dict[str, tuple[int, str]] = {}
        self._trusted_cashbox_versions: dict[str, tuple[int, str]] = {}
        self._trusted_cash_transaction_objects: set[int] = set()
        self._trusted_inventory_item_versions: dict[str, tuple[int, str]] = {}
        self._trusted_inventory_movement_objects: set[int] = set()
        self._trusted_event_objects: set[int] = set()
        self._storage_dict_cache: dict[str, dict[int, tuple[Any, Any, dict[str, Any]]]] = {}
        self._source_signature_cache: dict = {}
        self._card_projection_cache: dict = {}
        get_app_data_dir().mkdir(parents=True, exist_ok=True)
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._state_file.exists():
            with self._process_lock.acquire():
                if not self._state_file.exists():
                    self._change_feed_store.initialize_baseline([], state=DEFAULT_STATE)
                    self._change_feed_initialized = True
                    self._write_state(DEFAULT_STATE)

    @property
    def base_dir(self) -> Path:
        return self._state_file.parent

    @property
    def change_feed_store(self) -> ChangeFeedStore:
        return self._change_feed_store

    def cards_for_viewer(self, cards: list[Card], viewer: str | None) -> list[Card]:
        return self._change_feed_store.cards_for_viewer(cards, viewer)

    def mark_card_seen(self, card: Card, actor: str, signature: StateFileSignature) -> bool:
        with self._lock, self._process_lock.acquire():
            if not signature or self._bundle_signature() != signature:
                raise StateWriteConflictError("Card notification changed.")
            return self._change_feed_store.mark_card_seen(
                actor, card.id, card.created_at, card.seen_by_users[actor]
            )

    def reconcile_change_feed(self) -> None:
        """Publish a recovered/external state change before serving owner feed reads."""

        with self._lock:
            with self._process_lock.acquire():
                current_signature = self._state_signature()
                if (
                    current_signature is not None
                    and current_signature == self._change_feed_state_signature
                    and (
                        not _SNAPSHOT_REQUIRES_FILE_LOCK
                        or self._digest_matches(self._committed_state_digest)
                    )
                    and not self._change_feed_store.has_pending_state_write()
                ):
                    return
                self._reconcile_change_feed_locked()

    def _reconcile_change_feed_locked(self) -> None:
        state = self._read_state()
        self._reconcile_change_feed_state_locked(state)

    def _reconcile_change_feed_state_locked(self, state: dict[str, Any]) -> None:
        # Disk and cashbox reads already checked JSON depth.
        if not _has_only_finite_json_values(state):
            state = _json_safe_state(state)
        fingerprint = self._validated_state_digest
        if fingerprint is None:
            raise FileNotFoundError("Файл состояния отсутствует.")
        if self._change_feed_store.has_pending_state_write():
            sync_directory(self._state_file.parent)
        self._change_feed_store.reconcile_state(
            fingerprint,
            state.get("events"),
            state=state,
        )
        self._change_feed_initialized = True
        self._change_feed_state_signature = self._validated_state_signature
        self._committed_state_digest = fingerprint

    def read_bundle(self) -> dict[str, Any]:
        return self.read_bundle_with_signature()[0]

    def _current_read_bundle_cache_signature(self) -> StateFileSignature | None:
        """Check a cached response against the current POSIX state file."""
        if _SNAPSHOT_REQUIRES_FILE_LOCK:
            return None
        cached = self._read_cache_signature
        if cached is None or cached != self._state_signature():
            return None
        # Check the handoff after stat as the ordinary bundle read does.
        with self._cashbox_handoff_lock:
            if self._pending_cashbox_state is None:
                return cached
        return None

    def _cached_cashbox_bundle(self, version: CashboxReceiptVersion) -> dict | None:
        """Borrow normalized models under the service lock without waiting on the file."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            if self._current_read_bundle_cache_signature() == version.signature:
                return self._read_cache_bundle
            return None
        finally:
            self._lock.release()

    def _cashbox_receipt_state_matches(self, version: CashboxReceiptVersion) -> bool:
        if self._repair_order_file_signature() != version.signature:
            return False
        return self._digest_matches(version.content_digest)

    def _digest_matches(self, digest):
        from .committed_context import matches_digest

        return matches_digest(self, digest)

    def _bundle_signature(self, *, cached=False) -> StateFileSignature | None:
        # Windows path ctime is creation time. Bind snapshots and detached drafts
        # to the exact bytes, even after an in-place edit with restored mtime.
        signature = self._read_cache_signature if cached else self._state_signature()
        if not _SNAPSHOT_REQUIRES_FILE_LOCK or signature is None:
            return signature
        digest = self._cold_card_digest
        if not digest or signature != self._read_cache_signature:
            return None
        if not cached and not self._digest_matches(digest):
            return None
        return (*signature, digest)

    def _capture_cashbox_state_file(self) -> tuple[CashboxReceiptVersion, bytes]:
        # POSIX writers replace atomically. Capture the inode actually read.
        with self._state_file.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if info.st_size > JSON_STORE_STATE_MAX_BYTES:
                raise ValueError("Cashbox state exceeds the configured limit.")
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise StateWriteConflictError("Cashbox receipt state was replaced.")
            signature = (
                info.st_dev,
                info.st_ino,
                info.st_mtime_ns,
                info.st_ctime_ns,
                info.st_size,
            )
            if _SNAPSHOT_REQUIRES_FILE_LOCK:
                # fstat and Path.stat expose different Windows ctime semantics.
                signature = self._repair_order_file_signature()
                if signature is None:
                    raise StateWriteConflictError("Cashbox receipt state was replaced.")
            digest = hashlib.sha256(raw).hexdigest() if _SNAPSHOT_REQUIRES_FILE_LOCK else None
            return CashboxReceiptVersion(signature, digest), raw

    def _read_cashbox_source(
        self, cached_version: CashboxReceiptVersion | None, *, full_state: bool = False
    ) -> tuple[CashboxReceiptVersion, dict | None]:
        guard = self._process_lock.acquire() if _SNAPSHOT_REQUIRES_FILE_LOCK else nullcontext()
        with guard:
            if cached_version is not None and self._cashbox_receipt_state_matches(cached_version):
                return cached_version, None
            receipt = None if full_state else self._cashbox_receipt_source
            for source in (receipt, self._pending_cashbox_state):
                if source is not None and self._cashbox_receipt_state_matches(source[0]):
                    return source[0], source[1]
            try:
                version, raw = self._capture_cashbox_state_file()
            except (FileNotFoundError, ValueError) as exc:
                raise StateFileCorruptedError("Файл состояния отсутствует или поврежден.") from exc
        try:
            state = self._decode_state(raw)
            validate_state_shape(state)
            _validate_raw_financial_references(state)
            _validate_cash_transaction_ids(state)
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise StateFileCorruptedError("Данные кассовых движений повреждены.") from exc
        # The next full reader can normalize these verified bytes under its normal locks.
        digest = version.content_digest or hashlib.sha256(raw).hexdigest()
        with self._cashbox_handoff_lock:
            self._pending_cashbox_state = (version, state, digest)
        return version, state

    def read_cashbox_receipt_state(self) -> CashboxReceiptState:
        """Read one committed cash ledger, without repairs or change-feed publication."""
        with self._cashbox_receipt_snapshot_lock:
            cached = self._cashbox_receipt_snapshot
            version, state = self._read_cashbox_source(cached.version if cached else None)
            if state is None:
                assert cached is not None
                return cached
            try:
                cashboxes, _ = self._normalize_cashboxes(state)
                digest = self._cash_transactions_digest(state.get("cash_transactions", []))
                if cached is not None and digest == cached.transactions_digest:
                    transactions, dates_valid = cached.transactions, cached.dates_valid
                else:
                    transactions, dates_valid = self._cashbox_receipt_transactions(state)
            except (ValueError, TypeError, OverflowError, RecursionError) as exc:
                raise StateFileCorruptedError("Данные кассовых движений повреждены.") from exc
            snapshot = CashboxReceiptState(
                version,
                tuple(cashboxes),
                transactions,
                digest,
                dates_valid,
                normalize_legacy_cashbox_receipts(state.get("settings", {})),
            )
            self._cashbox_receipt_snapshot = snapshot
            self._cashbox_references = version, snapshot.cashboxes
            return snapshot

    _cash_transactions_digest = staticmethod(cash_transactions_digest)

    def _cashbox_receipt_transactions(
        self, state: dict
    ) -> tuple[tuple[CashTransaction, ...], bool]:
        invalid_dates = {
            normalize_text(row.get("id"), limit=128)
            for row in state.get("cash_transactions", [])
            if parse_business_datetime(row.get("created_at")) is None
        }
        transactions, repaired = self._normalize_cash_transactions(state)
        if repaired:
            raise ValueError("Cash transaction data requires repair.")
        if invalid_dates:
            for item in transactions:
                if item.id in invalid_dates:
                    item.created_at = ""
        return tuple(transactions), not invalid_dates

    def read_cashbox_references(self) -> tuple[CashBox, ...]:
        """Read cashbox identities without building the notification ledger."""
        with self._cashbox_receipt_snapshot_lock:
            cached = self._cashbox_references
            version, state = self._read_cashbox_source(cached[0] if cached else None)
            if state is None:
                assert cached is not None
                return cached[1]
            cashboxes, _ = self._normalize_cashboxes(state)
            result = tuple(cashboxes)
            self._cashbox_references = version, result
            return result

    @contextmanager
    def fence_cashbox_receipt_state(self, snapshot: CashboxReceiptState):
        """Fence the already prepared receipt replacement against state writers."""
        with self._lock, self._process_lock.acquire():
            if not self._cashbox_receipt_state_matches(snapshot.version):
                raise StateWriteConflictError("Cashbox receipt state was replaced.")
            yield

    def _read_context_bundle_snapshot(self, *, domains, for_search=False):
        """Return a private snapshot for read-only service code; never mutate its models."""
        from .readonly_context_snapshot import build_context_snapshot, build_search_snapshot

        domain_key = tuple(sorted(domains))
        if _SNAPSHOT_REQUIRES_FILE_LOCK:
            from .readonly_context_snapshot import read_file_locked_context_snapshot

            return read_file_locked_context_snapshot(self, domain_key, for_search=for_search)
        # Capture the file signature and its detached snapshot as one pair.
        # A writer preparing a replacement can leave this version current.
        cached = self._context_snapshots.get(domain_key)
        if cached is not None and cached[0] == self._repair_order_file_signature():
            return cached[1]
        with self._snapshot_lock:
            # A validated cold generation can serve both this projection and
            # subsequent single-card reads from one byte-verified decode.
            self._warm_context_source()
            with self._lock:
                signature = self._repair_order_file_signature()
                if signature is not None and signature == self._context_snapshot_signature:
                    cached = self._context_snapshots.get(domain_key)
                    if cached is not None:
                        return cached[1]
                else:
                    # Release the previous generation before allocating the next.
                    self._context_snapshots.clear()
                    self._context_snapshot_state = None
                    self._context_snapshot_signature = None
                state = self._decoded_context_for_signature(signature)
            # POSIX writers replace the file atomically. Parse this independent
            # version outside the store lock; publish only if it is still current.
            if state is None:
                state = self._read_state(preserve_corrupted=False)
            if domain_key == _CLIENT_SEARCH_DOMAINS:
                snapshot = build_search_snapshot(self, state)
            else:
                snapshot = build_context_snapshot(
                    self, state, domain_key, read_search_clients=self._read_search_client_profiles
                )
            with self._lock:
                if signature is not None and signature == self._repair_order_file_signature():
                    self._context_snapshot_signature = signature
                    # Each variant indexes the same immutable raw dictionaries,
                    # rather than retaining another decoded full state file.
                    self._context_snapshot_state = state
                    self._context_snapshots[domain_key] = (signature, snapshot)
            return snapshot

    def _warm_context_source(self):
        if not _SNAPSHOT_REQUIRES_FILE_LOCK and self._cold_card_signature is not None:
            from .committed_context import warm_posix_card_source

            warm_posix_card_source(self)

    def _decoded_context_for_signature(self, signature):
        # Called under the store lock. A missing signature keeps the file-lock path.
        if signature is None:
            return None
        committed = self._committed_card_source
        if committed is not None and committed[0] != signature:
            # An external replacement bypasses the normal commit path. Readers
            # already using the previous generation keep their local reference.
            self._committed_card_source = committed = None
        if signature == self._context_snapshot_signature:
            return self._context_snapshot_state
        return committed[2].context_state if committed is not None else None

    def _read_search_client_profiles(self, rows: list[dict]) -> list[ClientProfile]:
        from .readonly_context_snapshot import _reuse_search_client_profiles

        # The caller holds _snapshot_lock, so the new cache replaces one generation.
        clients, self._search_client_profiles = _reuse_search_client_profiles(
            rows, self._search_client_profiles
        )
        return clients

    def _read_single_card_snapshot(self, card_id, *, committed_only: bool = False):
        """Use an independently verified local commit, or the normal safe snapshot."""
        if _SNAPSHOT_REQUIRES_FILE_LOCK and sys.platform == "win32":
            from .committed_context import read_windows_card_snapshot

            result = read_windows_card_snapshot(self, card_id, committed_only=committed_only)
            if result is not None:
                return result
        elif not _SNAPSHOT_REQUIRES_FILE_LOCK:
            from .readonly_context_snapshot import read_posix_committed_card_snapshot

            if not committed_only:
                self._warm_context_source()
            result = read_posix_committed_card_snapshot(self, card_id)
            if result is not None:
                return result
        return None if committed_only else self._read_context_bundle_snapshot(domains=("events",))

    def _prime_committed_card_source(self, payload, *, state=None):
        from .committed_context import prime_committed_card_source

        prime_committed_card_source(self, payload, state=state)

    def read_repair_order_cards_snapshot(self) -> list[Card]:
        """Return detached order models; callers may safely change them."""
        return self._project_repair_order_cards_snapshot(deepcopy)

    def _project_repair_order_cards_snapshot(self, projector: Callable[[list[Card]], Any]) -> Any:
        """Project a snapshot without exposing or changing its cached models.

        POSIX caches an atomic file version while its signature remains current.
        Windows retains the existing writer/file-lock boundary.
        """
        if not _SNAPSHOT_REQUIRES_FILE_LOCK:
            cards = None
            with self._lock:
                signature = self._repair_order_snapshot_signature
                if signature is not None and signature == self._repair_order_file_signature():
                    cards = self._repair_order_snapshot_cards
            if cards is not None:
                return projector(cards)
        guard = (
            self._process_lock.acquire(existing_only=True)
            if _SNAPSHOT_REQUIRES_FILE_LOCK
            else nullcontext()
        )
        with self._snapshot_lock:
            self._warm_context_source()
            with self._lock:
                signature = (
                    None if _SNAPSHOT_REQUIRES_FILE_LOCK else self._repair_order_file_signature()
                )
                cards = (
                    self._repair_order_snapshot_cards
                    if signature is not None and signature == self._repair_order_snapshot_signature
                    else None
                )
                shared_state = self._decoded_context_for_signature(signature)
            if cards is None:
                state = shared_state
                if _SNAPSHOT_REQUIRES_FILE_LOCK:
                    with self._lock, guard:
                        state = self._read_state(preserve_corrupted=False)
                cards = self._build_repair_order_cards_snapshot(
                    state, detach_order_history=shared_state is not None
                )
                with self._lock:
                    if signature is not None and signature == self._repair_order_file_signature():
                        self._repair_order_snapshot_signature = signature
                        self._repair_order_snapshot_cards = cards
        return projector(cards)

    def _build_repair_order_cards_snapshot(
        self, state: dict | None = None, *, detach_order_history: bool = False
    ) -> list[Card]:
        from .readonly_context_snapshot import build_repair_order_cards

        if state is None:
            state = self._read_state(preserve_corrupted=False)
        return build_repair_order_cards(self, state, detach_order_history=detach_order_history)

    def read_bundle_with_signature(self) -> tuple[dict[str, Any], StateFileSignature | None]:
        # Retry only the read and its automatic repairs. Business writes never replay.
        try:
            return self._read_bundle_once()
        except StateWriteConflictError:
            return self._read_bundle_once()

    def _read_bundle_once(self) -> tuple[dict[str, Any], StateFileSignature | None]:
        started_at = time.perf_counter()
        with self._lock:
            with self._process_lock.acquire():
                signature = self._state_signature()
                with self._cashbox_handoff_lock:
                    pending = self._pending_cashbox_state
                    self._pending_cashbox_state = None
                if (
                    signature is not None
                    and signature == self._read_cache_signature
                    and self._read_cache_bundle is not None
                ):
                    if _SNAPSHOT_REQUIRES_FILE_LOCK:
                        if self._digest_matches(self._cold_card_digest):
                            return self._read_cache_bundle, self._bundle_signature(cached=True)
                    elif (
                        pending is None
                        or self._cashbox_receipt_source is not None
                        and self._cashbox_receipt_state_matches(self._cashbox_receipt_source[0])
                    ):
                        return self._read_cache_bundle, signature
                if pending is not None and self._cashbox_receipt_state_matches(pending[0]):
                    state = pending[1]
                    self._validated_state_signature = pending[0].signature
                    self._validated_state_digest = pending[2]
                else:
                    state = self._read_state()
                if (
                    pending is not None
                    or not self._change_feed_initialized
                    or self._validated_state_signature != self._change_feed_state_signature
                    or (
                        _SNAPSHOT_REQUIRES_FILE_LOCK
                        and self._validated_state_digest != self._committed_state_digest
                    )
                    or self._change_feed_store.has_pending_state_write()
                ):
                    self._reconcile_change_feed_state_locked(state)
                columns, columns_repaired = self._normalize_columns(state)
                cards, cards_repaired = self._normalize_cards(state, columns)
                clients, clients_repaired = self._normalize_clients(state)
                stickies, stickies_repaired = self._normalize_stickies(state)
                cashboxes, cashboxes_repaired = self._normalize_cashboxes(state)
                cash_transactions, cash_transactions_repaired = self._normalize_cash_transactions(
                    state
                )
                inventory_items, inventory_items_repaired = self._normalize_inventory_items(state)
                (
                    inventory_movements,
                    inventory_movements_repaired,
                ) = self._normalize_inventory_movements(state)
                events, events_repaired = self._normalize_events(state)
                settings, settings_repaired = self._normalize_settings(state)
                ready_column_repaired = ensure_ready_column(columns, settings)[1]
                if ensure_parts_store_column(columns):
                    columns_repaired = True
                if (
                    columns_repaired
                    or cards_repaired
                    or clients_repaired
                    or stickies_repaired
                    or cashboxes_repaired
                    or cash_transactions_repaired
                    or inventory_items_repaired
                    or inventory_movements_repaired
                    or events_repaired
                    or settings_repaired
                    or ready_column_repaired
                ):
                    state = {
                        "schema_version": DEFAULT_STATE["schema_version"],
                        "columns": [column.to_dict() for column in columns],
                        "cards": [card.to_storage_dict() for card in cards],
                        "clients": [client.to_storage_dict() for client in clients],
                        "stickies": [sticky.to_storage_dict() for sticky in stickies],
                        "cashboxes": [cashbox.to_storage_dict() for cashbox in cashboxes],
                        "cash_transactions": [
                            transaction.to_storage_dict() for transaction in cash_transactions
                        ],
                        "inventory_items": [item.to_storage_dict() for item in inventory_items],
                        "inventory_movements": [
                            movement.to_storage_dict() for movement in inventory_movements
                        ],
                        "events": [event.to_dict() for event in events],
                        "settings": settings,
                    }
                    self._write_state(state, expected_signature=self._validated_state_signature)
                bundle = {
                    "columns": columns,
                    "cards": cards,
                    "clients": clients,
                    "stickies": stickies,
                    "cashboxes": cashboxes,
                    "cash_transactions": cash_transactions,
                    "inventory_items": inventory_items,
                    "inventory_movements": inventory_movements,
                    "events": events,
                    "settings": settings,
                }
                # A later stat may describe a replacement, not the models we normalized.
                self._set_read_cache(bundle, self._validated_state_signature, state)
                self._cold_card_signature = self._read_cache_signature
                self._log_slow_operation("read_bundle", started_at)
                return bundle, self._bundle_signature(cached=True)

    def write_bundle(
        self,
        *,
        columns: list[Column],
        cards: list[Card],
        clients: list[ClientProfile] | None = None,
        stickies: list[StickyNote] | None = None,
        cashboxes: list[CashBox] | None = None,
        cash_transactions: list[CashTransaction] | None = None,
        inventory_items: list[InventoryItem] | None = None,
        inventory_movements: list[InventoryMovement] | None = None,
        events: list[AuditEvent],
        settings: dict[str, Any] | None = None,
        expected_signature: StateFileSignature | None = None,
    ) -> dict[str, Any]:
        started_at = time.perf_counter()
        with self._lock:
            with self._process_lock.acquire():
                if (
                    expected_signature is not None
                    and expected_signature != self._bundle_signature()
                ):
                    raise StateWriteConflictError("Detached state no longer matches state.json.")
                # The caller may already have mutated the cached domain objects. Drop
                # their provenance before any fallible normalization or I/O so a
                # failed legacy write can never be observed as persisted state.
                self._invalidate_read_cache()
                _validate_cash_transaction_write_ids(cash_transactions)
                _validate_financial_write_references(cards, cashboxes, cash_transactions)
                normalize_started_at = time.perf_counter()
                current_state: dict[str, Any] | None = None
                if (
                    settings is None
                    or clients is None
                    or stickies is None
                    or cashboxes is None
                    or cash_transactions is None
                    or inventory_items is None
                    or inventory_movements is None
                ):
                    current_state = self._read_state()
                if clients is None:
                    assert current_state is not None
                    clients, _ = self._normalize_clients(current_state)
                if settings is None:
                    assert current_state is not None
                    settings, _ = self._normalize_settings(current_state)
                if stickies is None:
                    assert current_state is not None
                    stickies, _ = self._normalize_stickies(current_state)
                if cashboxes is None:
                    assert current_state is not None
                    cashboxes, _ = self._normalize_cashboxes(current_state)
                if cash_transactions is None:
                    assert current_state is not None
                    cash_transactions, _ = self._normalize_cash_transactions(current_state)
                if inventory_items is None:
                    assert current_state is not None
                    inventory_items, _ = self._normalize_inventory_items(current_state)
                if inventory_movements is None:
                    assert current_state is not None
                    inventory_movements, _ = self._normalize_inventory_movements(current_state)
                normalized_columns = self._normalize_columns_payload(columns)
                normalized_cards = self._normalize_cards_payload(cards, normalized_columns)
                normalized_clients = self._normalize_clients_payload(clients or [])
                normalized_stickies = self._normalize_stickies_payload(stickies or [])
                normalized_cashboxes = self._normalize_cashboxes_payload(cashboxes or [])
                normalized_cash_transactions = self._normalize_cash_transactions_payload(
                    cash_transactions or [], normalized_cashboxes
                )
                normalized_inventory_items = self._normalize_inventory_items_payload(
                    inventory_items or []
                )
                normalized_inventory_movements = self._normalize_inventory_movements_payload(
                    inventory_movements or [], normalized_inventory_items
                )
                normalized_events = self._normalize_events_payload(events)
                normalized_settings = self._normalize_settings_payload(settings)
                bundle = {
                    "columns": normalized_columns,
                    "cards": normalized_cards,
                    "clients": normalized_clients,
                    "stickies": normalized_stickies,
                    "cashboxes": normalized_cashboxes,
                    "cash_transactions": normalized_cash_transactions,
                    "inventory_items": normalized_inventory_items,
                    "inventory_movements": normalized_inventory_movements,
                    "events": normalized_events,
                    "settings": normalized_settings,
                }
                normalize_ms = (time.perf_counter() - normalize_started_at) * 1000
                record_timing("normalize", normalize_ms)
                state_started_at = time.perf_counter()
                state = self._state_from_bundle(bundle)
                state_conversion_ms = (time.perf_counter() - state_started_at) * 1000
                record_timing("serialize", state_conversion_ms)
                json_serialize_ms, write_ms = self._write_state(
                    state, expected_signature=expected_signature
                )
                self._set_read_cache(bundle, self._validated_state_signature, state)
                self._cold_card_signature = self._validated_state_signature
                total_ms = (time.perf_counter() - started_at) * 1000
                record_timing("storage", total_ms)
                self._log_write_metrics(
                    mode="normalized",
                    total_ms=total_ms,
                    normalize_ms=normalize_ms,
                    serialize_ms=state_conversion_ms + json_serialize_ms,
                    write_ms=write_ms,
                )
                return bundle

    def write_cached_bundle(
        self,
        source_bundle: dict[str, Any],
        *,
        columns: list[Column],
        cards: list[Card],
        clients: list[ClientProfile],
        stickies: list[StickyNote],
        cashboxes: list[CashBox],
        cash_transactions: list[CashTransaction],
        inventory_items: list[InventoryItem],
        inventory_movements: list[InventoryMovement],
        events: list[AuditEvent],
        settings: dict[str, Any],
        expected_signature: StateFileSignature | None = None,
    ) -> dict[str, Any]:
        """Persist a bundle already normalized by this store, failing closed on drift."""

        started_at = time.perf_counter()
        with self._lock:
            with self._process_lock.acquire():
                current_signature = self._bundle_signature()
                if (
                    source_bundle is not self._read_cache_bundle
                    or (expected_signature is not None and current_signature != expected_signature)
                    or current_signature is None
                    or current_signature != self._bundle_signature(cached=True)
                ):
                    self._invalidate_read_cache()
                    record_timing("storage", (time.perf_counter() - started_at) * 1000)
                    raise StateWriteConflictError(
                        "Cached state no longer matches state.json; reload before writing."
                    )
                try:
                    _validate_cash_transaction_write_ids(cash_transactions)
                    _validate_financial_write_references(cards, cashboxes, cash_transactions)
                    normalize_started_at = time.perf_counter()
                    bundle = self._prepare_cached_bundle(
                        columns=columns,
                        cards=cards,
                        clients=clients,
                        stickies=stickies,
                        cashboxes=cashboxes,
                        cash_transactions=cash_transactions,
                        inventory_items=inventory_items,
                        inventory_movements=inventory_movements,
                        events=events,
                        settings=settings,
                    )
                    normalize_ms = (time.perf_counter() - normalize_started_at) * 1000
                    record_timing("normalize", normalize_ms)
                    state_started_at = time.perf_counter()
                    state = self._state_from_bundle(bundle)
                    state_conversion_ms = (time.perf_counter() - state_started_at) * 1000
                    record_timing("serialize", state_conversion_ms)
                    json_serialize_ms, write_ms = self._write_state(
                        state,
                        already_safe=True,
                        fast_serializer=True,
                        trusted_safe=True,
                        expected_signature=current_signature,
                    )
                except Exception:
                    self._invalidate_read_cache()
                    record_timing("storage", (time.perf_counter() - started_at) * 1000)
                    raise
                source_bundle.clear()
                source_bundle.update(bundle)
                self._set_read_cache(source_bundle, self._validated_state_signature, state)
                try:
                    self._prime_committed_card_source(self._pending_committed_payload, state=state)
                except Exception:
                    # A committed write must never be reported as failed because
                    # an optional read cache could not be prepared.
                    self._committed_card_source = None
                finally:
                    self._pending_committed_payload = None
                total_ms = (time.perf_counter() - started_at) * 1000
                record_timing("storage", total_ms)
                self._log_write_metrics(
                    mode="cached",
                    total_ms=total_ms,
                    normalize_ms=normalize_ms,
                    serialize_ms=state_conversion_ms + json_serialize_ms,
                    write_ms=write_ms,
                )
                return source_bundle

    def read_cards(self) -> list[Card]:
        return self.read_bundle()["cards"]

    def write_cards(self, cards: list[Card]) -> None:
        bundle = self.read_bundle()
        self.write_bundle(
            columns=bundle["columns"],
            cards=cards,
            clients=bundle["clients"],
            stickies=bundle["stickies"],
            events=bundle["events"],
            settings=bundle["settings"],
        )

    def read_columns(self) -> list[Column]:
        return self.read_bundle()["columns"]

    def write_columns(self, columns: list[Column]) -> None:
        bundle = self.read_bundle()
        self.write_bundle(
            columns=columns,
            cards=bundle["cards"],
            clients=bundle["clients"],
            stickies=bundle["stickies"],
            events=bundle["events"],
            settings=bundle["settings"],
        )

    def read_events(self) -> list[AuditEvent]:
        return self.read_bundle()["events"]

    def write_events(self, events: list[AuditEvent]) -> None:
        bundle = self.read_bundle()
        self.write_bundle(
            columns=bundle["columns"],
            cards=bundle["cards"],
            clients=bundle["clients"],
            stickies=bundle["stickies"],
            events=events,
            settings=bundle["settings"],
        )

    def get_setting(self, key: str, default=None):
        bundle = self.read_bundle()
        return bundle["settings"].get(key, default)

    def set_setting(self, key: str, value) -> None:
        bundle = self.read_bundle()
        normalized_key = str(key or "").strip()
        if not normalized_key:
            return
        bundle["settings"][normalized_key] = _json_safe_value(value)
        self.write_bundle(
            columns=bundle["columns"],
            cards=bundle["cards"],
            clients=bundle["clients"],
            stickies=bundle["stickies"],
            events=bundle["events"],
            settings=bundle["settings"],
        )

    def read_stickies(self) -> list[StickyNote]:
        return self.read_bundle()["stickies"]

    def write_stickies(self, stickies: list[StickyNote]) -> None:
        bundle = self.read_bundle()
        self.write_bundle(
            columns=bundle["columns"],
            cards=bundle["cards"],
            clients=bundle["clients"],
            stickies=stickies,
            cashboxes=bundle["cashboxes"],
            cash_transactions=bundle["cash_transactions"],
            events=bundle["events"],
            settings=bundle["settings"],
        )

    def read_cashboxes(self) -> list[CashBox]:
        return self.read_bundle()["cashboxes"]

    def read_cash_transactions(self) -> list[CashTransaction]:
        return self.read_bundle()["cash_transactions"]

    def read_inventory_items(self) -> list[InventoryItem]:
        return self.read_bundle()["inventory_items"]

    def read_inventory_movements(self) -> list[InventoryMovement]:
        return self.read_bundle()["inventory_movements"]

    def read_clients(self) -> list[ClientProfile]:
        return self.read_bundle()["clients"]

    def write_clients(self, clients: list[ClientProfile]) -> None:
        bundle = self.read_bundle()
        self.write_bundle(
            columns=bundle["columns"],
            cards=bundle["cards"],
            clients=clients,
            stickies=bundle["stickies"],
            cashboxes=bundle["cashboxes"],
            cash_transactions=bundle["cash_transactions"],
            events=bundle["events"],
            settings=bundle["settings"],
        )

    @staticmethod
    def _validated_domain_list(values: list[Any], expected_type: type, label: str) -> list[Any]:
        if not isinstance(values, list) or any(
            not isinstance(item, expected_type) for item in values
        ):
            raise ValueError(f"Cached {label} bundle contains an invalid item type.")
        return list(values)

    @staticmethod
    def _require_unique(values: list[Any], key, label: str) -> None:
        seen: set[Any] = set()
        for item in values:
            marker = key(item)
            if marker in seen:
                raise ValueError(f"Cached {label} bundle contains a duplicate key.")
            seen.add(marker)

    def _prepare_cached_bundle(
        self,
        *,
        columns: list[Column],
        cards: list[Card],
        clients: list[ClientProfile],
        stickies: list[StickyNote],
        cashboxes: list[CashBox],
        cash_transactions: list[CashTransaction],
        inventory_items: list[InventoryItem],
        inventory_movements: list[InventoryMovement],
        events: list[AuditEvent],
        settings: dict[str, Any],
    ) -> dict[str, Any]:
        trusted_columns = self._validated_domain_list(columns, Column, "columns")
        if not trusted_columns:
            raise ValueError("Cached columns bundle cannot be empty.")
        self._require_unique(trusted_columns, lambda item: item.id, "columns")
        self._require_unique(trusted_columns, lambda item: item.label.casefold(), "column labels")
        for position, column in enumerate(trusted_columns):
            column.position = position
        trusted_columns = self._normalize_columns_payload(trusted_columns)

        trusted_cards = self._validated_domain_list(cards, Card, "cards")
        self._require_unique(trusted_cards, lambda item: item.id, "cards")
        valid_column_ids = {column.id for column in trusted_columns}
        if any(card.column not in valid_column_ids for card in trusted_cards):
            raise ValueError("Cached cards bundle references an unknown column.")
        for index, card in enumerate(trusted_cards):
            if self._trusted_card_versions.get(card.id) == (id(card), card.updated_at):
                continue
            payload = self._routing_only_card_payload(card)
            if payload is None:
                trusted_cards[index] = Card.from_dict(
                    card.to_storage_dict(),
                    valid_columns=valid_column_ids,
                    default_column=trusted_columns[0].id,
                    fallback_position=index,
                )
            else:
                # Reuse this verified snapshot later in the same locked write.
                # Position normalization still invalidates its version if needed;
                # any failed write clears the whole speculative payload cache.
                self._storage_dict_cache["cards"][id(card)] = (
                    card,
                    self._card_storage_version(card),
                    payload,
                )
        trusted_cards, _ = self._apply_card_retention(trusted_cards)
        self._normalize_card_positions(trusted_cards)

        trusted_clients = self._validated_domain_list(clients, ClientProfile, "clients")
        self._require_unique(trusted_clients, lambda item: item.id, "clients")
        trusted_clients = [
            client
            if self._trusted_client_versions.get(client.id) == (id(client), client.updated_at)
            else ClientProfile.from_dict(client.to_storage_dict())
            for client in trusted_clients
        ]
        sort_if_needed(
            trusted_clients, key=lambda item: (item.name().casefold(), item.created_at, item.id)
        )

        trusted_stickies = self._validated_domain_list(stickies, StickyNote, "stickies")
        self._require_unique(trusted_stickies, lambda item: item.id, "stickies")
        trusted_stickies = [
            sticky
            if self._trusted_sticky_versions.get(sticky.id) == (id(sticky), sticky.updated_at)
            else StickyNote.from_dict(sticky.to_storage_dict())
            for sticky in trusted_stickies
        ]

        trusted_cashboxes = self._validated_domain_list(cashboxes, CashBox, "cashboxes")
        self._require_unique(trusted_cashboxes, lambda item: item.id, "cashboxes")
        self._require_unique(trusted_cashboxes, lambda item: item.name.casefold(), "cashbox names")
        trusted_cashboxes = [
            cashbox
            if self._trusted_cashbox_versions.get(cashbox.id) == (id(cashbox), cashbox.updated_at)
            else CashBox.from_dict(cashbox.to_storage_dict())
            for cashbox in trusted_cashboxes
        ]
        trusted_cashboxes = self._normalize_cashboxes_payload(trusted_cashboxes)

        trusted_cash_transactions = self._validated_domain_list(
            cash_transactions, CashTransaction, "cash transactions"
        )
        self._require_unique(trusted_cash_transactions, lambda item: item.id, "cash transactions")
        valid_cashbox_ids = {item.id for item in trusted_cashboxes}
        if any(item.cashbox_id not in valid_cashbox_ids for item in trusted_cash_transactions):
            raise ValueError("Cached cash transaction references an unknown cashbox.")
        trusted_cash_transactions = [
            transaction
            if id(transaction) in self._trusted_cash_transaction_objects
            else CashTransaction.from_dict(transaction.to_storage_dict())
            for transaction in trusted_cash_transactions
        ]
        sort_if_needed(trusted_cash_transactions, key=lambda item: (item.created_at, item.id))

        trusted_inventory_items = self._validated_domain_list(
            inventory_items, InventoryItem, "inventory items"
        )
        self._require_unique(trusted_inventory_items, lambda item: item.id, "inventory items")
        trusted_inventory_items = [
            item
            if self._trusted_inventory_item_versions.get(item.id) == (id(item), item.updated_at)
            else InventoryItem.from_dict(item.to_storage_dict())
            for item in trusted_inventory_items
        ]
        sort_if_needed(
            trusted_inventory_items,
            key=lambda item: (item.name.casefold(), item.catalog_number.casefold(), item.id),
        )

        trusted_inventory_movements = self._validated_domain_list(
            inventory_movements, InventoryMovement, "inventory movements"
        )
        self._require_unique(
            trusted_inventory_movements, lambda item: item.id, "inventory movements"
        )
        valid_inventory_ids = {item.id for item in trusted_inventory_items}
        if any(item.item_id not in valid_inventory_ids for item in trusted_inventory_movements):
            raise ValueError("Cached inventory movement references an unknown item.")
        trusted_inventory_movements = [
            movement
            if id(movement) in self._trusted_inventory_movement_objects
            else InventoryMovement.from_dict(movement.to_storage_dict())
            for movement in trusted_inventory_movements
        ]
        sort_if_needed(trusted_inventory_movements, key=lambda item: (item.created_at, item.id))

        trusted_events = self._validated_domain_list(events, AuditEvent, "events")
        self._require_unique(trusted_events, lambda item: item.id, "events")
        trusted_events = [
            event
            if id(event) in self._trusted_event_objects
            else AuditEvent.from_dict(_json_safe_dict(event.to_dict()))
            for event in trusted_events
        ]
        trusted_events, _ = self._apply_event_retention(trusted_events)
        normalized_settings = self._normalize_settings_payload(settings)
        return {
            "columns": trusted_columns,
            "cards": trusted_cards,
            "clients": trusted_clients,
            "stickies": trusted_stickies,
            "cashboxes": trusted_cashboxes,
            "cash_transactions": trusted_cash_transactions,
            "inventory_items": trusted_inventory_items,
            "inventory_movements": trusted_inventory_movements,
            "events": trusted_events,
            "settings": normalized_settings,
        }

    def _routing_only_card_payload(self, card: Card) -> dict[str, Any] | None:
        """Reuse normalized content only for a shallow, ordering-only copy."""
        trusted = self._trusted_card_versions.get(card.id)
        cached = self._storage_dict_cache.get("cards", {}).get(trusted[0]) if trusted else None
        if (
            cached is None
            or type(card.position) is not int
            or not 0 <= card.position <= POSITION_MAX_VALUE
        ):
            return None
        original, version, payload = cached
        if version != self._card_storage_version(original) or not all(
            getattr(card, name) is getattr(original, name) for name in _CARD_CONTENT_FIELDS
        ):
            return None
        reordered = {**payload, "column": card.column, "position": card.position}
        # A shallow copy shares mutable branches: identity alone cannot prove
        # that a caller did not edit a tag/order/profile through those aliases.
        return reordered if card.to_storage_dict() == reordered else None

    @staticmethod
    def _card_storage_version(card: Card) -> tuple:
        return (
            card.updated_at,
            card.column,
            card.position,
            card.is_unread,
            tuple(sorted(card.seen_by_users.items())),
        )

    def _storage_payloads(
        self,
        name: str,
        values: list[Any],
        converter,
    ) -> list[dict[str, Any]]:
        previous = self._storage_dict_cache.get(name, {})
        if name in {"events", "cash_transactions"}:
            self._storage_dict_cache[name], rows = unversioned_rows(values, previous, converter)
            return rows
        current: dict[int, tuple[Any, Any, dict[str, Any]]] = {}
        payloads: list[dict[str, Any]] = []
        for item in values:
            if isinstance(item, Card):
                version = self._card_storage_version(item)
            else:
                version = getattr(item, "updated_at", None)
            if version is None:
                payloads.append(converter(item))
                continue
            item_id = id(item)
            cached = previous.get(item_id)
            if cached is not None and cached[0] is item and cached[1] == version:
                payload = cached[2]
            else:
                payload = self._routing_only_card_payload(item) if isinstance(item, Card) else None
                if payload is None:
                    payload = converter(item)
                cached = (item, version, payload)
            current[item_id] = cached
            payloads.append(payload)
        self._storage_dict_cache[name] = current
        return payloads

    def _state_from_bundle(self, bundle: dict[str, Any]) -> dict[str, Any]:
        return {
            "schema_version": DEFAULT_STATE["schema_version"],
            "columns": self._storage_payloads(
                "columns", bundle["columns"], lambda item: item.to_dict()
            ),
            "cards": self._storage_payloads(
                "cards", bundle["cards"], lambda item: item.to_storage_dict()
            ),
            "clients": self._storage_payloads(
                "clients", bundle["clients"], lambda item: item.to_storage_dict()
            ),
            "stickies": self._storage_payloads(
                "stickies", bundle["stickies"], lambda item: item.to_storage_dict()
            ),
            "cashboxes": self._storage_payloads(
                "cashboxes", bundle["cashboxes"], lambda item: item.to_storage_dict()
            ),
            "cash_transactions": self._storage_payloads(
                "cash_transactions",
                bundle["cash_transactions"],
                lambda item: item.to_storage_dict(),
            ),
            "inventory_items": self._storage_payloads(
                "inventory_items", bundle["inventory_items"], lambda item: item.to_storage_dict()
            ),
            "inventory_movements": self._storage_payloads(
                "inventory_movements",
                bundle["inventory_movements"],
                lambda item: item.to_storage_dict(),
            ),
            "events": self._storage_payloads(
                "events", bundle["events"], lambda item: item.to_dict()
            ),
            "settings": bundle["settings"],
        }

    def _read_state(self, *, preserve_corrupted: bool = True) -> dict:
        signature = self._state_signature()
        if signature is None:
            if not preserve_corrupted:
                raise FileNotFoundError("Файл состояния отсутствует.")
            self._validated_state_signature = self._validated_state_digest = None
            return deepcopy(DEFAULT_STATE)
        digest = None
        try:
            raw = read_bytes_limited(
                self._state_file, max_bytes=JSON_STORE_STATE_MAX_BYTES, label="state file"
            )
            # Bind both the feed and the cache to these exact bytes. A second
            # open during reconciliation could already read a different file.
            digest = hashlib.sha256(raw).hexdigest() if preserve_corrupted else None
            payload = self._decode_state(raw)
            del raw
            if preserve_corrupted:
                # Full normalization/feed publication may write every domain.
                # Read-only snapshots validate just their requested domains and
                # must retain access when unrelated legacy data is malformed.
                validate_state_shape(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, RecursionError):
            if not preserve_corrupted:
                raise StateFileCorruptedError("Файл состояния поврежден.") from None
            self._validated_state_signature = self._validated_state_digest = None
            if signature != self._state_signature() or (
                digest is not None and not self._digest_matches(digest)
            ):
                raise StateWriteConflictError("File changed during validation.") from None
            backup = self._preserve_corrupted_state(digest)
            self._log_warning(
                "Файл состояния поврежден, резервная копия сохранена: %s",
                backup.name,
            )
            raise StateFileCorruptedError(
                f"Файл состояния поврежден; резервная копия сохранена как {backup.name}."
            ) from None
        if preserve_corrupted:
            _validate_raw_financial_references(payload)
            _validate_cash_transaction_ids(payload)
            self._validated_state_signature = signature
            self._validated_state_digest = digest
        return payload

    @staticmethod
    def _decode_state(raw_state: str | bytes) -> dict:
        from .committed_context import verified_native_state
        from .readonly_context_snapshot import reject_deeply_nested_native_json

        payload = verified_native_state(raw_state) if isinstance(raw_state, bytes) else None
        if payload is None:
            text = raw_state.decode("utf-8") if isinstance(raw_state, bytes) else raw_state
            payload = json.loads(text, parse_constant=_reject_json_constant)
            reject_deeply_nested_native_json(payload)
            if not isinstance(payload, dict):
                raise ValueError("state file must contain an object")
        return payload

    def _corrupted_backup_path(self) -> Path:
        backup = self._state_file.with_suffix(".corrupted.json")
        if not backup.exists():
            return backup
        stem = self._state_file.with_suffix("").name
        for index in range(2, 1000):
            candidate = self._state_file.with_name(f"{stem}.corrupted-{index}.json")
            if not candidate.exists():
                return candidate
        return self._state_file.with_name(f"{stem}.corrupted-{time.time_ns()}.json")

    def _preserve_corrupted_state(self, digest: str | None) -> Path:
        stem = self._state_file.with_suffix("").name
        for candidate in sorted(self._state_file.parent.glob(f"{stem}.corrupted*.json")):
            if candidate.is_file() and files_have_same_content(self._state_file, candidate):
                return candidate

        backup = self._corrupted_backup_path()
        temp_backup = backup.with_name(f".{backup.name}.{uuid4().hex}.tmp")
        try:
            shutil.copyfile(self._state_file, temp_backup)
            if digest is not None:
                with temp_backup.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                        raise StateWriteConflictError("File changed during corruption backup.")
            temp_backup.replace(backup)
        finally:
            temp_backup.unlink(missing_ok=True)
        return backup

    def _write_state(
        self,
        state: dict,
        *,
        already_safe: bool = False,
        fast_serializer: bool = False,
        trusted_safe: bool = False,
        preserve_posix_metadata: bool = False,
        require_directory_sync: bool = False,
        expected_signature: StateFileSignature | None = None,
    ) -> tuple[float, float]:
        self._pending_committed_payload = None
        existing_signature = self._state_signature()
        if expected_signature is not None and expected_signature[:5] != existing_signature:
            raise StateWriteConflictError("File changed before saving.")
        expected_digest = self._validated_state_digest
        if expected_signature is not None and len(expected_signature) == 6:
            expected_digest = expected_signature[5]
        if existing_signature is not None and existing_signature != self._validated_state_signature:
            self._read_state()
        serialize_started_at = time.perf_counter()
        serializer_provenance: list[bool] = []
        safe_state, payload, fingerprint = _serialized_state(
            state,
            already_safe=already_safe,
            fast_serializer=fast_serializer,
            trusted_safe=trusted_safe,
            serializer_provenance=serializer_provenance,
            committed_source=self._committed_card_source if trusted_safe else None,
        )
        if not self._change_feed_initialized:
            if self._state_file.exists():
                self._reconcile_change_feed_locked()
            else:
                self._change_feed_store.initialize_baseline([], state=safe_state)
                self._change_feed_initialized = True
        payload_bytes = len(payload)
        serialize_ms = (time.perf_counter() - serialize_started_at) * 1000
        record_timing("serialize", serialize_ms)
        feed_prepare_started_at = time.perf_counter()
        source_signatures = (
            (lambda: cached_crm_source_signatures(safe_state, self._source_signature_cache))
            if trusted_safe
            else None
        )
        unchanged = False

        def mark_unchanged() -> None:
            nonlocal unchanged
            unchanged = True

        try:
            self._change_feed_store.prepare_state_write(
                fingerprint,
                safe_state.get("events"),
                state=safe_state,
                source_signatures=source_signatures,
                on_unchanged=mark_unchanged,
                card_projection_cache=self._card_projection_cache if trusted_safe else None,
            )
        except ChangeFeedPendingWriteError:
            unchanged = False
            self._reconcile_change_feed_locked()
            # Recovery completes the normal write path, even for identical bytes.
            self._change_feed_store.prepare_state_write(
                fingerprint,
                safe_state.get("events"),
                state=safe_state,
                source_signatures=source_signatures,
            )
        finally:
            record_timing(
                "change_feed_prepare",
                (time.perf_counter() - feed_prepare_started_at) * 1000,
            )
        if (
            unchanged
            and existing_signature is not None
            and existing_signature
            == self._validated_state_signature
            == self._change_feed_state_signature
            == self._state_signature()
        ):
            if _SNAPSHOT_REQUIRES_FILE_LOCK and not self._digest_matches(fingerprint):
                raise StateWriteConflictError("File contents changed before no-op write.")
            # SQL confirmed these exact bytes were committed without a pending
            # outbox; the still-validated file already contains the requested state.
            record_timing("write", 0.0)
            record_timing("change_feed_commit", 0.0)
            if trusted_safe and serializer_provenance == [True]:
                self._pending_committed_payload = payload
            self._validated_state_digest = self._committed_state_digest = fingerprint
            return serialize_ms, 0.0
        temp_file = self._state_file.with_name(f".{self._state_file.name}.{uuid4().hex}.tmp")
        write_started_at = time.perf_counter()
        try:
            write_synced_temp_file(
                temp_file, payload, self._state_file if preserve_posix_metadata else None
            )
            if existing_signature != self._state_signature() or (
                _SNAPSHOT_REQUIRES_FILE_LOCK
                and expected_signature is not None
                and not self._digest_matches(expected_digest)
            ):
                raise StateWriteConflictError("File changed while preparing state.")
            temp_file.replace(self._state_file)
        except Exception:
            try:
                self._change_feed_store.abort_state_write(fingerprint)
            except Exception as abort_exc:  # pragma: no cover - restart reconciliation is durable
                self._log_warning("Change-feed outbox abort deferred: %s", abort_exc)
            raise
        finally:
            try:
                temp_file.unlink(missing_ok=True)
            except OSError as exc:
                self._log_warning("State temporary-file cleanup deferred: %s", exc)
            write_ms = (time.perf_counter() - write_started_at) * 1000
            record_timing("write", write_ms)
        # replace() is the commit point. A subsequent stat/cleanup problem must
        # not invite a duplicate payment or roll back its already referenced audit.
        try:
            sync_directory(self._state_file.parent)
            written_signature = self._state_signature()
            if written_signature is not None:
                with self._state_file.open("rb") as stream:
                    if not stream_matches_payload(stream, payload):
                        written_signature = None
        except (OSError, MemoryError) as exc:
            if require_directory_sync:
                # Offline migration must report a failed durability barrier.
                self._change_feed_state_signature = self._validated_state_signature = None
                raise
            self._log_warning("Committed state verification deferred: %s", exc)
            written_signature = None
        self._change_feed_state_signature = written_signature
        if written_signature is None or written_signature[-1] != payload_bytes:
            self._log_warning("Committed state needs readback; durable feed stage retained.")
            self._change_feed_state_signature = None
            self._validated_state_signature = None
            return serialize_ms, write_ms
        feed_commit_started_at = time.perf_counter()
        try:
            self._change_feed_store.commit_state_write(fingerprint)
        except Exception as exc:  # pragma: no cover - staged outbox recovers on next access
            self._log_warning(
                "Change-feed publish deferred; durable outbox will reconcile: %s",
                exc,
            )
        finally:
            record_timing(
                "change_feed_commit",
                (time.perf_counter() - feed_commit_started_at) * 1000,
            )
        self._validated_state_signature = written_signature
        self._validated_state_digest = self._committed_state_digest = fingerprint
        if trusted_safe and serializer_provenance == [True]:
            self._pending_committed_payload = payload
        return serialize_ms, write_ms

    def _state_signature(self) -> StateFileSignature | None:
        try:
            info = self._state_file.stat()
        except FileNotFoundError:
            return None
        return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size

    _repair_order_file_signature = _state_signature

    def _invalidate_read_cache(self) -> None:
        self._locked_search_snapshot = None
        self._pending_cashbox_state = None
        self._card_projection_cache.clear()
        self._read_cache_signature = None
        self._read_cache_bundle = None
        self._cashbox_receipt_source = None
        self._repair_order_snapshot_signature = None
        self._repair_order_snapshot_cards = None
        self._context_snapshot_signature = None
        self._context_snapshots.clear()
        self._context_snapshot_state = None
        self._cold_card_signature = None
        self._cold_card_digest = None
        self._committed_card_source = None
        self._pending_committed_payload = None
        self._trusted_card_versions.clear()
        self._trusted_client_versions.clear()
        self._trusted_sticky_versions.clear()
        self._trusted_cashbox_versions.clear()
        self._trusted_cash_transaction_objects.clear()
        self._trusted_inventory_item_versions.clear()
        self._trusted_inventory_movement_objects.clear()
        self._trusted_event_objects.clear()
        self._storage_dict_cache.clear()

    def _cashbox_source_from_bundle(self, state, signature):
        # Retain only the cash domains of this already validated state. Build the
        # receipt models lazily, outside the business writer's lock.
        current = self._repair_order_file_signature()
        if (
            current is not None
            and current == signature
            and signature == self._change_feed_state_signature
            and self._committed_state_digest is not None
        ):
            version = CashboxReceiptVersion(
                current, self._committed_state_digest if _SNAPSHOT_REQUIRES_FILE_LOCK else None
            )
            return (
                version,
                {
                    "cashboxes": state.get("cashboxes", []),
                    "cash_transactions": state.get("cash_transactions", []),
                    "settings": {
                        CASHBOX_NOTIFICATION_SEEN_SETTING_KEY: deepcopy(
                            state.get("settings", {}).get(CASHBOX_NOTIFICATION_SEEN_SETTING_KEY)
                        )
                    },
                },
            )
        return None

    def _set_read_cache(
        self,
        bundle: dict[str, Any],
        signature: StateFileSignature | None,
        state: dict,
    ) -> None:
        # A newly loaded or committed bundle retires all independent snapshots.
        self._locked_search_snapshot = None
        self._pending_cashbox_state = None
        self._context_snapshot_signature = None
        self._context_snapshots.clear()
        self._context_snapshot_state = None
        self._repair_order_snapshot_signature = None
        self._repair_order_snapshot_cards = None
        self._cold_card_signature = None
        self._cold_card_digest = self._validated_state_digest
        self._read_cache_signature = signature
        self._read_cache_bundle = bundle
        try:
            self._cashbox_receipt_source = self._cashbox_source_from_bundle(state, signature)
        except Exception:
            # This optional cache must never turn a committed business write into a failure.
            self._cashbox_receipt_source = None
        self._trusted_card_versions = trusted_versions(bundle["cards"], self._trusted_card_versions)
        self._trusted_client_versions = trusted_versions(
            bundle["clients"], self._trusted_client_versions
        )
        self._trusted_sticky_versions = trusted_versions(
            bundle["stickies"], self._trusted_sticky_versions
        )
        self._trusted_cashbox_versions = trusted_versions(
            bundle["cashboxes"], self._trusted_cashbox_versions
        )
        self._trusted_cash_transaction_objects = {
            id(transaction) for transaction in bundle["cash_transactions"]
        }
        self._trusted_inventory_item_versions = trusted_versions(
            bundle["inventory_items"], self._trusted_inventory_item_versions
        )
        self._trusted_inventory_movement_objects = {
            id(movement) for movement in bundle["inventory_movements"]
        }
        self._trusted_event_objects = {id(event) for event in bundle["events"]}

    def _log_write_metrics(
        self,
        *,
        mode: str,
        total_ms: float,
        normalize_ms: float,
        serialize_ms: float,
        write_ms: float,
    ) -> None:
        if self._logger is None:
            return
        try:
            state_size = self._state_file.stat().st_size
        except OSError:
            state_size = 0
        self._logger.debug(
            "json_store_write_metrics mode=%s total_ms=%.1f normalize_ms=%.1f "
            "serialize_ms=%.1f write_ms=%.1f state_bytes=%s",
            mode,
            total_ms,
            normalize_ms,
            serialize_ms,
            write_ms,
            state_size,
        )

    def _log_slow_operation(self, operation: str, started_at: float) -> None:
        duration_ms = (time.perf_counter() - started_at) * 1000
        if duration_ms < SLOW_STORAGE_OPERATION_MS or self._logger is None:
            return
        try:
            state_size = self._state_file.stat().st_size
        except OSError:
            state_size = 0
        self._logger.info(
            "json_store_slow_operation operation=%s duration_ms=%.1f state_bytes=%s",
            operation,
            duration_ms,
            state_size,
        )

    def _normalize_columns(self, state: dict) -> tuple[list[Column], bool]:
        raw_columns = state.get("columns", [])
        repaired = False
        if not isinstance(raw_columns, list):
            self._log_warning(
                "Повреждено поле columns в state.json, список колонок будет восстановлен."
            )
            raw_columns = []
            repaired = True

        parsed_columns: list[Column] = []
        seen_ids: set[str] = set()
        seen_labels: set[str] = set()

        for index, item in enumerate(raw_columns):
            if not isinstance(item, dict):
                repaired = True
                self._log_warning(
                    "Пропущена поврежденная колонка с индексом %s в state.json.", index
                )
                continue
            try:
                column = Column.from_dict(item, fallback_position=index)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                self._log_warning(
                    "Пропущена некорректная колонка с индексом %s в state.json.", index
                )
                continue
            normalized_label = column.label.casefold()
            if column.id in seen_ids or normalized_label in seen_labels:
                repaired = True
                self._log_warning("Пропущена дублирующаяся колонка с id=%s.", column.id)
                continue
            seen_ids.add(column.id)
            seen_labels.add(normalized_label)
            parsed_columns.append(column)

        if not parsed_columns:
            repaired = True
            parsed_columns = default_columns()

        parsed_columns.sort(key=lambda item: (item.position, item.label.casefold(), item.id))
        if ensure_parts_store_column(parsed_columns):
            repaired = True
        for position, column in enumerate(parsed_columns):
            if column.position != position:
                repaired = True
                column.position = position
        return parsed_columns, repaired

    def _normalize_columns_payload(self, columns: list[Column]) -> list[Column]:
        if not columns:
            return default_columns()
        normalized: list[Column] = []
        seen_ids: set[str] = set()
        seen_labels: set[str] = set()
        for position, column in enumerate(_domain_items(columns, Column)):
            candidate = Column.from_dict(column.to_dict(), fallback_position=position)
            if candidate.id in seen_ids or candidate.label.casefold() in seen_labels:
                continue
            candidate.position = position
            seen_ids.add(candidate.id)
            seen_labels.add(candidate.label.casefold())
            normalized.append(candidate)
        if not normalized:
            return default_columns()
        ensure_parts_store_column(normalized)
        return normalized

    def _normalize_cards(
        self,
        state: dict,
        columns: list[Column],
        *,
        _repair_orders: list[RepairOrder] | None = None,
        _unchanged_cards: dict[int, Card] | None = None,
        detach_order_history: bool = False,
        compare_storage: bool = True,
    ) -> tuple[list[Card], bool]:
        raw_cards = state.get("cards", [])
        repaired = False
        if not isinstance(raw_cards, list):
            self._log_warning(
                "Повреждено поле cards в state.json, список карточек будет восстановлен."
            )
            raw_cards = []
            repaired = True

        valid_column_ids = {column.id for column in columns}
        default_column_id = columns[0].id
        cards: list[Card] = []
        for index, item in enumerate(raw_cards):
            if not isinstance(item, dict):
                repaired = True
                self._log_warning(
                    "Пропущена поврежденная карточка с индексом %s в state.json.", index
                )
                continue
            if _unchanged_cards and id(item) in _unchanged_cards:
                # Only read-only projections pass detached models. Positions
                # can change during reordering, so copy the outer card.
                cards.append(copy(_unchanged_cards[id(item)]))
                continue
            order_arg = (
                {"_repair_order": _repair_orders[index]} if _repair_orders is not None else {}
            )
            card = Card.from_dict(
                item,
                valid_columns=valid_column_ids,
                default_column=default_column_id,
                fallback_position=index,
                **order_arg,
            )
            if detach_order_history:
                order = card.repair_order
                order.cycles = deepcopy(order.cycles)
                order.payroll_postings = deepcopy(order.payroll_postings)
                order.active_correction = deepcopy(order.active_correction)
            cards.append(card)
            if compare_storage and item != card.to_storage_dict():
                repaired = True
        cards, retention_repaired = self._apply_card_retention(cards)
        if retention_repaired:
            repaired = True
        if self._normalize_card_positions(cards):
            repaired = True
        return cards, repaired

    def _normalize_cards_payload(self, cards: list[Card], columns: list[Column]) -> list[Card]:
        valid_columns = {column.id for column in columns}
        default_column = columns[0].id
        normalized: list[Card] = []
        for index, card in enumerate(_domain_items(cards, Card)):
            normalized.append(
                Card.from_dict(
                    card.to_storage_dict(),
                    valid_columns=valid_columns,
                    default_column=default_column,
                    fallback_position=index,
                )
            )
        normalized, _ = self._apply_card_retention(normalized)
        self._normalize_card_positions(normalized)
        return normalized

    def _normalize_card_positions(self, cards: list[Card]) -> bool:
        changed = False
        indexes = {id(card): index for index, card in enumerate(cards)}
        cards_by_column: dict[str, list[Card]] = {}
        for card in cards:
            cards_by_column.setdefault(card.column, []).append(card)
        for column_cards in cards_by_column.values():
            ordered = sorted(
                column_cards,
                key=lambda item: (item.position, item.created_at, item.updated_at, item.id),
            )
            for position, card in enumerate(ordered):
                if card.position != position:
                    if self._trusted_card_versions.get(card.id) == (id(card), card.updated_at):
                        detached = copy(card)
                        cards[indexes[id(card)]] = detached
                        card = detached
                    card.position = position
                    changed = True
        return changed

    def _apply_card_retention(self, cards: list[Card]) -> tuple[list[Card], bool]:
        active_cards = [card for card in cards if not card.archived]
        archived_cards = [card for card in cards if card.archived]
        archived_cards.sort(
            key=lambda item: (
                parse_datetime(item.updated_at) or parse_datetime(item.created_at) or utc_now(),
                item.id,
            ),
            reverse=True,
        )
        archived_repair_order_cards = [
            card for card in archived_cards if not card.repair_order.is_empty()
        ]
        archived_plain_cards = [card for card in archived_cards if card.repair_order.is_empty()]
        retained_cards = (
            active_cards
            + archived_repair_order_cards
            + archived_plain_cards[:ARCHIVED_CARD_RETENTION_LIMIT]
        )
        return retained_cards, len(retained_cards) != len(cards)

    def _normalize_clients(
        self, state: dict, *, compare_storage: bool = True
    ) -> tuple[list[ClientProfile], bool]:
        """Skip storage comparisons only when the caller ignores the repair flag."""
        raw_clients = state.get("clients", [])
        repaired = False
        if not isinstance(raw_clients, list):
            raw_clients = []
            repaired = True
        clients: list[ClientProfile] = []
        seen_ids: set[str] = set()
        for index, item in enumerate(raw_clients):
            if not isinstance(item, dict):
                repaired = True
                self._log_warning("Пропущен поврежденный клиент с индексом %s в state.json.", index)
                continue
            try:
                client = ClientProfile.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                self._log_warning("Пропущен некорректный клиент с индексом %s в state.json.", index)
                continue
            if client.id in seen_ids:
                repaired = True
                self._log_warning("Пропущен дублирующийся клиент с id=%s.", client.id)
                continue
            seen_ids.add(client.id)
            clients.append(client)
            if compare_storage and item != client.to_storage_dict():
                repaired = True
        clients.sort(key=lambda item: (item.name().casefold(), item.created_at, item.id))
        return clients, repaired

    def _normalize_clients_payload(self, clients: list[ClientProfile]) -> list[ClientProfile]:
        normalized: list[ClientProfile] = []
        seen_ids: set[str] = set()
        for client in _domain_items(clients, ClientProfile):
            candidate = ClientProfile.from_dict(client.to_storage_dict())
            if candidate.id in seen_ids:
                continue
            seen_ids.add(candidate.id)
            normalized.append(candidate)
        normalized.sort(key=lambda item: (item.name().casefold(), item.created_at, item.id))
        return normalized

    def _normalize_stickies(self, state: dict) -> tuple[list[StickyNote], bool]:
        raw_stickies = state.get("stickies", [])
        repaired = False
        if not isinstance(raw_stickies, list):
            self._log_warning(
                "Полевое stickies в state.json повреждено, список стикеров будет восстановлен."
            )
            raw_stickies = []
            repaired = True

        parsed_stickies: list[StickyNote] = []
        seen_ids: set[str] = set()
        for index, item in enumerate(raw_stickies):
            if not isinstance(item, dict):
                repaired = True
                self._log_warning("Пропущен поврежденный стикер с индексом %s в state.json.", index)
                continue
            try:
                sticky = StickyNote.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                self._log_warning("Пропущен некорректный стикер с индексом %s в state.json.", index)
                continue
            if sticky.id in seen_ids:
                repaired = True
                self._log_warning("Пропущен дублирующийся стикер с id=%s.", sticky.id)
                continue
            seen_ids.add(sticky.id)
            parsed_stickies.append(sticky)

        return parsed_stickies, repaired

    def _normalize_cashboxes(self, state: dict) -> tuple[list[CashBox], bool]:
        raw_cashboxes = state.get("cashboxes", [])
        repaired = False
        if not isinstance(raw_cashboxes, list):
            raw_cashboxes = []
            repaired = True
        parsed_cashboxes: list[CashBox] = []
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for index, item in enumerate(raw_cashboxes):
            if not isinstance(item, dict):
                repaired = True
                continue
            try:
                cashbox = CashBox.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                continue
            if cashbox.order != index:
                repaired = True
                cashbox.order = index
            normalized_name = cashbox.name.casefold()
            if cashbox.id in seen_ids or normalized_name in seen_names:
                repaired = True
                continue
            seen_ids.add(cashbox.id)
            seen_names.add(normalized_name)
            parsed_cashboxes.append(cashbox)
        parsed_cashboxes.sort(key=lambda item: (item.order, item.name.casefold(), item.id))
        return parsed_cashboxes, repaired

    def _normalize_cash_transactions(self, state: dict) -> tuple[list[CashTransaction], bool]:
        raw_transactions = state.get("cash_transactions", [])
        repaired = False
        if not isinstance(raw_transactions, list):
            raw_transactions = []
            repaired = True
        parsed_transactions: list[CashTransaction] = []
        seen_ids: set[str] = set()
        for item in raw_transactions:
            if not isinstance(item, dict):
                repaired = True
                continue
            try:
                transaction = CashTransaction.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                continue
            # Missing parents are audit findings, not permission to erase history.
            if transaction.id in seen_ids:
                repaired = True
                continue
            seen_ids.add(transaction.id)
            parsed_transactions.append(transaction)
        parsed_transactions.sort(key=lambda item: (item.created_at, item.id))
        return parsed_transactions, repaired

    def _normalize_inventory_items(self, state: dict) -> tuple[list[InventoryItem], bool]:
        raw_items = state.get("inventory_items", [])
        repaired = False
        if not isinstance(raw_items, list):
            raw_items = []
            repaired = True
        parsed_items: list[InventoryItem] = []
        seen_ids: set[str] = set()
        for item in raw_items:
            if not isinstance(item, dict):
                repaired = True
                continue
            try:
                inventory_item = InventoryItem.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                continue
            if inventory_item.id in seen_ids:
                repaired = True
                continue
            seen_ids.add(inventory_item.id)
            parsed_items.append(inventory_item)
        parsed_items.sort(
            key=lambda item: (item.name.casefold(), item.catalog_number.casefold(), item.id)
        )
        return parsed_items, repaired

    def _normalize_inventory_movements(self, state: dict) -> tuple[list[InventoryMovement], bool]:
        raw_movements = state.get("inventory_movements", [])
        repaired = False
        if not isinstance(raw_movements, list):
            raw_movements = []
            repaired = True
        parsed_movements: list[InventoryMovement] = []
        seen_ids: set[str] = set()
        for item in raw_movements:
            if not isinstance(item, dict):
                repaired = True
                continue
            try:
                movement = InventoryMovement.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                continue
            # Preserve orphan movements for diagnosis and explicit recovery.
            if movement.id in seen_ids:
                repaired = True
                continue
            seen_ids.add(movement.id)
            parsed_movements.append(movement)
        parsed_movements.sort(key=lambda item: (item.created_at, item.id))
        return parsed_movements, repaired

    def _normalize_stickies_payload(self, stickies: list[StickyNote]) -> list[StickyNote]:
        normalized: list[StickyNote] = []
        seen_ids: set[str] = set()
        for sticky in _domain_items(stickies, StickyNote):
            candidate = StickyNote.from_dict(sticky.to_storage_dict())
            if candidate.id in seen_ids:
                continue
            seen_ids.add(candidate.id)
            normalized.append(candidate)
        return normalized

    def _normalize_events(self, state: dict) -> tuple[list[AuditEvent], bool]:
        raw_events = state.get("events", [])
        repaired = False
        if not isinstance(raw_events, list):
            self._log_warning("Повреждено поле events в state.json, журнал будет восстановлен.")
            raw_events = []
            repaired = True

        events: list[AuditEvent] = []
        for index, item in enumerate(raw_events):
            if not isinstance(item, dict):
                repaired = True
                self._log_warning("Пропущена поврежденная запись журнала с индексом %s.", index)
                continue
            try:
                event = AuditEvent.from_dict(item)
            except (OverflowError, TypeError, ValueError):
                repaired = True
                self._log_warning("Пропущена некорректная запись журнала с индексом %s.", index)
                continue
            events.append(event)
            if item != event.to_dict():
                repaired = True
        events, retention_repaired = self._apply_event_retention(events)
        if retention_repaired:
            repaired = True
        return events, repaired

    def _normalize_events_payload(self, events: list[AuditEvent]) -> list[AuditEvent]:
        normalized: list[AuditEvent] = []
        for event in _domain_items(events, AuditEvent):
            try:
                normalized.append(AuditEvent.from_dict(_json_safe_dict(event.to_dict())))
            except (OverflowError, TypeError, ValueError):
                continue
        normalized, _ = self._apply_event_retention(normalized)
        return normalized

    def _normalize_cashboxes_payload(self, cashboxes: list[CashBox]) -> list[CashBox]:
        normalized: list[CashBox] = []
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        ordered_cashboxes = sorted(
            _domain_items(cashboxes, CashBox),
            key=lambda item: (item.order, item.name.casefold(), item.id),
        )
        for index, item in enumerate(ordered_cashboxes):
            if not isinstance(item, CashBox):
                continue
            if item.order != index:
                item = CashBox(
                    id=item.id,
                    name=item.name,
                    order=index,
                    created_at=item.created_at,
                    updated_at=item.updated_at,
                )
            if item.id in seen_ids or item.name.casefold() in seen_names:
                continue
            seen_ids.add(item.id)
            seen_names.add(item.name.casefold())
            normalized.append(item)
        return normalized

    def _normalize_cash_transactions_payload(
        self,
        transactions: list[CashTransaction],
        cashboxes: list[CashBox],
    ) -> list[CashTransaction]:
        normalized: list[CashTransaction] = []
        valid_cashbox_ids = {item.id for item in cashboxes}
        seen_ids: set[str] = set()
        for item in _domain_items(transactions, CashTransaction):
            if item.cashbox_id not in valid_cashbox_ids:
                raise ValueError("Cash transaction references an unknown cashbox.")
            if item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            normalized.append(item)
        normalized.sort(key=lambda item: (item.created_at, item.id))
        return normalized

    def _normalize_inventory_items_payload(
        self, inventory_items: list[InventoryItem]
    ) -> list[InventoryItem]:
        normalized: list[InventoryItem] = []
        seen_ids: set[str] = set()
        ordered_items = sorted(
            _domain_items(inventory_items, InventoryItem),
            key=lambda item: (item.name.casefold(), item.catalog_number.casefold(), item.id),
        )
        for item in ordered_items:
            if not isinstance(item, InventoryItem):
                continue
            candidate = InventoryItem.from_dict(item.to_storage_dict())
            if candidate.id in seen_ids:
                continue
            seen_ids.add(candidate.id)
            normalized.append(candidate)
        return normalized

    def _normalize_inventory_movements_payload(
        self,
        movements: list[InventoryMovement],
        inventory_items: list[InventoryItem],
    ) -> list[InventoryMovement]:
        normalized: list[InventoryMovement] = []
        valid_item_ids = {item.id for item in inventory_items}
        seen_ids: set[str] = set()
        for item in _domain_items(movements, InventoryMovement):
            if item.item_id not in valid_item_ids:
                raise ValueError("Inventory movement references an unknown inventory item.")
            if item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            normalized.append(InventoryMovement.from_dict(item.to_storage_dict()))
        normalized.sort(key=lambda item: (item.created_at, item.id))
        return normalized

    def _apply_event_retention(self, events: list[AuditEvent]) -> tuple[list[AuditEvent], bool]:
        window_start = utc_now() - timedelta(days=AUDIT_EVENT_RETENTION_DAYS)
        retained_events: list[AuditEvent] = []
        previous = None
        ordered = True
        timestamps = {}
        changed = False
        for event in events:
            key = str(event.timestamp or "")
            if key not in timestamps:
                timestamps[key] = parse_datetime(event.timestamp)
            timestamp = timestamps[key]
            if timestamp is None or timestamp < window_start:
                changed = True
                continue
            if ordered:
                current = (timestamp, event.id)
                ordered = previous is None or previous <= current
                previous = current
            retained_events.append(event)
        if not ordered:
            retained_events.sort(key=lambda item: (timestamps[str(item.timestamp or "")], item.id))
        if len(retained_events) > AUDIT_EVENT_RETENTION_LIMIT:
            retained_events = retained_events[-AUDIT_EVENT_RETENTION_LIMIT:]
            changed = True
        return retained_events, changed

    def _normalize_settings(self, state: dict) -> tuple[dict[str, Any], bool]:
        settings = state.get("settings", {})
        if not isinstance(settings, dict):
            self._log_warning("Повреждено поле settings в state.json, настройки будут сброшены.")
            return deepcopy(DEFAULT_STATE["settings"]), True
        normalized = self._normalize_settings_payload(settings)
        repaired = normalized != settings
        return normalized, repaired

    def _normalize_settings_payload(self, settings: Any) -> dict[str, Any]:
        if not isinstance(settings, dict):
            return deepcopy(DEFAULT_STATE["settings"])
        safe_settings = _json_safe_dict(settings)
        normalized = deepcopy(DEFAULT_STATE["settings"])
        normalized.update(safe_settings)
        board_control_settings = safe_settings.get("ai_board_control", {})
        if not isinstance(board_control_settings, dict):
            board_control_settings = {}
        normalized_board_control = deepcopy(DEFAULT_STATE["settings"]["ai_board_control"])
        normalized_board_control.update(_json_safe_dict(board_control_settings))
        normalized["ai_board_control"] = normalized_board_control
        return normalized

    def _log_warning(self, message: str, *args) -> None:
        if self._logger is not None:
            self._logger.warning(message, *args)
