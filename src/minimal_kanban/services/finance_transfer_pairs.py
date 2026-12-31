"""Read-only transfer checks shared by cashbox details and the finance audit."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models import CashTransaction
from .card_service_cashbox_cancellation import (
    is_cancellation_or_cancelled,
    transfer_pair_mismatches,
)
from .finance_audit_payment_fixes import TransactionReferences


@dataclass
class TransferReview:
    peers: dict[str, CashTransaction | None] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)

    def report(
        self, row: CashTransaction, peer: CashTransaction | None, reasons: list[str]
    ) -> None:
        data = {
            "transfer_group_id": row.transfer_group_id,
            "related_transaction_id": row.related_transaction_id,
            "mismatch_reasons": reasons,
            "amount_minor": row.amount_minor,
        }
        if peer is not None:
            data.update(peer_cash_transaction_id=peer.id, peer_amount_minor=peer.amount_minor)
        missing = "missing" in reasons
        code = "transfer_pair_amount_mismatch" if "amount" in reasons else "transfer_pair_mismatch"
        self.issues.append(
            {
                "code": "transfer_pair_missing" if missing else code,
                "severity": "error",
                "message": "Не найдено парное движение перемещения между кассами."
                if missing
                else "Парные операции внутреннего перемещения кассы не совпадают.",
                "transaction": row,
                "data": data,
            }
        )


def review_transfers(refs: TransactionReferences[CashTransaction]) -> TransferReview:
    review = TransferReview()
    groups: dict[str, list[CashTransaction]] = {}
    singles: list[CashTransaction] = []
    for row in refs.transactions:
        if row.transfer_group_id:
            groups.setdefault(row.transfer_group_id, []).append(row)
        elif row.related_transaction_id and not is_cancellation_or_cancelled(row):
            singles.append(row)
        if not row.related_transaction_id:
            continue
        matches = refs.matches(row.related_transaction_id)
        for linked in matches:
            if (
                len(matches) != 1
                or not linked.transfer_group_id
                or linked.transfer_group_id != row.transfer_group_id
                or is_cancellation_or_cancelled(row)
            ):
                # An inbound orphan or reversal prevents treating a row as manual.
                review.peers[linked.id] = None

    def resolve(value: str) -> CashTransaction | None:
        matches = refs.matches(value)
        return matches[0] if len(matches) == 1 else None

    def order(item: CashTransaction) -> tuple[bool, str]:
        return item.direction != "expense", item.id

    for members in groups.values():
        active = [row for row in members if not is_cancellation_or_cancelled(row)]
        if not active:
            continue
        first = min(active, key=order)
        if len(members) == 1:
            singles.append(first)
            continue
        if len(members) != 2:
            review.report(first, None, ["group_size"])
            continue
        other = members[0] if first is members[1] else members[1]
        reasons = transfer_pair_mismatches(first, other, resolve)
        if len(active) != 2:
            reasons.append("cancelled")
        elif any(item.id in review.peers for item in members):
            reasons.append("incoming_link")
        if reasons:
            review.report(first, other, reasons)
        else:
            review.peers[first.id] = other
            review.peers[other.id] = first

    # Two detached rows may still name one another. Report that broken pair once.
    seen: set[frozenset[str]] = set()
    for row in sorted(singles, key=order):
        peer = resolve(row.related_transaction_id)
        if peer is None:
            review.report(row, None, ["missing"])
            continue
        key = frozenset((row.id, peer.id))
        if key not in seen:
            seen.add(key)
            review.report(row, peer, transfer_pair_mismatches(row, peer, resolve))
    return review
