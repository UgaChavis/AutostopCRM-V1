from __future__ import annotations

import math
from collections import OrderedDict
from copy import copy, deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from functools import cached_property
from threading import Lock
from typing import TYPE_CHECKING, Any

from ..models import Card, CashBox, CashTransaction, business_timezone, normalize_actor_name
from ..operator_permissions import (
    EMPLOYEES_CASHBOXES_ACCESS_PERMISSION,
    operator_has_permission,
)
from ..storage import json_store
from ..storage.cashbox_receipts import (
    CASHBOX_NOTIFICATION_SEEN_SETTING_KEY as CASHBOX_NOTIFICATION_SEEN_SETTING_KEY,
)
from ..storage.cashbox_receipts import (
    CashboxReceiptStoreError,
    newer_cashbox_receipt,
)
from .card_service_cashbox_cancellation import is_cancellation_or_cancelled, transfer_pair_matches
from .finance_audit_payment_fixes import TransactionReferences

if TYPE_CHECKING:
    from ..storage.json_store import CashboxReceiptVersion


@dataclass(frozen=True)
class _CashboxDetails:
    version: CashboxReceiptVersion | None
    cashboxes: list[CashBox]
    transactions: list[CashTransaction]
    order_context: dict[str, dict[str, object]]

    @cached_property
    def transfer_peers(self) -> dict[str, CashTransaction | None]:
        """Keep only unambiguous pairs. Also flag orphans with just an incoming link."""
        groups: dict[str, list[CashTransaction]] = {}
        if not any(
            item.transfer_group_id or item.related_transaction_id for item in self.transactions
        ):
            return {}
        refs = TransactionReferences(self.transactions)
        result: dict[str, CashTransaction | None] = {}
        for item in self.transactions:
            if item.transfer_group_id:
                groups.setdefault(item.transfer_group_id, []).append(item)
            if not item.related_transaction_id:
                continue
            matches = refs.matches(item.related_transaction_id)
            for linked in matches:
                if (
                    len(matches) != 1
                    or not linked.transfer_group_id
                    or linked.transfer_group_id != item.transfer_group_id
                    or is_cancellation_or_cancelled(item)
                ):
                    result[linked.id] = None

        def resolve(value: str) -> CashTransaction | None:
            matches = refs.matches(value)
            return matches[0] if len(matches) == 1 else None

        for members in groups.values():
            if len(members) != 2 or any(
                item.id in result or is_cancellation_or_cancelled(item) for item in members
            ):
                continue
            first, second = members
            if transfer_pair_matches(first, second, resolve):
                result[first.id] = second
                result[second.id] = first
        return result


@dataclass
class _CashboxListMemo:
    transactions: tuple[CashTransaction, ...]
    timezone: tzinfo
    boxes: tuple[list[CashBox], list[dict]] | None = None
    notices: OrderedDict[str, tuple[dict | None, dict]] = field(default_factory=OrderedDict)


