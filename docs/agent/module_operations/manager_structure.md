# Manager structure constructor

## Open and edit

Open `/manager-structure` from the board button **Конструктор структуры
менеджера**. Any operator with a session can open a module and read its
instruction. Only the configured owner can save, create or remove modules and
relations. In clean view, clicking a module (or pressing Enter/Space) opens its
instruction. All 48 standard modules read their instructions from the pinned catalog.
E1–E14 and J1 also show operation cards. A differing CRM text is expandable
separately. Custom modules without a catalog entry use their saved CRM text.

Search by ID, title, description or protocol. Press Enter to center the first
match. Select a link to inspect its direction and protocol, or jump from
a module to its immediate links. Escape clears the inspection. The question
mark opens the legend. These actions cannot save editor drafts.
With the reading dialog open, Escape closes
the dialog and returns focus to the original module without moving the viewport.
The corner button switches to the editor; there the same click selects properties
and keeps drag, resize and connection editing. In clean view, the bottom corner
controls zoom in, zoom out and fit without changing the saved diagram. When the
canvas has keyboard focus, `+`/`-` zoom and `0` or Home fits the schema. Zooming
waits until an active drag finishes; release, cancellation or capture loss ends
the pointer gesture.

## Reading the map

**Вид** selects automatic detail or a fixed level. Automatic mode groups
children below 50%, shows structure from 50%, switches to working detail
at 80% and adds link counts at 120%. At phone overview scale a code stands
in for the title. Search by code or use **A2** to zoom to the agent.
Click the percentage for 100%. Drag the miniature to change the center.
The view settings, center, scale and collapsed groups are stored locally
under a session-specific key when Web Crypto and browser storage are
available. **Сбросить настройки** restores automatic detail and fits the map.

Open a group via its count or use **Структура** for the list of modules
and internal links. Numbered bundles open the original links. Inspecting a
link reveals its endpoints. The inspector shows direction and protocol,
and the arrow buttons revisit up to 50 selections in the current page.
Filters affect the view only. Opening a search result clears group and
status filters. The editor always uses the expanded source graph.

**Мониторинг** counts live sources separately from manual marks. Select
a total to highlight matching cards, or a row to go to its source.
In an instruction use the outline, search results, related modules and
expanded reading mode. Reading position is kept in memory for the session.

## Panoramic desktop view

On the standard map, a viewport at least 2000 CSS pixels wide with a
width-to-height ratio of 2 or more opens the panoramic overview automatically.
At 3440×1440 use **Вместить** to see the full map around A2. The E1 tools
are arranged in two columns. Select an object to open its details. Resize
the side panel using its divider and open instructions beside the map.

From 1280 CSS pixels, **Вид → Раскладка** lets you switch between the
automatic, original and panoramic layouts. Automatic mode keeps custom
positions and manual routes in their saved layout. An incompatible set
of nodes or endpoints always uses the original view. The projection is
local to the viewer. Editing uses the saved coordinates and routes.

Use Ctrl+K for search, A for the agent, F to fit, 1 for actual size,
Shift+F for fullscreen and M for the miniature. The miniature normally
hides when the map fits. During navigation on wide screens a cached
preview can replace the SVG until the gesture ends.

**Вид → Потоки** controls direction cues. In live mode a selected link
gets a brief indication of direction. Continuous live link motion requires
an active Qwen job reported by the monitor. Inspection repeats the
selected direction. Amber demo motion illustrates the topology only.
The rotating points in A2 are decorative. They speed up during a
confirmed Qwen job. The opening sequence runs once and stops on input.
During camera motion the hub and link pulses pause. The editor marks
the endpoint of an accepted connection preview until the gesture ends.

Choose **Без движения** to stop desktop effects. The browser remembers
this choice with the other view settings. The system reduced-motion
preference takes priority over every mode, including demo.

## Desktop activity and monitoring

On desktop, **Активность** shows up to 100 observations in the current
tab. Filter by Qwen or automations, toggle **Только ошибки** or select
a row to open its source. **Очистить** clears this tab's list. Reloading
can restore recent Qwen history. Switching operator clears the list.
The newest successful poll time in the panoramic toolbar is local to
the browser and displayed in Krasnoyarsk time. See **Мониторинг** for
individual source timestamps, manual marks and modules without telemetry.

