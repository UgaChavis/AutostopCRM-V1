from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile
import time
from contextlib import closing, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.deployment_role_workspace import (  # noqa: E402
    MAX_ARCHIVE_BYTES as ROLE_WORKSPACE_MAX_ARCHIVE_BYTES,
)
from minimal_kanban.deployment_role_workspace import (  # noqa: E402
    RoleWorkspaceError,
    snapshot_workspace,
    verify_workspace_snapshot,
)
from minimal_kanban.storage.cashbox_receipts import (  # noqa: E402
    CASHBOX_RECEIPT_FILE_RE,
    CASHBOX_RECEIPT_MAX_BYTES,
    CASHBOX_RECEIPT_TRANSIENT_RE,
    CashboxReceiptStoreError,
    cashbox_receipt_directory,
    load_cashbox_receipt_file,
    validate_cashbox_receipt_row,
)
from minimal_kanban.storage.file_lock import ProcessFileLock  # noqa: E402

BACKUP_SCHEMA = "autostop-agent-release-backup.v6"
V5_BACKUP_SCHEMA = "autostop-agent-release-backup.v5"
V4_BACKUP_SCHEMA = "autostop-agent-release-backup.v4"
V3_BACKUP_SCHEMA = "autostop-agent-release-backup.v3"
PREVIOUS_BACKUP_SCHEMA = "autostop-agent-release-backup.v2"
LEGACY_BACKUP_SCHEMA = "autostop-agent-release-backup.v1"
SUPPORTED_BACKUP_SCHEMAS = frozenset(
    {
        BACKUP_SCHEMA,
        V5_BACKUP_SCHEMA,
        V4_BACKUP_SCHEMA,
        V3_BACKUP_SCHEMA,
        PREVIOUS_BACKUP_SCHEMA,
        LEGACY_BACKUP_SCHEMA,
    }
)
MANIFEST_NAME = "manifest.json"
STATE_BACKUP_NAME = "state.json"
CASHBOX_RECEIPTS_BACKUP_NAME = "cashbox-receipts.json"
CHANGE_FEED_BACKUP_NAME = "change_feed.sqlite3"
AUDIT_BACKUP_NAME = "audit-archive.tar.gz"
MANAGER_BACKUP_NAME = "autostop_manager.sqlite3"
COMPLETION_ACT_FORMS_BACKUP_NAME = "completion_act_forms.json"
MANAGER_STRUCTURE_BACKUP_NAME = "manager_structure.json"
ROLE_WORKSPACE_BACKUP_NAME = "manager-m2-workspace.tar.gz"
MANAGER_STRUCTURE_MAX_BYTES = 64 * 1024 * 1024
MANAGER_STRUCTURE_SCHEMA = "autostopcrm.manager-structure.v1"
COMPLETION_ACT_FORMS_DIR_NAME = "completion_act_forms"
COMPLETION_ACT_FORMS_MAX_BYTES = 64 * 1024 * 1024
COMPLETION_ACT_FORM_RECORD_MAX_BYTES = 1 * 1024 * 1024
COMPLETION_ACT_FORMS_MAX_RECORDS = 8192
COMPLETION_ACT_RECORD_FILE_RE = re.compile(r"\A[0-9a-f]{64}\.json\Z")
COMPLETION_ACT_TEMP_FILE_RE = re.compile(r"\A\.[0-9a-f]{64}\.[0-9a-f]{32}\.tmp\Z")
CASHBOX_RECEIPTS_MAX_BYTES = 64 * 1024 * 1024
COPY_CHUNK_BYTES = 1024 * 1024
SQLITE_COPY_TIMEOUT_SECONDS = 60.0
MAX_RESTORE_ID = (1 << 32) - 2
ARTIFACT_FILE_NAMES = {
    "state": STATE_BACKUP_NAME,
    "cashbox_receipts": CASHBOX_RECEIPTS_BACKUP_NAME,
    "change_feed_sqlite": CHANGE_FEED_BACKUP_NAME,
    "audit_archive": AUDIT_BACKUP_NAME,
    "manager_sqlite": MANAGER_BACKUP_NAME,
    "completion_act_forms": COMPLETION_ACT_FORMS_BACKUP_NAME,
    "manager_structure": MANAGER_STRUCTURE_BACKUP_NAME,
    "manager_role_workspace": ROLE_WORKSPACE_BACKUP_NAME,
}
LEGACY_ARTIFACT_KEYS = frozenset({"state", "audit_archive", "manager_sqlite"})
PREVIOUS_ARTIFACT_KEYS = frozenset(
    {"state", "change_feed_sqlite", "audit_archive", "manager_sqlite"}
)
CURRENT_ARTIFACT_KEYS = frozenset(ARTIFACT_FILE_NAMES)
V5_ARTIFACT_KEYS = CURRENT_ARTIFACT_KEYS - {"cashbox_receipts"}
V4_ARTIFACT_KEYS = V5_ARTIFACT_KEYS - {"manager_role_workspace"}
V3_ARTIFACT_KEYS = V4_ARTIFACT_KEYS - {"manager_structure"}
REQUIRED_ARTIFACT_KEYS = frozenset({"state", "manager_sqlite"})
METADATA_ARTIFACT_KEYS = frozenset(
    {
        "state",
        "cashbox_receipts",
        "change_feed_sqlite",
        "manager_sqlite",
        "completion_act_forms",
        "manager_structure",
    }
)
BASE_ARTIFACT_FIELDS = frozenset({"name", "size_bytes", "sha256"})
MANIFEST_FIELDS = frozenset(
    {"schema", "backup_id", "created_at", "complete", "sources", "artifacts"}
)


