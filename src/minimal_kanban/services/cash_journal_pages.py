"""One verified cash snapshot per request, complete summaries, bounded row hydration."""

from __future__ import annotations

import hashlib
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

import orjson

if TYPE_CHECKING:
    from ..models import CashTransaction
    from .finance_read_core import FinanceReadCore, _CashboxDetails


@dataclass(frozen=True)
class _Window:
    source: _CashboxDetails
    months: int
    start: datetime
    oldest: datetime | None
    revision: str
    rows: list[tuple[CashTransaction, dict[str, Any]]]
    summary: dict[str, Any]


def _build_window(service, source, months: int, start: datetime) -> _Window:
    # Keep only one summary projection. Format notes, actors, order links and
    # monetary strings for the requested rows, not for the entire history.
    dates = {}
    ordered = []
    digest = hashlib.sha256()
    digest.update(orjson.dumps([(b.id, b.name) for b in source.cashboxes]))
    digest.update(orjson.dumps(source.order_context, option=orjson.OPT_SORT_KEYS))
    for tx in source.transactions:
        digest.update(orjson.dumps(tx.to_storage_dict()))
        if tx.created_at not in dates:
            dates[tx.created_at] = service._cash_transaction_business_datetime(tx.created_at)
        date = dates[tx.created_at]
        if date is not None and date >= start:
            ordered.append((date, tx))
    ordered.sort(key=lambda pair: (pair[0], pair[1].id), reverse=True)
    rows = []
    for date, tx in ordered:
        day = date.date().isoformat()
        year, week, _ = date.isocalendar()
        label = (
            "заказ-наряд"
            if source.order_context.get(tx.id)
            else service._cash_transaction_source_label(tx)
        )
        rows.append(
            (
                tx,
                {
                    "date": day,
                    "month_key": day[:7],
                    "week_key": f"{year}-W{week:02d}",
                    "direction": tx.direction,
                    "amount_minor": tx.amount_minor,
                    "transfer_group_id": tx.transfer_group_id,
                    "source_label": label,
                    "minute": date.replace(second=0, microsecond=0),
                },
            )
        )

    entries = [row for _, row in rows]
    summary = {"totals": service._cash_journal_totals(entries)}
    for kind, key in (("day", "date"), ("week", "week_key"), ("month", "month_key")):
        groups = service._cash_journal_group_entries(entries, key=key, kind=kind)
        summary[kind + "s"] = service._compact_cash_journal_groups(groups)
    service._cash_journal_with_opening_balances(
        summary["days"],
        all_transactions=source.transactions,
        cashboxes_by_id={box.id: box for box in source.cashboxes},
        cashboxes=source.cashboxes,
        business_dates={k: v.date().isoformat() if v else "unknown" for k, v in dates.items()},
    )
    # The rolling boundary moves even when the file has not changed.
    digest.update(orjson.dumps([months, str(start.tzinfo), len(rows)]))
    return _Window(
        source,
        months,
        start,
        ordered[-1][0] if ordered else None,
        digest.hexdigest(),
        rows,
        summary,
    )


def _window(core: FinanceReadCore, months: int, start: datetime) -> _Window:
    source = core._read_cashbox_details()
    cached = getattr(core, "_cash_journal_window", None)
    if (
        cached is not None
        and cached.source is source
        and cached.months == months
        and cached.start.tzinfo == start.tzinfo
        and cached.start <= start
        and (cached.oldest is None or start <= cached.oldest)
    ):
        return cached
    result = _build_window(core._service, source, months, start)
    # A racing builder may only replace this single immutable projection.
    # Every reader independently checks the detached source identity above.
    core._cash_journal_window = result
    return result


def _cursor(revision, rows, offset):
    # A day/week/month is a contiguous interval of the ordered ledger.
    # Narrowing to its newest group can reuse a cursor iff the offset and
    # final ordered key still match, so the loaded prefix is identical.
    tx = rows[offset - 1][0]
    anchor = orjson.dumps([revision, offset, tx.created_at, tx.id])
    return f"{offset}.{hashlib.sha256(anchor).hexdigest()}"


def _page_end(rows, start, size):
    end = min(len(rows), start + size)
    if end == len(rows):
        return end
    # Do not cut linked transfers or ambiguous legacy pairs across pages.
    # The browser pairs old rows by business minute and amount within a day.
    last = {}
    keys = {}
    for i, (tx, row) in enumerate(rows):
        if row["source_label"] != "перемещение":
            continue
        links = [("id", tx.id), ("legacy", row["minute"], tx.amount_minor)]
        if tx.related_transaction_id:
            links.append(("id", tx.related_transaction_id))
        if tx.transfer_group_id:
            links.append(("group", tx.transfer_group_id))
        keys[i] = links
        for link in links:
            last[link] = i
    for i, links in keys.items():
        if i >= end:
            break
        if i >= start:
            end = max(end, max(last[link] for link in links) + 1)
    return end


def journal_page(core: FinanceReadCore, payload: dict, months: int, start: datetime) -> dict:
    service = core._service
    size = service._validated_numeric_limit(
        payload.get("page_size"), field="page_size", default=60, maximum=250
    )
    kind = payload.get("period_kind", "")
    key = payload.get("period_key", "")
    cursor = payload.get("page_cursor", "")
    formats = {
        "": "",
        "day": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
        "week": r"[0-9]{4}-W[0-9]{2}",
        "month": r"[0-9]{4}-[0-9]{2}",
    }
    if not (
        isinstance(kind, str)
        and kind in formats
        and isinstance(key, str)
        and re.fullmatch(formats[kind], key)
    ):
        service._fail("validation_error", "Некорректный период журнала касс.")
    if not isinstance(cursor, str) or (
        cursor and not re.fullmatch(r"[1-9][0-9]{0,9}\.[0-9a-f]{64}", cursor)
    ):
        service._fail("validation_error", "Некорректная страница журнала касс.")

    window = _window(core, months, start)
    rows = window.rows
    if kind:
        field = "date" if kind == "day" else kind + "_key"
        rows = [row for row in rows if row[1][field] == key]
    offset = 0
    if cursor:
        idx = int(cursor.split(".")[0])
        if idx < len(rows) and cursor == _cursor(window.revision, rows, idx):
            offset = idx
    end = _page_end(rows, offset, size)
    entries = service._cash_journal_entries(
        [tx for tx, _ in rows[offset:end]],
        {box.id: box for box in window.source.cashboxes},
        window.source.order_context,
    )
    return {
        **deepcopy(window.summary),
        "entries": entries,
        "meta": {
            "schema_version": "cash_journal.page.v1",
            "months": months,
            "total": len(window.rows),
            "period_start": start.isoformat(),
            "period_kind": kind,
            "period_key": key,
            "period_total": len(rows),
            "returned": len(entries),
            "page_size": size,
            "revision": window.revision,
            "page_reset": bool(cursor and not offset),
            "next_cursor": _cursor(window.revision, rows, end) if end < len(rows) else "",
            "format": "json",
            "include_markdown": False,
            "compact_groups": True,
        },
    }
