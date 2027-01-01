from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import sys
from collections.abc import Callable, Iterable, Mapping
from contextlib import closing, contextmanager, suppress
from copy import copy
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from ..models import Card, normalize_actor_name, parse_datetime
from .change_feed_projection import (
    ProjectedEntity,
    changed_projection_keys,
    diff_projected_entities,
    matches_legacy_receipt_settings,
    project_crm_source_signatures,
    project_crm_state,
)
from .idle_wal_anchor import IdleWalAnchor

CHANGE_FEED_SCHEMA_VERSION = 4
CHANGE_FEED_PAGE_DEFAULT = 25
CHANGE_FEED_PAGE_MAX = 25
CHANGE_FEED_CONSUMER_MAX_LENGTH = 64
CHANGE_FEED_TOKEN_MAX_LENGTH = 2048
CHANGE_FEED_EVENT_ID_MAX_LENGTH = 128
CHANGE_FEED_ACTION_MAX_LENGTH = 80
CHANGE_FEED_ENTITY_ID_MAX_LENGTH = 128
CHANGE_FEED_TIMESTAMP_MAX_LENGTH = 48

_CONSUMER_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]+")

_ENTITY_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("client_vehicle_", "client_vehicle", ("client_vehicle_id", "vehicle_id")),
    ("cash_transaction_", "cash_transaction", ("cash_transaction_id", "transaction_id")),
    (
        "inventory_write_off_",
        "inventory_movement",
        ("inventory_movement_id", "movement_id", "item_id"),
    ),
    ("inventory_movement_", "inventory_movement", ("inventory_movement_id", "movement_id")),
    ("inventory_item_", "inventory_item", ("inventory_item_id", "item_id")),
    ("repair_order_", "repair_order", ("repair_order_id", "order_id", "card_id")),
    ("shared_file_", "shared_file", ("shared_file_id", "file_id")),
    ("attachment_", "attachment", ("attachment_id", "file_id")),
    ("cashbox_", "cashbox", ("cashbox_id", "from_cashbox_id")),
    ("employee_", "employee", ("employee_id",)),
    ("client_", "client", ("client_id",)),
    ("column_", "column", ("column_id",)),
    ("sticky_", "sticky", ("sticky_id",)),
    ("card_", "card", ("card_id",)),
)


@dataclass(slots=True)
class ChangeFeedProtocolError(ValueError):
    code: str
    message: str
    status_code: int = 409

    def __post_init__(self) -> None:
        ValueError.__init__(self, self.message)


class ChangeFeedPendingWriteError(RuntimeError):
    """Raised when a prior durable outbox stage must be reconciled first."""


def _bounded_text(value: object, *, limit: int) -> str:
    text = _CONTROL_CHARACTERS.sub(" ", str(value or "")).strip()
    return text[:limit]


