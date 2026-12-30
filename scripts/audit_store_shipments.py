"""Offline reconciliation of projected CRM cards and Store shipments. Never mutate either side."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

RESERVED = {"UNDER_REVIEW", "VERIFIED", "IN_PROGRESS", "IN_TRANSIT", "READY"}
KEY = r"[a-zA-Z0-9_-]{1,80}"
REFERENCE = re.compile(
    rf"\[repair-store ({KEY}) ([0-9]{{1,12}}) ({KEY}) ({KEY}) ({KEY}(?:,{KEY})*)\]"
)
STANDALONE = "[standalone-store]"


def _index(rows: list) -> dict:
    if not isinstance(rows, list):
        raise ValueError
    result = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError
        result[key] = row
    return result


def _totals(rows) -> Counter:
    totals = Counter()
    for row in rows:
        if not row["partId"] or type(row["qty"]) is not int or row["qty"] <= 0:
            raise ValueError
        totals[row["partId"]] += row["qty"]
    return totals


def _check_link(match, cards, items, movements, claims):
    card_id, number, row_id, item_id, ids = match.groups()
    claims.append(("row", card_id, row_id))
    claims.append(("item", item_id))
    move_ids = ids.split(",")
    if len(set(move_ids)) != len(move_ids):
        return "ambiguous"
    claims.extend(("movement", mid) for mid in move_ids)
    order = cards.get(card_id, {}).get("repair_order") or {}
    if order.get("number") != number:
        return "missing_repair_order"
    matches = [row for row in order["materials"] if row.get("id") == row_id]
    if len(matches) != 1:
        return "ambiguous" if matches else "missing_material"
    row = matches[0]
    if row["inventory_movement_id"] or row["inventory_item_id"]:
        return "possible_double_issue"
    item = items.get(item_id)
    if item is None or any(mid not in movements for mid in move_ids):
        return "wrong_item_or_movement"
    actual = _totals(movements[mid] for mid in move_ids)
    if actual != _totals([item]):
        return "wrong_part_or_quantity"
    try:
        qty = Decimal(str(row["quantity"]).replace(",", "."))
    except InvalidOperation:
        return "invalid_material_quantity"
    if not qty.is_finite() or qty != item["qty"]:
        return "wrong_part_or_quantity"
    return None


def _check_shipment(operation, movements, orders, cards, claims, review):
    # A second completed shipment is a conflict even if its totals fail validation.
    order_id = operation.get("orderId")
    if order_id:
        claims.append(("order", order_id))
    issued = _totals(movements.values())
    if not issued or _totals(operation["items"]) != issued:
        return "missing_or_inconsistent_movements"
    items = {}
    if order_id:
        order = orders.get(order_id)
        if not order or order["status"] != "COMPLETED":
            return "missing_or_inactive_order"
        items = _index([row for row in order["items"] if row["source"] == "local"])
        if _totals(items.values()) != issued:
            return "inconsistent_sale"
    # Store may copy a buyer's order comment onto the shipment draft.
    # Require an independent staff check bound to the completed FIFO issue.
    lines = [line.strip() for line in (operation.get("comment") or "").splitlines()]
    links = [line for line in lines if line.startswith(("[repair-store", "[standalone-store"))]
    if not links:
        return "unclassified"
    if (
        not isinstance(review, dict)
        or review.get("markers") != links
        or not isinstance(review.get("movementIds"), list)
        or Counter(review["movementIds"]) != Counter(movements.keys())
    ):
        return "unverified_reference"
    if links == [STANDALONE]:
        return "standalone"
    # Check every reviewed line so a malformed marker cannot hide another claim.
    problem = None
    for link in links:
        match = REFERENCE.fullmatch(link)
        if match is None:
            problem = "invalid_reference"
            continue
        issue = _check_link(match, cards, items, movements, claims)
        problem = problem or issue
    if problem:
        return problem
    if {claim[1] for claim in claims if claim[0] == "movement"} != movements.keys():
        return "unclassified_remainder"
    return "linked"


def audit(data: dict) -> dict:
    """Use 1-based positions in the supplied arrays, never customer fields or document IDs."""
    cards = _index(data["cards"])
    orders = _index(data["orders"])
    operations = _index(data["operations"])
    movements = _index(data["movements"])
    by_operation = defaultdict(dict)
    rows = []
    for index, movement in enumerate(movements.values(), 1):
        if movement["movementType"] != "SHIPMENT":
            continue
        key = movement.get("operationId")
        operation = operations.get(key)
        if not operation or operation["kind"] != "SHIPMENT" or operation["status"] != "COMPLETED":
            rows.append({"movement": index, "status": "missing_or_inactive_shipment"})
            continue
        by_operation[key][movement["id"]] = movement

    owners = defaultdict(list)
    for index, operation in enumerate(operations.values(), 1):
        if operation["kind"] != "SHIPMENT" or operation["status"] != "COMPLETED":
            continue
        claims = []
        review = data.get("staffReviews", {}).get(operation["id"])
        status = _check_shipment(
            operation, by_operation[operation["id"]], orders, cards, claims, review
        )
        row = {"operation": index, "status": status}
        rows.append(row)
        for claim in claims:
            owners[claim].append(row)
    for references in owners.values():
        if len(references) > 1:
            for row in references:
                row["duplicate_reference"] = True
                if row["status"] in {"linked", "standalone"}:
                    row["status"] = "ambiguous"

    # Reservations have no physical issue. Count local order lines separately.
    reserved = sum(
        1
        for order in orders.values()
        if order["status"] in RESERVED and not order.get("archivedAt")
        for line in order["items"]
        if line["source"] == "local" and line["partId"]
    )
    return {
        "reserved_lines": reserved,
        "counts": dict(Counter(row["status"] for row in rows)),
        "review": [row for row in rows if row["status"] not in {"linked", "standalone"}],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projection", type=Path, help="Local de-identified JSON projection")
    args = parser.parse_args()
    try:
        result = audit(json.loads(args.projection.read_bytes()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        parser.error("Cannot read a complete, unambiguous shipment projection")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
