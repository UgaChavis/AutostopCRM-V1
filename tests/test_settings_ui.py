from __future__ import annotations

import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from minimal_kanban.integration_runtime import McpRuntimeState
from minimal_kanban.logging_setup import close_logger
from minimal_kanban.settings_service import (
    ConnectionCheckResult,
    ConnectionTestSummary,
    SettingsService,
)
from minimal_kanban.settings_store import SettingsStore
from minimal_kanban.tunnel_runtime import TunnelRuntimeState
from minimal_kanban.ui.main_window import MainWindow
from minimal_kanban.ui.settings_window import SettingsWindow


class FakeMcpController:
    def __init__(self) -> None:
        self.state = McpRuntimeState(
            running=False, runtime_url="", message="MCP сервер не запущен.", error=""
        )

    def start(self, settings) -> McpRuntimeState:
        self.state = McpRuntimeState(
            running=True,
            runtime_url=settings.mcp.local_mcp_url,
            message=f"MCP сервер запущен: {settings.mcp.local_mcp_url}",
            error="",
        )
        return self.state

    def stop(self) -> McpRuntimeState:
        self.state = McpRuntimeState(
            running=False, runtime_url="", message="MCP сервер остановлен.", error=""
        )
        return self.state

    def restart(self, settings) -> McpRuntimeState:
        self.stop()
        return self.start(settings)


class FakeTunnelController:
    def __init__(self) -> None:
        self.start_calls = 0
        self.state = TunnelRuntimeState(running=False, public_url="", message="Tunnel not running.")

    def start(self, _settings) -> TunnelRuntimeState:
        self.start_calls += 1
        self.state = TunnelRuntimeState(
            running=True,
            public_url="https://demo.ngrok-free.app",
            message="Tunnel started: https://demo.ngrok-free.app",
            owns_process=True,
        )
        return self.state

    def stop(self) -> TunnelRuntimeState:
        self.state = TunnelRuntimeState(running=False, public_url="", message="Tunnel stopped.")
        return self.state


class BlockingMcpController(FakeMcpController):
    def __init__(self) -> None:
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()
        self.start_calls = 0

    def start(self, settings) -> McpRuntimeState:
        self.start_calls += 1
        self.started.set()
        self.release.wait(timeout=2)
        return super().start(settings)


class SettingsWindowIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.processEvents()
        for widget in QApplication.topLevelWidgets():
            widget.close()
        cls.app.processEvents()

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.settings_file = Path(self.temp_dir.name) / "settings.json"
        self.logger = logging.getLogger(f"test.settings.ui.{self._testMethodName}")
        close_logger(self.logger)
        self.addCleanup(close_logger, self.logger)
        self.logger.addHandler(logging.NullHandler())
        self.logger.propagate = False
        self.settings_store = SettingsStore(settings_file=self.settings_file, logger=self.logger)
        self.settings_service = SettingsService(self.settings_store, self.logger)
        self.controller = FakeMcpController()
        self.browser_open = self.enterContext(
            patch("minimal_kanban.ui.main_window.webbrowser.open")
        )
        self.window = MainWindow(
            "http://127.0.0.1:41731",
            "http://127.0.0.1:41731",
            self.settings_service,
            mcp_controller=self.controller,
        )

    def tearDown(self) -> None:
        if getattr(self.window, "_settings_window", None) is not None:
            self.window._settings_window.close()
        self.window.close()
        self.app.processEvents()
        for widget in QApplication.topLevelWidgets():
            widget.close()
        self.app.processEvents()

    def _wait_for_runtime_operation(self, dialog):
        deadline = time.monotonic() + 3
        while dialog._runtime_operation is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.001)
        self.assertIsNone(dialog._runtime_operation)

    def test_settings_write_failure_keeps_draft_and_reports_a_safe_error(self):
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.show()
        self.app.processEvents()
        dialog.local_api_host_input.setText("127.0.0.2")
        before = self.settings_file.read_bytes()
        saved_signals = []
        errors = []
        dialog.settings_saved.connect(saved_signals.append)
        with (
            patch("sys.excepthook", lambda *args: errors.append(args[1])),
            patch.object(
                self.settings_store, "write", side_effect=PermissionError("synthetic-private-path")
            ),
        ):
            dialog.save_button.click()
            self.app.processEvents()
        self.assertEqual(errors, [], "Save emitted an uncaught storage error")
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.local_api_host_input.text(), "127.0.0.2")
        self.assertEqual(self.settings_file.read_bytes(), before)
        self.assertEqual(saved_signals, [])
        self.assertEqual(dialog.status_label.property("tone"), "error")
        self.assertNotIn("synthetic-private-path", dialog.status_label.text())
        self.assertTrue(dialog.save_button.isEnabled())
        dialog.save_button.click()
        self.app.processEvents()
        self.assertEqual(len(saved_signals), 1)
        self.assertFalse(dialog.isVisible())

    def test_apply_io_failure_keeps_form_file_and_signal_then_retry_applies(self):
        dialog = self.window.build_settings_window()
        dialog.show()
        self.app.processEvents()
        dialog.local_api_host_input.setText("127.0.0.2")
        before = self.settings_file.read_bytes()
        signals, uncaught = [], []
        dialog.settings_saved.connect(signals.append)
        with (
            patch("sys.excepthook", lambda *args: uncaught.append(args[1])),
            patch.object(
                self.settings_store, "write", side_effect=PermissionError("synthetic-private")
            ),
        ):
            dialog.apply_button.click()
            self.app.processEvents()
        self.assertEqual(uncaught, [])
        self.assertEqual(signals, [])
        self.assertEqual(self.settings_file.read_bytes(), before)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.local_api_host_input.text(), "127.0.0.2")
        self.assertEqual(dialog.status_label.property("tone"), "error")
        self.assertNotIn("synthetic-private", dialog.status_label.text())
        self.assertTrue(dialog.apply_button.isEnabled())
        dialog.apply_button.click()
        self.assertEqual(len(signals), 1)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(self.settings_service.load().local_api.local_api_host, "127.0.0.2")

    def test_native_settings_size_guard_keeps_file_and_save_draft(self):
        dialog = self.window.build_settings_window()
        dialog.show()
        self.app.processEvents()
        before = self.settings_file.read_bytes()
        uncaught, signals = [], []
        draft_model = "synthetic-model-" + "x" * 110
        dialog.model_input.setText(draft_model)
        write = self.settings_store._write_settings

        def bounded_write(settings):
            with patch("minimal_kanban.settings_store.SETTINGS_FILE_MAX_BYTES", 64):
                write(settings)

        dialog.settings_saved.connect(signals.append)
        with (
            patch("sys.excepthook", lambda *args: uncaught.append(args[1])),
            patch.object(self.settings_store, "_write_settings", side_effect=bounded_write),
        ):
            dialog.save_button.click()
            self.app.processEvents()
        self.assertEqual(uncaught, [])
        self.assertEqual(signals, [])
        self.assertEqual(self.settings_file.read_bytes(), before)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.model_input.text(), draft_model)
        self.assertEqual(dialog.status_label.property("tone"), "error")
        self.assertTrue(dialog.save_button.isEnabled())
        dialog.save_button.click()
        self.app.processEvents()
        self.assertEqual(len(signals), 1)
        self.assertFalse(dialog.isVisible())

    def test_connection_check_does_not_start_when_form_write_fails(self):
        dialog = self.window.build_settings_window()
        dialog.show()
        self.app.processEvents()
        dialog.local_api_host_input.setText("127.0.0.2")
        before = self.settings_file.read_bytes()
        uncaught = []
        with (
            patch("sys.excepthook", lambda *args: uncaught.append(args[1])),
            patch.object(
                self.settings_store, "write", side_effect=PermissionError("synthetic-private")
            ),
            patch.object(self.settings_service, "test_connections") as all_checks,
            patch.object(self.settings_service, "test_target") as single,
        ):
            dialog.test_all_button.click()
            dialog.test_local_api_button.click()
            self.app.processEvents()
            all_checks.assert_not_called()
            single.assert_not_called()
        self.assertEqual(uncaught, [])
        self.assertEqual(self.settings_file.read_bytes(), before)
        self.assertIsNone(dialog._connection_check)
        self.assertEqual(dialog.local_api_host_input.text(), "127.0.0.2")
        self.assertEqual(dialog.status_label.property("tone"), "error")
        self.assertNotIn("synthetic-private", dialog.status_label.text())
        self.assertTrue(dialog.test_all_button.isEnabled())
        self.assertTrue(dialog.save_button.isEnabled())

    def test_settings_button_creates_dialog(self) -> None:
        dialog = self.window.build_settings_window()

        self.assertIsNotNone(self.window._settings_window)
        self.assertIs(dialog, self.window._settings_window)
        self.assertEqual(self.window.settings_button.accessibleName(), "Настройки")
        dialog.close()

    def test_closed_settings_dialogs_are_released(self):
        for _ in range(3):
            QTimer.singleShot(0, lambda: self.window._settings_window.reject())
            self.window.open_settings()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.assertIsNone(self.window._settings_window)
            self.assertEqual(self.window.findChildren(SettingsWindow), [])

    def test_connect_gpt_button_opens_settings_and_wizard(self) -> None:
        settings = self.settings_service.load()
        saved = self.settings_service.save(
            settings.__class__.from_dict(
                {
                    **settings.to_dict(),
                    "general": {
                        **settings.general.to_dict(),
                        "integration_enabled": True,
                    },
                    "mcp": {
                        **settings.mcp.to_dict(),
                        "mcp_enabled": True,
                    },
                }
            )
        )
        self.window._on_settings_saved(saved)
        dialog = Mock()

        with (
            patch.object(self.window, "build_settings_window", return_value=dialog) as build_dialog,
            patch("minimal_kanban.ui.main_window.QTimer.singleShot") as single_shot,
        ):
            self.window.open_chatgpt_setup()

        assert self.window._publication_thread is not None
        self.window._publication_thread.join(timeout=1)
        self.app.processEvents()
        self.assertTrue(self.controller.state.running)
        build_dialog.assert_called_once_with()
        single_shot.assert_called_once_with(0, dialog.open_chatgpt_wizard)
        dialog.exec.assert_called_once_with()
        dialog.deleteLater.assert_called_once_with()

    def test_connect_runtime_starts_once_without_blocking_ui_thread(self) -> None:
        settings = self.settings_service.load()
        saved = self.settings_service.save(
            settings.__class__.from_dict(
                {
                    **settings.to_dict(),
                    "general": {
                        **settings.general.to_dict(),
                        "integration_enabled": True,
                    },
                    "mcp": {
                        **settings.mcp.to_dict(),
                        "mcp_enabled": True,
                    },
                }
            )
        )
        self.window._on_settings_saved(saved)
        controller = BlockingMcpController()
        self.window._mcp_controller = controller

        started_at = time.perf_counter()
        self.window._ensure_publication_runtime_for_connect()
        elapsed = time.perf_counter() - started_at

        self.assertLess(elapsed, 0.15)
        self.assertTrue(controller.started.wait(timeout=1))
        self.assertTrue(self.window._publication_in_progress)
        self.window._ensure_publication_runtime_for_connect()
        self.assertEqual(controller.start_calls, 1)

        heartbeat = threading.Event()
        QTimer.singleShot(0, heartbeat.set)
        self.app.processEvents()
        self.assertTrue(heartbeat.is_set())

        controller.release.set()
        assert self.window._publication_thread is not None
        self.window._publication_thread.join(timeout=1)
        self.app.processEvents()
        self.assertFalse(self.window._publication_in_progress)
        self.assertTrue(controller.state.running)

    def test_open_connect_wizard_refreshes_after_background_runtime_start(self) -> None:
        settings = self.settings_service.load()
        saved = self.settings_service.save(
            settings.__class__.from_dict(
                {
                    **settings.to_dict(),
                    "general": {
                        **settings.general.to_dict(),
                        "integration_enabled": True,
                    },
                    "mcp": {
                        **settings.mcp.to_dict(),
                        "mcp_enabled": True,
                    },
                }
            )
        )
        self.window._on_settings_saved(saved)
        controller = BlockingMcpController()
        self.window._mcp_controller = controller

        self.window._ensure_publication_runtime_for_connect()
        self.assertTrue(controller.started.wait(timeout=1))
        dialog = self.window.build_settings_window()
        dialog.open_chatgpt_wizard()
        wizard = dialog._connect_dialog
        self.assertIsNotNone(wizard)
        assert wizard is not None
        self.assertIn("Сначала запустите MCP сервер", wizard.warning_label.text())

        controller.release.set()
        assert self.window._publication_thread is not None
        self.window._publication_thread.join(timeout=1)
        self.app.processEvents()

        self.assertTrue(wizard._runtime_state.running)
        self.assertNotIn("Сначала запустите MCP сервер", wizard.warning_label.text())
        self.assertIn("Локальный MCP работает", wizard.warning_label.text())
        self.assertIn("Локальный MCP работает", wizard.preflight_status_label.text())
        wizard.close()
        dialog.close()

    def test_settings_are_saved_from_ui_and_restored_after_reload(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.integration_enabled_checkbox.setChecked(True)
        dialog.use_local_api_checkbox.setChecked(False)
        dialog.auto_connect_checkbox.setChecked(True)
        dialog.test_mode_checkbox.setChecked(True)
        dialog.local_api_host_input.setText("127.0.0.1")
        dialog.local_api_port_input.setValue(43020)
        dialog.local_api_base_url_input.setText("https://board.example/api")
        dialog.local_api_auth_mode_input.setCurrentIndex(
            dialog.local_api_auth_mode_input.findData("bearer")
        )
        dialog.auth_mode_input.setCurrentIndex(dialog.auth_mode_input.findData("bearer"))
        dialog.access_token_input.set_value("agent-ui")
        dialog.openai_api_key_input.set_value("sk-ui")
        dialog.local_api_token_input.set_value("api-ui")
        dialog.mcp_token_input.set_value("mcp-ui")
        dialog.provider_input.setText("openai-compatible")
        dialog.model_input.setText("gpt-settings")
        dialog.base_url_input.setText("https://example.test/v1")
        dialog.organization_input.setText("org-demo")
        dialog.project_input.setText("proj-demo")
        dialog.timeout_input.setValue(55)
        dialog.mcp_enabled_checkbox.setChecked(True)
        dialog.mcp_host_input.setText("127.0.0.1")
        dialog.mcp_port_input.setValue(41850)
        dialog.mcp_path_input.setText("/bridge")
        dialog.mcp_public_base_input.setText("https://public.example")
        dialog.mcp_tunnel_url_input.setText("https://demo.trycloudflare.com")
        dialog.mcp_full_url_input.setText("https://agent.example/tools/mcp")
        dialog.mcp_auth_mode_input.setCurrentIndex(dialog.mcp_auth_mode_input.findData("bearer"))
        dialog._apply()

        loaded = self.settings_service.load()
        self.assertTrue(loaded.general.integration_enabled)
        self.assertFalse(loaded.general.use_local_api)
        self.assertEqual(loaded.local_api.effective_local_api_url, "https://board.example/api")
        self.assertEqual(loaded.auth.auth_mode, "bearer")
        self.assertEqual(loaded.auth.access_token, "agent-ui")
        self.assertEqual(loaded.auth.local_api_bearer_token, "api-ui")
        self.assertEqual(loaded.openai.model, "gpt-settings")
        self.assertEqual(loaded.mcp.local_mcp_url, "http://127.0.0.1:41850/bridge")
        self.assertEqual(loaded.mcp.derived_public_mcp_url, "https://public.example/bridge")
        self.assertEqual(loaded.mcp.effective_mcp_url, "https://agent.example/tools/mcp")

        reloaded_service = SettingsService(
            SettingsStore(settings_file=self.settings_file, logger=self.logger), self.logger
        )
        reopened = SettingsWindow(
            reloaded_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        self.assertTrue(reopened.integration_enabled_checkbox.isChecked())
        self.assertTrue(reopened.auto_connect_checkbox.isChecked())
        self.assertEqual(reopened.runtime_local_api_url_input.text(), "http://127.0.0.1:43020")
        self.assertEqual(reopened.effective_local_api_url_input.text(), "https://board.example/api")
        self.assertEqual(reopened.mcp_local_url_input.text(), "http://127.0.0.1:41850/bridge")
        self.assertEqual(reopened.mcp_effective_url_input.text(), "https://agent.example/tools/mcp")
        self.assertEqual(reopened.provider_input.text(), "openai-compatible")
        self.assertEqual(
            reopened.openai_api_key_input.input.echoMode(), QLineEdit.EchoMode.Password
        )
        reopened.close()
        dialog.close()

    def test_copy_and_show_hide_controls_work(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.mcp_full_url_input.setText("https://agent.example/tools/mcp")
        dialog.mcp_full_url_input.copy_button.click()
        self.assertEqual(QGuiApplication.clipboard().text(), "https://agent.example/tools/mcp")

        dialog.access_token_input.set_value("token-123")
        self.assertEqual(dialog.access_token_input.input.echoMode(), QLineEdit.EchoMode.Password)
        dialog.access_token_input.toggle_button.click()
        self.assertEqual(dialog.access_token_input.input.echoMode(), QLineEdit.EchoMode.Normal)
        dialog.access_token_input.copy_button.click()
        self.assertEqual(QGuiApplication.clipboard().text(), "token-123")
        dialog.close()

    def test_cancel_does_not_persist_changes(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.local_api_base_url_input.setText("https://discard.example")
        dialog.reject()

        loaded = self.settings_service.load()
        self.assertEqual(loaded.local_api.local_api_base_url_override, "")

    def test_reset_restores_defaults_in_form(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.local_api_base_url_input.setText("https://custom.example")
        dialog.auth_mode_input.setCurrentIndex(dialog.auth_mode_input.findData("bearer"))

        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog._reset_form()

        self.assertEqual(dialog.local_api_base_url_input.text(), "")
        self.assertEqual(dialog.auth_mode_input.currentData(), "none")
        dialog.close()

    def test_single_connection_button_updates_diagnostics(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        with patch.object(
            self.settings_service,
            "test_target",
            return_value=ConnectionCheckResult(
                target="external",
                status="success",
                message="Внешний endpoint доступен по адресу https://agent.example/tools/mcp.",
                checked_at="2026-03-24T10:00:00Z",
            ),
        ):
            dialog.test_external_button.click()
            self._wait_for_connection_check(dialog)

        self.assertEqual(dialog.external_status_input.text(), "Успешно")
        self.assertIn("https://agent.example/tools/mcp", dialog.external_message_label.text())
        dialog.close()

    def test_runtime_buttons_and_connection_card_work(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.mcp_enabled_checkbox.setChecked(True)
        dialog.mcp_host_input.setText("127.0.0.1")
        dialog.mcp_port_input.setValue(41831)
        dialog.mcp_path_input.setText("/mcp")
        dialog.mcp_public_base_input.setText("https://public.example")
        dialog.mcp_tunnel_url_input.setText("https://demo.ngrok-free.app")
        dialog._sync_derived_fields()
        self.assertIn("demo.ngrok-free.app", dialog.mcp_resolved_hosts_input.text())

        dialog.start_mcp_button.click()
        self._wait_for_runtime_operation(dialog)

        self.assertIn("MCP сервер запущен", dialog.runtime_mcp_status_input.text())
        self.assertEqual(dialog.mcp_public_endpoint_input.text(), "https://public.example/mcp")
        self.assertEqual(dialog.mcp_tunnel_endpoint_input.text(), "https://demo.ngrok-free.app/mcp")
        dialog.copy_connection_card_button.click()
        clipboard = QGuiApplication.clipboard().text()
        self.assertIn("AUTOSTOP CRM — КАРТОЧКА ПОДКЛЮЧЕНИЯ GPT / MCP", clipboard)
        self.assertIn("effective_mcp_url = https://public.example/mcp", clipboard)
        self.assertIn("derived_tunnel_mcp_url = https://demo.ngrok-free.app/mcp", clipboard)

        dialog.stop_mcp_button.click()
        self._wait_for_runtime_operation(dialog)
        self.assertIn("остановлен", dialog.runtime_mcp_status_input.text())
        dialog.close()

    def test_export_settings_snapshot_writes_selected_file(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        export_path = Path(self.temp_dir.name) / "integration-settings.export.json"

        with patch(
            "minimal_kanban.ui.settings_window.QFileDialog.getSaveFileName",
            return_value=(str(export_path), "JSON Files (*.json)"),
        ):
            dialog._export_settings_snapshot()

        self.assertTrue(export_path.exists())
        self.assertIn('"general"', export_path.read_text(encoding="utf-8"))
        self.assertIn(str(export_path), dialog.status_label.text())
        dialog.close()

    def test_export_write_creates_parent_directory_and_reports_errors(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        export_path = Path(self.temp_dir.name) / "nested" / "settings.txt"

        dialog._write_export_file(export_path, "payload", "Экспортирован: {path}")

        self.assertEqual(export_path.read_text(encoding="utf-8"), "payload")
        self.assertIn(str(export_path), dialog.status_label.text())

        with patch(
            "minimal_kanban.ui.settings_window.Path.write_text", side_effect=OSError("disk full")
        ):
            dialog._write_export_file(
                Path(self.temp_dir.name) / "blocked.txt",
                "payload",
                "Экспортирован: {path}",
            )

        self.assertIn("Не удалось экспортировать файл", dialog.status_label.text())
        self.assertEqual(dialog.status_label.property("tone"), "error")

        existing_path = Path(self.temp_dir.name) / "existing-export.txt"
        existing_path.write_text("original", encoding="utf-8")
        with patch("minimal_kanban.ui.settings_window.Path.replace", side_effect=OSError("locked")):
            dialog._write_export_file(existing_path, "replacement", "Экспортирован: {path}")

        self.assertEqual(existing_path.read_text(encoding="utf-8"), "original")
        self.assertEqual(list(existing_path.parent.glob(f".{existing_path.name}.*.tmp")), [])
        self.assertIn("Не удалось экспортировать файл", dialog.status_label.text())

        oversized_path = Path(self.temp_dir.name) / "oversized-export.txt"
        oversized_path.write_text("original", encoding="utf-8")
        with patch("minimal_kanban.ui.settings_window.SETTINGS_EXPORT_FILE_MAX_BYTES", 3):
            dialog._write_export_file(oversized_path, "abcd", "Экспортирован: {path}")

        self.assertEqual(oversized_path.read_text(encoding="utf-8"), "original")
        self.assertEqual(list(oversized_path.parent.glob(f".{oversized_path.name}.*.tmp")), [])
        self.assertIn("размер данных превышает 3 байт", dialog.status_label.text())
        self.assertEqual(dialog.status_label.property("tone"), "error")
        dialog.close()

    def test_main_window_optional_publish_actions_use_consistent_messages(self) -> None:
        self.window._access_board_url = ""
        self.window.copy_access_url()
        self.assertIn("не настроена", self.window.status_label.text().lower())

        self.window._effective_mcp_url = ""
        with patch("minimal_kanban.ui.main_window.webbrowser.open") as open_browser:
            self.window.open_mcp_endpoint()
        open_browser.assert_not_called()
        self.assertIn("не настроен", self.window.status_label.text().lower())

        self.window._effective_mcp_url = "file:///C:/Users/Public/secret.txt"
        with patch("minimal_kanban.ui.main_window.webbrowser.open") as open_browser:
            self.window.open_mcp_endpoint()
        open_browser.assert_not_called()
        self.assertIn("http(s)", self.window.status_label.text().lower())

        self.window._access_board_url = "https://board.example/share"
        self.window.copy_access_url()
        self.assertEqual(QGuiApplication.clipboard().text(), "https://board.example/share")

        self.window._effective_mcp_url = "https://agent.example/mcp"
        with patch("minimal_kanban.ui.main_window.webbrowser.open") as open_browser:
            self.window.open_mcp_endpoint()
        open_browser.assert_called_once_with("https://agent.example/mcp")
        self.assertIn("mcp url", self.window.status_label.text().lower())

    def test_settings_local_files_report_open_result(self) -> None:
        dialog = self.window.build_settings_window()
        actions = (
            (dialog._open_mcp_log, "Открыт MCP startup log"),
            (dialog._open_connection_docs, "Открыта инструкция подключения"),
        )
        for opened in (False, True):
            with patch(
                "minimal_kanban.ui.settings_window.QDesktopServices.openUrl",
                return_value=opened,
            ) as open_url:
                for action, success_text in actions:
                    with self.subTest(action=action.__name__, opened=opened):
                        action()
                        if opened:
                            self.assertIn(success_text, dialog.status_label.text())
                        else:
                            self.assertEqual(dialog.status_label.text(), "Не удалось открыть файл.")
                        self.assertEqual(
                            dialog.status_label.property("tone"),
                            "success" if opened else "error",
                        )
                        self.assertTrue(open_url.call_args.args[0].isLocalFile())
        dialog.close()

    def test_main_window_publishes_connector_files_with_resolved_chatgpt_auth_mode(self) -> None:
        settings = self.settings_service.load()

        with patch("minimal_kanban.ui.main_window.write_connector_files") as write_files:
            saved = self.settings_service.save(
                settings.__class__.from_dict(
                    {
                        **settings.to_dict(),
                        "general": {
                            **settings.general.to_dict(),
                            "integration_enabled": True,
                        },
                        "mcp": {
                            **settings.mcp.to_dict(),
                            "mcp_enabled": True,
                            "public_https_base_url": "https://mcp.example",
                            "mcp_auth_mode": "bearer",
                            "mcp_bearer_token": "",
                        },
                        "auth": {
                            **settings.auth.to_dict(),
                            "mcp_bearer_token": "",
                        },
                    }
                )
            )
            self.window._on_settings_saved(saved)

        self.assertEqual(write_files.call_args.kwargs["auth_mode"], "none")

        with patch("minimal_kanban.ui.main_window.write_connector_files") as write_files:
            saved = self.settings_service.save(
                settings.__class__.from_dict(
                    {
                        **settings.to_dict(),
                        "general": {
                            **settings.general.to_dict(),
                            "integration_enabled": True,
                        },
                        "mcp": {
                            **settings.mcp.to_dict(),
                            "mcp_enabled": True,
                            "public_https_base_url": "https://mcp.example",
                            "mcp_auth_mode": "bearer",
                            "mcp_bearer_token": "mcp-secret",
                        },
                        "auth": {
                            **settings.auth.to_dict(),
                            "mcp_bearer_token": "mcp-secret",
                        },
                    }
                )
            )
            self.window._on_settings_saved(saved)

        self.assertEqual(write_files.call_args.kwargs["auth_mode"], "oauth_2_1_pkce")

    def test_connect_to_chatgpt_wizard_shows_warning_and_copies_payload(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )

        dialog.connect_chatgpt_button.click()
        wizard = dialog._connect_dialog

        self.assertIsNotNone(wizard)
        assert wizard is not None
        self.assertIn("Сначала запустите MCP сервер", wizard.warning_label.text())
        self.assertTrue(wizard.mcp_token_input.isHidden())
        step_text = "\n".join(label.text() for label in wizard.step_instruction_labels)
        self.assertIn("В ChatGPT откройте настройки", step_text)
        self.assertNotIn("Settings ->", step_text)

        wizard.copy_all_button.click()
        clipboard = QGuiApplication.clipboard().text()
        self.assertIn("effective_mcp_url = http://127.0.0.1:41831/mcp", clipboard)
        self.assertIn("local_mcp_url = http://127.0.0.1:41831/mcp", clipboard)
        self.assertIn("effective_local_api_url = http://127.0.0.1:41731", clipboard)
        self.assertIn("- agent_bootstrap", clipboard)
        self.assertIn("- agent_board_digest", clipboard)
        self.assertIn("- prepare_action_contract", clipboard)
        self.assertNotIn("- list_columns", clipboard)

        wizard.close()
        dialog.close()

    def test_publication_runtime_updates_and_clears_tunnel_url(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            tunnel_controller=FakeTunnelController(),
            parent=self.window,
        )
        dialog.mcp_enabled_checkbox.setChecked(True)
        dialog.start_mcp_button.click()
        self._wait_for_runtime_operation(dialog)

        self.assertEqual(dialog.mcp_tunnel_url_input.text(), "https://demo.ngrok-free.app")
        self.assertEqual(dialog.mcp_effective_url_input.text(), "https://demo.ngrok-free.app/mcp")

        dialog.stop_mcp_button.click()
        self._wait_for_runtime_operation(dialog)

        self.assertEqual(dialog.mcp_tunnel_url_input.text(), "")
        self.assertEqual(dialog.mcp_effective_url_input.text(), "http://127.0.0.1:41831/mcp")
        dialog.close()

    def test_publication_runtime_skips_tunnel_when_public_mcp_url_is_configured(self) -> None:
        tunnel = FakeTunnelController()
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            tunnel_controller=tunnel,
            parent=self.window,
        )
        dialog.mcp_enabled_checkbox.setChecked(True)
        dialog.mcp_public_base_input.setText("https://public.example")
        dialog.start_mcp_button.click()
        self._wait_for_runtime_operation(dialog)

        self.assertEqual(tunnel.start_calls, 0)
        self.assertEqual(dialog.mcp_tunnel_url_input.text(), "")
        self.assertEqual(dialog.mcp_effective_url_input.text(), "https://public.example/mcp")
        dialog.close()

    def test_runtime_diagnostics_do_not_restore_form_saved_before_tunnel_start(self) -> None:
        tunnel = FakeTunnelController()
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            tunnel_controller=tunnel,
            parent=self.window,
        )
        self.addCleanup(dialog.close)
        dialog.mcp_enabled_checkbox.setChecked(True)
        start = tunnel.start

        def start_after_peer_save(settings):
            self.settings_service.update_section(
                "local_api", {"local_api_port": 44234}, persist=True
            )
            return start(settings)

        with patch.object(tunnel, "start", side_effect=start_after_peer_save):
            dialog._start_mcp_runtime()
            self._wait_for_runtime_operation(dialog)

        persisted = self.settings_service.load()
        self.assertEqual(persisted.local_api.local_api_port, 44234)
        self.assertEqual(dialog.local_api_port_input.value(), 44234)
        self.assertEqual(persisted.mcp.tunnel_url, "https://demo.ngrok-free.app")
        self.assertEqual(persisted.diagnostics.mcp_status, "success")

    def test_delayed_single_check_reports_changed_settings_without_overwriting_them(self) -> None:
        dialog = self.window.build_settings_window()

        def check_after_save(_settings, target):
            self.settings_service.update_section(
                "local_api", {"local_api_port": 44356}, persist=True
            )
            return ConnectionCheckResult(target, "success", "Old endpoint worked")

        with patch.object(self.settings_service, "test_target", side_effect=check_after_save):
            completed = []
            dialog.single_check_finished.connect(lambda request, result: completed.append(result))
            self.assertTrue(dialog._run_single_test("local_api"))
            self._wait_for_connection_check(dialog)
        result = completed[0]
        self.assertEqual(self.settings_service.load().local_api.local_api_port, 44356)
        self.assertEqual(dialog.local_api_port_input.value(), 44356)
        self.assertEqual(result.status, "warning")
        self.assertIn("изменились", result.message)
        self.assertIn("изменились", dialog.status_label.text())

    def test_delayed_full_check_displays_current_diagnostics(self) -> None:
        dialog = self.window.build_settings_window()

        def check_after_save(_settings):
            self.settings_service.update_section(
                "local_api", {"local_api_port": 44367}, persist=True
            )
            result = ConnectionCheckResult("local_api", "success", "Old endpoint worked")
            return ConnectionTestSummary(
                "synthetic-time", result, result, result, result, "success", (), ()
            )

        with (
            patch.object(self.settings_service, "test_connections", side_effect=check_after_save),
            patch.object(QMessageBox, "information") as popup,
        ):
            dialog._test_connections()
            self._wait_for_connection_check(dialog)
        self.assertEqual(self.settings_service.load().local_api.local_api_port, 44367)
        self.assertEqual(dialog.local_api_port_input.value(), 44367)
        self.assertIn("изменились", popup.call_args.args[2])
        self.assertNotIn("Old endpoint worked", popup.call_args.args[2])

    def _wait_for_connection_check(self, dialog) -> None:
        deadline = time.monotonic() + 3
        while dialog._connection_check is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.001)
        self.assertIsNone(dialog._connection_check)

    def test_full_connection_check_keeps_ui_responsive_and_rejects_duplicates(self) -> None:
        dialog = self.window.build_settings_window()
        started, release, heartbeat = threading.Event(), threading.Event(), threading.Event()
        gui_thread = threading.get_ident()
        worker_threads = []
        apply_threads = []
        apply_summary = self.settings_service.apply_test_summary

        def probe(settings):
            worker_threads.append(threading.get_ident())
            started.set()
            if not release.wait(2):
                raise RuntimeError("test probe timed out")
            result = ConnectionCheckResult("local_api", "success", "Synthetic endpoint worked")
            return ConnectionTestSummary(
                "synthetic-time", result, result, result, result, "success", (), ()
            )

        def apply(settings, summary, **kwargs):
            apply_threads.append(threading.get_ident())
            return apply_summary(settings, summary, **kwargs)

        with (
            patch.object(self.settings_service, "test_connections", side_effect=probe) as check,
            patch.object(self.settings_service, "apply_test_summary", side_effect=apply),
            patch.object(QMessageBox, "information") as popup,
        ):
            try:
                QTimer.singleShot(10, heartbeat.set)
                dialog._test_connections()
                self.assertTrue(started.wait(1))
                dialog._test_connections()
                deadline = time.monotonic() + 1
                while not heartbeat.is_set() and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.001)
                self.assertTrue(heartbeat.is_set())
                self.assertFalse(dialog.save_button.isEnabled())
                self.assertTrue(dialog.cancel_button.isEnabled())
                check.assert_called_once()
            finally:
                release.set()
                self._wait_for_connection_check(dialog)
            popup.assert_called_once()
        self.assertNotEqual(worker_threads, [gui_thread])
        self.assertTrue(apply_threads)
        self.assertEqual(set(apply_threads), {gui_thread})
        self.assertTrue(dialog.save_button.isEnabled())

    def test_closed_connection_check_discards_results(self) -> None:
        dialog = self.window.build_settings_window()
        started, release = threading.Event(), threading.Event()

        def probe(settings):
            started.set()
            release.wait(2)
            result = ConnectionCheckResult("local_api", "success", "Synthetic endpoint worked")
            return ConnectionTestSummary(
                "synthetic-time", result, result, result, result, "success", (), ()
            )

        with (
            patch.object(self.settings_service, "test_connections", side_effect=probe),
            patch.object(self.settings_service, "apply_test_summary") as apply,
            patch.object(QMessageBox, "information") as popup,
        ):
            try:
                dialog._test_connections()
                self.assertTrue(started.wait(1))
                dialog.reject()
            finally:
                release.set()
                self._wait_for_connection_check(dialog)
            apply.assert_not_called()
            popup.assert_not_called()

    def test_failed_connection_check_restores_controls_without_exposing_error(self) -> None:
        dialog = self.window.build_settings_window()
        with (
            patch.object(
                self.settings_service, "test_connections", side_effect=RuntimeError("private-token")
            ),
            patch.object(self.settings_service, "apply_test_summary") as apply,
        ):
            dialog._test_connections()
            self._wait_for_connection_check(dialog)
            apply.assert_not_called()
        self.assertTrue(dialog.save_button.isEnabled())
        self.assertTrue(dialog.test_all_button.isEnabled())
        self.assertNotIn("private-token", dialog.status_label.text())
        self.assertIn("Повторите", dialog.status_label.text())

    def test_runtime_start_reports_settings_changed_during_launch(self) -> None:
        dialog = self.window.build_settings_window()
        dialog.mcp_enabled_checkbox.setChecked(True)
        start = self.controller.start

        def launch_after_save(settings):
            self.settings_service.update_section("mcp", {"mcp_port": 44478}, persist=True)
            return start(settings)

        with patch.object(self.controller, "start", side_effect=launch_after_save):
            dialog._start_mcp_runtime()
            self._wait_for_runtime_operation(dialog)

        persisted = self.settings_service.load()
        self.assertEqual(persisted.mcp.mcp_port, 44478)
        self.assertEqual(persisted.diagnostics.mcp_status, "warning")
        self.assertIn("изменились", dialog.status_label.text())

    def test_connect_to_chatgpt_wizard_shows_token_and_runs_preflight(self) -> None:
        dialog = SettingsWindow(
            self.settings_service,
            "http://127.0.0.1:41731",
            mcp_controller=self.controller,
            parent=self.window,
        )
        dialog.mcp_enabled_checkbox.setChecked(True)
        dialog.mcp_public_base_input.setText("https://public.example")
        dialog.mcp_auth_mode_input.setCurrentIndex(dialog.mcp_auth_mode_input.findData("bearer"))
        dialog.mcp_token_input.set_value("mcp-secret")
        dialog.start_mcp_button.click()
        self._wait_for_runtime_operation(dialog)

        dialog.connect_chatgpt_button.click()
        wizard = dialog._connect_dialog

        self.assertIsNotNone(wizard)
        assert wizard is not None
        self.assertFalse(wizard.mcp_token_input.isHidden())
        self.assertIn("токен", wizard.step_token_label.text().lower())

        with patch.object(
            self.settings_service,
            "test_target",
            side_effect=[
                ConnectionCheckResult(
                    target="mcp",
                    status="success",
                    message="Локальный MCP доступен.",
                    checked_at="2026-03-24T10:00:00Z",
                ),
                ConnectionCheckResult(
                    target="external",
                    status="success",
                    message="Внешний MCP endpoint доступен.",
                    checked_at="2026-03-24T10:00:01Z",
                ),
            ],
        ):
            wizard.check_mcp_button.click()
            self._wait_for_connection_check(dialog)

        self.assertIn("Локальный MCP доступен.", wizard.preflight_status_label.text())
        self.assertIn("Внешний MCP endpoint доступен.", wizard.preflight_status_label.text())
        wizard.mcp_token_input.copy_button.click()
        self.assertEqual(QGuiApplication.clipboard().text(), "mcp-secret")

        with patch("minimal_kanban.ui.settings_window.QDesktopServices.openUrl") as open_url:
            wizard._open_chatgpt_home()

        open_url.assert_called_once()
        self.assertIn("настройках ChatGPT", wizard.preflight_status_label.text())
        self.assertNotIn("Settings ->", wizard.preflight_status_label.text())

        wizard.close()
        dialog.close()

    def test_chatgpt_wizard_links_report_browser_open_result(self) -> None:
        dialog = self.window.build_settings_window()
        dialog._open_chatgpt_connect_dialog()
        wizard = dialog._connect_dialog
        self.assertIsNotNone(wizard)
        assert wizard is not None

        links = (
            (
                wizard._open_chatgpt_home,
                "ChatGPT открыт. В настройках ChatGPT откройте Apps & Connectors и создайте MCP connector.",
            ),
            (
                wizard._open_openai_guide,
                "Открыта официальная документация OpenAI по MCP connectors.",
            ),
            (
                wizard._open_openai_apps_guide,
                "Открыта официальная документация OpenAI по подключению из ChatGPT.",
            ),
        )
        with patch(
            "minimal_kanban.ui.settings_window.QDesktopServices.openUrl", return_value=False
        ) as open_url:
            for action, _ in links:
                with self.subTest(action=action.__name__):
                    action()
                    self.assertEqual(
                        wizard.preflight_status_label.text(),
                        "Не удалось открыть ссылку в браузере.",
                    )
                    self.assertEqual(wizard.preflight_status_label.property("tone"), "error")
        self.assertEqual(open_url.call_count, 3)

        with patch("minimal_kanban.ui.settings_window.QDesktopServices.openUrl", return_value=True):
            for action, message in links:
                with self.subTest(action=action.__name__, opened=True):
                    action()
                    self.assertEqual(wizard.preflight_status_label.text(), message)
                    self.assertEqual(wizard.preflight_status_label.property("tone"), "success")

        wizard.close()
        dialog.close()

    def test_settings_hide_internal_runtime_details_until_advanced_mode(self) -> None:
        dialog = self.window.build_settings_window()
        dialog.show()
        self.app.processEvents()

        self.assertFalse(dialog.local_api_section.isVisible())
        self.assertFalse(dialog.openai_section.isVisible())
        self.assertFalse(dialog.auth_section.isVisible())
        self.assertFalse(dialog.open_mcp_log_button.isVisible())
        self.assertFalse(dialog.copy_mcp_error_button.isVisible())

        dialog.show_advanced_checkbox.setChecked(True)
        self.app.processEvents()

        self.assertTrue(dialog.local_api_section.isVisible())
        self.assertTrue(dialog.openai_section.isVisible())
        self.assertTrue(dialog.auth_section.isVisible())
        self.assertTrue(dialog.open_mcp_log_button.isVisible())
        self.assertTrue(dialog.copy_mcp_error_button.isVisible())
        dialog.close()


if __name__ == "__main__":
    unittest.main()
