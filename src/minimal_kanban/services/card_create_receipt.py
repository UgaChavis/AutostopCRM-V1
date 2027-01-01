"""Replay protection stored atomically in the same state as the new card."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from ..models import CARD_CREATE_RECEIPTS_SETTING
from .errors import ServiceError


@dataclass(frozen=True, slots=True)
class CardCreateReceipt:
    key: str
    fingerprint: str

    @classmethod
    def prepare(cls, payload: dict, actor_name: str, source: str) -> CardCreateReceipt | None:
        key = payload.get("idempotency_key")
        if "receipt_only" in payload and (key is None or type(payload["receipt_only"]) is not bool):
            raise ServiceError("validation_error", "Для сверки нужны ключ и логический признак.")
        if key is None:
            return None
        if not isinstance(key, str) or not key.strip() or len(key) > 256:
            raise ServiceError("validation_error", "Нужен непустой ключ создания до 256 символов.")
        body = {
            k: v
            for k, v in payload.items()
            if k not in {"idempotency_key", "_operator_session", "receipt_only"}
        }
        return cls(
            hashlib.sha256(key.strip().encode()).hexdigest(),
            hashlib.sha256(
                json.dumps([actor_name, source, body], sort_keys=True).encode()
            ).hexdigest(),
        )

    def existing_card_id(self, settings: dict) -> str | None:
        prior = settings.get(CARD_CREATE_RECEIPTS_SETTING, {}).get(self.key)
        if not prior:
            return None
        if prior["fingerprint"] != self.fingerprint:
            raise ServiceError(
                "card_create_idempotency_conflict", "Ключ связан с другой заявкой.", status_code=409
            )
        return prior["card_id"]

    def stage(self, settings: dict, card_id: str) -> None:
        receipts = settings.setdefault(CARD_CREATE_RECEIPTS_SETTING, {})
        receipts[self.key] = {"fingerprint": self.fingerprint, "card_id": card_id}
        if len(receipts) > 2000:
            del receipts[next(iter(receipts))]