def _opaque_ref(prefix: str, value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:{digest}"


def _validated_consumer_id(value: object) -> str:
    consumer_id = value.strip() if isinstance(value, str) else ""
    if not _CONSUMER_PATTERN.fullmatch(consumer_id):
        raise ChangeFeedProtocolError(
            "invalid_consumer",
            "consumer_id must use 1-64 ASCII letters, digits, dots, colons, dashes or underscores.",
            400,
        )
    return consumer_id


def _event_entity(action: str, event: Mapping[str, Any]) -> tuple[str, str]:
    details = event.get("details")
    safe_details = details if isinstance(details, Mapping) else {}
    card_id = _bounded_text(event.get("card_id"), limit=CHANGE_FEED_ENTITY_ID_MAX_LENGTH)
    for prefix, entity_type, keys in _ENTITY_RULES:
        if not action.startswith(prefix):
            continue
        for key in keys:
            candidate = (
                card_id
                if key == "card_id"
                else _bounded_text(safe_details.get(key), limit=CHANGE_FEED_ENTITY_ID_MAX_LENGTH)
            )
            if candidate:
                return entity_type, candidate
        if card_id:
            return "card", card_id
        return entity_type, entity_type
    if card_id:
        return "card", card_id
    for key, entity_type in (
        ("card_id", "card"),
        ("client_vehicle_id", "client_vehicle"),
        ("client_id", "client"),
        ("column_id", "column"),
        ("sticky_id", "sticky"),
        ("cashbox_id", "cashbox"),
        ("employee_id", "employee"),
        ("inventory_item_id", "inventory_item"),
        ("file_id", "shared_file"),
    ):
        candidate = _bounded_text(safe_details.get(key), limit=CHANGE_FEED_ENTITY_ID_MAX_LENGTH)
        if candidate:
            return entity_type, candidate
    return "board", "board"


def _change_type(action: str) -> tuple[str, bool]:
    if action == "cashbox_transfer_created":
        # The two movements are new. The source cashbox already exists.
        return "update", False
    if action.endswith("_created"):
        return "create", False
    if action.endswith("_restored"):
        return "restore", False
    if action.endswith("_archived"):
        return "archive", True
    if action.endswith(("_deleted", "_removed")):
        return "delete", True
    if action.endswith(("_moved", "_reordered", "_position_updated")):
        return "move", False
    return "update", False


def compact_change_event(event: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return the bounded, PII-free feed projection of one legacy audit event."""

    source_event_id = _bounded_text(event.get("id"), limit=CHANGE_FEED_EVENT_ID_MAX_LENGTH)
    if not source_event_id:
        return None
    action = _bounded_text(event.get("action"), limit=CHANGE_FEED_ACTION_MAX_LENGTH).lower()
    if not action:
        action = "unknown"
    occurred_at = _bounded_text(event.get("timestamp"), limit=CHANGE_FEED_TIMESTAMP_MAX_LENGTH)
    details = event.get("details")
    safe_details = details if isinstance(details, Mapping) else {}
    entity_type, entity_id = _event_entity(action, event)
    change_type, tombstone = _change_type(action)
    correlation_source = safe_details.get("correlation_id") or safe_details.get("run_id")
    idempotency_source = safe_details.get("idempotency_key") or source_event_id
    summary = _compact_summary_fact(action, entity_type, entity_id, safe_details)
    return {
        "source_event_id": source_event_id,
        "occurred_at": occurred_at,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "change_type": change_type,
        "tombstone": tombstone,
        "correlation_ref": _opaque_ref("corr", correlation_source or source_event_id),
        "idempotency_ref": _opaque_ref("idem", idempotency_source),
        "producer": "audit_event",
        "summary_json": json.dumps(
            summary, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ),
    }


def _safe_integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if abs(parsed) <= 10**15 else None


def _compact_summary_fact(
    action: str,
    entity_type: str,
    entity_id: str,
    details: Mapping[str, Any],
) -> dict[str, Any]:
    """Keep only allowlisted, non-personal facts needed by the owner digest."""

    fact: dict[str, Any] = {}
    if action == "card_moved" or (entity_type == "card" and action.endswith("_moved")):
        fact["category"] = "movement"
        before = details.get("before_column") or details.get("from_column")
        after = details.get("after_column") or details.get("to_column") or details.get("column")
        if before:
            fact["from_ref"] = _opaque_ref("column", before)
        if after:
            fact["to_ref"] = _opaque_ref("column", after)
    elif entity_type.startswith("repair_order"):
        fact["category"] = "repair_order"
    elif action in {
        "cashbox_transfer_created",
        "cashbox_transfer_cancelled",
        "cashbox_transfer_transaction_cancelled",
    }:
        # Both legs are internal even when reversed. Only their audit row has the amount.
        fact.update(category="finance", direction="transfer")
    elif entity_type == "cash_transaction" or action.startswith("cash_transaction_"):
        fact["category"] = "finance"
        raw_direction = (
            str(
                details.get("transaction_type")
                or details.get("kind")
                or details.get("direction")
                or ""
            )
            .strip()
            .casefold()
        )
        if "cancel" in action or "deleted" in action:
            direction = "cancel"
        elif "refund" in action or raw_direction in {"refund", "return"}:
            direction = "refund"
        elif raw_direction in {"income", "expense", "transfer"}:
            direction = raw_direction
        else:
            direction = "unknown"
        fact["direction"] = direction
    elif entity_type in {"inventory_movement", "inventory_item"}:
        fact["category"] = "inventory"
        if "write_off" in action or "written_off" in action:
            fact["movement"] = "write_off"
        elif "return" in action:
            fact["movement"] = "return"
        elif "replenish" in action or "received" in action or "created" in action:
            fact["movement"] = "receipt"
        else:
            fact["movement"] = "update"
    else:
        fact["category"] = "other"
    if fact["category"] == "finance":
        amount_minor = _safe_integer(details.get("amount_minor"))
        if amount_minor is not None:
            fact["amount_minor"] = amount_minor
    if entity_type in {"card", "repair_order"} and entity_id:
        fact["crm_path"] = "/?card_id=" + quote(entity_id, safe="")
    return fact


class ChangeFeedStore:
    """Durable ordered CRM change feed with explicit at-least-once delivery ACKs."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._owner_pid = os.getpid()
        self._database_identity: tuple[int, int] | None = None
        self._wal_anchor: IdleWalAnchor | None = None
        self._source_baseline_cache = None
        self._prepared_sources = None
        self._seen_baseline_cache = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()
        if sys.platform == "linux":
            file_stat = self.path.stat()
            self._database_identity = (file_stat.st_dev, file_stat.st_ino)
            self._wal_anchor = IdleWalAnchor(self.path)
            self._ensure_wal_anchor()

    def _ensure_wal_anchor(self) -> None:
        if self._wal_anchor is None:
            return
        if os.getpid() != self._owner_pid:
            raise RuntimeError("An inherited change-feed store requires a fresh instance.")
        try:
            file_stat = self.path.stat()
        except OSError as exc:
            raise RuntimeError("A replaced change-feed database requires a fresh store.") from exc
        if (file_stat.st_dev, file_stat.st_ino) != self._database_identity:
            raise RuntimeError("A replaced change-feed database requires a fresh store.")
        if stat.S_IMODE(file_stat.st_mode) != 0o600:
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        self._wal_anchor.ensure_open()

    def close(self) -> None:
        """Release the idle keeper; later same-process/same-file use reopens it."""
        if self._wal_anchor is not None:
            self._wal_anchor.close()

    def _connect(self, *, durable: bool = True) -> sqlite3.Connection:
        self._ensure_wal_anchor()
        connection = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        try:
            try:
                # Re-chmodding an already private SQLite file changes its inode
                # metadata on every feed read, including replay-only requests.
                if stat.S_IMODE(self.path.stat().st_mode) != 0o600:
                    os.chmod(self.path, 0o600)
            except OSError:
                pass
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute(f"PRAGMA synchronous = {'FULL' if durable else 'NORMAL'}")
        except BaseException:
            connection.close()
            raise
        return connection

    @contextmanager
    def _connection(self, *, durable: bool = True):
        connection = self._connect(durable=durable)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @contextmanager
    def _transaction(
        self,
        *,
        immediate: bool = False,
        durable: bool = True,
        reuse_page_connection: bool = False,
    ):
        if reuse_page_connection and self._wal_anchor is not None:
            if not durable:
                raise ValueError("Reused consumer-page transactions must remain durable.")
            self._ensure_wal_anchor()
            connection_scope = self._wal_anchor.page_connection()
        else:
            connection_scope = closing(self._connect(durable=durable))
        with connection_scope as connection:
            changes = connection.total_changes
            try:
                connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if self._wal_anchor is not None and connection.total_changes != changes:
                # Let the writer advance SQLite's shared WAL read mark. Otherwise
                # the first read-only card request modifies the -shm file. This
                # optional read must never turn a committed write into a retry.
                with suppress(sqlite3.Error):
                    connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchall()

    def _ensure_schema(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY CHECK (sequence > 0),
                    source_event_id TEXT NOT NULL UNIQUE,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    change_type TEXT NOT NULL,
                    tombstone INTEGER NOT NULL CHECK (tombstone IN (0, 1)),
                    correlation_ref TEXT NOT NULL DEFAULT '',
                    idempotency_ref TEXT NOT NULL DEFAULT '',
                    producer TEXT NOT NULL DEFAULT 'audit_event',
                    summary_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS seen_sources (
                    source_event_id TEXT PRIMARY KEY,
                    sequence INTEGER UNIQUE,
                    FOREIGN KEY(sequence) REFERENCES events(sequence) ON DELETE SET NULL
                );
                CREATE TABLE IF NOT EXISTS card_receipts (
                    viewer TEXT NOT NULL,
                    card_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    seen_at TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    PRIMARY KEY(viewer, card_id)
                ) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS card_receipts_revision ON card_receipts(viewer, sequence);
                CREATE TABLE IF NOT EXISTS consumers (
                    consumer_id TEXT PRIMARY KEY,
                    acked_sequence INTEGER NOT NULL DEFAULT 0 CHECK (acked_sequence >= 0)
                );
                CREATE TABLE IF NOT EXISTS deliveries (
                    consumer_id TEXT PRIMARY KEY,
                    window_high_water INTEGER NOT NULL CHECK (window_high_water >= 0),
                    FOREIGN KEY(consumer_id) REFERENCES consumers(consumer_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS pending_events (
                    ordinal INTEGER PRIMARY KEY CHECK (ordinal >= 0),
                    state_fingerprint TEXT NOT NULL,
                    source_event_id TEXT NOT NULL UNIQUE,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    change_type TEXT NOT NULL,
                    tombstone INTEGER NOT NULL CHECK (tombstone IN (0, 1)),
                    correlation_ref TEXT NOT NULL DEFAULT '',
                    idempotency_ref TEXT NOT NULL DEFAULT '',
                    producer TEXT NOT NULL DEFAULT 'audit_event',
                    summary_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS entity_state (
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    digest TEXT NOT NULL,
                    routing_digest TEXT NOT NULL,
                    lifecycle TEXT NOT NULL,
                    PRIMARY KEY(entity_type, entity_id)
                );
                CREATE TABLE IF NOT EXISTS pending_entity_changes (
                    state_fingerprint TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    operation TEXT NOT NULL CHECK (operation IN ('upsert', 'delete')),
                    digest TEXT NOT NULL DEFAULT '',
                    routing_digest TEXT NOT NULL DEFAULT '',
                    lifecycle TEXT NOT NULL DEFAULT 'active',
                    PRIMARY KEY(entity_type, entity_id)
                );
                CREATE TABLE IF NOT EXISTS external_entity_state (
                    producer TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    digest TEXT NOT NULL,
                    routing_digest TEXT NOT NULL,
                    lifecycle TEXT NOT NULL,
                    PRIMARY KEY(producer, entity_type, entity_id)
                );
                CREATE TABLE IF NOT EXISTS source_state (
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    PRIMARY KEY(source_type, source_id)
                );
                CREATE TABLE IF NOT EXISTS pending_source_changes (
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    operation TEXT NOT NULL CHECK(operation IN ('upsert', 'delete')),
                    signature TEXT,
                    PRIMARY KEY(source_type, source_id)
                );
                CREATE TABLE IF NOT EXISTS digest_snapshots (
                    digest_id TEXT PRIMARY KEY,
                    consumer_id TEXT NOT NULL,
                    generation TEXT NOT NULL,
                    from_sequence INTEGER NOT NULL CHECK (from_sequence > 0),
                    through_sequence INTEGER NOT NULL CHECK (through_sequence >= from_sequence),
                    delivery_high_water INTEGER NOT NULL CHECK (delivery_high_water >= through_sequence),
                    ack_hash TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(consumer_id, generation, from_sequence, through_sequence),
                    FOREIGN KEY(consumer_id) REFERENCES consumers(consumer_id) ON DELETE CASCADE
                );
                """
            )
            self._ensure_column(connection, "consumers", "acked_at", "INTEGER")
            self._ensure_column(connection, "events", "correlation_ref", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(connection, "events", "idempotency_ref", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(
                connection, "events", "producer", "TEXT NOT NULL DEFAULT 'audit_event'"
            )
            self._ensure_column(
                connection, "pending_events", "correlation_ref", "TEXT NOT NULL DEFAULT ''"
            )
            self._ensure_column(
                connection, "pending_events", "idempotency_ref", "TEXT NOT NULL DEFAULT ''"
            )
            self._ensure_column(
                connection,
                "pending_events",
                "producer",
                "TEXT NOT NULL DEFAULT 'audit_event'",
            )
            self._ensure_column(connection, "events", "summary_json", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_column(
                connection, "pending_events", "summary_json", "TEXT NOT NULL DEFAULT '{}'"
            )
            defaults = {
                "schema_version": str(CHANGE_FEED_SCHEMA_VERSION),
                "generation": str(uuid4()),
                "cursor_secret": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"),
                "high_water": "0",
                "initialized": "0",
                "pending_fingerprint": "",
                "committed_fingerprint": "",
            }
            connection.executemany(
                "INSERT OR IGNORE INTO metadata(key, value) VALUES (?, ?)", defaults.items()
            )
            version = self._metadata(connection, "schema_version")
            if version in {"1", "2", "3"}:
                self._set_metadata(connection, "schema_version", CHANGE_FEED_SCHEMA_VERSION)
                version = str(CHANGE_FEED_SCHEMA_VERSION)
            if version != str(CHANGE_FEED_SCHEMA_VERSION):
                raise RuntimeError(f"Unsupported change-feed schema version: {version}")
        for database_file in (
            self.path,
            Path(f"{self.path}-wal"),
            Path(f"{self.path}-shm"),
        ):
            try:
                os.chmod(database_file, 0o600)
            except OSError:
                pass

    @staticmethod
    def _ensure_column(
        connection: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        columns = {
            str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    @staticmethod
    def _metadata(connection: sqlite3.Connection, key: str) -> str:
        row = connection.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        if row is None:
            raise RuntimeError(f"Missing change-feed metadata key: {key}")
        return str(row["value"])

    @staticmethod
    def _set_metadata(connection: sqlite3.Connection, key: str, value: object) -> None:
        connection.execute(
            "INSERT INTO metadata(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    @staticmethod
    def _compact_events(events: object) -> list[dict[str, Any]]:
        if not isinstance(events, list):
            return []
        compacted: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw_event in events:
            if not isinstance(raw_event, Mapping):
                continue
            event = compact_change_event(raw_event)
            if event is None or event["source_event_id"] in seen:
                continue
            seen.add(event["source_event_id"])
            compacted.append(event)
        return compacted

    def _compact_unseen_events(
        self, connection: sqlite3.Connection, events: object
    ) -> list[dict[str, Any]]:
        if not isinstance(events, list):
            return []
        token = (
            self._metadata(connection, "committed_fingerprint"),
            self._metadata(connection, "high_water"),
        )
        cached = self._seen_baseline_cache
        previous = cached[1] if cached is not None and cached[0] == token else set()
        known: set[str] = set()
        candidates: dict[str, Mapping] = {}
        for raw_event in events:
            if not isinstance(raw_event, Mapping):
                continue
            raw_id = raw_event.get("id")
            if isinstance(raw_id, str) and raw_id in previous:
                known.add(raw_id)
                continue
            source_event_id = _bounded_text(raw_id, limit=CHANGE_FEED_EVENT_ID_MAX_LENGTH)
            if source_event_id:
                candidates.setdefault(source_event_id, raw_event)

        # Cache positive hits for this window only. Ask SQLite for the few missing
        # IDs so concurrent reads don't contend with a Python fetch for every hit.
        source_ids = iter(candidates)
        while batch := tuple(islice(source_ids, 500)):
            values = ",".join("(?)" for _ in batch)
            missing = connection.execute(
                f"""
                WITH requested(id) AS (VALUES {values})
                SELECT id FROM requested WHERE NOT EXISTS (
                    SELECT 1 FROM seen_sources WHERE source_event_id = requested.id
                )
                """,
                batch,
            )
            known.update(batch)
            known.difference_update(row["id"] for row in missing)
        self._seen_baseline_cache = (token, known)

        compacted: list[dict[str, Any]] = []
        for source_event_id, raw_event in candidates.items():
            if source_event_id in known:
                continue
            event = compact_change_event(raw_event)
            if event is not None:
                compacted.append(event)
        return compacted

    @staticmethod
    def _entity_state(connection: sqlite3.Connection) -> dict[tuple[str, str], ProjectedEntity]:
        rows = connection.execute(
            "SELECT entity_type, entity_id, digest, routing_digest, lifecycle FROM entity_state"
        ).fetchall()
        return {
            (str(row["entity_type"]), str(row["entity_id"])): ProjectedEntity(
                entity_type=str(row["entity_type"]),
                entity_id=str(row["entity_id"]),
                digest=str(row["digest"]),
                routing_digest=str(row["routing_digest"]),
                lifecycle=str(row["lifecycle"]),
            )
            for row in rows
        }

    @staticmethod
    def _replace_entity_baseline(
        connection: sqlite3.Connection,
        projected: Mapping[tuple[str, str], ProjectedEntity],
    ) -> None:
        connection.execute("DELETE FROM entity_state")
        connection.executemany(
            """
            INSERT INTO entity_state(
                entity_type, entity_id, digest, routing_digest, lifecycle
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                (
                    item.entity_type,
                    item.entity_id,
                    item.digest,
                    item.routing_digest,
                    item.lifecycle,
                )
                for item in projected.values()
            ),
        )

    def _source_state(self, connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
        fingerprint = self._metadata(connection, "committed_fingerprint")
        cached = self._source_baseline_cache
        if cached is not None and cached[0] == fingerprint:
            return cached[1]
        rows = connection.execute(
            "SELECT source_type, source_id, signature FROM source_state"
        ).fetchall()
        # Recovery may already have applied pending rows inside this transaction.
        # They do not belong to the previous committed fingerprint.
        return {
            (str(row["source_type"]), str(row["source_id"])): str(row["signature"]) for row in rows
        }

    @staticmethod
    def _replace_source_baseline(
        connection: sqlite3.Connection,
        signatures: Mapping[tuple[str, str], str],
    ) -> None:
        connection.execute("DELETE FROM source_state")
        connection.executemany(
            "INSERT INTO source_state(source_type, source_id, signature) VALUES (?, ?, ?)",
            ((key[0], key[1], signature) for key, signature in signatures.items()),
        )

    @staticmethod
    def _entity_state_for_sources(
        connection: sqlite3.Connection,
        sources: set[tuple[str, str]],
    ) -> dict[tuple[str, str], ProjectedEntity]:
        projected: dict[tuple[str, str], ProjectedEntity] = {}
        for source_type, source_id in sources:
            # ':' and ';' are adjacent ASCII bytes. This binary range is an
            # exact namespace prefix without LIKE's '_' wildcard/case folding.
            child_bounds = (f"{source_id}:", f"{source_id};")
            if source_type == "card":
                rows = connection.execute(
                    """
                    SELECT entity_type, entity_id, digest, routing_digest, lifecycle
                    FROM entity_state
                    WHERE (
                        entity_type IN ('card', 'vehicle_profile', 'repair_order')
                        AND entity_id = ?
                    ) OR (
                        entity_type IN (
                            'repair_order_work', 'repair_order_material',
                            'repair_order_payment', 'repair_order_cycle',
                            'repair_order_payroll_posting', 'attachment'
                        ) AND entity_id >= ? COLLATE BINARY
                          AND entity_id < ? COLLATE BINARY
                    )
                    """,
                    (source_id, *child_bounds),
                ).fetchall()
            elif source_type == "client":
                rows = connection.execute(
                    """
                    SELECT entity_type, entity_id, digest, routing_digest, lifecycle
                    FROM entity_state
                    WHERE (entity_type = 'client' AND entity_id = ?)
                       OR (
                           entity_type = 'client_vehicle'
                           AND entity_id >= ? COLLATE BINARY
                           AND entity_id < ? COLLATE BINARY
                       )
                    """,
                    (source_id, *child_bounds),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT entity_type, entity_id, digest, routing_digest, lifecycle
                    FROM entity_state WHERE entity_type = ? AND entity_id = ?
                    """,
                    (source_type, source_id),
                ).fetchall()
            for row in rows:
                entity = ProjectedEntity(
                    entity_type=str(row["entity_type"]),
                    entity_id=str(row["entity_id"]),
                    digest=str(row["digest"]),
                    routing_digest=str(row["routing_digest"]),
                    lifecycle=str(row["lifecycle"]),
                )
                projected[(entity.entity_type, entity.entity_id)] = entity
        return projected

    @staticmethod
    def _audit_source_keys(
        audit_covered_entities: Mapping[tuple[str, str], set[str]],
    ) -> set[tuple[str, str]]:
        sources: set[tuple[str, str]] = set()
        for (entity_type, entity_id), _change_types in audit_covered_entities.items():
            if entity_type in {"card", "repair_order", "vehicle_profile"}:
                sources.add(("card", entity_id))
            elif entity_type == "board":
                sources.add(("board_settings", "board"))
            elif entity_type not in {"attachment", "client_vehicle", "shared_file"}:
                sources.add((entity_type, entity_id))
        return sources

    @staticmethod
    def _stage_source_changes(
        connection: sqlite3.Connection,
        *,
        previous: Mapping[tuple[str, str], str],
        current: Mapping[tuple[str, str], str],
    ) -> set[tuple[str, str]]:
        connection.execute("DELETE FROM pending_source_changes")
        changed = changed_projection_keys(previous, current)
        for source_type, source_id in sorted(changed):
            signature = current.get((source_type, source_id))
            if signature is None:
                connection.execute(
                    """
                    INSERT INTO pending_source_changes(source_type, source_id, operation)
                    VALUES (?, ?, 'delete')
                    """,
                    (source_type, source_id),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO pending_source_changes(
                        source_type, source_id, operation, signature
                    ) VALUES (?, ?, 'upsert', ?)
                    """,
                    (source_type, source_id, signature),
                )
        return changed

    @staticmethod
    def _apply_pending_source_changes(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            DELETE FROM source_state WHERE (source_type, source_id) IN (
                SELECT source_type, source_id FROM pending_source_changes
                WHERE operation = 'delete'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO source_state(source_type, source_id, signature)
            SELECT source_type, source_id, signature FROM pending_source_changes
            WHERE operation = 'upsert'
            ON CONFLICT(source_type, source_id) DO UPDATE SET signature = excluded.signature
            """
        )
        connection.execute("DELETE FROM pending_source_changes")

    @staticmethod
    def _insert_pending_event(
        connection: sqlite3.Connection,
        *,
        ordinal: int,
        state_fingerprint: str,
        event: Mapping[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO pending_events(
                ordinal, state_fingerprint, source_event_id, occurred_at, action,
                entity_type, entity_id, change_type, tombstone, correlation_ref,
                idempotency_ref, producer, summary_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ordinal,
                state_fingerprint,
                event["source_event_id"],
                event["occurred_at"],
                event["action"],
                event["entity_type"],
                event["entity_id"],
                event["change_type"],
                int(bool(event["tombstone"])),
                event["correlation_ref"],
                event["idempotency_ref"],
                event["producer"],
                str(event.get("summary_json") or "{}"),
            ),
        )

    @staticmethod
    def _structural_event(
        *,
        transition_id: str,
        entity_type: str,
        entity_id: str,
        action: str,
        change_type: str,
        tombstone: bool,
        producer: str = "state_projection",
    ) -> dict[str, Any]:
        # A move back to an earlier position is a new event. Replays reuse the
        # stored batch, or see an unchanged projection in the same transaction.
        identity = "|".join((transition_id, entity_type, entity_id, action, change_type))
        source_event_id = f"state-{hashlib.sha256(identity.encode('utf-8')).hexdigest()}"
        return {
            "source_event_id": source_event_id,
            "occurred_at": datetime.now(UTC).isoformat(),
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "change_type": change_type,
            "tombstone": tombstone,
            "correlation_ref": _opaque_ref("corr", transition_id),
            "idempotency_ref": _opaque_ref("idem", transition_id),
            "producer": producer,
            "summary_json": "{}",
        }

    def _stage_entity_changes(
        self,
        connection: sqlite3.Connection,
        *,
        state_fingerprint: str,
        transition_id: str,
        state: object,
        audit_covered_entities: Mapping[tuple[str, str], set[str]],
        ordinal: int,
        incremental: bool = True,
        source_signatures: Mapping[tuple[str, str], str] | None = None,
        card_projection_cache: dict | None = None,
    ) -> int:
        previous_sources = self._source_state(connection)
        current_sources = (
            source_signatures
            if source_signatures is not None
            else project_crm_source_signatures(state)
        )
        self._prepared_sources = (state_fingerprint, current_sources)
        changed_sources = self._stage_source_changes(
            connection,
            previous=previous_sources,
            current=current_sources,
        )
        if incremental:
            changed_sources.update(self._audit_source_keys(audit_covered_entities))
            if changed_sources:
                previous = self._entity_state_for_sources(connection, changed_sources)
                current = project_crm_state(
                    state, sources=changed_sources, card_cache=card_projection_cache
                )
            else:
                previous = {}
                current = {}
        else:
            previous = self._entity_state(connection)
            current = project_crm_state(state)
        changes = diff_projected_entities(previous, current)
        connection.execute("DELETE FROM pending_entity_changes")
        # Apply the complete diff, including changes covered by an audit event.
        for change in changes:
            key = (change.entity_type, change.entity_id)
            after = current.get(key)
            if after is None:
                connection.execute(
                    """
                    INSERT INTO pending_entity_changes(
                        state_fingerprint, entity_type, entity_id, operation
                    ) VALUES (?, ?, ?, 'delete')
                    """,
                    (state_fingerprint, key[0], key[1]),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO pending_entity_changes(
                        state_fingerprint, entity_type, entity_id, operation,
                        digest, routing_digest, lifecycle
                    ) VALUES (?, ?, ?, 'upsert', ?, ?, ?)
                    """,
                    (
                        state_fingerprint,
                        after.entity_type,
                        after.entity_id,
                        after.digest,
                        after.routing_digest,
                        after.lifecycle,
                    ),
                )
        for change in changes:
            if change.change_type in audit_covered_entities.get(
                (change.entity_type, change.entity_id), set()
            ):
                continue
            # Update both baselines above without publishing a settings edit
            # when an older version merely included private card receipts.
            if (
                change.entity_type == "board_settings"
                and change.change_type == "update"
                and matches_legacy_receipt_settings(
                    state, previous.get(("board_settings", "board"))
                )
            ):
                continue
            event = self._structural_event(
                transition_id=transition_id,
                entity_type=change.entity_type,
                entity_id=change.entity_id,
                action=change.action,
                change_type=change.change_type,
                tombstone=change.tombstone,
            )
            self._insert_pending_event(
                connection,
                ordinal=ordinal,
                state_fingerprint=state_fingerprint,
                event=event,
            )
            ordinal += 1
        return ordinal

    @staticmethod
    def _apply_pending_entity_changes(
        connection: sqlite3.Connection, state_fingerprint: str
    ) -> None:
        connection.execute(
            """
            DELETE FROM entity_state WHERE (entity_type, entity_id) IN (
                SELECT entity_type, entity_id FROM pending_entity_changes
                WHERE state_fingerprint = ? AND operation = 'delete'
            )
            """,
            (state_fingerprint,),
        )
        connection.execute(
            """
            INSERT INTO entity_state(entity_type, entity_id, digest, routing_digest, lifecycle)
            SELECT entity_type, entity_id, digest, routing_digest, lifecycle
            FROM pending_entity_changes
            WHERE state_fingerprint = ? AND operation = 'upsert'
            ON CONFLICT(entity_type, entity_id) DO UPDATE SET
                digest = excluded.digest,
                routing_digest = excluded.routing_digest,
                lifecycle = excluded.lifecycle
            """,
            (state_fingerprint,),
        )
        connection.execute("DELETE FROM pending_entity_changes")

    @staticmethod
    def _external_entity_state(
        connection: sqlite3.Connection, producer: str
    ) -> dict[tuple[str, str], ProjectedEntity]:
        rows = connection.execute(
            """
            SELECT entity_type, entity_id, digest, routing_digest, lifecycle
            FROM external_entity_state WHERE producer = ?
            """,
            (producer,),
        ).fetchall()
        return {
            (str(row["entity_type"]), str(row["entity_id"])): ProjectedEntity(
                entity_type=str(row["entity_type"]),
                entity_id=str(row["entity_id"]),
                digest=str(row["digest"]),
                routing_digest=str(row["routing_digest"]),
                lifecycle=str(row["lifecycle"]),
            )
            for row in rows
        }

    @staticmethod
    def _replace_external_entity_state(
        connection: sqlite3.Connection,
        producer: str,
        projected: Mapping[tuple[str, str], ProjectedEntity],
    ) -> None:
        connection.execute("DELETE FROM external_entity_state WHERE producer = ?", (producer,))
        connection.executemany(
            """
            INSERT INTO external_entity_state(
                producer, entity_type, entity_id, digest, routing_digest, lifecycle
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    producer,
                    item.entity_type,
                    item.entity_id,
                    item.digest,
                    item.routing_digest,
                    item.lifecycle,
                )
                for item in projected.values()
            ),
        )

    def _publish_external_changes(
        self,
        connection: sqlite3.Connection,
        source: str,
        previous: Mapping[tuple[str, str], ProjectedEntity],
        current: Mapping[tuple[str, str], ProjectedEntity],
    ) -> int:
        changes = diff_projected_entities(previous, current)
        if not changes:
            return 0
        transition_id = uuid4().hex
        published = 0
        for change in changes:
            event = self._structural_event(
                transition_id=transition_id,
                entity_type=change.entity_type,
                entity_id=change.entity_id,
                action=change.action,
                change_type=change.change_type,
                tombstone=change.tombstone,
                producer=source,
            )
            if self._publish_event(connection, event) is not None:
                published += 1
        return published

    def initialize_external_projection(
        self,
        producer: str,
        projected: Mapping[tuple[str, str], ProjectedEntity],
        *,
        projection_version: str | None = None,
    ) -> None:
        source = _bounded_text(producer, limit=48)
        if not source:
            raise ValueError("external producer is required")
        version = (
            _bounded_text(projection_version, limit=32) if projection_version is not None else ""
        )
        if projection_version is not None and not version:
            raise ValueError("external projection version is required")
        initialized_key = f"external_initialized:{source}"
        version_key = f"external_projection_version:{source}"
        with self._transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT value FROM metadata WHERE key = ?", (initialized_key,)
            ).fetchone()
            if row is not None and str(row["value"]) == "1":
                if not version:
                    return
                version_row = connection.execute(
                    "SELECT value FROM metadata WHERE key = ?", (version_key,)
                ).fetchone()
                if version_row is not None and str(version_row["value"]) == version:
                    return
            self._replace_external_entity_state(connection, source, projected)
            self._set_metadata(connection, initialized_key, "1")
            if version:
                self._set_metadata(connection, version_key, version)

    def reconcile_external_projection(
        self,
        producer: str,
        projected: Mapping[tuple[str, str], ProjectedEntity],
    ) -> dict[str, Any]:
        source = _bounded_text(producer, limit=48)
        if not source:
            raise ValueError("external producer is required")
        initialized_key = f"external_initialized:{source}"
        with self._transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT value FROM metadata WHERE key = ?", (initialized_key,)
            ).fetchone()
            if row is None or str(row["value"]) != "1":
                self._replace_external_entity_state(connection, source, projected)
                self._set_metadata(connection, initialized_key, "1")
                return {**self._status(connection), "published": 0}
            previous = self._external_entity_state(connection, source)
            published = self._publish_external_changes(connection, source, previous, projected)
            self._replace_external_entity_state(connection, source, projected)
            return {**self._status(connection), "published": published}

    def reconcile_external_projection_slice(
        self,
        producer: str,
        projected: Mapping[tuple[str, str], ProjectedEntity],
        *,
        replace_entity_types: Iterable[str] = (),
    ) -> dict[str, Any]:
        """Reconcile a bounded external-producer slice without replacing siblings.

        ``projected`` may contain one exact entity (the completion-act hot path),
        while ``replace_entity_types`` replaces only the named small entity
        families used by print settings/templates/forms. It deliberately never
        loads or deletes unrelated producer rows.
        """

        source = _bounded_text(producer, limit=48)
        if not source:
            raise ValueError("external producer is required")
        replacement_types = {_bounded_text(value, limit=64) for value in replace_entity_types}
        replacement_types.discard("")
        current = {
            key: value
            for key, value in projected.items()
            if key == (value.entity_type, value.entity_id)
        }
        if len(current) != len(projected):
            raise ValueError("external projection slice contains inconsistent keys")
        initialized_key = f"external_initialized:{source}"
        with self._transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT value FROM metadata WHERE key = ?", (initialized_key,)
            ).fetchone()
            previous: dict[tuple[str, str], ProjectedEntity] = {}
            for entity_type, entity_id in current:
                prior = connection.execute(
                    """
                    SELECT entity_type, entity_id, digest, routing_digest, lifecycle
                    FROM external_entity_state
                    WHERE producer = ? AND entity_type = ? AND entity_id = ?
                    """,
                    (source, entity_type, entity_id),
                ).fetchone()
                if prior is not None:
                    previous[(entity_type, entity_id)] = ProjectedEntity(
                        entity_type=str(prior["entity_type"]),
                        entity_id=str(prior["entity_id"]),
                        digest=str(prior["digest"]),
                        routing_digest=str(prior["routing_digest"]),
                        lifecycle=str(prior["lifecycle"]),
                    )
            for entity_type in replacement_types:
                rows = connection.execute(
                    """
                    SELECT entity_type, entity_id, digest, routing_digest, lifecycle
                    FROM external_entity_state
                    WHERE producer = ? AND entity_type = ?
                    """,
                    (source, entity_type),
                ).fetchall()
                for prior in rows:
                    key = (str(prior["entity_type"]), str(prior["entity_id"]))
                    previous[key] = ProjectedEntity(
                        entity_type=key[0],
                        entity_id=key[1],
                        digest=str(prior["digest"]),
                        routing_digest=str(prior["routing_digest"]),
                        lifecycle=str(prior["lifecycle"]),
                    )

            published = 0
            if row is not None and str(row["value"]) == "1":
                published = self._publish_external_changes(connection, source, previous, current)

            for key in set(previous) - set(current):
                connection.execute(
                    """
                    DELETE FROM external_entity_state
                    WHERE producer = ? AND entity_type = ? AND entity_id = ?
                    """,
                    (source, key[0], key[1]),
                )
            connection.executemany(
                """
                INSERT INTO external_entity_state(
                    producer, entity_type, entity_id, digest, routing_digest, lifecycle
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(producer, entity_type, entity_id) DO UPDATE SET
                    digest = excluded.digest,
                    routing_digest = excluded.routing_digest,
                    lifecycle = excluded.lifecycle
                """,
                (
                    (
                        source,
                        item.entity_type,
                        item.entity_id,
                        item.digest,
                        item.routing_digest,
                        item.lifecycle,
                    )
                    for item in current.values()
                ),
            )
            return {**self._status(connection), "published": published}

    def initialize_baseline(self, events: object, *, state: object | None = None) -> None:
        """Mark pre-feed audit history as known without publishing it to consumers."""

        compacted = self._compact_events(events)
        with self._transaction(immediate=True) as connection:
            if self._metadata(connection, "initialized") == "1":
                return
            connection.executemany(
                "INSERT OR IGNORE INTO seen_sources(source_event_id, sequence) VALUES (?, NULL)",
                ((event["source_event_id"],) for event in compacted),
            )
            self._replace_entity_baseline(connection, project_crm_state(state or {}))
            self._replace_source_baseline(connection, project_crm_source_signatures(state or {}))
            self._set_metadata(connection, "initialized", "1")

    def has_pending_state_write(self) -> bool:
        with self._connection() as connection:
            return bool(self._metadata(connection, "pending_fingerprint"))

    def _stage_unseen_audit_events(
        self,
        connection: sqlite3.Connection,
        *,
        state_fingerprint: str,
        transition_id: str,
        compacted: list[dict[str, Any]],
    ) -> tuple[int, dict[tuple[str, str], set[str]]]:
        ordinal = 0
        covered: dict[tuple[str, str], set[str]] = {}
        for event in compacted:
            committed_event = {
                **event,
                "correlation_ref": _opaque_ref("corr", transition_id),
                "idempotency_ref": _opaque_ref("idem", transition_id),
            }
            self._insert_pending_event(
                connection,
                ordinal=ordinal,
                state_fingerprint=state_fingerprint,
                event=committed_event,
            )
            entity_key = (
                str(committed_event["entity_type"]),
                str(committed_event["entity_id"]),
            )
            covered.setdefault(entity_key, set()).add(str(committed_event["change_type"]))
            ordinal += 1
        return ordinal, covered

    def prepare_state_write(
        self,
        state_fingerprint: str,
        events: object,
        *,
        state: object | None = None,
        source_signatures: Mapping[tuple[str, str], str]
        | Callable[[], Mapping[tuple[str, str], str]]
        | None = None,
        on_unchanged: Callable[[], None] | None = None,
        card_projection_cache: dict | None = None,
    ) -> int:
        """Durably stage unseen compact events before the CRM state replace."""

        fingerprint = _bounded_text(state_fingerprint, limit=128)
        if not fingerprint:
            raise ValueError("state_fingerprint is required")
        with self._transaction(immediate=True) as connection:
            if self._metadata(connection, "initialized") != "1":
                raise RuntimeError("Change feed baseline has not been initialized.")
            pending_fingerprint = self._metadata(connection, "pending_fingerprint")
            if pending_fingerprint and pending_fingerprint != fingerprint:
                raise ChangeFeedPendingWriteError(
                    "A prior change-feed outbox stage must be reconciled before another write."
                )
            if not pending_fingerprint and hmac.compare_digest(
                self._metadata(connection, "committed_fingerprint"), fingerprint
            ):
                connection.execute("DELETE FROM pending_events")
                connection.execute("DELETE FROM pending_entity_changes")
                connection.execute("DELETE FROM pending_source_changes")
                if on_unchanged is not None:
                    on_unchanged()
                return 0
            compacted = self._compact_unseen_events(connection, events)
            connection.execute("DELETE FROM pending_events")
            transition_id = uuid4().hex
            ordinal, covered = self._stage_unseen_audit_events(
                connection,
                state_fingerprint=fingerprint,
                transition_id=transition_id,
                compacted=compacted,
            )
            if state is not None:
                if callable(source_signatures):
                    source_signatures = source_signatures()
                ordinal = self._stage_entity_changes(
                    connection,
                    state_fingerprint=fingerprint,
                    transition_id=transition_id,
                    state=state,
                    audit_covered_entities=covered,
                    ordinal=ordinal,
                    # Full writes and legacy repairs may change content without
                    # advancing timestamps. Only the cached writer supplies hints.
                    incremental=source_signatures is not None,
                    source_signatures=source_signatures,
                    card_projection_cache=card_projection_cache,
                )
            else:
                connection.execute("DELETE FROM pending_entity_changes")
                connection.execute("DELETE FROM pending_source_changes")
            self._set_metadata(connection, "pending_fingerprint", fingerprint)
            return ordinal

    def abort_state_write(self, state_fingerprint: str) -> None:
        with self._transaction(immediate=True) as connection:
            if self._metadata(connection, "pending_fingerprint") != state_fingerprint:
                return
            connection.execute("DELETE FROM pending_events")
            connection.execute("DELETE FROM pending_entity_changes")
            connection.execute("DELETE FROM pending_source_changes")
            self._set_metadata(connection, "pending_fingerprint", "")

    @staticmethod
    def _publish_event(connection: sqlite3.Connection, event: Mapping[str, Any]) -> int | None:
        source_event_id = str(event["source_event_id"])
        seen = connection.execute(
            "SELECT sequence FROM seen_sources WHERE source_event_id = ?", (source_event_id,)
        ).fetchone()
        if seen is not None:
            return None
        high_water = int(ChangeFeedStore._metadata(connection, "high_water"))
        sequence = high_water + 1
        try:
            summary_json = str(event["summary_json"] or "{}")
        except (IndexError, KeyError):
            summary_json = "{}"
        connection.execute(
            """
            INSERT INTO events(
                sequence, source_event_id, occurred_at, action, entity_type,
                entity_id, change_type, tombstone, correlation_ref, idempotency_ref,
                producer, summary_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sequence,
                source_event_id,
                event["occurred_at"],
                event["action"],
                event["entity_type"],
                event["entity_id"],
                event["change_type"],
                int(bool(event["tombstone"])),
                event["correlation_ref"],
                event["idempotency_ref"],
                event["producer"],
                summary_json,
            ),
        )
        connection.execute(
            "INSERT INTO seen_sources(source_event_id, sequence) VALUES (?, ?)",
            (source_event_id, sequence),
        )
        ChangeFeedStore._set_metadata(connection, "high_water", sequence)
        return sequence

    def commit_state_write(self, state_fingerprint: str) -> int:
        # The matching prepare transaction is FULL-synchronous before state.json is
        # replaced.  Publishing may therefore use WAL/NORMAL: after a power loss the
        # atomic publish either survives, or the durable pending stage survives and is
        # replayed by reconcile_state against the authoritative state fingerprint.
        with self._transaction(immediate=True, durable=False) as connection:
            pending_fingerprint = self._metadata(connection, "pending_fingerprint")
            if not pending_fingerprint and hmac.compare_digest(
                self._metadata(connection, "committed_fingerprint"), state_fingerprint
            ):
                return 0
            if pending_fingerprint != state_fingerprint:
                raise RuntimeError("Change-feed state fingerprint does not match staged outbox.")
            rows = connection.execute(
                "SELECT source_event_id FROM pending_events WHERE state_fingerprint = ?",
                (state_fingerprint,),
            ).fetchall()
            if len(rows) >= 256:
                # Reordering a long column touches scattered pages in both event
                # indexes. Let this short-lived writer retain up to 16 MiB on demand
                # instead of spilling and rereading pages within the same batch.
                connection.execute("PRAGMA cache_size = -16384")
            high_water = int(self._metadata(connection, "high_water"))
            # Filter seen identities (including compacted NULL sequences) before
            # numbering, so the existing transaction allocates a gapless ordinal batch.
            published = connection.execute(
                """
                INSERT INTO events(
                    sequence, source_event_id, occurred_at, action, entity_type,
                    entity_id, change_type, tombstone, correlation_ref, idempotency_ref, producer,
                    summary_json
                )
                SELECT ? + ROW_NUMBER() OVER (ORDER BY pending.ordinal),
                    pending.source_event_id, pending.occurred_at, pending.action,
                    pending.entity_type, pending.entity_id, pending.change_type,
                    pending.tombstone, pending.correlation_ref, pending.idempotency_ref,
                    pending.producer, pending.summary_json
                FROM pending_events AS pending
                WHERE pending.state_fingerprint = ? AND NOT EXISTS (
                    SELECT 1 FROM seen_sources WHERE source_event_id = pending.source_event_id
                )
                ORDER BY pending.ordinal
                """,
                (high_water, state_fingerprint),
            ).rowcount
            if published:
                connection.execute(
                    """
                    INSERT INTO seen_sources(source_event_id, sequence)
                    SELECT source_event_id, sequence FROM events
                    WHERE sequence > ? AND sequence <= ? ORDER BY sequence
                    """,
                    (high_water, high_water + published),
                )
                self._set_metadata(connection, "high_water", high_water + published)
            self._apply_pending_entity_changes(connection, state_fingerprint)
            self._apply_pending_source_changes(connection)
            connection.execute("DELETE FROM pending_events")
            self._set_metadata(connection, "pending_fingerprint", "")
            self._set_metadata(connection, "committed_fingerprint", state_fingerprint)
            if (
                self._prepared_sources is not None
                and self._prepared_sources[0] == state_fingerprint
            ):
                self._source_baseline_cache = self._prepared_sources
            cached_seen = self._seen_baseline_cache
            if cached_seen is not None:
                known = cached_seen[1] | {str(row["source_event_id"]) for row in rows}
                self._seen_baseline_cache = (
                    (state_fingerprint, str(high_water + published)),
                    known,
                )
            return published

    def reconcile_state(
        self, state_fingerprint: str, events: object, *, state: object | None = None
    ) -> dict[str, Any]:
        """Recover an interrupted outbox publish and ingest external state-file writes."""

        fingerprint = _bounded_text(state_fingerprint, limit=128)
        if not fingerprint:
            raise ValueError("state_fingerprint is required")
        with self._transaction(immediate=True) as connection:
            self._source_baseline_cache = None
            if self._metadata(connection, "initialized") != "1":
                compacted = self._compact_events(events)
                connection.executemany(
                    "INSERT OR IGNORE INTO seen_sources(source_event_id, sequence) VALUES (?, NULL)",
                    ((event["source_event_id"],) for event in compacted),
                )
                self._replace_entity_baseline(connection, project_crm_state(state or {}))
                self._replace_source_baseline(
                    connection, project_crm_source_signatures(state or {})
                )
                self._set_metadata(connection, "initialized", "1")
                self._set_metadata(connection, "committed_fingerprint", fingerprint)
                return self._status(connection)
            pending_fingerprint = self._metadata(connection, "pending_fingerprint")
            if pending_fingerprint:
                if hmac.compare_digest(pending_fingerprint, fingerprint):
                    rows = connection.execute(
                        "SELECT * FROM pending_events ORDER BY ordinal"
                    ).fetchall()
                    for row in rows:
                        self._publish_event(connection, row)
                    self._apply_pending_entity_changes(connection, pending_fingerprint)
                    self._apply_pending_source_changes(connection)
                connection.execute("DELETE FROM pending_events")
                connection.execute("DELETE FROM pending_entity_changes")
                connection.execute("DELETE FROM pending_source_changes")
                self._set_metadata(connection, "pending_fingerprint", "")
            compacted = self._compact_unseen_events(connection, events)
            connection.execute("DELETE FROM pending_events")
            transition_id = uuid4().hex
            ordinal, covered = self._stage_unseen_audit_events(
                connection,
                state_fingerprint=fingerprint,
                transition_id=transition_id,
                compacted=compacted,
            )
            if state is not None:
                self._stage_entity_changes(
                    connection,
                    state_fingerprint=fingerprint,
                    transition_id=transition_id,
                    state=state,
                    audit_covered_entities=covered,
                    ordinal=ordinal,
                    incremental=False,
                )
            for row in connection.execute(
                "SELECT * FROM pending_events ORDER BY ordinal"
            ).fetchall():
                self._publish_event(connection, row)
            if state is not None:
                self._apply_pending_entity_changes(connection, fingerprint)
                self._apply_pending_source_changes(connection)
            connection.execute("DELETE FROM pending_events")
            self._set_metadata(connection, "committed_fingerprint", fingerprint)
            status = self._status(connection)
            sources = self._prepared_sources if state is not None else None
        self._source_baseline_cache = sources
        return status

    @staticmethod
    def _status(connection: sqlite3.Connection) -> dict[str, Any]:
        return {
            "generation": ChangeFeedStore._metadata(connection, "generation"),
            "high_water": int(ChangeFeedStore._metadata(connection, "high_water")),
        }

    @classmethod
    def _secret(cls, connection: sqlite3.Connection) -> bytes:
        encoded = cls._metadata(connection, "cursor_secret")
        try:
            return base64.urlsafe_b64decode(encoded.encode("ascii"))
        except (ValueError, UnicodeEncodeError) as exc:
            raise RuntimeError("Change-feed cursor secret is corrupted.") from exc

    @staticmethod
    def _encode_token(payload: Mapping[str, Any], *, secret: bytes) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        body = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
        signature = (
            base64.urlsafe_b64encode(hmac.digest(secret, body.encode("ascii"), hashlib.sha256)[:18])
            .rstrip(b"=")
            .decode("ascii")
        )
        return f"{body}.{signature}"

    @staticmethod
    def _decode_token(token: object, *, kind: str, secret: bytes) -> dict[str, Any]:
        raw_token = str(token or "").strip()
        code = "invalid_cursor" if kind == "page" else "invalid_ack"
        if not raw_token or len(raw_token) > CHANGE_FEED_TOKEN_MAX_LENGTH:
            raise ChangeFeedProtocolError(code, f"The {kind} token is invalid.", 400)
        try:
            body, supplied_signature = raw_token.split(".", 1)
            expected_signature = (
                base64.urlsafe_b64encode(
                    hmac.digest(secret, body.encode("ascii"), hashlib.sha256)[:18]
                )
                .rstrip(b"=")
                .decode("ascii")
            )
            if not hmac.compare_digest(supplied_signature, expected_signature):
                raise ValueError("signature mismatch")
            padding = "=" * (-len(body) % 4)
            payload = json.loads(base64.urlsafe_b64decode(body + padding).decode("utf-8"))
        except (ValueError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
            raise ChangeFeedProtocolError(code, f"The {kind} token is invalid.", 400) from exc
        if not isinstance(payload, dict) or payload.get("kind") != kind:
            raise ChangeFeedProtocolError(code, f"The {kind} token is invalid.", 400)
        return payload

    @staticmethod
    def _token_sequence(payload: Mapping[str, Any], key: str, *, code: str) -> int:
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ChangeFeedProtocolError(code, "The change-feed token is invalid.", 400)
        return value

    @staticmethod
    def _ensure_consumer(connection: sqlite3.Connection, consumer_id: str) -> int:
        connection.execute(
            "INSERT OR IGNORE INTO consumers(consumer_id, acked_sequence) VALUES (?, 0)",
            (consumer_id,),
        )
        row = connection.execute(
            "SELECT acked_sequence FROM consumers WHERE consumer_id = ?", (consumer_id,)
        ).fetchone()
        if row is None:
            raise RuntimeError("Failed to initialize change-feed consumer.")
        return int(row["acked_sequence"])

    def cards_for_viewer(self, cards: list[Card], viewer: str | None) -> list[Card]:
        actor = normalize_actor_name(viewer, default="")
        if not actor or not cards:
            return cards
        receipts = self.card_receipts(actor, cards[0].id if len(cards) == 1 else "")
        if not receipts:
            return cards
        visible = list(cards)
        for index, card in enumerate(cards):
            seen = receipts.get((card.id, card.created_at))
            if not seen:
                continue
            # Never turn an older state restored separately into a read notification.
            boundary = parse_datetime(card.notification_updated_at or card.updated_at)
            legacy = parse_datetime(card.seen_by_users.get(actor))
            timestamp = parse_datetime(seen)
            if (
                timestamp
                and boundary
                and timestamp <= boundary
                and (not legacy or legacy < timestamp)
            ):
                visible[index] = copy(card)
                visible[index].seen_by_users = {**card.seen_by_users, actor: seen}
        return visible

    def card_receipt_revision(self, viewer: str | None) -> int:
        if not viewer:
            return 0
        with self._transaction(reuse_page_connection=True) as connection:
            return connection.execute(
                "SELECT COALESCE(MAX(sequence),0) FROM card_receipts WHERE viewer = ?",
                (_opaque_ref("viewer", viewer),),
            ).fetchone()[0]

    def card_receipts(self, viewer: str, card_id: str = "") -> dict[tuple[str, str], str]:
        sql = "SELECT card_id, created_at, seen_at FROM card_receipts WHERE viewer = ?"
        params = [_opaque_ref("viewer", viewer)]
        if card_id:
            sql += " AND card_id = ?"
            params.append(card_id)
        with self._transaction(reuse_page_connection=True) as connection:
            return {(row[0], row[1]): row[2] for row in connection.execute(sql, params)}

    def mark_card_seen(self, viewer: str, card_id: str, created_at: str, seen_at: str) -> bool:
        # One private marker and the existing anonymous event share a durable commit.
        viewer_key = _opaque_ref("viewer", viewer)
        with self._transaction(immediate=True) as connection:
            current = connection.execute(
                "SELECT seen_at FROM card_receipts WHERE viewer=? AND card_id=? AND created_at=?",
                (viewer_key, card_id, created_at),
            ).fetchone()
            if current is not None and current[0] == seen_at:
                return False
            event = self._structural_event(
                transition_id=uuid4().hex,
                entity_type="card",
                entity_id=card_id,
                action="card_updated",
                change_type="update",
                tombstone=False,
            )
            sequence = self._publish_event(connection, event)
            connection.execute(
                """INSERT INTO card_receipts VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(viewer, card_id) DO UPDATE SET created_at=excluded.created_at,
                   seen_at=excluded.seen_at, sequence=excluded.sequence""",
                (viewer_key, card_id, created_at, seen_at, sequence),
            )
            return True

    def readiness(self, consumer_id: object) -> dict[str, Any]:
        """Return technical health without registering or mutating a consumer."""

        consumer = _validated_consumer_id(consumer_id)
        with self._connection() as connection:
            status = self._status(connection)
            registered = connection.execute(
                "SELECT 1 FROM consumers WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            pending = connection.execute(
                "SELECT 1 FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            pending_stage = bool(self._metadata(connection, "pending_fingerprint"))
        return {
            **status,
            "consumer_id": consumer,
            "consumer_registered": registered is not None,
            "pending_delivery": pending is not None,
            "pending_publish": pending_stage,
        }

    def bootstrap(self, consumer_id: object) -> dict[str, Any]:
        consumer = _validated_consumer_id(consumer_id)
        with self._transaction(immediate=True) as connection:
            acked_sequence = self._ensure_consumer(connection, consumer)
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            status = self._status(connection)
            return {
                **status,
                "consumer_id": consumer,
                "acked_sequence": acked_sequence,
                "pending_high_water": (
                    int(pending["window_high_water"]) if pending is not None else None
                ),
                "has_unacked": acked_sequence < int(status["high_water"]),
            }

    def register_consumer(
        self, consumer_id: object, *, start_at: object = "latest"
    ) -> dict[str, Any]:
        """Atomically create a consumer checkpoint without replaying history by default."""

        consumer = _validated_consumer_id(consumer_id)
        normalized_start = str(start_at or "latest").strip().casefold()
        if normalized_start not in {"latest", "beginning"}:
            raise ChangeFeedProtocolError(
                "invalid_start_at", "start_at must be 'latest' or 'beginning'.", 400
            )
        with self._transaction(immediate=True) as connection:
            status = self._status(connection)
            existing = connection.execute(
                "SELECT acked_sequence FROM consumers WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            created = existing is None
            if created:
                acked_sequence = int(status["high_water"]) if normalized_start == "latest" else 0
                connection.execute(
                    "INSERT INTO consumers(consumer_id, acked_sequence) VALUES (?, ?)",
                    (consumer, acked_sequence),
                )
            else:
                acked_sequence = int(existing["acked_sequence"])
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            return {
                **status,
                "consumer_id": consumer,
                "acked_sequence": acked_sequence,
                "pending_high_water": (
                    int(pending["window_high_water"]) if pending is not None else None
                ),
                "has_unacked": acked_sequence < int(status["high_water"]),
                "created": created,
                "start_at": normalized_start if created else "existing",
            }

    @staticmethod
    def _event_summary_fact(row: sqlite3.Row) -> dict[str, Any]:
        try:
            parsed = json.loads(str(row["summary_json"] or "{}"))
        except (json.JSONDecodeError, TypeError, ValueError):
            parsed = {}
        fact = parsed if isinstance(parsed, dict) else {}
        entity_type = str(row["entity_type"])
        category = str(fact.get("category") or "")
        if not category:
            if entity_type.startswith("repair_order"):
                category = "repair_order"
            elif entity_type == "cash_transaction":
                category = "finance"
            elif entity_type in {"inventory_item", "inventory_movement"}:
                category = "inventory"
            elif entity_type in {"card", "client_vehicle"} and str(row["change_type"]) == "move":
                category = "movement"
            else:
                category = "other"
        result = {"category": category}
        for key in ("direction", "amount_minor", "movement", "from_ref", "to_ref", "crm_path"):
            if key in fact:
                result[key] = fact[key]
        if "crm_path" not in result:
            entity_id = str(row["entity_id"])
            if entity_type == "card":
                result["crm_path"] = "/?card_id=" + quote(entity_id, safe="")
            elif entity_type.startswith("repair_order"):
                card_id = entity_id.split(":", 1)[0]
                if card_id:
                    result["crm_path"] = "/?card_id=" + quote(card_id, safe="")
        return result

    def summarize_delivery(self, consumer_id: object, ack_token: object) -> dict[str, Any]:
        """Freeze one repeatable, PII-free digest for the complete pending window."""

        consumer = _validated_consumer_id(consumer_id)
        with self._transaction() as connection:
            secret = self._secret(connection)
            decoded = self._decode_token(ack_token, kind="ack", secret=secret)
            generation = self._metadata(connection, "generation")
            if not hmac.compare_digest(str(decoded.get("generation") or ""), generation):
                raise ChangeFeedProtocolError(
                    "stale_generation", "The change-feed generation has changed."
                )
            if decoded.get("consumer") != consumer:
                raise ChangeFeedProtocolError(
                    "ack_consumer_mismatch", "The ACK belongs to another consumer.", 400
                )
            token_start = self._token_sequence(decoded, "start", code="invalid_ack")
            token_through = self._token_sequence(decoded, "through", code="invalid_ack")
            window = self._token_sequence(decoded, "window", code="invalid_ack")
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            if pending is None or int(pending["window_high_water"]) != window:
                raise ChangeFeedProtocolError(
                    "stale_ack", "The delivery represented by this ACK is no longer active."
                )
            consumer_row = connection.execute(
                "SELECT acked_sequence FROM consumers WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            if consumer_row is None:
                raise ChangeFeedProtocolError(
                    "stale_ack", "The delivery represented by this ACK is no longer active."
                )
            acked_sequence = int(consumer_row["acked_sequence"])
            start = acked_sequence + 1
            through = window
            if (
                token_start < start
                or token_through < token_start
                or token_through > through
                or start > through
            ):
                raise ChangeFeedProtocolError("invalid_ack", "The ACK range is invalid.", 400)
            delivery_ack = self._encode_token(
                {
                    "kind": "ack",
                    "generation": generation,
                    "consumer": consumer,
                    "start": start,
                    "through": through,
                    "window": window,
                },
                secret=secret,
            )
            digest_identity = "|".join((consumer, generation, str(start), str(through)))
            digest_id = "digest-" + hashlib.sha256(digest_identity.encode("utf-8")).hexdigest()[:32]
            existing = connection.execute(
                "SELECT snapshot_json, content_hash FROM digest_snapshots WHERE digest_id = ?",
                (digest_id,),
            ).fetchone()
            if existing is not None:
                snapshot = json.loads(str(existing["snapshot_json"]))
                return {
                    **snapshot,
                    "ack": delivery_ack,
                    "content_hash": str(existing["content_hash"]),
                    "replayed": True,
                }
            statistics = connection.execute(
                """
                SELECT COUNT(*) AS event_count, MIN(sequence) AS first_sequence,
                       MAX(sequence) AS last_sequence
                FROM events WHERE sequence BETWEEN ? AND ?
                """,
                (start, through),
            ).fetchone()
            raw_event_count = int(statistics["event_count"])
            if (
                raw_event_count != through - start + 1
                or int(statistics["first_sequence"] or 0) != start
                or int(statistics["last_sequence"] or 0) != through
            ):
                raise ChangeFeedProtocolError(
                    "feed_gap", "The durable change feed contains a sequence gap.", 503
                )

            category_counts = {
                "movement": 0,
                "repair_order": 0,
                "finance": 0,
                "inventory": 0,
                "other": 0,
            }
            financial_totals: dict[str, int] = {
                "income_minor": 0,
                "expense_minor": 0,
                "refund_minor": 0,
                "cancel_minor": 0,
                "unknown_amount_events": 0,
            }
            details: list[dict[str, Any]] = []
            logical_events = 0
            omitted_groups = 0
            current_key = ""
            current_item: dict[str, Any] | None = None
            current_money: set[tuple[str, str, int]] = set()
            current_finance_known = False
            category_priority = {
                "finance": 5,
                "inventory": 4,
                "movement": 3,
                "repair_order": 2,
                "other": 1,
            }

            def finish_group() -> None:
                nonlocal current_item, logical_events, omitted_groups
                if current_item is None:
                    return
                category = str(current_item.get("category") or "other")
                category_counts[category] += 1
                logical_events += 1
                if category == "finance" and not current_finance_known:
                    financial_totals["unknown_amount_events"] += 1
                if len(details) < 12:
                    details.append(current_item)
                else:
                    omitted_groups += 1
                current_item = None

            rows = connection.execute(
                """
                SELECT events.*,
                       COALESCE(NULLIF(correlation_ref, ''), NULLIF(idempotency_ref, ''),
                                'sequence:' || sequence) AS digest_group_key
                FROM events
                WHERE sequence BETWEEN ? AND ?
                ORDER BY digest_group_key COLLATE BINARY, sequence
                """,
                (start, through),
            )
            while batch := rows.fetchmany(256):
                for row in batch:
                    group_key = str(row["digest_group_key"])
                    fact = self._event_summary_fact(row)
                    category = str(fact.get("category") or "other")
                    if category not in category_counts:
                        category = "other"
                    if current_item is None or group_key != current_key:
                        finish_group()
                        current_key = group_key
                        current_item = {
                            "category": category,
                            "count": 0,
                            "actions": [],
                            "crm_path": fact.get("crm_path"),
                        }
                        current_money = set()
                        current_finance_known = False
                    if category_priority[category] > category_priority.get(
                        str(current_item.get("category") or "other"), 0
                    ):
                        current_item["category"] = category
                    if not current_item.get("crm_path") and fact.get("crm_path"):
                        current_item["crm_path"] = fact["crm_path"]
                    current_item["count"] += 1
                    action = str(row["action"])
                    if action not in current_item["actions"] and len(current_item["actions"]) < 4:
                        current_item["actions"].append(action)
                    if category == "finance":
                        direction = str(fact.get("direction") or "unknown")
                        amount = fact.get("amount_minor")
                        if isinstance(amount, int) and not isinstance(amount, bool):
                            current_finance_known = True
                            money_key = (str(row["entity_id"]), direction, amount)
                            if money_key not in current_money:
                                if len(current_money) >= 64:
                                    raise ChangeFeedProtocolError(
                                        "digest_group_too_large",
                                        "A correlated digest group exceeds the safe bound.",
                                        503,
                                    )
                                current_money.add(money_key)
                                total_key = f"{direction}_minor"
                                if total_key in financial_totals:
                                    financial_totals[total_key] += amount
                    for key in ("direction", "movement", "from_ref", "to_ref"):
                        if key in fact and key not in current_item:
                            current_item[key] = fact[key]
            finish_group()
            snapshot = {
                "format": "crm_change_digest_v1",
                "digest_id": digest_id,
                "generation": generation,
                "consumer_id": consumer,
                "from_sequence": start,
                "through_sequence": through,
                "delivery_high_water": window,
                "total_events": logical_events,
                "raw_event_count": raw_event_count,
                "category_counts": category_counts,
                "financial_totals": financial_totals,
                "items": details,
                "omitted_groups": omitted_groups,
                "created_at": datetime.now(UTC).isoformat(),
            }
            snapshot_json = json.dumps(
                snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            )
            content_hash = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()

        with self._transaction(immediate=True) as connection:
            if self._metadata(connection, "generation") != generation:
                raise ChangeFeedProtocolError(
                    "stale_generation", "The change-feed generation has changed."
                )
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            if (
                pending is None
                or int(pending["window_high_water"]) != window
                or self._ensure_consumer(connection, consumer) != start - 1
            ):
                raise ChangeFeedProtocolError(
                    "stale_ack", "The delivery represented by this ACK is no longer active."
                )
            existing = connection.execute(
                "SELECT snapshot_json, content_hash FROM digest_snapshots WHERE digest_id = ?",
                (digest_id,),
            ).fetchone()
            if existing is not None:
                stored = json.loads(str(existing["snapshot_json"]))
                return {
                    **stored,
                    "ack": delivery_ack,
                    "content_hash": str(existing["content_hash"]),
                    "replayed": True,
                }
            connection.execute(
                """
                INSERT INTO digest_snapshots(
                    digest_id, consumer_id, generation, from_sequence, through_sequence,
                    delivery_high_water, ack_hash, content_hash, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    digest_id,
                    consumer,
                    generation,
                    start,
                    through,
                    window,
                    hashlib.sha256(delivery_ack.encode("utf-8")).hexdigest(),
                    content_hash,
                    snapshot_json,
                    snapshot["created_at"],
                ),
            )
        return {
            **snapshot,
            "ack": delivery_ack,
            "content_hash": content_hash,
            "replayed": False,
        }

    @staticmethod
    def _row_event(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "sequence": int(row["sequence"]),
            "event_id": str(row["source_event_id"]),
            "occurred_at": str(row["occurred_at"]),
            "action": str(row["action"]),
            "entity_type": str(row["entity_type"]),
            "entity_id": str(row["entity_id"]),
            "change_type": str(row["change_type"]),
            "tombstone": bool(row["tombstone"]),
            "correlation_ref": str(row["correlation_ref"]),
            "idempotency_ref": str(row["idempotency_ref"]),
            "producer": str(row["producer"]),
        }

    def read_page(
        self,
        consumer_id: object,
        *,
        cursor: object | None = None,
        limit: int = CHANGE_FEED_PAGE_DEFAULT,
    ) -> dict[str, Any]:
        consumer = _validated_consumer_id(consumer_id)
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ChangeFeedProtocolError("invalid_limit", "limit must be an integer.", 400)
        if limit < 1 or limit > CHANGE_FEED_PAGE_MAX:
            raise ChangeFeedProtocolError(
                "invalid_limit", f"limit must be between 1 and {CHANGE_FEED_PAGE_MAX}.", 400
            )
        with self._transaction(immediate=True, reuse_page_connection=True) as connection:
            secret = self._secret(connection)
            decoded = (
                self._decode_token(cursor, kind="page", secret=secret)
                if cursor is not None
                else None
            )
            generation = self._metadata(connection, "generation")
            acked_sequence = self._ensure_consumer(connection, consumer)
            high_water = int(self._metadata(connection, "high_water"))
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            if decoded is None:
                after_sequence = acked_sequence
                if pending is None and high_water > acked_sequence:
                    connection.execute(
                        "INSERT INTO deliveries(consumer_id, window_high_water) VALUES (?, ?)",
                        (consumer, high_water),
                    )
                    window_high_water = high_water
                elif pending is not None:
                    window_high_water = int(pending["window_high_water"])
                else:
                    window_high_water = acked_sequence
            else:
                token_generation = str(decoded.get("generation") or "")
                if not hmac.compare_digest(token_generation, generation):
                    raise ChangeFeedProtocolError(
                        "stale_generation", "The change-feed generation has changed."
                    )
                if decoded.get("consumer") != consumer:
                    raise ChangeFeedProtocolError(
                        "cursor_consumer_mismatch", "The cursor belongs to another consumer.", 400
                    )
                after_sequence = self._token_sequence(decoded, "after", code="invalid_cursor")
                window_high_water = self._token_sequence(decoded, "window", code="invalid_cursor")
                limit = self._token_sequence(decoded, "limit", code="invalid_cursor")
                if limit < 1 or limit > CHANGE_FEED_PAGE_MAX:
                    raise ChangeFeedProtocolError(
                        "invalid_cursor", "The cursor page size is invalid.", 400
                    )
                if pending is None or int(pending["window_high_water"]) != window_high_water:
                    raise ChangeFeedProtocolError(
                        "stale_cursor",
                        "The delivery represented by this cursor is no longer active.",
                    )
                if after_sequence < acked_sequence:
                    raise ChangeFeedProtocolError(
                        "stale_cursor", "The cursor points behind the acknowledged sequence."
                    )
                if after_sequence > window_high_water:
                    raise ChangeFeedProtocolError(
                        "invalid_cursor", "The cursor points beyond its delivery window.", 400
                    )
            rows = connection.execute(
                """
                SELECT * FROM events
                WHERE sequence > ? AND sequence <= ?
                ORDER BY sequence
                LIMIT ?
                """,
                (after_sequence, window_high_water, limit),
            ).fetchall()
            if after_sequence < window_high_water:
                expected = after_sequence + 1
                if not rows or int(rows[0]["sequence"]) != expected:
                    raise ChangeFeedProtocolError(
                        "feed_gap", "The durable change feed contains a sequence gap.", 503
                    )
            events = [self._row_event(row) for row in rows]
            through_sequence = events[-1]["sequence"] if events else after_sequence
            caught_up = through_sequence >= window_high_water
            next_cursor = None
            replay_cursor = None
            ack_token = None
            if events:
                replay_cursor = self._encode_token(
                    {
                        "kind": "page",
                        "generation": generation,
                        "consumer": consumer,
                        "after": after_sequence,
                        "window": window_high_water,
                        "limit": limit,
                    },
                    secret=secret,
                )
                ack_token = self._encode_token(
                    {
                        "kind": "ack",
                        "generation": generation,
                        "consumer": consumer,
                        "start": events[0]["sequence"],
                        "through": through_sequence,
                        "window": window_high_water,
                    },
                    secret=secret,
                )
                if not caught_up:
                    next_cursor = self._encode_token(
                        {
                            "kind": "page",
                            "generation": generation,
                            "consumer": consumer,
                            "after": through_sequence,
                            "window": window_high_water,
                            "limit": limit,
                        },
                        secret=secret,
                    )
            return {
                "generation": generation,
                "consumer_id": consumer,
                "high_water": window_high_water,
                "delivery_high_water": window_high_water,
                "acked_sequence": acked_sequence,
                "from_sequence": events[0]["sequence"] if events else None,
                "through_sequence": through_sequence if events else None,
                "events": events,
                "replay_cursor": replay_cursor,
                "next_cursor": next_cursor,
                "ack": ack_token,
                "caught_up": caught_up,
            }

    def acknowledge(self, consumer_id: object, ack_token: object) -> dict[str, Any]:
        consumer = _validated_consumer_id(consumer_id)
        with self._transaction(immediate=True) as connection:
            secret = self._secret(connection)
            decoded = self._decode_token(ack_token, kind="ack", secret=secret)
            generation = self._metadata(connection, "generation")
            token_generation = str(decoded.get("generation") or "")
            if not hmac.compare_digest(token_generation, generation):
                raise ChangeFeedProtocolError(
                    "stale_generation", "The change-feed generation has changed."
                )
            if decoded.get("consumer") != consumer:
                raise ChangeFeedProtocolError(
                    "ack_consumer_mismatch", "The ACK belongs to another consumer.", 400
                )
            start = self._token_sequence(decoded, "start", code="invalid_ack")
            through = self._token_sequence(decoded, "through", code="invalid_ack")
            window = self._token_sequence(decoded, "window", code="invalid_ack")
            if start < 1 or through < start or through > window:
                raise ChangeFeedProtocolError("invalid_ack", "The ACK range is invalid.", 400)
            acked_sequence = self._ensure_consumer(connection, consumer)
            high_water = int(self._metadata(connection, "high_water"))
            if through <= acked_sequence:
                return {
                    "generation": generation,
                    "consumer_id": consumer,
                    "high_water": high_water,
                    "acked_sequence": acked_sequence,
                    "changed": False,
                    "delivery_complete": acked_sequence >= window,
                }
            if start != acked_sequence + 1:
                raise ChangeFeedProtocolError(
                    "ack_out_of_order", "ACKs must advance the feed without gaps."
                )
            pending = connection.execute(
                "SELECT window_high_water FROM deliveries WHERE consumer_id = ?", (consumer,)
            ).fetchone()
            if pending is None or int(pending["window_high_water"]) != window:
                raise ChangeFeedProtocolError(
                    "stale_ack", "The delivery represented by this ACK is no longer active."
                )
            count = connection.execute(
                "SELECT COUNT(*) AS total FROM events WHERE sequence BETWEEN ? AND ?",
                (start, through),
            ).fetchone()
            if count is None or int(count["total"]) != through - start + 1:
                raise ChangeFeedProtocolError(
                    "feed_gap", "The durable change feed contains a sequence gap.", 503
                )
            connection.execute(
                "UPDATE consumers SET acked_sequence = ?, acked_at = ? WHERE consumer_id = ?",
                (through, int(datetime.now(UTC).timestamp()), consumer),
            )
            delivery_complete = through == window
            if delivery_complete:
                connection.execute("DELETE FROM deliveries WHERE consumer_id = ?", (consumer,))
            return {
                "generation": generation,
                "consumer_id": consumer,
                "high_water": high_water,
                "acked_sequence": through,
                "changed": True,
                "delivery_complete": delivery_complete,
            }

    def rotate_generation(self) -> str:
        """Invalidate all cursors while retaining the complete ordered event log for replay."""

        generation = str(uuid4())
        with self._transaction(immediate=True) as connection:
            self._set_metadata(connection, "generation", generation)
            connection.execute("DELETE FROM deliveries")
            connection.execute("DELETE FROM consumers")
        return generation

    def raw_events_for_test(self) -> list[dict[str, Any]]:
        """Return compact rows for storage contract tests; never exposes audit details."""

        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM events ORDER BY sequence").fetchall()
        return [self._row_event(row) for row in rows]

    def iter_source_ids_for_test(self) -> Iterable[str]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT source_event_id FROM seen_sources ORDER BY source_event_id"
            ).fetchall()
        return (str(row["source_event_id"]) for row in rows)
