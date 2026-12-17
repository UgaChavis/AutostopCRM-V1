"""Route binding for the durable manager structure."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ..services.manager_structure import ManagerStructureService

QWEN_FILE = Path("/run/autostop-manager-automation/qwen.json")


def qwen_status(payload: dict) -> dict:
    ManagerStructureService._require_editor({**payload, "source": "browser"})
    try:
        data = json.loads(QWEN_FILE.read_text(encoding="utf-8"))
        age = time.time() - data["at"]
        if 0 <= age < 10:
            snapshot = {
                key: data[key]
                for key in ("at", "state", "current", "gpu", "history", "completed", "errors")
            }
            snapshot["fresh_for_ms"] = int((10 - age) * 1000)
            return snapshot
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"state": "unknown"}


def build_manager_structure_routes(service: Any) -> dict:
    store = getattr(service, "_store", None)
    base_dir = getattr(store, "base_dir", None)
    if not isinstance(base_dir, Path):
        raise RuntimeError("CRM storage does not expose a durable state directory.")
    diagram = ManagerStructureService(
        base_dir / "manager_structure.json",
        legacy_settings_loader=lambda: store.read_bundle()["settings"],
    )
    return manager_structure_route_handlers(diagram)


def manager_structure_route_handlers(diagram: Any) -> dict:
    return {
        "/api/manager_structure": diagram.read,
        "/api/manager_structure/network": lambda payload: diagram.network(payload),
        "/api/manager_structure/qwen": qwen_status,
        "/api/manager_structure/tool_catalog": lambda payload: diagram.tool_catalog(payload),
        "/api/manager_structure/apply": diagram.apply,
    }
