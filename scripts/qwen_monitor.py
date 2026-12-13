"""Read-only MNG1 observer. Publish just the metrics used by the CRM owner panel."""

from __future__ import annotations

import http.client
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

STATE = Path("/root/.local/state/autostop-manager/qwen")
OUTPUT = Path("/run/autostop-manager-automation/qwen.json")
ZONE = ZoneInfo("Asia/Krasnoyarsk")
FAILURES = {"transport", "context", "timeout", "failed", "empty", "sandbox"}
OUTCOMES = FAILURES | {"completed", "busy", "disabled", "cooldown", "offline", "model_unavailable"}


def read_json(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default


def probe():
    conn = http.client.HTTPConnection("127.0.0.1", 28083, timeout=0.85)
    try:
        conn.request("GET", "/v1/status")
        response = conn.getresponse()
        if response.status == 200:
            return json.loads(response.read(131072))
    except (OSError, http.client.HTTPException, ValueError):
        pass
    finally:
        conn.close()
    return None


def number(value):
    return type(value) in (float, int) and 0 <= value < 1e12


def model_status(info, now):
    try:
        if (
            not info["loaded"]
            or info["model"] != "qwen4-35b-a3b-uncensored-q6"
            or info["context"]["max_positions"] < 147456
        ):
            return "offline", None
        state = "busy" if info["activity"]["in_flight"] else "ready"
    except (KeyError, TypeError):
        return "offline", None
    try:
        machine = info["machine"]
        gpu = {k: machine["gpu"][k] for k in ("util_pct", "used_mib", "total_mib")}
        if (
            abs(now - machine["at"]) <= 10
            and all(map(number, gpu.values()))
            and gpu["util_pct"] <= 100
            and gpu["total_mib"] > 0
            and gpu["used_mib"] <= gpu["total_mib"]
        ):
            return state, gpu
    except (KeyError, TypeError):
        pass
    return state, None


def slot_active(slot):
    # Taking the lock ourselves could make a concurrent worker reject a real job.
    try:
        stat = slot.stat()
        key = f"{os.major(stat.st_dev):02x}:{os.minor(stat.st_dev):02x}:{stat.st_ino}"
        return any(
            " FLOCK " in line and key in line.split()
            for line in Path("/proc/locks").read_text().splitlines()
        )
    except OSError:
        return False


def valid_job(row, now):
    return (
        isinstance(row, dict)
        and isinstance(row.get("id"), str)
        and re.fullmatch("[a-f0-9]{10}", row["id"])
        and type(row.get("time")) is int
        and 0 <= row["time"] <= now
    )


def snapshot(folder, info, now):
    state, gpu = model_status(info, now)
    current = None
    job = read_json(folder / "current")
    retry = read_json(folder / "retry")
    if valid_job(job, now) and slot_active(folder / "slot"):
        current = {"id": job["id"], "seconds": now - job["time"]}
        state = "running"
    elif (folder / "disabled").exists():
        state = "disabled"
    elif number(retry) and retry > now:
        state = "cooldown"

    midnight = datetime.fromtimestamp(now, ZONE).replace(hour=0, minute=0, second=0).timestamp()
    rows = read_json(folder / "history.json")
    history = []
    completed = errors = 0
    for row in reversed(rows if isinstance(rows, list) else []):
        if not (
            valid_job(row, now)
            and isinstance(row.get("status"), str)
            and row["status"] in OUTCOMES
            and number(row.get("seconds"))
        ):
            continue
        if len(history) < 20:
            history.append({key: row[key] for key in ("id", "time", "seconds", "status")})
        # The worker records the start time, not the completion timestamp.
        if row["time"] + row["seconds"] >= midnight:
            completed += row["status"] == "completed"
            errors += row["status"] in FAILURES
    return dict(
        at=now,
        state=state,
        current=current,
        gpu=gpu,
        history=history,
        completed=completed,
        errors=errors,
    )


def publish(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(json.dumps(data, allow_nan=False).encode())
            out.flush()
            os.fchmod(out.fileno(), 0o640)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    while True:
        started = time.monotonic()
        data = snapshot(STATE, probe(), int(time.time()))
        try:
            publish(OUTPUT, data)
        except FileNotFoundError:
            # The scheduler owns this runtime directory and may be restarting.
            pass
        time.sleep(max(0, 2 - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
