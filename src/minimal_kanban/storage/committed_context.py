"""Reuse detached portions of a confirmed JSON write, never the writer's objects."""

from __future__ import annotations

import hashlib

import orjson

from . import json_store

_BATCH = 64


def matches_digest(store, digest):
    """Check all bytes under state.lock. Reuse only an authenticated byte/digest pair."""
    from .windows_state_verifier import _matches_payload

    if digest is None:
        return not json_store._SNAPSHOT_REQUIRES_FILE_LOCK
    cached = store._committed_card_source
    with store._state_file.open("rb") as stream:
        if cached is not None and cached[2].content_digest == digest:
            return _matches_payload(stream, cached[1])
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def detached_context(payload: bytes, state: dict, previous: dict) -> dict:
    """Match every byte against the compact encoder, falling back on any mismatch.

    A row id, timestamp or object identity cannot prove that nested data stayed
    unchanged. Compare whole batches against the committed bytes instead. Old
    records belong to the read-only snapshot and have no writable aliases.
    """
    result = {}
    offset = 0

    def consume(data):
        nonlocal offset
        if not payload.startswith(data, offset):
            raise ValueError("non-canonical state")
        offset += len(data)

    try:
        for index, (key, value) in enumerate(state.items()):
            consume(b"," if index else b"{")
            consume(orjson.dumps(key))
            consume(b":")
            if key not in ("cards", "clients", "events") or not isinstance(value, list):
                encoded = orjson.dumps(value)
                consume(encoded)
                if key not in ("cashboxes", "cash_transactions"):
                    result[key] = orjson.loads(encoded)
                continue
            consume(b"[")
            rows = result[key] = []
            old_rows = previous.get(key, [])
            if key == "events" and value and old_rows:
                # Retention usually drops a few events at the front. IDs only
                # align the batches; every reused byte must still match below.
                first_id = value[0]["id"]
                for skipped, event in enumerate(old_rows[:_BATCH]):
                    if event["id"] == first_id:
                        if skipped:
                            old_rows = old_rows[skipped:]
                        break
                else:
                    old_rows = []
            unchanged = len(old_rows) == len(value)
            for start in range(0, len(value), _BATCH):
                if start:
                    consume(b",")
                end = min(start + _BATCH, len(value))
                old = old_rows[start:end]
                if len(old) == end - start:
                    block = memoryview(orjson.dumps(old))[1:-1]
                    if payload.startswith(block, offset):
                        offset += len(block)
                        rows.extend(old)
                        continue
                unchanged = False
                encoded = orjson.dumps(value[start:end])
                consume(memoryview(encoded)[1:-1])
                rows.extend(orjson.loads(encoded))
            consume(b"]")
            if unchanged:
                result[key] = old_rows
        consume(b"}")
        if offset == len(payload):
            return result
    except (KeyError, TypeError, ValueError):
        pass
    return orjson.loads(payload)


def verified_native_state(payload: bytes) -> dict | None:
    """Use the native decoder only when every input byte can be reproduced."""
    from .readonly_context_snapshot import (
        _ENCODER_ENFORCES_STATE_DEPTH,
        reject_deeply_nested_native_json,
    )

    if not payload.startswith((b'{"', b"{}")) or not payload.endswith(b"}"):
        return None
    try:
        decoded = orjson.loads(payload)
        # A large legacy integer can be silently read as an approximate float.
        if not isinstance(decoded, dict) or orjson.dumps(decoded) != payload:
            return None
    except (TypeError, ValueError):
        return None
    # As with a freshly committed source, keep the full depth walk when the
    # encoder cannot prove that the complete document is within the limit.
    if not _ENCODER_ENFORCES_STATE_DEPTH:
        reject_deeply_nested_native_json(decoded)
    return decoded