class FinanceReadCore:
    """Read-only finance orchestration behind CardService public facades."""

    def __init__(self, service: Any) -> None:
        self._service = service
        self._cashbox_details: _CashboxDetails | None = None
        self._cashbox_list_memo: _CashboxListMemo | None = None
        self._cashbox_list_lock = Lock()

    def list_cashboxes(self, payload: dict | None = None, *, workspace: bool = False) -> dict:
        service = self._service
        payload = payload or {}
        limit = service._validated_limit(payload.get("limit"), default=200, maximum=1000)
        operator_session = payload.get("_operator_session")
        references_only = isinstance(operator_session, dict) and not operator_has_permission(
            operator_session, EMPLOYEES_CASHBOXES_ACCESS_PERMISSION
        )
        actor_key = normalize_actor_name(payload.get("actor_name"), default="").casefold()
        if references_only:
            cashboxes = service._ordered_cashboxes(service._store.read_cashbox_references())
            serialized = [cashbox.to_dict() for cashbox in cashboxes[:limit]]
            return {
                "cashboxes": serialized,
                "notification": None,
                "meta": {
                    "total": len(cashboxes),
                    "limit": limit,
                    "returned": len(serialized),
                    "has_more": len(cashboxes) > len(serialized),
                    "references_only": True,
                },
            }
        snapshot, receipt, notification_available = self._cashbox_list_view(actor_key)
        cashboxes = service._ordered_cashboxes(snapshot.cashboxes)
        memo = self._cashbox_list_memo_for(snapshot.transactions)
        boxes = memo.boxes
        if boxes is None or boxes[0] != cashboxes:
            boxes = (cashboxes, service._serialize_cashboxes(cashboxes, memo.transactions))
            memo.boxes = boxes
        serialized = deepcopy(boxes[1][:limit])
        notification = (
            self._cashbox_list_notice(memo, actor_key, receipt) if notification_available else None
        )
        active_revision = {}
        if active_id := payload.get("cashbox_id"):
            active_revision["active_cashbox_updated_at"] = next(
                (box.updated_at for box in cashboxes if box.id == active_id), None
            )
        result = {
            "cashboxes": serialized,
            "notification": notification,
            "meta": {
                "total": len(cashboxes),
                "transactions_total": len(snapshot.transactions),
                "limit": limit,
                "returned": len(serialized),
                "has_more": len(cashboxes) > len(serialized),
                **active_revision,
                **({"notification_unavailable": True} if notification is None else {}),
            },
        }

        if workspace and serialized:
            # The actor receipt and the order links must describe the same ledger.
            # When an external writer wins between snapshots, fall back to the
            # ordinary guarded detail read instead of joining unrelated versions.
            details = self._read_cashbox_details()
            if details.version == snapshot.version:
                selected = next(
                    (box for box in serialized if box["id"] == active_id), serialized[0]
                )
                result["detail"] = self._cashbox_page(
                    details, selected["id"], compact=True, summary=selected
                )
        return result

    def _cashbox_list_memo_for(self, transactions: tuple[CashTransaction, ...]) -> _CashboxListMemo:
        zone = business_timezone()
        with self._cashbox_list_lock:
            memo = self._cashbox_list_memo
            # The store reuses this detached tuple across unrelated board writes.
            if memo is None or memo.transactions is not transactions or memo.timezone != zone:
                memo = _CashboxListMemo(transactions, zone)
                self._cashbox_list_memo = memo
            return memo

    def _cashbox_list_notice(
        self, memo: _CashboxListMemo, actor_key: str, receipt: dict | None
    ) -> dict:
        # The receipt has just been read and checked around the ledger read.
        with self._cashbox_list_lock:
            cached = memo.notices.get(actor_key)
            if cached is not None and cached[0] == receipt:
                memo.notices.move_to_end(actor_key)
            else:
                cached = None
        if cached is None:
            notice = self._service._cashbox_notification_summary(
                memo.transactions, actor_key, receipt
            )
            with self._cashbox_list_lock:
                memo.notices[actor_key] = (receipt, notice)
                memo.notices.move_to_end(actor_key)
                if len(memo.notices) > 16:
                    memo.notices.popitem(last=False)
        else:
            notice = cached[1]
        return deepcopy(notice)

    def _cashbox_list_view(self, actor_key: str):
        service = self._service
        store = service._store
        # The actor's monotonic position must span the ledger read. Never wait
        # for the actor's filesystem lock under the shared service or state lock.
        snapshot = None
        try:
            before = store.cashbox_receipts.read(actor_key) if actor_key else None
            for _ in range(2):
                snapshot = store.read_cashbox_receipt_state()
                if not snapshot.dates_valid:
                    break
                after = store.cashbox_receipts.read(actor_key) if actor_key else None
                if before == after:
                    receipt = newer_cashbox_receipt(
                        service._registered_cashbox_receipt(
                            snapshot.transactions, snapshot.legacy_receipts.get(actor_key)
                        ),
                        service._registered_cashbox_receipt(snapshot.transactions, after),
                    )
                    return snapshot, receipt, True
                before = after
        except CashboxReceiptStoreError:
            service._logger.warning("cashbox_notification_receipt_unavailable")
        if snapshot is None:
            snapshot = store.read_cashbox_receipt_state()
        return snapshot, None, False

    def _current_cashbox_details(self) -> _CashboxDetails | None:
        store = self._service._store
        cached = self._cashbox_details
        if (
            cached is not None
            and cached.version is not None
            and cached.version.content_digest is None
            and store._cashbox_receipt_state_matches(cached.version)
        ):
            return cached
        return None

    def _read_committed_cashbox_details(self) -> _CashboxDetails | None:
        service = self._service
        store = service._store
        with store._cashbox_receipt_snapshot_lock:
            if cached := self._current_cashbox_details():
                return cached
            source = store._cashbox_receipt_source
            if source is not None and not store._cashbox_receipt_state_matches(source[0]):
                source = None
            # Share one projection across readers. Under the snapshot lock
            # only use normalized orders if both writer locks are immediately free.
            if source is not None and service._lock.acquire(blocking=False):
                try:
                    bundle = store._cached_cashbox_bundle(source[0])
                    if bundle is not None:
                        return self._cashbox_details_from_bundle(bundle, source[0])
                finally:
                    service._lock.release()
            try:
                if source is not None:
                    # Local commits keep the detached cards and ledger separately.
                    # Link payments only within the same verified file version.
                    version, state = source
                    committed = store._committed_card_source
                    if committed is None or committed[0] != version.signature:
                        return None
                    raw_cards = committed[2].context_state["cards"]
                else:
                    version, state = store._read_cashbox_source(None, full_state=True)
                    raw_cards = state.get("cards", [])
                receipt = store._cashbox_receipt_snapshot
                if receipt is not None and receipt.version == version and receipt.dates_valid:
                    cashboxes = list(receipt.cashboxes)
                    transactions = list(receipt.transactions)
                else:
                    cashboxes, _ = store._normalize_cashboxes(state)
                    transactions, _ = store._normalize_cash_transactions(state)
                # Preserve the existing migration path for legacy ledgers.
                if [box.to_storage_dict() for box in cashboxes] != state.get("cashboxes", []):
                    return None
                if [item.to_storage_dict() for item in transactions] != state.get(
                    "cash_transactions", []
                ):
                    return None
                # A legacy prepayment can synthesize a payment, but has no
                # transaction reference. Only explicit payments can link a row.
                cards = []
                for raw_card in raw_cards:
                    order = raw_card.get("repair_order")
                    if isinstance(order, dict) and order.get(
                        "payments", order.get("payment_history")
                    ):
                        card = Card.from_dict(raw_card)
                        if card.id != raw_card.get("id"):
                            return None
                        cards.append(card)
            except (ValueError, TypeError, OverflowError, json_store.StateFileCorruptedError):
                return None
            details = _CashboxDetails(
                version,
                service._ordered_cashboxes(cashboxes),
                transactions,
                service._repair_order_transaction_context(cards, transactions, cashboxes),
            )
            self._cashbox_details = details
            return details

    def _read_cashbox_details(self) -> _CashboxDetails:
        if cached := self._current_cashbox_details():
            return cached
        if not json_store._SNAPSHOT_REQUIRES_FILE_LOCK:
            if details := self._read_committed_cashbox_details():
                return details
        service = self._service
        store = service._store
        with service._lock:
            if cached := self._current_cashbox_details():
                return cached
            # Read the bundle and its verified ledger provenance together.
            with store._lock:
                bundle = store.read_bundle()
                source = store._cashbox_receipt_source
            return self._cashbox_details_from_bundle(bundle, source[0] if source else None)

    def _cashbox_details_from_bundle(
        self, bundle: dict, version: CashboxReceiptVersion | None
    ) -> _CashboxDetails:
        service = self._service
        store = service._store
        receipt = store._cashbox_receipt_snapshot
        # Like the cold reader, reuse the detached list projection only for
        # the same verified ledger. Never expose writable bundle objects.
        transactions = (
            list(receipt.transactions)
            if version is not None
            and receipt is not None
            and receipt.version == version
            and receipt.dates_valid
            else [copy(transaction) for transaction in bundle["cash_transactions"]]
        )
        details = _CashboxDetails(
            version,
            service._ordered_cashboxes([copy(box) for box in bundle["cashboxes"]]),
            transactions,
            service._repair_order_transaction_context(
                bundle["cards"], bundle["cash_transactions"], bundle["cashboxes"]
            ),
        )
        if details.version is not None and details.version.content_digest is None:
            self._cashbox_details = details
        return details

    def get_cashbox(self, payload: dict | None = None) -> dict:
        service = self._service
        payload = payload or {}
        if payload.get("view") == "workspace":
            return self.list_cashboxes(payload, workspace=True)
        transaction_limit = service._validated_limit(
            payload.get("transaction_limit"), default=300, maximum=5000
        )
        transaction_offset = _validated_offset(payload.get("transaction_offset"))
        compact = service._validated_optional_bool(payload, "compact", default=False)
        return self._cashbox_page(
            self._read_cashbox_details(),
            payload.get("cashbox_id"),
            compact=compact,
            transaction_limit=transaction_limit,
            transaction_offset=transaction_offset,
            transaction_id=payload.get("transaction_id"),
        )

    def attach_committed_view(self, result: dict, bundle: dict, active_id: str) -> None:
        """Optional UI projection from this command's detached, saved mutation input."""
        service = self._service
        boxes = service._ordered_cashboxes(bundle["cashboxes"])
        transactions = bundle["cash_transactions"]
        summaries = service._serialize_cashboxes(boxes, transactions)
        selected = next(box for box in summaries if box["id"] == active_id)
        details = _CashboxDetails(
            None,
            boxes,
            transactions,
            service._repair_order_transaction_context(bundle["cards"], transactions, boxes),
        )
        result["cashbox_view"] = {
            "cashboxes": summaries,
            "detail": self._cashbox_page(details, active_id, compact=True, summary=selected),
        }

    def _cashbox_transfer_context(
        self, details: _CashboxDetails, rows: list[CashTransaction]
    ) -> dict[str, dict]:
        """Use the same detail snapshot for both cashbox revisions."""
        boxes = {box.id: box for box in details.cashboxes}
        hints = {}
        for row in rows:
            peer = details.transfer_peers.get(row.id)
            if peer is not None and (box := boxes.get(peer.cashbox_id)):
                hints[row.id] = {
                    "transfer_peer": {
                        "transaction_id": peer.id,
                        "cashbox_id": box.id,
                        "updated_at": box.updated_at,
                    }
                }
            elif not is_cancellation_or_cancelled(row) and (
                row.id in details.transfer_peers
                or self._service._is_cashbox_transfer_transaction(row)
            ):
                hints[row.id] = {"transfer_review_required": True}
        return hints

    def _cashbox_page(
        self,
        details: _CashboxDetails,
        cashbox_id: object,
        *,
        compact: bool,
        transaction_limit: int = 100,
        transaction_offset: int = 0,
        transaction_id: object = None,
        summary: dict | None = None,
    ) -> dict:
        service = self._service
        cashbox = service._find_cashbox(details.cashboxes, cashbox_id)
        transactions = service._cashbox_transactions(details.transactions, cashbox.id)
        matching = (
            transactions
            if transaction_id is None
            else [entry for entry in transactions if entry.id == transaction_id]
        )
        returned_transactions = matching[
            transaction_offset : transaction_offset + transaction_limit
        ]
        serialize_transaction = (
            service._serialize_cash_transaction_compact
            if compact
            else service._serialize_cash_transaction
        )
        transfers = self._cashbox_transfer_context(details, returned_transactions)
        return {
            "cashbox": summary or service._serialize_cashbox(cashbox, transactions),
            "transactions": [
                serialize_transaction(item, repair_order_context=details.order_context.get(item.id))
                | transfers.get(item.id, {})
                for item in returned_transactions
            ],
            "meta": {
                "transactions_total": len(matching),
                "transaction_limit": transaction_limit,
                "transaction_offset": transaction_offset,
                "transactions_returned": len(returned_transactions),
                "has_more": transaction_offset + len(returned_transactions) < len(matching),
                "compact": compact,
            },
        }

    def get_cash_journal(self, payload: dict | None = None) -> dict:
        service = self._service
        payload = payload or {}
        months = service._validated_limit(payload.get("months"), default=3, maximum=12)
        limit = service._validated_limit(payload.get("limit"), default=5000, maximum=10000)
        include_markdown = service._validated_optional_bool(
            payload, "include_markdown", default=True
        )
        compact_groups = service._validated_optional_bool(payload, "compact_groups", default=False)
        period_start = datetime.now(tz=business_timezone()) - timedelta(days=30 * months)
        if "page_size" in payload:
            from .cash_journal_pages import journal_page

            return journal_page(self, payload, months, period_start)
        export = service._validated_optional_bool(payload, "export_markdown", default=False)
        details = self._read_cashbox_details()
        ordered, balances_by_date = service._cash_journal_period_rows(
            details.transactions, period_start
        )
        if export:
            limit = max(1, len(ordered))
        journal = service._build_cash_journal(
            [tx for _, tx in ordered[:limit]],
            {cashbox.id: cashbox for cashbox in details.cashboxes},
            months=months,
            limit=limit,
            total=len(ordered),
            period_start=period_start,
            all_transactions=details.transactions,
            balances_by_date=balances_by_date,
            cashboxes=details.cashboxes,
            repair_order_transaction_context=details.order_context,
            include_markdown=export or include_markdown,
            compact_groups=compact_groups,
        )
        if export:
            return {"markdown": journal["markdown"], "meta": journal["meta"]}
        result = {
            "entries": journal["entries"],
            "days": journal["days"],
            "weeks": journal["weeks"],
            "months": journal["months"],
            "totals": journal["totals"],
            "meta": journal["meta"],
        }
        if include_markdown:
            result["markdown"] = journal["markdown"]
            result["text"] = journal["markdown"]
        return result

    def get_finance_audit(self, payload: dict | None = None) -> dict:
        service = self._service
        with service._lock:
            _ = payload or {}
            bundle = service._store.read_bundle()
            return service._build_finance_audit(bundle)


def _validated_offset(value: Any, *, default: int = 0, maximum: int = 1_000_000) -> int:
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return default
    try:
        numeric = float(value)
    except (OverflowError, TypeError, ValueError):
        return default
    if not math.isfinite(numeric) or not numeric.is_integer():
        return default
    if numeric <= 0:
        return 0
    if numeric > maximum:
        return maximum
    return int(numeric)