The toolbar and cards reuse the existing polls. The Qwen branch is
restricted to diagram editors. Its totals are for today. A confirmed job
sends pulses towards Q2 and a new completion returns a short pulse to A2.
A busy model alone does not indicate delegation. The automation controller
reports state and totals. Detailed job and timer fields require management
access. Only an explicit running job counts as running. Observed changes
of last-run timestamps mark launches. Multiple launches between polls
may appear as one observation. The list is not a durable audit trail.

## Drafts and recovery

Changing a selected module, closing properties or creating another element asks
before discarding unsaved edits. **Отмена** explicitly discards the current draft.
A lost or incomplete save response keeps the original body and idempotency key;
**Проверить запись** reconciles that attempt instead of starting another write.
After an acknowledged save, a failed refresh retries only the read. Changing
sessions disables editing and keeps drafts separate; delayed replies or file
uploads cannot update another session's form. External deletion closes an
unchanged editor; a dirty draft keeps its earlier version and must be reconciled.
Fractional coordinates and anchors accepted by CRM can be edited in the form.

A failed automotive catalog load offers **Повторить загрузку**. Retrying is
explicit; authentication errors request a new CRM login. Removing the open module
closes and clears its dialog, and late catalog replies cannot restore it. Unrelated
graph changes keep the current reading focus and expanded technical details;
refreshing changed content does not take focus away after another user action.
Initial graph errors remain visible in clean view with retry or a CRM login link.
Replies from an older session or superseded read cannot revoke newer access.
A confirmed unchanged form has no new save to submit; choosing an automatic route
explicitly rebuilds it on save. Only the newest instruction file selection can
update the current form.

The source reference and Markdown links open in a separate tab. Relative links
resolve from the corresponding Manager document in GitHub at the catalog's exact
`source_revision`, including one percent-decoding pass and `file:line` links to
`#Lline`. A line suffix takes precedence over a heading fragment; ordinary heading
links keep their fragment. The instruction parser uses CommonMark with tables: inline, full reference,
collapsed and shortcut links, balanced labels/destinations and multiline
definitions follow the same visible-link rules as the Manager documentation
audit. A closed leading YAML block is metadata and creates no navigation. Code
literals and image alt text remain literal; raw HTML tokens and their attributes
are displayed through text nodes, so they cannot create elements or extra links.
Only allowed semantic tags are built with `createElement` and `textContent`.
Unsafe URL schemes stay text. Explicit HTTP/HTTPS links retain their external
destination. A custom module without a canonical source keeps relative links
as text because their document base is unknown.
The canonical source link for a saved CRM instruction does not assert that an
owner's custom instruction has the same text as that source document.

