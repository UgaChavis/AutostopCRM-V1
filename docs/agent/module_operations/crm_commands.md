# CRM commands, gates and side effects

Run commands from the exact CRM checkout. For Python entries,
the full path is `scripts/<name>`; inspect `python scripts/<name> --help` only
for an entry with an argument parser. PowerShell uses `pwsh -File
scripts/<name>.ps1` on Linux or the `./scripts/<name>.ps1` form on Windows.
Never print environment values. **R** = read-only/static, **S** = local
synthetic/build output, **T** = technical state/config, **W** = business write,
**X** = destructive/production effect. A read-only report can still contain
private business data; keep it out of Git and shared output.

For shared server and GitHub update instructions, follow [Deploy](../../OPERATIONS_RUNBOOK.md#deploy)
to the selected Manager root's M2 instruction. Compare exact source, GitHub
and installed revisions using [Git parity](../../OPERATIONS_RUNBOOK.md#git-parity).

## Daily checks and release gates

| Entrypoint and verified arguments | Use and success signal | Effect / boundary |
| --- | --- | --- |
| `scripts/run_checks.ps1 -Profile changed` | Changed-file Ruff, generated JS and code health | R/S; local only |
| `scripts/run_checks.ps1 -Profile ci` | Canonical full local CI profile, including unit/coverage, docs, browser core and performance | S; disposable fixtures, not deploy |
| `scripts/rehearsal_runtime.py --sqlite-library PATH --output PATH [--prepare-windows-bootstrap NEW_DIRECTORY]` | Exact native SQLite/source/mapping and temporary WAL, Qt PDF and Chromium receipt; optional verified private Windows DLL startup | S/T; disposable hosted rehearsal only; never replaces a base interpreter DLL or uses production data |
| `scripts/collect_windows_driver_event.py --witness-dir PATH --output PATH` | Collect bounded driver crash metadata from synthetic rehearsal witnesses and matching Windows events | S; GitHub-hosted Windows rehearsal only; no raw events or memory dumps |
| `scripts/docs_audit.py --format text [--manager-root /path/to/selected-manager-source]` | Document links, Gateway names, optional registered Manager/CRM schema parity | R; synthetic schema process |
| `scripts/code_health_audit.py --format text [--include-untracked]` | File roles and size/complexity budgets | R |
| `scripts/coverage_audit.py --format text` | Runtime/release coverage floors | R; after coverage run |
| `scripts/crm_capability_parity.py --require-complete` | API/MCP capability manifest parity | R |
| `scripts/crm_change_feed_producer_parity.py --require-complete` | Durable change-feed producer parity | R |
| `scripts/check_web_assets_js.py` | Generated browser JavaScript parity | R |
| `scripts/check_automotive_tool_catalog.py [--expected-source-revision SHA] [--manager-root PATH] [--manager-python PATH]` | Offline pinned automotive bundle/hash validation; optional exact sealed Manager revision, Markdown and regenerated registry/native-schema comparison | R |
| `scripts/check_client_handoff.py --manager-root PATH` | Four cross-repository scenarios: consent/handoff, lost CRM response, failed-turn recovery after an unknown persisted CRM write, and client media; native local handlers, selected Manager HEAD | S; controlled proposals, temporary business storage/media, blocked Internet; failed-turn proof/defer and new-input binding checked; existing POSIX/root test dependencies, as in [MCP guide](../../../MCP_GUIDE.md) |
| `scripts/audit_store_shipments.py projection.json` | R, offline. Review de-identified shipment references using the [projection fields](../../OPERATIONS_RUNBOOK.md#offline-shipment-review). |
| `scripts/audit_localization.py` | Localization inventory | R |
| `scripts/validate_production_env.py --require-production --require-store` | Required flags, URLs and scoped tokens present/valid; no values printed | R; prerequisite, not readiness |
| `scripts/check_agent_gateway_v2.py --exhaustive --require-store --require-web` | Active 24-tool surface plus bounded official live smoke | R/S/T; only after release preflight, as in [Gateway card](crm_gateway.md) |
| `scripts/check_live_connector.py --strict --site-url https://crm.autostopcrm.ru --expect-https --local-api-url http://127.0.0.1:41731 --expect-admin` | Public/UI/API/OAuth technical and business smoke; run **inside** `docker compose exec -T autostopcrm` (host mapping is 8000) | **T/W risk:** default anonymous write-protection probe attempts a synthetic sticky if auth is broken; use only official release gate. `--skip-public-write-protection` is safer for inventory. |
| `scripts/check_mcp_oauth.py --mcp-url https://crm.autostopcrm.ru/mcp` | OAuth authorization/refresh and optional `--state-out`/`--refresh-from` persistence proof | T; protected auth state; release gate only |
| `scripts/check_agent_runtime.py --help` | Embedded CRM agent readiness and heartbeat. Inspect the reported mode, including `api_only` when the embedded agent is unavailable. | R for help. The probe signs in as an operator. |
| `scripts/check_automation_center_release.py` subcommands: `capture-feed`, `verify-feed`, `capture-telegram-effects`, `verify-telegram-effects`, `hold`, `manager`, `crm`, `telegram` | Automation Center, feed and Telegram release-state contract | R/T; private snapshots, exact release inputs and runbook only |
| `scripts/probe_manager_crm_feed_auth.py --help` | Manager scheduler identity and CRM feed auth | R; requires `--manager-env` path, not its values |
| `scripts/container_healthcheck.py` | Compose healthcheck requires an explicit healthy API response before probing the local MCP transport. | R. Check public access separately. |
| `scripts/container_entrypoint.py` | Container process entrypoint; starts the configured API/MCP runtime | T; invoked by Docker, not an operator smoke |
| `scripts/browser_smoke.py --profile core --attempts 1` | Required disposable browser profile | S; local, no production records |
| `scripts/browser_smoke_review.py --help` | Review generated browser artifacts | R/S; artifacts may be private |
| `scripts/attest_agent_gateway_v2.py --run-id <release-id>` | Full Gateway attestation from release procedure | S/T; not an ordinary health query |
| `scripts/post_build_verification.py --help` | Portable Windows executable verification | S; after build |

Final CI runs `quality.yml` by manual dispatch on the exact final
`autostopcrm-v1` SHA: static, unit/coverage, browser/performance and Docker
runtime assets; its `quality` job requires all. PRs use fast source contracts
and changed regressions; pushes do not repeat the full suite. The optional
Windows/native rehearsal is manual and selected only when its behavior changed.
`run_checks.ps1 -Profile ci` is an available local diagnostic, not a required
duplicate of hosted final CI, Compose, GitHub policy or a production smoke.
`run_quality_pass.ps1` adds the Windows portable build verification where
needed. The code and runbook, not this summary, define exact thresholds.

## Provisioning, production and data maintenance

| Entrypoint and mode | Role and boundary |
| --- | --- |
| `scripts/agent_release_backup.py` subcommands: `create`, `verify`, `compare-current`, `restore-changed`, `restore-crm-changed`, `restore-manager-changed` | X for create/restore; durable release checkpoint and rollback component. `verify`/`compare-current` are R. Historical controller component; not the current release procedure. |
| `scripts/agent_release_retention.py` subcommands: `prune`, `cleanup-attempt` | X: validated old release/backup or failed-attempt artifact pruning only after its specified checkpoint. |
| `scripts/configure_mcp_oauth.py` subcommands: `ensure`, `check`; `--env-file .env` | T for `ensure`, R for `check`; protected OAuth config. |
| `scripts/configure_codex_mcp_auth.py` subcommands: `rotate`, `check`, `snapshot`, `restore` | T for rotate/snapshot/restore, R for check; local Codex MCP auth setup. Inspect connector setup before use. |
| `scripts/configure_manager_crm_mcp.py` subcommands: `snapshot`, `restore`, `sync`, `check` | T for snapshot/restore/sync, R for check; Manager CRM URL/token pairing; inspect the selected procedure before changes. |
| `scripts/install_codex_skill.py` | T: install versioned CRM skill into user runtime. |
| `scripts/install_production_watchdog.sh` and `scripts/production_watchdog.py` | X: optional watchdog installation/execution; current production baseline does not install its timer. Never use as first recovery step. |
| `scripts/cleanup_audit_probe_consumer.py [--apply]` | R preview / W apply: remove one technical feed probe consumer with backup/readback. |
| `scripts/client_data_quality_maintenance.py [--apply]`, `scripts/client_duplicates_maintenance.py [--apply --backup]` | Private CRM report / W apply. Historical data changes need separate scope and backup. |
| `scripts/clear_financial_history.py [--apply --backup]` | X: destructive finance maintenance; excluded from ordinary release. |
| `scripts/apply_payroll_policy_2026_07_13.py [--apply]`, `scripts/normalize_cashboxes_after_safe_fix.py`, `scripts/migrate_repair_order_cycles.py [--apply]` | W/X: one-off historical migration/correction; separate approved window and rollback evidence. |
| `scripts/migrate_cashbox_receipts.py --state-file PATH [--direction to-private\|to-legacy] [--apply]` | R for preview, W for the offline move or downgrade of cashbox viewing positions. See [cashbox viewing receipts](../../OPERATIONS_RUNBOOK.md#cashbox-viewing-receipts). |
| `scripts/compact_audit_events.py`, `scripts/operator_activity_maintenance.py [--apply --backup]` | Private audit/retention maintenance; inspect exact parser and backup gate before mutation. |

Do not infer that a no-argument invocation is dry-run. Read each parser and the
runbook before using any maintenance script against production. A release may include only necessary, explicitly reviewed migrations; the
legacy `deploy.sh` sequence is not the current update procedure.

## Offline application updates

Follow [Deploy](../../OPERATIONS_RUNBOOK.md#deploy) to the selected Manager root's
shared M2 procedure. The retired `deploy.sh` entrypoint only prints this locator
and exits with status 2; it does not read credentials or control services.

## Reports, benchmarks and local tooling

| Entrypoint | Purpose and effect |
| --- | --- |
| `scripts/doctor.ps1`, `scripts/toolchain_doctor.ps1 -Format json` | R: local toolchain and configuration checks; no live CRM record needed. |
| `scripts/setup_dev.ps1`, `scripts/bootstrap_tools.ps1` | T/S: install local dependencies and optional tools. |
| `scripts/run_dev.ps1`, `scripts/run_mcp_server.ps1` | T: start local disposable services; check ports and target data path. |
| `scripts/qwen_monitor.py` | W. Owner-approved MNG1 systemd observer. Reads loopback status and worker state every two seconds. Writes only sanitized metrics to the scheduler runtime directory. |
| `scripts/run_manager_structure_demo.py [--build-reference] [--port N]` | S: synthetic local CRM and manager diagram under ignored `output/manager-structure-demo`. `--build-reference` creates modules and links through API operations and exports a reviewed sample. |
| `scripts/run_repair_order_v6_demo.py [--port N]` | S: localhost CRM with the synthetic v6 repair-order fixture in a temporary directory; prints its URL, operator `admin` / `admin`. Ctrl+C stops the server and removes the demo data. |
| `scripts/run_invoice_v5_demo.py [--port N] [--output PATH] [--export-only]` | S: localhost CRM with a synthetic invoice v5 fixture and disposable data; `--export-only` generates its PDF without keeping the server running. |
| `scripts/manager_structure_template.py {build-reference,export,restore} [--url URL] [--template PATH]` | R for export, W for build/restore: exact local CRM target and admin session from environment. Build refuses nonempty diagrams; restore requires `--replace-existing` to overwrite. Review full instruction texts before publication. |
| `scripts/preview_manager_map_upgrade.py GRAPH [--private-output PATH]` | R/S offline review of a complete map, optionally write private versioned preview, apply and rollback requests outside Git. See [map upgrade](../../MANAGER_MAP_UPGRADE.md). |
| `scripts/sync_manager_structure_instructions.py --graph PATH --manager-root PATH [--bundle PATH] [--check \| --check-saved \| --refresh-templates] [--patch-output PATH]` | R/S: offline canonical instruction comparison or template/private patch preparation; preserves technical geometry and excludes private status records. Never invokes an API. Later live application requires a fresh full graph and owner/CAS/idempotency/readback. |
| `scripts/migrate_e1_structure.py --snapshot PATH --bundle PATH --output PATH --receipt PATH --idempotency-key KEY [--x N] [--y N]` | S: offline guarded automotive graph migration preview and preservation receipt from a full fresh technical snapshot; no API call or live write. Apply only through owner/CAS/idempotency API with independent readback. |
| `scripts/manager_structure_edit.py [--url URL] {list,module,relation,instruction}` | R for list, W for the other commands: exact local CRM target and admin session from environment. One versioned API change with readback; `.txt`/`.md` instruction content is embedded as text. Keep private source files outside Git. |
| `scripts/manager_structure_reroute.py {--template PATH, --url URL} --backup PATH` | W: explicit rerouting of a portable template or exact local CRM diagram. Creates a new backup outside Git first, verifies no overlaps or parallel spacing conflicts, then rereads the saved result. Perpendicular crossings use display bridges. |
| `scripts/build_app.ps1`, `scripts/prepare_release.ps1`, `scripts/run_quality_pass.ps1` | S: build and verify portable Windows artifacts. |
| `scripts/finance_audit_report.py`, `scripts/payroll_audit_report.py`, `scripts/repair_order_number_audit.py`, `scripts/state_size_report.py` | R, private: report on exact state/API; do not publish rows or totals in general documentation. |
| `scripts/benchmark_unit_suite.py`, `scripts/perf_workflows.py`, `scripts/perf_browser_panels.py`, `scripts/perf_comparison.py`, `scripts/perf_probe.py`, `scripts/perf_mcp.py` | S/R: local synthetic benchmarks or explicitly scoped live read probes. Live MCP writes remain disabled without separate scope. |
| `scripts/run_isolated_write_smoke.sh` | S: disposable isolated write test; never point at production data. |

`scripts/browser_smoke_core.py`, `browser_smoke_completion_act.py`,
`browser_smoke_inventory.py`, `browser_smoke_profiles.py`,
`browser_smoke_runtime.py`, `browser_smoke_salary_balance.py`,
`browser_smoke_support.py`, `python_bootstrap.ps1` and
`ci_gate_completion.ps1` and the fixed `j1_probe_readonly.py` observer are helpers invoked by
the entrypoints above, not separate operator commands. JSON manifests and
Nginx `*.example` files are contract/config assets, not commands.

## Stop conditions

A mismatch between the selected checked artifact and installed revision, a dirty
selected candidate, failed required CI, insufficient resources, missing backup,
unverified stop, missing credentials or unhealthy dependency blocks the affected
step. Follow the [current maintenance procedure](../../OPERATIONS_RUNBOOK.md#deploy).
Preserve data on uncertain results; do not replay unknown operations or overlay
new working data with an old database. The original local checkout need not be
updated merely to install a separately checked artifact.