class BackupError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(COPY_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _artifact(path: Path, *, restore_metadata: dict[str, int] | None = None) -> dict[str, object]:
    artifact: dict[str, object] = {
        "name": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": _sha256(path),
    }
    if restore_metadata is not None:
        artifact["restore_metadata"] = dict(restore_metadata)
    return artifact


def _file_restore_metadata(path: Path) -> dict[str, int]:
    source_stat = path.stat()
    return {
        "mode": stat.S_IMODE(source_stat.st_mode),
        "uid": int(source_stat.st_uid),
        "gid": int(source_stat.st_gid),
    }


def _validated_restore_metadata(value: object, *, label: str) -> dict[str, int]:
    if not isinstance(value, dict):
        raise BackupError(f"Invalid restore metadata: {label}")
    validated: dict[str, int] = {}
    for key, maximum in (("mode", 0o7777), ("uid", MAX_RESTORE_ID), ("gid", MAX_RESTORE_ID)):
        raw = value.get(key)
        if type(raw) is not int or raw < 0 or raw > maximum:
            raise BackupError(f"Invalid restore metadata {key}: {label}")
        validated[key] = raw
    if set(value) != set(validated):
        raise BackupError(f"Invalid restore metadata fields: {label}")
    return validated


def _restore_metadata_matches(path: Path, value: object) -> bool:
    if value is None:
        return True
    expected = _validated_restore_metadata(value, label=path.name)
    try:
        return _file_restore_metadata(path) == expected
    except OSError:
        return False


def _fsync_file(path: Path) -> None:
    # Python 3.13 on Windows rejects fsync() for a read-only descriptor even
    # though the file itself exists and is readable. A writable descriptor is
    # portable and does not modify the already-written backup payload.
    with path.open("rb+") as handle:
        os.fsync(handle.fileno())


def _apply_restore_metadata(path: Path, metadata: dict[str, int]) -> None:
    chown = getattr(os, "chown", None)
    if chown is not None:
        chown(path, metadata["uid"], metadata["gid"])
    elif os.name == "posix":  # pragma: no cover - POSIX always exposes os.chown
        raise BackupError("POSIX restore cannot apply ownership")
    os.chmod(path, metadata["mode"])


def _write_json_atomic(
    path: Path,
    payload: dict[str, Any],
    *,
    restore_metadata: dict[str, int] | None = None,
    compact: bool = False,
) -> None:
    temp_path = path.with_name(f".{path.stem}.{uuid4().hex}.tmp")
    descriptor = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(
                payload,
                handle,
                ensure_ascii=False,
                sort_keys=True,
                allow_nan=False,
                indent=None if compact else 2,
                separators=(",", ":") if compact else None,
            )
            if not compact:
                handle.write("\n")
        if restore_metadata is not None:
            _apply_restore_metadata(temp_path, restore_metadata)
        _fsync_file(temp_path)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def _copy_state(state_file: Path, destination: Path) -> None:
    """Copy the state bytes while the caller holds the state-file lock."""
    if not state_file.is_file():
        raise BackupError(f"CRM state file does not exist: {state_file}")
    shutil.copyfile(state_file, destination)
    with destination.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise BackupError("CRM state backup is not a JSON object")
    _fsync_file(destination)


def _manager_structure_bytes(source: Path) -> bytes:
    try:
        encoded = _read_regular_file_bounded(
            source, max_bytes=MANAGER_STRUCTURE_MAX_BYTES, label="Manager structure"
        )
        payload = json.loads(encoded.decode("utf-8"), parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise BackupError("Manager structure is not valid JSON") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != MANAGER_STRUCTURE_SCHEMA
        or type(payload.get("version")) is not int
        or payload["version"] < 0
        or not isinstance(payload.get("canvas"), dict)
        or not isinstance(payload.get("elements"), list)
        or not isinstance(payload.get("relations"), list)
        or not isinstance(payload.get("receipts"), dict)
    ):
        raise BackupError("Manager structure has an invalid schema")
    return encoded


def _copy_manager_structure(source: Path, destination: Path) -> dict[str, int] | None:
    lock = ProcessFileLock(source.with_suffix(".lock"), timeout_seconds=30.0)
    with lock.acquire():
        if not source.exists() and not source.is_symlink():
            return None
        encoded = _manager_structure_bytes(source)
        metadata = _file_restore_metadata(source)
        destination.write_bytes(encoded)
        _fsync_file(destination)
        return metadata


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant: {value}")


def _validate_completion_act_forms_payload(payload: object) -> None:
    if not isinstance(payload, dict):
        raise BackupError("Completion act drafts backup is not a JSON object")
    string_fields = {
        "cycle_key",
        "source_fingerprint",
        "updated_at",
        "filled_by",
        "source",
        "idempotency_key",
        "request_fingerprint",
        "operation",
    }
    for cycle_key, record in payload.items():
        if not isinstance(cycle_key, str) or not cycle_key:
            raise BackupError("Completion act draft key is not a non-empty string")
        if not isinstance(record, dict):
            raise BackupError(f"Completion act draft record is not a JSON object: {cycle_key}")
        if "cycle_key" in record and record["cycle_key"] != cycle_key:
            raise BackupError(f"Completion act draft embedded key does not match: {cycle_key}")
        if "overrides" in record and not isinstance(record["overrides"], dict):
            raise BackupError(f"Completion act draft overrides are not a JSON object: {cycle_key}")
        if "version" in record and (type(record["version"]) is not int or record["version"] < 0):
            raise BackupError(f"Completion act draft version is invalid: {cycle_key}")
        if "deleted" in record and type(record["deleted"]) is not bool:
            raise BackupError(f"Completion act draft deleted flag is invalid: {cycle_key}")
        for field in string_fields:
            if field in record and not isinstance(record[field], str):
                raise BackupError(f"Completion act draft {field} is not a string: {cycle_key}")


def _read_regular_file_bounded(source: Path, *, max_bytes: int, label: str) -> bytes:
    try:
        source_stat = source.lstat()
        if not stat.S_ISREG(source_stat.st_mode) or stat.S_ISLNK(source_stat.st_mode):
            raise OSError(f"{label} is not a regular file")
        if source_stat.st_size > max_bytes:
            raise BackupError(f"{label} exceeds the bounded backup size")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(source, flags)
        try:
            opened_stat = os.fstat(descriptor)
            if (
                not stat.S_ISREG(opened_stat.st_mode)
                or opened_stat.st_dev != source_stat.st_dev
                or opened_stat.st_ino != source_stat.st_ino
                or opened_stat.st_size > max_bytes
            ):
                raise OSError(f"{label} changed while opening")
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                encoded = handle.read(max_bytes + 1)
        finally:
            os.close(descriptor)
    except BackupError:
        raise
    except OSError as exc:
        raise BackupError(f"{label} is not a regular readable file: {source}") from exc
    if len(encoded) > max_bytes:
        raise BackupError(f"{label} exceeds the bounded backup size")
    return encoded


def _cashbox_receipt_paths(state_file: Path) -> dict[str, Path]:
    directory = cashbox_receipt_directory(state_file)
    try:
        directory_stat = directory.lstat()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise BackupError("Cashbox receipt store is not a regular readable directory") from exc
    if not stat.S_ISDIR(directory_stat.st_mode) or (
        getattr(directory_stat, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise BackupError("Cashbox receipt store is not a regular directory")
    result = {}
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if CASHBOX_RECEIPT_TRANSIENT_RE.fullmatch(entry.name):
                    continue
                if not CASHBOX_RECEIPT_FILE_RE.fullmatch(entry.name) or not entry.is_file(
                    follow_symlinks=False
                ):
                    raise BackupError("Cashbox receipt store has an unexpected entry")
                result[entry.name] = directory / entry.name
    except OSError as exc:
        raise BackupError("Cashbox receipt store is not a regular readable directory") from exc
    return result


def _cashbox_receipt_directory_metadata(directory: Path) -> dict[str, int]:
    metadata = _file_restore_metadata(directory)
    if os.name == "nt":
        metadata["mode"] = 0o700
    return metadata


def _read_cashbox_receipt_store(
    state_file: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, int] | None, bool]:
    paths = _cashbox_receipt_paths(state_file)
    if not paths:
        return {}, None, True
    metadata = _cashbox_receipt_directory_metadata(cashbox_receipt_directory(state_file))
    row_metadata = {**metadata, "mode": 0o600}
    rows = {}
    valid_permissions = True
    total_bytes = 0
    for name, path in paths.items():
        if os.name == "posix" and not _restore_metadata_matches(path, row_metadata):
            valid_permissions = False
            continue
        # Include space for the filename and JSON separators in the size guard.
        total_bytes += path.stat().st_size + len(name) + 16
        if total_bytes > CASHBOX_RECEIPTS_MAX_BYTES:
            raise BackupError("Cashbox receipt backup exceeds the bounded size")
        try:
            rows[name] = load_cashbox_receipt_file(path)
        except CashboxReceiptStoreError as exc:
            raise BackupError("Cashbox receipt store contains an invalid row") from exc
    return rows, metadata, valid_permissions


def _unique_json_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON fields")
        fields[key] = value
    return fields


def _load_cashbox_receipt_backup(
    backup_dir: Path, metadata: dict[str, Any] | None
) -> tuple[dict[str, dict[str, Any]], dict[str, int] | None]:
    if metadata is None:
        return {}, None
    source = backup_dir / CASHBOX_RECEIPTS_BACKUP_NAME
    encoded = _read_regular_file_bounded(
        source,
        max_bytes=CASHBOX_RECEIPTS_MAX_BYTES,
        label="Cashbox receipt backup",
    )
    if os.name != "nt" and stat.S_IMODE(source.lstat().st_mode) & 0o077:
        raise BackupError("Cashbox receipt backup permissions are not private")
    if (
        len(encoded) != metadata["size_bytes"]
        or hashlib.sha256(encoded).hexdigest() != metadata["sha256"]
    ):
        raise BackupError("Cashbox receipt backup changed during verification")
    try:
        rows = json.loads(
            encoded.decode("utf-8"),
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_fields,
        )
        if not isinstance(rows, dict) or not rows:
            raise ValueError("Expected stored cashbox rows")
        for name, row in rows.items():
            validate_cashbox_receipt_row(row, name)
            if (
                len(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
                > CASHBOX_RECEIPT_MAX_BYTES
            ):
                raise ValueError("Cashbox receipt row is too large")
    except (ValueError, RecursionError) as exc:
        raise BackupError("Cashbox receipt backup is not a valid row map") from exc
    return rows, _validated_restore_metadata(metadata["restore_metadata"], label="cashbox_receipts")


def _restore_cashbox_receipt_store(
    state_file: Path, rows: dict[str, dict[str, Any]], metadata: dict[str, int] | None
) -> bool:
    """Replace only committed rows while the caller holds state.lock."""
    paths = _cashbox_receipt_paths(state_file)
    changed = False
    if metadata is not None:
        directory = cashbox_receipt_directory(state_file)
        directory.mkdir(mode=0o700, exist_ok=True)
        if _cashbox_receipt_directory_metadata(directory) != metadata:
            _apply_restore_metadata(directory, metadata)
            changed = True
        row_metadata = {**metadata, "mode": 0o600}
        for name, row in rows.items():
            path = directory / name
            existing = None
            if name in paths:
                try:
                    existing = load_cashbox_receipt_file(path)
                except CashboxReceiptStoreError:
                    # The verified checkpoint can replace an unreadable candidate row.
                    pass
            if existing != row or (
                os.name != "nt" and not _restore_metadata_matches(path, row_metadata)
            ):
                _write_json_atomic(path, row, restore_metadata=row_metadata, compact=True)
                changed = True
    for name, path in paths.items():
        if name not in rows:
            path.unlink()
            changed = True
    directory = cashbox_receipt_directory(state_file)
    if os.name == "posix" and directory.exists():
        # A previous attempt may have replaced or removed the final row before
        # its directory sync failed. A matching readback still needs this barrier.
        for parent in (directory, directory.parent):
            descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    return changed


def _copy_json_object(source: Path, destination: Path, *, label: str) -> bool:
    if source.parent.is_symlink():
        raise BackupError(f"{label} parent is not a regular directory: {source.parent}")
    if source.is_symlink():
        raise BackupError(f"{label} is not a regular file: {source}")
    if not source.exists():
        return False
    try:
        encoded = _read_regular_file_bounded(
            source,
            max_bytes=COMPLETION_ACT_FORMS_MAX_BYTES,
            label=label,
        )
        payload = json.loads(
            encoded.decode("utf-8"),
            parse_constant=_reject_json_constant,
        )
    except BackupError:
        raise
    except (UnicodeDecodeError, ValueError) as exc:
        raise BackupError(f"{label} is not valid JSON: {source}") from exc
    _validate_completion_act_forms_payload(payload)
    destination.write_bytes(encoded)
    _fsync_file(destination)
    return True


def _completion_act_shard_inventory(directory: Path) -> tuple[list[Path], int]:
    if directory.is_symlink() or not directory.is_dir():
        raise BackupError(
            f"Completion act draft shard store is not a regular directory: {directory}"
        )
    directory_stat = directory.stat()
    if os.name != "nt" and stat.S_IMODE(directory_stat.st_mode) != 0o700:
        raise BackupError("Completion act draft shard store permissions are not private")
    records: list[Path] = []
    total_bytes = 0
    try:
        with os.scandir(directory) as iterator:
            for index, entry in enumerate(iterator, start=1):
                if index > COMPLETION_ACT_FORMS_MAX_RECORDS:
                    raise BackupError("Completion act draft shard store has too many entries")
                if entry.is_symlink():
                    raise BackupError("Completion act draft shard store contains a symlink")
                entry_stat = entry.stat(follow_symlinks=False)
                if not stat.S_ISREG(entry_stat.st_mode):
                    raise BackupError("Completion act draft shard store has a non-regular entry")
                if os.name != "nt" and stat.S_IMODE(entry_stat.st_mode) != 0o600:
                    raise BackupError("Completion act draft shard permissions are not private")
                if not (
                    COMPLETION_ACT_RECORD_FILE_RE.fullmatch(entry.name)
                    or COMPLETION_ACT_TEMP_FILE_RE.fullmatch(entry.name)
                ):
                    raise BackupError("Completion act draft shard store has an unexpected entry")
                if entry_stat.st_size > COMPLETION_ACT_FORM_RECORD_MAX_BYTES:
                    raise BackupError("Completion act draft shard exceeds its bounded size")
                total_bytes += entry_stat.st_size
                if total_bytes > COMPLETION_ACT_FORMS_MAX_BYTES:
                    raise BackupError("Completion act draft shard store exceeds the bounded size")
                if COMPLETION_ACT_RECORD_FILE_RE.fullmatch(entry.name):
                    records.append(directory / entry.name)
    except OSError as exc:
        raise BackupError(f"Completion act draft shard store is not readable: {directory}") from exc
    return sorted(records), total_bytes


def _read_completion_act_shard(path: Path) -> tuple[str, dict[str, Any]]:
    try:
        encoded = _read_regular_file_bounded(
            path,
            max_bytes=COMPLETION_ACT_FORM_RECORD_MAX_BYTES,
            label="Completion act draft shard",
        )
        payload = json.loads(encoded.decode("utf-8"), parse_constant=_reject_json_constant)
    except BackupError:
        raise
    except (UnicodeDecodeError, ValueError) as exc:
        raise BackupError(f"Completion act draft shard is not valid JSON: {path}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("cycle_key"), str):
        raise BackupError(f"Completion act draft shard has no embedded cycle key: {path}")
    cycle_key = payload["cycle_key"]
    expected_name = f"{hashlib.sha256(cycle_key.encode('utf-8')).hexdigest()}.json"
    if path.name != expected_name:
        raise BackupError(f"Completion act draft shard filename does not match its key: {path}")
    _validate_completion_act_forms_payload({cycle_key: payload})
    return cycle_key, payload


def _completion_act_snapshot_metadata(source: Path) -> dict[str, int]:
    source_stat = source.stat()
    return {
        "mode": 0o600,
        "uid": int(source_stat.st_uid),
        "gid": int(source_stat.st_gid),
    }


def _copy_completion_act_forms_snapshot(
    printing_dir: Path,
    destination: Path,
) -> dict[str, int] | None:
    if printing_dir.is_symlink() or (printing_dir.exists() and not printing_dir.is_dir()):
        raise BackupError(f"Completion act draft parent is not a regular directory: {printing_dir}")
    if not printing_dir.exists():
        return None
    legacy = printing_dir / COMPLETION_ACT_FORMS_BACKUP_NAME
    shards = printing_dir / COMPLETION_ACT_FORMS_DIR_NAME
    lock = ProcessFileLock(printing_dir / "completion_act_forms.lock", timeout_seconds=30.0)
    with lock.acquire():
        if shards.exists() or shards.is_symlink():
            if legacy.exists() or legacy.is_symlink():
                raise BackupError("Completion act draft stores are ambiguous during backup")
            records, _ = _completion_act_shard_inventory(shards)
            payload: dict[str, dict[str, Any]] = {}
            for record_path in records:
                cycle_key, record = _read_completion_act_shard(record_path)
                if cycle_key in payload:
                    raise BackupError("Completion act draft shard keys are duplicated")
                payload[cycle_key] = record
            encoded = json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            if len(encoded) > COMPLETION_ACT_FORMS_MAX_BYTES:
                raise BackupError("Completion act drafts backup exceeds the bounded size")
            destination.write_bytes(encoded)
            _fsync_file(destination)
            return _completion_act_snapshot_metadata(shards)
        if legacy.exists() or legacy.is_symlink():
            metadata = (
                _file_restore_metadata(legacy)
                if legacy.is_file() and not legacy.is_symlink()
                else None
            )
            if not _copy_json_object(legacy, destination, label="Completion act drafts"):
                return None
            return metadata
        return None


def _remove_completion_act_shard_store(directory: Path) -> bool:
    if not directory.exists() and not directory.is_symlink():
        return False
    records, _ = _completion_act_shard_inventory(directory)
    record_names = {path.name for path in records}
    with os.scandir(directory) as iterator:
        entries = [directory / entry.name for entry in iterator]
    for entry in entries:
        if entry.name not in record_names and not COMPLETION_ACT_TEMP_FILE_RE.fullmatch(entry.name):
            raise BackupError("Completion act draft shard store changed during restore")
        if entry.is_symlink() or not entry.is_file():
            raise BackupError("Completion act draft shard store changed during restore")
        entry.unlink()
    directory.rmdir()
    return True


def _copy_audit_archive(audit_dir: Path, destination: Path) -> bool:
    if not audit_dir.is_dir():
        return False
    lock = ProcessFileLock(audit_dir / ".audit-archive.lock", timeout_seconds=30.0)
    with lock.acquire():
        with tarfile.open(destination, "w:gz") as archive:
            for source in sorted(audit_dir.rglob("*")):
                if source.name == ".audit-archive.lock" or not source.is_file():
                    continue
                if source.is_symlink():
                    raise BackupError(f"Audit archive contains an unsupported symlink: {source}")
                archive.add(source, arcname=source.relative_to(audit_dir), recursive=False)
    _fsync_file(destination)
    return True


def _sqlite_integrity_check(path: Path) -> None:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
    finally:
        connection.close()
    if not result or str(result[0]).lower() != "ok":
        raise BackupError(f"SQLite integrity check failed for {path.name}")


def _copy_sqlite(source: Path, destination: Path) -> bool:
    if not source.is_file():
        return False
    deadline = time.monotonic() + SQLITE_COPY_TIMEOUT_SECONDS

    def check_deadline(_status: int, _remaining: int, _total: int) -> None:
        if time.monotonic() >= deadline:
            raise BackupError(f"SQLite backup copy timed out for {source.name}")

    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=1.0)) as origin,
        closing(sqlite3.connect(destination)) as snapshot,
    ):
        origin.backup(snapshot, pages=128, progress=check_deadline, sleep=0.05)
        # The copied SQLite header can inherit WAL mode from the source.
        if snapshot.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
            raise BackupError(f"SQLite backup could not be made standalone for {source.name}")
    _sqlite_integrity_check(destination)
    _fsync_file(destination)
    return True


def create_backup(
    *,
    output_root: Path,
    crm_data_dir: Path,
    manager_db: Path,
    backup_id: str | None = None,
    include_audit_archive: bool = True,
    manager_role_workspace: Path | None = None,
) -> dict[str, Any]:
    created_at = datetime.now(UTC)
    resolved_id = backup_id or created_at.strftime("%Y%m%dT%H%M%SZ")
    if not resolved_id.replace("-", "").replace("_", "").isalnum():
        raise BackupError("backup id may contain only letters, digits, dashes, and underscores")

    output_root.mkdir(parents=True, exist_ok=True)
    final_dir = output_root / resolved_id
    if final_dir.exists():
        raise BackupError(f"Backup already exists: {final_dir}")

    temp_dir = Path(tempfile.mkdtemp(prefix=f".{resolved_id}.partial-", dir=output_root))
    try:
        state_source = crm_data_dir / "state.json"
        if not state_source.is_file():
            raise BackupError(f"CRM state file does not exist: {state_source}")
        state_destination = temp_dir / STATE_BACKUP_NAME
        with ProcessFileLock(state_source.with_suffix(".lock"), timeout_seconds=30.0).acquire():
            state_restore_metadata = _file_restore_metadata(state_source)
            _copy_state(state_source, state_destination)
            receipt_rows, receipt_metadata, valid_permissions = _read_cashbox_receipt_store(
                state_source
            )
            if not valid_permissions:
                raise BackupError("Cashbox receipt row permissions differ from the private store")
        artifacts: dict[str, Any] = {
            "state": _artifact(
                state_destination,
                restore_metadata=state_restore_metadata,
            )
        }
        artifacts["cashbox_receipts"] = None
        if receipt_metadata is not None:
            if receipt_metadata["mode"] != 0o700:
                raise BackupError("Cashbox receipt store permissions are not private")
            receipts_destination = temp_dir / CASHBOX_RECEIPTS_BACKUP_NAME
            _write_json_atomic(receipts_destination, receipt_rows, compact=True)
            if receipts_destination.stat().st_size > CASHBOX_RECEIPTS_MAX_BYTES:
                raise BackupError("Cashbox receipt backup exceeds the bounded size")
            artifacts["cashbox_receipts"] = _artifact(
                receipts_destination, restore_metadata=receipt_metadata
            )

        manager_structure_destination = temp_dir / MANAGER_STRUCTURE_BACKUP_NAME
        manager_structure_metadata = _copy_manager_structure(
            crm_data_dir / MANAGER_STRUCTURE_BACKUP_NAME,
            manager_structure_destination,
        )
        artifacts["manager_structure"] = (
            _artifact(manager_structure_destination, restore_metadata=manager_structure_metadata)
            if manager_structure_metadata is not None
            else None
        )

        completion_act_forms_destination = temp_dir / COMPLETION_ACT_FORMS_BACKUP_NAME
        completion_act_forms_restore_metadata = _copy_completion_act_forms_snapshot(
            crm_data_dir / "printing",
            completion_act_forms_destination,
        )
        if completion_act_forms_restore_metadata is not None:
            artifacts["completion_act_forms"] = _artifact(
                completion_act_forms_destination,
                restore_metadata=completion_act_forms_restore_metadata,
            )
        else:
            # A release before the completion-act editor legitimately has no
            # draft store. Rollback must remove a file first created by the
            # failed candidate instead of keeping candidate-only drafts.
            artifacts["completion_act_forms"] = None

        change_feed_source = crm_data_dir / "change_feed.sqlite3"
        change_feed_restore_metadata = (
            _file_restore_metadata(change_feed_source) if change_feed_source.is_file() else None
        )
        change_feed_destination = temp_dir / CHANGE_FEED_BACKUP_NAME
        if _copy_sqlite(change_feed_source, change_feed_destination):
            artifacts["change_feed_sqlite"] = _artifact(
                change_feed_destination,
                restore_metadata=change_feed_restore_metadata,
            )
        else:
            # An older release may predate the durable feed. Recording the
            # absence is important: rollback must then remove a database first
            # created by the failed candidate instead of retaining mixed state.
            artifacts["change_feed_sqlite"] = None

        audit_destination = temp_dir / AUDIT_BACKUP_NAME
        if include_audit_archive and _copy_audit_archive(
            crm_data_dir / "audit-archive", audit_destination
        ):
            artifacts["audit_archive"] = _artifact(audit_destination)
        else:
            artifacts["audit_archive"] = None

        if not manager_db.is_file():
            raise BackupError(f"Manager SQLite does not exist: {manager_db}")
        manager_restore_metadata = _file_restore_metadata(manager_db)
        manager_destination = temp_dir / MANAGER_BACKUP_NAME
        if _copy_sqlite(manager_db, manager_destination):
            artifacts["manager_sqlite"] = _artifact(
                manager_destination,
                restore_metadata=manager_restore_metadata,
            )
        else:
            raise BackupError(f"Manager SQLite does not exist: {manager_db}")

        # Role files live outside release snapshots and may acquire new records
        # during recovery. This is verified evidence, never a rollback target.
        role_destination = temp_dir / ROLE_WORKSPACE_BACKUP_NAME
        try:
            has_role_snapshot = manager_role_workspace is not None and snapshot_workspace(
                manager_role_workspace, role_destination
            )
        except RoleWorkspaceError as exc:
            raise BackupError(str(exc)) from exc
        if has_role_snapshot:
            _fsync_file(role_destination)
        artifacts["manager_role_workspace"] = (
            _artifact(role_destination) if has_role_snapshot else None
        )

        manifest = {
            "schema": BACKUP_SCHEMA,
            "backup_id": resolved_id,
            "created_at": created_at.isoformat(),
            "complete": True,
            "sources": {
                "crm_data_dir": str(crm_data_dir.resolve()),
                "manager_db": str(manager_db.resolve()),
                "manager_role_workspace": (
                    str(manager_role_workspace.resolve())
                    if manager_role_workspace is not None
                    else None
                ),
            },
            "artifacts": artifacts,
        }
        _write_json_atomic(temp_dir / MANIFEST_NAME, manifest)
        temp_dir.replace(final_dir)
        return {"ok": True, **manifest, "backup_dir": str(final_dir)}
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _load_manifest(backup_dir: Path) -> dict[str, Any]:
    manifest_path = backup_dir / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise BackupError(f"Invalid backup manifest: {manifest_path}") from exc
    if not isinstance(manifest, dict):
        raise BackupError("Unsupported backup manifest schema")
    schema = manifest.get("schema")
    if not isinstance(schema, str) or schema not in SUPPORTED_BACKUP_SCHEMAS:
        raise BackupError("Unsupported backup manifest schema")
    if set(manifest) != MANIFEST_FIELDS:
        raise BackupError("Invalid backup manifest fields")
    if not isinstance(manifest.get("backup_id"), str) or not manifest["backup_id"]:
        raise BackupError("Invalid backup manifest id")
    if not isinstance(manifest.get("created_at"), str) or not manifest["created_at"]:
        raise BackupError("Invalid backup manifest timestamp")
    if manifest.get("complete") is not True:
        raise BackupError("Backup is not marked complete")

    sources = manifest.get("sources")
    source_fields = {"crm_data_dir", "manager_db"}
    if schema in {BACKUP_SCHEMA, V5_BACKUP_SCHEMA}:
        source_fields.add("manager_role_workspace")
    if (
        not isinstance(sources, dict)
        or set(sources) != source_fields
        or any(
            not isinstance(sources.get(key), str) or not sources[key]
            for key in ("crm_data_dir", "manager_db")
        )
    ):
        raise BackupError("Invalid backup manifest sources")
    role_source = sources.get("manager_role_workspace")
    if role_source is not None and (
        not isinstance(role_source, str) or not Path(role_source).is_absolute()
    ):
        raise BackupError("Invalid role workspace source")

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        raise BackupError("Invalid backup manifest artifacts")
    if schema == LEGACY_BACKUP_SCHEMA:
        expected_artifact_keys = LEGACY_ARTIFACT_KEYS
    elif schema == PREVIOUS_BACKUP_SCHEMA:
        expected_artifact_keys = PREVIOUS_ARTIFACT_KEYS
    elif schema == V3_BACKUP_SCHEMA:
        expected_artifact_keys = V3_ARTIFACT_KEYS
    elif schema == V4_BACKUP_SCHEMA:
        expected_artifact_keys = V4_ARTIFACT_KEYS
    elif schema == V5_BACKUP_SCHEMA:
        expected_artifact_keys = V5_ARTIFACT_KEYS
    else:
        expected_artifact_keys = CURRENT_ARTIFACT_KEYS
    if set(artifacts) != expected_artifact_keys:
        raise BackupError("Invalid backup manifest artifact keys")
    for artifact_name in expected_artifact_keys:
        metadata = artifacts[artifact_name]
        if metadata is None:
            if artifact_name in REQUIRED_ARTIFACT_KEYS:
                raise BackupError(f"Required backup artifact is missing: {artifact_name}")
            continue
        if not isinstance(metadata, dict):
            raise BackupError(f"Invalid artifact metadata: {artifact_name}")
        expected_fields = set(BASE_ARTIFACT_FIELDS)
        if schema != LEGACY_BACKUP_SCHEMA and artifact_name in METADATA_ARTIFACT_KEYS:
            expected_fields.add("restore_metadata")
        if set(metadata) != expected_fields:
            raise BackupError(f"Invalid artifact metadata fields: {artifact_name}")
        expected_filename = ARTIFACT_FILE_NAMES[artifact_name]
        if metadata.get("name") != expected_filename:
            raise BackupError(f"Invalid backup artifact filename: {artifact_name}")
        size_bytes = metadata.get("size_bytes")
        if type(size_bytes) is not int or size_bytes < 0:
            raise BackupError(f"Invalid backup artifact size: {artifact_name}")
        if artifact_name == "completion_act_forms" and size_bytes > COMPLETION_ACT_FORMS_MAX_BYTES:
            raise BackupError("Completion act drafts backup exceeds the bounded size")
        if artifact_name == "cashbox_receipts" and size_bytes > CASHBOX_RECEIPTS_MAX_BYTES:
            raise BackupError("Cashbox receipt backup exceeds the bounded size")
        if artifact_name == "manager_structure" and size_bytes > MANAGER_STRUCTURE_MAX_BYTES:
            raise BackupError("Manager structure backup exceeds the bounded size")
        if artifact_name == "manager_role_workspace":
            if role_source is None:
                raise BackupError("Role workspace backup has no source")
            if size_bytes > ROLE_WORKSPACE_MAX_ARCHIVE_BYTES:
                raise BackupError("Role workspace backup exceeds the bounded size")
        sha256 = metadata.get("sha256")
        if (
            not isinstance(sha256, str)
            or len(sha256) != 64
            or any(character not in "0123456789abcdef" for character in sha256)
        ):
            raise BackupError(f"Invalid backup artifact hash: {artifact_name}")
        if "restore_metadata" in metadata:
            restore_metadata = _validated_restore_metadata(
                metadata["restore_metadata"], label=artifact_name
            )
            if artifact_name == "cashbox_receipts" and restore_metadata["mode"] != 0o700:
                raise BackupError("Cashbox receipt backup directory permissions are not private")

    if schema != BACKUP_SCHEMA:
        # Older release backups predate one or both optional CRM runtime
        # artifacts. Normalize absence so rollback removes files first created
        # by a failed candidate instead of retaining mixed-revision state.
        manifest = dict(manifest)
        normalized_artifacts = dict(artifacts)
        normalized_artifacts.setdefault("change_feed_sqlite", None)
        normalized_artifacts.setdefault("completion_act_forms", None)
        normalized_artifacts.setdefault("manager_structure", None)
        normalized_artifacts.setdefault("manager_role_workspace", None)
        normalized_artifacts.setdefault("cashbox_receipts", None)
        manifest["artifacts"] = normalized_artifacts
    return manifest


def verify_backup(backup_dir: Path) -> dict[str, Any]:
    manifest = _load_manifest(backup_dir)
    verified: list[str] = []
    for artifact_name, metadata in manifest.get("artifacts", {}).items():
        if metadata is None:
            continue
        path = backup_dir / ARTIFACT_FILE_NAMES[artifact_name]
        if path.is_symlink() or not path.is_file():
            raise BackupError(f"Backup artifact is missing: {artifact_name}")
        if path.stat().st_size != metadata["size_bytes"]:
            raise BackupError(f"Backup artifact size mismatch: {artifact_name}")
        if _sha256(path) != metadata["sha256"]:
            raise BackupError(f"Backup artifact hash mismatch: {artifact_name}")
        if "restore_metadata" in metadata:
            _validated_restore_metadata(
                metadata["restore_metadata"],
                label=artifact_name,
            )
        verified.append(artifact_name)
    _sqlite_integrity_check(backup_dir / MANAGER_BACKUP_NAME)
    change_feed_metadata = manifest.get("artifacts", {}).get("change_feed_sqlite")
    if change_feed_metadata is not None:
        _sqlite_integrity_check(backup_dir / CHANGE_FEED_BACKUP_NAME)
    with (backup_dir / STATE_BACKUP_NAME).open("r", encoding="utf-8") as handle:
        if not isinstance(json.load(handle), dict):
            raise BackupError("CRM state backup is not a JSON object")
    if manifest["artifacts"]["manager_structure"] is not None:
        _manager_structure_bytes(backup_dir / MANAGER_STRUCTURE_BACKUP_NAME)
    _load_cashbox_receipt_backup(backup_dir, manifest["artifacts"]["cashbox_receipts"])
    if manifest["artifacts"]["manager_role_workspace"] is not None:
        try:
            verify_workspace_snapshot(backup_dir / ROLE_WORKSPACE_BACKUP_NAME)
        except RoleWorkspaceError as exc:
            raise BackupError(str(exc)) from exc
    completion_act_forms_metadata = manifest.get("artifacts", {}).get("completion_act_forms")
    if completion_act_forms_metadata is not None:
        try:
            with (backup_dir / COMPLETION_ACT_FORMS_BACKUP_NAME).open(
                "r", encoding="utf-8"
            ) as handle:
                completion_act_forms = json.load(
                    handle,
                    parse_constant=_reject_json_constant,
                )
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise BackupError("Completion act drafts backup is not valid JSON") from exc
        _validate_completion_act_forms_payload(completion_act_forms)
    return {
        "ok": True,
        "backup_id": manifest.get("backup_id"),
        "backup_dir": str(backup_dir),
        "verified_artifacts": verified,
    }


def _restore_file_atomic(
    source: Path,
    destination: Path,
    *,
    restore_metadata: object = None,
    lock_path: Path | None = None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    context = (
        ProcessFileLock(lock_path, timeout_seconds=30.0).acquire()
        if lock_path is not None
        else nullcontext()
    )
    with context:
        if restore_metadata is None:
            if not destination.is_file():
                raise BackupError(
                    f"Restore metadata is missing and destination does not exist: {destination}"
                )
            effective_metadata = _file_restore_metadata(destination)
        else:
            effective_metadata = _validated_restore_metadata(
                restore_metadata,
                label=destination.name,
            )
        descriptor, raw_temp_path = tempfile.mkstemp(
            prefix=f".{destination.name}.restore-",
            dir=destination.parent,
        )
        os.close(descriptor)
        temp_path = Path(raw_temp_path)
        try:
            shutil.copyfile(source, temp_path)
            _apply_restore_metadata(temp_path, effective_metadata)
            _fsync_file(temp_path)
            os.replace(temp_path, destination)
        finally:
            temp_path.unlink(missing_ok=True)


def _ensure_private_restore_parent(destination: Path, restore_metadata: object) -> None:
    parent = destination.parent
    if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
        raise BackupError(f"Restore parent is not a regular directory: {parent}")
    if parent.is_dir():
        return
    metadata = _validated_restore_metadata(restore_metadata, label=destination.name)
    parent.mkdir(parents=True, mode=0o700)
    chown = getattr(os, "chown", None)
    if chown is not None:
        chown(parent, metadata["uid"], metadata["gid"])
    elif os.name == "posix":  # pragma: no cover - POSIX always exposes os.chown
        raise BackupError("POSIX restore cannot apply directory ownership")
    os.chmod(parent, 0o700)


def _verified_restore_sources(backup_dir: Path) -> tuple[dict[str, Any], Path, Path]:
    manifest = _load_manifest(backup_dir)
    verify_backup(backup_dir)
    sources = manifest.get("sources", {})
    crm_data_dir = Path(str(sources.get("crm_data_dir", "")))
    manager_db = Path(str(sources.get("manager_db", "")))
    if not crm_data_dir.is_absolute() or not manager_db.is_absolute():
        raise BackupError("Backup source paths must be absolute")
    return manifest, crm_data_dir, manager_db


def _restore_result(manifest: dict[str, Any], restored: list[str]) -> dict[str, Any]:
    return {
        "ok": True,
        "backup_id": manifest.get("backup_id"),
        "restored": restored,
        "unchanged": not restored,
    }


def restore_crm_state_and_feed(backup_dir: Path) -> dict[str, Any]:
    """Restore CRM-owned protected state while the CRM container is stopped."""

    manifest, crm_data_dir, _ = _verified_restore_sources(backup_dir)

    restored: list[str] = []
    state_source = backup_dir / STATE_BACKUP_NAME
    state_destination = crm_data_dir / "state.json"
    state_metadata = manifest["artifacts"]["state"].get("restore_metadata")
    receipt_rows, receipt_metadata = _load_cashbox_receipt_backup(
        backup_dir, manifest["artifacts"]["cashbox_receipts"]
    )
    state_lock = ProcessFileLock(state_destination.with_suffix(".lock"), timeout_seconds=30.0)
    with state_lock.acquire():
        if _restore_cashbox_receipt_store(state_destination, receipt_rows, receipt_metadata):
            restored.append("cashbox_receipts")
        if (
            not state_destination.is_file()
            or _sha256(state_destination) != _sha256(state_source)
            or not _restore_metadata_matches(state_destination, state_metadata)
        ):
            _restore_file_atomic(
                state_source,
                state_destination,
                restore_metadata=state_metadata,
            )
            restored.append("state")

    structure_destination = crm_data_dir / MANAGER_STRUCTURE_BACKUP_NAME
    structure_metadata = manifest["artifacts"]["manager_structure"]
    with ProcessFileLock(
        structure_destination.with_suffix(".lock"), timeout_seconds=30.0
    ).acquire():
        structure_exists = structure_destination.exists() or structure_destination.is_symlink()
        if structure_exists and (
            structure_destination.is_symlink() or not structure_destination.is_file()
        ):
            raise BackupError("Refusing to restore over non-regular Manager structure")
        if structure_metadata is None:
            if structure_exists:
                structure_destination.unlink()
                restored.append("manager_structure")
        else:
            structure_source = backup_dir / MANAGER_STRUCTURE_BACKUP_NAME
            if (
                not structure_exists
                or _sha256(structure_destination) != _sha256(structure_source)
                or not _restore_metadata_matches(
                    structure_destination, structure_metadata["restore_metadata"]
                )
            ):
                _restore_file_atomic(
                    structure_source,
                    structure_destination,
                    restore_metadata=structure_metadata["restore_metadata"],
                )
                restored.append("manager_structure")

    change_feed_metadata = manifest.get("artifacts", {}).get("change_feed_sqlite")
    change_feed_destination = crm_data_dir / "change_feed.sqlite3"
    # Candidate commits may exist only in WAL. Remove sidecars before opening
    # or replacing the main database so SQLite cannot replay candidate pages
    # into the restored backup.
    change_feed_sidecars_removed = False
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{change_feed_destination}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
            change_feed_sidecars_removed = True
    if change_feed_metadata is None:
        if change_feed_destination.exists():
            change_feed_destination.unlink()
            restored.append("change_feed_sqlite")
    else:
        change_feed_source = backup_dir / CHANGE_FEED_BACKUP_NAME
        if (
            not change_feed_destination.is_file()
            or _sha256(change_feed_destination) != _sha256(change_feed_source)
            or not _restore_metadata_matches(
                change_feed_destination,
                change_feed_metadata.get("restore_metadata"),
            )
        ):
            _restore_file_atomic(
                change_feed_source,
                change_feed_destination,
                restore_metadata=change_feed_metadata.get("restore_metadata"),
            )
            restored.append("change_feed_sqlite")
        _sqlite_integrity_check(change_feed_destination)
    # WAL journal mode may recreate empty sidecars during integrity_check.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{change_feed_destination}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
            change_feed_sidecars_removed = True
    if change_feed_sidecars_removed and "change_feed_sqlite" not in restored:
        restored.append("change_feed_sqlite")

    completion_act_forms_metadata = manifest.get("artifacts", {}).get("completion_act_forms")
    completion_act_forms_destination = crm_data_dir / "printing" / COMPLETION_ACT_FORMS_BACKUP_NAME
    completion_act_forms_parent = completion_act_forms_destination.parent
    completion_act_forms_shards = completion_act_forms_parent / COMPLETION_ACT_FORMS_DIR_NAME
    if completion_act_forms_parent.is_symlink() or (
        completion_act_forms_parent.exists() and not completion_act_forms_parent.is_dir()
    ):
        raise BackupError("Completion act draft restore parent is not a regular directory")
    if completion_act_forms_metadata is not None:
        _ensure_private_restore_parent(
            completion_act_forms_destination,
            completion_act_forms_metadata.get("restore_metadata"),
        )
    if completion_act_forms_parent.exists():
        completion_lock = ProcessFileLock(
            completion_act_forms_parent / "completion_act_forms.lock",
            timeout_seconds=30.0,
        )
        with completion_lock.acquire():
            if completion_act_forms_metadata is None:
                shards_removed = _remove_completion_act_shard_store(completion_act_forms_shards)
                legacy_removed = False
                if (
                    completion_act_forms_destination.exists()
                    or completion_act_forms_destination.is_symlink()
                ):
                    if (
                        completion_act_forms_destination.is_symlink()
                        or not completion_act_forms_destination.is_file()
                    ):
                        raise BackupError(
                            "Refusing to remove non-regular completion act draft store"
                        )
                    completion_act_forms_destination.unlink()
                    legacy_removed = True
                if shards_removed or legacy_removed:
                    restored.append("completion_act_forms")
            else:
                completion_act_forms_source = backup_dir / COMPLETION_ACT_FORMS_BACKUP_NAME
                legacy_restored = False
                if (
                    not completion_act_forms_destination.is_file()
                    or completion_act_forms_destination.is_symlink()
                    or _sha256(completion_act_forms_destination)
                    != _sha256(completion_act_forms_source)
                    or not _restore_metadata_matches(
                        completion_act_forms_destination,
                        completion_act_forms_metadata.get("restore_metadata"),
                    )
                ):
                    _restore_file_atomic(
                        completion_act_forms_source,
                        completion_act_forms_destination,
                        restore_metadata=completion_act_forms_metadata.get("restore_metadata"),
                    )
                    legacy_restored = True
                # The verified rollback-compatible monolith is durable before
                # candidate-only shards are removed, so an interrupted cleanup
                # never destroys the only readable copy of the drafts.
                shards_removed = _remove_completion_act_shard_store(completion_act_forms_shards)
                if legacy_restored or shards_removed:
                    if "completion_act_forms" not in restored:
                        restored.append("completion_act_forms")

    return _restore_result(manifest, restored)


def restore_manager_database(backup_dir: Path) -> dict[str, Any]:
    """Restore Manager SQLite after the caller proves there are no open handles.

    The main database is replaced even when its hash matches the backup because
    committed candidate writes may exist only in a WAL sidecar. Removing both
    sidecars before and after the atomic replacement prevents stale WAL replay.
    """

    manifest, _, manager_db = _verified_restore_sources(backup_dir)
    manager_source = backup_dir / MANAGER_BACKUP_NAME
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{manager_db}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    manager_metadata = manifest["artifacts"]["manager_sqlite"].get("restore_metadata")
    _restore_file_atomic(
        manager_source,
        manager_db,
        restore_metadata=manager_metadata,
    )
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{manager_db}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    _sqlite_integrity_check(manager_db)
    # Opening a database whose persistent journal mode is WAL may recreate
    # empty sidecars during the integrity check. The caller has already proved
    # there are no open handles, so remove those fresh sidecars as well.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{manager_db}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    return _restore_result(manifest, ["manager_sqlite"])


def restore_changed_state_and_manager(backup_dir: Path) -> dict[str, Any]:
    """Compatibility wrapper for offline callers that already proved DB ownership."""

    crm_result = restore_crm_state_and_feed(backup_dir)
    manager_result = restore_manager_database(backup_dir)
    restored = list(crm_result["restored"]) + list(manager_result["restored"])
    return _restore_result(_load_manifest(backup_dir), restored)


def compare_current_protected_state(backup_dir: Path) -> dict[str, Any]:
    """Compare current protected data with a guard backup, including live WAL state."""

    manifest, crm_data_dir, manager_db = _verified_restore_sources(backup_dir)
    changed: list[str] = []
    state_source = backup_dir / STATE_BACKUP_NAME
    state_current = crm_data_dir / "state.json"
    expected_receipts = _load_cashbox_receipt_backup(
        backup_dir, manifest["artifacts"]["cashbox_receipts"]
    )
    state_lock = ProcessFileLock(state_current.with_suffix(".lock"), timeout_seconds=30.0)
    with state_lock.acquire():
        if not state_current.is_file() or _sha256(state_current) != _sha256(state_source):
            changed.append("state")
        rows, metadata, valid_permissions = _read_cashbox_receipt_store(state_current)
        if not valid_permissions or (rows, metadata) != expected_receipts:
            changed.append("cashbox_receipts")

    with tempfile.TemporaryDirectory(prefix="autostop-release-compare-") as temp_dir:
        temp_root = Path(temp_dir)
        structure_metadata = manifest["artifacts"]["manager_structure"]
        current_structure = temp_root / MANAGER_STRUCTURE_BACKUP_NAME
        current_structure_metadata = _copy_manager_structure(
            crm_data_dir / MANAGER_STRUCTURE_BACKUP_NAME,
            current_structure,
        )
        if structure_metadata is None:
            if current_structure_metadata is not None:
                changed.append("manager_structure")
        elif (
            current_structure_metadata is None
            or _sha256(current_structure) != _sha256(backup_dir / MANAGER_STRUCTURE_BACKUP_NAME)
            or current_structure_metadata
            != _validated_restore_metadata(
                structure_metadata["restore_metadata"], label="manager_structure"
            )
        ):
            changed.append("manager_structure")

        completion_act_forms_metadata = manifest.get("artifacts", {}).get("completion_act_forms")
        current_completion_snapshot = temp_root / COMPLETION_ACT_FORMS_BACKUP_NAME
        current_completion_metadata = _copy_completion_act_forms_snapshot(
            crm_data_dir / "printing",
            current_completion_snapshot,
        )
        if completion_act_forms_metadata is None:
            if current_completion_metadata is not None:
                changed.append("completion_act_forms")
        else:
            expected_completion_metadata = _validated_restore_metadata(
                completion_act_forms_metadata.get("restore_metadata"),
                label="completion_act_forms",
            )
            if (
                current_completion_metadata is None
                or _sha256(current_completion_snapshot)
                != _sha256(backup_dir / COMPLETION_ACT_FORMS_BACKUP_NAME)
                or current_completion_metadata != expected_completion_metadata
            ):
                changed.append("completion_act_forms")

        change_feed_metadata = manifest.get("artifacts", {}).get("change_feed_sqlite")
        current_change_feed = crm_data_dir / "change_feed.sqlite3"
        if change_feed_metadata is None:
            if current_change_feed.exists():
                changed.append("change_feed_sqlite")
        else:
            change_feed_snapshot = temp_root / CHANGE_FEED_BACKUP_NAME
            if not _copy_sqlite(current_change_feed, change_feed_snapshot) or _sha256(
                change_feed_snapshot
            ) != _sha256(backup_dir / CHANGE_FEED_BACKUP_NAME):
                changed.append("change_feed_sqlite")

        manager_snapshot = temp_root / MANAGER_BACKUP_NAME
        if not _copy_sqlite(manager_db, manager_snapshot) or _sha256(manager_snapshot) != _sha256(
            backup_dir / MANAGER_BACKUP_NAME
        ):
            changed.append("manager_sqlite")

    return {
        "ok": not changed,
        "backup_id": manifest.get("backup_id"),
        "changed_artifacts": changed,
    }


def change_feed_stats(path: Path) -> dict[str, int | None]:
    """Aggregate a verified SQLite backup without names, event bodies or maintenance writes."""
    now = int(datetime.now(UTC).timestamp())
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        free = db.execute("PRAGMA freelist_count").fetchone()[0]
        high_water = int(db.execute("SELECT COALESCE(MAX(sequence),0) FROM events").fetchone()[0])
        columns = {row[1] for row in db.execute("PRAGMA table_info(consumers)")}
        ack = "acked_at" if "acked_at" in columns else "NULL"
        count, minimum, recorded, oldest = db.execute(
            f"SELECT COUNT(*), MIN(acked_sequence), COUNT({ack}), MIN({ack}) FROM consumers"
        ).fetchone()
        return {
            "observed_at_unix": now,
            "page_size": page_size,
            "page_count": pages,
            "free_pages": free,
            "used_bytes": (pages - free) * page_size,
            "high_water": high_water,
            "consumers": count,
            "max_unacked_events": high_water - minimum if minimum is not None else None,
            "consumers_without_ack_time": count - recorded,
            "oldest_ack_age_seconds": max(0, now - oldest) if oldest is not None else None,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Atomic Agent Gateway release backup utility.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create")
    create.add_argument("--output-root", type=Path, required=True)
    create.add_argument("--crm-data-dir", type=Path, required=True)
    create.add_argument("--manager-db", type=Path, required=True)
    create.add_argument("--backup-id", default=None)
    create.add_argument("--skip-audit-archive", action="store_true")
    create.add_argument("--manager-role-workspace", type=Path)

    verify = subparsers.add_parser("verify")
    verify.add_argument("--backup-dir", type=Path, required=True)
    verify.add_argument("--feed-stats", action="store_true")

    compare = subparsers.add_parser("compare-current")
    compare.add_argument("--backup-dir", type=Path, required=True)

    for command in ("restore-changed", "restore-crm-changed", "restore-manager-changed"):
        restore = subparsers.add_parser(command)
        restore.add_argument("--backup-dir", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            result = create_backup(
                output_root=args.output_root,
                crm_data_dir=args.crm_data_dir,
                manager_db=args.manager_db,
                backup_id=args.backup_id,
                include_audit_archive=not args.skip_audit_archive,
                manager_role_workspace=args.manager_role_workspace,
            )
        elif args.command == "verify":
            result = verify_backup(args.backup_dir)
            if args.feed_stats and "change_feed_sqlite" in result["verified_artifacts"]:
                result["feed_stats"] = change_feed_stats(args.backup_dir / CHANGE_FEED_BACKUP_NAME)
        elif args.command == "compare-current":
            result = compare_current_protected_state(args.backup_dir)
        elif args.command == "restore-crm-changed":
            result = restore_crm_state_and_feed(args.backup_dir)
        elif args.command == "restore-manager-changed":
            result = restore_manager_database(args.backup_dir)
        else:
            result = restore_changed_state_and_manager(args.backup_dir)
    except (BackupError, OSError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0 if result.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
