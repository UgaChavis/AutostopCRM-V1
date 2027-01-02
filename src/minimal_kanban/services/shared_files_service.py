from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import os
import stat
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from logging import Logger
from pathlib import Path, PurePath
from typing import Any
from uuid import uuid4

from ..config import get_shared_files_dir, get_shared_files_index_file
from ..json_safety import json_safe_storage_value as _json_safe_value
from ..json_safety import reject_deeply_nested_json
from ..models import normalize_actor_name, normalize_file_name, normalize_int
from ..storage.change_feed_projection import project_shared_files
from ..storage.change_feed_store import ChangeFeedStore
from ..storage.file_lock import ProcessFileLock
from ..storage.limited_io import (
    copy_file_limited,
    is_regular_file,
    read_bytes_limited,
    read_text_limited,
    sync_directory,
    write_synced_temp_file,
)
from .errors import ServiceError

SHARED_FILES_STORAGE_LIMIT_BYTES = 500 * 1024 * 1024
SHARED_FILES_MAX_UPLOAD_BYTES = 25 * 1024 * 1024
SHARED_FILES_INDEX_MAX_BYTES = 2 * 1024 * 1024
SHARED_FILES_INDEX_SCHEMA_VERSION = 1
_FETCH_BASE64_DEFAULT_BYTES = 2 * 1024 * 1024
_FETCH_BASE64_MAX_BYTES = 8 * 1024 * 1024
_DISALLOWED_EXTENSIONS = {".exe", ".bat", ".cmd", ".ps1", ".msi", ".scr", ".vbs"}


