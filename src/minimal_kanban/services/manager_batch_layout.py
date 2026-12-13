"""Preview compound moves and copied subgraphs without rerouting unrelated links."""

from __future__ import annotations

from time import monotonic

from .errors import ServiceError
from .manager_structure_routing import (
    RouteUnavailable,
    RoutingTimeout,
    _anchor_from_point,
    _anchor_point,
    _format,
    _label_box,
    _parse_svg_path,
    _points_from_path,
    _ports_for,
    _reanchor_path,
    _route_endpoints,
    _route_pass,
    _segment_through_box,
    _segments,
    route_conflicts,
)


def _overlap(a, b):
    return a[0] < b[2] and a[1] < b[3] and a[2] > b[0] and a[3] > b[1]


def _bounds(n):
    return n["x"], n["y"], n["x"] + n["width"], n["y"] + n["height"]


def _translate(path, dx, dy):
    (x, y), segments = _parse_svg_path(path)
    output = [f"M{_format(x + dx)} {_format(y + dy)}"]
    for segment in segments:
        command = segment["command"]
        offsets = (dy,) if command == "V" else (dx, dy)
        output.append(
            command
            + " ".join(
                _format(v + offsets[i % len(offsets)]) for i, v in enumerate(segment["values"])
            )
        )
    return " ".join(output)


def _move_edge(edge, nodes, prior, shifts):
    """Return True for an auto link whose endpoints did not translate together."""
    source, target = edge["from"], edge["to"]
    start_delta, end_delta = shifts.get(source, (0, 0)), shifts.get(target, (0, 0))
    if start_delta == end_delta:
        if start_delta != (0, 0):
            edge["path"] = _translate(edge["path"], *start_delta)
            edge["label_x"] += start_delta[0]
            edge["label_y"] += start_delta[1]
        return False
    if edge.get("route_mode") != "manual":
        return True
    points = []
    for key, point in zip(("from", "to"), _route_endpoints(edge["path"])):
        ident = edge[key]
        anchor = edge.get(key + "_anchor") or _anchor_from_point(prior[ident], point)
        points.append(_anchor_point(nodes[ident], anchor))
    edge["path"] = _reanchor_path(edge["path"], *points)
    return False


def preview_batch(graph, previous):
    """Accept translations and additions. Check collisions before any expensive routing."""
    deadline = monotonic() + 3
    nodes = {n["id"]: n for n in graph["elements"]}
    prior = {n["id"]: n for n in previous["elements"]}
    old_edges = {e["id"]: e for e in previous["relations"]}
    moved = {k for k, n in nodes.items() if n != prior.get(k)}
    if not prior.keys() <= nodes.keys() or not old_edges.keys() <= {
        e["id"] for e in graph["relations"]
    }:
        raise ServiceError(
            "manager_batch_removed",
            "Групповая правка не удаляет модули или связи.",
            status_code=422,
        )
    shifts = {}
    for key in sorted(moved):
        node = nodes[key]
        if key in prior:
            old = prior[key]
            if {**old, "x": node["x"], "y": node["y"]} != node:
                raise ServiceError(
                    "manager_batch_edit", f"Проверьте свойства модуля {key}.", status_code=422
                )
            shifts[key] = node["x"] - old["x"], node["y"] - old["y"]
        for other in nodes.values():
            if other["id"] in (node.get("parent"), key) or other.get("parent") == key:
                continue
            if _overlap(_bounds(node), _bounds(other)):
                raise ServiceError(
                    "manager_batch_overlap",
                    f"Модули {key} и {other['id']} пересекаются. Разнесите карточки.",
                    status_code=422,
                )
    retained = {}
    for edge in graph["relations"]:
        key = edge["id"]
        if monotonic() > deadline:
            raise RoutingTimeout(key)
        if key in old_edges:
            if edge != old_edges[key]:
                raise ServiceError(
                    "manager_batch_edit", f"Проверьте свойства связи {key}.", status_code=422
                )
            if _move_edge(edge, nodes, prior, shifts):
                continue
        points = _points_from_path(edge["path"])
        if not points:
            raise RouteUnavailable(key)
        source, target = nodes[edge["from"]], nodes[edge["to"]]
        excluded = {source["id"], target["id"], source.get("parent"), target.get("parent")}
        # Within a nested group, internal lines sit behind that group's own cards.
        group = source.get("parent") or source["id"]
        internal = group == (target.get("parent") or target["id"])
        changed = key not in old_edges or source["id"] in moved or target["id"] in moved
        obstacles = nodes.keys() if changed else moved
        obstacle = any(
            (not internal or nodes[k].get("parent") != group)
            and any(_segment_through_box(seg, _bounds(nodes[k])) for seg in _segments(points))
            for k in obstacles - excluded
        )
        label_blocked = (
            edge.get("show_label", True)
            and not edge.get("auto_hidden_label")
            and any(_overlap(_label_box(edge), _bounds(nodes[k])) for k in obstacles)
        )
        if obstacle or label_blocked:
            if (
                edge.get("route_mode") == "manual"
                or label_blocked
                and edge.get("label_mode") == "manual"
            ):
                raise RouteUnavailable(key)
            continue
        retained[key] = points
    if len(retained) < len(graph["relations"]):
        edges = sorted(graph["relations"], key=lambda e: (e["id"] not in retained, e["id"]))
        assigned, preferred = _ports_for(nodes, edges)
        _route_pass(graph, edges, assigned, preferred, deadline, retained, keep_labels=True)
    if conflicts := route_conflicts(graph, deadline=deadline):
        a, b = conflicts[0]
        raise ServiceError(
            "manager_batch_conflict", f"Связи {a} и {b} пересекаются без зазора.", status_code=422
        )
