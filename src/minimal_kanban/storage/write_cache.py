"""Private, bounded indexes used only while converting the current store bundle."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

_Versions = dict[str, tuple[int, str]]


def trusted_versions(items: Iterable[Any], previous: _Versions) -> _Versions:
    # Keep immutable tuples for unchanged records across writes. Never mutate the
    # old index or retain a removed record.
    result = {}
    for item in items:
        version = (id(item), item.updated_at)
        cached = previous.get(item.id)
        result[item.id] = cached if cached == version else version
    return result


def same_record(previous: dict[str, Any], current: dict[str, Any]) -> bool:
    """Compare unversioned storage fields including key order and exact types.

    AuditEvent.to_dict copies the outer details dict. Its nested objects keep
    their identity and will be fully serialized on every write.
    """
    if len(previous) != len(current):
        return False
    for (key, old), (field, value) in zip(previous.items(), current.items(), strict=True):
        if key != field:
            return False
        if old is value:
            continue
        if key != "details" or len(old) != len(value):
            return False
        for a, b in zip(old, value, strict=True):
            if a is not b or old[a] is not value[b]:
                return False
    return True
