"""Reuse detached portions of a confirmed JSON write, never the writer's objects."""

from __future__ import annotations

import orjson

from . import json_store

_BATCH = 64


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
            if key not in ("cards", "clients") or not isinstance(value, list):
                encoded = orjson.dumps(value)
                consume(encoded)
                if key not in ("cashboxes", "cash_transactions"):
                    result[key] = orjson.loads(encoded)
                continue
            consume(b"[")
            rows = result[key] = []
            old_rows = previous.get(key, [])
            for start in range(0, len(value), _BATCH):
                if start:
                    consume(b",")
                end = min(start + _BATCH, len(value))
                old = old_rows[start:end]
                if len(old) == end - start:
                    block = orjson.dumps(old)[1:-1]
                    if payload.startswith(block, offset):
                        offset += len(block)
                        rows.extend(old)
                        continue
                encoded = orjson.dumps(value[start:end])
                consume(encoded[1:-1])
                rows.extend(orjson.loads(encoded))
            consume(b"]")
        consume(b"}")
        if offset == len(payload):
            return result
    except (TypeError, ValueError):
        pass
    return orjson.loads(payload)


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
            # Disk input can contain integers outside the native JSON codec's
            # range. Only use a native decode if it reproduces every byte.
            decoded = orjson.loads(payload)
            if (
                not isinstance(decoded, dict)
                or signature != store._repair_order_file_signature()
                or orjson.dumps(decoded) != payload
            ):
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
            store._state_file, max_bytes=json_store.JSON_STORE_STATE_MAX_BYTES, label="state file"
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
    source = CommittedCardSource(store, decoded)
    if signature != store._repair_order_file_signature():
        store._committed_card_source = None
        return
    store._committed_card_source = (signature, payload, source)
