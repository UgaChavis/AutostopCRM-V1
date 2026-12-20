"""Private, bounded indexes used only while converting the current store bundle."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from operator import attrgetter, is_, itemgetter
from typing import Any

from ..models import AuditEvent, CashTransaction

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


def _project(model, special):
    # All other storage fields are the dataclass attributes themselves.
    names = tuple(field.name for field in fields(model) if field.name != special)
    attributes = attrgetter(*names)
    stored = itemgetter(*names)

    def matches(item, row):
        return all(map(is_, attributes(item), stored(row)))

    return matches


_event_fields_match = _project(AuditEvent, "details")
_cash_fields_match = _project(CashTransaction, "registration_seq")


def same_record(item, row):
    """Check the same fields as the canonical serializer without building a second row."""
    if type(item) is CashTransaction:
        return row.get("registration_seq", 0) is item.registration_seq and _cash_fields_match(
            item, row
        )
    if type(item) is not AuditEvent or type(item.details) is not dict:
        return False
    # Only the outer details dict is copied. Nested objects are shared and
    # always fully serialized, so key order and reference identity both matter.
    details = row["details"]
    return (
        len(details) == len(item.details)
        and all(map(is_, details, item.details))
        and all(map(is_, details.values(), item.details.values()))
        and _event_fields_match(item, row)
    )


def unversioned_rows(values, previous, converter):
    current = {}
    payloads = []
    for item in values:
        key = id(item)
        cached = previous.get(key)
        if cached is None or cached[0] is not item or not same_record(item, cached[2]):
            cached = (item, None, converter(item))
        current[key] = cached
        payloads.append(cached[2])
    return current, payloads


def sort_if_needed(items, *, key):
    """Verify every key without keeping a second list of keys for ordered rows."""
    previous = None
    for item in items:
        current = key(item)
        if previous is not None and current < previous:
            items.sort(key=key)
            return
        previous = current
