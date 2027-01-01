from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import stat
import tempfile
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from contextlib import nullcontext
from datetime import datetime, timedelta
from logging import Logger
from pathlib import Path
from threading import Lock
from typing import Any, BinaryIO, NamedTuple

from .config import get_operator_activity_dir
from .models import (
    normalize_actor_name,
    normalize_text,
    parse_business_datetime,
    parse_datetime,
    utc_now,
    utc_now_iso,
)
from .services.errors import ServiceError
from .storage.file_lock import ProcessFileLock
from .storage.limited_io import read_text_limited

OPERATOR_ACTIVITY_SCHEMA_VERSION = 1
DEFAULT_ACTIVITY_PAGE_SIZE = 100
MAX_ACTIVITY_PAGE_SIZE = 500
MAX_ACTIVITY_OFFSET = 1_000_000
MAX_ACTIVITY_AGGREGATE_COUNT = 1_000_000_000
MAX_ACTIVITY_FILTER_DAYS = 3650
MAX_DETAIL_RETENTION_DAYS = 3650
DEFAULT_DETAIL_RETENTION_DAYS = 90
DEFAULT_AGGREGATE_RETENTION_MONTHS = 24
OPERATOR_ACTIVITY_AGGREGATE_MAX_BYTES = 1 * 1024 * 1024
OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES = 5 * 1024 * 1024
OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES = 2 * 1024 * 1024
OPERATOR_ACTIVITY_JSONL_DISCARD_CHUNK_BYTES = 64 * 1024
_ACTIVITY_LIST_CACHE_MAX_BYTES = 12 * 1024 * 1024
_ACTIVITY_LIST_CACHE_MAX_ROWS = 50_000
_ACTIVITY_LIST_CACHE_MAX_FILES = 16
_FileVersion = tuple[int, int, int, int, int]
REDACTED_SECRET_VALUE = "<redacted>"
SENSITIVE_DETAIL_KEY_FRAGMENTS = frozenset(
    {
        "access_token",
        "authorization",
        "client_secret",
        "password",
        "secret",
        "session",
        "token",
    }
)

MODULE_LABELS = {
    "auth": "Вход",
    "card": "Карточки",
    "board": "Доска",
    "client": "Клиенты",
    "vehicle": "Автомобили",
    "repair_order": "Заказ-наряд",
    "cashbox": "Касса",
    "employee": "Сотрудники",
    "payroll": "Зарплата",
    "file": "Файлы",
    "admin": "Админ",
    "agent": "Агент",
}

ACTION_LABELS = {
    "login": "Вошел в систему",
    "logout": "Вышел из системы",
    "card_opened": "Открыл карточку",
    "repair_order_updated": "Обновил работы",
    "cash_transaction_created": "Кассовая операция",
}


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Unsupported JSON constant: {value}")


