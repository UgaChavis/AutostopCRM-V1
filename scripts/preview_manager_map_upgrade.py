"""Prepare a reversible, versioned upgrade for retained maps. No API access."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

from manager_structure_template import DEFAULT_TEMPLATE, REFERENCE, ROOT, portable
from sync_manager_structure_instructions import A5_POINTER, BLUEPRINT_SCHEMA

sys.path.insert(0, str(ROOT / "src"))

from minimal_kanban.services.manager_structure import (  # noqa: E402
    ManagerStructureService,
    _validate,
)
from minimal_kanban.services.manager_structure_routing import route_conflicts  # noqa: E402
from minimal_kanban.services.manager_tool_catalog import load_bundle  # noqa: E402

LAYOUT_V1 = DEFAULT_TEMPLATE.with_name("manager_structure_layout_v1.json")
BASELINE = DEFAULT_TEMPLATE.with_name("manager_structure_281.sha256.json")


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def checked_template():
    """Require exact catalog parity and the same editable and read-only map."""
    graph = json.loads(DEFAULT_TEMPLATE.read_text(encoding="utf-8"))
    bundle = load_bundle()
    texts = dict(bundle["project_instructions"])
    texts.update((m["element_id"], m["instruction_text"]) for m in bundle["modules"])
    if len(texts["A5"]) > 30000:
        texts["A5"] = A5_POINTER
    if texts != {n["id"]: n["instruction"] for n in graph["elements"]}:
        raise ValueError("Template differs from catalog")
    blueprint = json.loads(REFERENCE.read_text(encoding="utf-8"))
    for node in blueprint["elements"]:
        node.pop("links", None)
        node.pop("control_surface", None)
    if blueprint != {**graph, "schema_version": BLUEPRINT_SCHEMA}:
        raise ValueError("Blueprint differs from template")
    return graph


def prepare_upgrade(source):
    """Only migrate reviewed technical values. Preserve owner notes and all other fields."""
    _validate(source)
    # The original layout must also pass the service checks for a rollback.
    ManagerStructureService._verify_manual_routes(source)
    version = source["version"]
    if type(version) is not int or version < 0:
        raise ValueError("Expected saved version")
    target = checked_template()
    rules = json.loads(BASELINE.read_text(encoding="utf-8"))
    layout = json.loads(LAYOUT_V1.read_text(encoding="utf-8"))
    before = portable(source)
    result = copy.deepcopy(before)
    changed, notes = [], []
    for collection in ("elements", "relations"):
        desired = {item["id"]: item for item in target[collection]}
        if {item["id"] for item in result[collection]} != desired.keys():
            raise ValueError("Map membership changed, review a fresh baseline")
        for item in result[collection]:
            ident = item["id"]
            canonical = desired[ident]
            if collection == "relations" and any(
                item.get(k) != canonical.get(k) for k in ("from", "to", "direction")
            ):
                raise ValueError(f"Changed endpoints or direction for {ident}")
            for key in ("parent", "route_mode", "label_mode", "from_anchor", "to_anchor"):
                if item.get(key) != canonical.get(key):
                    raise ValueError(f"Review custom field {ident}.{key}")
            fields = rules.get(ident, {})
            for key in sorted(fields.keys() | layout[ident].keys()):
                value = item.get(key)
                if value == canonical[key]:
                    continue
                historical = key in layout[ident] and value == layout[ident][key]
                if not historical and digest(value) not in fields.get(key, ()):
                    if key == "instruction":
                        continue
                    raise ValueError(f"Review custom field {ident}.{key}")
                item[key] = canonical[key]
                changed.append(f"{ident}.{key}")
            if collection == "elements" and item.get("instruction") != canonical["instruction"]:
                notes.append(ident)

    _validate(result)
    ManagerStructureService._verify_manual_routes(result)
    if conflicts := route_conflicts(result):
        raise ValueError(f"Routing conflicts: {conflicts}")
    response = {"version": version, "changes": changed, "retained_notes": notes}
    if not changed:
        return response

    def request(diagram, expected, preview=False):
        return {
            "operation": "replace",
            "diagram": diagram,
            "expected_version": expected,
            "preview": preview,
            "idempotency_key": str(uuid.uuid4()),
        }

    return {
        **response,
        "preview": request(result, version, True),
        "apply": request(result, version),
        "rollback": request(before, version + 1),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args()
    plan = prepare_upgrade(json.loads(args.graph.read_text(encoding="utf-8")))
    if args.private_output:
        path = args.private_output.resolve()
        if path.is_relative_to(ROOT):
            parser.error("Keep the backup outside the repository")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(plan, handle, ensure_ascii=False, indent=2)
    print(json.dumps({k: plan[k] for k in ("version", "changes", "retained_notes")}))


if __name__ == "__main__":
    main()
