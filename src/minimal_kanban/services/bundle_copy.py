"""Detached values for mutation drafts and payroll read snapshots."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import fields
from functools import lru_cache
from typing import Any

from ..models import CashBox, CashTransaction
from ..repair_order import RepairOrderRow

_PLAIN_MODELS = (
    RepairOrderRow,
    CashBox,
    CashTransaction,
)
_IMMUTABLE_TYPES = (str, int, float, bool, bytes, type(None))


@lru_cache(maxsize=16)
def _model_field_names(model_type: type) -> tuple[str, ...]:
    """Cache class structure only, never bundle data."""
    return tuple(field.name for field in fields(model_type))


def detach(value: Any, memo: dict[int, Any]) -> Any:
    """Copy bundle values without re-normalizing fields or breaking shared references."""
    value_type = type(value)
    if value_type in _IMMUTABLE_TYPES:
        return value
    identity = id(value)
    if identity in memo:
        return memo[identity]
    if value_type is dict:
        result = {}
        memo[identity] = result
        for key, item in value.items():
            key = key if type(key) in _IMMUTABLE_TYPES else detach(key, memo)
            result[key] = item if type(item) in _IMMUTABLE_TYPES else detach(item, memo)
        return result
    if value_type is list:
        result = []
        memo[identity] = result
        result.extend(
            item if type(item) in _IMMUTABLE_TYPES else detach(item, memo) for item in value
        )
        return result
    if value_type in _PLAIN_MODELS:
        result = object.__new__(value_type)
        memo[identity] = result
        names = vars(value) if hasattr(value, "__dict__") else _model_field_names(value_type)
        for name in names:
            item = getattr(value, name)
            detached = item if type(item) in _IMMUTABLE_TYPES else detach(item, memo)
            object.__setattr__(result, name, detached)
        return result
    return deepcopy(value, memo)
