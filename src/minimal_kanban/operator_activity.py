from __future__ import annotations

import json
import math
import os
import shutil
import stat
import time
import uuid
from collections import OrderedDict
from collections.abc import Iterator
from datetime import timedelta
from logging import Logger
from pathlib import Path
from threading import Lock
from typing import Any, BinaryIO

from .config import get_operator_activity_dir
from .models import normalize_actor_name, normalize_text, parse_datetime, utc_now, utc_now_iso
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


class OperatorActivityService:
    def __init__(self, *, activity_dir: Path | None = None, logger: Logger | None = None) -> None:
        self._activity_dir = activity_dir or get_operator_activity_dir()
        self._current_dir = self._activity_dir / "current"
        self._details_dir = self._activity_dir / "details"
        self._aggregates_dir = self._activity_dir / "aggregates"
        self._logger = logger
        self._lock = ProcessFileLock(self._activity_dir / ".operator-activity.lock")
        self._listing_cache_lock = Lock()
        self._listing_cache: OrderedDict[Path, tuple[_FileVersion, list[dict[str, Any]]]] = (
            OrderedDict()
        )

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
        rows = self._filtered_current_rows(payload, cached=True)
        rows.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
        page = [dict(row) for row in rows[offset : offset + limit]]
        return {
            "activities": page,
            "meta": {
                "total": len(rows),
                "offset": offset,
                "limit": limit,
                "has_more": offset + limit < len(rows),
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
        rows = self._filtered_current_rows(payload)
        by_user: dict[str, int] = self._aggregate_counts("by_user", payload)
        by_module: dict[str, int] = self._aggregate_counts("by_module", payload)
        by_action: dict[str, int] = self._aggregate_counts("by_action", payload)
        by_source: dict[str, int] = self._aggregate_counts("by_source", payload)
        for row in rows:
            _increment(by_user, str(row.get("username") or ""))
            _increment(by_module, str(row.get("module") or ""))
            _increment(by_action, str(row.get("action") or ""))
            _increment(by_source, str(row.get("source") or ""))
        return {
            "by_user": by_user,
            "by_module": by_module,
            "by_action": by_action,
            "by_source": by_source,
            "meta": {"source": "current_and_aggregates", "total": sum(by_user.values())},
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

        def build_result(*, rows: list[dict[str, Any]], write: bool) -> dict:
            cutoff = utc_now() - timedelta(days=retention_days)
            old_rows: list[dict[str, Any]] = []
            recent_rows: list[dict[str, Any]] = []
            for row in rows:
                timestamp = parse_datetime(row.get("timestamp"))
                if timestamp is not None and timestamp < cutoff:
                    old_rows.append(row)
                else:
                    recent_rows.append(row)
            backup_dir = ""
            if write:
                backup_dir = self._backup_activity_dir()
                self._write_aggregates(old_rows)
                self._rewrite_current_rows(recent_rows)
                self._rewrite_details(recent_rows)
            return {
                "dry_run": not write,
                "retention_days": retention_days,
                "current_rows_total": len(rows),
                "eligible_rows": len(old_rows),
                "removed_rows": len(old_rows) if write else 0,
                "remaining_rows": len(recent_rows) if write else len(rows),
                "backup_dir": backup_dir,
            }

        if dry_run:
            return build_result(rows=self._read_current_rows(), write=False)
        with self._lock.acquire():
            return build_result(rows=self._read_current_rows(), write=True)

    def export_activity(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        rows = self.list_activity({**payload, "limit": MAX_ACTIVITY_PAGE_SIZE})["activities"]
        username = _normalized_username(payload.get("username"))
        lines = [
            "ЖУРНАЛ ДЕЙСТВИЙ ОПЕРАТОРОВ",
            f"Пользователь: {username or 'ВСЕ'}",
            f"Строк: {len(rows)}",
            "",
        ]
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
        return {"file_name": f"{file_name}.txt", "text": "\n".join(lines) + "\n"}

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

    def _read_current_rows(self, *, cached: bool = False) -> list[dict[str, Any]]:
        paths = sorted(self._current_dir.glob("*.jsonl"))
        if cached:
            with self._listing_cache_lock:
                for path in self._listing_cache.keys() - set(paths):
                    del self._listing_cache[path]
        return [row for path in paths for row in self._read_jsonl(path, cached=cached)]

    def _aggregate_counts(self, key: str, payload: dict[str, Any] | None = None) -> dict[str, int]:
        counts: dict[str, int] = {}
        if not self._aggregates_dir.exists():
            return counts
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
                continue
            for count_key, count in self._aggregate_counts_from_payload(
                aggregate, key, payload or {}
            ).items():
                counts[count_key] = counts.get(count_key, 0) + count
        return counts

    def _aggregate_counts_from_payload(
        self, aggregate: dict[str, Any], key: str, payload: dict[str, Any]
    ) -> dict[str, int]:
        buckets = _clean_count_mapping(aggregate.get("buckets"))
        if buckets:
            return self._aggregate_bucket_counts(buckets, key, payload)
        username = _normalized_username(payload.get("username"))
        if username and key == "by_user":
            return {username: _clean_count_mapping(aggregate.get(key)).get(username, 0)}
        if username:
            nested_key = {
                "by_module": "by_user_module",
                "by_action": "by_user_action",
                "by_source": "by_user_source",
            }.get(key)
            nested = aggregate.get(nested_key or "")
            if isinstance(nested, dict):
                return _clean_count_mapping(nested.get(username))
        return _clean_count_mapping(aggregate.get(key))

    def _aggregate_bucket_counts(
        self, buckets: dict[str, int], key: str, payload: dict[str, Any]
    ) -> dict[str, int]:
        dimension_index = {"by_user": 0, "by_module": 1, "by_action": 2, "by_source": 3}.get(key)
        if dimension_index is None:
            return {}
        filters = (
            _normalized_username(payload.get("username")),
            _normalized_slug(payload.get("module"), default="", limit=80),
            _normalized_slug(payload.get("action"), default="", limit=80),
            _normalized_slug(payload.get("source"), default="", limit=80),
        )
        counts: dict[str, int] = {}
        for bucket, count in buckets.items():
            parts = str(bucket).split("|", maxsplit=3)
            if len(parts) != 4:
                continue
            if any(expected and parts[index] != expected for index, expected in enumerate(filters)):
                continue
            _increment_by(counts, parts[dimension_index], count)
        return counts

    def _write_aggregates(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        self._aggregates_dir.mkdir(parents=True, exist_ok=True)
        by_month: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            by_month.setdefault(_month_from_timestamp(str(row.get("timestamp") or "")), []).append(
                row
            )
        for month, month_rows in by_month.items():
            path = self._aggregates_dir / f"{month}.json"
            aggregate = self._read_aggregate_file(path, month)
            for row in month_rows:
                self._add_row_to_aggregate(aggregate, row)
            self._write_text_atomic(path, self._aggregate_payload_text(aggregate))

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
        if not path.exists():
            return self._normalized_aggregate_payload({}, month)
        try:
            raw = json.loads(
                self._read_aggregate_text(path),
                parse_constant=_reject_json_constant,
            )
        except (OSError, ValueError, RecursionError) as exc:
            if self._logger is not None:
                self._logger.warning(
                    "operator_activity_aggregate_read_failed path=%s error=%s", path, exc
                )
            raw = {}
        return self._normalized_aggregate_payload(raw if isinstance(raw, dict) else {}, month)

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

    def _rewrite_current_rows(self, rows: list[dict[str, Any]]) -> None:
        self._current_dir.mkdir(parents=True, exist_ok=True)
        for path in self._current_dir.glob("*.jsonl"):
            path.unlink(missing_ok=True)
        for row in sorted(rows, key=lambda item: str(item.get("timestamp") or "")):
            self._append_jsonl(self._current_file(str(row.get("timestamp") or "")), row)

    def _rewrite_details(self, current_rows: list[dict[str, Any]]) -> None:
        if not self._details_dir.exists():
            return
        current_ids = {str(row.get("id") or "") for row in current_rows}
        retained_records: list[dict[str, Any]] = []
        for path in sorted(self._details_dir.glob("*.jsonl")):
            for record in self._read_jsonl(path):
                if str(record.get("activity_id") or "") in current_ids:
                    retained_records.append(record)
            path.unlink(missing_ok=True)
        for record in sorted(retained_records, key=lambda item: str(item.get("timestamp") or "")):
            self._append_jsonl(self._details_file(str(record.get("timestamp") or "")), record)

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

    def _filtered_current_rows(self, payload: dict[str, Any], *, cached: bool = False):
        filters = [("username", _normalized_username(payload.get("username")))]
        filters.extend(
            (field, _normalized_slug(payload.get(field), default="", limit=80))
            for field in ("module", "action", "source")
        )
        date_from = parse_datetime(
            payload.get("date_from") or payload.get("from") or payload.get("start")
        )
        date_to = parse_datetime(payload.get("date_to") or payload.get("to") or payload.get("end"))
        days = _non_negative_int(payload.get("days"), default=0, maximum=MAX_ACTIVITY_FILTER_DAYS)
        if days > 0:
            cutoff = utc_now() - timedelta(days=days)
            date_from = max(date_from, cutoff) if date_from else cutoff
        query = str(payload.get("query") or payload.get("search") or "").strip().lower()

        candidates = self._read_current_rows(cached=cached)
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
        return rows

    def _find_activity(
        self, *, activity_id: str = "", details_ref: str = ""
    ) -> dict[str, Any] | None:
        for row in self._read_current_rows():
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
        for record in self._read_jsonl(path):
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

    def _read_jsonl(self, path: Path, *, cached: bool = False) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        try:
            with path.open("rb") as handle:
                info = os.fstat(handle.fileno())
                size = info.st_size
                version = None
                if cached and os.name != "nt":
                    if (
                        stat.S_ISREG(info.st_mode)
                        and size <= OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES
                    ):
                        version = _file_version(info)
                    with self._listing_cache_lock:
                        entry = self._listing_cache.get(path)
                        if version is not None and entry is not None and entry[0] == version:
                            self._listing_cache.move_to_end(path)
                            return entry[1]
                        self._listing_cache.pop(path, None)
                if size > OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES:
                    handle.seek(size - OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES)
                    discarded = handle.readline(OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES + 1)
                    if discarded and not discarded.endswith(b"\n"):
                        self._discard_jsonl_line_tail(handle)
                        if self._logger is not None:
                            self._logger.warning(
                                "operator_activity_jsonl_tail_used path=%s size=%s limit=%s",
                                path,
                                size,
                                OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES,
                            )
                for raw_line in self._iter_jsonl_lines(handle):
                    payload = self._decode_jsonl_record(path, raw_line)
                    if payload is not None:
                        rows.append(payload)
                if version is not None and version == _file_version(os.fstat(handle.fileno())):
                    self._remember_listing_rows(path, version, rows)
        except OSError as exc:
            if self._logger is not None:
                self._logger.warning("operator_activity_read_failed path=%s error=%s", path, exc)
        return rows

    def _remember_listing_rows(self, path: Path, version: _FileVersion, rows: list[dict[str, Any]]):
        # Current compact records have scalar fields only. Imported nested data
        # keeps the ordinary parser path without sharing mutable payloads.
        if len(rows) > _ACTIVITY_LIST_CACHE_MAX_ROWS or any(
            isinstance(value, (dict, list)) for row in rows for value in row.values()
        ):
            return
        with self._listing_cache_lock:
            self._listing_cache[path] = (version, rows)
            self._listing_cache.move_to_end(path)
            while (
                len(self._listing_cache) > _ACTIVITY_LIST_CACHE_MAX_FILES
                or sum(file_version[-1] for file_version, _ in self._listing_cache.values())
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
