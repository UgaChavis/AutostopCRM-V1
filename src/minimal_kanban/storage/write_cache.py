"""Private, bounded indexes used only while converting the current store bundle."""

from __future__ import annotations

from collections.abc import Iterable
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


def same_record(item, row):
    """Check the serialized fields without allocating two tuples per unchanged row."""
    if type(item) is CashTransaction:
        return (
            row["id"] is item.id
            and row["cashbox_id"] is item.cashbox_id
            and row.get("registration_seq", 0) is item.registration_seq
            and row["direction"] is item.direction
            and row["amount_minor"] is item.amount_minor
            and row["note"] is item.note
            and row["created_at"] is item.created_at
            and row["actor_name"] is item.actor_name
            and row["source"] is item.source
            and row["employee_id"] is item.employee_id
            and row["employee_name"] is item.employee_name
            and row["transaction_kind"] is item.transaction_kind
            and row["transfer_group_id"] is item.transfer_group_id
            and row["related_transaction_id"] is item.related_transaction_id
        )
    if type(item) is not AuditEvent or type(item.details) is not dict:
        return False
    if not (
        row["id"] is item.id
        and row["timestamp"] is item.timestamp
        and row["actor_name"] is item.actor_name
        and row["source"] is item.source
        and row["action"] is item.action
        and row["message"] is item.message
        and row["card_id"] is item.card_id
    ):
        return False
    # Only the outer details dict is copied. Nested objects are shared and
    # always fully serialized, so key order and reference identity both matter.
    details = row["details"]
    current = item.details
    if len(details) != len(current):
        return False
    if not details:
        return True
    for (key, value), (old_key, old_value) in zip(current.items(), details.items(), strict=True):
        if key is not old_key or value is not old_value:
            return False
    return True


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
