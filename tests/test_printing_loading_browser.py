"""Printing shell races against the real lazy module on a disposable CRM."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__:
    from tests.source_path_support import prepend_scripts_path
else:
    from source_path_support import prepend_scripts_path

prepend_scripts_path()

from browser_smoke_runtime import start_temp_runtime

from minimal_kanban.web_app_assets.assembler import BOARD_WEB_APP_MODULE_MANIFEST


class PrintingLoadingBrowserTests(unittest.TestCase):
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
        cls.runtime = start_temp_runtime(start_port=42981)
        cls.addClassCleanup(cls.runtime.close)

    def setUp(self) -> None:
        self.context = self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            extra_http_headers=self.runtime.auth_headers,
        )
        self.addCleanup(self.context.close)
        session = self.context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "admin", "password": "admin"},
        ).json()["data"]["session"]["token"]
        self.context.add_init_script(
            "localStorage.setItem('kanban-operator-session', " + json.dumps(session) + ");"
        )
        self.page = self.context.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(self.runtime.browser_url)
        self.page.wait_for_function("window.__AUTOSTOP_UI_BOUND__ === true")
        self.page.wait_for_function("state.snapshot && state.operatorSessionToken")
        self.page.evaluate(
            "id => openCardWorkspace(id, {openRepairOrder:true})", self.runtime.card_id
        )
        self.page.locator("#repairOrderPrintButton").wait_for(state="visible")

    def wait_load_state(self, value: str) -> None:
        self.page.wait_for_function(
            "value => document.querySelector('#repairOrderPrintModal').dataset.printLoadState === value",
            arg=value,
        )

    def test_new_price_defaults_visible_quantity_and_preserves_explicit_values(self):
        for section in ("works", "materials"):
            self.page.evaluate("section => addRepairOrderRow(section)", section)
            row = self.page.locator(f'tr[data-repair-order-row="{section}"]').last
            quantity = row.locator('[data-repair-order-cell="quantity"]')
            price = row.locator('[data-repair-order-cell="price"]')
            price.fill("150")
            self.assertEqual(quantity.input_value(), "1")
            self.assertEqual(row.evaluate("row => readRepairOrderRowElement(row).quantity"), "1")
            quantity.fill("2")
            price.fill("125")
            self.assertEqual(quantity.input_value(), "2")
            self.assertEqual(row.evaluate("row => readRepairOrderRowElement(row).total"), "250")

            quantity.fill("")
            self.assertEqual(quantity.input_value(), "")
            self.assertEqual(row.evaluate("row => readRepairOrderRowElement(row).total"), "250")

    def test_mobile_price_defaults_only_on_new_rows_without_total(self):
        values = self.page.evaluate(
            """() => [{}, {id: 'saved'}, {total: '300'}, {quantity: '0'}].map(data => {
                const root = document.createElement('div');
                root.innerHTML = mobileRepairOrderLineHtml('materials', data, 0);
                const target = root.querySelector('[data-mobile-repair-row-field="price"]');
                target.value = '150';
                handleMobileRepairOrderDetailInput({target});
                return root.querySelector('[data-mobile-repair-row-field="quantity"]').value;
            })"""
        )
        self.assertEqual(values, ["1", "", "", "0"])

    def test_zoom_reuses_orientation_until_another_page_is_rendered(self):
        def mixed_pages(route):
            response = route.fetch()
            data = response.json()
            for doc in data["data"]["documents"]:
                doc["pages"] = [
                    {"html": '<section class="document-page">1</section>'},
                    {
                        "html": '<section class="document-page regulated-page--landscape">2</section>'
                    },
                ]
                doc["page_count"] = 2
            route.fulfill(response=response, json=data)

        self.page.route("**/api/preview_repair_order_print_documents", mixed_pages)
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("ready")
        frame = self.page.locator("#repairOrderPrintPreviewFrame")
        self.assertEqual(frame.evaluate("el => el.style.width"), "920px")
        self.page.locator("#repairOrderPrintNextPageButton").click()
        self.assertEqual(frame.evaluate("el => el.style.width"), "1180px")
        parses = self.page.evaluate("""() => {
            const parse = DOMParser.prototype.parseFromString;
            let count = 0;
            DOMParser.prototype.parseFromString = function(...args) {
                count++;
                return parse.apply(this, args);
            };
            try {
                for (const action of ['FitWidth', 'ZoomIn', 'ZoomOut', 'ActualSize'])
                    document.getElementById('repairOrderPrint' + action + 'Button').click();
                window.dispatchEvent(new Event('resize'));
                return count;
            } finally { DOMParser.prototype.parseFromString = parse; }
        }""")
        self.assertEqual(parses, 0)
        self.assertEqual(frame.evaluate("el => el.style.transform"), "scale(1)")
        self.page.locator("#repairOrderPrintPrevPageButton").click()
        self.assertEqual(frame.evaluate("el => el.style.width"), "920px")
        self.assertFalse(self.errors)

    def test_blocked_preview_explains_disabled_print_and_pdf(self):
        def missing_quantity(route):
            response = route.fetch()
            data = response.json()
            data["data"]["documents"][0]["money_validation"] = {
                "valid": False,
                "errors": [{"message": "Материалы, строка 2 — укажите количество."}],
            }
            route.fulfill(response=response, json=data)

        self.page.route("**/api/preview_repair_order_print_documents", missing_quantity)
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("ready")
        notice = self.page.locator("#repairOrderPrintWarnings")
        self.assertTrue(notice.is_visible())
        self.assertIn("Материалы, строка 2", notice.inner_text())
        for button_id in ("repairOrderPrintRunButton", "repairOrderPrintExportButton"):
            button = self.page.locator(f"#{button_id}")
            self.assertTrue(button.is_disabled())
            self.assertIn("Материалы, строка 2", button.get_attribute("title") or "")
            self.assertEqual(button.get_attribute("aria-describedby"), "repairOrderPrintWarnings")
        self.page.locator("#repairOrderPrintCloseX").click()
        self.page.unroute("**/api/preview_repair_order_print_documents", missing_quantity)
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("ready")
        self.assertNotIn("Материалы, строка 2", notice.inner_text())
        for button_id in ("repairOrderPrintRunButton", "repairOrderPrintExportButton"):
            button = self.page.locator(f"#{button_id}")
            self.assertTrue(button.is_enabled())
            self.assertNotIn("Материалы, строка 2", button.get_attribute("title") or "")
        self.assertFalse(self.errors)

    def test_cold_close_retry_hot_load_and_preview_readiness(self) -> None:
        scripts, workspaces, previews = [], [], []
        self.page.route(
            "**" + BOARD_WEB_APP_MODULE_MANIFEST["printing"], lambda route: scripts.append(route)
        )
        self.page.route(
            "**/api/get_repair_order_print_workspace", lambda route: workspaces.append(route)
        )
        self.page.route(
            "**/api/preview_repair_order_print_documents", lambda route: previews.append(route)
        )
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("loading")
        self.assertTrue(self.page.locator("#repairOrderPrintRunButton").is_disabled())
        self.assertEqual(
            self.page.locator("#repairOrderPrintPreviewFrame").get_attribute("srcdoc"), ""
        )
        self.page.wait_for_function("document.querySelector('script[src*=\"board.\"]') !== null")
        self.page.locator("#repairOrderPrintCloseX").click()
        self.assertFalse(self.page.locator("#repairOrderPrintModal").is_visible())
        self.page.locator("#repairOrderPrintButton").click()
        self.page.wait_for_timeout(50)
        self.assertEqual(len(workspaces), 2)
        self.assertEqual(len(scripts), 1)
        scripts.pop().continue_()
        workspaces.pop(0).continue_()
        workspaces.pop(0).fulfill(
            status=503, json={"ok": False, "error": "Synthetic workspace failure"}
        )
        self.wait_load_state("error")
        self.assertTrue(self.page.locator("#repairOrderPrintRunButton").is_disabled())
        self.page.locator("#repairOrderPrintRetryButton").click()
        self.wait_load_state("loading")
        self.page.wait_for_timeout(50)
        workspaces.pop().continue_()
        self.wait_load_state("documents-ready")
        self.assertGreater(
            self.page.locator("#repairOrderPrintDocuments [data-print-document]").count(), 0
        )
        self.page.wait_for_timeout(50)
        previews.pop().continue_()
        self.wait_load_state("ready")
        self.page.locator("#repairOrderPrintCloseX").click()
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("loading")
        self.assertTrue(self.page.locator("#repairOrderPrintRunButton").is_disabled())
        self.assertTrue(self.page.locator("#repairOrderPrintExportButton").is_disabled())
        self.assertEqual(
            self.page.locator("#repairOrderPrintDocuments [data-print-document]").count(), 0
        )
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(50)
        workspaces.pop().continue_()
        self.page.wait_for_timeout(100)
        self.assertFalse(self.page.locator("#repairOrderPrintModal").is_visible())
        self.assertEqual(previews, [])
        self.assertEqual(self.errors, [])

    def test_unsaved_card_is_created_once_and_printed_in_same_shell(self) -> None:
        from playwright.sync_api import expect

        self.page.evaluate("closeCardModal(); openCardModal(null);")
        title = "Synthetic unsaved print shell"
        self.page.locator("#cardTitle").fill(title)
        self.page.evaluate("openRepairOrderModal()")
        requests = []

        def observe(request):
            if request.method == "POST" and request.url.endswith("/api/create_card"):
                requests.append(request.post_data_json)

        self.page.on("request", observe)
        self.page.locator("#repairOrderPrintButton").click()
        self.wait_load_state("ready")
        self.assertEqual(len(requests), 2)
        create, receipt = requests
        self.assertTrue(create.get("idempotency_key"))
        self.assertNotIn("receipt_only", create)
        self.assertEqual(receipt, create | {"receipt_only": True})
        card_id = self.page.evaluate("state.editingId")
        self.assertTrue(card_id)
        cards = self.runtime.service.get_cards()["cards"]
        self.assertEqual([c["id"] for c in cards if c["title"] == title], [card_id])
        self.assertGreater(
            self.page.locator("#repairOrderPrintDocuments [data-print-document]").count(), 0
        )
        self.page.locator('[data-print-document="vehicle_acceptance_act"]').click()
        section = (
            self.page.frame_locator("#repairOrderPrintPreviewFrame")
            .locator("section.doc-section")
            .filter(has_text="Какой ремонт необходимо выполнить?")
        )
        expect(section.locator(".doc-note")).to_have_text(title)
        self.assertEqual(self.errors, [])

    def test_acceptance_act_prints_saved_card_short_essence(self) -> None:
        from playwright.sync_api import expect

        for title in (
            "Ремонт АКПП <контроль> & проверка",
            ("Контроль после ремонта АКПП: " + "А" * 120)[:120],
        ):
            with self.subTest(title=title):
                if self.page.locator("#repairOrderPrintCloseX").is_visible():
                    self.page.locator("#repairOrderPrintCloseX").click()
                self.page.evaluate("closeRepairOrderModal()")
                self.page.locator("#cardTitle").fill(title)
                with self.page.expect_response("**/api/update_card") as saved:
                    self.page.locator("#saveCardButton").click()
                self.assertTrue(saved.value.json()["ok"])
                self.page.locator("#cardModal").wait_for(state="hidden")
                self.page.evaluate(
                    "id => openCardWorkspace(id, {openRepairOrder:true})", self.runtime.card_id
                )
                reason = self.page.locator("#repairOrderReason").input_value()
                self.page.locator("#repairOrderPrintButton").click()
                self.wait_load_state("ready")
                self.page.locator('[data-print-document="vehicle_acceptance_act"]').click()
                section = (
                    self.page.frame_locator("#repairOrderPrintPreviewFrame")
                    .locator("section.doc-section")
                    .filter(has_text="Какой ремонт необходимо выполнить?")
                )
                expect(section.locator(".doc-note")).to_have_text(title)
                self.assertTrue(
                    section.locator(".doc-note").evaluate("el => el.scrollWidth <= el.clientWidth"),
                    "Short essence overflows its print field",
                )
                self.assertEqual(self.page.locator("#repairOrderReason").input_value(), reason)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
