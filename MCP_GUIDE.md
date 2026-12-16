# AutoStop CRM MCP Guide

## Purpose

M1 editorial work uses `agent_board_workflow(operation="cleanup_card")` with
`payload.content_only=true` and a fresh card `expected_updated_at`. The named
workflow forwards its outer `idempotency_key` to the atomic editorial service;
the raw `cleanup_card` tool requires that key explicitly. See the precise
[content-only patch contract](API_GUIDE.md#director-editorial-changes), including
existing repair row names and the separately revision-bound linked vehicle.
Independent readback remains required after apply. Financial and lifecycle
operations keep their own explicit owner authorization and native contracts.

The public Gateway v2 is a compact decision surface, not a script. It exposes
exactly 24 tools for 46 CRM workflow operations. Use whichever relevant
CRM, Store, or sanctioned conversation context best clarifies the request;
there is no mandatory bootstrap, read, contract, dry-run, or response order.
A VIN, article, photo, part name, or short reply can justify a bounded quote
lookup when its available context is sufficient.

## Endpoint And Authentication

- Production endpoint: `https://crm.autostopcrm.ru/mcp`.
- Public anonymous writes must remain blocked; anonymous reads are blocked too.
- ChatGPT/Codex uses owner-approved OAuth 2.1 with authorization code, PKCE,
  explicit administrator approval, scope/audience checks, and rotating refresh
  tokens. See [connector setup](CHATGPT_CONNECTOR_SETUP.md).
- `MINIMAL_KANBAN_MCP_ALLOWED_HOSTS` and
  `MINIMAL_KANBAN_MCP_ALLOWED_ORIGINS` are explicit transport allowlists, not
  permissive fallbacks.

Non-loopback MCP listeners and configured public or tunnel URLs require a strong
MCP bearer token before server initialization, including a loopback listener
published through a tunnel. An API credential does not satisfy this requirement.
Desktop and embedded MCP clients receive their owned API instance's configured
or private runtime credential. External API connections retain their explicitly
configured credential; runtime credentials are never saved in settings.
Owner consent closes its temporary operator login session before approval;
failed session cleanup denies consent.

## Public Gateway Surface

Document workflows use the same v2 money policy and guarded act snapshots as the
browser, Windows client and API. Inspect `money_validation` in previews and
export metadata; `qa_passed` is false for a financial/tax mismatch or invalid
document validation. A monetary error blocks PDF/native print with
`document_money_validation_failed` (HTTP 422). Missing tax status requires an
explicit order or saved effective print-profile value. Linked acts default to
`order_cashless`; `order_cash` and `manual_net` must be issued separately from an
invoice package. V1 or stale saved acts require explicit recalculation and guarded
save; do not repair orders/payments to make a printout pass. See the
[document contract](API_GUIDE.md#repair-orders-and-documents) for formatting, modes and migration.
For a stale v2 act or v1 upgrade, first preview the proposed recalculation and
copy its `calculation_fingerprint` into `accepted_calculation_fingerprint`.
Include this field in both the guarded dry-run and apply payloads so the native
dry-run proof covers the same accepted calculation. Projected totals and tax
are returned under `dry_run.projected_totals` and `projected_tax_context`.
Missing/outdated acceptance returns `completion_act_recalculation_required`
(HTTP 409); the saved snapshot remains the current draft until acceptance.

CRM inventory mutations (save, replenish, write-off and return) and shared
file uploads/deletions have no preview. The two named workflows reject
`mode="dry_run"` or mode flags in their payload with `preview_not_supported`
before starting a run or calling a writer. Omitted mode still applies for legacy
clients. Read the exact target first and use top-level `mode="apply"` only for
an authorized change. Never retry a rejected preview as a write. Store, board,
finance, dashboard and completion act operations retain their own contracts.

For named workflows send the mode as a top-level argument. Unrecognized
`mode`, `apply_mode` or `dry_run` fields can never request a preview by
implication. The MCP server rejects undeclared mode flags before dispatch.
In particular, omit mode flags from finance and Store changes. The virtual
finance audit fix has its own boolean `dry_run` field. To preview a future fix
use workflow `mode="dry_run"` with the exact future payload, including native
`dry_run=false`. The preview signs the payload without calling the fix.
An explicit workflow apply cannot override a native request for preview. Manager board operations accept matching mode
aliases in their supported payloads. Use only `mode` for content-only cleanup.
Check the exact tool schema before sending raw requests.

Full replacements through `replace_repair_order_works` and
`replace_repair_order_materials` require the exact current `expected_updated_at`.

The public 24-tool surface contains these stable names:

- Context and discovery: `agent_bootstrap`, `agent_search`,
  `agent_entity_context`, `agent_board_digest`, `get_connector_identity`,
  `get_runtime_status`, `ping_connector`, `discover_raw_capabilities`, and
  `get_raw_capability_schema`.
- Workflow choice and progress: `start_workflow`, `workflow_transition`,
  `workflow_checkpoint`, `workflow_status`, `workflow_resume`,
  `workflow_wait_for_external`, `workflow_cancel`,
  `complete_external_step`, and `list_agent_workflows`.
- Business workflow entrypoints: `agent_board_workflow`,
  `agent_document_workflow`, `agent_finance_workflow`,
  `agent_inventory_workflow`, `prepare_action_contract`, and
  `call_raw_capability`.

For CRM, `agent_board_digest` uses the numeric cursor as an offset in the
current board order. Follow `page.next_cursor` until `page.has_more` is false.
An edit between reads can move a card to another page. When an older API
ignores offsets the Gateway slices a complete legacy read for later pages.
This does not affect Store cursors or acknowledgements.

`agent_bootstrap` defaults to `include_store_context=false`: CRM context and
unfinished technical operations remain available without reading Store, even
when `query` or `intent` is supplied. Store access requires separate permission
for the current case. Only after that permission, explicitly set
`include_store_context=true` to add the two bounded Store searches; a query,
intent or available Store capability does not provide that permission.
The legacy `null` value remains accepted and also keeps bootstrap CRM-only.

`get_runtime_status` is also CRM-only by default. Its optional
`include_store_context=true` performs a live Store check only after separate
permission; an unavailable Store then degrades that explicit check without
turning CRM health into failure. The diagnostic response can have `ok: true`
and `status: degraded` when CRM health or board context cannot be confirmed,
or CRM is in maintenance mode. Optional bootstrap reads return structured
`degraded` results on transport failures. Card samples are limited by the backend
before serialization; a supplied query uses the existing bounded CRM search.

A `call_raw_capability` create-card attempt whose response is lost remains
`compensating`, with `outcome_uncertain` and `readback_required` metadata. Inspect
the original workflow and reconcile the exact request before any retry. Keep the
original idempotency key; changing it is not recovery. This does not claim
backend exactly-once creation after an unobservable transport outcome.

`agent_search(entity="client")` and the raw `search_clients`/`list_clients`
tools use dedicated read-only API routes. Vehicle IDs in `vehicles_preview`
come from the saved client profile. A `related_card_candidates` entry marked
`client_relation=unverified` is a text match, not a confirmed relationship;
card-derived vehicle fields are marked `vehicle_relation=unverified`. An older
backend without the dedicated routes returns an error instead of using a
potentially mutating fallback.

Card searches through `agent_search(entity="card")` and `search_cards` read
from a detached board snapshot. They never apply state repairs or publish
change-feed events. A matching card with an ambiguous stored identity produces
a controlled state error. Search ranking and operator visibility still apply.

Use only enough calls to establish the target and perform the useful next step.
A workflow can be helpful for an auditable multi-step task, but is not required
for simple context, analysis, or a normal customer reply.

For a customer request, distinguish price interest, consent to a preliminary
request, a parts order and a service appointment. Bind consent to the actual
proposed action in the client process before a CRM write. A staff member's
manual Telegram reply supplies conversation context, not customer consent or
proof of a CRM write. A preliminary proposal needs only the fields required by
the chosen operation; a complete vehicle dossier is not a prerequisite.

Reuse the exact saved client, vehicle and existing card IDs. A text match or
`related_card_candidates` entry never establishes those links. The existing
`link_card_to_client` capability requires both current card and client revisions;
its independent readback verifies the card link and that the chosen vehicle
belongs exactly once to that client. Creation readback also compares the saved
vehicle profile. The shared service resolves a unique `CV-*` short alias before
mutation and stores the canonical full vehicle ID. An ambiguous alias returns
`client_vehicle_ambiguous` (409) without changing the card, client or history;
use the full saved ID to distinguish vehicles that share an alias. Readback
compares a permitted short alias against that independently resolved full ID.
Preserve prior history and unrelated fields. Reuse the original
idempotency key after an uncertain result and inspect `workflow_status` and the
exact object before any retry; do not create a replacement card to bypass it.
When links are ambiguous, stop the dependent write and prepare a human handoff
while continuing the useful consultation. Record the request, vehicle, items or
work, agreed conditions, remaining checks and next step in the card. Only a
verified handoff result supports telling the client that the request was passed
to a colleague; prepared, sent and delivered are separate states. The Manager
client process owns this sequence and uses the existing CRM handoff flow.

`python -B scripts/check_client_handoff.py --manager-root /path/to/AutostopManager` runs
four optional local cross-repository rehearsals with the existing development
and Telegram test dependencies (POSIX/root fixture profile). It consumes the
Manager's synthetic client proposals, then executes actual CardService/Gateway
handlers and private Unix Telegram RPC: exact preliminary-consent handoff,
lost CRM response with idempotent retry and no false confirmation, automatic
failed-turn recovery after a persisted CRM write with a lost response, and
customer text/table/one-page PDF/reference JPEG output with media-failure handling.
The failed-turn case drives the actual dispatcher through a private mock
app-server: native terminal proof must leave the original request in review,
direct defer must reject it, and new input must not create a replacement job.
TCP, UDP and DNS are blocked; business storage and media stay temporary. The
JSON result reports the Manager HEAD and whether its worktree was dirty.
Model decisions remain controlled fixture inputs. This does not attest live
delivery, arbitrary future model output, visual/OCR correctness or part fitment.
No second CRM write is attempted in the failed-turn case; it verifies the
recovery boundary, rather than demonstrating a duplicate business operation.
Use an existing Python environment with both repositories' test dependencies,
including `pytest`, `websockets`, `telethon` and `av`. When the CRM test Python
needs additional Manager dependencies from an existing environment, set the
three paths below to the intended environments and exact checkout, then run
from the CRM source root:

```sh
PYTHONSAFEPATH=1 PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$MANAGER_TEST_SITE_PACKAGES" \
"$CRM_TEST_PYTHON" -B scripts/check_client_handoff.py \
  --manager-root "$MANAGER_ROOT"
```

Do not add `-I` to this variant: Python would ignore the supplied `PYTHONPATH`.
The harness explicitly imports both source roots and blocks network access.

## Telegram behavior diagram edits

The diagram at `/telegram-agent-behavior` is a shared CRM record, not executable
Telegram-agent configuration. Read it with `api:/api/get_telegram_agent_behavior`;
the response contains the graph, its numeric revision, and the last 20 save
summaries, without customer cards. Use `allow_large_output=true` when the full
graph exceeds the Gateway's compact response limit.

Codex edits this record through the hidden
`api:/api/patch_telegram_agent_behavior` capability exposed by the existing
`call_raw_capability` tool. Discover its current schema and hash first. A patch
contains `expected_revision`, an `idempotency_key`, and one to 50 ordered
operations: `add_element` with `element`, `update_element` with `id` and
`changes`, `delete_element` with `id`, the equivalent three `*_relation`
operations, or `resize_canvas` with `width` and `height`. The Gateway key and
patch key identify the same write. The server validates the resulting graph and
returns `409` for a stale revision; reread and reconcile before retrying.

Only a trusted Gateway call with a verified signed OAuth subject matching
`AUTOSTOP_TELEGRAM_BEHAVIOR_OWNER_LOGIN` may patch. A static service token or
caller-supplied `actor_name` cannot acquire this permission. After a successful
patch, reread the graph and exact affected IDs/revision. Browser edits by the
owner continue to use the existing full-graph save; both clients share one
revision and recent-change history. Content edits need no Git or server release.

### Manager structure through raw capabilities

The virtual capabilities `api:/api/manager_structure` (graph read),
`api:/api/manager_structure/tool_catalog` (authenticated catalog read) and
`api:/api/manager_structure/apply` (owner write) expose the same constructor
service as the CRM browser. Both reads accept empty `arguments: {}`. Discover
each exact name, inspect its schema and hash, then call `call_raw_capability`.
For writes, provide `expected_version`
from the read, an `idempotency_key` for the outer raw call, and the operation
arguments described in [the API guide](API_GUIDE.md#manager-structure-constructor).
The Gateway binds the inner API key to the outer key and verifies the result
with a fresh diagram read. Reread the diagram after each write before using
the next version. This tool stores instructions; no agent workflow consumes
their text.

For geometry or endpoint changes, use `layout_element` or `layout_relation`.
The CRM calculates the saved paths; reread the accepted geometry because the
requested position may be adjusted. The Gateway compares `accepted_element`
and every calculated `routes` path with the persisted diagram.

## Finance Reads

`list_cashboxes`, `get_cashbox`, `get_cash_journal`, and `get_repair_order`
are read-only. Omit `mode`, or pass `mode="dry_run"` to make the non-mutating
intent explicit; both execute the real read. A finance read never returns or
accepts a preview proof, and `mode="apply"` is invalid. Finance writes retain
their preview-and-proof guard.

For `record_repair_order_payment`, `allow_overpayment` must be a JSON boolean
when supplied. Only literal `true` allows an amount above the confirmed debt;
omission and `false` keep the debt guard. Strings, numbers, objects and null
are rejected before any workflow or payment write, including legacy calls
without `mode`. Finance permissions, exact revisions and readback still apply.

## Store Boundary And Quote Context

Store adapter remains internal. `store_owner_capabilities` and `store_owner_api`
are mounted owner capabilities behind the public 24-tool surface; callers use
the named Gateway workflows. The generic `store_owner_api` transport is an
internal dependency and is excluded from public raw discovery and execution.
Customer estimate operations use `agent_inventory_workflow` with
`operation="store_quote_conductor"`; its typed phases preserve the underlying
revision, idempotency and action-proof checks for Store writes.

Bounded Store discovery can provide relevant context across `store_part`,
`store_quote_request`, `store_sourcing_offer`, `store_order`,
`store_marketplace_listing`, `store_batch`, `store_warehouse_operation`, and
`store_state`. It supplements CRM context; it does not replace judgment or make
a fixed sales script.

Store management operations are `assign_quote_request`,
`update_quote_request_comment`, `add_quote_request_note`,
`set_quote_request_status`, `mark_order_ready`, `set_order_payment_status`, and
`set_batch_storage_location`. Draft/context actions may be useful without a
ceremony. Publishing a customer price or creating/advancing a real order must
pass the native impact guard with explicit authority and an exact target.

`set_order_payment_status` accepts only a boolean `planned_changes.paid` and
the current separate financial instruction as
`owner_intent="owner_finance: <nonempty instruction description>"` (500 characters
maximum). Preserve the same owner intent, target, revision, correlation and
planned changes for native dry-run/apply; the Store proof lasts 1800 seconds.
No extra proof identifier is required. Only `payment_status` and `paid_at`
change, with no external effects; apply requires native verified full readback.

`download_store_quote_vin_photo` returns PII-redacted references. Require
`expected_photo_sha256` when integrity matters; use `allow_large_output=true`
only when the requested evidence genuinely needs it.

## Real-Impact Boundaries

Native action checks protect money, published customer prices, orders,
deletion/archive, new external recipients, deployment, and secrets. Check them
when executing the impact, rather than forcing a tool sequence before thought,
research, drafting, or ordinary CRM updates. Preserve authorization, recipient,
revision, idempotency, and receipt checks where the underlying action needs
them.

## Verification And Change Work

Run focused unit/API/MCP checks for the changed boundary. The release-level
Gateway probe is `scripts/check_agent_gateway_v2.py --exhaustive`; use it for a
release or compatible surface change, not as a prerequisite for every query.
Deployment remains an explicit owner decision under the
[operations runbook](docs/OPERATIONS_RUNBOOK.md).

### Fewer calls with exact targets

Omit the key for ordinary CRM inventory and finance reads or
`list_ready_unpaid_cards` in dry-run mode when no resumable run is needed.
The response has a null run ID. Sending a key keeps the durable ledger.
Prefer an existing exact context if it covers the request.

Use typed `create_card` with a verified client ID, client revision and
optional vehicle ID to create and link in one operation. The gateway carries
the creation key to the service. Check the exact persisted IDs and resolve
uncertain outcomes through the original run. Archiving requires the card
revision. For a new payment use `record_repair_order_payment`, one amount
in rubles or integer minor units, the exact card and cashbox versions, and
the existing finance preview and apply safeguards. Never retry a payment,
stock movement or return while its verification remains uncertain.
