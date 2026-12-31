"""Source expansion and content-addressed optional browser modules."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from functools import cache
from importlib import resources


@cache
def _read_source_chunk(name: str) -> str:
    """Load an immutable package resource once per process."""
    return resources.files(__package__).joinpath("source", name).read_text(encoding="utf-8")


_LAZY_GROUPS = {
    "card_save": (
        "card_save_state.js",
        "card_seen_state.js",
        "card_client_creation.js",
        "client_profile_save.js",
        "client_vehicle_mutations.js",
    ),
    "board_moves": ("board_moves.js",),
    "payroll": (
        "employees_markup.js",
        "employee_money_state.js",
        "payroll_workspace.js",
        "employees_mobile.js",
    ),
    "inventory": (
        "inventory_edit_state.js",
        "inventory_material_state.js",
        "inventory_workspace.js",
    ),
    "cashbox_ops": ("cashbox_money_state.js", "cashbox_transactions.js", "cashbox_transfer.js"),
    "cash_journal": ("cash_journal.js",),
    "auxiliary": (
        "operator_admin_persistence.js",
        "display_dashboard_workspace.js",
        "sticky_mutations.js",
        "shared_files_workspace.js",
        "mobile_auxiliary_workspace.js",
    ),
}
_PASSIVE_MODULE_FUNCTIONS = {
    "clearDisplayDashboardImageDrafts",
    "syncEmployeesReadOnlyWorkspaceUi",
    "renderMobileEmployeesPanel",
    "renderMobileInventory",
    "renderMobileArchivePanel",
    "renderMobileSharedFilesPanel",
    "confirmDiscardEmployeeChanges",
    "handleSharedFilesPaste",
    "hideSharedFilesContextMenu",
    "handleSharedFilesDocumentClick",
    "handleSharedFilesGlobalKeydown",
}

_AUXILIARY_SHARED_NAMES = (
    "ATTACHMENT_MIME_TO_EXTENSION",
    "DISPLAY_DASHBOARD_MAX_IMAGES",
    "SHARED_FILE_UPLOAD_MAX_SIZE_BYTES",
    "applyArchivedCardPatch",
    "applyStickySnapshot",
    "archivedCardsTotal",
    "arrayBufferToBase64",
    "attachmentExtension",
    "attachmentMimeTypeFromExtension",
    "captureViewerRequestContext",
    "cardFilesApi",
    "cardHeading",
    "clipboardAttachmentName",
    "columnLabelById",
    "downloadAttachment",
    "escapeHtml",
    "fetchAttachmentBlob",
    "filesFromTransfer",
    "filteredArchiveCards",
    "finiteNonNegativeNumber",
    "finiteNumber",
    "formatBytes",
    "formatDate",
    "isModalOpen",
    "loadArchive",
    "maybeOpenModal",
    "normalizeAttachmentMimeType",
    "openMobileCardDetail",
    "popModal",
    "pushModal",
    "refreshSnapshot",
    "renderMobileMore",
    "renderMobileMoreModules",
    "requireOperatorSession",
    "setMobileView",
    "stripDescriptionFormatting",
    "syncMobileMorePanelChrome",
    "withAccessToken",
)

_CASHBOX_OPS_SHARED_NAMES = (
    "abortCashboxesLoad",
    "beginCashboxMoneyRequest",
    "CASHBOX_CANCEL_REASON_MIN_LENGTH",
    "cashboxBalanceDisplay",
    "cashboxBalanceMinor",
    "cashboxBalanceSign",
    "cashboxExpenseNoteIsValid",
    "cashboxNotificationViewerGuard",
    "cashboxViewHasPage",
    "currentCashboxSummary",
    "operatorCanAccessEmployeesCashboxes",
    "showCashboxPage",
    "cashboxFormatMinorAmount",
    "cashboxTransactionById",
    "cashboxTransactionCanBeCancelled",
    "escapeHtml",
    "loadMoreCashboxTransactions",
    "maybeOpenModal",
    "popModal",
    "refreshCashboxesAfterMoneyMutation",
    "renderMobileCashboxes",
    "requireEmployeesCashboxesAccess",
    "repairOrderParseNumber",
)


def _function_names(source: str) -> list[str]:
    return re.findall(r"^    (?:async )?function ([A-Za-z_$][\w$]*)\(", source, re.MULTILINE)


def _function_chunk(source: str, name: str) -> str:
    match = re.search(
        rf"^    (?:async )?function {re.escape(name)}\(.*?^    }}\n",
        source,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise RuntimeError(f"Missing board helper: {name}")
    return match.group()


_CASH_JOURNAL_CORE = _function_chunk(_read_source_chunk("cash_journal.js"), "cashJournalLinkFlags")


def _module_proxies(group: str, source: str, public_names: set[str]) -> str:
    proxies = []
    module_name = json.dumps(group)
    for name in _function_names(source):
        if name == "cashJournalLinkFlags" or name not in public_names:
            continue
        if (group, name) == ("card_save", "hasConfirmedCardSeenReceipt"):
            # Opening a card checks this synchronously before any receipt can exist.
            call = f"boardModuleRecords.get({module_name})?.exports?.{name}(...args) ?? false"
        else:
            passive = (
                ", true" if name.startswith("close") or name in _PASSIVE_MODULE_FUNCTIONS else ""
            )
            call = f"invokeBoardModule({module_name}, {json.dumps(name)}, args{passive})"
        proxies.append(f"    function {name}(...args) {{ return {call}; }}")
    return "\n".join(proxies)


def _expand_board_source(
    name: str,
    *,
    proxies: dict[str, str] | None,
    include_stack: tuple[str, ...],
) -> str:
    if name in include_stack:
        chain = " -> ".join((*include_stack, name))
        raise RuntimeError(f"Cyclic board source include: {chain}")

    source = _read_source_chunk(name)
    next_stack = (*include_stack, name)
    if proxies is not None and name in proxies:
        eager = "\n".join(
            _expand_board_source(child, proxies=None, include_stack=next_stack)
            for child in re.findall(r"^    // @include ([a-z_]+\.js)$", source, flags=re.MULTILINE)
        )
        return eager + "\n" + proxies[name]
    return re.sub(
        r"^    // @include ([a-z_]+\.js)$",
        lambda match: _expand_board_source(
            match.group(1), proxies=proxies, include_stack=next_stack
        ),
        source,
        flags=re.MULTILINE,
    )


def read_browser_source(name: str) -> str:
    """Expand packaged browser resources with the same guarded include loader."""
    return _expand_board_source(name, proxies=None, include_stack=())


def read_board_source(name: str, *, proxies: dict[str, str] | None = None) -> str:
    return _expand_board_source(name, proxies=proxies, include_stack=())


def _module_script(group: str, source: str, public_names: set[str]) -> str:
    if group == "cash_journal":
        count = source.count(_CASH_JOURNAL_CORE)
        if count != 1:
            raise RuntimeError(
                f"Expected exactly one cashJournalLinkFlags helper in cash_journal module; found {count}"
            )
        source = source.replace(_CASH_JOURNAL_CORE, "", 1)
    if group == "printing":
        bridge = "printRepairOrderDraft = function() { return openRepairOrderPrintWorkspace(); };"
        count = source.count(bridge)
        if count != 1:
            raise RuntimeError(
                f"Expected exactly one printRepairOrderDraft bridge in printing module; found {count}"
            )
        source = source.replace(
            bridge,
            "function printRepairOrderDraft(prepared = null) { "
            "return openRepairOrderPrintWorkspace("
            "typeof prepared?.isCurrent === 'function' ? prepared : null"
            "); }",
            1,
        )
    exports = [name for name in _function_names(source) if name in public_names]
    reset = ""
    if group == "printing":
        reset = """
    const initialPrintState = JSON.parse(JSON.stringify(repairOrderPrintState));
    function resetViewer() {
      resetPrintAsyncContext();
      [printTemplatePreviewTimer, manualPrintPreviewTimer, regulatedPrintPreviewTimer, completionActPreviewTimer].forEach((timer) => window.clearTimeout(timer));
      Object.assign(repairOrderPrintState, JSON.parse(JSON.stringify(initialPrintState)));
      [printEls.modal, printEls.templateModal, printEls.inspectionSheetModal, printEls.completionActModal].forEach((modal) => modal?.classList.remove('is-open'));
    }
