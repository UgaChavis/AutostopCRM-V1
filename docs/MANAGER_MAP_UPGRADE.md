# Manager map review and offline upgrade

For the current interface, see the [V7 visual baseline](manager-map-v7/README.md). The review below covers the earlier graph upgrade.

The reference is CRM 9b0f14e7 with Manager 21941a2532341e2536cc58a97d87e387127ebd6a.
The constructor displays system relationships. An arrow may describe information
used by the agent. It does not execute a workflow or establish provider availability.

## Review of the retained graph

The 48 IDs map to the 33 project documents and 15 automotive/research documents
in the sealed Manager catalog. A2 uses AGENTS.md. A5 fits the CRM field by using
a stable pointer to the full index. The Q1 and Q2 owner panels come from
the browser monitor and stay outside both portable artifacts.

| Modules | Links | What was checked |
|---|---|---|
| A1–A5, Q1–Q2 | L1, L2, L37, L38 | Instruction lookup, CLI and optional delegation. Removed stale counts. |
| B1–B4 | L3–L7 | Separate work and personal channels. Accepted work messages enter the client queue, including the owner's. Unknown senders wait for verification. |
| C2–C7 | L10, L11, L36 | CRM access through its connector and a distinct internal Store API. |
| D1–D5 | L12, L14–L16, L35 | Local MCP adapters, file lookup and persistence. D4 describes a task, with no dedicated generic MCP operation. |
| E1–E14, J1 | L17, L18, L20–L25, L31, L32 | Vehicle, catalog, fitment, market and public research handoffs. E6 and E11 can use J1. E10 provides Avito and Drom leads via separate operations. VIN research has separate access conditions. |
| F1–F5 | L19 | Store owns procurement access to ARMTEK. Store prices and offers require separate checks. |
| G1 | L26–L28 | Codex accesses automation controls via D1. CRM changes and permitted Telegram reports are task-specific. |
| H1, H2, I1, I2 | L29, L30, L33, L34 | Connected Instagram and mail operations require current account access. H1 and H2 share an upper lane with a direct L30 path clear of L36. |
| M1, M2, K1 | R1, R2, K1R1 | Manual assignment, acceptance and separate website release. |

IDs, hierarchy, endpoint pairs, direction, route modes and explicit anchors
are unchanged. The first revision (9c701159) used 19 crossings. Repositioning
groups and spreading the A2 terminals reduces this to five, including three
on internal E1 paths hidden in the overview. Two exposed crossings have room
for a bridge. The validator reports no route conflicts. The occupied width
ends at x=2250 instead of x=2830. The canvas still has room to expand.
This review checks contracts and the diagram. It does not exercise
external accounts or run provider operations.

## Rehearsal and recovery

Use a fresh **complete** graph including version and all fields. Keep it private
and outside the checkout. The offline command prints only IDs and field names.

```sh
python scripts/preview_manager_map_upgrade.py "$GRAPH"
python scripts/preview_manager_map_upgrade.py "$GRAPH" --private-output "$PRIVATE_PLAN"
python -m unittest tests.test_manager_map_upgrade
```

The script checks the catalog against the template and blueprint. The SHA-256
manifest records reviewed values from version 281 and the former template.
The additional `manager_structure_layout_v1.json` contains only the previous
coordinates, dimensions, paths and label positions from 9c701159. The same
command accepts either baseline and verifies manual routing for rollback.
An unrecognized instruction stays as a note. Changed endpoints, changed membership, conflicting custom fields or
invalid routes stop preparation. A second pass on the upgraded graph has
no changes. The script never contacts CRM.

The optional new private file contains reversible request bodies and may
contain private notes. Keep it out of logs, Git and attachments. For a future
authorized change, first make a complete CRM backup. Regenerate the plan from
a fresh read, inspect the changes and use the owner's existing
[preview and apply contract](agent/module_operations/manager_structure.md).
Confirm the preview preserves the saved state. Compare the entire returned
portable graph with the prepared graph, retaining status records. Apply once,
then verify the new version and read back all graph fields. After an uncertain
response, reconcile the original key before any further write.

The rollback body restores the initial portable graph at the expected successor
version. Use it only after confirming that the current graph is the exact result
of this change and that no intervening edits exist. Preview the rollback with
a separate key first. The service retains commissioning state and receipts,
and advances the version once more. A conflict requires a fresh comparison.
