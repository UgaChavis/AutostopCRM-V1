"""Read-only monitoring and document navigation on a disposable CRM."""

import json
import os
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerReaderTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_monitor_navigation_reader_search_and_reading_position(self):
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text("utf-8")
        )
        result = self.context.request.post(
            self.runtime.base_url + "/api/manager_structure/apply",
            headers={"X-Operator-Session": self.admin},
            data={
                "operation": "replace",
                "diagram": graph,
                "expected_version": self.read()["version"],
                "idempotency_key": "reader-sample",
            },
        )
        self.assertEqual(result.status, 200)
        page = self.page
        page.route(
            "**/api/manager_structure/qwen",
            lambda route: route.fulfill(json={"ok": True, "data": {"state": "unknown"}}),
        )
        page.route(
            "**/api/automation_center/status",
            lambda route: route.fulfill(json={"ok": True, "data": {"overall_state": "error"}}),
        )
        page.reload()
        page.wait_for_function(
            "!document.getElementById('mapFit').disabled || !document.getElementById('canvasLoadError').hidden"
        )
        self.assertTrue(
            page.locator("#mapFit").is_enabled(),
            (self.errors, page.locator("#canvasLoadError").text_content()),
        )
        page.locator("#mapMonitor summary").click()
        page.locator('#monitorTotals [data-group="red"]:enabled').click()
        page.locator('.node[data-id="G1"].monitor-match').wait_for()
        self.assertEqual(page.locator("#monitorCount").inner_text(), "2")
        self.assertEqual(page.locator("#monitorManual button").count(), 2)
        page.locator('#monitorTotals [data-group="unknown"]').click()
        self.assertEqual(page.locator(".node.monitor-match").count(), 2)
        output = os.environ.get("AUTOSTOP_BROWSER_SMOKE_SCREENSHOT_DIR")
        if output:
            page.screenshot(path=str(Path(output) / "monitor.png"))
        page.locator('#monitorTotals [data-group="manual"]').click()
        self.assertEqual(page.locator(".node.monitor-match").count(), 2)
        page.locator("#monitorManual button").filter(has_text="E10").click()
        page.locator('.node[data-id="E10"].inspected').wait_for()
        page.locator('.node[data-id="E10"]').click()
        page.locator("#readerLinks button").filter(has_text="E1").first.wait_for()
        page.locator("#readerExpand").click()
        self.assertEqual(page.locator("#toolDialog").bounding_box()["width"], 1440)
        page.locator("#readerExpand").click()
        page.locator("#readerSearch").fill("input_schema_ref")
        self.assertIn("1 /", page.locator("#readerCount").inner_text())
        self.assertTrue(page.locator(".tool-card details").first.evaluate("e => e.open"))
        self.assertTrue(page.evaluate("CSS.highlights.has('reader-hit')"))
        page.locator("#readerSearch").clear()
        self.assertFalse(page.evaluate("CSS.highlights.has('reader-hit')"))
        page.locator("#readerOutline").select_option(index=1)
        scroll = page.locator("#toolDialogScroll")
        self.assertLess(scroll.evaluate("e => e.scrollTop"), 40)
        if output:
            page.screenshot(path=str(Path(output) / "reader.png"))
        scroll.evaluate("e => e.scrollTop=230")
        page.keyboard.press("Escape")
        page.locator('.node[data-id="E10"]').click()
        page.locator("#readerBar").wait_for()
        self.assertEqual(scroll.evaluate("e => e.scrollTop"), 230)
        page.locator("#readerLinks").get_by_role("button", name="E1 ·", exact=False).click()
        page.locator('.node[data-id="E1"].inspected').wait_for()
        self.assertEqual(result.json()["data"]["version"], self.read()["version"])
        self.assertEqual(self.errors, [])

    def test_ultrawide_sheets_resize_and_follow_selection_without_writes(self):
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text("utf-8")
        )
        result = self.context.request.post(
            self.runtime.base_url + "/api/manager_structure/apply",
            headers={"X-Operator-Session": self.admin},
            data={
                "operation": "replace",
                "diagram": graph,
                "expected_version": self.read()["version"],
                "idempotency_key": "reader-ultrawide",
            },
        )
        self.assertEqual(result.status, 200)
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        page.reload()
        page.locator("#mapFit:enabled").wait_for()
        sheet = page.locator("#mapInspector")
        self.assertTrue(sheet.is_hidden())
        page.locator("#viewHub").click()
        grip = sheet.get_by_role("separator")
        grip.press("End")
        self.assertEqual(sheet.bounding_box()["width"], 520)
        grip.press("Home")
        self.assertEqual(sheet.bounding_box()["width"], 420)
        self.assertIn("Двусторонние", sheet.text_content())
        sheet.get_by_text("Открыть инструкцию").click()
        panel = page.locator("#toolDialog")
        page.locator("#readerBar").wait_for()
        panel.get_by_role("separator", name="Ширина инструкции").press("End")
        self.assertEqual(panel.bounding_box()["width"], 900)
        self.assertTrue(sheet.is_hidden())
        page.keyboard.press("Escape")
        sheet.get_by_text("Изменить свойства").click()
        page.wait_for_function("()=>document.getElementById('jump').value==='element:A2'")
        self.assertEqual(self.read()["version"], result.json()["data"]["version"])
        self.assertEqual(self.errors, [])
