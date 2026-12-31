from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

DEFAULT_JSON_MAX_DEPTH = 512


def bounded_dict_list(value: Any, *, limit: int) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    items: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        items.append(dict(item))
        if len(items) >= limit:
            break
    return items


def bounded_text_list(value: Any, *, limit: int) -> list[str]:
    if isinstance(value, str):
        raw_items: list[Any] = [value]
    elif isinstance(value, list):
        raw_items = value
    else:
        return []
    items: list[str] = []
    for raw in raw_items:
        text = str(raw or "").strip()
        if not text:
            continue
        items.append(text)
        if len(items) >= limit:
            break
    return items


def find_mapping(value: Any, key: str, expected: Any, *, depth: int = 0) -> dict[str, Any] | None:
    if depth > 7:
        return None
    if isinstance(value, Mapping):
        if key in value and str(value.get(key)) == str(expected):
            return dict(value)
        for item in value.values():
            found = find_mapping(item, key, expected, depth=depth + 1)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value[:200]:
            found = find_mapping(item, key, expected, depth=depth + 1)
            if found is not None:
                return found
    return None


def json_safe_value(value: Any, *, depth: int = 8, nonfinite=None, drop_none_keys=True) -> Any:
    """Bound and sanitize JSON without mixing API and persisted-number policies."""
    result = [None]
    pending = [(value, depth, result, 0)]
    while pending:
        item, remaining, parent, key = pending.pop()
        if remaining <= 0:
            parent[key] = str(item)
        elif item is None or isinstance(item, (str, bool, int)):
            parent[key] = item
        elif isinstance(item, float):
            parent[key] = item if math.isfinite(item) else nonfinite
        elif isinstance(item, dict):
            parent[key] = target = {}
            pending.extend(
                (child, remaining - 1, target, str(child_key))
                for child_key, child in reversed(list(item.items()))
                if child_key is not None or not drop_none_keys
            )
        elif isinstance(item, (list, tuple, set)):
            items = list(item)
            parent[key] = target = [None] * len(items)
            pending.extend(
                (child, remaining - 1, target, index)
                for index, child in reversed(list(enumerate(items)))
            )
        else:
            parent[key] = str(item)
    return result[0]


def json_safe_storage_value(value: Any, *, depth: int = 8) -> Any:
    return json_safe_value(value, depth=depth, nonfinite=0.0)


def json_safe_api_value(value: Any, *, depth: int = 8) -> Any:
    # HTTP responses and board revisions use at most eight levels. Keep deeper
    # requests on the explicit stack used by full-state conversions.
    if depth > 8:
        return json_safe_value(value, depth=depth, drop_none_keys=False)
    return _api_value(value, depth)


def _api_value(value: Any, depth: int) -> Any:
    if depth <= 0:
        return str(value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        # At the depth boundary str(item) is still the same exact string.
        return {
            str(key): item if type(item) is str else _api_value(item, depth - 1)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [_api_value(item, depth - 1) for item in value]
    return str(value)


def reject_deeply_nested_json(
    value: Any,
    *,
    max_depth: int = DEFAULT_JSON_MAX_DEPTH,
    message: str = "JSON is too deeply nested",
) -> None:
    """Reject decoded JSON payloads that are too deep to handle safely."""

    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        current, depth = stack.pop()
        if depth > max_depth:
            raise ValueError(message)
        if type(current) is list:
            children = current
        elif type(current) is dict or isinstance(current, Mapping):
            children = current.values()
        elif isinstance(current, Sequence) and not isinstance(current, (str, bytes, bytearray)):
            children = current
        else:
            continue

        child_depth = depth + 1
        for child in children:
            # Only exact JSON scalars are leaves. Subclasses can be collections,
            # and even a leaf past the boundary must reach the depth check.
            kind = type(child)
            if child_depth <= max_depth and (
                child is None or kind is str or kind is int or kind is bool or kind is float
            ):
                continue
            stack.append((child, child_depth))
