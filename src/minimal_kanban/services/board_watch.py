"""Bounded waiting between full board refreshes, without holding business locks."""

import time
from threading import BoundedSemaphore

from ..performance import record_timing

# Bound idle HTTP threads. A saturated or unsupported server falls back to
# ordinary revision reads. The browser has a ten-second read deadline.
_BOARD_WAITERS = BoundedSemaphore(8)
_BOARD_WAIT_SECONDS = 6.5


def watch_board_revision(payload, read, signature_of):
    payload = payload or {}
    previous = payload.get("wait_revision")
    if not isinstance(previous, str) or not previous:
        return read(payload)
    signature = signature_of()
    current = read(payload)
    if current["revision"] != previous:
        current["meta"]["watch_supported"] = True
        return current
    if signature is None or not _BOARD_WAITERS.acquire(blocking=False):
        return current
    try:
        # No business, file or cache lock is held while waiting. An atomic
        # replacement by another process is also detected by the file stat.
        deadline = time.monotonic() + _BOARD_WAIT_SECONDS
        while signature == signature_of():
            started = time.monotonic()
            pause = min(deadline - started, 0.5)
            if pause <= 0:
                break
            time.sleep(pause)
            # Keep stat, lock and scheduler delays visible as processing time.
            record_timing("board_wait", min(pause, time.monotonic() - started) * 1000)
        # Re-read the viewer-specific receipt revision even on timeout.
        result = read(payload)
        result["meta"]["watch_supported"] = True
        return result
    finally:
        _BOARD_WAITERS.release()