"""
        exports.append("resetViewer")
    if group == "auxiliary":
        reset = """
    function resetViewer() {
      releaseDisplayDashboardControls();
      displayDashboardMessageWrite = null;
      stickyWriteCheckpoints.clear();
      sharedFilesUploadCheckpoint = null;
      sharedFilesClipboardCheckpoint = null;
      operatorUserDeleteCheckpoints.clear();
      operatorUserSaveCheckpoints.clear();
      operatorEmployeeBindingCheckpoints.clear();
      operatorAdminWriteViewerKey = '';
    }
"""
        exports.append("resetViewer")
    if group == "cashbox_ops":
        reset = """
    function resetViewer() {
      state.cashboxMoneyRequest?.release();
      cashboxMoneyCheckpoints.clear();
    }
"""
        exports.append("resetViewer")
    if group == "payroll":
        reset = """
    function resetViewer() {
      releaseEmployeeMoneyControls();
      employeeMoneyCheckpoints.clear();
      employeeSaveCheckpoints.clear();
    }
"""
        exports.append("resetViewer")
    if group == "inventory":
        reset = """
    function resetViewer() {
      resetInventoryEditor();
    }
"""
        exports.append("resetViewer")
    shared_context = ""
    if group == "auxiliary":
        shared_context = (
            "    const {\n"
            + "".join(f"      {name},\n" for name in _AUXILIARY_SHARED_NAMES)
            + "    } = context.shared;\n"
        )
    if group == "cashbox_ops":
        shared_context = (
            "    const {\n"
            + "".join(f"      {name},\n" for name in _CASHBOX_OPS_SHARED_NAMES)
            + "    } = context.shared;\n"
        )
    return (
        f"window.registerBoardModule({json.dumps(group)}, function(context) {{\n"
        "    const {state, els, api, setStatus} = context;\n"
        + shared_context
        + source
        + reset
        + "\n    return {"
        + ", ".join(exports)
        + "};\n});\n"
    )


def _public_function_names(contract_text: str) -> dict[str, set[str]]:
    # Each lazy source occurs once in the expanded board. A reference in a
    # different lazy group also needs a proxy in the main script.
    identifiers = re.compile(r"\b[A-Za-z_$][\w$]*\b")
    total = Counter(identifiers.findall(contract_text))
    public = {}
    for group, sources in _LAZY_GROUPS.items():
        local = Counter()
        for name in sources:
            local.update(identifiers.findall(read_board_source(name)))
        public[group] = {
            function
            for name in sources
            for function in _function_names(_read_source_chunk(name))
            if total[function] > local[function]
        }
    return public


def _compact_element_bindings(bindings: str) -> str:
    """Emit each literal ID once and leave all other expressions unchanged."""
    output = []
    ids = []

    def flush():
        if ids:
            output.append(
                f"      ...Object.fromEntries('{' '.join(ids)}'.split(' ').map("
                "id => [id, document.getElementById(id)])),"
            )
            ids.clear()

    for line in bindings.split("\n"):
        match = re.fullmatch(r"      ([A-Za-z_$][\w$]*): document\.getElementById\('\1'\),", line)
        if match and match[1] != "__proto__":
            ids.append(match[1])
        else:
            flush()
            output.append(line)
    flush()
    return "\n".join(output)


def fingerprinted_path(kind: str, content: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"/assets/board.{digest}.{kind}"


def build_board_module_assets(
    contract_text: str, printing_script: str
) -> tuple[str, dict[str, str], dict[str, str]]:
    public_names = _public_function_names(contract_text)
    module_sources = {
        group: _module_script(
            group,
            "\n".join(_read_source_chunk(name) for name in sources),
            public_names[group],
        )
        for group, sources in _LAZY_GROUPS.items()
    }
    module_sources["printing"] = _module_script(
        "printing", printing_script, {"printRepairOrderDraft"}
    )
    manifest = {group: fingerprinted_path("js", source) for group, source in module_sources.items()}
    modules = {manifest[group]: source for group, source in module_sources.items()}
    proxies = {
        name: _module_proxies(group, _read_source_chunk(name), public_names[group])
        for group, sources in _LAZY_GROUPS.items()
        for name in sources
    }
    runtime_document = (
        contract_text.replace(
            read_board_source("app_main_before_printing.js"),
            read_board_source("app_main_before_printing.js", proxies=proxies),
        )
        .replace(
            _read_source_chunk("cashbox_transactions.js"),
            proxies["cashbox_transactions.js"],
        )
        .replace(
            _read_source_chunk("cashbox_transfer.js"),
            proxies["cashbox_transfer.js"],
        )
        .replace(
            _read_source_chunk("cash_journal.js"),
            _CASH_JOURNAL_CORE + proxies["cash_journal.js"],
        )
        .replace(
            printing_script,
            "    function printRepairOrderDraft(...args) { return invokeBoardModule('printing', 'printRepairOrderDraft', args); }\n",
        )
        .replace(
            "  <script>\n",
            "  <script>\n    const BOARD_MODULE_MANIFEST = "
            + json.dumps(manifest, separators=(",", ":"))
            + ";\n"
            + _read_source_chunk("module_loader.js"),
            1,
        )
    )

    # Most fixed DOM IDs are also their keys. Group only consecutive exact
    # matches so selectors and aliased IDs keep their original lookup order.
    before, marker, rest = runtime_document.partition("    const els = {\n")
    bindings, end, tail = rest.partition("\n    };")
    if marker and end:
        bindings = _compact_element_bindings(bindings)
        runtime_document = before + marker + bindings + end + tail
    return runtime_document, modules, manifest