def warm_posix_card_source(store):
    """Index a validated generation once, outside the business writer lock."""
    from .readonly_context_snapshot import CommittedCardSource

    with store._snapshot_lock:
        signature = store._cold_card_signature
        if signature is None:
            return
        source = None
        try:
            if signature != store._repair_order_file_signature():
                return
            payload = json_store.read_bytes_limited(
                store._state_file,
                max_bytes=json_store.JSON_STORE_STATE_MAX_BYTES,
                label="state file",
            )
            decoded = verified_native_state(payload)
            if decoded is None or signature != store._repair_order_file_signature():
                return
            source = CommittedCardSource(store, decoded)
        except (OSError, ValueError, TypeError):
            return
        finally:
            with store._lock:
                if store._cold_card_signature == signature:
                    store._cold_card_signature = None
                    if (
                        source is not None
                        and signature
                        == store._read_cache_signature
                        == store._repair_order_file_signature()
                    ):
                        store._committed_card_source = (signature, payload, source)


def _cold_windows_card_source(store):
    """Only a previously normalized file can skip whole-board normalization."""
    from .readonly_context_snapshot import CommittedCardSource

    signature = store._cold_card_signature
    store._cold_card_signature = None
    if not store._cold_card_digest or signature != store._read_cache_signature:
        return None
    try:
        payload = json_store.read_bytes_limited(
            store._state_file, max_bytes=json_store.JSON_STORE_STATE_MAX_BYTES, label="state file"
        )
        if hashlib.sha256(payload).hexdigest() != store._cold_card_digest:
            return None
        # Use the ordinary decoder for legacy formatting, large integers and depth checks.
        state = store._decode_state(payload)
        return (
            signature,
            payload,
            CommittedCardSource(store, state, content_digest=store._cold_card_digest),
        )
    except (MemoryError, OSError, ValueError, RecursionError, json_store.StateFileCorruptedError):
        return None


def read_windows_card_snapshot(store, card_id, *, committed_only):
    from .windows_state_verifier import verified_committed_file

    with store._lock:
        cached = store._committed_card_source
        cold = not committed_only and store._cold_card_signature is not None
        if cached is None and not cold:
            return None
        with store._process_lock.acquire(existing_only=True):
            if cold:
                store._committed_card_source = None
                cached = _cold_windows_card_source(store)
            if cached is not None:
                with verified_committed_file(store._state_file, cached[1]) as verified:
                    if verified is not None:
                        result = cached[2].for_card(store, card_id)
                        if verified.current():
                            store._committed_card_source = cached
                            return result
                store._committed_card_source = None
    return None


def prime_committed_card_source(store, payload, *, state=None):
    """Cache detached source data only when the committed bytes match the file."""
    from .readonly_context_snapshot import (
        _ENCODER_ENFORCES_STATE_DEPTH,
        CommittedCardSource,
        reject_deeply_nested_native_json,
    )

    if payload is None:
        store._committed_card_source = None
        return
    signature = store._repair_order_file_signature()
    if signature is None or signature != store._validated_state_signature:
        store._committed_card_source = None
        return
    cached = store._committed_card_source
    if cached is not None and cached[0] == signature and cached[1] == payload:
        return
    if (
        json_store.read_bytes_limited(
            store._state_file,
            max_bytes=json_store.JSON_STORE_STATE_MAX_BYTES,
            label="state file",
            reuse=payload,
        )
        != payload
        or signature != store._repair_order_file_signature()
    ):
        store._committed_card_source = None
        return
    if cached is not None and state is not None and _ENCODER_ENFORCES_STATE_DEPTH:
        decoded = detached_context(payload, state, cached[2].context_state)
    else:
        decoded = orjson.loads(payload)
    if not isinstance(decoded, dict):
        store._committed_card_source = None
        return
    # Only payloads emitted by orjson qualify. Its encoder rejects integers
    # the decoder cannot preserve, and is probed for the state depth limit.
    # If the depth property is unavailable, apply the complete depth walk.
    if not _ENCODER_ENFORCES_STATE_DEPTH:
        reject_deeply_nested_native_json(decoded)
    source = CommittedCardSource(
        store,
        decoded,
        previous=cached[2] if cached else None,
        content_digest=store._validated_state_digest
        if payload is store._pending_committed_payload
        else None,
    )
    if signature != store._repair_order_file_signature():
        store._committed_card_source = None
        return
    store._committed_card_source = (signature, payload, source)
