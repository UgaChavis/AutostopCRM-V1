from __future__ import annotations

import base64
import hashlib
import json
from importlib import resources

from ..printing.web_module import (
    PRINTING_WEB_MODULE_HTML,
    PRINTING_WEB_MODULE_SCRIPT,
    PRINTING_WEB_MODULE_STYLE,
)
from .module_assets import (
    _read_source_chunk,
    build_board_module_assets,
    read_board_source,
    read_browser_source,
)

BOARD_WEB_APP_CONTRACT_TEXT = "".join(
    [
        _read_source_chunk("document_head_start.html"),
        _read_source_chunk("base_styles.css"),
        PRINTING_WEB_MODULE_STYLE,
        _read_source_chunk("post_printing_styles_and_body.html"),
        PRINTING_WEB_MODULE_HTML,
        read_board_source("app_main_before_printing.js"),
        _read_source_chunk("cashbox_transactions.js"),
        _read_source_chunk("cashbox_transfer.js"),
        _read_source_chunk("cash_journal.js"),
        PRINTING_WEB_MODULE_SCRIPT,
        _read_source_chunk("app_main_after_printing.js"),
    ]
)


def _split_board_document(document: str) -> tuple[str, str, str, str, str]:
    head, style_marker, after_style = document.partition("  <style>\n")
    styles, style_end_marker, after_styles = after_style.partition("  </style>")
    markup, script_marker, after_script = after_styles.partition("  <script>\n")
    script, script_end_marker, tail = after_script.rpartition("  </script>")
    if not all((style_marker, style_end_marker, script_marker, script_end_marker)):
        raise RuntimeError("Board web document markers are incomplete.")
    return head, styles, markup, script, tail


def _fingerprinted_path(kind: str, content: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"/assets/board.{digest}.{kind}"


(_RUNTIME_DOCUMENT, BOARD_WEB_APP_MODULES, BOARD_WEB_APP_MODULE_MANIFEST) = (
    build_board_module_assets(
        BOARD_WEB_APP_CONTRACT_TEXT, PRINTING_WEB_MODULE_SCRIPT, _fingerprinted_path
    )
)


(
    _BOARD_HEAD,
    BOARD_WEB_APP_CSS,
    _BOARD_MARKUP,
    BOARD_WEB_APP_JS,
    _BOARD_TAIL,
) = _split_board_document(_RUNTIME_DOCUMENT)

BOARD_WEB_APP_CSS_PATH = _fingerprinted_path("css", BOARD_WEB_APP_CSS)
BOARD_WEB_APP_JS_PATH = _fingerprinted_path("js", BOARD_WEB_APP_JS)

BOARD_WEB_APP_HTML = "".join(
    [
        _BOARD_HEAD,
        f'  <link rel="stylesheet" href="{BOARD_WEB_APP_CSS_PATH}">\n',
        f'  <link rel="preload" as="script" href="{BOARD_WEB_APP_JS_PATH}">\n',
        _BOARD_MARKUP,
        f'  <script defer src="{BOARD_WEB_APP_JS_PATH}"></script>',
        _BOARD_TAIL,
    ]
)


DISPLAY_DASHBOARD_HTML = _read_source_chunk("display_dashboard.html")


# The public shell contains no topology. The API serves this dataset only to
# authenticated browser operators, using the existing infrastructure route.
MODULE_MAP_HTML = _read_source_chunk("module_map.html")


def _manager_fonts() -> str:
    """Bundle OFL variable fonts only in the standalone map, including offline clients."""
    root = resources.files(__package__).joinpath("source", "fonts")
    rules = []
    for family, slug in (("Inter", "inter"), ("JetBrains Mono", "jetbrains-mono")):
        for subset, chars in (("latin", "U+0000-03FF,U+2000-2BFF"), ("cyrillic", "U+0400-052F")):
            data = root.joinpath(f"{slug}-{subset}-wght-normal.woff2").read_bytes()
            encoded = base64.b64encode(data).decode("ascii")
            rules.append(
                f"@font-face{{font-family:'{family}';font-weight:100 800;font-display:swap;"
                f"unicode-range:{chars};src:url(data:font/woff2;base64,{encoded}) format('woff2')}}"
            )
    return "\n".join(rules)


MANAGER_STRUCTURE_HTML = read_browser_source("manager_structure.html").replace(
    "/* manager-fonts */", _manager_fonts()
)
MODULE_MAP_INFRASTRUCTURE = json.loads(_read_source_chunk("manager_infrastructure.json"))
TELEGRAM_AGENT_BEHAVIOR_HTML = _read_source_chunk("telegram_agent_behavior.html")
TELEGRAM_AGENT_BEHAVIOR = json.loads(_read_source_chunk("telegram_agent_behavior.json"))