def _json_safe_value(value: Any, *, depth: int = 8) -> Any:
    if depth <= 0:
        return str(value)
    if value is None or isinstance(value, str | bool | int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {
            str(key): (
                REDACTED_SECRET_VALUE
                if _is_sensitive_detail_key(key)
                else _json_safe_value(item, depth=depth - 1)
            )
            for key, item in value.items()
            if key is not None
        }
    if isinstance(value, list | tuple | set):
        return [_json_safe_value(item, depth=depth - 1) for item in value]
    return str(value)


def _is_sensitive_detail_key(key: object) -> bool:
    normalized = str(key or "").strip().replace("-", "_").lower()
    if not normalized:
        return False
    return any(fragment in normalized for fragment in SENSITIVE_DETAIL_KEY_FRAGMENTS)


def _json_dumps(
    payload: Any,
    *,
    indent: int | None = None,
    separators: tuple[str, str] | None = None,
    sort_keys: bool = False,
) -> str:
    return json.dumps(
        _json_safe_value(payload),
        ensure_ascii=False,
        indent=indent,
        separators=separators,
        sort_keys=sort_keys,
        allow_nan=False,
    )


def _file_version(info: os.stat_result) -> _FileVersion:
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size


class _ActivityRows(NamedTuple):
    rows: list[dict[str, Any]]
    tail_limited: bool = False


class OperatorActivityService:
    def __init__(self, *, activity_dir: Path | None = None, logger: Logger | None = None) -> None:
        self._activity_dir = activity_dir or get_operator_activity_dir()
        self._current_dir = self._activity_dir / "current"
        self._details_dir = self._activity_dir / "details"
        self._aggregates_dir = self._activity_dir / "aggregates"
        self._logger = logger
        self._lock = ProcessFileLock(self._activity_dir / ".operator-activity.lock")
        self._listing_cache_lock = Lock()
        self._listing_cache: OrderedDict[Path, tuple[bytes, list[dict[str, Any]]]] = OrderedDict()

    @property
    def activity_dir(self) -> Path:
        return self._activity_dir

    def record_activity(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        row = self._compact_row(payload)
        details = payload.get("details")
        with self._lock.acquire():
            self._current_dir.mkdir(parents=True, exist_ok=True)
            self._details_dir.mkdir(parents=True, exist_ok=True)
            if isinstance(details, dict) and details:
                try:
                    details_ref = self._append_details(row, details)
                except ValueError as exc:
                    if self._logger is not None:
                        self._logger.warning(
                            "operator_activity_details_write_skipped activity_id=%s error=%s",
                            row["id"],
                            exc,
                        )
                else:
                    row["details_ref"] = details_ref
            self._append_jsonl(self._current_file(row["timestamp"]), row)
        return {"activity": dict(row)}

    def list_activity(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        offset = _non_negative_int(payload.get("offset"), default=0, maximum=MAX_ACTIVITY_OFFSET)
        limit = max(
            1,
            _non_negative_int(
                payload.get("limit"),
                default=DEFAULT_ACTIVITY_PAGE_SIZE,
                maximum=MAX_ACTIVITY_PAGE_SIZE,
            ),
        )
        selection, _ = self._filtered_current_rows(payload, cached=True)
        rows = selection.rows
        rows.sort(key=lambda item: parse_datetime(item["timestamp"]), reverse=True)
        page = [dict(row) for row in rows[offset : offset + limit]]
        return {
            "activities": page,
            "meta": {
                "total": len(rows),
                "offset": offset,
                "limit": limit,
                "has_more": offset + limit < len(rows),
                "tail_limited": selection.tail_limited,
            },
        }

    def get_activity_details(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        activity_id = normalize_text(
            payload.get("activity_id") or payload.get("id"), default="", limit=80
        )
        details_ref = normalize_text(payload.get("details_ref"), default="", limit=160)
        if not activity_id and not details_ref:
            self._fail(
                "validation_error",
                "Нужно передать activity_id или details_ref.",
                details={"field": "activity_id"},
            )
        activity = self._find_activity(activity_id=activity_id, details_ref=details_ref)
        if activity is None:
            self._fail("not_found", "Событие журнала не найдено.", status_code=404)
        resolved_ref = details_ref or str(activity.get("details_ref") or "")
        return {
            "activity": activity,
            "details": self._load_details(resolved_ref, activity_id=activity.get("id")) or {},
        }

    def get_activity_aggregates(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        selection, include_aggregates = self._filtered_current_rows(payload)
        fields = {
            "by_user": "username",
            "by_module": "module",
            "by_action": "action",
            "by_source": "source",
        }
        counts: dict[str, dict[str, int]] = {key: {} for key in fields}
        incomplete = include_aggregates and self._add_aggregate_counts(counts, payload)
        for row in selection.rows:
            for key, field in fields.items():
                _increment(counts[key], str(row.get(field) or ""))
        return {
            **counts,
            "meta": {
                "source": "current_and_aggregates" if include_aggregates else "current",
                "total": sum(counts["by_user"].values()),
                "tail_limited": selection.tail_limited,
                "aggregate_incomplete": incomplete,
            },
        }

    def compact_activity(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        apply = bool(payload.get("apply"))
        dry_run = bool(payload.get("dry_run") or not apply)
        backup = bool(payload.get("backup"))
        retention_days = max(
            1,
            _non_negative_int(
                payload.get("retention_days"),
                default=DEFAULT_DETAIL_RETENTION_DAYS,
                maximum=MAX_DETAIL_RETENTION_DAYS,
            ),
        )
        if apply and not backup:
            self._fail("validation_error", "--apply требует backup.", details={"field": "backup"})

        backup_dir = ""
        if dry_run:
            total, eligible = self._prepare_compaction(retention_days, stage=None)
        else:
            with (
                self._lock.acquire(),
                tempfile.TemporaryDirectory(
                    prefix=".operator-activity-", dir=self._activity_dir.parent
                ) as temp,
            ):
                stage = Path(temp)
                total, eligible = self._prepare_compaction(retention_days, stage=stage)
                backup_dir = self._backup_activity_dir()
                self._install_compaction(stage, Path(backup_dir))
        removed = 0 if dry_run else eligible
        return {
            "dry_run": dry_run,
            "retention_days": retention_days,
            "current_rows_total": total,
            "eligible_rows": eligible,
            "removed_rows": removed,
            "remaining_rows": total - removed,
            "backup_dir": backup_dir,
        }

    def export_activity(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        date_from, date_to = self._activity_bounds(payload)
        request = {**payload, "limit": MAX_ACTIVITY_PAGE_SIZE, "days": 0}
        if date_from:
            request["date_from"] = date_from.isoformat()
        page = self.list_activity(request)
        rows = page["activities"]
        meta = page["meta"]
        offset = meta["offset"]
        end = offset + len(rows)
        next_page = None
        if meta["has_more"] and end <= MAX_ACTIVITY_OFFSET:
            # Each export writes its own audit event. Keep the initial time range
            # for subsequent pages, including a fixed lower bound for "days".
            upper = date_to.isoformat() if offset and date_to else rows[0]["timestamp"]
            next_page = {"offset": end, "date_to": upper}
            if date_from:
                next_page.update(date_from=date_from.isoformat(), days=0)
        username = _normalized_username(payload.get("username"))
        lines = [
            "ЖУРНАЛ ДЕЙСТВИЙ ОПЕРАТОРОВ",
            f"Пользователь: {username or 'ВСЕ'}",
            f"Строк: {len(rows)}",
        ]
        if rows:
            lines.append(f"Показаны строки {offset + 1}–{end} из {meta['total']}.")
        else:
            lines.append(f"Всего найдено: {meta['total']}.")
        if meta["tail_limited"]:
            lines.append("Журнал неполный. Для больших файлов прочитан только конец.")
        if meta["has_more"]:
            lines.append("Есть продолжение." if next_page else "Для продолжения сузьте период.")
        lines.append("")
        for row in rows:
            amount = str(row.get("amount") or "").strip()
            amount_suffix = f" | сумма: {amount}" if amount else ""
            lines.append(
                " | ".join(
                    [
                        str(row.get("timestamp") or "-"),
                        str(row.get("username") or "-"),
                        self._module_label(str(row.get("module") or "")),
                        str(row.get("action_label") or row.get("action") or "-"),
                        str(row.get("object_label") or "-"),
                        str(row.get("summary") or "-"),
                        str(row.get("source") or "-"),
                    ]
                )
                + amount_suffix
            )
        file_name = "operator-activity"
        if username:
            file_name += f"-{username.lower()}"
        if offset:
            file_name += f"-{offset + 1}"
        return {
            "file_name": f"{file_name}.txt",
            "text": "\n".join(lines) + "\n",
            "meta": {**meta, "next_page": next_page},
        }

    def _compact_row(self, payload: dict[str, Any]) -> dict[str, Any]:
        timestamp = _normalized_timestamp(payload.get("timestamp"))
        action = _normalized_slug(payload.get("action"), default="operator_action", limit=80)
        module = _normalized_slug(payload.get("module"), default="activity", limit=40)
        row = {
            "schema_version": OPERATOR_ACTIVITY_SCHEMA_VERSION,
            "id": normalize_text(payload.get("id"), default="", limit=80) or uuid.uuid4().hex,
            "timestamp": timestamp,
            "username": _normalized_username(payload.get("username")),
            "module": module,
            "action": action,
            "action_label": normalize_text(
                payload.get("action_label") or ACTION_LABELS.get(action),
                default=action,
                limit=80,
            ),
            "object_type": _normalized_slug(payload.get("object_type"), default="", limit=60),
            "object_id": normalize_text(payload.get("object_id"), default="", limit=120),
            "object_label": normalize_text(payload.get("object_label"), default="", limit=220),
            "summary": normalize_text(payload.get("summary"), default="", limit=500),
            "amount": normalize_text(payload.get("amount"), default="", limit=40),
            "source": _normalized_slug(payload.get("source"), default="api", limit=32),
            "severity": _normalized_slug(payload.get("severity"), default="normal", limit=24),
            "details_ref": "",
        }
        if not row["username"]:
            self._fail(
                "validation_error", "Нужно указать пользователя.", details={"field": "username"}
            )
        return row

    def _append_details(self, row: dict[str, Any], details: dict[str, Any]) -> str:
        record = {
            "schema_version": OPERATOR_ACTIVITY_SCHEMA_VERSION,
            "activity_id": row["id"],
            "timestamp": row["timestamp"],
            "details": details,
        }
        details_file = self._details_file(row["timestamp"])
        self._append_jsonl(details_file, record)
        return f"{details_file.name}#{row['id']}"

    def _read_current_rows(self, *, cached: bool = False) -> _ActivityRows:
        paths = sorted(self._current_dir.glob("*.jsonl"))
        if cached:
            with self._listing_cache_lock:
                for path in self._listing_cache.keys() - set(paths):
                    del self._listing_cache[path]
        rows = []
        tail_limited = False
        for path in paths:
            page = self._read_jsonl(path, cached=cached)
            rows.extend(page.rows)
            tail_limited |= page.tail_limited
        return _ActivityRows(rows, tail_limited)

    def _add_aggregate_counts(
        self, counts: dict[str, dict[str, int]], payload: dict[str, Any]
    ) -> bool:
        """Add compatible monthly counts and report incomplete archive data."""
        filters = (
            _normalized_username(payload.get("username")),
            _normalized_slug(payload.get("module"), default="", limit=80),
            _normalized_slug(payload.get("action"), default="", limit=80),
            _normalized_slug(payload.get("source"), default="", limit=80),
        )
        incomplete = False
        for path in sorted(self._aggregates_dir.glob("*.json")):
            try:
                aggregate = json.loads(
                    self._read_aggregate_text(path),
                    parse_constant=_reject_json_constant,
                )
            except (OSError, ValueError, RecursionError) as exc:
                if self._logger is not None:
                    self._logger.warning(
                        "operator_activity_aggregate_read_failed path=%s error=%s", path, exc
                    )
                incomplete = True
                continue
            if not isinstance(aggregate, dict):
                incomplete = True
                continue
            buckets = _clean_count_mapping(aggregate.get("buckets"))
            if not buckets:
                if any(filters[1:]):
                    # Legacy totals cannot reconstruct intersections of dimensions.
                    incomplete = True
                else:
                    incomplete |= self._add_legacy_counts(counts, aggregate, filters[0])
                continue
            for bucket, count in buckets.items():
                parts = bucket.split("|", maxsplit=3)
                if len(parts) != 4:
                    incomplete = True
                    continue
                if any(
                    wanted and actual != wanted
                    for wanted, actual in zip(filters, parts, strict=True)
                ):
                    continue
                for key, label in zip(
                    ("by_user", "by_module", "by_action", "by_source"), parts, strict=True
                ):
                    _increment_by(counts[key], label, count)
        return incomplete

    @staticmethod
    def _add_legacy_counts(
        counts: dict[str, dict[str, int]], aggregate: dict[str, Any], username: str
    ) -> bool:
        users = _clean_count_mapping(aggregate.get("by_user"))
        if username:
            users = {username: users.get(username, 0)}
        total = sum(users.values())
        incomplete = False
        for key, values in counts.items():
            if key == "by_user":
                entries = users
            elif username:
                # A missing per-user breakdown must never fall back to team totals.
                nested = aggregate.get(key.replace("by_", "by_user_", 1))
                entries = (
                    _clean_count_mapping(nested.get(username)) if isinstance(nested, dict) else {}
                )
            else:
                entries = _clean_count_mapping(aggregate.get(key))
            if sum(entries.values()) != total:
                incomplete = True
            for label, count in entries.items():
                _increment_by(values, label, count)
        return incomplete

    def _write_aggregates(
        self,
        rows: Iterable[dict[str, Any]],
        *,
        destination: Path | None = None,
        dry_run: bool = False,
    ) -> None:
        by_month: dict[str, dict[str, Any]] = {}
        for row in rows:
            month = _month_from_timestamp(str(row.get("timestamp") or ""))
            if month not in by_month:
                path = self._aggregates_dir / f"{month}.json"
                by_month[month] = self._read_aggregate_file(path, month)
            self._add_row_to_aggregate(by_month[month], row)
        for month, aggregate in by_month.items():
            text = self._aggregate_payload_text(aggregate)
            if not dry_run:
                self._write_text_atomic(
                    (destination or self._aggregates_dir) / f"{month}.json", text
                )

    def _aggregate_payload_text(self, aggregate: dict[str, Any]) -> str:
        payload = _json_dumps(aggregate, indent=2, sort_keys=True) + "\n"
        if len(payload.encode("utf-8")) > OPERATOR_ACTIVITY_AGGREGATE_MAX_BYTES:
            raise ValueError("operator activity aggregate is too large")
        return payload

    def _write_text_atomic(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temp_path.write_text(text, encoding="utf-8")
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)

    def _read_aggregate_file(self, path: Path, month: str) -> dict[str, Any]:
        if path.is_symlink():
            raise ValueError("Cannot compact a linked activity aggregate")
        if not path.exists():
            return self._normalized_aggregate_payload({}, month)
        try:
            raw = json.loads(self._read_aggregate_text(path), parse_constant=_reject_json_constant)
        except RecursionError as exc:
            raise ValueError("Invalid activity aggregate") from exc
        if (
            not isinstance(raw, dict)
            or raw.get("month", month) != month
            or raw.get("schema_version", OPERATOR_ACTIVITY_SCHEMA_VERSION)
            != OPERATOR_ACTIVITY_SCHEMA_VERSION
        ):
            raise ValueError("Invalid activity aggregate")
        aggregate = self._normalized_aggregate_payload(raw, month)
        # Adding the first bucket to a legacy summary would hide all earlier
        # counts from readers, which prefer buckets whenever available.
        if any(raw.get(k) for k in ("by_user", "by_module", "by_action", "by_source")):
            if (
                not aggregate["buckets"]
                or sum(aggregate["buckets"].values()) != aggregate["rows_total"]
            ):
                raise ValueError(
                    "Incomplete operator activity aggregate. Keep the original summary."
                )
        return aggregate

    def _read_aggregate_text(self, path: Path) -> str:
        return read_text_limited(
            path,
            max_bytes=OPERATOR_ACTIVITY_AGGREGATE_MAX_BYTES,
            label="operator activity aggregate",
        )

    def _normalized_aggregate_payload(self, payload: dict[str, Any], month: str) -> dict[str, Any]:
        return {
            "schema_version": OPERATOR_ACTIVITY_SCHEMA_VERSION,
            "month": normalize_text(payload.get("month"), default=month, limit=16) or month,
            "rows_total": _non_negative_int(
                payload.get("rows_total"), default=0, maximum=MAX_ACTIVITY_AGGREGATE_COUNT
            ),
            "by_user": _clean_count_mapping(payload.get("by_user")),
            "by_day": _clean_count_mapping(payload.get("by_day")),
            "by_module": _clean_count_mapping(payload.get("by_module")),
            "by_action": _clean_count_mapping(payload.get("by_action")),
            "by_source": _clean_count_mapping(payload.get("by_source")),
            "buckets": _clean_count_mapping(payload.get("buckets")),
        }

    def _add_row_to_aggregate(self, aggregate: dict[str, Any], row: dict[str, Any]) -> None:
        rows_total = _non_negative_int(
            aggregate.get("rows_total"), default=0, maximum=MAX_ACTIVITY_AGGREGATE_COUNT
        )
        aggregate["rows_total"] = min(MAX_ACTIVITY_AGGREGATE_COUNT, rows_total + 1)
        username = str(row.get("username") or "-")
        module = str(row.get("module") or "-")
        action = str(row.get("action") or "-")
        source = str(row.get("source") or "-")
        timestamp = str(row.get("timestamp") or "")
        day = timestamp[:10] if len(timestamp) >= 10 else "unknown"
        _increment(aggregate["by_user"], username)
        _increment(aggregate["by_day"], day)
        _increment(aggregate["by_module"], module)
        _increment(aggregate["by_action"], action)
        _increment(aggregate["by_source"], source)
        _increment(aggregate["buckets"], "|".join((username, module, action, source)))

    def _prepare_compaction(self, retention_days: int, *, stage: Path | None) -> tuple[int, int]:
        if self._aggregates_dir.is_symlink():
            raise ValueError("Cannot compact a linked activity directory")
        cutoff = utc_now() - timedelta(days=retention_days)
        seen: set[str] = set()
        expired: set[str] = set()

        def remove_event(row: dict[str, Any]) -> bool:
            key = row.get("id")
            timestamp = parse_datetime(row.get("timestamp"))
            if not isinstance(key, str) or not key or key in seen or timestamp is None:
                raise ValueError("Invalid or duplicate operator activity")
            seen.add(key)
            if timestamp >= cutoff:
                return False
            expired.add(key)
            return True

        def remove_details(row: dict[str, Any]) -> bool:
            key = row.get("activity_id")
            if not isinstance(key, str) or not key:
                raise ValueError("Invalid operator activity details")
            return key in expired

        events = self._filter_for_compaction(self._current_dir, stage, remove_event)
        self._write_aggregates(
            events,
            destination=stage / "aggregates" if stage else None,
            dry_run=stage is None,
        )
        if expired:
            for _ in self._filter_for_compaction(self._details_dir, stage, remove_details):
                pass
        return len(seen), len(expired)

    def _filter_for_compaction(
        self, directory: Path, stage: Path | None, remove: Callable[[dict[str, Any]], bool]
    ) -> Iterator[dict[str, Any]]:
        # Listing may sample a tail and skip damaged lines. Replacement must account
        # for every record, retaining its original bytes even for a large month.
        if directory.is_symlink():
            raise ValueError("Cannot compact a linked activity directory")
        for path in sorted(directory.glob("*.jsonl")):
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValueError("Cannot compact a non-regular activity file")
            target = stage / directory.name / path.name if stage else None
            if target:
                target.parent.mkdir(exist_ok=True)
            changed = False
            with (
                path.open("rb") as source,
                target.open("xb") if target else nullcontext() as output,
            ):
                while raw := source.readline(OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES + 2):
                    if len(raw.rstrip(b"\r\n")) > OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES:
                        raise ValueError("Operator activity line too large")
                    row = self._decode_jsonl_record(path, raw)
                    if row is None:
                        raise ValueError("Invalid operator activity record")
                    if remove(row):
                        changed = True
                        yield row
                    elif output:
                        output.write(raw)
            if target and not changed:
                target.unlink()

    def _install_compaction(self, stage: Path, backup: Path) -> None:
        installed = []
        try:
            for source in sorted(stage.glob("*/*")):
                relative = source.relative_to(stage)
                target = self._activity_dir / relative
                target.parent.mkdir(exist_ok=True)
                if target.exists():
                    shutil.copymode(target, source)
                source.replace(target)
                installed.append(relative)
        except BaseException:
            for relative in reversed(installed):
                saved = backup / relative
                target = self._activity_dir / relative
                if saved.exists():
                    shutil.copy2(saved, stage / relative)
                    (stage / relative).replace(target)
                else:
                    target.unlink()
            raise

    def _backup_activity_dir(self) -> str:
        if not self._activity_dir.exists():
            return ""
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        backup_dir = self._activity_dir.parent / f"{self._activity_dir.name}.backup-{timestamp}"
        if backup_dir.exists():
            backup_dir = backup_dir.with_name(f"{backup_dir.name}-{uuid.uuid4().hex[:8]}")
        shutil.copytree(
            self._activity_dir,
            backup_dir,
            ignore=shutil.ignore_patterns(".operator-activity.lock"),
            symlinks=True,
        )
        return str(backup_dir)

    def _activity_date(self, value: Any, *, upper: bool = False) -> datetime | None:
        raw = str(value or "").strip()
        if not raw:
            return None
        calendar_day = re.fullmatch(r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.(?:\d{2}|\d{4}))", raw)
        parsed = parse_business_datetime(raw) if calendar_day else parse_datetime(raw)
        if parsed is None:
            field = "date_to" if upper else "date_from"
            self._fail(
                "validation_error", "Некорректная дата в фильтре журнала.", details={"field": field}
            )
        if calendar_day and upper:
            return parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
        return parsed

    def _activity_bounds(self, payload: dict[str, Any]) -> tuple[datetime | None, datetime | None]:
        date_from = self._activity_date(
            payload.get("date_from") or payload.get("from") or payload.get("start")
        )
        date_to = self._activity_date(
            payload.get("date_to") or payload.get("to") or payload.get("end"), upper=True
        )
        days = _non_negative_int(payload.get("days"), default=0, maximum=MAX_ACTIVITY_FILTER_DAYS)
        if days > 0:
            cutoff = utc_now() - timedelta(days=days)
            date_from = max(date_from, cutoff) if date_from else cutoff
        return date_from, date_to

    def _filtered_current_rows(
        self, payload: dict[str, Any], *, cached: bool = False
    ) -> tuple[_ActivityRows, bool]:
        filters = [("username", _normalized_username(payload.get("username")))]
        filters.extend(
            (field, _normalized_slug(payload.get(field), default="", limit=80))
            for field in ("module", "action", "source")
        )
        date_from, date_to = self._activity_bounds(payload)
        query = str(payload.get("query") or payload.get("search") or "").strip().lower()

        visible = self._read_current_rows(cached=cached)
        candidates = visible.rows
        for field, value in filters:
            if value:
                candidates = [row for row in candidates if str(row.get(field) or "") == value]

        rows = []
        for row in candidates:
            timestamp = parse_datetime(row.get("timestamp"))
            if timestamp is None or (date_from and timestamp < date_from):
                continue
            if (date_to and timestamp > date_to) or (
                query and query not in self._row_search_text(row)
            ):
                continue
            rows.append(row)
        # A monthly counter does not retain exact event times or searchable text.
        include_aggregates = not (date_from or date_to or query)
        return _ActivityRows(rows, visible.tail_limited), include_aggregates

    def _find_activity(
        self, *, activity_id: str = "", details_ref: str = ""
    ) -> dict[str, Any] | None:
        for row in self._read_current_rows().rows:
            if activity_id and row.get("id") == activity_id:
                return row
            if details_ref and row.get("details_ref") == details_ref:
                return row
        return None

    def _load_details(self, ref: str, *, activity_id: str | None = None) -> dict[str, Any] | None:
        file_part, sep, ref_activity_id = str(ref or "").partition("#")
        if not file_part:
            return None
        expected_activity_id = activity_id or (ref_activity_id if sep else "")
        path = self._details_dir / Path(file_part.replace("\\", "/")).name
        if not path.exists():
            return None
        for record in self._read_jsonl(path).rows:
            if expected_activity_id and record.get("activity_id") != expected_activity_id:
                continue
            details = record.get("details")
            return details if isinstance(details, dict) else None
        return None

    def _append_jsonl(self, path: Path, record: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        line = _json_dumps(record, separators=(",", ":")) + "\n"
        payload = line.encode("utf-8")
        if len(payload.rstrip(b"\r\n")) > OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES:
            raise ValueError("operator activity JSONL record exceeds line size limit")
        with path.open("ab") as handle:
            handle.write(payload)

    def _read_jsonl(self, path: Path, *, cached: bool = False) -> _ActivityRows:
        rows: list[dict[str, Any]] = []
        tail_limited = False
        try:
            with path.open("rb") as handle:
                info = os.fstat(handle.fileno())
                size = info.st_size
                raw = None
                if cached and os.name != "nt":
                    if (
                        stat.S_ISREG(info.st_mode)
                        and size <= OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES
                    ):
                        # Two same-size writes can share all filesystem timestamps.
                        # Compare the bounded input and decode only changed files.
                        raw = handle.read(size)
                    with self._listing_cache_lock:
                        entry = self._listing_cache.get(path)
                        if raw is not None and entry is not None and entry[0] == raw:
                            self._listing_cache.move_to_end(path)
                            return _ActivityRows(entry[1])
                        self._listing_cache.pop(path, None)
                if size > OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES:
                    tail_limited = True
                    # Drop only a partial record. A newline before the boundary
                    # means the first record within the limit is complete.
                    handle.seek(size - OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES - 1)
                    if handle.read(1) != b"\n":
                        self._discard_jsonl_line_tail(handle)
                    if self._logger is not None:
                        self._logger.debug(
                            "operator_activity_jsonl_tail_used path=%s size=%s limit=%s",
                            path,
                            size,
                            OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES,
                        )
                source = handle if raw is None else io.BytesIO(raw)
                for raw_line in self._iter_jsonl_lines(source):
                    payload = self._decode_jsonl_record(path, raw_line)
                    if payload is not None:
                        rows.append(payload)
                if (
                    raw is not None
                    and len(raw) == size
                    and _file_version(info) == _file_version(os.fstat(handle.fileno()))
                ):
                    self._remember_listing_rows(path, raw, rows)
        except OSError as exc:
            if self._logger is not None:
                self._logger.warning("operator_activity_read_failed path=%s error=%s", path, exc)
        return _ActivityRows(rows, tail_limited)

    def _remember_listing_rows(self, path: Path, raw: bytes, rows: list[dict[str, Any]]):
        # Current compact records have scalar fields only. Imported nested data
        # keeps the ordinary parser path without sharing mutable payloads.
        if len(rows) > _ACTIVITY_LIST_CACHE_MAX_ROWS or any(
            isinstance(value, (dict, list)) for row in rows for value in row.values()
        ):
            return
        with self._listing_cache_lock:
            self._listing_cache[path] = (raw, rows)
            self._listing_cache.move_to_end(path)
            while (
                len(self._listing_cache) > _ACTIVITY_LIST_CACHE_MAX_FILES
                or sum(len(content) for content, _ in self._listing_cache.values())
                > _ACTIVITY_LIST_CACHE_MAX_BYTES
                or sum(len(items) for _, items in self._listing_cache.values())
                > _ACTIVITY_LIST_CACHE_MAX_ROWS
            ):
                self._listing_cache.popitem(last=False)

    def _decode_jsonl_record(self, path: Path, raw_line: bytes) -> dict[str, Any] | None:
        try:
            line = raw_line.decode("utf-8").strip()
        except UnicodeDecodeError:
            if self._logger is not None:
                self._logger.warning("operator_activity_bad_utf8 path=%s", path)
            return None
        if not line:
            return None
        try:
            payload = json.loads(line, parse_constant=_reject_json_constant)
        except (ValueError, RecursionError):
            if self._logger is not None:
                self._logger.warning("operator_activity_bad_json path=%s", path)
            return None
        return payload if isinstance(payload, dict) else None

    def _iter_jsonl_lines(self, handle: BinaryIO) -> Iterator[bytes]:
        while True:
            raw_line = handle.readline(OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES + 1)
            if not raw_line:
                break
            if len(raw_line.rstrip(b"\r\n")) > OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES:
                if not raw_line.endswith(b"\n"):
                    self._discard_jsonl_line_tail(handle)
                if self._logger is not None:
                    self._logger.warning("operator_activity_jsonl_line_too_large")
                continue
            yield raw_line

    def _discard_jsonl_line_tail(self, handle: BinaryIO) -> None:
        while True:
            chunk = handle.read(OPERATOR_ACTIVITY_JSONL_DISCARD_CHUNK_BYTES)
            if not chunk:
                return
            newline_index = chunk.find(b"\n")
            if newline_index < 0:
                continue
            unread = len(chunk) - newline_index - 1
            if unread:
                handle.seek(-unread, 1)
            return

    def _current_file(self, timestamp: str) -> Path:
        return self._current_dir / f"{_month_from_timestamp(timestamp)}.jsonl"

    def _details_file(self, timestamp: str) -> Path:
        return self._details_dir / f"{_month_from_timestamp(timestamp)}.jsonl"

    def _module_label(self, module: str) -> str:
        return MODULE_LABELS.get(module, module or "-")

    def _row_search_text(self, row: dict[str, Any]) -> str:
        fields = (
            "timestamp",
            "username",
            "module",
            "action",
            "action_label",
            "object_type",
            "object_id",
            "object_label",
            "summary",
            "amount",
            "source",
        )
        return " ".join(str(row.get(field) or "") for field in fields).lower()

    def _fail(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        raise ServiceError(code, message, status_code=status_code, details=details)


def _normalized_timestamp(value: Any) -> str:
    parsed = parse_datetime(value)
    if parsed is not None:
        return parsed.isoformat()
    return utc_now_iso()


def _normalized_username(value: Any) -> str:
    return normalize_actor_name(value, default="").upper()


def _normalized_slug(value: Any, *, default: str, limit: int) -> str:
    raw = normalize_text(value, default=default, limit=limit).strip().lower()
    return raw.replace(" ", "_")


def _month_from_timestamp(timestamp: str) -> str:
    raw = str(timestamp or "").strip()
    if len(raw) >= 7 and raw[4:5] == "-" and raw[7:8] in {"", "-", "T"}:
        return raw[:7]
    return "unknown"


def _non_negative_int(value: Any, *, default: int, maximum: int | None = None) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, float) and (not math.isfinite(value) or not value.is_integer()):
        return default
    try:
        numeric = float(value)
    except (OverflowError, TypeError, ValueError):
        return default
    if not math.isfinite(numeric) or not numeric.is_integer():
        return default
    if numeric <= 0:
        return 0
    if maximum is not None and numeric > maximum:
        return maximum
    return int(numeric)


def _increment(target: dict[str, int], key: str) -> None:
    normalized = key or "-"
    target[normalized] = target.get(normalized, 0) + 1


def _increment_by(target: dict[str, int], key: str, count: int) -> None:
    normalized = key or "-"
    target[normalized] = target.get(normalized, 0) + max(0, count)


def _clean_count_mapping(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    counts: dict[str, int] = {}
    for raw_key, raw_count in value.items():
        count = _non_negative_int(raw_count, default=-1, maximum=MAX_ACTIVITY_AGGREGATE_COUNT)
        if count < 0:
            continue
        counts[str(raw_key)] = count
    return counts
