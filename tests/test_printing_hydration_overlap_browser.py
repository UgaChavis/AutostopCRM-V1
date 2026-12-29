"""A saved card is loaded before its print workspace can be opened."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

if __package__:
    from tests.source_path_support import prepend_scripts_path
else:
    from source_path_support import prepend_scripts_path

prepend_scripts_path()

from browser_smoke_runtime import start_temp_runtime  # noqa: E402


class PrintingHydrationOverlapBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if sys.platform == "win32":
            previous_policy = asyncio.get_event_loop_policy()
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            cls.addClassCleanup(asyncio.set_event_loop_policy, previous_policy)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise unittest.SkipTest("Playwright is not installed") from error
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        if not Path(cls.playwright.chromium.executable_path).exists():
            raise unittest.SkipTest("Playwright Chromium is not installed")
        cls.browser = cls.playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        cls.addClassCleanup(cls.browser.close)
        cls.runtime = start_temp_runtime(start_port=44931)
        cls.addClassCleanup(cls.runtime.close)

    def operator_context(self):
        context = self.browser.new_context(
            viewport={"width": 1440, "height": 960},
            extra_http_headers=self.runtime.auth_headers,
        )
        self.addCleanup(context.close)
        session = context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "admin", "password": "admin"},
        ).json()["data"]["session"]["token"]
        context.add_init_script(
            "localStorage.setItem('kanban-operator-session', " + json.dumps(session) + ");"
        )
        return context

    def test_full_card_is_loaded_before_opening_print_documents(self) -> None:
        context = self.operator_context()
        page = context.new_page()
        errors: list[str] = []
        responses: list[tuple[str, int]] = []
        card_routes = []
        print_routes = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "response",
            lambda response: (
                responses.append((response.url.split("?", 1)[0], response.status))
                if response.url.split("?", 1)[0].endswith(
                    ("/api/get_card", "/api/get_repair_order_print_workspace")
                )
                else None
            ),
        )

        def hold_route(route, routes, name: str) -> None:
            routes.append(route)
            page.evaluate(
                "name => { window.__printHydrationHeldRoutes ||= {}; "
                "window.__printHydrationHeldRoutes[name] = true; }",
                name,
            )

        page.route("**/api/get_card?*", lambda route: hold_route(route, card_routes, "card"))
        page.route(
            "**/api/get_repair_order_print_workspace",
            lambda route: hold_route(route, print_routes, "print"),
        )
        page.goto(self.runtime.browser_url)
        page.wait_for_function(
            "() => state.snapshot && state.operatorSessionToken && window.__AUTOSTOP_UI_BOUND__ === true"
        )
        page.locator(
            f'.card[data-card-id="{self.runtime.client_card_id}"]:not([data-virtual-card="true"])'
        ).click()
        page.wait_for_function("() => window.__printHydrationHeldRoutes?.card === true")
        self.assertEqual(len(card_routes), 1)
        self.assertTrue(page.locator('#cardModal.is-open[data-card-loading="true"]').is_visible())
        self.assertFalse(page.locator("#repairOrderButton").is_visible())
        self.assertFalse(page.locator("#cardVehicle").is_visible())
        card_routes.pop().continue_()
        page.locator("#cardModal.is-open").wait_for()
        page.wait_for_function("() => state.activeCardIsFull === true")
        page.locator("#repairOrderButton").click()
        page.locator("#repairOrderModal.is-open").wait_for()
        page.locator("#repairOrderPrintButton").click()
        page.locator("#repairOrderPrintModal.is-open").wait_for()
        page.wait_for_function(
            "() => document.querySelector('#repairOrderPrintModal').dataset.printLoadState === 'loading' "
            "&& window.__printHydrationHeldRoutes?.print === true"
        )
        self.assertEqual(len(print_routes), 1)
        print_has_focus = "modal => modal.contains(document.activeElement)"
        self.assertTrue(page.locator("#repairOrderPrintModal").evaluate(print_has_focus))

        self.assertEqual(page.evaluate("state.editingId"), self.runtime.client_card_id)
        self.assertTrue(page.locator("#repairOrderPrintModal.is-open").is_visible())
        self.assertTrue(page.locator("#repairOrderPrintModal").evaluate(print_has_focus))
        self.assertEqual(
            page.locator("#repairOrderPrintModal").get_attribute("data-print-load-state"),
            "loading",
        )
        print_routes.pop().continue_()
        page.locator(
            '#repairOrderPrintDocuments [data-print-document="inspection_sheet"]'
        ).wait_for(timeout=10000)
        page.wait_for_function(
            "() => document.querySelector('#repairOrderPrintModal').dataset.printLoadState === 'ready'",
            timeout=10000,
        )
        self.assertTrue(page.locator("#repairOrderPrintModal.is-open").is_visible())
        self.assertTrue(page.locator("#repairOrderPrintModal").evaluate(print_has_focus))
        self.assertTrue(
            any(url.endswith("/api/get_card") and status == 200 for url, status in responses)
        )
        self.assertIn(
            (self.runtime.base_url + "/api/get_repair_order_print_workspace", 200), responses
        )
        self.assertEqual(errors, [])

    def test_inspection_sheet_failures_keep_the_action_available_for_retry(self) -> None:
        from playwright.sync_api import expect

        page = self.operator_context().new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        remaining_failures = {
            "get_inspection_sheet_form": "Синтетический сбой загрузки ведомости",
            "save_inspection_sheet_form": "Синтетический сбой сохранения ведомости",
        }

        def fail_once(route) -> None:
            endpoint = route.request.url.rsplit("/", 1)[-1]
            if message := remaining_failures.pop(endpoint, None):
                route.fulfill(
                    status=503,
                    json={"ok": False, "error": {"code": "synthetic_failure", "message": message}},
                )
            else:
                route.continue_()

        for endpoint in remaining_failures:
            page.route(f"**/api/{endpoint}", fail_once)
        page.goto(self.runtime.browser_url)
        page.wait_for_function(
            "() => state.snapshot && state.operatorSessionToken && window.__AUTOSTOP_UI_BOUND__ === true"
        )
        page.locator(f'.card[data-card-id="{self.runtime.client_card_id}"]').click()
        page.locator("#repairOrderButton").click()
        page.locator("#repairOrderPrintButton").click()
        page.locator('#repairOrderPrintDocuments [data-print-document="inspection_sheet"]').click()
        action = page.locator("#repairOrderPrintDocumentsAction")
        action.click()
        footer = page.locator("#repairOrderPrintFooterMeta")
        expect(footer).to_have_text("Синтетический сбой загрузки ведомости", timeout=3000)
        expect(footer).to_be_visible()
        self.assertEqual(errors, [])

        action.click()
        form = page.locator("#inspectionSheetFormModal.is-open")
        expect(form).to_be_visible()
        findings = form.locator("#inspectionSheetFindings")
        findings.fill("Проверка повторного сохранения")
        apply_button = form.locator("#inspectionSheetFormApplyButton")
        apply_button.click()
        expect(form.locator("#inspectionSheetFormFooterMeta")).to_have_text(
            "Синтетический сбой сохранения ведомости"
        )
        expect(findings).to_have_value("Проверка повторного сохранения")
        apply_button.click()
        expect(form).to_have_count(0)
        action.click()
        expect(findings).to_have_value("Проверка повторного сохранения")
        self.assertEqual(remaining_failures, {})
        self.assertEqual(errors, [])

    def test_acknowledged_inspection_save_survives_preview_failure(self) -> None:
        from playwright.sync_api import expect

        page = self.operator_context().new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        fail_next_preview = False
        preview_failed = False
        saves = 0

        def save(route) -> None:
            nonlocal saves, fail_next_preview
            saves += 1
            response = route.fetch()
            fail_next_preview = response.ok
            route.fulfill(response=response)

        def preview(route) -> None:
            nonlocal fail_next_preview, preview_failed
            if fail_next_preview:
                fail_next_preview = False
                preview_failed = True
                route.fulfill(
                    status=503,
                    json={"ok": False, "error": {"code": "synthetic_failure"}},
                )
            else:
                route.continue_()

        page.route("**/api/save_inspection_sheet_form", save)
        page.route("**/api/preview_repair_order_print_documents", preview)
        page.goto(self.runtime.browser_url)
        page.wait_for_function(
            "() => state.snapshot && state.operatorSessionToken && window.__AUTOSTOP_UI_BOUND__ === true"
        )
        page.locator(f'.card[data-card-id="{self.runtime.client_card_id}"]').click()
        page.locator("#repairOrderButton").click()
        page.locator("#repairOrderPrintButton").click()
        page.locator('#repairOrderPrintDocuments [data-print-document="inspection_sheet"]').click()
        action = page.locator("#repairOrderPrintDocumentsAction")
        action.click()
        form = page.locator("#inspectionSheetFormModal.is-open")
        findings = form.locator("#inspectionSheetFindings")
        findings.fill("Ведомость сохранена до сбоя чтения")
        form.locator("#inspectionSheetFormApplyButton").click()
        expect(form.locator("#inspectionSheetFormFooterMeta")).to_have_text(
            "Ведомость сохранена. Предпросмотр не обновился.", timeout=3000
        )
        self.assertTrue(preview_failed)
        expect(findings).to_have_value("Ведомость сохранена до сбоя чтения")
        preview_body = page.frame_locator("#repairOrderPrintPreviewFrame").locator("body")
        expect(preview_body).to_have_text("Выберите документ для предпросмотра.")

        form.locator("#inspectionSheetFormCloseX").click()
        action.click()
        expect(findings).to_have_value("Ведомость сохранена до сбоя чтения")
        expect(preview_body).to_contain_text("Ведомость сохранена до сбоя чтения")
        self.assertEqual(saves, 1)
        self.assertEqual(errors, [])

    def test_inspection_save_keeps_later_local_edits_in_the_open_form(self) -> None:
        from playwright.sync_api import expect

        page = self.operator_context().new_page()
        errors: list[str] = []
        held = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def hold_first_save(route) -> None:
            if held:
                route.continue_()
                return
            held.append((route, route.fetch()))
            page.evaluate("window.__inspectionSaveHeld = true")

        page.route("**/api/save_inspection_sheet_form", hold_first_save)
        page.goto(self.runtime.browser_url)
        page.wait_for_function(
            "() => state.snapshot && state.operatorSessionToken && window.__AUTOSTOP_UI_BOUND__ === true"
        )
        page.locator(f'.card[data-card-id="{self.runtime.client_card_id}"]').click()
        page.locator("#repairOrderButton").click()
        page.locator("#repairOrderPrintButton").click()
        page.locator('#repairOrderPrintDocuments [data-print-document="inspection_sheet"]').click()
        action = page.locator("#repairOrderPrintDocumentsAction")
        action.click()
        form = page.locator("#inspectionSheetFormModal.is-open")
        findings = form.locator("#inspectionSheetFindings")
        findings.fill("Первая версия ведомости")
        form.locator("#inspectionSheetFormApplyButton").click()
        page.wait_for_function("() => window.__inspectionSaveHeld === true")
        findings.fill("Текст, введённый после нажатия")
        route, response = held[0]
        self.assertTrue(response.ok)
        route.fulfill(response=response)

        expect(form.locator("#inspectionSheetFormFooterMeta")).to_have_text(
            "Предыдущая версия ведомости сохранена. Новые изменения ещё не сохранены.",
            timeout=3000,
        )
        expect(findings).to_have_value("Текст, введённый после нажатия")
        form.locator("#inspectionSheetFormApplyButton").click()
        expect(form).to_have_count(0)
        action.click()
        expect(findings).to_have_value("Текст, введённый после нажатия")
        query = {"card_id": self.runtime.client_card_id}
        newer = self.runtime.service.save_inspection_sheet_form(
            {**query, "form_data": {"findings": "Другая вкладка"}}
        )
        findings.fill("Локальные правки")
        with page.expect_response("**/api/save_inspection_sheet_form") as attempted:
            form.locator("#inspectionSheetFormApplyButton").click()
        self.assertEqual(attempted.value.status, 409)
        expect(form.locator("#inspectionSheetFormFooterMeta")).to_contain_text("уже изменилась")
        expect(findings).to_have_value("Локальные правки")
        saved = self.runtime.service.get_inspection_sheet_form(query)
        self.assertEqual(saved["form"], newer["form"])
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