The browser parser is the locally packaged [markdown-it 15.0.2](https://github.com/markdown-it/markdown-it/tree/15.0.2)
UMD distribution, loaded through the same guarded source include assembler as
other CRM assets; no CDN or runtime parser download is used. Its immutable
[provenance manifest](../../../src/minimal_kanban/web_app_assets/source/markdown_it.provenance.json)
records the official tarball integrity, byte count and SHA-256
`635972b985228e8af9f0143647c68616b7a3bb09f6946e7e4a52e43dcf5e7be5`.
The [license notices](../../../src/minimal_kanban/web_app_assets/source/markdown_it.LICENSE)
retain the parser's MIT license, the licenses of all compiled dependencies and
the original Node URL-parser notice. Vendor bytes are unchanged; development
source maps are omitted. Future vendor updates must verify the checksum/notices,
CommonMark oracle cases and browser interactions before publication.

Set `AUTOSTOP_MANAGER_STRUCTURE_OWNER_LOGIN` to the owner CRM login. During
transition, the older `AUTOSTOP_TELEGRAM_BEHAVIOR_OWNER_LOGIN` setting is a
fallback. In the disposable local demonstration, the owner is `admin`.

The manual indicator is an editable display state (off, green, yellow or red).
Automation indicators, including G1 by default, show the last controller
response with the check time in Krasnoyarsk. Unknown data appears gray.
The browser checks the graph every five seconds using `known_version`,
automation every 15 seconds and the owner Qwen panel every two seconds.
Hidden tabs pause all three polls. Status updates keep the SVG intact.

Use **Проверить и показать маршрут** in the link editor to request a server
preview before saving. This does not advance the version or issue a receipt.
Editing the form invalidates the preview. Text-only changes send changed fields
and the ID without geometry. Codex reads module instructions as working context
through the Gateway; the diagram does not execute instructions automatically.

Automotive operation cards use a separate manual commissioning mark: red
`not_commissioned` (**Ещё не введена**), yellow `temporarily_unavailable`
(**Временно не работает**) or green `working` (**Работает нормально**). Only the
configured owner can choose and save it, including in clean view. Other operators
see the saved state. It does not probe or enable the provider, and does not prove
part fitment, stock or procurement. A missing record displays red without writing.

## Data and compatibility

The new schema is `autostopcrm.manager-structure.v1`, saved in
`manager_structure.json` beside the CRM state. When this file is absent and
the older `telegram_agent_behavior` setting contains a saved graph, the
constructor reads a compatible copy. The first save writes the new file. It
does not change or delete the older setting. An invalid older graph causes an
error rather than an empty replacement.

The necessary-data backup includes `manager_structure.json`. The explicit
restore helper restores the saved file or removes one absent from that backup;
it must never be used to overwrite newer working data automatically.

The root `tool_statuses` map stores stable tool IDs with server-created
`state`, `updated_at` and `updated_by`. Graph operations preserve it, complete
backup/restore returns it, and portable templates omit commissioning state.
Readonly catalog metadata and permissions are computed, not saved graph fields.
The bundled catalog pins the exact published Manager revision and content hash;
all canonical instruction text and tool cards come from that package. The browser
compares schema, content hash and source revision when refreshing its catalog.
Delayed graph responses cannot replace a newer version or a different session.
An unconfirmed status write keeps its original body and idempotency key until
exact receipt/readback reconciliation or a definite rejection; reopening the
modal in the same page retains that attempt and the unsaved choice.

An empty CRM has an empty constructor. The sample is a portable template in
`templates/manager_structure.json`, generated from CRM operations. The local
demo script restores that template into its own ignored data directory.

## Programmatic operations

Raw CRM Gateway capabilities:

- `api:/api/manager_structure`: read version, canvas, elements, relations and
  editor permission.
- `api:/api/manager_structure/tool_catalog`: authenticated readonly bundle,
  canonical Markdown, stable module/tool IDs, provider and invocation bindings.
- `api:/api/manager_structure/apply`: `upsert_element`,
  `upsert_relation`, `layout_element`, `layout_relation`, `remove_element`,
  `remove_relation`, `set_canvas`, `reroute`, `replace`, `set_tool_status` or
  `clear_tool_status`. Status operations pass
  `tool_status: {"operation_id":"partsapi.getArticles","state":"working"}`;
  clear omits state to restore the absence of a record. Send `expected_version`
  and a new `idempotency_key` for each new intended change. After an uncertain
  outcome, reconcile or replay the original body and key before creating another
  attempt. An upsert merges supplied fields with the existing element, so an
  instruction can be changed without replacing coordinates and style. For an
  existing node, `element` containing only `id` and any of `title`, `instruction`,
  `description`, or `lines` preserves all geometry and manual paths without reanchoring
  or rerouting. Like the existing instruction-only update, this can update text on
  a saved graph whose manual geometry has an existing conflict; it does not repair
  that conflict or accept new geometry. Structural validation, owner authorization,
  version and idempotency guards still apply. Creating a node or including any
  layout or other non-text field uses the normal route checks. The same
  preservation applies to an existing `upsert_relation` containing only `id` and
  `description`, `protocol`, or both. These relation fields are descriptive text;
  `label`, endpoints, route and layout fields continue to use normal route checks.
  Relation text updates also preserve existing manual-geometry conflicts without
  repairing or accepting new geometry. Raw writes perform a second read and compare
  the changed fields and version.

Status readback checks both the exact saved record and the digest of every
unrelated persisted field. Preview uses the same durable projection to prove
nonmutation; computed permission/catalog metadata does not affect this digest.
`replace` preserves exact supplied manual paths and never reroutes unrelated
relations. Supply already-valid anchors and endpoints for a code migration.

Relations expose their route controls in both the constructor and this API:

- `route_mode: "auto" | "manual"` selects generated or owner-specified geometry.
- `path` accepts absolute SVG `M`, `L`, `H`, `V`, `Q` and `C` commands. A manual
  path starts at the `from` card and ends at `to`; the service derives missing
  anchors from its endpoints or snaps it to the supplied anchors.
- `from_anchor` and `to_anchor` are `{ "side": "left|right|top|bottom",
  "offset": 0..1 }`, measured along that card edge. Moving or resizing either
  endpoint card moves the path endpoint and its adjacent curve control point;
  internal waypoints stay fixed. A move that blocks the route is rejected.
- `label_mode: "manual"` preserves `label_x` and `label_y` as canvas coordinates;
  `auto` lets the router place the ID label again.
- `direction` is `forward`, `reverse`, `both` or `none` and controls arrowheads.

Use `layout_relation` to ask CRM to route an automatic relation, and
`upsert_relation` to save an exact manual path, anchors, label position and
direction. The write readback compares the saved values. `set_canvas` can grow
the workspace without moving existing cards; pan, zoom and **Вместить** navigate
the canvas and fit the populated schema. Automatic routes avoid cards and
parallel overlaps, account for curved paths and crossing costs, and reject
blocked manual routes. On small position changes (up to 12 diagram units
per axis), the router first tries to slide unpinned orthogonal terminals on
the moved card. It keeps lanes and labels when clear. Resizes, affected
manual routes, pinned ports and blocked paths use the usual solver.

The screen and API read the same saved `manager_structure.json`. A compact MCP
summary may shorten large arrays; pass `allow_large_output: true` when the full
module and relation lists are needed. A `truncated_items` marker means that
summary is incomplete and is not evidence that a relation is absent.

The owner browser session or signed OAuth owner identity is required for
writes. Version conflicts and reused idempotency keys for different payloads
return 409. Removing a module with children or relations is rejected.

### Codex dialogue sequence

1. Discover the graph-read `api:/api/manager_structure` and owner-write
   `api:/api/manager_structure/apply` raw capabilities and their current schema
   hashes. Read the full graph with `allow_large_output: true`. Work by stable module and
   relation IDs, semantic fields, hierarchy and cardinal anchors; CRM owns geometry.
2. Send a narrow change with `preview: true`, current `expected_version` and a
   fresh request key. The Gateway verifies that the entire saved snapshot stayed
   unchanged. Preserve the returned draft separately from the saved graph.
3. Save the change with another fresh request key and the current version.
   Retry an uncertain write with its original key; on 409 read again before editing.
4. Read the complete snapshot again and compare the accepted fields, version,
   paths and label coordinates. The open screen polls every five seconds while
   retaining its viewport and unsaved property text.

`operation: "reroute"` recalculates the current saved graph atomically without
changing cards, instructions, IDs, hierarchy, directions or label visibility.
Its preview and write return `routes` and `labels` maps keyed by relation ID.
The write verifier compares both maps with a fresh read. Back up the full private
snapshot before a production reroute; use version guards for any later restore.

Automatic routes reserve 12 canvas units around cards, enter normally through
straight 16-unit terminal segments, and separate parallel runs by 16 units.
Short facing connections may be straight with a smaller terminal length.
Deterministic A* uses length plus 24 per bend and 96 per crossing. A narrow layout
has a two-second calculation budget; a full reroute has fifteen seconds. Failure
names the relation and saves no partial graph. Manual SVG geometry remains supported.
Visible automatic ID labels sit on a free straight section of their own wire;
other wires avoid their rectangles. An impossible visible label is an explicit
routing error. Full relation names appear beside the ID on hover, focus or selection.

`python scripts/manager_structure_template.py export --url URL` writes an
inspectable JSON template using a fresh API read. The `restore` command
restores it and performs an exact readback. Use
`AUTOSTOP_MANAGER_STRUCTURE_SESSION` for the owner session token. Restore
refuses to replace a nonempty diagram without `--replace-existing`.

`scripts/sync_manager_structure_instructions.py` is an offline preparation and
checking route. It copies the retained technical graph (48 nodes, 38 relations,
thirteen E1 children E2–E14), replaces instruction text from canonical Manager
docs and keeps geometry/styles exactly. A2 reads `AGENTS.md`; A5 uses a stable
canonical pointer if its full catalog exceeds the instruction limit. Portable
artifacts exclude owner receipts and commissioning records. Pass `--bundle`
to require exact module-text parity with the already exported immutable bundle.
`--check` performs read-only artifact comparison; `--check-saved` checks stored
instruction drift and returns changed IDs with a nonzero exit status.
`--refresh-templates` writes
only the selected repository template and blueprint. `--patch-output` prepares
private preview/write bodies outside the repository and never invokes an API.
Before a later authorized application, read the complete live graph again and
regenerate the patch against its current version. Text-only refresh leaves any old L30/L36
conflict untouched. The updated template resolves it. See the separate
[offline upgrade and recovery](../../MANAGER_MAP_UPGRADE.md).

### Coordinated documentation publication

Commit and publish the Manager documentation first. From that clean producer,
run `scripts/export-automotive-tools.py --revision EXACT_MANAGER_SHA --output PATH`
with its Manager Python. It exports a Git snapshot of that exact commit; it does
not export dirty files. Copy the output only into the selected CRM source
`src/minimal_kanban/web_app_assets/source/automotive_tool_catalog.json`.
Validate it with `scripts/check_automotive_tool_catalog.py
--expected-source-revision EXACT_MANAGER_SHA`; a sealed snapshot carrying
`REVISION` additionally permits `--manager-root PATH --manager-python PYTHON` to
check every referenced instruction and the complete registry/schema producer.
Use the offline instruction-refresh helper for the portable template/blueprint.

A GitHub publication leaves the installed catalog and live graph on their
existing revision. Follow the [operations runbook](../../OPERATIONS_RUNBOOK.md)
for a later explicitly authorized offline maintenance window. After that update,
reread the full live graph, prepare fresh instruction-only preview/apply requests
against its current version, and verify instructions and catalog pin together.
Keep geometry, manual paths and commissioning records intact.

## Local demonstration

```powershell
python scripts/run_manager_structure_demo.py
```

The script starts a synthetic CRM on port 42991 by default. Sign in through the
root page as `admin / admin` and open `/manager-structure`. Its data persists
under ignored `output/manager-structure-demo`. The `--build-reference`
option builds the current sample on an empty stand through one API operation
per module and relation, then exports the template. It refuses an occupied
diagram.

## Qwen monitor

In clean view the owner sees Q1 and Q2 above A2. Both open the live panel.
They follow the Codex node and stay outside diagram edits, exports and history.
The host unit `scripts/qwen-monitor.service` runs the reviewed `scripts/qwen_monitor.py`
installed at `/usr/local/libexec/autostop/qwen_monitor.py`. It observes the local
relay and slot without acquiring a lock. It publishes a group-readable file
in the scheduler runtime directory. No task text, output or customer data is
collected. Stopping the monitor leaves Qwen running. The panel drops stale data
after ten seconds. Counts use the completion day in Krasnoyarsk and exclude
declined runs from errors. GPU readings are machine-wide.

## Editing and local history

Select a card in the editor to navigate its six property sections. The tabs
scroll one form so invalid fields remain reachable. **Инструкции** opens the
pinned Manager text on demand. The CRM text below it belongs to the card.
Editing it leaves the Manager source untouched. **Оформление** includes the
icon picker. **Связи** opens incident relations. The save and cancel buttons
stay at the bottom of the panel. Switching to clean view and back retains
the draft, including on a phone.

For a group, hold Shift or Ctrl while selecting cards, or enable **Выделить**
and drag a rectangle on empty canvas around the complete cards. Drag a selected
card to move the group, or use arrow keys outside text fields. Shift with an
arrow moves ten units. **Сетка** snaps drags to ten units. Guides show aligned
edges and centers. The group bar offers edge and center alignment, equal gaps
for three or more independent cards, and duplication. Moving a parent also
moves its children.

Right-click a card to open its properties, change the selection, copy or
duplicate it. Right-click the canvas to paste at that point. Ctrl+C, Ctrl+V
and Ctrl+D use a page-local selection and clipboard. Copies get fresh IDs,
keep internal links, and omit monitoring assignments and service bindings.
The overlay previews the proposed layout. **Применить** saves it, and
**Отмена** discards it.

The owner browser requests a validated group preview with operation
`replace`, `preview: true` and `layout_batch: true`. The final request uses
ordinary `replace` with the previewed portable fields, the same expected version
and a new idempotency key. The server keeps operational marks and receipts
outside that projection. A conflict requires a fresh read and preview.

Ctrl+Z and Ctrl+Shift+Z outside inputs undo and redo confirmed structural
changes. The browser keeps up to 50 operations in memory after receipt and
readback. Undo and redo run through preview, version checks and readback as
well. Another writer changing the map, a session change or a page reload
resets the history. Operational tool marks remain independent.
