"""Check or prepare canonical instruction refreshes offline; never calls the CRM API."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path

from manager_structure_template import DEFAULT_TEMPLATE, EDGE_FIELDS, NODE_FIELDS, REFERENCE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minimal_kanban.services.manager_structure import SCHEMA, _validate  # noqa: E402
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


def canonical_instructions(graph: dict, manager_root: Path, bundle: dict | None = None) -> dict:
    root = manager_root.resolve()
    instructions = {}
    for node in graph["elements"]:
        ident = node["id"]
        relative = (
            Path("AGENTS.md") if ident == "A2" else Path("docs/agent/modules") / f"{ident}.md"
        )
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Canonical instruction missing: {ident}")
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Canonical instruction empty: {ident}")
        instructions[ident] = A5_POINTER if ident == "A5" and len(text) > 30000 else text
        if len(instructions[ident]) > 30000:
            raise ValueError(f"Canonical instruction exceeds CRM limit: {ident}")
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
            if ident not in instructions or module["instruction_text"] != instructions[ident]:
                raise ValueError(f"Pinned bundle differs from canonical instruction: {ident}")
    return instructions


def _validated_text_updates(graph: dict, updates: dict | None) -> dict:
    updates = copy.deepcopy({} if updates is None else updates)
    if not isinstance(updates, dict) or set(updates) - {"elements", "relations"}:
        raise ValueError("Text updates must contain elements or relations")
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


def _patch_requests(
    graph: dict, template: dict, baseline_graph: dict | None = None
) -> tuple[list, list]:
    previews, changes = [], []
    version = graph["version"]
    missing = object()
    for field, singular in (("elements", "element"), ("relations", "relation")):
        original = {item["id"]: item for item in graph[field]}
        baseline = (
            {item["id"]: item for item in baseline_graph[field]}
            if baseline_graph is not None
            else {}
        )
        for item in template[field]:
            ident = item["id"]
            current = original[ident]
            changed = {
                key: value for key, value in item.items() if current.get(key, missing) != value
            }
            if not changed:
                continue
            if baseline_graph is not None:
                before = baseline.get(ident)
                if before is None:
                    raise ValueError(f"Target {ident} is missing from the baseline graph")
                guarded = (*changed, "from", "to") if field == "relations" else changed
                for key in guarded:
                    if current.get(key, missing) != before.get(key, missing):
                        raise ValueError(f"Target {ident}.{key} changed since the baseline graph")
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
) -> dict:
    """Copy only technical graph fields; owner receipts/status records stay private."""
    _validate(graph)
    if baseline_graph is not None:
        _validate(baseline_graph)
        baseline_version = baseline_graph.get("version")
        if type(baseline_version) is not int or not 0 <= baseline_version <= graph["version"]:
            raise ValueError("Baseline graph must have an original saved version")
    node_ids = {node["id"] for node in graph["elements"]}
    if set(instructions) != node_ids:
        raise ValueError("Canonical instructions must cover the exact node set")
    scoped_ids = node_ids if instruction_scope is None else instruction_scope
    if unknown_ids := scoped_ids - node_ids:
        raise ValueError(
            f"Instruction scope contains unknown modules: {', '.join(sorted(unknown_ids))}"
        )
    updates = _validated_text_updates(graph, text_updates)
    template = {
        "schema_version": SCHEMA,
        "canvas": copy.deepcopy(graph["canvas"]),
        "elements": [],
        "relations": [],
    }
    for field, allowed in (("elements", NODE_FIELDS), ("relations", EDGE_FIELDS)):
        for source in graph[field]:
            item = {key: copy.deepcopy(value) for key, value in source.items() if key in allowed}
            item.update(updates[field].get(item["id"], {}))
            if field == "elements" and item["id"] in scoped_ids:
                item["instruction"] = instructions[item["id"]]
            template[field].append(item)
    _validate(template)
    previews, changes = _patch_requests(graph, template, baseline_graph)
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
    if args.patch_output and args.patch_output.resolve().is_relative_to(ROOT):
        parser.error("Prepared patch must stay outside the repository")
    graph = json.loads(args.graph.read_text(encoding="utf-8"))
    baseline = (
        json.loads(args.baseline_graph.read_text(encoding="utf-8")) if args.baseline_graph else None
    )
    children = {n["id"] for n in graph["elements"] if n.get("parent") == "E1"}
    if not retained_graph_shape(graph):
        parser.error("Expected retained core, E2–E14 children and optional M2→K1 website module")
    bundle = json.loads(args.bundle.read_text(encoding="utf-8")) if args.bundle else None
    instructions = canonical_instructions(graph, args.manager_root, bundle)
    previous = json.loads(args.blueprint.read_text(encoding="utf-8"))
    updates = (
        json.loads(args.text_updates.read_text(encoding="utf-8")) if args.text_updates else None
    )
    instruction_scope = set(args.instruction_scope) if args.instruction_scope is not None else None
    try:
        result = prepare(
            graph,
            instructions,
            previous,
            updates,
            instruction_scope=instruction_scope,
            baseline_graph=baseline,
        )
    except ValueError as error:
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
        output.write_text(
            json.dumps(result["patch"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        output.chmod(0o600)
    print(
        json.dumps(
            {
                "ok": not (args.check_saved and result["patch"]["apply_requests"]),
                "offline_only": True,
                "nodes": len(graph["elements"]),
                "relations": len(graph["relations"]),
                "e1_children": len(children),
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
