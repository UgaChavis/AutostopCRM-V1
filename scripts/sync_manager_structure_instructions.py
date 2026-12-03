"""Check or prepare canonical instruction refreshes offline; never calls the CRM API."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from manager_structure_template import DEFAULT_TEMPLATE, EDGE_FIELDS, NODE_FIELDS, REFERENCE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minimal_kanban.services.errors import ServiceError  # noqa: E402
from minimal_kanban.services.manager_structure import ID_RE, SCHEMA, _validate  # noqa: E402
from minimal_kanban.services.manager_tool_catalog import validate_bundle  # noqa: E402

BLUEPRINT_SCHEMA = "autostopmanager.infrastructure-map.v1"
A5_POINTER = (
    "# A5 — Указатель действующих инструкций\n\n"
    "Каноническая инструкция выбранного snapshot Manager: [A5](A5.md).\n"
    "Выбор источника инструкций — по "
    "[A3](A3.md); "
    "схемы аргументов — по "
    "[D1](D1.md).\n"
    "Для рабочей операции выбери installed snapshot по A3; для source-задачи — "
    "выбранный Manager worktree. Ссылки относительны к этому документу, "
    "а CRM открывает их на revision своего каталога. "
    "Полный индекс и его изменяемые счётчики здесь не дублируются.\n"
)


def canonical_instructions(
    graph: dict,
    manager_root: Path,
    bundle: dict | None = None,
    *,
    instruction_scope: set[str] | None = None,
) -> dict:
    root = manager_root.resolve()
    node_ids = {node["id"] for node in graph["elements"]}
    selected = node_ids if instruction_scope is None else instruction_scope
    if unknown_ids := selected - node_ids:
        raise ValueError(
            f"Instruction scope contains unknown modules: {', '.join(sorted(unknown_ids))}"
        )

    def read_instruction(ident: str) -> str:
        if not ID_RE.fullmatch(ident):
            raise ValueError(f"Invalid canonical module ID: {ident}")
        relative = (
            Path("AGENTS.md") if ident == "A2" else Path("docs/agent/modules") / f"{ident}.md"
        )
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Canonical instruction missing: {ident}")
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Canonical instruction empty: {ident}")
        if ident == "A5" and len(text) > 30000:
            return A5_POINTER
        if len(text) > 30000:
            raise ValueError(f"Canonical instruction exceeds CRM limit: {ident}")
        return text

    instructions = {ident: read_instruction(ident) for ident in sorted(selected)}
    if bundle is not None:
        validate_bundle(bundle)
        revision_file = root / "REVISION"
        if revision_file.is_file():
            revision = revision_file.read_text(encoding="utf-8").strip()
        else:
            revision = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.strip()
        if revision != bundle["source_revision"]:
            raise ValueError("Pinned bundle differs from Manager source revision")
        for module in bundle["modules"]:
            ident = module["element_id"]
            if instruction_scope is None and ident not in instructions:
                raise ValueError(f"Pinned bundle differs from canonical instruction: {ident}")
            canonical = instructions[ident] if ident in instructions else read_instruction(ident)
            if module["instruction_text"] != canonical:
                raise ValueError(f"Pinned bundle differs from canonical instruction: {ident}")
    return instructions


def _validated_text_updates(graph: dict, updates: dict | None) -> dict:
    updates = copy.deepcopy({} if updates is None else updates)
    if not isinstance(updates, dict) or set(updates) - {
        "elements",
        "relations",
        "relation_endpoints",
    }:
        raise ValueError("Text updates must contain elements, relations or relation endpoints")
    for field, allowed in (
        ("elements", {"title", "description", "lines"}),
        ("relations", {"description", "protocol"}),
    ):
        entries = updates.setdefault(field, {})
        ids = {item["id"] for item in graph[field]}
        if not isinstance(entries, dict) or set(entries) - ids:
            raise ValueError(f"Text updates must target existing {field}")
        if any(not isinstance(value, dict) or set(value) - allowed for value in entries.values()):
            raise ValueError(f"Text updates contain unsupported {field} fields")
    endpoints = updates.get("relation_endpoints", {})
    if not isinstance(endpoints, dict) or set(endpoints) - set(updates["relations"]):
        raise ValueError("Relation endpoint checks must target relations with text updates")
    relations = {item["id"]: item for item in graph["relations"]}
    for ident, pair in endpoints.items():
        if (
            not isinstance(pair, dict)
            or set(pair) != {"from", "to"}
            or any(not isinstance(node, str) or not node for node in pair.values())
        ):
            raise ValueError(f"Invalid expected endpoints for {ident}")
        if any(relations[ident][key] != node for key, node in pair.items()):
            raise ValueError(f"Target {ident} must connect {pair['from']} → {pair['to']}")
    return updates


def unchanged_scope_digest(
    graph: dict,
    text_updates: dict | None = None,
    instruction_scope: set[str] | None = None,
) -> str:
    updates = _validated_text_updates(graph, text_updates)
    preserved = {"canvas": graph["canvas"], "tool_statuses": graph.get("tool_statuses", {})}
    for field in ("elements", "relations"):
        preserved[field] = [
            {
                key: value
                for key, value in item.items()
                if key not in updates[field].get(item["id"], {})
                and not (
                    field == "elements"
                    and key == "instruction"
                    and (instruction_scope is None or item["id"] in instruction_scope)
                )
            }
            for item in graph[field]
        ]
    return hashlib.sha256(
        json.dumps(preserved, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _verify_applied_receipts(
    graph: dict, baseline_graph: dict, targets: dict, applied_receipts: list
) -> None:
    if not isinstance(applied_receipts, list):
        raise ValueError("Applied receipts must be a JSON list")
    current = {
        field: {item["id"]: item for item in graph[field]} for field in ("elements", "relations")
    }
    fields_by_operation = {"upsert_element": "elements", "upsert_relation": "relations"}
    last_version = baseline_graph["version"]
    keys = set()
    confirmed_fields = set()
    for index, entry in enumerate(applied_receipts, start=1):
        if not isinstance(entry, dict) or set(entry) != {"request", "receipt", "readback_version"}:
            raise ValueError(f"Invalid applied receipt #{index}")
        request, receipt, readback = entry["request"], entry["receipt"], entry["readback_version"]
        if not isinstance(request, dict) or not isinstance(receipt, dict):
            raise ValueError(f"Invalid applied receipt #{index}")
        operation = request.get("operation")
        field = fields_by_operation.get(operation) if isinstance(operation, str) else None
        if field is None:
            raise ValueError(f"Invalid applied receipt #{index} operation")
        singular = field[:-1]
        item = request.get(singular)
        expected = request.get("expected_version")
        applied_version = receipt.get("version")
        key = request.get("idempotency_key")
        if (
            set(request) != {"operation", singular, "expected_version", "idempotency_key"}
            or not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or len(item) < 2
            or not isinstance(key, str)
            or not 8 <= len(key) <= 128
            or key in keys
            or type(expected) is not int
            or type(applied_version) is not int
            or type(readback) is not int
            or not last_version <= expected < applied_version <= readback <= graph["version"]
            or applied_version != expected + 1
            or type(receipt.get("deduplicated")) is not bool
        ):
            raise ValueError(f"Invalid applied receipt #{index} request or version")
        ident = item["id"]
        intended = targets[field].get(ident, {})
        accepted = receipt.get("accepted_relation") if singular == "relation" else item
        if not isinstance(accepted, dict) or accepted.get("id") != ident:
            raise ValueError(f"Invalid applied receipt #{index} result")
        for name, value in item.items():
            if name == "id":
                continue
            token = (field, ident, name)
            if (
                name not in intended
                or intended[name] != value
                or accepted.get(name) != value
                or token in confirmed_fields
            ):
                raise ValueError(f"Invalid applied receipt #{index} field {ident}.{name}")
            if current[field][ident].get(name) != value:
                raise ValueError(f"Target {ident}.{name} changed after its confirmed write")
            confirmed_fields.add(token)
        keys.add(key)
        last_version = readback


def _patch_requests(
    graph: dict, targets: dict, baseline_graph: dict | None = None
) -> tuple[list, list]:
    previews, changes = [], []
    version = graph["version"]
    missing = object()
    for field, singular in (("elements", "element"), ("relations", "relation")):
        baseline = (
            {item["id"]: item for item in baseline_graph[field]}
            if baseline_graph is not None
            else {}
        )
        for current in graph[field]:
            ident = current["id"]
            intended = targets[field].get(ident)
            if intended is None:
                continue
            changed = {
                key: value for key, value in intended.items() if current.get(key, missing) != value
            }
            if baseline_graph is not None:
                before = baseline.get(ident)
                if before is None:
                    raise ValueError(f"Target {ident} is missing from the baseline graph")
                guarded = (*changed, "from", "to") if field == "relations" else changed
                for key in guarded:
                    if current.get(key, missing) != before.get(key, missing):
                        raise ValueError(f"Target {ident}.{key} changed since the baseline graph")
            if not changed:
                continue
            fields = {"operation": f"upsert_{singular}", singular: {"id": ident, **changed}}
            previews.append(
                {
                    **fields,
                    "expected_version": version,
                    "preview": True,
                    "idempotency_key": str(uuid.uuid4()),
                }
            )
            changes.append(
                {
                    **fields,
                    "expected_version": version + len(changes),
                    "idempotency_key": str(uuid.uuid4()),
                }
            )
    return previews, changes


def prepare(
    graph: dict,
    instructions: dict,
    previous_blueprint: dict | None = None,
    text_updates: dict | None = None,
    instruction_scope: set[str] | None = None,
    baseline_graph: dict | None = None,
    applied_receipts: list | None = None,
) -> dict:
    """Copy only technical graph fields; owner receipts/status records stay private."""
    _validate(graph)
    if baseline_graph is not None:
        _validate(baseline_graph)
        baseline_version = baseline_graph.get("version")
        if type(baseline_version) is not int or not 0 <= baseline_version <= graph["version"]:
            raise ValueError("Baseline graph must have an original saved version")
    elif applied_receipts is not None:
        raise ValueError("Applied receipts require the original baseline graph")
    node_ids = {node["id"] for node in graph["elements"]}
    scoped_ids = node_ids if instruction_scope is None else instruction_scope
    if unknown_ids := scoped_ids - node_ids:
        raise ValueError(
            f"Instruction scope contains unknown modules: {', '.join(sorted(unknown_ids))}"
        )
    if instruction_scope is None and set(instructions) != node_ids:
        raise ValueError("Canonical instructions must cover the exact node set")
    if instruction_scope is not None and not scoped_ids <= set(instructions) <= node_ids:
        raise ValueError("Canonical instructions must cover the requested modules")
    updates = _validated_text_updates(graph, text_updates)
    if baseline_graph is not None:
        _validated_text_updates(baseline_graph, text_updates)
    targets = {field: copy.deepcopy(updates[field]) for field in ("elements", "relations")}
    for ident in scoped_ids:
        targets["elements"].setdefault(ident, {})["instruction"] = instructions[ident]
    if applied_receipts is not None:
        _verify_applied_receipts(graph, baseline_graph, targets, applied_receipts)
    template = {
        "schema_version": SCHEMA,
        "canvas": copy.deepcopy(graph["canvas"]),
        "elements": [],
        "relations": [],
    }
    for field, allowed in (("elements", NODE_FIELDS), ("relations", EDGE_FIELDS)):
        for source in graph[field]:
            item = {key: copy.deepcopy(value) for key, value in source.items() if key in allowed}
            item.update(copy.deepcopy(targets[field].get(item["id"], {})))
            template[field].append(item)
    _validate(template)
    previews, changes = _patch_requests(graph, targets, baseline_graph)
    # The legacy read-only map has a distinct schema and a few safe UI affordances.
    blueprint = copy.deepcopy(template)
    blueprint["schema_version"] = BLUEPRINT_SCHEMA
    old_nodes = {node["id"]: node for node in (previous_blueprint or {}).get("elements", [])}
    for node in blueprint["elements"]:
        for field in ("links", "control_surface"):
            if field in old_nodes.get(node["id"], {}):
                node[field] = copy.deepcopy(old_nodes[node["id"]][field])
    patch = {
        "prepared_from_version": graph["version"],
        "requires_fresh_full_read_before_apply": True,
        "unchanged_scope_digest": unchanged_scope_digest(graph, updates, instruction_scope),
        "text_updates": updates,
        "preview_requests": previews,
        "apply_requests": changes,
    }
    if instruction_scope is not None:
        patch["instruction_scope"] = sorted(instruction_scope)
    if baseline_graph is not None:
        patch["baseline_version"] = baseline_version
    return {"template": template, "blueprint": blueprint, "patch": patch}


def retained_graph_shape(graph: dict) -> bool:
    """Accept the retained module map and its single additive website module."""
    elements, relations = graph["elements"], graph["relations"]
    core_ids = {
        *(f"A{i}" for i in range(1, 6)),
        *(f"B{i}" for i in range(1, 5)),
        *(f"C{i}" for i in range(2, 8)),
        *(f"D{i}" for i in range(1, 6)),
        *(f"E{i}" for i in range(1, 15)),
        *(f"F{i}" for i in range(1, 6)),
        "G1",
        "H1",
        "H2",
        "I1",
        "I2",
        "J1",
        "M1",
        "M2",
    }
    website = [node for node in elements if node["id"] == "K1"]
    expected_ids = core_ids | ({"K1"} if website else set())
    website_edges = [edge for edge in relations if "K1" in (edge["from"], edge["to"])]
    return (
        {node["id"] for node in elements} == expected_ids
        and len(elements) == len(expected_ids)
        and len(relations) == 37 + len(website)
        and {node["id"] for node in elements if node.get("parent") == "E1"}
        == {f"E{i}" for i in range(2, 15)}
        and (
            not website
            or (
                not website[0].get("parent")
                and len(website_edges) == 1
                and website_edges[0]["from"] == "M2"
                and website_edges[0]["to"] == "K1"
            )
        )
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True, help="Fresh full technical graph JSON")
    parser.add_argument(
        "--baseline-graph",
        type=Path,
        help="Original technical graph before the first release patch",
    )
    parser.add_argument(
        "--applied-receipts",
        type=Path,
        help="Private JSON list of original apply requests, receipts and readback versions",
    )
    parser.add_argument("--manager-root", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, help="Validate an already exported immutable bundle")
    parser.add_argument(
        "--text-updates", type=Path, help="Optional node/relation text updates JSON"
    )
    parser.add_argument(
        "--instruction-scope",
        action="append",
        metavar="ID",
        help="Refresh only this module's instruction; repeat for additional modules",
    )
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--blueprint", type=Path, default=REFERENCE)
    parser.add_argument("--refresh-templates", action="store_true")
    parser.add_argument("--check", action="store_true", help="Read-only exact artifact comparison")
    parser.add_argument(
        "--check-saved", action="store_true", help="Read-only saved instruction drift"
    )
    parser.add_argument("--patch-output", type=Path, help="Private preparation only; never applies")
    args = parser.parse_args(argv)
    if (args.check or args.check_saved) and (args.refresh_templates or args.patch_output):
        parser.error("Read-only checks do not write files")
    if bool(args.baseline_graph) != bool(args.applied_receipts):
        parser.error("--baseline-graph and --applied-receipts must be used together")
    for private_file in (args.patch_output, args.applied_receipts):
        if private_file and private_file.resolve().is_relative_to(ROOT):
            parser.error("Prepared patches and applied receipts must stay outside the repository")
    instruction_scope = set(args.instruction_scope) if args.instruction_scope is not None else None
    graph = json.loads(args.graph.read_text(encoding="utf-8"))
    baseline = (
        json.loads(args.baseline_graph.read_text(encoding="utf-8")) if args.baseline_graph else None
    )
    applied_receipts = (
        json.loads(args.applied_receipts.read_text(encoding="utf-8"))
        if args.applied_receipts
        else None
    )
    if args.applied_receipts and not isinstance(applied_receipts, list):
        parser.error("Applied receipts must be a JSON list")
    try:
        _validate(graph)
        if (
            instruction_scope is None or args.check or args.refresh_templates
        ) and not retained_graph_shape(graph):
            parser.error(
                "Expected retained core, E2–E14 children and optional M2→K1 website module"
            )
        bundle = json.loads(args.bundle.read_text(encoding="utf-8")) if args.bundle else None
        instructions = canonical_instructions(
            graph, args.manager_root, bundle, instruction_scope=instruction_scope
        )
        previous = json.loads(args.blueprint.read_text(encoding="utf-8"))
        updates = (
            json.loads(args.text_updates.read_text(encoding="utf-8")) if args.text_updates else None
        )
        if args.patch_output and isinstance(updates, dict) and updates.get("relation_endpoints"):
            if baseline is None:
                parser.error(
                    "Guarded relation patches require --baseline-graph and --applied-receipts"
                )
        result = prepare(
            graph,
            instructions,
            previous,
            updates,
            instruction_scope=instruction_scope,
            baseline_graph=baseline,
            applied_receipts=applied_receipts,
        )
    except (OSError, ServiceError, ValueError) as error:
        parser.error(str(error))
    if args.check:
        for field, path in (("template", args.template), ("blueprint", args.blueprint)):
            if json.loads(path.read_text(encoding="utf-8")) != result[field]:
                parser.error(f"Canonical {field} differs from prepared technical graph")
    if args.refresh_templates:
        for field, path in (("template", args.template), ("blueprint", args.blueprint)):
            path.write_text(
                json.dumps(result[field], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    if args.patch_output:
        output = args.patch_output.resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            parser.error("Prepared patch must use a new output file")
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(result["patch"], ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "ok": not (args.check_saved and result["patch"]["apply_requests"]),
                "offline_only": True,
                "nodes": len(graph["elements"]),
                "relations": len(graph["relations"]),
                "e1_children": sum(n.get("parent") == "E1" for n in graph["elements"]),
                "instruction_changes": sum(
                    "instruction" in p.get("element", {}) for p in result["patch"]["apply_requests"]
                ),
                "text_changes": len(result["patch"]["apply_requests"]),
                "changed_ids": [
                    (p.get("element") or p["relation"])["id"]
                    for p in result["patch"]["apply_requests"]
                ]
                if args.check_saved
                else [],
                "saved_matches": not bool(result["patch"]["apply_requests"])
                if args.check_saved
                else None,
                "geometry_preserved": True,
                "portable_status_records": False,
                "bundle_checked": bundle is not None,
                "source_revision": bundle["source_revision"] if bundle else None,
            },
            sort_keys=True,
        )
    )
    return int(args.check_saved and bool(result["patch"]["apply_requests"]))


if __name__ == "__main__":
    raise SystemExit(main())
