from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING, Any

from ..models import Card, Column, StickyNote

if TYPE_CHECKING:
    from ..storage.json_store import StateFileSignature

SNAPSHOT_CACHE_MAX_ENTRIES = 32
_REVISION_CARD_BATCH = 32
COMPACT_SNAPSHOT_CACHE_TTL_SECONDS = 1.5
_SNAPSHOT_HEAVY_KEYS = ("columns", "cards", "archive", "stickies", "settings")


@dataclass(frozen=True, slots=True)
class PreparedSnapshotData:
    payload_prefix: bytes

    def render(self, *, generated_at: str) -> bytes:
        encoded_generated_at = json.dumps(generated_at, ensure_ascii=False).encode("utf-8")
        return self.payload_prefix + encoded_generated_at + b"}}"


def build_prepared_snapshot_data(
    snapshot: dict[str, Any], *, json_dumps: Callable[..., str]
) -> PreparedSnapshotData:
    heavy_payload = {key: snapshot[key] for key in _SNAPSHOT_HEAVY_KEYS}
    heavy_bytes = json_dumps(heavy_payload, safe_depth=7, separators=(",", ":")).encode("utf-8")
    static_meta = {key: value for key, value in snapshot["meta"].items() if key != "generated_at"}
    meta_bytes = json_dumps(static_meta, safe_depth=6, separators=(",", ":")).encode("utf-8")
    meta_separator = b"," if len(meta_bytes) > 2 else b""
    payload_prefix = (
        heavy_bytes[:-1] + b',"meta":' + meta_bytes[:-1] + meta_separator + b'"generated_at":'
    )
    return PreparedSnapshotData(payload_prefix=payload_prefix)


def restore_compact_snapshot(
    entry: dict[str, Any] | None, *, prepared: bool, generated_at: Callable[[], str]
) -> dict | PreparedSnapshotData | None:
    if entry is None:
        return None
    snapshot = entry.get("snapshot")
    cached_at = float(entry.get("snapshot_cached_at") or 0.0)
    if (
        isinstance(snapshot, dict)
        and time.monotonic() - cached_at <= COMPACT_SNAPSHOT_CACHE_TTL_SECONDS
    ):
        encoded = entry.get("prepared_snapshot")
        if prepared and isinstance(encoded, PreparedSnapshotData):
            return encoded
        result = deepcopy(snapshot)
        result["meta"]["generated_at"] = generated_at()
        return result
    return None


class SnapshotResponseCache:
    """Bounded cache of immutable published entries, keyed by state signature."""

    def __init__(self, *, max_entries: int = SNAPSHOT_CACHE_MAX_ENTRIES) -> None:
        self._max_entries = max(1, max_entries)
        self._signature: StateFileSignature | None = None
        self._entries: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
        self._lock = Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def __iter__(self) -> Iterator[tuple[Any, ...]]:
        with self._lock:
            return iter(tuple(self._entries))

    @staticmethod
    def key(
        *,
        viewer_username: str | None,
        employees_cashboxes_access: bool,
        compact_cards: bool,
        include_archive: bool,
        archive_limit: int,
    ) -> tuple[Any, ...]:
        # The snapshot revision includes the supplied viewer, and card seen-state
        # distinguishes actor names by case. Reuse only for the identical viewer.
        normalized_viewer = str(viewer_username or "").strip()
        return (
            normalized_viewer,
            employees_cashboxes_access,
            compact_cards,
            include_archive,
            archive_limit,
        )

    def get(
        self,
        signature: StateFileSignature | None,
        key: tuple[Any, ...],
    ) -> dict[str, Any] | None:
        if signature is None:
            return None
        with self._lock:
            if signature != self._signature:
                return None
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
            return entry

    def put(
        self,
        signature: StateFileSignature | None,
        key: tuple[Any, ...],
        entry: dict[str, Any],
    ) -> None:
        if signature is None:
            return
        with self._lock:
            if signature != self._signature:
                self._signature = signature
                self._entries.clear()
            self._entries[key] = entry
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)


def build_snapshot_meta(
    *,
    archive_limit: int,
    compact_cards: bool,
    include_archive: bool,
    archived_cards_total: int,
    cards_returned: int,
    archive_returned: int,
    stickies_returned: int,
    revision: str,
) -> dict[str, Any]:
    return {
        "archive_limit": archive_limit,
        "compact_cards": compact_cards,
        "include_archive": include_archive,
        "archived_cards_total": archived_cards_total,
        "cards_returned": cards_returned,
        "archive_returned": archive_returned,
        "has_more_archive": include_archive and archived_cards_total > archive_returned,
        "stickies_returned": stickies_returned,
        "stickies_total": stickies_returned,
        "revision": revision,
    }


def build_snapshot_revision(
    *,
    columns: list[Column],
    cards: list[Card],
    archive: list[Card],
    stickies: list[StickyNote],
    settings: dict[str, Any],
    event_counts: dict[str, int],
    viewer_username: str | None,
    compact_cards: bool,
    include_archive: bool,
    archive_limit: int,
    json_dumps: Callable[..., str],
    card_projection: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> str:
    def card_signature(card: Card) -> dict[str, Any]:
        card_payload = card.to_storage_dict()
        if card_projection is not None:
            card_payload = card_projection(card_payload)
        return {
            "card": card_payload,
            "events_count": event_counts.get(card.id, 0),
            "viewer_seen_at": str(card.seen_by_users.get(str(viewer_username or "").strip()) or ""),
            "has_unseen_update": card.has_unseen_update_for(viewer_username),
        }

    fields: dict[str, Any] = {
        "columns": [column.to_dict() for column in columns],
        "cards": cards,
        "archive": archive,
        "stickies": [sticky.to_storage_dict() for sticky in stickies],
        "settings": dict(settings),
        "viewer_username": str(viewer_username or ""),
        "compact_cards": compact_cards,
        "include_archive": include_archive,
        "archive_limit": archive_limit,
    }

    def encode(value: Any) -> bytes:
        # The top-level object already occupies one of the eight JSON levels.
        return json_dumps(value, sort_keys=True, separators=(",", ":"), safe_depth=7).encode(
            "utf-8"
        )

    # Keep the exact sorted JSON byte stream used by all existing tabs.
    digest = hashlib.sha1(b"{", usedforsecurity=False)
    for index, key in enumerate(sorted(fields)):
        if index:
            digest.update(b",")
        digest.update(encode(key))
        digest.update(b":")
        if key not in ("cards", "archive"):
            digest.update(encode(fields[key]))
            continue
        digest.update(b"[")
        items = fields[key]
        for start in range(0, len(items), _REVISION_CARD_BATCH):
            if start:
                digest.update(b",")
            # Retain only one batch of storage projections and sanitized rows.
            group = items[start : start + _REVISION_CARD_BATCH]
            digest.update(encode([card_signature(card) for card in group])[1:-1])
        digest.update(b"]")
    digest.update(b"}")
    return digest.hexdigest()
