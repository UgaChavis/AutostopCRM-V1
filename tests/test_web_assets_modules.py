from __future__ import annotations

import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.web_asset_function_support import functions

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from minimal_kanban.printing.web_module import PRINTING_WEB_MODULE_SCRIPT  # noqa: E402
from minimal_kanban.web_app_assets.assembler import (  # noqa: E402
    BOARD_WEB_APP_CONTRACT_TEXT as BOARD_WEB_APP_HTML,
)
from minimal_kanban.web_app_assets.assembler import (
    BOARD_WEB_APP_JS,
    BOARD_WEB_APP_MODULE_MANIFEST,
    BOARD_WEB_APP_MODULES,
)
from minimal_kanban.web_app_assets.module_assets import (  # noqa: E402
    _CASH_JOURNAL_CORE,
    _LAZY_GROUPS,
    _compact_element_bindings,
    _module_script,
    _public_function_names,
    read_board_source,
)


class BoardModuleAssetsTests(unittest.TestCase):
    def test_each_lazy_source_occurs_once_in_the_expanded_board(self):
        for sources in _LAZY_GROUPS.values():
            for name in sources:
                with self.subTest(name=name):
                    self.assertEqual(BOARD_WEB_APP_HTML.count(read_board_source(name)), 1)

    def test_proxies_include_cross_group_calls_but_exclude_private_calls(self):
        chunks = {
            "first.js": "    function shared() { local(); }\n    function local() {}\n",
            "second.js": "    function other() { shared(); }\n",
        }
        with (
            patch.dict(_LAZY_GROUPS, {"a": ("first.js",), "b": ("second.js",)}, clear=True),
            patch(
                "minimal_kanban.web_app_assets.module_assets._read_source_chunk",
                side_effect=chunks.__getitem__,
            ),
        ):
            names = _public_function_names("".join(chunks.values()) + "other();")
        self.assertEqual(names, {"a": {"shared"}, "b": {"other"}})

    def test_cash_journal_helper_requires_exactly_one_source_definition(self) -> None:
        source = read_board_source("cash_journal.js")
        self.assertEqual(source.count(_CASH_JOURNAL_CORE), 1)
        for count, broken_source in (
            (0, source.replace(_CASH_JOURNAL_CORE, "", 1)),
            (2, source + _CASH_JOURNAL_CORE),
        ):
            with self.subTest(count=count):
                with self.assertRaisesRegex(RuntimeError, f"cash_journal module; found {count}"):
                    _module_script("cash_journal", broken_source, set())

    def test_printing_bridge_requires_exactly_one_source_assignment(self) -> None:
        bridge = "printRepairOrderDraft = function() { return openRepairOrderPrintWorkspace(); };"
        self.assertEqual(PRINTING_WEB_MODULE_SCRIPT.count(bridge), 1)
        for count, source in (
            (0, PRINTING_WEB_MODULE_SCRIPT.replace(bridge, "", 1)),
            (2, PRINTING_WEB_MODULE_SCRIPT + bridge),
        ):
            with self.subTest(count=count):
                with self.assertRaisesRegex(RuntimeError, f"printing module; found {count}"):
                    _module_script("printing", source, {"printRepairOrderDraft"})

    def test_source_include_cycles_report_the_file_chain(self) -> None:
        source_chunks = {
            "cycle_a.js": "    // @include cycle_b.js\n",
            "cycle_b.js": "    // @include cycle_a.js\n",
        }
        with (
            patch(
                "minimal_kanban.web_app_assets.module_assets._read_source_chunk",
                side_effect=source_chunks.__getitem__,
            ),
            self.assertRaisesRegex(RuntimeError, r"cycle_a\.js -> cycle_b\.js -> cycle_a\.js"),
        ):
            read_board_source("cycle_a.js")

    def test_web_assets_do_not_keep_duplicate_active_function_names(self) -> None:
        named_functions = re.findall(
            r"(?:^|\n)\s*(?:(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(|([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\s*\()",
            BOARD_WEB_APP_HTML,
        )
        counts: dict[str, int] = {}
        for declaration_name, assignment_name in named_functions:
            name = declaration_name or assignment_name
            counts[name] = counts.get(name, 0) + 1
        duplicates = {name: count for name, count in sorted(counts.items()) if count > 1}
        self.assertEqual(duplicates, {})

        self.assertEqual(BOARD_WEB_APP_HTML.count("function buildVehicleAutofillRawText()"), 0)
        self.assertEqual(BOARD_WEB_APP_HTML.count("function refreshVehiclePanel()"), 1)
        self.assertEqual(BOARD_WEB_APP_HTML.count("async function saveCard()"), 1)
        self.assertEqual(BOARD_WEB_APP_HTML.count("repairOrdersMetaText"), 0)
        self.assertEqual(BOARD_WEB_APP_HTML.count("function renderRepairOrderRows(items)"), 0)
        self.assertEqual(
            BOARD_WEB_APP_HTML.count(
                "function renderRepairOrderRows(section, rows, { syncTotals = true } = {})"
            ),
            1,
        )
        self.assertEqual(BOARD_WEB_APP_HTML.count("renderRepairOrderListRows = function(items)"), 1)
        self.assertEqual(
            BOARD_WEB_APP_HTML.count(
                "loadRepairOrders = async function(openModal = false, { silentError = false } = {})"
            ),
            1,
        )

    def test_lazy_modules_export_only_invoked_entrypoints(self) -> None:
        for group, path in BOARD_WEB_APP_MODULE_MANIFEST.items():
            module = BOARD_WEB_APP_MODULES[path]
            match = re.search(r"\n    return \{([^}]*)\};\n\}\);\n$", module)
            self.assertIsNotNone(match, group)
            actual = {name.strip() for name in match.group(1).split(",") if name.strip()}
            expected = set(
                re.findall(
                    rf"invokeBoardModule\(['\"]{re.escape(group)}['\"], ['\"]([A-Za-z_$][\w$]*)",
                    BOARD_WEB_APP_JS,
                )
            )
            expected.update(
                re.findall(
                    rf"boardModuleRecords\.get\(['\"]{re.escape(group)}['\"]\)\?\.exports\?\.([A-Za-z_$][\w$]*)\(",
                    BOARD_WEB_APP_JS,
                )
            )
            if group in {"printing", "auxiliary", "cashbox_ops", "payroll", "inventory"}:
                expected.add("resetViewer")
            self.assertEqual(actual, expected, group)

    def test_cold_overlap_keeps_only_read_helpers_eager(self) -> None:
        for group, helper, lazy_entry in (
            ("payroll", "prepareEmployeesWorkspaceData", "renderEmployeesWorkspace"),
            ("inventory", "readInventoryItems", "renderInventory"),
            ("printing", "prepareRepairOrderPrintWorkspaceData", "loadRepairOrderPrintWorkspace"),
            ("card_save", "captureCardSaveWorkspace", "reconcileCardPersist"),
        ):
            module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST[group]]
            self.assertEqual(BOARD_WEB_APP_JS.count(f"function {helper}("), 1)
            self.assertNotIn(f"function {helper}(", module)
            self.assertIn(f"function {lazy_entry}(", module)
            self.assertNotIn(f"function {lazy_entry}(", BOARD_WEB_APP_JS)

        printing_module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["printing"]]
        self.assertIn(
            "function printRepairOrderDraft(prepared = null) { return "
            "openRepairOrderPrintWorkspace(typeof prepared?.isCurrent === 'function' ? prepared : null); }",
            printing_module,
        )
        self.assertIn(
            "function printRepairOrderDraft(...args) { return invokeBoardModule('printing', 'printRepairOrderDraft', args); }",
            BOARD_WEB_APP_JS,
        )

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_printing_module_warm_click_ignores_dom_event_argument(self) -> None:
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["printing"]]
        match = re.search(
            r"    function printRepairOrderDraft\(prepared = null\) \{.*?\}\n",
            module,
        )
        self.assertIsNotNone(match)
        script = f"""
const assert = require('node:assert/strict');
const calls = [];
function openRepairOrderPrintWorkspace(prepared) {{ calls.push(prepared); return prepared; }}
{match.group()}
const clickEvent = {{type: 'click', target: {{}}}};
assert.equal(printRepairOrderDraft(clickEvent), null);
const prepared = {{cardId: 'card-A', isCurrent() {{ return true; }}, promise: Promise.resolve({{}})}};
assert.equal(printRepairOrderDraft(prepared), prepared);
const unsaved = {{cardId: '', isCurrent() {{ return true; }}, promise: null, shell: {{}}}};
assert.equal(printRepairOrderDraft(unsaved), unsaved);
assert.deepEqual(calls, [null, prepared, unsaved]);
"""
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_optional_modules_are_hashed_served_compressed_and_not_in_startup(self) -> None:
        from minimal_kanban.api.server import _board_asset_bytes, _board_asset_gzip_bytes

        self.assertEqual(
            set(BOARD_WEB_APP_MODULE_MANIFEST),
            {
                "printing",
                "payroll",
                "inventory",
                "cashbox_ops",
                "cash_journal",
                "auxiliary",
                "board_moves",
                "card_save",
            },
        )
        for path, source in BOARD_WEB_APP_MODULES.items():
            raw = source.encode("utf-8")
            self.assertEqual(path, f"/assets/board.{hashlib.sha256(raw).hexdigest()}.js")
            self.assertEqual(
                _board_asset_bytes(path), (raw, "application/javascript; charset=utf-8")
            )
            self.assertEqual(gzip.decompress(_board_asset_gzip_bytes(path)), raw)
            self.assertNotIn(source, BOARD_WEB_APP_JS)

    def test_card_client_link_helpers_are_only_in_card_save_module(self) -> None:
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["card_save"]]
        for function in (
            "vehiclePayloadFromProfile",
            "normalizedCardClientCreatePayload",
            "applyCardClientLinkResult",
        ):
            with self.subTest(function=function):
                signature = f"function {function}("
                self.assertNotIn(signature, BOARD_WEB_APP_JS)
                self.assertIn(signature, module)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_cold_card_seen_receipt_check_is_synchronous_and_passive(self) -> None:
        proxy = re.search(
            r"^    function hasConfirmedCardSeenReceipt\(\.\.\.args\) .*?$",
            BOARD_WEB_APP_JS,
            re.M,
        )
        self.assertIsNotNone(proxy)
        optimistic = functions("app_main_before_printing.js", "markCardSeenOptimistically")
        script = f"""
const assert = require('node:assert/strict');
const boardModuleRecords = new Map();
const card = {{id: 'card', updated_at: 'revision', is_unread: true, has_unseen_update: true}};
const state = {{activeCard: card}};
const suppressions = [];
function invokeBoardModule() {{ throw new Error('Unexpected module load'); }}
function clearUnreadHoverTimer() {{}}
function snapshotCardById() {{ return card; }}
function boardCardElementsById() {{ return []; }}
function recordCardSeenSuppression(...args) {{ suppressions.push(args); }}
{proxy.group()}
{optimistic}
assert.equal(hasConfirmedCardSeenReceipt('card'), false);
boardModuleRecords.set('card_save', {{exports: null}});
assert.equal(markCardSeenOptimistically('card'), true);
assert.deepEqual(suppressions, [['card', 'revision']]);
assert.equal(card.is_unread, false);
assert.equal(card.has_unseen_update, false);
boardModuleRecords.get('card_save').exports = {{hasConfirmedCardSeenReceipt: id => id === 'card'}};
assert.equal(hasConfirmedCardSeenReceipt('other'), false);
assert.equal(markCardSeenOptimistically('card'), false);
assert.equal(suppressions.length, 1);
"""
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_employee_fields_are_bound_once_on_open_only_in_payroll(self) -> None:
        payroll = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["payroll"]]
        self.assertNotIn("hydrateEmployeesUiRefs", BOARD_WEB_APP_JS)
        self.assertEqual(payroll.count("function hydrateEmployeesUiRefs()"), 1)
        self.assertEqual(payroll.count("hydrateEmployeesUiRefs();"), 1)
        self.assertRegex(
            payroll,
            r"ensureEmployeesUi\(\);\s+hydrateEmployeesUiRefs\(\);\s+bindEmployeesUiEvents\(\);",
        )

    def test_startup_javascript_stays_within_payload_budget(self) -> None:
        source = (
            ROOT / "src/minimal_kanban/web_app_assets/source/app_main_before_printing.js"
        ).read_text(encoding="utf-8")

        def bindings(script):
            return script.split("    const els = {\n", 1)[1].split("\n    };", 1)[0]

        def expand(match):
            return "\n".join(
                f"      {name}: document.getElementById('{name}')," for name in match[1].split()
            )

        # Recover the full map, including the two selector lookups and their order.
        expanded, count = re.subn(
            r"^      \.\.\.Object\.fromEntries\('([\w$ ]+)'\.split\(' '\)\.map\("
            r"id => \[id, document\.getElementById\(id\)\]\)\),$",
            expand,
            bindings(BOARD_WEB_APP_JS),
            flags=re.MULTILINE,
        )
        self.assertGreater(count, 0)
        self.assertEqual(expanded, bindings(source))
        self.assertLess(len(BOARD_WEB_APP_JS.encode("utf-8")), 1_002_000)

    def test_element_groups_preserve_aliases_order_and_missing_nodes(self) -> None:
        bindings = """      one: document.getElementById('one'),
      different: document.getElementById('other'),
      pane: document.querySelector('.pane'),
      missing: document.getElementById('missing'),
      two: document.getElementById('two'),"""
        packed = _compact_element_bindings(bindings)
        self.assertIn("different: document.getElementById('other')", packed)
        self.assertIn("pane: document.querySelector('.pane')", packed)
        self.assertIn("'missing two'.split", packed)
        if shutil.which("node"):
            script = (
                """
const assert = require('node:assert/strict');
const calls = [];
const document = {
  getElementById(id) { calls.push(id); return id === 'missing' ? null : id; },
  querySelector(selector) { calls.push(selector); return selector; },
};
const expected = {"""
                + bindings
                + """};
const order = calls.splice(0);
const actual = {"""
                + packed
                + """};
assert.deepEqual(actual,expected);
assert.deepEqual(calls,order);
assert.deepEqual(Object.keys(actual),Object.keys(expected));
"""
            )
            result = subprocess.run(
                ["node", "-e", script], capture_output=True, text=True, timeout=10
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_auxiliary_workspaces_are_lazy_while_popup_entrypoints_stay_eager(self) -> None:
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["auxiliary"]]
        for lazy_signature in (
            "function normalizedDisplayDashboardMessage(value)",
            "async function openDisplayDashboardMessageEditor()",
            "function sharedFileById(fileId)",
            "async function openSharedFilesModal()",
            "async function uploadSharedFiles(files,",
            "function renderMobileArchivePanel()",
            "function renderMobileSharedFilesPanel()",
        ):
            self.assertIn(lazy_signature, module)
            self.assertNotIn(lazy_signature, BOARD_WEB_APP_JS)
        for popup_name in ("openDisplayDashboard", "openModuleMap"):
            self.assertIn(f"function {popup_name}(", BOARD_WEB_APP_JS)
            self.assertNotIn(f"function {popup_name}(", module)
        for passive_name in (
            "clearDisplayDashboardImageDrafts",
            "hideSharedFilesContextMenu",
            "handleSharedFilesPaste",
            "handleSharedFilesDocumentClick",
            "handleSharedFilesGlobalKeydown",
            "renderMobileArchivePanel",
            "renderMobileSharedFilesPanel",
        ):
            self.assertIn(
                f'function {passive_name}(...args) {{ return invokeBoardModule("auxiliary", '
                f'"{passive_name}", args, true); }}',
                BOARD_WEB_APP_JS,
            )

    def test_auxiliary_lexical_dependencies_are_explicit(self) -> None:
        source_dir = ROOT / "src/minimal_kanban/web_app_assets/source"
        eager_source = (source_dir / "app_main_before_printing.js").read_text(encoding="utf-8")
        auxiliary_source = "\n".join(
            (source_dir / name).read_text(encoding="utf-8")
            for name in (
                "display_dashboard_workspace.js",
                "sticky_mutations.js",
                "shared_files_workspace.js",
                "mobile_auxiliary_workspace.js",
            )
        )

        def top_level_definitions(source: str) -> set[str]:
            names = set(
                re.findall(
                    r"^    (?:async )?function\s+([A-Za-z_$][\w$]*)\s*\(",
                    source,
                    re.MULTILINE,
                )
            )
            names.update(
                re.findall(
                    r"^    (?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=",
                    source,
                    re.MULTILINE,
                )
            )
            return names

        eager_definitions = top_level_definitions(eager_source)
        auxiliary_definitions = top_level_definitions(auxiliary_source)
        auxiliary_identifiers = set(re.findall(r"\b[A-Za-z_$][\w$]*\b", auxiliary_source))
        lexical_dependencies = (auxiliary_identifiers & eager_definitions) - auxiliary_definitions

        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["auxiliary"]]
        shared_match = re.search(
            r"    const \{\n(?P<body>.*?)    \} = context\.shared;",
            module,
            re.DOTALL,
        )
        self.assertIsNotNone(shared_match)
        shared_names = set(
            re.findall(r"^      ([A-Za-z_$][\w$]*),$", shared_match["body"], re.MULTILINE)
        )
        self.assertEqual(
            lexical_dependencies,
            shared_names | {"api", "els", "setStatus", "state"},
        )

        builder_start = eager_source.index("      if (name !== 'auxiliary') return {};")
        builder_end = eager_source.index("    const SNAPSHOT_POLL_INTERVAL_MS", builder_start)
        builder_names = set(
            re.findall(
                r"^        ([A-Za-z_$][\w$]*),$",
                eager_source[builder_start:builder_end],
                re.MULTILINE,
            )
        )
        self.assertEqual(builder_names, shared_names)

    def test_cashbox_ops_explicit_dependencies_and_event_proxies(self) -> None:
        source_dir = ROOT / "src/minimal_kanban/web_app_assets/source"
        eager_source = (source_dir / "app_main_before_printing.js").read_text(encoding="utf-8")
        cashbox_source = "\n".join(
            (source_dir / name).read_text(encoding="utf-8")
            for name in ("cashbox_money_state.js", "cashbox_transactions.js", "cashbox_transfer.js")
        )
        definitions = set(
            re.findall(r"^    (?:async )?function ([A-Za-z_$][\w$]*)\(", eager_source, re.MULTILINE)
        ) | set(
            re.findall(
                r"^    (?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", eager_source, re.MULTILINE
            )
        )
        local_names = set(
            re.findall(
                r"^    (?:async )?function ([A-Za-z_$][\w$]*)\(", cashbox_source, re.MULTILINE
            )
        )
        dependencies = (
            set(re.findall(r"\b[A-Za-z_$][\w$]*\b", cashbox_source)) & definitions
        ) - local_names
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["cashbox_ops"]]
        shared_match = re.search(
            r"    const \{\n(?P<body>.*?)    \} = context\.shared;", module, re.DOTALL
        )
        self.assertIsNotNone(shared_match)
        shared_names = set(
            re.findall(r"^      ([A-Za-z_$][\w$]*),$", shared_match["body"], re.MULTILINE)
        )
        self.assertEqual(dependencies, shared_names | {"api", "els", "setStatus", "state"})
        builder = eager_source.split("if (name === 'cashbox_ops') return {", 1)[1].split("};", 1)[0]
        self.assertEqual(
            set(re.findall(r"^        ([A-Za-z_$][\w$]*),$", builder, re.MULTILINE)), shared_names
        )
        self.assertIn("function cashboxExpenseNoteIsValid(note)", BOARD_WEB_APP_JS)
        self.assertNotIn("function createCashboxTransaction(direction)", BOARD_WEB_APP_JS)
        for name, binding in (
            (
                "createCashboxTransaction",
                "els.cashboxIncomeButton.addEventListener('click', () => createCashboxTransaction('income'));",
            ),
            (
                "createCashboxTransfer",
                "els.cashboxTransferButton.addEventListener('click', createCashboxTransfer);",
            ),
            (
                "submitCashboxTransactionCancellation",
                "els.cashboxCancelConfirmButton?.addEventListener('click', submitCashboxTransactionCancellation);",
            ),
        ):
            self.assertIn(
                f'function {name}(...args) {{ return invokeBoardModule("cashbox_ops"',
                BOARD_WEB_APP_JS,
            )
            self.assertIn(binding, BOARD_WEB_APP_JS)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_cashbox_ops_cold_retry_and_warm_clicks(self) -> None:
        loader = (ROOT / "src/minimal_kanban/web_app_assets/source/module_loader.js").read_text(
            encoding="utf-8"
        )
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["cashbox_ops"]]
        script = (
            """
const assert = require('node:assert/strict');
const BOARD_MODULE_MANIFEST = {cashbox_ops:'/cashbox-ops.js'};
const state = {
  viewerStateGeneration:0, operatorSessionToken:'session', editingId:'',
  activeCashboxId:'customer-cash',activeCashbox:{cashbox:{id:'customer-cash'}}, actor:'ADMIN', modalStack:[{key:'cashboxes'}],
};
const input = value => ({value, classList:{toggle(){}}, setAttribute(){}, removeAttribute(){}, focus(){}});
const els = {
  cashboxAmountInput:input('100'), cashboxNoteInput:input(''),
  cashboxIncomeButton:{disabled:false}, cashboxExpenseButton:{disabled:false},
};
const scripts = [], statuses = [], requests = [], refreshes = [];
const window = {};
const document = {
  createElement(){return {remove(){this.removed=true;}};},
  head:{appendChild(script){scripts.push(script);}},
};
async function api(path, options){
  requests.push({path, options});
  const body=options.body;
  return {
    cashbox:{id:body.cashbox_id,updated_at:'v'+requests.length},
    transaction:{id:'receipt-'+requests.length,cashbox_id:body.cashbox_id,
      direction:body.direction,amount_minor:Number(body.amount)*100},
  };
}
function abortCashboxesLoad(){}
function setStatus(message, error){statuses.push({message, error});}
function buildBoardModuleSharedContext(){return {
  abortCashboxesLoad, beginCashboxMoneyRequest, parsePaymentAmount,
  cashboxNotificationViewerGuard:()=>()=>true,operatorCanAccessEmployeesCashboxes:()=>true,
  cashboxViewHasPage:()=>false,
  cashboxExpenseNoteIsValid:note=>String(note).trim().length>=10,
  refreshCashboxesAfterMoneyMutation:async options=>{refreshes.push(options);return {cashboxes:[]};},
};}
function claimMobileMorePanelIntent(){return {};}
function isModalOpen(){return false;}
"""
            + functions(
                "app_main_before_printing.js", "beginCashboxMoneyRequest", "parsePaymentAmount"
            )
            + loader
            + "\nconst moduleSource = "
            + json.dumps(module)
            + ";\n"
            + """
(async()=>{
  const failed=invokeBoardModule('cashbox_ops','createCashboxTransaction',['income']);
  assert.equal(scripts.length,1);
  scripts[0].onerror();
  assert.equal(await failed,false);
  assert.equal(requests.length,0);
  assert.equal(statuses.at(-1).message,'Не удалось загрузить модуль. Повторите открытие.');
  const cold=invokeBoardModule('cashbox_ops','createCashboxTransaction',['income']);
  assert.equal(scripts.length,2);
  eval(moduleSource);
  scripts[1].onload();
  await cold;
  assert.equal(requests.length,1);
  assert.equal(requests[0].path,'/api/create_cash_transaction');
  assert.equal(requests[0].options.body.cashbox_id,'customer-cash');
  assert.equal(requests[0].options.body.amount,'100');
  assert.equal(refreshes.length,1);
  els.cashboxAmountInput.value='200';
  await invokeBoardModule('cashbox_ops','createCashboxTransaction',['income']);
  assert.equal(scripts.length,2,'warm click loaded the module again');
  assert.equal(requests.length,2);
  assert.equal(requests[1].options.body.amount,'200');
  boardModuleRecords.delete('cashbox_ops');
  const stale=invokeBoardModule('cashbox_ops','createCashboxTransfer',[]);
  state.modalStack=[];
  state.activeCashbox={cashbox:{id:'another-cashbox'}};
  eval(moduleSource);
  scripts[2].onload();
  assert.equal(await stale,false,'closed or changed cashbox ran a delayed action');
  assert.equal(requests.length,2);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_auxiliary_module_uses_explicit_context_for_live_entrypoints(self) -> None:
        module = BOARD_WEB_APP_MODULES[BOARD_WEB_APP_MODULE_MANIFEST["auxiliary"]]
        script = f"""
const assert = require('node:assert/strict');
let auxiliaryFactory = null;
const window = {{
  registerBoardModule(name, factory) {{
    assert.equal(name, 'auxiliary');
    auxiliaryFactory = factory;
  }},
  getSelection() {{ return null; }},
}};
const URL = {{createObjectURL() {{ return 'blob:test'; }}, revokeObjectURL() {{}}}};
const requestAnimationFrame = (callback) => callback();
class HTMLButtonElement {{}}
eval({json.dumps(module)});
assert.equal(typeof auxiliaryFactory, 'function');

const calls = [];
const modalCalls = [];
let dashboardFocused = false;
let sharedFilesCloseFocused = false;
let sharedFilesOpen = false;
let deferredDashboardResolve = null;
let deferDashboard = false;
const state = {{
  actor: 'operator', apiToken: '', operatorSessionToken: 'session-a', viewerStateGeneration: 0,
  displayDashboardContextGeneration: 0, displayDashboardOpenRequest: null,
  displayDashboardSaveRequest: null, displayDashboardMessage: null,
  displayDashboardMessageSaving: false, displayDashboardExistingImageIds: [],
  displayDashboardExistingImageUrls: new Map(), displayDashboardPendingImages: [],
  displayDashboardSelectionRange: null, snapshot: null,
  sharedFiles: [], sharedFilesStorage: null, sharedFilesActiveId: '',
  sharedFilesClipboardId: '', sharedFilesRequestSeq: 0, sharedFilesMutationRequest: null,
  modalStack: [{{key: 'settings'}}],
}};
const els = {{
  displayDashboardMessageEditor: {{innerHTML: '', focus() {{ dashboardFocused = true; }}}},
  displayDashboardMessageSaveButton: {{disabled: true}},
  displayDashboardEmojiPalette: {{hidden: false}},
  displayDashboardEmojiButton: {{setAttribute() {{}}}},
  displayDashboardMessageModal: {{}},
  displayDashboardMessageImages: {{innerHTML: '', appendChild() {{}}}},
  displayDashboardImageInput: {{value: ''}},
  displayDashboardMessageMeta: {{textContent: ''}},
  sharedFilesDesktop: {{
    innerHTML: '', style: {{}}, querySelectorAll() {{ return []; }},
  }},
  sharedFilesMeta: {{textContent: ''}},
  sharedFilesModal: {{
    dataset: {{}}, classList: {{contains() {{ return sharedFilesOpen; }}}},
    querySelector(selector) {{
      return selector === '[data-close="shared-files"]'
        ? {{focus() {{ sharedFilesCloseFocused = true; }}}} : null;
    }},
  }},
}};
async function api(path) {{
  calls.push(path);
  if (path === '/api/get_display_dashboard') {{
    if (deferDashboard) return new Promise((resolve) => {{ deferredDashboardResolve = resolve; }});
    return {{message_board: {{revision: 'dashboard-r1', body_html: '<b>ready</b>', image_file_ids: []}}}};
  }}
  if (path === '/api/list_shared_files') {{
    return {{files: [], storage: {{used_bytes: 0, limit_bytes: 1024}}}};
  }}
  throw new Error('unexpected API path: ' + path);
}}
const shared = {{
  ATTACHMENT_MIME_TO_EXTENSION: {{}},
  DISPLAY_DASHBOARD_MAX_IMAGES: 8,
  SHARED_FILE_UPLOAD_MAX_SIZE_BYTES: 25 * 1024 * 1024,
  applyArchivedCardPatch() {{}}, archivedCardsTotal() {{ return 0; }},
  arrayBufferToBase64() {{ return ''; }}, attachmentExtension() {{ return ''; }},
  attachmentMimeTypeFromExtension() {{ return ''; }},
  captureViewerRequestContext() {{
    return {{
      actorName: state.actor, apiToken: state.apiToken,
      operatorSessionToken: state.operatorSessionToken,
      isCurrent: () => state.viewerStateGeneration === 0 && state.operatorSessionToken === 'session-a',
    }};
  }},
  cardFilesApi: api,
  cardHeading() {{ return ''; }}, clipboardAttachmentName() {{ return ''; }},
  columnLabelById() {{ return ''; }}, downloadAttachment() {{}},
  escapeHtml(value) {{ return String(value ?? ''); }}, filteredArchiveCards() {{ return []; }},
  finiteNonNegativeNumber(value) {{ return Math.max(0, Number(value) || 0); }},
  finiteNumber(value, fallback = 0) {{ const result = Number(value); return Number.isFinite(result) ? result : fallback; }},
  formatBytes(value) {{ return String(value) + ' B'; }}, formatDate() {{ return 'DATE'; }},
  isModalOpen() {{ return true; }}, loadArchive() {{}},
  maybeOpenModal(_modal, openModal) {{
    if (openModal) {{
      sharedFilesOpen = true;
      state.modalStack.push({{key: 'shared-files'}});
      modalCalls.push('shared-files');
    }}
  }},
  normalizeAttachmentMimeType(value) {{ return String(value || ''); }},
  openMobileCardDetail() {{}}, popModal() {{}},
  pushModal(name) {{ modalCalls.push(name); }}, refreshSnapshot() {{}},
  renderMobileMore() {{}}, renderMobileMoreModules() {{}},
  requireOperatorSession() {{ return true; }}, setMobileView() {{}},
  stripDescriptionFormatting(value) {{ return String(value || ''); }},
  syncMobileMorePanelChrome() {{}}, withAccessToken(value) {{ return value; }},
}};
const exported = auxiliaryFactory({{state, els, api, setStatus() {{}}, shared}});

(async () => {{
  await exported.openDisplayDashboardMessageEditor();
  assert.equal(state.displayDashboardMessage.revision, 'dashboard-r1');
  assert.equal(els.displayDashboardMessageEditor.innerHTML, '<b>ready</b>');
  assert.equal(dashboardFocused, true);
  assert.equal(modalCalls.includes('display-dashboard-message'), true);

  deferDashboard = true;
  state.modalStack = [{{key: 'settings'}}];
  const staleDashboard = exported.openDisplayDashboardMessageEditor();
  state.modalStack = [];
  deferredDashboardResolve({{message_board: {{revision: 'stale-r2', body_html: 'stale', image_file_ids: []}}}});
  await staleDashboard;
  assert.equal(state.displayDashboardMessage.revision, 'dashboard-r1');
  assert.equal(modalCalls.filter((name) => name === 'display-dashboard-message').length, 1);

  await exported.loadSharedFiles({{openModal: true}});
  assert.deepEqual(state.sharedFiles, []);
  assert.equal(els.sharedFilesMeta.textContent.startsWith('0 B / 1024 B'), true);
  sharedFilesOpen = false;
  state.modalStack = [{{key: 'settings'}}];
  await exported.openSharedFilesModal();
  assert.equal(sharedFilesCloseFocused, true);
  assert.equal(els.sharedFilesModal.dataset.sharedFilesReady, 'true');
  assert.equal(modalCalls.includes('shared-files'), true);
      assert.deepEqual(calls, [
        '/api/get_display_dashboard',
        '/api/get_display_dashboard',
        '/api/list_shared_files',
    '/api/list_shared_files',
  ]);
  console.log('auxiliary explicit context verified');
}})().catch((error) => {{ console.error(error); process.exitCode = 1; }});
"""
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_loader_once_initialization_retry_and_viewer_invalidation(self) -> None:
        loader = (ROOT / "src/minimal_kanban/web_app_assets/source/module_loader.js").read_text(
            encoding="utf-8"
        )
        script = (
            """
const assert = require('node:assert/strict');
const BOARD_MODULE_MANIFEST = {inventory:'/inventory.js',payroll:'/payroll.js',printing:'/printing.js',cash_journal:'/journal.js',auxiliary:'/auxiliary.js'};
const state={viewerStateGeneration:0,editingId:'A',modalStack:[],mobileView:'more',mobileMorePanel:'',mobileMorePanelIntent:null}, els={};
const scripts=[],statuses=[],calls=[];
let initialized=0,resets=0;
const window={};
const document={createElement(){return {remove(){this.removed=true;}};},head:{appendChild(script){scripts.push(script);}}};
async function api(){return {};}
function setStatus(message){statuses.push(message);}
function buildBoardModuleSharedContext(){return {};}
function claimMobileMorePanelIntent(){const intent={};state.mobileMorePanelIntent=intent;return intent;}
function isModalOpen(key){return state.modalStack.some(entry=>entry.key===key);}
"""
            + loader
            + """
(async()=>{
  const first=ensureBoardModule('inventory'),second=ensureBoardModule('inventory');
  assert.equal(first,second);assert.equal(scripts.length,1);
  window.registerBoardModule('inventory',context=>{assert.equal(context.state,state); initialized++;return {open:value=>calls.push(value),resetViewer:()=>resets++};});
  scripts[0].onload(); await first;
  invokeBoardModule('inventory','open',['loaded']);
  assert.deepEqual(calls,['loaded']);assert.equal(initialized,1);
  resetBoardModules();await ensureBoardModule('inventory');assert.equal(resets,1);assert.equal(scripts.length,1);
  const failed=ensureBoardModule('payroll');scripts.at(-1).onerror();await assert.rejects(failed);
  const retry=ensureBoardModule('payroll');assert.equal(scripts.length,3);
  window.registerBoardModule('payroll',()=>({open:()=>calls.push('payroll')}));scripts.at(-1).onload();await retry;
  const stale=invokeBoardModule('printing','open',['old']);
  state.viewerStateGeneration++;
  const current=invokeBoardModule('printing','open',['current']);
  window.registerBoardModule('printing',()=>({open:value=>calls.push(value)}));scripts.at(-1).onload();
  await Promise.all([stale,current]);assert.equal(calls.includes('old'),false);assert.equal(calls.includes('current'),true);
  const obsolete=invokeBoardModule('cash_journal','open',[]);state.viewerStateGeneration++;
  scripts.at(-1).onerror();await obsolete;assert.deepEqual(statuses,[]);
  const generation=state.viewerStateGeneration;
  assert.equal(invokeBoardModule('cash_journal','close',[],true),true);
  assert.equal(state.viewerStateGeneration,generation);
  const scriptCount=scripts.length;
  assert.equal(invokeBoardModule('auxiliary','handleSharedFilesGlobalKeydown',[],true),true);
  assert.equal(scripts.length,scriptCount,'passive auxiliary handler loaded the module');
  const firstSettings={key:'settings'};state.modalStack=[firstSettings];
  const staleEditor=invokeBoardModule('auxiliary','openDisplayDashboardMessageEditor',[]);
  const staleArchive=invokeBoardModule('auxiliary','openMobileArchivePanel',[]);
  state.mobileMorePanel='clients';state.mobileMorePanelIntent={};
  state.modalStack=[{key:'settings'}];
  window.registerBoardModule('auxiliary',(context)=>{assert.deepEqual(context.shared,{});return {openDisplayDashboardMessageEditor:()=>calls.push('stale-editor'),openMobileArchivePanel:()=>calls.push('stale-archive'),openSharedFilesModal:()=>calls.push('auxiliary')};});scripts.at(-1).onload();
  await staleEditor;assert.equal(calls.includes('stale-editor'),false);
  await staleArchive;assert.equal(calls.includes('stale-archive'),false);
  const auxiliary=invokeBoardModule('auxiliary','openSharedFilesModal',[]);
  await auxiliary;assert.equal(calls.includes('auxiliary'),true);
  console.log('module lifecycle verified');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_lazy_mobile_panels_keep_the_latest_navigation_intent(self) -> None:
        loader = (ROOT / "src/minimal_kanban/web_app_assets/source/module_loader.js").read_text(
            encoding="utf-8"
        )
        for signature in (
            "function openMobileClientsPanel() {\n      claimMobileMorePanelIntent();",
            "function closeMobileMorePanel() {\n      claimMobileMorePanelIntent();",
            "function setMobileView(view) {",
        ):
            self.assertIn(signature, BOARD_WEB_APP_JS)
        script = (
            """
const assert = require('node:assert/strict');
const BOARD_MODULE_MANIFEST = {auxiliary:'/auxiliary.js',payroll:'/payroll.js',aba:'/aba.js'};
const state={viewerStateGeneration:0,operatorSessionToken:'session-a',editingId:'',modalStack:[],mobileView:'more',mobileMorePanel:'',mobileMorePanelIntent:null};
const els={},scripts=[],calls=[],window={};
const document={createElement(){return {remove(){}};},head:{appendChild(script){scripts.push(script);}}};
async function api(){return {};}
function setStatus(){}
function buildBoardModuleSharedContext(){return {};}
function claimMobileMorePanelIntent(){const intent={};state.mobileMorePanelIntent=intent;return intent;}
"""
            + loader
            + """
(async()=>{
  const staleArchive=invokeBoardModule('auxiliary','openMobileArchivePanel',[]);
  claimMobileMorePanelIntent();state.mobileMorePanel='clients';
  window.registerBoardModule('auxiliary',()=>({
    openMobileArchivePanel:()=>{state.mobileMorePanel='archive';calls.push('archive');},
    openMobileSharedFilesPanel:()=>{state.mobileMorePanel='files';calls.push('files');},
  }));
  scripts[0].onload();await staleArchive;
  assert.equal(state.mobileMorePanel,'clients');assert.equal(calls.includes('archive'),false);

  const staleEmployee=invokeBoardModule('payroll','openMobileEmployeesPanel',[]);
  invokeBoardModule('auxiliary','openMobileSharedFilesPanel',[]);
  window.registerBoardModule('payroll',()=>({
    openMobileEmployeesPanel:()=>{state.mobileMorePanel='employees';calls.push('employees');},
  }));
  scripts[1].onload();await staleEmployee;
  assert.equal(state.mobileMorePanel,'files');assert.equal(calls.includes('employees'),false);

  const staleAba=invokeBoardModule('aba','openMobileArchivePanel',[]);
  state.mobileView='inventory';claimMobileMorePanelIntent();
  state.mobileView='more';claimMobileMorePanelIntent();
  window.registerBoardModule('aba',()=>({
    openMobileArchivePanel:()=>{state.mobileMorePanel='archive';calls.push('aba');},
  }));
  scripts[2].onload();await staleAba;
  assert.equal(state.mobileMorePanel,'files');assert.equal(calls.includes('aba'),false);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
