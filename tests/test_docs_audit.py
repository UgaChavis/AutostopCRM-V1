from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import AbstractContextManager
from functools import cache
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "docs_audit.py"


@cache
def load_docs_audit_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("docs_audit", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError("docs_audit.py is importable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def isolate_skill_option_audit(
    module: ModuleType,
) -> AbstractContextManager[dict[str, object]]:
    """Keep skill routing real; these tree-wide stages have dedicated coverage."""
    return patch.multiple(
        module,
        _scan_retired_candidate_issues=lambda _root: [],
        _check_mcp_guide_gateway_surface=lambda _root: [],
        _check_script_instruction_text=lambda _root: [],
    )


class DocsAuditTests(unittest.TestCase):
    def test_historical_reports_are_classified_and_still_validate_links(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            report = root / "docs/reports/review.md"
            report.parent.mkdir(parents=True)
            report.write_text("# Historical review\n[Evidence](missing.md)\n", encoding="utf-8")
            with patch.object(module, "_iter_git_tracked_files", return_value=[report]):
                self.assertEqual([], module._check_unclassified_tracked_docs(root))
            self.assertEqual([], module._scan_retired_candidate_issues(root))
            issues = module._check_canonical_local_links(root)
            self.assertEqual(["canonical_doc_link_missing"], [issue.code for issue in issues])
            (report.parent / "missing.md").write_text("# Evidence\n", encoding="utf-8")
            self.assertEqual([], module._check_canonical_local_links(root))

    def test_nested_historical_reports_validate_local_and_manager_links(self) -> None:
        module = load_docs_audit_module()
        for relative in (
            "docs/reports/review.md",
            "docs/reports/2026/review.md",
            "docs/reports/2026/10/review.md",
        ):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir) / "crm"
                manager_root = Path(temp_dir) / "manager"
                manager_root.mkdir()
                report = root / relative
                report.parent.mkdir(parents=True)
                report.write_text(
                    "# Historical review\n[Evidence](missing.md)\n"
                    "[Manager](https://github.com/UgaChavis/AutostopManager/"
                    "blob/AutostopManager/docs/missing.md)\n",
                    encoding="utf-8",
                )
                with patch.object(module, "_iter_git_tracked_files", return_value=[report]):
                    self.assertEqual([], module._check_unclassified_tracked_docs(root))
                self.assertEqual(
                    ["canonical_doc_link_missing"],
                    [issue.code for issue in module._check_canonical_local_links(root)],
                )
                self.assertEqual(
                    ["manager_repository_link_missing"],
                    [
                        issue.code
                        for issue in module._check_manager_repository_file_links(root, manager_root)
                    ],
                )
                (report.parent / "missing.md").write_text("# Evidence\n", encoding="utf-8")
                manager_target = manager_root / "docs/missing.md"
                manager_target.parent.mkdir()
                manager_target.write_text("# Manager\n", encoding="utf-8")
                self.assertEqual([], module._check_canonical_local_links(root))
                self.assertEqual(
                    [], module._check_manager_repository_file_links(root, manager_root)
                )

    def test_docs_audit_passes_current_tree(self) -> None:
        module = load_docs_audit_module()

        issues = module.audit(ROOT)

        self.assertEqual([], issues)

    def test_manager_cross_links_do_not_read_sources_outside_crm(self) -> None:
        module = load_docs_audit_module()
        for relative in (
            "AGENTS.md",
            "docs/reports/review.md",
            "docs/reports/2026/review.md",
            "src/minimal_kanban/web_app_assets/source/manager_infrastructure.json",
        ):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir) / "crm"
                manager_root = Path(temp_dir) / "manager"
                manager_root.mkdir()
                outside = Path(temp_dir) / "private.md"
                outside.write_text(
                    "[Private](https://github.com/UgaChavis/AutostopManager/"
                    "blob/AutostopManager/docs/missing.md)\n",
                    encoding="utf-8",
                )
                alias = root / relative
                alias.parent.mkdir(parents=True)
                try:
                    alias.symlink_to(outside)
                except (OSError, NotImplementedError):
                    self.skipTest("symlink creation is unavailable")
                with patch.object(module, "_read_text", wraps=module._read_text) as read:
                    issues = module._check_manager_repository_file_links(root, manager_root)
                self.assertEqual(
                    ["manager_repository_source_outside_root"], [i.code for i in issues]
                )
                read.assert_not_called()

    def test_crm_module_gateway_card_tracks_public_tool_names(self) -> None:
        module = load_docs_audit_module()
        names = sorted(module.load_gateway_expected_tools(ROOT))
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "docs/agent/module_operations/crm_gateway.md"
            path.parent.mkdir(parents=True)
            path.write_text(" ".join(f"`{name}`" for name in names[:-1]), encoding="utf-8")
            issues = module._check_crm_module_gateway_catalog(Path(temp_dir))

        self.assertEqual(["crm_module_gateway_tools_missing"], [item.code for item in issues])
        self.assertIn(names[-1], issues[0].detail)

    def test_crm_module_command_card_tracks_entrypoints(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            scripts = root / "scripts"
            scripts.mkdir()
            (scripts / "example.py").write_text(
                'if __name__ == "__main__":\n    pass\n', encoding="utf-8"
            )
            (scripts / "helper.py").write_text("def helper(): pass\n", encoding="utf-8")
            (scripts / "operator.ps1").write_text("param()\n", encoding="utf-8")
            path = root / "docs/agent/module_operations/crm_commands.md"
            path.parent.mkdir(parents=True)
            path.write_text("`example.py`\n", encoding="utf-8")

            issues = module._check_crm_module_command_catalog(root)

        self.assertEqual(["crm_module_commands_missing"], [item.code for item in issues])
        self.assertIn("operator.ps1", issues[0].detail)
        self.assertNotIn("helper.py", issues[0].detail)

    def test_crm_mcp_surface_unions_server_and_registrar_sources(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            for relative_path, tool_name in (
                ("src/minimal_kanban/mcp/server.py", "server_tool"),
                (
                    "src/minimal_kanban/mcp/connector_diagnostics.py",
                    "diagnostic_tool",
                ),
                (
                    "src/minimal_kanban/mcp/board_reads.py",
                    "board_read_tool",
                ),
                (
                    "src/minimal_kanban/mcp/board_column_writes.py",
                    "board_column_write_tool",
                ),
                (
                    "src/minimal_kanban/mcp/board_sticky_writes.py",
                    "board_sticky_write_tool",
                ),
                (
                    "src/minimal_kanban/mcp/board_card_timer_writes.py",
                    "board_card_timer_write_tool",
                ),
                (
                    "src/minimal_kanban/mcp/repair_order_row_writes.py",
                    "repair_order_row_write_tool",
                ),
                (
                    "src/minimal_kanban/mcp/card_attachment_reads.py",
                    "card_attachment_read_tool",
                ),
                (
                    "src/minimal_kanban/mcp/shared_file_reads.py",
                    "shared_file_read_tool",
                ),
                (
                    "src/minimal_kanban/mcp/shared_file_writes.py",
                    "shared_file_write_tool",
                ),
            ):
                source_path = temp_root / relative_path
                source_path.parent.mkdir(parents=True, exist_ok=True)
                source_path.write_text(
                    '@server.tool(name="' + tool_name + '")\n'
                    "def registered_tool():\n"
                    "    return None\n",
                    encoding="utf-8",
                )

            with patch.object(
                module,
                "load_crm_registry_tools",
                return_value={
                    "server_tool",
                    "diagnostic_tool",
                    "board_read_tool",
                    "board_column_write_tool",
                    "board_sticky_write_tool",
                    "board_card_timer_write_tool",
                    "repair_order_row_write_tool",
                    "card_attachment_read_tool",
                    "shared_file_read_tool",
                    "shared_file_write_tool",
                },
            ):
                issues = module._check_crm_mcp_surface(temp_root)

        self.assertEqual([], issues)

    def test_manager_instruction_scan_uses_explicit_runtime_inventory(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            manager_root = Path(temp_dir)
            (manager_root / "AGENTS.md").write_text(
                "Do not use bootstrap_context.\n",
                encoding="utf-8",
            )
            retired = manager_root / "docs" / "agent" / "knowledge_base_index.md"
            retired.parent.mkdir(parents=True)
            retired.write_text("Use start_manager_run.\n", encoding="utf-8")

            issues = module._manager_instruction_issues(manager_root, ["AGENTS.md"])

        self.assertEqual({"direct_legacy_crm_instruction"}, {issue.code for issue in issues})

    def test_docker_image_keeps_canonical_root_docs_for_server_audit(self) -> None:
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        rules = {line.strip() for line in dockerignore if line.strip() and not line.startswith("#")}

        self.assertIn("*.md", rules)
        self.assertIn("!AGENTS.md", rules)
        self.assertIn("!README.md", rules)
        self.assertIn("!API_GUIDE.md", rules)
        self.assertIn("!MCP_GUIDE.md", rules)
        self.assertIn("!CHATGPT_CONNECTOR_SETUP.md", rules)
        self.assertIn("!docs/OPERATIONS_RUNBOOK.md", rules)

    @unittest.skipUnless(
        os.environ.get("AUTOSTOPCRM_DOCKER_CONTEXT_TESTS") == "1",
        "Set AUTOSTOPCRM_DOCKER_CONTEXT_TESTS=1 to verify packaging with real Docker BuildKit",
    )
    def test_real_docker_context_excludes_history_and_preserves_canonical_link_audit(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source"
            source.mkdir()
            (source / ".dockerignore").write_bytes((ROOT / ".dockerignore").read_bytes())
            (source / "Dockerfile").write_text("FROM scratch\nCOPY . /app\n", encoding="utf-8")
            canonical = (
                *module.CRM_CANONICAL_DOCS,
                "docs/agent/module_operations/README.md",
                "docs/agent/module_operations/manager_structure.md",
            )
            for relative in canonical:
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# Canonical instruction\n", encoding="utf-8")
            skill = source / "tools/codex/skills/autostopcrm-maintain/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("# Source-only skill\n", encoding="utf-8")
            reports = (
                "docs/reports/review.md",
                "docs/reports/2026/10/review.md",
                "tech_debt/CONTINUOUS_REVIEW.md",
            )
            for relative in reports:
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                link = os.path.relpath(skill, path.parent).replace(os.sep, "/")
                path.write_text(f"# Historical review\n[Evidence]({link})\n", encoding="utf-8")
            self.assertEqual([], module._check_canonical_local_links(source))
            skill.unlink()
            issues = module._check_canonical_local_links(source)
            self.assertEqual(set(reports), {issue.path for issue in issues})
            self.assertEqual({"canonical_doc_link_missing"}, {issue.code for issue in issues})
            skill.write_text("# Source-only skill\n", encoding="utf-8")
            exported = Path(temp_dir) / "exported"
            result = subprocess.run(
                [
                    "docker",
                    "buildx",
                    "build",
                    "--network=none",
                    "--progress=plain",
                    "--output",
                    f"type=local,dest={exported}",
                    str(source),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            self.assertEqual(0, result.returncode, (result.stdout + result.stderr)[-4096:])
            packaged = exported / "app"
            for relative in canonical:
                self.assertTrue((packaged / relative).is_file(), relative)
            self.assertFalse((packaged / "tools/codex").exists())
            self.assertEqual([], module._check_canonical_local_links(packaged))
            self.assertFalse((packaged / "docs/reports").exists())
            self.assertFalse((packaged / "tech_debt/CONTINUOUS_REVIEW.md").exists())

    def test_docs_audit_detects_missing_dockerignore_canonical_markdown_keep_rule(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / ".dockerignore").write_text(
                "*.md\n!README.md\n",
                encoding="utf-8",
            )

            issues = module._check_dockerignore_keeps_canonical_markdown(temp_root)

        self.assertEqual(
            {
                "Docker image excludes canonical documentation: !AGENTS.md",
                "Docker image excludes canonical documentation: !API_GUIDE.md",
                "Docker image excludes canonical documentation: !CHATGPT_CONNECTOR_SETUP.md",
                "Docker image excludes canonical documentation: !MCP_GUIDE.md",
                "Docker image excludes canonical documentation: !docs/OPERATIONS_RUNBOOK.md",
            },
            {issue.detail for issue in issues},
        )

    def test_docs_audit_validates_local_markdown_links(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "README.md").write_text(
                "[valid](AGENTS.md)\n[missing](docs/missing.md)\n",
                encoding="utf-8",
            )
            (temp_root / "AGENTS.md").write_text("agent rules\n", encoding="utf-8")

            issues = module._check_canonical_local_links(temp_root)

        self.assertEqual(["canonical_doc_link_missing"], [issue.code for issue in issues])
        self.assertEqual(
            "local documentation link target is missing: docs/missing.md",
            issues[0].detail,
        )

    def test_docs_audit_resolves_percent_encoded_local_links(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            docs = temp_root / "docs"
            docs.mkdir()
            (docs / "My Guide.md").write_text("space\n", encoding="utf-8")
            (docs / "Chapter#1.md").write_text("hash\n", encoding="utf-8")
            (docs / "Пример.md").write_text("unicode\n", encoding="utf-8")
            (temp_root / "README.md").write_text(
                "[space](docs/My%20Guide.md)\n"
                "[hash](docs/Chapter%231.md)\n"
                "[unicode](docs/%D0%9F%D1%80%D0%B8%D0%BC%D0%B5%D1%80.md)\n",
                encoding="utf-8",
            )

            issues = module._check_canonical_local_links(temp_root)

        self.assertEqual(issues, [])

    def test_docs_audit_rejects_percent_encoded_parent_traversal(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "README.md").write_text(
                "[outside](%2E%2E/outside.md)\n",
                encoding="utf-8",
            )

            issues = module._check_canonical_local_links(temp_root)

        self.assertEqual([issue.code for issue in issues], ["canonical_doc_link_outside_root"])

    def test_docs_audit_validates_technical_debt_links(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            tasks = temp_root / "tech_debt"
            tasks.mkdir()
            (tasks / "README.md").write_text(
                "[valid](001-task.md)\n[missing](002-missing.md)\n",
                encoding="utf-8",
            )
            (tasks / "001-task.md").write_text("task\n", encoding="utf-8")

            issues = module._check_canonical_local_links(temp_root)

        self.assertEqual(["canonical_doc_link_missing"], [issue.code for issue in issues])
        self.assertEqual("tech_debt/README.md", issues[0].path)

    def test_docs_audit_checks_used_references_without_literal_or_metadata_navigation(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "docs.md").write_text("# Document\n", encoding="utf-8")
            (root / "README.md").write_text(
                '---\nname: demo\ndescription: "[metadata](missing-meta.md)"\n---\n\n'
                "`[literal](missing-literal.md)`\n\n"
                "```md\n[example](missing-fenced.md)\n```\n\n"
                "    [example](missing-indented.md)\n\n"
                "<!-- [comment](missing-comment.md) -->\n\n"
                "![image](missing-image.png)\n"
                "![nested [alt](missing-alt.md)](missing-image.png)\n\n"
                "[visible][used]\n"
                "[encoded](docs%2Emd:1)\n\n"
                "[used]: missing-ref.md\n"
                "[unused]: missing-unused.md\n",
                encoding="utf-8",
            )
            issues = module._check_canonical_local_links(root)
        self.assertEqual(["canonical_doc_link_missing"], [issue.code for issue in issues])
        self.assertEqual(
            "local documentation link target is missing: missing-ref.md", issues[0].detail
        )

    def test_docs_audit_checks_inline_reference_and_table_links(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "README.md").write_text(
                "[inline](missing-inline.md)\n"
                "[reference][used]\n\n"
                "| Guide |\n| --- |\n| [table](missing-table.md) |\n\n"
                "[used]: missing-reference.md\n",
                encoding="utf-8",
            )
            issues = module._check_canonical_local_links(root)
        self.assertEqual(["canonical_doc_link_missing"] * 3, [issue.code for issue in issues])
        self.assertEqual(
            [
                f"local documentation link target is missing: missing-{name}.md"
                for name in ("inline", "reference", "table")
            ],
            [issue.detail for issue in issues],
        )

    def test_docs_audit_accepts_line_query_fragment_and_exactly_one_path_decode(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            docs = root / "docs"
            docs.mkdir()
            (docs / "My%20Guide.md").write_text("# Literal\nbody\n", encoding="utf-8")
            (docs / "My Guide.md").write_text("# Other\n", encoding="utf-8")
            (root / "README.md").write_text(
                "# Local heading\n\n"
                "[self](#local-heading)\n"
                "[line](docs/My%2520Guide.md:0002?download=true#literal)\n"
                "[absolute](<" + str(docs / "My%20Guide.md").replace("%", "%25") + ":1#literal>)\n"
                "[outside URI](https://example.invalid/docs.md:0#missing)\n"
                "[authority](//example.invalid/docs.md:0#missing)\n"
                "[mail](mailto:owner@example.invalid)\n",
                encoding="utf-8",
            )
            issues = module._check_canonical_local_links(root)
        self.assertEqual([], issues)

    def test_docs_audit_rejects_invalid_ascii_lines_and_lines_beyond_source_eof(self) -> None:
        module = load_docs_audit_module()
        cases = (
            ("docs.md:0", "canonical_doc_link_line_invalid"),
            ("docs.md:-1", "canonical_doc_link_line_invalid"),
            ("docs.md:+1", "canonical_doc_link_line_invalid"),
            ("docs.md:２", "canonical_doc_link_line_invalid"),
            ("docs.md:٣", "canonical_doc_link_line_invalid"),
            ("docs.md:0003", "canonical_doc_link_line_out_of_range"),
            ("docs%2Emd:3", "canonical_doc_link_line_out_of_range"),
            ("./docs.md:3#heading", "canonical_doc_link_line_out_of_range"),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "docs.md").write_text(
                "# Heading\nfirst\u2028second\x85third\u2029fourth\n", encoding="utf-8"
            )
            for destination, code in cases:
                with self.subTest(destination=destination):
                    (root / "README.md").write_text(f"[line]({destination})\n", encoding="utf-8")
                    issues = module._check_canonical_local_links(root)
                    self.assertEqual([code], [issue.code for issue in issues])
            (root / "README.md").write_text("[valid](docs.md:2#heading)\n", encoding="utf-8")
            self.assertEqual([], module._check_canonical_local_links(root))

    def test_docs_audit_counts_crlf_source_lines_without_terminal_phantom_line(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "docs.md").write_bytes(b"# Heading\r\nbody\r\n")
            (root / "README.md").write_text(
                "[valid](docs.md:2)\n[invalid](docs.md:3)\n", encoding="utf-8"
            )
            issues = module._check_canonical_local_links(root)
        self.assertEqual(["canonical_doc_link_line_out_of_range"], [issue.code for issue in issues])

    def test_docs_audit_validates_unicode_duplicate_and_html_heading_anchors(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "docs.md").write_text(
                '---\nname: ghost\ndescription: "# Metadata"\n---\n\n'
                "## Привет, мир!\n## Привет, мир!\n## Привет, мир!-1\n## Привет, мир!\n"
                "## Café *été* `Код`\n\n"
                "First\nSecond\n---\n\n"
                '<a id="explicit-anchor"></a>\n'
                '<a name="named-anchor"></a>\n'
                '<div id="div-anchor"></div>\n\n'
                '<!-- <a id="comment-ghost"></a> -->\n\n'
                '```md\n## Literal ghost\n<a id="code-ghost"></a>\n```\n',
                encoding="utf-8",
            )
            valid = (
                "привет-мир",
                "привет-мир-1",
                "привет-мир-1-1",
                "привет-мир-2",
                "café-été-код",
                "firstsecond",
                "explicit-anchor",
                "named-anchor",
                "div-anchor",
            )
            (root / "README.md").write_text(
                "\n".join(f"[valid](docs.md#{anchor})" for anchor in valid), encoding="utf-8"
            )
            self.assertEqual([], module._check_canonical_local_links(root))
            for anchor in (
                "missing",
                "metadata",
                "name-ghostdescription--metadata",
                "literal-ghost",
                "code-ghost",
                "comment-ghost",
                "café-été-Код",
            ):
                with self.subTest(anchor=anchor):
                    (root / "README.md").write_text(
                        f"[invalid](docs.md#{anchor})\n", encoding="utf-8"
                    )
                    issues = module._check_canonical_local_links(root)
                    self.assertEqual(
                        ["canonical_doc_link_anchor_missing"], [issue.code for issue in issues]
                    )

    def test_docs_audit_reuses_anchors_only_for_unchanged_text_in_one_scan(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            guide = root / "guide.md"
            guide.write_text("# First\n", encoding="utf-8")
            (root / "README.md").write_text(
                "[a](guide.md#first) [b](guide.md#next) [c](guide.md#next)\n",
                encoding="utf-8",
            )
            parse = module.visible_markdown_anchors

            def update_after_first_read(text):
                # The bounded reader preserves the platform's original line endings.
                if text.splitlines() == ["# First"]:
                    guide.write_text("# Next\n", encoding="utf-8")
                return parse(text)

            with patch.object(
                module, "visible_markdown_anchors", side_effect=update_after_first_read
            ) as anchors:
                self.assertEqual([], module._check_canonical_local_links(root))
                self.assertEqual(anchors.call_count, 2)
                issues = module._check_canonical_local_links(root)
                self.assertEqual(["canonical_doc_link_anchor_missing"], [i.code for i in issues])
                self.assertEqual(anchors.call_count, 3)

    def test_docs_audit_self_fragment_uses_the_original_document(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            docs = root / "docs/agent/module_operations"
            docs.mkdir(parents=True)
            (root / "README.md").write_text("# Root only\n", encoding="utf-8")
            (docs / "example.md").write_text(
                "# Nested only\n[valid](#nested-only)\n[invalid](#root-only)\n", encoding="utf-8"
            )
            issues = module._check_canonical_local_links(root)
        self.assertEqual(["canonical_doc_link_anchor_missing"], [issue.code for issue in issues])
        self.assertEqual("docs/agent/module_operations/example.md", issues[0].path)

    def test_docs_audit_preserves_containment_before_reading_symlink_targets(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            root = base / "repo"
            root.mkdir()
            outside = base / "outside.md"
            outside.write_text("PRIVATE_FIXTURE\n", encoding="utf-8")
            alias = root / "alias.md"
            try:
                alias.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            readme = root / "README.md"
            readme.write_text("[outside](alias.md:1#private)\n", encoding="utf-8")
            real_read = module._read_text
            reads = []

            def read_inside_only(path: Path) -> str:
                self.assertTrue(path.is_relative_to(root))
                reads.append(path)
                return real_read(path)

            with patch.object(module, "_read_text", side_effect=read_inside_only):
                issues = module._check_canonical_local_links(root)
            self.assertEqual([readme], reads)
            self.assertEqual(["canonical_doc_link_outside_root"], [issue.code for issue in issues])
            readme.unlink()
            readme.symlink_to(outside)
            with patch.object(module, "_read_text") as read:
                issues = module._check_canonical_local_links(root)
            read.assert_not_called()
            self.assertEqual(
                ["canonical_doc_source_outside_root"], [issue.code for issue in issues]
            )

    def test_docs_audit_reports_bounded_target_read_failure_without_payload(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "README.md").write_text("[line](docs.md:1)\n", encoding="utf-8")
            (root / "docs.md").write_text("PRIVATE_FIXTURE_PAYLOAD" * 3, encoding="utf-8")
            with patch.object(module, "DOCS_AUDIT_TEXT_MAX_BYTES", 32):
                issues = module._check_canonical_local_links(root)
        self.assertEqual(["canonical_doc_link_audit_error"], [issue.code for issue in issues])
        self.assertNotIn("PRIVATE_FIXTURE_PAYLOAD", repr(issues))

    def test_scan_forbidden_text_detects_stale_references(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_forbidden_text(
            ROOT / "sample.md",
            "Use MASTER-PLAN.md from C:\\Users\\User\\Desktop\\AutostopCRM-V1 "
            "and ssh -i ~/.ssh/codex_autostopcrm. "
            "Run AUTOSTOP_GIT_BRANCH=autostopcrm-v1 ./deploy.sh, "
            "--operator-username admin --operator-password admin, "
            "SMOKE_OPERATOR_USERNAME=${AUTOSTOP_SMOKE_OPERATOR_USERNAME:-${MINIMAL_KANBAN_DEFAULT_ADMIN_USERNAME:-admin}}, "
            "and --site-url http://crm.autostopcrm.ru from /root/.minimal-kanban.",
            root=ROOT,
        )

        self.assertEqual(
            {
                "missing_doc_reference",
                "stale_workspace_path",
                "stale_ssh_identity",
                "stale_deploy_env",
                "stale_smoke_credentials",
                "stale_public_http",
                "stale_container_data_path",
            },
            {issue.code for issue in issues},
        )

    def test_scan_forbidden_text_detects_removed_docs_and_deploy_flags(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_forbidden_text(
            ROOT / "sample.md",
            "Read docs/SERVER_MAP.md, run AUTOSTOP_VERIFY_PUBLIC_HTTPS=1, "
            "and remember that repair-order number corrections are maintenance-only.",
            root=ROOT,
        )

        self.assertEqual(
            {
                "missing_doc_reference",
                "stale_deploy_env",
                "stale_repair_order_correction_contract",
            },
            {issue.code for issue in issues},
        )

    def test_scan_crm_only_forbidden_text_detects_old_manager_vault_path(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_crm_only_forbidden_text(
            ROOT / "sample.md",
            "Use C:\\Users\\User\\Мой диск\\Obsidian CRM\\AutostopCRM "
            "or C:\\Users\\User\\Desktop\\Obsidian CRM\\AutostopCRM for manager knowledge.",
            root=ROOT,
        )

        self.assertEqual(["stale_workspace_path"], [issue.code for issue in issues])
        self.assertIn("manager knowledge vault", issues[0].detail)

    def test_script_instruction_scan_detects_stale_instruction_text(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            script = temp_root / "scripts" / "run_dev.ps1"
            script.parent.mkdir(parents=True)
            script.write_text(
                "Use AUTOSTOP_GIT_BRANCH=autostopcrm-v1 before deploy.\n",
                encoding="utf-8",
            )

            issues = module._check_script_instruction_text(temp_root)

        self.assertEqual(["stale_deploy_env"], [issue.code for issue in issues])
        self.assertEqual("scripts/run_dev.ps1", issues[0].path)

    def test_tracked_documentation_requires_explicit_classification(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "README.md").write_text("canonical\n", encoding="utf-8")
            (temp_root / "requirements.txt").write_text("manifest\n", encoding="utf-8")
            (temp_root / "requirements-runtime.txt").write_text(
                "runtime manifest\n", encoding="utf-8"
            )
            (temp_root / ".github").mkdir()
            (temp_root / ".github/release-rehearsal-constraints.txt").write_text(
                "pinned rehearsal manifest\n", encoding="utf-8"
            )
            (temp_root / "notes.md").write_text("unclassified\n", encoding="utf-8")
            (temp_root / "removed.md").write_text("deleted before audit\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=temp_root, check=True, capture_output=True)
            subprocess.run(
                [
                    "git",
                    "add",
                    "README.md",
                    "requirements.txt",
                    "requirements-runtime.txt",
                    ".github/release-rehearsal-constraints.txt",
                    "notes.md",
                    "removed.md",
                ],
                cwd=temp_root,
                check=True,
                capture_output=True,
            )
            (temp_root / "removed.md").unlink()

            issues = module._check_unclassified_tracked_docs(temp_root)

        self.assertEqual(["unclassified_tracked_doc"], [issue.code for issue in issues])
        self.assertEqual("notes.md", issues[0].path)

    def test_git_inventory_preserves_leading_whitespace_and_utf8_paths(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            path = temp_root / " leading.md"
            utf8_path = temp_root / "Имя.md"
            path.write_text("unclassified\n", encoding="utf-8")
            utf8_path.write_text("unclassified\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=temp_root, check=True, capture_output=True)
            subprocess.run(
                ["git", "add", "--", " leading.md", "Имя.md"],
                cwd=temp_root,
                check=True,
                capture_output=True,
            )

            files = module._iter_git_tracked_files(temp_root)

        self.assertIn(path, files)
        self.assertIn(utf8_path, files)

    def test_technical_debt_tasks_are_active_noncanonical_docs(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            task = temp_root / "tech_debt" / "001-task.md"
            task.parent.mkdir()
            task.write_text("task\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=temp_root, check=True, capture_output=True)
            subprocess.run(
                ["git", "add", "tech_debt/001-task.md"],
                cwd=temp_root,
                check=True,
                capture_output=True,
            )

            issues = module._check_unclassified_tracked_docs(temp_root)

        self.assertEqual([], issues)

    def test_superpowers_planning_docs_are_retired_artifacts(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            plan = temp_root / "docs" / "superpowers" / "plans" / "old-plan.md"
            spec = temp_root / "docs" / "superpowers" / "specs" / "old-spec.md"
            plan.parent.mkdir(parents=True)
            spec.parent.mkdir(parents=True)
            plan.write_text("checked-off implementation plan\n", encoding="utf-8")
            spec.write_text("approved design copied from implementation\n", encoding="utf-8")

            issues = module._iter_retired_candidates(temp_root)

        self.assertEqual(
            {
                "docs/superpowers/plans/old-plan.md",
                "docs/superpowers/specs/old-spec.md",
            },
            {path.relative_to(temp_root).as_posix() for path in issues},
        )

    def test_api_guide_mentions_safety_critical_internal_routes(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_api_guide_required_routes(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "API_GUIDE.md").write_text(
                "Only /api/finance_audit/apply_safe_fixes is mentioned.\n",
                encoding="utf-8",
            )
            (temp_root / "docs").mkdir()
            (temp_root / "docs" / "OPERATIONS_RUNBOOK.md").write_text(
                "No state maintenance docs.\n",
                encoding="utf-8",
            )

            issues = module._check_api_guide_required_routes(temp_root)

        self.assertEqual(
            {
                "read-only finance audit API route is not documented: /api/finance_audit",
                "read-only repair-order number audit API route is not documented: /api/repair_order_number_audit",
                "blocked repair-order number compatibility route is not documented: /api/correct_repair_order_number",
                "manual employee shift accrual route is not documented: /api/create_employee_shift_accrual",
                "toolchain bootstrap script is not documented: bootstrap_tools.ps1",
                "toolchain audit script is not documented: toolchain_doctor.ps1",
                "coverage ratchet command is not documented: coverage_audit.py",
                "mandatory core browser-smoke profile is not documented: --profile core",
                "release browser-smoke profile is not documented: --profile full",
                "card log archive hydration option is not documented: include_full_details",
                "cashbox transaction pagination offset is not documented: transaction_offset",
                "immutable repair-order number rejection is not documented: repair_order_number_immutable",
                "state size diagnostics script is not documented: state_size_report.py",
                "audit compaction maintenance script is not documented: compact_audit_events.py",
                "audit archive data directory is not documented: audit-archive",
                "canonical production SSH identity is not documented: autostopcrm_server_ed25519",
                "production SSH command does not force the documented identity: IdentitiesOnly=yes",
                "watchdog maintenance suppression lock path is not documented: AUTOSTOP_DEPLOY_LOCK_PATH",
                "production environment validator is not documented: validate_production_env.py",
                "Gateway v2 release verifier is not documented: check_agent_gateway_v2.py",
                "blocked repair-order correction contract is not documented: repair_order_number_immutable",
                "desktop build entrypoint is not documented: build_app.ps1",
                "portable release assembly is not documented: prepare_release.ps1",
                "complete desktop release gate is not documented: run_quality_pass.ps1",
                "canonical local CI profile is not documented: run_checks.ps1 -Profile ci",
                "portable executable verification is not documented: post_build_verification.py",
                "payroll audit tool is not documented: payroll_audit_report.py",
                "client data-quality maintenance tool is not documented: client_data_quality_maintenance.py",
                "client duplicate maintenance tool is not documented: client_duplicates_maintenance.py",
            },
            {issue.detail for issue in issues},
        )

    def test_store_gateway_docs_are_derived_from_source_contract(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_store_gateway_docs_contract(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            source = temp_root / "src" / "minimal_kanban" / "mcp" / "store_gateway.py"
            source.parent.mkdir(parents=True)
            source.write_text(
                "STORE_READ_CAPABILITY_NAMES = frozenset({'store_read', 'download_store_quote_vin_photo'})\n"
                "STORE_MANAGEMENT_CAPABILITY_NAME = 'store_manage'\n"
                "STORE_SEARCH_ENTITIES = frozenset({'store_part', 'store_sourcing_offer'})\n"
                "STORE_MANAGEMENT_OPERATIONS = frozenset({'write_one', 'write_two'})\n",
                encoding="utf-8",
            )
            (temp_root / "MCP_GUIDE.md").write_text(
                "1 `INTERNAL_ONLY` tool: `store_read`. Exactly one operation: `write_one`.\n",
                encoding="utf-8",
            )
            (temp_root / "CHATGPT_CONNECTOR_SETUP.md").write_text(
                "One mounted tool. Use `write_one`; pass store_cursor to agent_bootstrap.\n",
                encoding="utf-8",
            )

            issues = module._check_store_gateway_docs_contract(temp_root)

        self.assertEqual(
            {
                "mcp_guide_store_internal_boundary_stale",
                "mcp_guide_store_search_entities_stale",
                "store_management_operations_stale",
                "store_vin_photo_workflow_missing",
                "mcp_guide_store_safety_contract_stale",
                "chatgpt_bootstrap_cursor_stale",
            },
            {issue.code for issue in issues},
        )

    def test_quality_workflow_runs_docs_audit(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_quality_workflow_required_gates(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            workflow = temp_root / ".github" / "workflows" / "quality.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("name: quality\n", encoding="utf-8")

            issues = module._check_quality_workflow_required_gates(temp_root)

        expected_details = {
            f"{detail}: {required_text}"
            for required_text, detail in module.QUALITY_WORKFLOW_REQUIRED_TEXT
        }
        self.assertEqual(len(expected_details), len(issues))
        self.assertEqual({"quality_workflow_missing_gate"}, {issue.code for issue in issues})
        self.assertEqual(expected_details, {issue.detail for issue in issues})

    def test_mcp_guide_mentions_transport_security_allowlist_overrides(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_api_guide_required_routes(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "MCP_GUIDE.md").write_text(
                "MCP runtime docs without allowlist overrides.\n",
                encoding="utf-8",
            )

            issues = module._check_api_guide_required_routes(temp_root)

        self.assertEqual(
            {
                "MCP allowed-host transport security override is not documented: MINIMAL_KANBAN_MCP_ALLOWED_HOSTS",
                "MCP allowed-origin transport security override is not documented: MINIMAL_KANBAN_MCP_ALLOWED_ORIGINS",
                "production MCP connector URL is not documented: https://crm.autostopcrm.ru/mcp",
                "exact Gateway v2 production tool count is not documented: exactly 24 tools",
                "safe exhaustive Gateway v2 release check is not documented: --exhaustive",
                "ChatGPT authenticated-client compatibility is not documented: OAuth 2.1",
            },
            {issue.detail for issue in issues},
        )

    def test_mcp_guide_lists_every_expected_gateway_tool(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_mcp_guide_gateway_surface(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "MCP_GUIDE.md").write_text(
                "Production advertises exactly 2 tools and 46 CRM workflow operations: "
                "`agent_bootstrap`.\n",
                encoding="utf-8",
            )
            with (
                patch.object(
                    module,
                    "load_gateway_expected_tools",
                    return_value={"agent_bootstrap", "new_gateway_tool"},
                ),
                patch.object(module, "load_expected_crm_operation_count", return_value=46),
            ):
                issues = module._check_mcp_guide_gateway_surface(temp_root)

        self.assertEqual(["mcp_guide_gateway_tools_missing"], [issue.code for issue in issues])
        self.assertIn("new_gateway_tool", issues[0].detail)

    def test_mcp_guide_operation_count_is_derived_from_attestation_source(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_mcp_guide_gateway_surface(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            attestation = temp_root / "scripts" / "attest_agent_gateway_v2.py"
            attestation.parent.mkdir(parents=True)
            attestation.write_text("EXPECTED_CRM_OPERATION_COUNT = 47\n", encoding="utf-8")
            guide = temp_root / "MCP_GUIDE.md"
            guide.write_text(
                "Production advertises exactly 1 tools and 46 CRM workflow operations: "
                "`agent_bootstrap`.\n",
                encoding="utf-8",
            )

            with patch.object(
                module,
                "load_gateway_expected_tools",
                return_value={"agent_bootstrap"},
            ):
                issues = module._check_mcp_guide_gateway_surface(temp_root)
                guide.write_text(
                    "Production advertises exactly 1 tools and 47 CRM workflow operations: "
                    "`agent_bootstrap`.\n",
                    encoding="utf-8",
                )
                corrected_issues = module._check_mcp_guide_gateway_surface(temp_root)

        self.assertEqual(
            ["mcp_guide_gateway_operation_count_stale"],
            [issue.code for issue in issues],
        )
        self.assertIn("47 CRM workflow operations", issues[0].detail)
        self.assertEqual([], corrected_issues)

    def test_agent_guidance_can_change_without_rewriting_audit_rules(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "AGENTS.md").write_text(
                "Use current code and judgment.\n" * 120, encoding="utf-8"
            )
            (temp_root / "CHATGPT_CONNECTOR_SETUP.md").write_text(
                (ROOT / "CHATGPT_CONNECTOR_SETUP.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            self.assertEqual([], module._check_agent_connector_doc_contract(temp_root))

    def test_chatgpt_connector_setup_mentions_current_endpoint_and_safety(self) -> None:
        module = load_docs_audit_module()

        self.assertEqual([], module._check_agent_connector_doc_contract(ROOT))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            (temp_root / "CHATGPT_CONNECTOR_SETUP.md").write_text(
                "Connector setup without current endpoint.\n",
                encoding="utf-8",
            )

            issues = module._check_agent_connector_doc_contract(temp_root)

        self.assertEqual(
            {
                "ChatGPT connector setup is missing a required client/auth contract: "
                f"{required_text}"
                for required_text in (
                    "https://crm.autostopcrm.ru/mcp",
                    "[MCP_GUIDE.md](MCP_GUIDE.md)",
                    "agent_bootstrap",
                    "get_runtime_status",
                    "OAuth 2.1",
                )
            },
            {issue.detail for issue in issues},
        )

    def test_secret_bundle_scan_reports_stale_instructions_without_secret_values(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            bundle = Path(temp_dir)
            (bundle / "ACCESS.txt").write_text(
                "ssh -i ~/.ssh/codex_autostopcrm root@crm.autostopcrm.ru\n"
                "do not print actual token values\n",
                encoding="utf-8",
            )

            issues = module.audit(ROOT, include_skills=False, secret_bundle=bundle)

        self.assertIn("stale_ssh_identity", {issue.code for issue in issues})

    def test_manager_mcp_count_is_dynamic(self) -> None:
        module = load_docs_audit_module()
        manager_tools = [f"manager_tool_{index}" for index in range(32)] + [
            "estimate_repair_work_cost"
        ]
        gateway_tools = module.load_gateway_expected_tools(ROOT)
        instruction_files = [
            *module.MANAGER_REQUIRED_INSTRUCTION_PATHS,
            "docs/agent/references/custom-research.md",
        ]

        def fingerprint(tools: list[str] | set[str]) -> str:
            names = sorted(tools)
            surface = [
                {"name": name, "inputSchema": {"type": "object", "properties": {}}}
                for name in names
            ]
            canonical = json.dumps(
                surface, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
            return hashlib.sha256(canonical).hexdigest()

        def manifest(tools: list[str] | set[str], source: str) -> dict[str, object]:
            names = sorted(tools)
            return {
                "format": "mcp_surface_manifest_v1",
                "source": source,
                "expected_tool_count": len(names),
                "expected_tool_names": names,
                "schema_fingerprint": fingerprint(tools),
                "verified_at": "2026-08-25",
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            manager_root = Path(temp_dir)
            docs_dir = manager_root / "docs" / "agent"
            docs_dir.mkdir(parents=True)

            for relative_path in [*instruction_files, *module.MANAGER_MCP_CATALOG_PATHS]:
                path = manager_root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.name == "manager_mcp_catalog.json":
                    path.write_text(
                        json.dumps(manifest(manager_tools, "test manager"), ensure_ascii=False),
                        encoding="utf-8",
                    )
                elif path.name == "crm_mcp_catalog.json":
                    path.write_text(
                        json.dumps(manifest(gateway_tools, "test gateway"), ensure_ascii=False),
                        encoding="utf-8",
                    )
                else:
                    path.write_text("ok\n", encoding="utf-8")

            with patch.object(
                module,
                "_registered_runtime_contract",
                return_value={
                    "instruction_files": instruction_files,
                    "manager": {
                        "tool_names": sorted(manager_tools),
                        "schema_fingerprint": fingerprint(manager_tools),
                    },
                    "crm": {
                        "tool_names": sorted(gateway_tools),
                        "schema_fingerprint": fingerprint(gateway_tools),
                    },
                },
            ):
                issues = module._check_manager_docs_and_catalogs(ROOT, manager_root)

        self.assertEqual([], issues)

    def test_manager_audit_rejects_required_doc_removed_from_runtime_and_disk(self) -> None:
        module = load_docs_audit_module()
        removed = "docs/agent/references/crm-mail.md"
        instruction_files = [
            path for path in module.MANAGER_REQUIRED_INSTRUCTION_PATHS if path != removed
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            manager_root = Path(temp_dir)
            for relative_path in [*instruction_files, *module.MANAGER_MCP_CATALOG_PATHS]:
                path = manager_root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "{}\n" if path.suffix == ".json" else "ok\n",
                    encoding="utf-8",
                )

            with (
                patch.object(
                    module,
                    "_registered_runtime_contract",
                    return_value={
                        "instruction_files": instruction_files,
                        "manager": {
                            "tool_names": ["manager_a"],
                            "schema_fingerprint": "a" * 64,
                        },
                        "crm": {
                            "tool_names": ["crm_a"],
                            "schema_fingerprint": "b" * 64,
                        },
                    },
                ),
                patch.object(module, "_manager_catalog_issues", return_value=[]),
            ):
                issues = module._check_manager_docs_and_catalogs(ROOT, manager_root)

        self.assertIn(
            "manager_instruction_inventory_missing_required",
            {issue.code for issue in issues},
        )
        self.assertTrue(
            any(issue.code == "missing_canonical_doc" and issue.path == removed for issue in issues)
        )

    def test_manager_runtime_contract_probe_is_one_isolated_snapshot(self) -> None:
        module = load_docs_audit_module()
        payload = {
            "instruction_files": ["AGENTS.md", "docs/agent/references/deployment.md"],
            "manager": {
                "tool_names": ["manager_a", "manager_b"],
                "schema_fingerprint": "a" * 64,
            },
            "crm": {
                "tool_names": ["crm_a"],
                "schema_fingerprint": "b" * 64,
            },
        }
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(payload),
            stderr="",
        )

        with patch.object(module.subprocess, "run", return_value=completed) as run:
            result = module._registered_runtime_contract(ROOT, Path("/tmp/manager"))

        self.assertEqual(payload, result)
        self.assertEqual("/dev/null", run.call_args.kwargs["env"]["AUTOSTOP_MANAGER_ENV_FILE"])
        from minimal_kanban.deployment_security import bearer_token_is_strong

        self.assertTrue(
            bearer_token_is_strong(run.call_args.kwargs["env"]["MINIMAL_KANBAN_MCP_BEARER_TOKEN"])
        )
        probe = run.call_args.args[0][2]
        self.assertIn('bearer_token=os.environ["MINIMAL_KANBAN_MCP_BEARER_TOKEN"]', probe)
        self.assertIn("from autostop_manager.diagnostics import instruction_paths", probe)
        self.assertIn("list(instruction_paths(Path(manager_root)))", probe)
        self.assertIn('"tool_names"', probe)

    def test_manager_required_package_covers_every_mapped_module_skill_and_reference(self) -> None:
        module = load_docs_audit_module()
        required = module.MANAGER_REQUIRED_INSTRUCTION_PATHS

        self.assertEqual(len(required), len(set(required)))
        self.assertEqual(46, len(module.MANAGER_REQUIRED_MODULE_CODES))
        self.assertEqual(13, len(module.MANAGER_REQUIRED_REFERENCE_NAMES))
        self.assertIn("AGENTS.md", required)
        self.assertIn("docs/agent/modules/A4.md", required)
        self.assertIn("docs/agent/modules/A5.md", required)
        self.assertIn("docs/agent/modules/M1.md", required)
        self.assertIn("docs/agent/modules/M2.md", required)
        for code in ("E12", "E13", "E14", "J1"):
            self.assertIn(f"docs/agent/modules/{code}.md", required)
        self.assertEqual(
            {
                ".agents/skills/manage-autostop-client/SKILL.md",
                ".agents/skills/manage-autostop-store/SKILL.md",
                ".agents/skills/manage-owner-instagram/SKILL.md",
                ".agents/skills/manage-owner-telegram/SKILL.md",
            },
            {path for path in required if path.startswith(".agents/skills/")},
        )
        for path in required:
            with self.subTest(path=path), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                for other in required:
                    if other != path:
                        target = root / other
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text("ok\n", encoding="utf-8")
                issues = module._check_required(required, root, "AutoStop Manager")
                self.assertEqual([path], [issue.path for issue in issues])

    def test_manager_audit_rejects_unregistered_nested_instructions(self) -> None:
        module = load_docs_audit_module()
        extra_paths = (
            "docs/agent/modules/nested/additional.md",
            "docs/agent/references/nested/additional.md",
            ".agents/skills/manage-owner-instagram/references/additional.md",
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for path in (*module.MANAGER_REQUIRED_INSTRUCTION_PATHS, *extra_paths):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("ok\n", encoding="utf-8")
            with (
                patch.object(
                    module,
                    "_registered_runtime_contract",
                    return_value={
                        "instruction_files": list(module.MANAGER_REQUIRED_INSTRUCTION_PATHS),
                        "manager": {"tool_names": ["manager"], "schema_fingerprint": "a" * 64},
                        "crm": {"tool_names": ["crm"], "schema_fingerprint": "b" * 64},
                    },
                ),
                patch.object(module, "_manager_catalog_issues", return_value=[]),
            ):
                issues = module._check_manager_docs_and_catalogs(ROOT, root)
        inventory_issues = [
            issue
            for issue in issues
            if issue.code == "manager_instruction_inventory_missing_required"
        ]
        self.assertEqual(1, len(inventory_issues))
        for path in extra_paths:
            self.assertIn(path, inventory_issues[0].detail)

    def test_manager_historical_report_is_scanned_without_active_inventory_membership(self) -> None:
        module = load_docs_audit_module()
        report = "docs/agent/references/client-instruction-audit.md"
        active_guide = "docs/agent/references/new-active-guide.md"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for relative in (
                *module.MANAGER_REQUIRED_INSTRUCTION_PATHS,
                *module.MANAGER_MCP_CATALOG_PATHS,
                report,
            ):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    "{}\n" if target.suffix == ".json" else "Synthetic technical document\n",
                    encoding="utf-8",
                )
            with (
                patch.object(
                    module,
                    "_registered_runtime_contract",
                    return_value={
                        "instruction_files": list(module.MANAGER_REQUIRED_INSTRUCTION_PATHS),
                        "manager": {"tool_names": ["manager"], "schema_fingerprint": "a" * 64},
                        "crm": {"tool_names": ["crm"], "schema_fingerprint": "b" * 64},
                    },
                ),
                patch.object(module, "_manager_catalog_issues", return_value=[]),
            ):
                self.assertEqual([], module._check_manager_docs_and_catalogs(ROOT, root))
                (root / report).write_text(
                    "Historical migration used start_manager_run.\n", encoding="utf-8"
                )
                issues = module._check_manager_docs_and_catalogs(ROOT, root)
                self.assertTrue(
                    any(
                        issue.code == "retired_manager_lifecycle_tool" and issue.path == report
                        for issue in issues
                    )
                )
                self.assertFalse(
                    any(
                        issue.code == "manager_instruction_inventory_missing_required"
                        for issue in issues
                    )
                )
                (root / active_guide).write_text("Synthetic active guide\n", encoding="utf-8")
                issues = module._check_manager_docs_and_catalogs(ROOT, root)
                inventory_issues = [
                    issue
                    for issue in issues
                    if issue.code == "manager_instruction_inventory_missing_required"
                ]
                self.assertEqual(1, len(inventory_issues))
                self.assertIn(active_guide, inventory_issues[0].detail)
                self.assertNotIn(report, inventory_issues[0].detail)

    def test_manager_github_links_are_checked_in_docs_and_bundled_map(self) -> None:
        module = load_docs_audit_module()
        prefix = "https://github.com/UgaChavis/AutostopManager/blob/AutostopManager/"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "crm"
            manager_root = Path(temp_dir) / "manager"
            root.mkdir()
            manager_root.mkdir()
            (manager_root / "AGENTS.md").write_text("ok\n", encoding="utf-8")
            (root / "README.md").write_text(
                f"[Valid]({prefix}AGENTS.md#role)\n"
                f"[Missing]({prefix}docs/agent/references/missing.md)\n",
                encoding="utf-8",
            )
            map_path = root / "src/minimal_kanban/web_app_assets/source/manager_infrastructure.json"
            map_path.parent.mkdir(parents=True)
            map_path.write_text(
                json.dumps({"url": f"{prefix}docs/agent/modules/missing.md"}),
                encoding="utf-8",
            )
            issues = module._check_manager_repository_file_links(root, manager_root)
        self.assertEqual(2, len(issues))
        self.assertEqual({"manager_repository_link_missing"}, {issue.code for issue in issues})
        self.assertEqual(
            {"README.md", "src/minimal_kanban/web_app_assets/source/manager_infrastructure.json"},
            {issue.path for issue in issues},
        )

    def test_manager_github_markdown_links_exclude_literals_and_use_reference_navigation(
        self,
    ) -> None:
        module = load_docs_audit_module()
        prefix = "https://github.com/UgaChavis/AutostopManager/blob/AutostopManager/"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "crm"
            manager_root = Path(temp_dir) / "manager"
            root.mkdir()
            manager_root.mkdir()
            (manager_root / "AGENTS.md").write_text("ok\n", encoding="utf-8")
            (root / "README.md").write_text(
                f'---\nname: demo\ndescription: "[metadata]({prefix}missing-meta.md)"\n---\n\n'
                f"`[literal]({prefix}missing-literal.md)`\n\n"
                f"![image]({prefix}missing-image.md)\n\n"
                f"<!-- [comment]({prefix}missing-comment.md) -->\n\n"
                f"[valid]({prefix}AGENTS.md)\n[Missing][used]\n\n"
                f"[used]: {prefix}missing-reference.md\n"
                f"[unused]: {prefix}missing-unused.md\n",
                encoding="utf-8",
            )
            issues = module._check_manager_repository_file_links(root, manager_root)
        self.assertEqual(["manager_repository_link_missing"], [issue.code for issue in issues])
        self.assertEqual(
            "Manager candidate has no linked file: missing-reference.md", issues[0].detail
        )

    def test_manager_runtime_contract_probe_rejects_unsafe_inventory(self) -> None:
        module = load_docs_audit_module()
        payload = {
            "instruction_files": ["../outside.md"],
            "manager": {"tool_names": ["manager_a"], "schema_fingerprint": "a" * 64},
            "crm": {"tool_names": ["crm_a"], "schema_fingerprint": "b" * 64},
        }
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(payload),
            stderr="",
        )

        with (
            patch.object(module.subprocess, "run", return_value=completed),
            self.assertRaisesRegex(ValueError, "instruction inventory"),
        ):
            module._registered_runtime_contract(ROOT, Path("/tmp/manager"))

    def test_sibling_manager_checkout_is_not_audit_input_without_flag(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            parent = Path(temp_dir)
            crm_root = parent / "autostopcrm"
            manager_root = parent / "AutostopManager"
            crm_root.mkdir()
            manager_root.mkdir()

            with patch.object(module, "_check_manager_docs_and_catalogs") as manager_audit:
                module.audit(crm_root)

        manager_audit.assert_not_called()

    def test_manager_checkout_is_audited_when_explicit(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            parent = Path(temp_dir)
            crm_root = parent / "autostopcrm"
            manager_root = parent / "AutostopManager"
            crm_root.mkdir()
            manager_root.mkdir()

            with patch.object(
                module,
                "_check_manager_docs_and_catalogs",
                return_value=[],
            ) as manager_audit:
                module.audit(crm_root, manager_root=manager_root)

        manager_audit.assert_called_once()

    def test_user_skills_are_scanned_only_when_explicit(self) -> None:
        module = load_docs_audit_module()
        skill_paths = (Path("autostopcrm-maintain"),)

        with (
            isolate_skill_option_audit(module),
            patch.object(module, "_scan_user_skill_doc_issues", return_value=[]) as skill_audit,
        ):
            module.audit(ROOT)
            skill_audit.assert_not_called()
            module.audit(ROOT, include_skills=True, skill_paths=skill_paths)

        skill_audit.assert_called_once_with(ROOT.resolve(), skill_paths, skills_root=None)

    def test_skill_scan_uses_codex_home_or_user_home_fallback(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            for environment, expected in (
                ({"CODEX_HOME": str(temp_root / "portable-codex")}, temp_root / "portable-codex"),
                ({}, temp_root / "user-home" / ".codex"),
            ):
                selected = expected / "skills" / "autostopcrm-maintain"
                selected.mkdir(parents=True)
                (selected / "SKILL.md").write_text("CRM guidance\n", encoding="utf-8")
                with (
                    self.subTest(environment=environment),
                    patch.dict(module.os.environ, environment, clear=True),
                    patch.object(module.Path, "home", return_value=temp_root / "user-home"),
                ):
                    self.assertEqual(
                        [], module._scan_user_skill_doc_issues(ROOT, (Path(selected.name),))
                    )

    def test_explicit_skills_root_selects_custom_installation_and_requires_opt_in(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = Path(temp_dir) / "custom-packages" / "autostopcrm-maintain"
            selected.mkdir(parents=True)
            (selected / "SKILL.md").write_text("CRM guidance\n", encoding="utf-8")
            with (
                isolate_skill_option_audit(module),
                patch.dict(module.os.environ, {"CODEX_HOME": str(Path(temp_dir) / "unused")}),
            ):
                self.assertEqual(
                    [],
                    module.audit(
                        ROOT,
                        include_skills=True,
                        skill_paths=(Path(selected.name),),
                        skills_root=selected.parent,
                    ),
                )
                issues = module.audit(ROOT, skills_root=selected.parent)
            self.assertIn("skill_paths_require_include_skills", {issue.code for issue in issues})

    def test_skill_paths_fail_closed_without_complete_opt_in(self) -> None:
        module = load_docs_audit_module()

        with isolate_skill_option_audit(module):
            missing_paths = module.audit(ROOT, include_skills=True)
            missing_flag = module.audit(
                ROOT,
                skill_paths=(Path("autostopcrm-maintain"),),
            )

        self.assertIn("skill_paths_required", {issue.code for issue in missing_paths})
        self.assertIn(
            "skill_paths_require_include_skills",
            {issue.code for issue in missing_flag},
        )

    def test_selected_crm_skill_scan_is_scoped_deduplicated_and_reads_yaml(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            skills_root = Path(temp_dir) / "skills"
            selected = skills_root / "autostopcrm-maintain"
            foreign = skills_root / "foreign-skill"
            unselected_crm = skills_root / "autostopcrm-optimize"
            (selected / "agents").mkdir(parents=True)
            foreign.mkdir(parents=True)
            unselected_crm.mkdir(parents=True)
            (selected / "SKILL.md").write_text(
                "AUTOSTOP_DEPLOY_BRANCH=autostopcrm-v1 SECRET_FIXTURE_VALUE\n",
                encoding="utf-8",
            )
            (selected / "agents" / "openai.yaml").write_text(
                'default_prompt: "keep local GitHub and server in sync"\n',
                encoding="utf-8",
            )
            (selected / "checklist.yml").write_text(
                "note: Record the result in project memory if the finding is reusable.\n",
                encoding="utf-8",
            )
            (selected / "ignored.txt").write_text(
                "git reset --hard origin/autostopcrm-v1\n",
                encoding="utf-8",
            )
            (foreign / "SKILL.md").write_text(
                "Use MASTER-PLAN.md and AUTOSTOP_DEPLOY_BRANCH.\n",
                encoding="utf-8",
            )
            (unselected_crm / "SKILL.md").write_text(
                "Use MASTER-PLAN.md and AUTOSTOP_DEPLOY_BRANCH.\n",
                encoding="utf-8",
            )

            with patch.object(module, "_user_skills_root", return_value=skills_root):
                issues = module._scan_user_skill_doc_issues(
                    ROOT,
                    (
                        Path("autostopcrm-maintain"),
                        Path("autostopcrm-maintain"),
                    ),
                )

        codes = [issue.code for issue in issues]
        self.assertEqual(1, codes.count("stale_crm_skill_deploy_env"))
        self.assertEqual(1, codes.count("unsafe_crm_skill_server_sync"))
        self.assertEqual(1, codes.count("unsafe_crm_skill_memory_write"))
        self.assertNotIn("unsafe_crm_skill_git_reset", codes)
        self.assertNotIn("missing_doc_reference", codes)
        self.assertNotIn("SECRET_FIXTURE_VALUE", repr(issues))
        self.assertTrue(all(not Path(issue.path).is_absolute() for issue in issues))

    def test_crm_skill_scan_detects_known_unsafe_instruction_classes(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_user_skill_forbidden_text(
            ROOT / "sample.md",
            "\n".join(
                (
                    "AUTOSTOP_DEPLOY_BRANCH=autostopcrm-v1 ./deploy.sh",
                    "src/minimal_kanban/telegram_ai/",
                    "git reset --hard origin/autostopcrm-v1",
                    "- `PySide6==6.11.0`",
                    "ssh root@crm.autostopcrm.ru from /opt/autostopcrm",
                    "Keep local, GitHub, and server content in sync before declaring success.",
                    "Record the result in project memory if the finding is reusable.",
                )
            ),
            root=ROOT,
        )

        self.assertEqual(
            {
                "stale_crm_skill_deploy_env",
                "stale_crm_skill_path",
                "unsafe_crm_skill_git_reset",
                "stale_crm_skill_version_snapshot",
                "stale_crm_skill_deploy_procedure",
                "stale_crm_skill_server_access",
                "unsafe_crm_skill_server_sync",
                "unsafe_crm_skill_memory_write",
            },
            {issue.code for issue in issues},
        )

    def test_crm_skill_scan_rejects_disposable_server_mirror_instruction(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_user_skill_forbidden_text(
            ROOT / "sample.md",
            "Treat the server mirror as disposable runtime state unless the file is tracked.",
            root=ROOT,
        )

        self.assertEqual(
            ["unsafe_crm_skill_server_sync"],
            [issue.code for issue in issues],
        )

    def test_crm_skill_scan_rejects_known_access_sync_and_removed_path_variants(self) -> None:
        module = load_docs_audit_module()

        cases = (
            (
                "Use src/minimal_kanban/ui/dialogs.py.",
                "stale_crm_skill_path",
            ),
            (
                "Local key bundle path used in this workspace: PRIVATE_FIXTURE_PATH.",
                "stale_crm_skill_server_access",
            ),
            (
                "Recheck `git status` locally and on the server mirror.",
                "unsafe_crm_skill_server_sync",
            ),
            (
                "Recheck both GitHub and server state after any deploy or force-reset.",
                "unsafe_crm_skill_server_sync",
            ),
        )
        for text, expected_code in cases:
            with self.subTest(text=text):
                issues = module.scan_user_skill_forbidden_text(
                    ROOT / "sample.md",
                    text,
                    root=ROOT,
                )
                self.assertIn(expected_code, {issue.code for issue in issues})

    def test_crm_skill_scan_allows_generic_production_guardrail(self) -> None:
        module = load_docs_audit_module()

        issues = module.scan_user_skill_forbidden_text(
            ROOT / "sample.md",
            "Do not deploy, access production, synchronize a server, or write memory "
            "without a separate explicit owner command.",
            root=ROOT,
        )

        self.assertEqual([], issues)

    def test_crm_skill_path_validation_rejects_invalid_scope(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            skills_root = temp_root / "skills"
            valid = skills_root / "autostopcrm-maintain"
            foreign = skills_root / "foreign-skill"
            nested = skills_root / "group" / "autostopcrm-nested"
            not_directory = skills_root / "autostopcrm-file"
            missing_entrypoint = skills_root / "autostopcrm-empty"
            loop = skills_root / "autostopcrm-loop"
            alias = skills_root / "autostopcrm-alias"
            target = skills_root / "autostopcrm-target"
            outside = temp_root / "outside" / "autostopcrm-outside"
            for directory in (
                valid,
                foreign,
                nested,
                missing_entrypoint,
                loop,
                alias,
                target,
                outside,
            ):
                directory.mkdir(parents=True)
            (valid / "SKILL.md").write_text("valid\n", encoding="utf-8")
            for directory in (loop, alias, target):
                (directory / "SKILL.md").write_text("valid\n", encoding="utf-8")
            not_directory.write_text("not a directory\n", encoding="utf-8")

            duplicate_paths, duplicate_issues = module._resolve_user_skill_paths(
                (Path(valid.name), Path(valid.name)),
                skills_root=skills_root,
            )
            self.assertEqual([valid.resolve()], duplicate_paths)
            self.assertEqual([], duplicate_issues)

            cases = (
                (Path("autostopcrm-missing"), "skill_path_missing"),
                (Path(foreign.name), "skill_path_name_not_allowed"),
                (
                    Path("group") / "autostopcrm-nested",
                    "skill_path_not_direct_child",
                ),
                (Path(not_directory.name), "skill_path_not_directory"),
                (Path(missing_entrypoint.name), "skill_entrypoint_missing"),
                (outside, "skill_path_outside_skills_root"),
            )
            for skill_path, expected_code in cases:
                with self.subTest(skill_path=skill_path):
                    selected, issues = module._resolve_user_skill_paths(
                        (skill_path,),
                        skills_root=skills_root,
                    )
                    self.assertEqual([], selected)
                    self.assertEqual([expected_code], [issue.code for issue in issues])

            outside_issue = module._resolve_user_skill_paths(
                (outside,),
                skills_root=skills_root,
            )[1][0]
            self.assertEqual("--skill-path[1]", outside_issue.path)
            self.assertNotIn(str(outside), repr(outside_issue))

            real_resolve = module._resolve_strict

            def loop_resolver(path: Path) -> Path:
                if path in {skills_root, loop}:
                    raise RuntimeError("fixture loop")
                return real_resolve(path)

            with patch.object(module, "_resolve_strict", side_effect=loop_resolver):
                _, root_loop_issues = module._resolve_user_skill_paths(
                    (Path(valid.name),),
                    skills_root=skills_root,
                )
            self.assertEqual(
                ["skills_root_resolution_error"],
                [issue.code for issue in root_loop_issues],
            )

            def candidate_loop_resolver(path: Path) -> Path:
                if path == loop:
                    raise RuntimeError("fixture loop")
                return real_resolve(path)

            with patch.object(
                module,
                "_resolve_strict",
                side_effect=candidate_loop_resolver,
            ):
                _, candidate_loop_issues = module._resolve_user_skill_paths(
                    (Path(loop.name),),
                    skills_root=skills_root,
                )
            self.assertEqual(
                ["skill_path_resolution_error"],
                [issue.code for issue in candidate_loop_issues],
            )

            def retarget_resolver(path: Path) -> Path:
                if path == alias:
                    return real_resolve(target)
                return real_resolve(path)

            with patch.object(module, "_resolve_strict", side_effect=retarget_resolver):
                _, retarget_issues = module._resolve_user_skill_paths(
                    (Path(alias.name),),
                    skills_root=skills_root,
                )
            self.assertEqual(
                ["skill_path_retargeted"],
                [issue.code for issue in retarget_issues],
            )

    def test_crm_skill_scope_rejects_link_like_roots_and_descendants(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            skills_root = Path(temp_dir) / "skills"
            selected = skills_root / "autostopcrm-maintain"
            linked = selected / "references"
            linked.mkdir(parents=True)
            (selected / "SKILL.md").write_text("valid\n", encoding="utf-8")

            with patch.object(
                module,
                "_is_link_like",
                side_effect=lambda path: path == skills_root,
            ):
                _, root_issues = module._resolve_user_skill_paths(
                    (Path(selected.name),),
                    skills_root=skills_root,
                )

            with patch.object(
                module,
                "_is_link_like",
                side_effect=lambda path: path == selected,
            ):
                _, selected_issues = module._resolve_user_skill_paths(
                    (Path(selected.name),),
                    skills_root=skills_root,
                )

            with patch.object(
                module,
                "_is_link_like",
                side_effect=lambda path: path == selected / "SKILL.md",
            ):
                _, entrypoint_issues = module._resolve_user_skill_paths(
                    (Path(selected.name),),
                    skills_root=skills_root,
                )

            with (
                patch.object(
                    module,
                    "_is_link_like",
                    side_effect=lambda path: path == linked,
                ) as link_probe,
                patch.object(
                    module,
                    "_display_path",
                    side_effect=AssertionError("rejected links must not be resolved"),
                ),
            ):
                docs, descendant_issues = module._iter_user_skill_docs(
                    [selected],
                    skills_root=skills_root,
                )

        self.assertEqual(
            ["skills_root_symlink_forbidden"],
            [issue.code for issue in root_issues],
        )
        self.assertEqual(
            ["skill_path_symlink_forbidden"],
            [issue.code for issue in selected_issues],
        )
        self.assertEqual(
            ["skill_entry_symlink_forbidden"],
            [issue.code for issue in entrypoint_issues],
        )
        self.assertEqual([selected / "SKILL.md"], docs)
        self.assertEqual(
            ["skill_entry_symlink_forbidden"],
            [issue.code for issue in descendant_issues],
        )
        self.assertEqual("autostopcrm-maintain/references", descendant_issues[0].path)
        self.assertTrue(link_probe.called)

    def test_python311_skill_audit_accepts_plain_tree_and_reports_missing_paths(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            skills_root = Path(temp_dir) / "skills"
            selected = skills_root / "autostopcrm-maintain"
            selected.mkdir(parents=True)
            (selected / "SKILL.md").write_text("CRM guidance\n", encoding="utf-8")
            with patch.object(Path, "is_junction", None, create=True):
                issues = module._scan_user_skill_doc_issues(
                    ROOT, (Path(selected.name),), skills_root=skills_root
                )
                _, missing_issues = module._resolve_user_skill_paths(
                    (Path("autostopcrm-missing"),), skills_root=skills_root
                )
            self.assertEqual([], issues)
            self.assertEqual(["skill_path_missing"], [issue.code for issue in missing_issues])

    def test_python311_skill_audit_rejects_reparse_entrypoint_before_reading(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = Path(temp_dir) / "autostopcrm-maintain"
            selected.mkdir()
            entrypoint = selected / "SKILL.md"
            entrypoint.write_text("private skill guidance", encoding="utf-8")
            original_lstat = Path.lstat

            def fake_lstat(path: Path) -> os.stat_result | SimpleNamespace:
                metadata = original_lstat(path)
                if path != entrypoint:
                    return metadata
                return SimpleNamespace(
                    st_mode=metadata.st_mode,
                    st_file_attributes=0x400,
                )

            with (
                patch.object(Path, "is_junction", None, create=True),
                patch.object(Path, "lstat", fake_lstat),
                patch.object(module, "_read_text") as read_text,
            ):
                issues = module._scan_user_skill_doc_issues(
                    ROOT, (Path(selected.name),), skills_root=selected.parent
                )
            read_text.assert_not_called()
            self.assertEqual(["skill_entry_symlink_forbidden"], [issue.code for issue in issues])

    def test_python311_skill_audit_fails_closed_when_metadata_is_unreadable(self) -> None:
        module = load_docs_audit_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = Path(temp_dir) / "autostopcrm-maintain"
            selected.mkdir()
            (selected / "SKILL.md").write_text("CRM guidance\n", encoding="utf-8")
            original_lstat = Path.lstat

            def failing_lstat(path: Path) -> os.stat_result:
                if path == selected:
                    raise PermissionError("metadata unavailable")
                return original_lstat(path)

            with (
                patch.object(Path, "is_junction", None, create=True),
                patch.object(Path, "lstat", failing_lstat),
                patch.object(module, "_read_text") as read_text,
            ):
                issues = module._scan_user_skill_doc_issues(
                    ROOT, (Path(selected.name),), skills_root=selected.parent
                )
            read_text.assert_not_called()
            self.assertEqual(["skill_path_symlink_forbidden"], [issue.code for issue in issues])

    def test_crm_skill_read_failure_is_reported_without_content(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            skills_root = Path(temp_dir) / "skills"
            selected = skills_root / "autostopcrm-maintain"
            selected.mkdir(parents=True)
            (selected / "SKILL.md").write_text(
                "SECRET_OVERSIZED_FIXTURE\n",
                encoding="utf-8",
            )

            with (
                patch.object(module, "_user_skills_root", return_value=skills_root),
                patch.object(module, "DOCS_AUDIT_TEXT_MAX_BYTES", 8),
            ):
                issues = module._scan_user_skill_doc_issues(
                    ROOT,
                    (Path(selected.name),),
                )

        self.assertEqual(["skill_doc_audit_error"], [issue.code for issue in issues])
        self.assertNotIn("SECRET_OVERSIZED_FIXTURE", repr(issues))

    def test_cli_accepts_repeatable_skill_paths(self) -> None:
        module = load_docs_audit_module()
        skill_paths = (
            Path("autostopcrm-maintain"),
            Path("autostopcrm-optimize"),
        )

        with (
            patch.object(module, "audit", return_value=[]) as audit_mock,
            patch.object(module, "_print_text") as print_mock,
        ):
            exit_code = module.main(
                [
                    "--include-skills",
                    "--skill-path",
                    str(skill_paths[0]),
                    "--skill-path",
                    str(skill_paths[1]),
                    "--skills-root",
                    "custom-packages",
                ]
            )

        self.assertEqual(0, exit_code)
        audit_mock.assert_called_once_with(
            module.ROOT,
            manager_root=None,
            include_skills=True,
            skill_paths=skill_paths,
            skills_root=Path("custom-packages"),
            secret_bundle=None,
        )
        print_mock.assert_called_once_with([])

    def test_manager_instruction_scan_rejects_v1_and_direct_legacy_commands(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            manager_root = Path(temp_dir)
            agents = manager_root / "AGENTS.md"
            agents.write_text(
                "Use start_manager_run, then bootstrap_context and get_card_context.\n",
                encoding="utf-8",
            )

            issues = module._manager_instruction_issues(manager_root, ["AGENTS.md"])

        self.assertEqual(
            {"retired_manager_lifecycle_tool", "direct_legacy_crm_instruction"},
            {issue.code for issue in issues},
        )

    def test_manager_storage_transaction_readback_is_not_a_retired_tool(self) -> None:
        module = load_docs_audit_module()
        text = (
            "Readback `get_manager_run` читает run, выбранные events и external steps в одной\n"
            "SQLite read transaction; `list_manager_runs(include_events=true)` также сохраняет\n"
            "единый snapshot. Lazy migration выполняет check-and-ALTER под общим writer lock.\n"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "AGENTS.md").write_text(text, encoding="utf-8")
            self.assertEqual([], module._manager_instruction_issues(root, ["AGENTS.md"]))

    def test_qualified_storage_readback_references_are_not_public_tools(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        for reference in (
            "`StoreState.list_manager_runs`",
            "`StoreState.list_manager_runs(include_events=True)`",
            "`autostop_manager.storage.StoreState.list_manager_runs(include_events=False)`",
        ):
            with self.subTest(reference=reference):
                self.assertIsNone(pattern.search(module._manager_gateway_scan_text(reference)))

    def test_public_storage_named_tool_calls_remain_retired(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        for text in (
            "Use list_manager_runs.",
            "Call `list_manager_runs(include_events=true)`.",
            "SQLite snapshot: `list_manager_runs(include_events=true)`.",
            "`Client.list_manager_runs(include_events=True)`",
        ):
            with self.subTest(text=text):
                self.assertIsNotNone(pattern.search(module._manager_gateway_scan_text(text)))

    def test_public_tool_context_keeps_storage_paragraph_calls_visible(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        for marker in ("MCP", "Gateway", "tool-instruction", "tool_instruction", "инструмент"):
            for call in (
                "list_manager_runs(include_events=true)",
                "StoreState.list_manager_runs(include_events=True)",
            ):
                with self.subTest(marker=marker, call=call):
                    text = (
                        "Readback `get_manager_run` читает run в одной SQLite read transaction; "
                        f"`{call}` сохраняет snapshot. {marker} uses this call."
                    )
                    self.assertIsNotNone(pattern.search(module._manager_gateway_scan_text(text)))

    def test_storage_readback_context_keeps_other_retired_tools_visible(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        storage = (
            "Readback `get_manager_run` читает run в одной SQLite read transaction; "
            "`list_manager_runs(include_events=true)` сохраняет snapshot. "
        )
        for name in (
            "start_manager_run",
            "record_manager_run_event",
            "finish_manager_run",
            "list_manager_runs",
        ):
            with self.subTest(name=name):
                self.assertIsNotNone(
                    pattern.search(module._manager_gateway_scan_text(storage + name))
                )

    def test_public_parent_section_keeps_storage_readback_calls_visible(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        for heading in ("## MCP tools", "## Gateway workflows", "## tool-instructions"):
            for call in (
                "list_manager_runs(include_events=true)",
                "StoreState.list_manager_runs(include_events=True)",
            ):
                with self.subTest(heading=heading, call=call):
                    text = (
                        f"{heading}\n\n### SQLite reads\n\n"
                        "Readback `get_manager_run` reads one SQLite read transaction; "
                        f"`{call}` keeps snapshot. This public endpoint is called by the agent."
                    )
                    self.assertIsNotNone(pattern.search(module._manager_gateway_scan_text(text)))

    def test_storage_sibling_section_does_not_inherit_previous_public_section(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        text = (
            "# Manager internals\n\n## MCP tools\n\nPublic surface description.\n\n"
            "## SQLite storage\n\nReadback `get_manager_run` reads one SQLite read transaction; "
            "`list_manager_runs(include_events=true)` keeps snapshot."
        )
        self.assertIsNone(pattern.search(module._manager_gateway_scan_text(text)))

    def test_storage_exception_requires_exact_readback_context_and_boolean_argument(self) -> None:
        module = load_docs_audit_module()
        pattern = module.MANAGER_GATEWAY_FORBIDDEN_TEXT_PATTERNS[0][1]
        for text in (
            "Readback `get_manager_run`: `list_manager_runs(include_events=true)` keeps snapshot.",
            "SQLite read transaction; `list_manager_runs(include_events=true)` keeps snapshot.",
            "Readback `get_manager_run`: SQLite read transaction; "
            '`list_manager_runs(include_events="true")` keeps snapshot.',
            "Readback `get_manager_run`: SQLite read transaction; "
            "`list_manager_runs(include_events=true)` returns rows.",
        ):
            with self.subTest(text=text):
                self.assertIsNotNone(pattern.search(module._manager_gateway_scan_text(text)))

    def test_load_json_rejects_non_standard_constants(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "catalog.json"
            path.write_text('{"tool_count": NaN}', encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Unsupported JSON constant: NaN"):
                module._load_json(path)

    def test_load_json_rejects_deeply_nested_files(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "catalog.json"
            path.write_text("[" * 5000 + "0" + "]" * 5000, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "JSON is too deeply nested"):
                module._load_json(path)

    def test_read_text_rejects_oversized_files(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "huge.md"
            path.write_text("x" * 16, encoding="utf-8")

            with (
                patch.object(module, "DOCS_AUDIT_TEXT_MAX_BYTES", 8),
                self.assertRaisesRegex(ValueError, "docs audit file is too large"),
            ):
                module._read_text(path)

    def test_git_inventory_timeout_returns_empty_tracked_file_list(self) -> None:
        module = load_docs_audit_module()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            with patch.object(
                module.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(["git"], timeout=1),
            ) as run:
                self.assertEqual([], module._iter_git_tracked_files(temp_root))

        self.assertIs(run.call_args.kwargs["stdin"], module.subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
