from __future__ import annotations

import os
import stat
from math import isfinite
from pathlib import Path
from uuid import uuid4

_COPY_CHUNK_BYTES = 1024 * 1024
_READ_CHUNK_BYTES = 64 * 1024


def files_have_same_content(left: Path, right: Path) -> bool:
    try:
        if left.stat().st_size != right.stat().st_size:
            return False
        with left.open("rb") as left_handle, right.open("rb") as right_handle:
            while left_chunk := left_handle.read(1024 * 1024):
                if left_chunk != right_handle.read(len(left_chunk)):
                    return False
            return right_handle.read(1) == b""
    except OSError:
        return False


def stream_matches_payload(handle, payload: bytes) -> bool:
    """Compare every byte through the pinned handle with bounded temporary memory."""
    offset = 0
    while chunk := handle.read(256 * 1024):
        if not payload.startswith(chunk, offset):
            return False
        offset += len(chunk)
    return offset == len(payload)


def is_regular_file(path: Path) -> bool:
    try:
        if path.is_symlink():
            return False
        return path.is_file()
    except OSError:
        return False


def _normalize_max_bytes(max_bytes: int, *, label: str) -> int:
    if isinstance(max_bytes, bool | str):
        raise ValueError(f"{label} max bytes must be an integer")
    try:
        numeric = float(max_bytes)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} max bytes must be an integer") from exc
    if not isfinite(numeric) or not numeric.is_integer():
        raise ValueError(f"{label} max bytes must be an integer")
    if numeric < 0:
        raise ValueError(f"{label} max bytes must be non-negative")
    if numeric > 1_000_000_000:
        raise ValueError(f"{label} max bytes is too large")
    normalized = int(numeric)
    return normalized


def read_text_limited(path: Path, *, max_bytes: int, label: str) -> str:
    return read_bytes_limited(path, max_bytes=max_bytes, label=label).decode("utf-8")


def read_bytes_limited(
    path: Path, *, max_bytes: int, label: str, reuse: bytes | None = None
) -> bytes:
    """Read every byte, reusing a known immutable prefix only after comparison."""
    max_bytes = _normalize_max_bytes(max_bytes, label=label)
    if path.stat().st_size > max_bytes:
        raise ValueError(f"{label} is too large")
    chunks = []
    bytes_read = 0
    with path.open("rb") as handle:
        while True:
            # A safety ceiling must not become an equally large allocation for
            # every small file. Keep the extra byte that detects post-stat growth.
            chunk = handle.read(min(_READ_CHUNK_BYTES, max_bytes - bytes_read + 1))
            if not chunk:
                break
            bytes_read += len(chunk)
            if bytes_read > max_bytes:
                raise ValueError(f"{label} is too large")
            if reuse is not None:
                offset = bytes_read - len(chunk)
                if reuse.startswith(chunk, offset):
                    continue
                chunks.append(reuse[:offset])
                reuse = None
            chunks.append(chunk)
    return reuse[:bytes_read] if reuse is not None else b"".join(chunks)


def copy_file_limited(
    source_path: Path, target_path: Path, *, max_bytes: int, label: str, sync: bool = False
) -> int:
    max_bytes = _normalize_max_bytes(max_bytes, label=label)
    if source_path.stat().st_size > max_bytes:
        raise ValueError(f"{label} is too large")
    bytes_copied = 0
    temp_path = target_path.with_name(f".{target_path.name}.{uuid4().hex}.tmp")
    try:
        with source_path.open("rb") as source, temp_path.open("wb") as target:
            while True:
                chunk = source.read(_COPY_CHUNK_BYTES)
                if not chunk:
                    break
                bytes_copied += len(chunk)
                if bytes_copied > max_bytes:
                    raise ValueError(f"{label} is too large")
                target.write(chunk)
            if sync:
                target.flush()
                os.fsync(target.fileno())
        temp_path.replace(target_path)
    finally:
        temp_path.unlink(missing_ok=True)
    return bytes_copied


def sync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_synced_temp_file(temp_file: Path, payload: bytes, metadata_source: Path | None) -> None:
    preserve = metadata_source is not None and os.name == "posix"
    fd = os.open(temp_file, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600 if preserve else 0o666)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        if preserve:
            original = metadata_source.stat()
            created = os.fstat(fd)
            if (created.st_uid, created.st_gid) != (original.st_uid, original.st_gid):
                os.fchown(fd, original.st_uid, original.st_gid)
            os.fchmod(fd, stat.S_IMODE(original.st_mode))
        os.fsync(fd)
