from __future__ import annotations

import asyncio
import io
import json
import sys
import unittest
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

if __package__:
    from tests.http_fixture_support import FakeReadableResponse as FakeResponse
    from tests.module_loader_support import load_module_from_file
else:
    from http_fixture_support import FakeReadableResponse as FakeResponse
    from module_loader_support import load_module_from_file

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "browser_smoke.py"
SOURCE_PATHS = tuple(sorted((ROOT / "scripts").glob("browser_smoke*.py")))


def browser_smoke_source() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in SOURCE_PATHS)


def load_browser_smoke_module() -> ModuleType:
    return load_module_from_file("browser_smoke", SCRIPT_PATH)


class BrowserSmokeScriptTests(unittest.TestCase):
    def test_client_link_roundtrip_waits_for_delayed_frontend_mutation_before_save(self) -> None:
        load_browser_smoke_module()
        core = sys.modules["browser_smoke_core"]

        async def exercise():
            finished = asyncio.Event()
            waiting = asyncio.Event()
            clicks = []

            @asynccontextmanager
            async def response(_predicate):
                # HTTP response is available while the frontend mutation is
                # still waiting for its subsequent snapshot refresh.
                yield

            async def click(selector):
                clicks.append(selector)
                if selector == "#saveCardButton":
                    self.assertTrue(finished.is_set(), "Save raced the pending client mutation")

            async def wait_until_ready(_expression, *, arg):
                self.assertEqual(arg, {"cardId": "created-card", "clientId": "existing-client"})
                waiting.set()
                await finished.wait()

            page = SimpleNamespace(
                click=AsyncMock(side_effect=click),
                fill=AsyncMock(),
                wait_for_selector=AsyncMock(),
                wait_for_function=AsyncMock(side_effect=wait_until_ready),
                evaluate=AsyncMock(return_value=True),
                expect_response=response,
                locator=Mock(return_value=SimpleNamespace(wait_for=AsyncMock(), click=AsyncMock())),
            )
            runtime = SimpleNamespace(
                client_id="existing-client",
                client_card_id="client-order-card",
                service=SimpleNamespace(
                    list_clients=Mock(return_value={"clients": [{"id": "existing-client"}]}),
                    get_board_snapshot=Mock(
                        return_value={
                            "cards": [{"id": "created-card", "title": "Core smoke created card"}]
                        }
                    ),
                    get_card=Mock(
                        return_value={
                            "card": {"id": "created-card", "client_id": "existing-client"}
                        }
                    ),
                ),
            )
            with (
                patch.object(core, "_wait_modal_open", AsyncMock()),
                patch.object(core, "_wait_modal_closed", AsyncMock()),
                patch.object(core, "_wait_clients_search_ready", AsyncMock()),
                patch.object(core, "_is_modal_open", AsyncMock(return_value=True)),
            ):
                task = asyncio.create_task(core._exercise_client_link_roundtrip(page, runtime))
                try:
                    await asyncio.wait_for(waiting.wait(), timeout=1)
                    self.assertNotIn("#saveCardButton", clicks)
                    self.assertFalse(task.done())
                    finished.set()
                    result = await asyncio.wait_for(task, timeout=1)
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                self.assertTrue(result["clients_search_selects_realistic_row"])
                self.assertTrue(result["clients_repair_order_returns_to_client"])
                self.assertEqual(clicks.count("#saveCardButton"), 1)

        asyncio.run(exercise())

    def test_zero_start_port_skips_listener_probe(self) -> None:
        load_browser_smoke_module()
        runtime = sys.modules["browser_smoke_runtime"]
        with patch.object(
            runtime, "_port_has_listener", side_effect=AssertionError("unexpected TCP probe")
        ) as probe:
            self.assertEqual(runtime._first_free_port(0), 0)
        probe.assert_not_called()

        with patch.object(runtime, "_port_has_listener", side_effect=[True, False]) as probe:
            self.assertEqual(runtime._first_free_port(42731), 42732)
        self.assertEqual(
            probe.call_args_list,
            [call("127.0.0.1", 42731), call("127.0.0.1", 42732)],
        )

    def test_loader_restores_previous_module_entry(self) -> None:
        module_name = "browser_smoke"
        previous_module = sys.modules.get(module_name)
        had_previous_module = module_name in sys.modules
        sentinel = ModuleType(module_name)
        sys.modules[module_name] = sentinel

        try:
            loaded_module = load_browser_smoke_module()

            self.assertIsNot(loaded_module, sentinel)
            self.assertIs(sys.modules[module_name], sentinel)
        finally:
            if had_previous_module:
                sys.modules[module_name] = previous_module
            else:
                sys.modules.pop(module_name, None)

    def test_success_login_helper_uses_only_local_admin_success_path(self) -> None:
        load_browser_smoke_module()
        support = sys.modules["browser_smoke_support"]
        page = SimpleNamespace(
            wait_for_selector=AsyncMock(),
            wait_for_function=AsyncMock(),
            fill=AsyncMock(),
            click=AsyncMock(),
            evaluate=AsyncMock(return_value=False),
        )
        order = Mock()
        order.attach_mock(page.wait_for_selector, "wait_for_selector")
        order.attach_mock(page.wait_for_function, "wait_for_function")
        order.attach_mock(page.fill, "fill")
        order.attach_mock(page.click, "click")
        order.attach_mock(page.evaluate, "evaluate")

        asyncio.run(support._login_successfully(page))

        page.wait_for_selector.assert_awaited_once_with("#identityInput", state="visible")
        self.assertEqual(
            page.fill.await_args_list,
            [
                call("#identityInput", "admin"),
                call("#identityPassword", "admin"),
            ],
        )
        page.click.assert_awaited_once_with("#identitySave")
        waits = " ".join(str(item) for item in page.wait_for_function.await_args_list)
        self.assertIn("__AUTOSTOP_UI_BOUND__", waits)
        self.assertIn("#identityModal", waits)
        self.assertIn("Неверный логин или пароль", waits)
        self.assertNotIn("wrong-password", waits)
        page.evaluate.assert_awaited_once()
        ordered_calls = order.mock_calls
        ui_ready = call.wait_for_function(
            "() => window.__AUTOSTOP_UI_BOUND__ === true",
            timeout=support.SMOKE_UI_BIND_TIMEOUT_MS,
        )
        modal_closed = call.wait_for_function(
            "(selector) => !document.querySelector(selector)?.classList.contains('is-open')",
            arg="#identityModal",
        )
        status_ready_index = next(
            index
            for index, item in enumerate(ordered_calls)
            if item.args and "statusLine" in str(item.args[0])
        )
        self.assertLess(
            ordered_calls.index(ui_ready), ordered_calls.index(call.fill("#identityInput", "admin"))
        )
        self.assertLess(
            ordered_calls.index(call.fill("#identityPassword", "admin")),
            ordered_calls.index(call.click("#identitySave")),
        )
        self.assertLess(
            ordered_calls.index(call.click("#identitySave")), ordered_calls.index(modal_closed)
        )
        self.assertLess(ordered_calls.index(modal_closed), status_ready_index)

    def test_browser_login_keeps_negative_regression_before_success_helper(self) -> None:
        module = load_browser_smoke_module()
        page = SimpleNamespace(
            wait_for_selector=AsyncMock(),
            wait_for_function=AsyncMock(),
            fill=AsyncMock(),
            click=AsyncMock(),
            evaluate=AsyncMock(),
        )
        success = AsyncMock()
        order = Mock()
        order.attach_mock(page.wait_for_selector, "wait_for_selector")
        order.attach_mock(page.wait_for_function, "wait_for_function")
        order.attach_mock(page.evaluate, "evaluate")
        order.attach_mock(page.fill, "fill")
        order.attach_mock(page.click, "click")
        order.attach_mock(success, "success")

        with patch.object(module, "_login_successfully", success):
            asyncio.run(module._login(page))

        self.assertEqual(
            page.fill.await_args_list,
            [
                call("#identityInput", "admin"),
                call("#identityPassword", "wrong-password"),
            ],
        )
        injected_failure = str(page.evaluate.await_args)
        self.assertIn("browser-smoke-login-failure", injected_failure)
        waits = " ".join(str(item) for item in page.wait_for_function.await_args_list)
        self.assertIn("Неверный логин или пароль", waits)
        success.assert_awaited_once_with(page)
        ordered_calls = order.mock_calls
        ui_ready = call.wait_for_function(
            "() => window.__AUTOSTOP_UI_BOUND__ === true",
            timeout=module.SMOKE_UI_BIND_TIMEOUT_MS,
        )
        error_visible_index = next(
            index
            for index, item in enumerate(ordered_calls)
            if item.args and "identityMeta" in str(item.args[0])
        )
        failure_injected_index = next(
            index
            for index, item in enumerate(ordered_calls)
            if item.args and "browser-smoke-login-failure" in str(item.args[0])
        )
        wrong_password_index = ordered_calls.index(call.fill("#identityPassword", "wrong-password"))
        submit_index = ordered_calls.index(call.click("#identitySave"))
        self.assertLess(ordered_calls.index(ui_ready), failure_injected_index)
        self.assertLess(failure_injected_index, wrong_password_index)
        self.assertLess(wrong_password_index, submit_index)
        self.assertLess(submit_index, error_visible_index)
        self.assertLess(error_visible_index, ordered_calls.index(call.success(page)))

    def test_profile_registry_has_unique_core_subset_and_tags(self) -> None:
        module = load_browser_smoke_module()

        registry_names = [scenario.name for scenario in module.SCENARIO_REGISTRY]
        self.assertEqual(len(registry_names), len(set(registry_names)))
        self.assertTrue(module.CORE_SMOKE_SCENARIOS)
        self.assertTrue(set(module.CORE_SMOKE_SCENARIOS) < set(module.SMOKE_SCENARIOS))
        self.assertEqual(
            module.scenarios_for_profile(module.PROFILE_CORE),
            module.CORE_SMOKE_SCENARIOS,
        )
        self.assertEqual(
            module.scenarios_for_profile(module.PROFILE_FULL),
            module.SMOKE_SCENARIOS,
        )
        self.assertTrue(
            all(module.PROFILE_FULL in scenario.tags for scenario in module.SCENARIO_REGISTRY)
        )

    def test_profile_parser_defaults_to_full_and_rejects_unknown_profile(self) -> None:
        module = load_browser_smoke_module()

        self.assertEqual(module.build_parser().parse_args([]).profile, module.PROFILE_FULL)
        self.assertEqual(
            module.build_parser().parse_args(["--profile", "core"]).profile,
            module.PROFILE_CORE,
        )
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            module.build_parser().parse_args(["--profile", "unknown"])

    def test_full_preflight_reports_all_missing_dependencies_deterministically(self) -> None:
        module = load_browser_smoke_module()
        available = {
            "playwright": lambda: True,
            "chromium": lambda: True,
            "qt_pdf": lambda: True,
            "pdfinfo": lambda: True,
            "pdftotext": lambda: True,
        }

        with patch.dict(module.BROWSER_DEPENDENCY_PROBES, available, clear=True):
            self.assertEqual(module.missing_browser_dependencies(module.PROFILE_FULL), [])
        missing_one = {**available, "pdfinfo": lambda: False}
        with patch.dict(module.BROWSER_DEPENDENCY_PROBES, missing_one, clear=True):
            self.assertEqual(
                module.missing_browser_dependencies(module.PROFILE_FULL),
                ["pdfinfo"],
            )
        missing_pdf_tools = {
            **available,
            "pdfinfo": lambda: False,
            "pdftotext": lambda: False,
        }
        with patch.dict(module.BROWSER_DEPENDENCY_PROBES, missing_pdf_tools, clear=True):
            self.assertEqual(
                module.missing_browser_dependencies(module.PROFILE_FULL),
                ["pdfinfo", "pdftotext"],
            )
            self.assertEqual(
                module.missing_browser_dependencies(module.PROFILE_CORE),
                [],
            )

    def test_command_probe_rejects_nonzero_version_probe(self) -> None:
        load_browser_smoke_module()
        profiles = sys.modules["browser_smoke_profiles"]
        failed_probe = type("Result", (), {"returncode": 1})()

        with (
            patch.object(profiles.shutil, "which", return_value="C:/tools/pdfinfo.exe"),
            patch.object(profiles.subprocess, "run", return_value=failed_probe),
        ):
            self.assertFalse(profiles._probe_command("pdfinfo"))

    def test_chromium_preflight_tries_runner_fallback_channels(self) -> None:
        load_browser_smoke_module()
        profiles = sys.modules["browser_smoke_profiles"]
        playwright_package = ModuleType("playwright")
        playwright_package.__path__ = []
        sync_api = ModuleType("playwright.sync_api")
        start = Mock()
        sync_api.sync_playwright = start
        launch_options = {
            "headless": True,
            "timeout": 10_000,
            "args": ["--disable-dev-shm-usage", "--no-sandbox"],
        }
        with (
            patch.dict(
                sys.modules,
                {"playwright": playwright_package, "playwright.sync_api": sync_api},
            ),
            patch.object(profiles, "_probe_python_module", return_value=True),
        ):
            for failures in range(4):
                with self.subTest(failed_launches=failures):
                    browser = Mock()
                    browser.is_connected.return_value = True
                    playwright = Mock()
                    launch_results = [RuntimeError("browser unavailable")] * failures
                    if failures < 3:
                        launch_results.append(browser)
                    playwright.chromium.launch.side_effect = launch_results
                    start.return_value.start.return_value = playwright

                    self.assertEqual(profiles._probe_chromium(), failures < 3)
                    expected_calls = [call(**launch_options)]
                    if failures >= 1:
                        expected_calls.append(call(**launch_options, channel="chrome"))
                    if failures >= 2:
                        expected_calls.append(call(**launch_options, channel="msedge"))
                    self.assertEqual(playwright.chromium.launch.call_args_list, expected_calls)
                    self.assertEqual(browser.close.call_count, int(failures < 3))
                    playwright.stop.assert_called_once()

    def test_toolchain_doctor_checks_pdf_dependencies_and_qt_backend(self) -> None:
        doctor = (ROOT / "scripts" / "toolchain_doctor.ps1").read_text(encoding="utf-8")

        self.assertIn('Test-CommandVersion -Name "pdfinfo" -Arguments @("-v") -Required', doctor)
        self.assertIn(
            'Test-CommandVersion -Name "pdftotext" -Arguments @("-v") -Required',
            doctor,
        )
        self.assertIn("from PySide6.QtPdf import QPdfDocument", doctor)

    def test_missing_dependency_main_fails_before_runtime_without_attempts(self) -> None:
        module = load_browser_smoke_module()
        output = io.StringIO()

        with (
            patch.object(module, "missing_browser_dependencies", return_value=["pdfinfo"]),
            patch.object(module, "start_temp_runtime") as start_runtime,
            patch.object(sys, "argv", ["browser_smoke.py", "--profile", "full"]),
            redirect_stdout(output),
        ):
            exit_code = module.main()

        self.assertEqual(exit_code, 2)
        start_runtime.assert_not_called()
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["error"], "missing_dependency")
        self.assertEqual(payload["profile"], "full")
        self.assertEqual(payload["missing_dependencies"], ["pdfinfo"])
        self.assertEqual(payload["scenarios"], {})
        self.assertNotIn("attempt", payload)
        self.assertNotIn("attempts", payload)

    def test_business_failure_is_not_retried(self) -> None:
        module = load_browser_smoke_module()
        output = io.StringIO()
        failed_result = {
            "ok": False,
            "profile": "core",
            "scenarios": {"desktop_board_card_roundtrip": False},
            "events": {"ok": True},
        }
        runner = AsyncMock(return_value=failed_result)

        with (
            patch.object(module, "missing_browser_dependencies", return_value=[]),
            patch.object(module, "run_temp_smoke", runner),
            patch.object(
                sys,
                "argv",
                ["browser_smoke.py", "--profile", "core", "--attempts", "4"],
            ),
            redirect_stdout(output),
        ):
            exit_code = module.main()

        self.assertEqual(exit_code, 1)
        runner.assert_awaited_once()
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["attempt"], 1)
        self.assertNotIn("attempts", payload)

    def test_browser_launch_failure_is_retried_at_most_once(self) -> None:
        module = load_browser_smoke_module()
        output = io.StringIO()
        runner = AsyncMock(side_effect=module.BrowserLaunchError("chromium startup failed"))

        with (
            patch.object(module, "missing_browser_dependencies", return_value=[]),
            patch.object(module, "run_temp_smoke", runner),
            patch.object(
                sys,
                "argv",
                ["browser_smoke.py", "--profile", "core", "--attempts", "4"],
            ),
            redirect_stdout(output),
        ):
            exit_code = module.main()

        self.assertEqual(exit_code, 1)
        self.assertEqual(runner.await_count, 2)
        payload = json.loads(output.getvalue())
        self.assertEqual(len(payload["attempts"]), 2)

    def test_failed_scenario_reports_only_project_locations_without_retry(self) -> None:
        module = load_browser_smoke_module()
        output = io.StringIO()
        namespace: dict[str, object] = {}
        source = (
            "async def exercise_fake_scenario(**kwargs):\n"
            "    confidential_local = 'synthetic-secret-never-print'\n"
            "    raise TimeoutError('synthetic response timeout')\n"
        )
        exec(compile(source, str(ROOT / "scripts" / "synthetic_scenario.py"), "exec"), namespace)
        runner = AsyncMock(side_effect=namespace["exercise_fake_scenario"])

        with (
            patch.object(module, "missing_browser_dependencies", return_value=[]),
            patch.object(module, "run_temp_smoke", runner),
            patch.object(sys, "argv", ["browser_smoke.py", "--profile", "core", "--attempts", "4"]),
            redirect_stdout(output),
        ):
            exit_code = module.main()

        self.assertEqual(exit_code, 1)
        runner.assert_awaited_once()
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["attempt"], 1)
        self.assertFalse(payload["events"]["capture_complete"])
        self.assertEqual(
            payload["failure_locations"][-1],
            {
                "file": "scripts/synthetic_scenario.py",
                "line": 3,
                "function": "exercise_fake_scenario",
            },
        )
        self.assertNotIn("synthetic-secret-never-print", json.dumps(payload["failure_locations"]))

    def test_temp_runtime_is_closed_on_success_and_browser_failure(self) -> None:
        module = load_browser_smoke_module()

        class Runtime:
            def __init__(self) -> None:
                self.closed = False

            def close(self) -> None:
                self.closed = True

        for result, side_effect in (({"ok": True}, None), (None, AssertionError("boom"))):
            runtime = Runtime()
            runner = AsyncMock(return_value=result, side_effect=side_effect)
            with (
                patch.object(module, "start_temp_runtime", return_value=runtime),
                patch.object(module, "run_browser_smoke", runner),
            ):
                if side_effect is None:
                    asyncio.run(module.run_temp_smoke(profile=module.PROFILE_CORE))
                else:
                    with self.assertRaises(AssertionError):
                        asyncio.run(module.run_temp_smoke(profile=module.PROFILE_CORE))
            self.assertTrue(runtime.closed)

    def test_journal_fixture_persists_all_commands_and_audit_in_one_write(self) -> None:
        load_browser_smoke_module()
        module = sys.modules["browser_smoke_runtime"]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            logger = module._logger()
            with closing(module.JsonStore(path, logger)) as store:
                service = module.CardService(store, logger)
                box = service.create_cashbox({"name": "Synthetic journal"})["cashbox"]["id"]
                with patch.object(store, "_write_state", wraps=store._write_state) as write:
                    module._seed_journal(service, box)
                    write.assert_called_once()
                service.create_cash_transaction(
                    {"cashbox_id": box, "amount": "1", "direction": "income", "note": "After seed"}
                )
            with closing(module.JsonStore(path, logger)) as fresh:
                bundle = fresh.read_bundle()

        rows = sorted(bundle["cash_transactions"], key=lambda row: row.registration_seq)
        self.assertEqual(len(rows), 261)
        self.assertEqual(rows[-1].note, "After seed")
        self.assertEqual(len({row.registration_seq for row in rows}), len(rows))
        expected = {
            f"Smoke journal batch {i:03d}": ("income" if i % 3 else "expense", (10 + i) * 100)
            for i in range(260)
        }
        self.assertEqual(
            {row.note: (row.direction, row.amount_minor) for row in rows[:-1]}, expected
        )
        audit = [
            e.details
            for e in bundle["events"]
            if e.action == "cash_transaction_created" and e.actor_name == "SMOKE"
        ]
        self.assertEqual(len(audit), 260)
        self.assertEqual({d["note"]: (d["direction"], d["amount_minor"]) for d in audit}, expected)

    def test_temp_runtime_builder_failure_cleans_temporary_directory(self) -> None:
        load_browser_smoke_module()
        runtime_module = sys.modules["browser_smoke_runtime"]
        temp_directory = SimpleNamespace(name="C:/temp/browser-smoke", cleanup=Mock())

        with (
            patch.object(
                runtime_module.tempfile,
                "TemporaryDirectory",
                return_value=temp_directory,
            ),
            patch.object(
                runtime_module,
                "_build_temp_runtime",
                side_effect=RuntimeError("seed failed"),
            ),
            self.assertRaisesRegex(RuntimeError, "seed failed"),
        ):
            runtime_module.start_temp_runtime()

        temp_directory.cleanup.assert_called_once_with()

    def test_temp_runtime_is_constructed_before_api_start(self) -> None:
        load_browser_smoke_module()
        runtime_module = sys.modules["browser_smoke_runtime"]
        api = Mock()

        with (
            patch.object(runtime_module, "ApiServer", return_value=api),
            patch.object(
                runtime_module,
                "TempRuntime",
                side_effect=RuntimeError("runtime construction failed"),
            ),
            self.assertRaisesRegex(RuntimeError, "runtime construction failed"),
        ):
            runtime_module.start_temp_runtime(start_port=42731)

        api.start.assert_not_called()
        api.stop.assert_not_called()

    def test_partial_api_start_attempts_transactional_stop(self) -> None:
        load_browser_smoke_module()
        runtime_module = sys.modules["browser_smoke_runtime"]
        api = Mock()
        api.start.side_effect = RuntimeError("api start failed")

        with self.assertRaisesRegex(RuntimeError, "api start failed"):
            runtime_module._start_api_transactionally(api)

        api.stop.assert_called_once_with()

    def test_uncertain_api_shutdown_retains_temp_state_and_reraises_start_error(self) -> None:
        load_browser_smoke_module()
        runtime_module = sys.modules["browser_smoke_runtime"]
        temp_directory = SimpleNamespace(name="C:/temp/browser-smoke", cleanup=Mock())
        api = Mock()
        start_error = RuntimeError("api start failed")
        stop_error = RuntimeError("api stop failed")
        cleanup_error = runtime_module._ApiStartupCleanupError(
            api=api,
            start_error=start_error,
            stop_error=stop_error,
        )

        try:
            with (
                patch.object(
                    runtime_module.tempfile,
                    "TemporaryDirectory",
                    return_value=temp_directory,
                ),
                patch.object(
                    runtime_module,
                    "_build_temp_runtime",
                    side_effect=cleanup_error,
                ),
                self.assertRaisesRegex(RuntimeError, "api start failed") as raised,
            ):
                runtime_module.start_temp_runtime()

            self.assertIs(start_error, raised.exception)
            temp_directory.cleanup.assert_not_called()
            self.assertIn((temp_directory, api), runtime_module._RETAINED_FAILED_RUNTIMES)
        finally:
            runtime_module._RETAINED_FAILED_RUNTIMES.clear()

    def test_temp_runtime_drain_timeout_keeps_files_and_retries_the_same_fence(self) -> None:
        load_browser_smoke_module()
        module = sys.modules["browser_smoke_runtime"]
        runtime = Mock(_drain_owner=None)
        runtime.api.wait_request_drain.side_effect = [False, True]
        with patch.object(module, "_RETAINED_FAILED_RUNTIMES", []) as retained:
            with self.assertRaisesRegex(RuntimeError, "drain timed out"):
                module.TempRuntime.close(runtime)
            self.assertEqual(retained, [(runtime.temp_dir, runtime.api)])
            runtime.api.stop.assert_not_called()
            runtime.state_store.close.assert_not_called()
            runtime.temp_dir.cleanup.assert_not_called()
            module.TempRuntime.close(runtime)
            self.assertEqual(retained, [])
            owner = runtime._drain_owner
            self.assertIsNotNone(owner)
            self.assertEqual(
                runtime.mock_calls,
                [
                    call.api.begin_request_drain(owner),
                    call.api.wait_request_drain(owner, 10),
                    call.api.wait_request_drain(owner, 10),
                    call.api.stop(),
                    call.state_store.close(),
                    call.temp_dir.cleanup(),
                ],
            )

    def test_temp_runtime_closes_store_before_removing_files_and_can_retry(self) -> None:
        load_browser_smoke_module()
        module = sys.modules["browser_smoke_runtime"]
        runtime = Mock(_drain_owner=None)
        runtime.state_store.close.side_effect = [RuntimeError("store busy"), None]
        with patch.object(module, "_RETAINED_FAILED_RUNTIMES", []) as retained:
            with self.assertRaisesRegex(RuntimeError, "store busy"):
                module.TempRuntime.close(runtime)
            self.assertEqual(retained, [(runtime.temp_dir, runtime.api)])
            runtime.temp_dir.cleanup.assert_not_called()
            runtime.reset_mock()
            module.TempRuntime.close(runtime)
            self.assertEqual(retained, [])
            self.assertEqual(
                runtime.mock_calls,
                [
                    call.api.wait_request_drain(runtime._drain_owner, 10),
                    call.api.stop(),
                    call.state_store.close(),
                    call.temp_dir.cleanup(),
                ],
            )

    def test_temp_runtime_close_retains_state_when_api_stop_is_uncertain(self) -> None:
        load_browser_smoke_module()
        runtime_module = sys.modules["browser_smoke_runtime"]
        temp_directory = SimpleNamespace(name="C:/temp/browser-smoke", cleanup=Mock())
        api = Mock()
        api.stop.side_effect = RuntimeError("api stop failed")
        runtime = SimpleNamespace(api=api, temp_dir=temp_directory, _drain_owner=None)

        try:
            with self.assertRaisesRegex(RuntimeError, "api stop failed"):
                runtime_module.TempRuntime.close(runtime)

            temp_directory.cleanup.assert_not_called()
            self.assertIn((temp_directory, api), runtime_module._RETAINED_FAILED_RUNTIMES)
        finally:
            runtime_module._RETAINED_FAILED_RUNTIMES.clear()

    def test_missing_or_failed_core_scenario_cannot_pass(self) -> None:
        module = load_browser_smoke_module()
        events = {"ok": True}
        passed = {name: True for name in module.CORE_SMOKE_SCENARIOS}

        self.assertTrue(module._profile_result_ok(module.CORE_SMOKE_SCENARIOS, passed, events))
        passed.pop(module.CORE_SMOKE_SCENARIOS[-1])
        self.assertFalse(module._profile_result_ok(module.CORE_SMOKE_SCENARIOS, passed, events))
        passed[module.CORE_SMOKE_SCENARIOS[-1]] = False
        self.assertFalse(module._profile_result_ok(module.CORE_SMOKE_SCENARIOS, passed, events))

    def test_script_is_import_safe_and_targets_temp_local_runtime_only(self) -> None:
        module = load_browser_smoke_module()
        script = browser_smoke_source()

        self.assertIn("desktop_board_card_roundtrip", module.SMOKE_SCENARIOS)
        self.assertIn("personal_extra_board_column", module.SMOKE_SCENARIOS)
        self.assertIn("display_dashboard_popup_1920x1080", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_board_load", module.SMOKE_SCENARIOS)
        self.assertIn("employees_repair_order_returns_to_employee", module.SMOKE_SCENARIOS)
        self.assertIn("clients_repair_order_returns_to_client", module.SMOKE_SCENARIOS)
        self.assertIn("repair_orders_list_returns_to_list", module.SMOKE_SCENARIOS)
        self.assertIn(
            "repair_orders_toolbar_stays_available_while_list_scrolls",
            module.SMOKE_SCENARIOS,
        )
        self.assertIn("cashboxes_journal_transfer_returns_to_cashbox", module.SMOKE_SCENARIOS)
        self.assertIn("cashbox_journal_filters_and_no_audit", module.SMOKE_SCENARIOS)
        self.assertIn("cashbox_journal_compact_cleanup", module.SMOKE_SCENARIOS)
        self.assertIn("escape_closes_top_modal_only", module.SMOKE_SCENARIOS)
        self.assertIn("operator_admin_employee_binding_returns_to_users", module.SMOKE_SCENARIOS)
        self.assertIn("login_gate_hides_board_until_operator_login", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_board_load", module.MOBILE_SMOKE_SCENARIOS)
        self.assertIn("mobile_personal_extra_column", module.MOBILE_SMOKE_SCENARIOS)
        self.assertIn("mobile_card_detail", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_cashboxes_workspace", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_repair_orders_workspace", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_clients_panel", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_employees_panel", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_archive_panel", module.SMOKE_SCENARIOS)
        self.assertIn("mobile_files_panel", module.SMOKE_SCENARIOS)
        self.assertIn("archive_search_filters_visible_rows", module.SMOKE_SCENARIOS)
        self.assertIn("clients_search_selects_realistic_row", module.SMOKE_SCENARIOS)
        self.assertIn("shared_files_scanability_markup", module.SMOKE_SCENARIOS)
        self.assertIn("repair_order_salary_override_popover", module.SMOKE_SCENARIOS)
        self.assertIn(
            "repair_order_material_executor_defaults_to_operator_employee",
            module.SMOKE_SCENARIOS,
        )
        self.assertIn("completion_act_editor_draft_roundtrip", module.SMOKE_SCENARIOS)
        self.assertIn("employee_shift_accrual_manual_salary", module.SMOKE_SCENARIOS)
        self.assertIn("employee_salary_balance_reset_non_cash", module.CORE_SMOKE_SCENARIOS)
        self.assertIn("payroll_chain_reaches_reports_and_reconciliation", module.SMOKE_SCENARIOS)
        self.assertNotIn("crm.autostopcrm.ru", script)
        self.assertTrue(callable(module.start_temp_runtime))
        self.assertTrue(callable(module.run_temp_smoke))
        self.assertTrue(callable(module._first_free_port))
        self.assertIn("BROWSER_READ_RETRY_LIMIT", script)
        self.assertIn("_is_transient_read_error", script)
        self.assertIn("async def _goto_with_retry(", script)
        self.assertIn("ERR_CONNECTION_RESET", script)
        self.assertIn("DEFAULT_BROWSER_SMOKE_TIMEOUT_SECONDS", script)
        self.assertIn("PLAYWRIGHT_CLOSE_TIMEOUT_SECONDS", script)
        self.assertIn("BENIGN_FAILED_REQUEST_MARKERS", script)
        self.assertIn("SMOKE_ACTION_TIMEOUT_MS = 20000", script)
        self.assertIn("SMOKE_NAVIGATION_TIMEOUT_MS = 15000", script)
        self.assertIn("SMOKE_UI_BIND_TIMEOUT_MS = 30000", script)
        self.assertIn("def _set_page_timeouts(page: Any) -> None:", script)
        self.assertIn("window.__AUTOSTOP_UI_BOUND__ === true", script)
        self.assertIn("!statusText.includes('Неверный логин или пароль')", script)
        self.assertIn('reconfigure(encoding="utf-8")', script)
        self.assertIn("await _close_with_timeout(context.close())", script)
        self.assertIn("--browser-timeout-seconds", script)
        self.assertIn("--attempts", script)
        self.assertIn('parser.add_argument("--attempts", default=4)', script)
        self.assertIn("attempts = min(_browser_attempts(args.attempts), 2)", script)
        self.assertIn("asyncio.wait_for(", script)
        self.assertIn("attempt_results", script)
        self.assertIn('result["attempt"] = attempt', script)
        self.assertIn("await _goto_with_retry(page, runtime.browser_url)", script)
        self.assertIn("await _goto_with_retry(page, base_url)", script)
        self.assertIn("async def _mobile_scenarios(", script)
        self.assertIn("MOBILE_SMOKE_SCENARIOS", script)
        self.assertIn("mobile_archive_panel", script)
        self.assertIn("mobile_files_panel", script)
        self.assertIn("_mobile_has_no_horizontal_overflow", script)
        self.assertIn('await page.wait_for_selector("#board", state="attached")', script)
        self.assertIn('await page.wait_for_selector("#mobileAppShell")', script)
        self.assertIn("if profile == PROFILE_FULL:", script)
        self.assertIn("await _mobile_scenarios(", script)
        self.assertIn('await page.wait_for_selector("#cashboxesList [data-cashbox-id]")', script)
        self.assertIn("#clientsMeta", script)
        self.assertIn("#mobileClientsMeta", script)
        self.assertIn("inputValue === normalizedQuery", script)
        self.assertIn("meta.includes('НАЙДЕНО')", script)
        self.assertIn("ПОИСК ПО ВСЕМ КЛИЕНТАМ", script)
        self.assertIn("CASHBOX_JOURNAL_FIRST_RENDER_BUDGET_MS", script)
        self.assertIn("start_port = _first_free_port(start_port)", script)

    def test_temp_runtime_seeds_modal_ladder_data(self) -> None:
        module = load_browser_smoke_module()
        script = browser_smoke_source()

        self.assertIn("employee_id", module.TempRuntime.__dataclass_fields__)
        self.assertIn("salary_reset_employee_id", module.TempRuntime.__dataclass_fields__)
        self.assertIn("state_store", module.TempRuntime.__dataclass_fields__)
        self.assertIn("payroll_card_id", module.TempRuntime.__dataclass_fields__)
        self.assertIn("payroll_month", module.TempRuntime.__dataclass_fields__)
        self.assertIn("salary_override_card_id", module.TempRuntime.__dataclass_fields__)
        self.assertIn("client_card_id", module.TempRuntime.__dataclass_fields__)
        self.assertIn("deadline", script)
        self.assertIn("service.save_employee", script)
        self.assertIn("OperatorActivityService", script)
        self.assertIn("service.set_repair_order_status", script)
        self.assertIn("work_salary_override_enabled", script)
        self.assertIn("repairOrderWorkSalaryAmount", script)
        self.assertIn("employee_salary_reconciliation_print", script)
        self.assertIn("employeeShiftAccrualButton", script)
        self.assertIn("employee_shift_accrual_manual_salary", script)
        self.assertIn("EMPLOYEES_CASHBOXES_ACCESS_PERMISSION", script)
        self.assertIn("SALARY_BALANCE_RESET_PERMISSION", script)
        self.assertIn('"username": admin_session["username"]', script)
        self.assertIn("employee_salary_balance_reset_non_cash", script)
        self.assertIn("#employeeSalaryResetButton", script)
        self.assertIn("/api/reset_employee_salary_balance", script)
        self.assertIn("cash_transactions_after == cash_transactions_before", script)
        self.assertIn("ОБНУЛЕНИЕ БАЛАНСА", script)
        self.assertIn("некассовая корректировка", script)
        self.assertIn("operator_service.set_user_employee", script)
        self.assertIn("material_manual_preserved_ok", script)
        self.assertIn("_exercise_completion_act_editor", script)
        self.assertIn("completion-act-editor.png", script)
        self.assertIn("completion-act-editor-stale-items.png", script)
        self.assertIn("AUTOSTOP_BROWSER_SMOKE_SCREENSHOT_DIR", script)
        self.assertIn("page.expect_download()", script)
        self.assertIn('startswith(b"%PDF")', script)
        self.assertIn("_pdf_file_is_parseable(Path(download_path))", script)
        self.assertIn('gear.press("Enter")', script)
        self.assertIn('data-completion-act-item-action="duplicate"', script)
        self.assertIn('data-completion-act-item-action="up"', script)
        self.assertIn('data-completion-act-item-action="remove"', script)
        self.assertIn("completionActStaleWarning:not([hidden])", script)
        self.assertIn("completionActFreshItems:not([hidden])", script)
        self.assertIn("Smoke fresh CRM source work", script)
        self.assertIn("fresh_items_source_ok", script)
        self.assertIn('repair_order": {"works": changed_works}', script)
        self.assertIn("_exercise_completion_act_main_print_regression", script)
        self.assertIn("_capture_browser_print_html", script)
        self.assertIn("#repairOrderPrintRunButton", script)
        self.assertIn("completion-act-main-button-chromium.pdf", script)
        self.assertIn("logical_page_count != 2", script)
        self.assertIn("SMOKE-UNSAVED-DISCARD", script)
        self.assertIn("delay_preview_response", script)
        self.assertIn("await asyncio.sleep(0.45)", script)
        self.assertIn("or discarded_marker in printable_html", script)
        self.assertIn('or form["document_number"] not in printable_html', script)
        self.assertIn("SMOKE-EDITOR-PRINT-FRESH", script)
        self.assertIn("SMOKE-EDITOR-EXPORT-FRESH", script)
        self.assertIn("delay_editor_preview", script)
        self.assertIn("#completionActPrintButton", script)
        self.assertIn("#completionActExportButton", script)
        self.assertIn("editor_print_race_ok", script)
        self.assertIn("editor_export_race_ok", script)
        self.assertIn("completion-act-editor-immediate-print.pdf", script)
        self.assertIn("completion-act-editor-immediate-export.pdf", script)
        self.assertIn("editor_export_marker in editor_export_text", script)
        self.assertIn("editor_print_marker not in editor_export_text", script)
        self.assertIn("_arm_browser_print_capture", script)
        self.assertIn("SMOKE-PRINT-INFLIGHT-OLD", script)
        self.assertIn("SMOKE-PRINT-INFLIGHT-NEW", script)
        self.assertIn("delay_inflight_print_preview", script)
        self.assertIn("stale_inflight_print_aborted_ok", script)
        self.assertIn("SMOKE-SAVE-SNAPSHOT", script)
        self.assertIn("delay_completion_act_save", script)
        self.assertIn("save_response_race_ok", script)
        self.assertIn("более новые несохранённые изменения", script)
        self.assertIn("_exercise_completion_act_cross_card_race", script)
        self.assertIn("SMOKE-CARD-A-ACT", script)
        self.assertIn("SMOKE-CARD-B-ACT", script)
        self.assertIn("delay_card_a_completion_get", script)
        self.assertIn("card_b_save_card_id == card_b_id", script)
        self.assertIn("card_a_customer not in card_b_print_html", script)
        self.assertIn("completion_act_cross_card_ok", script)
        self.assertIn("_exercise_completion_act_max_items_ui", script)
        self.assertIn("range(1, 301)", script)
        self.assertIn("Smoke UI maximum row 300", script)
        self.assertIn("#completionActLiveWarnings:not([hidden])", script)
        self.assertIn("partial_row_warning_ok", script)
        self.assertIn("_exercise_completion_act_physical_pdf_regression", script)
        self.assertIn('("short", False, 3), ("long", False, 149), ("max-300", True, 300)', script)
        self.assertIn("await pdf_page.pdf(", script)
        self.assertIn("prefer_css_page_size=True", script)
        self.assertIn('["pdfinfo", str(path)]', script)
        self.assertIn('"pdftotext",', script)
        self.assertIn("footer_sequence", script)
        self.assertIn("expected_page_count=logical_page_count", script)
        self.assertIn("completion-act-{label}-chromium.pdf", script)
        self.assertIn("completion-act-{label}-qt.pdf", script)
        self.assertIn('page.set_viewport_size({"width": 900, "height": 800})', script)
        self.assertIn('page.keyboard.press("Escape")', script)
        self.assertIn("operatorAdminCloseButton", script)
        self.assertIn("DESKTOP_SMOKE_SCENARIOS", script)
        self.assertIn("_exercise_operator_admin_employee_binding", script)
        self.assertIn("_exercise_card_modal_roundtrip", script)
        self.assertIn("_exercise_display_dashboard", script)
        self.assertIn("tv-dashboard-1920x1080.png", script)
        self.assertIn("_close_card_modal_if_open", script)
        self.assertIn("service.archive_card", script)
        self.assertIn("employees_repair_order_returns_to_employee", script)
        self.assertIn("clients_repair_order_returns_to_client", script)
        self.assertIn("archive_search_filters_visible_rows", script)
        self.assertIn("cashbox_journal_filters_and_no_audit", script)
        self.assertIn("!filters", script)
        self.assertIn("!reset", script)
        self.assertIn("!activeFilters", script)
        self.assertIn("!document.querySelector('.cashbox-journal-view--stats')", script)
        self.assertNotIn('page.click("[data-cash-journal-toggle-balances]")', script)
        self.assertIn("cashbox_journal_compact_cleanup", script)
        self.assertIn("visibleNoPairTags.length === 0", script)
        self.assertIn("transferRowsWithoutDiagnosticChips", script)
        self.assertIn("cashboxFinanceAuditButton", script)
        self.assertIn("cashboxJournalAuditButton", script)

    def test_completion_act_pdf_fixtures_cover_short_149_and_300_rows(
        self,
    ) -> None:
        module = load_browser_smoke_module()
        base_form = {
            "document_number": "1",
            "document_date": "20.08.2026",
            "basis": "",
            "performer": {},
            "customer": {},
            "items": [],
            "acceptance_text": "",
        }

        short, short_names = module._completion_act_pdf_fixture(
            base_form, label="short", maximal_final_block=False, row_count=3
        )
        long_form, long_names = module._completion_act_pdf_fixture(
            base_form, label="long", maximal_final_block=False, row_count=149
        )
        maximal, maximal_names = module._completion_act_pdf_fixture(
            base_form, label="max-300", maximal_final_block=True, row_count=300
        )

        self.assertEqual(len(short["items"]), 3)
        self.assertEqual(len(short_names), 3)
        self.assertEqual(len(long_form["items"]), 149)
        self.assertEqual(len(set(long_names)), 149)
        self.assertEqual(len(maximal["items"]), 300)
        self.assertEqual(len(maximal_names), 300)
        self.assertEqual(len(maximal["acceptance_text"]), 1000)
        self.assertEqual(len(maximal["basis"]), 500)
        for party_name in ("performer", "customer"):
            party = maximal[party_name]
            self.assertEqual(len(party["legal_name"]), 240)
            self.assertEqual(len(party["address"]), 320)
            self.assertEqual(len(party["bank_name"]), 240)
            self.assertEqual(len(party["signer_position"]), 120)
            self.assertEqual(len(party["signer_name"]), 160)

    def test_completion_act_footer_sequence_accepts_named_footers(self) -> None:
        module = load_browser_smoke_module()

        self.assertEqual(
            module._completion_act_footer_sequence(
                [
                    "Документ\nстраница 1 из 2",
                    "Документ\nСТРАНИЦА 2 ИЗ 2",
                ],
                platform_name="posix",
            ),
            [(1, 2), (2, 2)],
        )

    def test_completion_act_footer_sequence_accepts_windows_numeric_fallback(self) -> None:
        module = load_browser_smoke_module()

        pages = [
            "SMOKE item 1\n- SMOKE-DOC 20 2026 . 1 2",
            "SMOKE item 2\n- SMOKE-DOC 20 2026 . 2 2",
        ]
        self.assertEqual(
            module._completion_act_footer_sequence(pages, platform_name="nt"),
            [(1, 2), (2, 2)],
        )
        self.assertEqual(
            module._completion_act_footer_sequence(pages, platform_name="posix"),
            [],
        )

    def test_completion_act_footer_sequence_rejects_missing_or_ambiguous_footer(self) -> None:
        module = load_browser_smoke_module()

        self.assertEqual(
            module._completion_act_footer_sequence(
                ["страница 1 из 2\nстраница 1 из 2"], platform_name="nt"
            ),
            [],
        )
        self.assertEqual(
            module._completion_act_footer_sequence(["SMOKE item"], platform_name="nt"),
            [],
        )

    def test_summarize_browser_events_reports_console_page_and_network_failures(self) -> None:
        module = load_browser_smoke_module()

        summary = module.summarize_browser_events(
            console_errors=["console failed"],
            page_errors=["page failed"],
            failed_requests=["POST /api/save_card 500"],
            first_render_ms=123.4,
        )

        self.assertFalse(summary["ok"])
        self.assertEqual(summary["first_render_ms"], 123.4)
        self.assertEqual(summary["console_errors"], ["console failed"])
        self.assertEqual(summary["page_errors"], ["page failed"])
        self.assertEqual(summary["failed_requests"], ["POST /api/save_card 500"])
        self.assertEqual(summary["ignored_failed_requests"], [])

    def test_summarize_browser_events_ignores_benign_get_aborts(self) -> None:
        module = load_browser_smoke_module()

        summary = module.summarize_browser_events(
            console_errors=[],
            page_errors=[],
            failed_requests=[
                "GET http://127.0.0.1:42731/api/get_cashbox net::ERR_ABORTED",
                "GET http://127.0.0.1:42731/api/get_board_revision?compact=1&include_archive=0 net::ERR_CONNECTION_TIMED_OUT",
                "POST http://127.0.0.1:42731/api/save_card net::ERR_ABORTED",
            ],
            first_render_ms=1.0,
        )

        self.assertFalse(summary["ok"])
        self.assertEqual(
            summary["ignored_failed_requests"],
            [
                "GET http://127.0.0.1:42731/api/get_cashbox net::ERR_ABORTED",
                "GET http://127.0.0.1:42731/api/get_board_revision?compact=1&include_archive=0 net::ERR_CONNECTION_TIMED_OUT",
            ],
        )
        self.assertEqual(
            summary["failed_requests"],
            ["POST http://127.0.0.1:42731/api/save_card net::ERR_ABORTED"],
        )

    def test_summarize_browser_events_ignores_polling_timeout_noise(self) -> None:
        module = load_browser_smoke_module()

        summary = module.summarize_browser_events(
            console_errors=["Failed to load resource: net::ERR_CONNECTION_TIMED_OUT"],
            page_errors=[],
            failed_requests=[
                "GET http://127.0.0.1:42731/api/get_board_revision?compact=1&include_archive=0 net::ERR_CONNECTION_TIMED_OUT"
            ],
            first_render_ms=1.0,
        )

        self.assertTrue(summary["ok"])
        self.assertEqual(summary["console_errors"], [])
        self.assertEqual(summary["failed_requests"], [])
        self.assertEqual(len(summary["ignored_failed_requests"]), 1)

    def test_failed_request_formatter_accepts_playwright_string_failure(self) -> None:
        module = load_browser_smoke_module()

        class Request:
            method = "GET"
            url = "http://127.0.0.1:42731/api/poll"
            failure = "net::ERR_ABORTED"

        self.assertEqual(
            module.format_failed_request(Request()),
            "GET http://127.0.0.1:42731/api/poll net::ERR_ABORTED",
        )

    def test_read_json_rejects_non_standard_constants(self) -> None:
        module = load_browser_smoke_module()

        with (
            patch.object(
                module,
                "_read_bytes",
                return_value=b'{"ok": true, "duration_ms": NaN}',
            ),
            self.assertRaisesRegex(ValueError, "Unsupported JSON constant: NaN"),
        ):
            module._read_json("http://127.0.0.1/api/test")

    def test_read_json_rejects_deeply_nested_response(self) -> None:
        module = load_browser_smoke_module()
        deep_json = ("[" * 5000 + "0" + "]" * 5000).encode("utf-8")

        with (
            patch.object(module, "_read_bytes", return_value=deep_json),
            self.assertRaisesRegex(ValueError, "API response JSON is too deeply nested"),
        ):
            module._read_json("http://127.0.0.1/api/test")

    def test_read_json_rejects_non_object_response(self) -> None:
        module = load_browser_smoke_module()

        with (
            patch.object(module, "_read_bytes", return_value=b"[]"),
            self.assertRaisesRegex(ValueError, "API response must be a JSON object"),
        ):
            module._read_json("http://127.0.0.1/api/test")

    def test_read_bytes_rejects_oversized_response(self) -> None:
        module = load_browser_smoke_module()
        payload = b"x" * (module.BROWSER_SMOKE_RESPONSE_MAX_BYTES + 2)

        with (
            patch.object(module, "_urlopen_no_redirect", return_value=FakeResponse(payload)),
            self.assertRaisesRegex(ValueError, "Browser smoke response is too large"),
        ):
            module._read_bytes("http://127.0.0.1/api/test", accept="text/html", timeout=1.0)

    def test_read_bytes_rejects_redirect_response(self) -> None:
        module = load_browser_smoke_module()
        redirect = module.urllib.error.HTTPError(
            url="http://127.0.0.1/api/test",
            code=302,
            msg="Found",
            hdrs={"Location": "https://example.test/api/test"},
            fp=None,
        )

        with (
            patch.object(module, "_urlopen_no_redirect", side_effect=redirect),
            self.assertRaises(module.urllib.error.HTTPError),
        ):
            module._read_bytes("http://127.0.0.1/api/test", accept="text/html", timeout=1.0)

    def test_json_dumps_sanitizes_non_finite_numbers(self) -> None:
        module = load_browser_smoke_module()

        encoded = module._json_dumps(
            {"nan": float("nan"), "infinity": float("inf"), "nested": [float("-inf")]}
        )

        self.assertEqual(
            json.loads(encoded),
            {"nan": None, "infinity": None, "nested": [None]},
        )
        self.assertNotIn("NaN", encoded)
        self.assertNotIn("Infinity", encoded)

    def test_browser_timeout_seconds_rejects_invalid_values(self) -> None:
        module = load_browser_smoke_module()

        self.assertEqual(
            module._browser_timeout_seconds(float("inf")),
            module.DEFAULT_BROWSER_SMOKE_TIMEOUT_SECONDS,
        )
        self.assertEqual(
            module._browser_timeout_seconds("bad"),
            module.DEFAULT_BROWSER_SMOKE_TIMEOUT_SECONDS,
        )
        self.assertEqual(module._browser_timeout_seconds(0), 30.0)
        self.assertEqual(module._browser_timeout_seconds(1e308), 3600.0)
        self.assertEqual(module._browser_attempts(1e308), 10)
        self.assertEqual(module._browser_attempts(0), 1)
        self.assertEqual(module._browser_attempts("bad"), 4)
        self.assertEqual(module._browser_start_port(1e308), 65535)
        self.assertEqual(module._browser_start_port(0), 42731)
        self.assertEqual(module._browser_start_port("bad"), 42731)

    def test_json_dumps_handles_self_referential_payload(self) -> None:
        module = load_browser_smoke_module()
        payload: dict[str, object] = {"ok": True}
        payload["self"] = payload

        encoded = module._json_dumps(payload)
        decoded = json.loads(encoded)
        node = decoded
        for _ in range(8):
            node = node["self"]

        self.assertIsInstance(node, str)


if __name__ == "__main__":
    unittest.main()