@dataclass(slots=True)
class SharedFile:
    id: str
    original_name: str
    stored_name: str
    extension: str
    size_bytes: int
    created_at: str
    updated_at: str
    x: int = 0
    y: int = 0
    mime_type: str = "application/octet-stream"
    copied_from: str = ""
    source_id: str = ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> SharedFile | None:
        file_id = str(payload.get("id") or "").strip()
        original_name = normalize_file_name(payload.get("original_name"))
        stored_name = normalize_file_name(payload.get("stored_name"))
        if not file_id or not original_name or not stored_name:
            return None
        extension = _normalized_extension(
            payload.get("extension") or PurePath(original_name).suffix
        )
        created_at = _normalize_iso(payload.get("created_at"))
        updated_at = _normalize_iso(payload.get("updated_at")) or created_at
        return cls(
            id=file_id,
            original_name=original_name,
            stored_name=stored_name,
            extension=extension,
            size_bytes=_normalize_byte_count(payload.get("size_bytes")),
            created_at=created_at or _utc_now_iso(),
            updated_at=updated_at or _utc_now_iso(),
            x=_normalize_position(payload.get("x")),
            y=_normalize_position(payload.get("y")),
            mime_type=_normalize_mime_type(payload.get("mime_type")),
            copied_from=str(payload.get("copied_from") or "").strip(),
            source_id=str(payload.get("source_id") or "").strip(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "original_name": self.original_name,
            "stored_name": self.stored_name,
            "extension": self.extension,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "x": self.x,
            "y": self.y,
            "mime_type": self.mime_type,
            "copied_from": self.copied_from,
            "source_id": self.source_id,
        }


class SharedFilesService:
    def __init__(
        self,
        *,
        storage_dir: Path | None = None,
        index_file: Path | None = None,
        logger: Logger | None = None,
        change_feed_store: ChangeFeedStore | None = None,
        storage_limit_bytes: int = SHARED_FILES_STORAGE_LIMIT_BYTES,
        max_upload_bytes: int = SHARED_FILES_MAX_UPLOAD_BYTES,
    ) -> None:
        self._storage_dir = storage_dir or get_shared_files_dir()
        self._index_file = index_file or get_shared_files_index_file()
        self._logger = logger
        self._change_feed_store = change_feed_store
        self._storage_limit_bytes = _normalize_byte_limit(
            storage_limit_bytes,
            default=SHARED_FILES_STORAGE_LIMIT_BYTES,
            maximum=SHARED_FILES_STORAGE_LIMIT_BYTES,
        )
        self._max_upload_bytes = _normalize_byte_limit(
            max_upload_bytes,
            default=SHARED_FILES_MAX_UPLOAD_BYTES,
            maximum=SHARED_FILES_MAX_UPLOAD_BYTES,
        )
        self._lock = threading.RLock()
        self._process_lock = ProcessFileLock(self._index_file.with_suffix(".lock"))
        self._storage_dir.mkdir(parents=True, exist_ok=True)
        self._index_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._index_file.exists():
            with self._process_lock.acquire():
                if not self._index_file.exists():
                    self._write_index([])
        if self._change_feed_store is not None:
            with self._locked_files() as files:
                self._sync_change_feed(files, initialize=True)

    @property
    def storage_dir(self) -> Path:
        return self._storage_dir

    @property
    def index_file(self) -> Path:
        return self._index_file

    def list_shared_files(self, payload: dict | None = None) -> dict:
        del payload
        with self._locked_files() as files:
            rows = [self._public_file_dict(item) for item in files]
            return {
                "files": rows,
                "storage": self._storage_payload(
                    files, used_bytes=sum(row["size_bytes"] for row in rows)
                ),
            }

    def get_shared_file_info(self, payload: dict | None = None) -> dict:
        with self._locked_files() as files:
            item = self._find_file(files, (payload or {}).get("file_id"))
            return {"file": self._public_file_dict(item), "storage": self._storage_payload(files)}

    def upload_shared_file(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        actor_name, source = self._audit_identity(payload)
        file_name = self._validated_file_name(payload.get("file_name"))
        content = self._validated_content(payload.get("content_base64"))
        mime_type = _normalize_mime_type(payload.get("mime_type"))
        x = _normalize_position(payload.get("x"))
        y = _normalize_position(payload.get("y"))
        with self._locked_files(write=True) as files:
            self._ensure_storage_capacity(files, len(content))
            file_id = str(uuid4())
            stored_name = self._unique_stored_name(file_id, PurePath(file_name).suffix)
            file_path = self._storage_path(stored_name)
            now = _utc_now_iso()
            item = SharedFile(
                id=file_id,
                original_name=file_name,
                stored_name=stored_name,
                extension=_normalized_extension(PurePath(file_name).suffix),
                size_bytes=len(content),
                created_at=now,
                updated_at=now,
                x=x,
                y=y,
                mime_type=mime_type,
            )
            files.append(item)
            index_text = self._index_payload_text(files)
            try:
                self._write_file_bytes_atomic(file_path, content)
                self._publish_new_files(files, payload_text=index_text)
            except Exception:
                self._cleanup_unreferenced_file(file_path)
                raise
            self._audit(
                "shared_file_uploaded",
                actor_name=actor_name,
                source=source,
                file_id=file_id,
                file_name=file_name,
                size_bytes=len(content),
            )
            return {"file": self._public_file_dict(item), "storage": self._storage_payload(files)}

    def upload_shared_file_from_local_path(self, payload: dict | None = None) -> dict:
        result = self.upload_shared_files_from_local_paths([payload or {}])
        return {"file": result["files"][0], "storage": result["storage"]}

    def upload_shared_files_from_local_paths(self, payloads: list[dict]) -> dict:
        """Publish all local files from one paste in a single index replacement."""
        with self._locked_files(write=True) as files:
            prepared = [self._prepare_local_upload(payload) for payload in payloads]
            items = [item for _, item in prepared]
            remaining = self._ensure_storage_capacity(files, sum(item.size_bytes for item in items))
            files.extend(items)
            index_text = self._index_payload_text(files)
            targets = []
            try:
                for source_path, item in prepared:
                    target = self._storage_path(item.stored_name)
                    targets.append(target)
                    copied_size = self._copy_file_atomic(
                        source_path, target, max_bytes=min(self._max_upload_bytes, remaining)
                    )
                    remaining -= copied_size
                    if copied_size != item.size_bytes:
                        item.size_bytes = copied_size
                        index_text = None
                self._ensure_storage_capacity(files, 0)
                self._publish_new_files(files, payload_text=index_text)
            except Exception:
                for target in targets:
                    self._cleanup_unreferenced_file(target)
                raise
            for payload, item in zip(payloads, items, strict=True):
                actor_name, source = self._audit_identity(payload)
                self._audit(
                    "shared_file_uploaded",
                    actor_name=actor_name,
                    source=source,
                    file_id=item.id,
                    file_name=item.original_name,
                    size_bytes=item.size_bytes,
                )
            return {
                "files": [self._public_file_dict(item) for item in items],
                "storage": self._storage_payload(files),
            }

    def _prepare_local_upload(self, payload: dict) -> tuple[Path, SharedFile]:
        source_path = self._validated_source_path(payload.get("path"))
        file_name = self._validated_file_name(payload.get("file_name") or source_path.name)
        mime_type = _normalize_mime_type(payload.get("mime_type")) or (
            mimetypes.guess_type(file_name)[0] or "application/octet-stream"
        )
        source_size = source_path.stat().st_size
        self._ensure_single_upload_size(source_size, field="path")
        file_id = str(uuid4())
        extension = PurePath(file_name).suffix
        now = _utc_now_iso()
        return source_path, SharedFile(
            id=file_id,
            original_name=file_name,
            stored_name=self._unique_stored_name(file_id, extension),
            extension=_normalized_extension(extension),
            size_bytes=source_size,
            created_at=now,
            updated_at=now,
            x=_normalize_position(payload.get("x")),
            y=_normalize_position(payload.get("y")),
            mime_type=mime_type,
        )

    def rename_shared_file(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        actor_name, source = self._audit_identity(payload)
        new_name = self._validated_file_name(payload.get("file_name"))
        with self._locked_files(write=True) as files:
            item = self._find_file(files, payload.get("file_id"))
            previous_name = item.original_name
            item.original_name = new_name
            item.extension = _normalized_extension(PurePath(new_name).suffix)
            item.updated_at = _utc_now_iso()
            self._write_index(files)
            self._audit(
                "shared_file_renamed",
                actor_name=actor_name,
                source=source,
                file_id=item.id,
                file_name=new_name,
                previous_name=previous_name,
            )
            return {"file": self._public_file_dict(item), "storage": self._storage_payload(files)}

    def delete_shared_file(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        actor_name, source = self._audit_identity(payload)
        with self._locked_files(write=True) as files:
            item = self._find_file(files, payload.get("file_id"))
            expected_updated_at = str(payload.get("expected_updated_at") or "").strip()
            if expected_updated_at and expected_updated_at != item.updated_at:
                raise ServiceError(
                    "shared_file_update_conflict",
                    "Файл уже изменён. Обновите его метаданные и повторите удаление.",
                    status_code=HTTPStatus.CONFLICT,
                    details={
                        "file_id": item.id,
                        "expected_updated_at": expected_updated_at,
                        "current_updated_at": item.updated_at,
                    },
                )
            file_path = self._storage_path(item.stored_name)
            remaining = [candidate for candidate in files if candidate.id != item.id]
            files[:] = remaining
            self._write_index(remaining)
            self._cleanup_unreferenced_file(file_path)
            self._audit(
                "shared_file_deleted",
                actor_name=actor_name,
                source=source,
                file_id=item.id,
                file_name=item.original_name,
            )
            return {
                "deleted": True,
                "file_id": item.id,
                "storage": self._storage_payload(remaining),
            }

    def copy_shared_file(self, payload: dict | None = None) -> dict:
        with self._locked_files() as files:
            item = self._find_file(files, (payload or {}).get("file_id"))
            public_file = self._public_file_dict(item)
            return {
                "clipboard": {
                    "source_id": item.id,
                    "file_name": item.original_name,
                    "size_bytes": public_file["size_bytes"],
                },
                "file": public_file,
            }

    def paste_shared_file(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        actor_name, source = self._audit_identity(payload)
        source_id = payload.get("source_id") or payload.get("file_id") or payload.get("copied_from")
        x = _normalize_position(payload.get("x"))
        y = _normalize_position(payload.get("y"))
        with self._locked_files(write=True) as files:
            source_file = self._find_file(files, source_id)
            source_path = self._require_file_on_disk(source_file)
            source_size = self._file_size_on_disk(source_path, fallback=source_file.size_bytes)
            self._ensure_storage_capacity(files, source_size)
            copy_limit = self._copy_capacity_limit(files)
            file_id = str(uuid4())
            original_name = self._copy_name(source_file.original_name, files)
            stored_name = self._unique_stored_name(file_id, source_file.extension)
            target_path = self._storage_path(stored_name)
            now = _utc_now_iso()
            item = SharedFile(
                id=file_id,
                original_name=original_name,
                stored_name=stored_name,
                extension=_normalized_extension(PurePath(original_name).suffix),
                size_bytes=source_size,
                created_at=now,
                updated_at=now,
                x=x,
                y=y,
                mime_type=source_file.mime_type,
                copied_from=source_file.id,
                source_id=source_file.id,
            )
            files.append(item)
            index_text = self._index_payload_text(files)
            try:
                copied_size = self._copy_file_atomic(
                    source_path,
                    target_path,
                    max_bytes=copy_limit,
                )
                item.size_bytes = copied_size
                if copied_size != source_size:
                    index_text = self._index_payload_text(files)
                self._publish_new_files(files, payload_text=index_text)
            except Exception:
                self._cleanup_unreferenced_file(target_path)
                raise
            self._audit(
                "shared_file_copied",
                actor_name=actor_name,
                source=source,
                file_id=item.id,
                file_name=item.original_name,
                source_id=source_file.id,
            )
            return {"file": self._public_file_dict(item), "storage": self._storage_payload(files)}

    def update_shared_file_position(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        with self._locked_files(write=True) as files:
            item = self._find_file(files, payload.get("file_id"))
            item.x = _normalize_position(payload.get("x"))
            item.y = _normalize_position(payload.get("y"))
            item.updated_at = _utc_now_iso()
            self._write_index(files)
            return {"file": self._public_file_dict(item), "storage": self._storage_payload(files)}

    def fetch_shared_file(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        include_base64 = _normalize_bool(payload.get("include_base64"), default=True)
        max_base64_bytes = normalize_int(
            payload.get("max_base64_bytes"),
            default=_FETCH_BASE64_DEFAULT_BYTES,
            minimum=0,
            maximum=_FETCH_BASE64_MAX_BYTES,
        )
        with self._locked_files() as files:
            item = self._find_file(files, payload.get("file_id"))
            path = self._require_file_on_disk(item)
            file_bytes = None
            try:
                actual_size = path.stat().st_size
                if include_base64 and actual_size <= max_base64_bytes:
                    try:
                        file_bytes = read_bytes_limited(
                            path,
                            max_bytes=max_base64_bytes,
                            label="shared file content",
                        )
                    except ValueError:
                        actual_size = path.stat().st_size
            except (FileNotFoundError, NotADirectoryError, IsADirectoryError) as exc:
                raise self._missing_file_error(item) from exc
            content: dict[str, Any] = {
                "base64_included": False,
                "size_bytes": actual_size,
                "max_base64_bytes": max_base64_bytes,
            }
            if file_bytes is not None:
                content.update(
                    base64=base64.b64encode(file_bytes).decode("ascii"),
                    base64_included=True,
                    encoding="base64",
                    size_bytes=len(file_bytes),
                )
            return {
                "file": self._public_file_dict(item),
                "content": content,
                "storage": self._storage_payload(files),
            }

    def get_shared_file_download(self, file_id: str) -> tuple[Path, dict[str, Any]]:
        with self._locked_files() as files:
            item = self._find_file(files, file_id)
            path = self._require_file_on_disk(item)
            return path, self._public_file_dict(item)

    def _validated_file_name(self, value: Any) -> str:
        file_name = normalize_file_name(value)
        if not file_name:
            raise ServiceError(
                "validation_error",
                "Нужно указать имя файла.",
                details={"field": "file_name"},
            )
        suffixes = [suffix.casefold() for suffix in PurePath(file_name).suffixes]
        blocked = next((suffix for suffix in suffixes if suffix in _DISALLOWED_EXTENSIONS), "")
        if blocked:
            raise ServiceError(
                "validation_error",
                "Этот тип файла запрещён для общего хранилища.",
                details={"extension": blocked},
            )
        return file_name

    def _validated_source_path(self, value: Any) -> Path:
        raw_path = str(value or "").strip()
        if not raw_path:
            raise ServiceError(
                "validation_error",
                "Нужно передать путь к файлу.",
                details={"field": "path"},
            )
        try:
            file_path = Path(raw_path).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ServiceError(
                "not_found",
                "Файл из буфера обмена не найден на диске.",
                status_code=HTTPStatus.NOT_FOUND,
            ) from None
        if not file_path.is_file():
            raise ServiceError(
                "validation_error",
                "В буфере обмена должен быть файл, а не папка.",
                details={"path_kind": "not_file"},
            )
        return file_path

    def _validated_content(self, value: Any) -> bytes:
        if value is None:
            raise ServiceError(
                "validation_error",
                "Нужно передать content_base64.",
                details={"field": "content_base64"},
            )
        raw_value = str(value).strip()
        encoded_limit = ((self._max_upload_bytes + 2) // 3) * 4
        if len(raw_value) > encoded_limit:
            raise ServiceError(
                "upload_too_large",
                "Файл превышает лимит одной загрузки.",
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                details={
                    "field": "content_base64",
                    "max_size_bytes": self._max_upload_bytes,
                },
            )
        try:
            content = base64.b64decode(raw_value, validate=True)
        except (binascii.Error, ValueError):
            raise ServiceError(
                "validation_error",
                "content_base64 должен быть корректной base64-строкой.",
                details={"field": "content_base64"},
            ) from None
        if len(content) > self._max_upload_bytes:
            self._ensure_single_upload_size(len(content), field="content_base64")
        return content

    def _ensure_single_upload_size(self, size_bytes: int, *, field: str) -> None:
        incoming_bytes = _normalize_byte_count(size_bytes)
        if incoming_bytes > self._max_upload_bytes:
            raise ServiceError(
                "upload_too_large",
                "Файл превышает лимит одной загрузки.",
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                details={
                    "field": field,
                    "max_size_bytes": self._max_upload_bytes,
                    "incoming_bytes": incoming_bytes,
                },
            )

    def _ensure_storage_capacity(self, files: list[SharedFile], additional_bytes: int) -> int:
        used = self._used_bytes(files)
        if used + additional_bytes > self._storage_limit_bytes:
            raise ServiceError(
                "storage_limit_exceeded",
                "Общее хранилище файлов заполнено.",
                status_code=HTTPStatus.CONFLICT,
                details={
                    "used_bytes": used,
                    "limit_bytes": self._storage_limit_bytes,
                    "incoming_bytes": additional_bytes,
                },
            )
        return self._storage_limit_bytes - used

    def _find_file(self, files: list[SharedFile], file_id: Any) -> SharedFile:
        normalized_id = str(file_id or "").strip()
        if not normalized_id:
            raise ServiceError(
                "validation_error",
                "Нужно передать file_id.",
                details={"field": "file_id"},
            )
        for item in files:
            if item.id == normalized_id:
                return item
        raise ServiceError(
            "not_found",
            "Файл не найден.",
            status_code=HTTPStatus.NOT_FOUND,
            details={"file_id": normalized_id},
        )

    def _require_file_on_disk(self, item: SharedFile) -> Path:
        path = self._storage_path(item.stored_name)
        if not self._storage_is_regular_file(path):
            raise self._missing_file_error(item)
        return path

    @staticmethod
    def _missing_file_error(item: SharedFile) -> ServiceError:
        return ServiceError(
            "not_found",
            "Файл не найден на диске.",
            status_code=HTTPStatus.NOT_FOUND,
            details={"file_id": item.id},
        )

    def _public_file_dict(self, item: SharedFile) -> dict[str, Any]:
        payload = item.to_dict()
        disk_size = self._regular_file_size(self._storage_path(item.stored_name))
        payload["size_bytes"] = max(_normalize_byte_count(item.size_bytes), disk_size or 0)
        payload["download_path"] = f"/api/shared_file?file_id={item.id}"
        payload["open_path"] = f"/api/shared_file?file_id={item.id}&disposition=inline"
        payload["exists_on_disk"] = disk_size is not None
        return payload

    def _storage_payload(
        self, files: list[SharedFile], *, used_bytes: int | None = None
    ) -> dict[str, Any]:
        used = self._used_bytes(files) if used_bytes is None else used_bytes
        return {
            "used_bytes": used,
            "limit_bytes": self._storage_limit_bytes,
            "remaining_bytes": max(0, self._storage_limit_bytes - used),
            "total_files": len(files),
            "used_percent": round((used / self._storage_limit_bytes) * 100, 2),
        }

    def _used_bytes(self, files: list[SharedFile]) -> int:
        return sum(self._effective_file_size(item) for item in files)

    def _effective_file_size(self, item: SharedFile) -> int:
        metadata_size = _normalize_byte_count(item.size_bytes)
        try:
            path = self._storage_path(item.stored_name)
        except ServiceError:
            return metadata_size
        return max(metadata_size, self._regular_file_size(path) or 0)

    @staticmethod
    def _regular_file_size(path: Path) -> int | None:
        try:
            info = path.lstat()
        except OSError:
            return None
        return _normalize_byte_count(info.st_size) if stat.S_ISREG(info.st_mode) else None

    def _file_size_on_disk(self, path: Path, *, fallback: int = 0) -> int:
        try:
            return _normalize_byte_count(path.stat().st_size)
        except OSError:
            return _normalize_byte_count(fallback)

    def _storage_path(self, stored_name: str) -> Path:
        safe_name = normalize_file_name(stored_name)
        if not safe_name or safe_name != stored_name or PurePath(safe_name).name != safe_name:
            raise ServiceError("validation_error", "Некорректное имя файла на диске.")
        root = self._storage_dir.resolve(strict=False)
        path = root / safe_name
        try:
            if os.path.commonpath([str(root), str(path)]) != str(root):
                raise ValueError
        except ValueError:
            raise ServiceError("validation_error", "Некорректный путь файла.") from None
        return path

    _storage_is_regular_file = staticmethod(is_regular_file)

    def _storage_path_can_unlink(self, path: Path) -> bool:
        try:
            return path.is_symlink() or path.is_file()
        except OSError:
            return False

    def _unique_stored_name(self, file_id: str, extension: str) -> str:
        safe_extension = _normalized_extension(extension)
        for index in range(8):
            suffix = "" if index == 0 else f"-{index}"
            stored_name = f"{file_id}{suffix}{safe_extension}"
            if not self._storage_path(stored_name).exists():
                return stored_name
        raise ServiceError("internal_error", "Не удалось подобрать имя файла на диске.")

    def _cleanup_unreferenced_file(self, path: Path) -> None:
        # Callers hold the index process lock. A late writer failure can leave a
        # durable reference, so consult the authoritative index before unlinking.
        try:
            if not self._index_file.exists():
                return
            if any(item.stored_name == path.name for item in self._read_index()):
                return
            if self._storage_path_can_unlink(path):
                path.unlink()
        except (OSError, ServiceError):
            if self._logger is not None:
                self._logger.warning("shared_file_cleanup_deferred", exc_info=True)

    def _copy_name(self, original_name: str, files: list[SharedFile]) -> str:
        suffix = PurePath(original_name).suffix
        stem = original_name[: -len(suffix)] if suffix else original_name
        base_name = f"{stem} - копия"
        existing = {item.original_name.casefold() for item in files}
        for index in range(1, 1000):
            candidate_stem = base_name if index == 1 else f"{base_name} {index}"
            candidate = normalize_file_name(f"{candidate_stem}{suffix}") or f"copy-{index}{suffix}"
            if candidate.casefold() not in existing:
                return candidate
        return normalize_file_name(f"{uuid4().hex}{suffix}") or uuid4().hex

    def _read_index(self) -> list[SharedFile]:
        if not self._index_file.exists():
            self._write_index([])
            return []
        try:
            raw = json.loads(
                self._read_index_text() or "{}",
                parse_constant=_reject_json_constant,
            )
            reject_deeply_nested_json(raw)
        except (OSError, ValueError, json.JSONDecodeError, RecursionError):
            raise ServiceError(
                "storage_error",
                "Не удалось прочитать индекс общего хранилища файлов.",
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            ) from None
        raw_files = raw.get("files") if isinstance(raw, dict) else []
        if not isinstance(raw_files, list):
            return []
        files: list[SharedFile] = []
        seen_ids: set[str] = set()
        for raw_item in raw_files:
            if not isinstance(raw_item, dict):
                continue
            item = SharedFile.from_dict(raw_item)
            if item is None or item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            files.append(item)
        return files

    def _read_index_text(self) -> str:
        return read_text_limited(
            self._index_file,
            max_bytes=SHARED_FILES_INDEX_MAX_BYTES,
            label="shared files index",
        )

    def _index_payload_text(self, files: list[SharedFile]) -> str:
        payload = {
            "schema_version": SHARED_FILES_INDEX_SCHEMA_VERSION,
            "files": [item.to_dict() for item in files],
        }
        text = json.dumps(
            _json_safe_value(payload),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        if len(text.encode("utf-8")) > SHARED_FILES_INDEX_MAX_BYTES:
            raise ServiceError(
                "storage_limit_exceeded",
                "Индекс общего хранилища файлов достиг лимита.",
                status_code=HTTPStatus.CONFLICT,
                details={
                    "field": "shared_files_index",
                    "max_size_bytes": SHARED_FILES_INDEX_MAX_BYTES,
                },
            )
        return text

    def _publish_new_files(self, files: list[SharedFile], *, payload_text: str | None) -> None:
        # The group is published together. Persist its filenames before the index refers to them.
        sync_directory(self._storage_dir)
        self._write_index(files, payload_text=payload_text)

    def _write_index(self, files: list[SharedFile], *, payload_text: str | None = None) -> None:
        text = payload_text if payload_text is not None else self._index_payload_text(files)
        temp_file = self._index_file.with_name(f".{self._index_file.name}.{uuid4().hex}.tmp")
        try:
            write_synced_temp_file(temp_file, text.encode("utf-8"), None)
            temp_file.replace(self._index_file)
            # On deletion the old file must survive until the new index is durable.
            sync_directory(self._index_file.parent)
            self._sync_change_feed(files)
        finally:
            temp_file.unlink(missing_ok=True)

    def reconcile_change_feed(self) -> None:
        if self._change_feed_store is None:
            return
        with self._locked_files() as files:
            self._sync_change_feed(files)

    def _sync_change_feed(self, files: list[SharedFile], *, initialize: bool = False) -> None:
        if self._change_feed_store is None:
            return
        projected = project_shared_files([item.to_dict() for item in files])
        try:
            if initialize:
                self._change_feed_store.initialize_external_projection("shared_files", projected)
            else:
                self._change_feed_store.reconcile_external_projection("shared_files", projected)
        except Exception as exc:  # pragma: no cover - next feed read reconciles durable index
            if self._logger is not None:
                self._logger.warning("shared_file_change_feed_deferred error=%s", exc)

    def _write_file_bytes_atomic(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_file = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            write_synced_temp_file(temp_file, content, None)
            temp_file.replace(path)
        finally:
            temp_file.unlink(missing_ok=True)

    def _copy_capacity_limit(self, files: list[SharedFile]) -> int:
        free_capacity = self._storage_limit_bytes - self._used_bytes(files)
        return min(self._max_upload_bytes, max(0, free_capacity))

    def _copy_file_atomic(self, source_path: Path, path: Path, *, max_bytes: int) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            return copy_file_limited(
                source_path,
                path,
                max_bytes=max_bytes,
                label="shared file upload",
                sync=True,
            )
        except ValueError as exc:
            raise ServiceError(
                "upload_too_large",
                "Файл превышает допустимый размер.",
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                details={
                    "field": "path",
                    "max_size_bytes": max_bytes,
                },
            ) from exc

    @contextmanager
    def _locked_files(self, *, write: bool = False):
        with self._lock:
            with self._process_lock.acquire():
                yield self._read_index()

    def _audit_identity(self, payload: dict[str, Any]) -> tuple[str, str]:
        actor_name = normalize_actor_name(payload.get("actor_name"), default="СИСТЕМА")
        source = str(payload.get("source") or "api").strip().lower() or "api"
        if source not in {"ui", "api", "mcp", "system"}:
            source = "api"
        return actor_name, source

    def _audit(self, event: str, **fields: Any) -> None:
        if self._logger is not None:
            self._logger.info("%s %s", event, fields)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _normalize_iso(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return ""
    return text


def _normalize_position(value: Any) -> int:
    return normalize_int(value, default=0, minimum=0, maximum=100_000)


def _normalize_byte_limit(value: Any, *, default: int, maximum: int) -> int:
    return normalize_int(value, default=default, minimum=1, maximum=maximum)


def _normalize_byte_count(value: Any) -> int:
    return normalize_int(value, default=0, minimum=0, maximum=SHARED_FILES_STORAGE_LIMIT_BYTES)


def _normalize_mime_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    if (
        not text
        or len(text) > 120
        or any(ord(character) < 32 or ord(character) > 126 for character in text)
    ):
        return "application/octet-stream"
    media_type = text.split(";", 1)[0].strip()
    type_name, separator, subtype_name = media_type.partition("/")
    token_characters = frozenset("!#$%&'*+-.^_`|~")
    if (
        separator != "/"
        or "/" in subtype_name
        or not type_name
        or not subtype_name
        or not all(character.isalnum() or character in token_characters for character in type_name)
        or not all(
            character.isalnum() or character in token_characters for character in subtype_name
        )
    ):
        return "application/octet-stream"
    return text


def _normalized_extension(value: Any) -> str:
    raw = str(value or "").strip()
    extension = (
        raw if raw.startswith(".") and "/" not in raw and "\\" not in raw else PurePath(raw).suffix
    )
    extension = extension.casefold()
    if not extension or len(extension) > 32:
        return ""
    if not extension.startswith("."):
        extension = f".{extension}"
    return extension


def _normalize_bool(value: Any, *, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    text = str(value or "").strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return default


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Unsupported JSON constant: {value}")
