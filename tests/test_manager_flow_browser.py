"""Motion represents real telemetry or an explicit inspection/demo, never writes."""

import json
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerFlowTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_connection_inspection_and_demo(self):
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
                "idempotency_key": "flow-sample",
            },
        )
        self.assertEqual(result.status, 200)
        before = self.read()
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        page.reload()
        page.locator("#mapFit:enabled").click()
        hub = page.locator(".hub-orbit")
        durations = """g=>g.getAnimations({subtree:true}).filter(
          a=>a.effect.getTiming().iterations===Infinity
        ).map(a=>a.effect.getTiming().duration).sort((a,b)=>a-b)"""
        self.assertEqual(hub.evaluate(durations), [4000, 16000, 24000])
        pulses = page.locator("#flowLayer canvas:not([hidden])")
        self.assertEqual(pulses.count(), 0)
        page.locator(".edge[data-id=L29]").focus()
        self.assertIn("A2 ↔ H1", page.locator("#relationTooltip").inner_text())
        self.assertEqual(page.locator(".node.flow-neighbor").count(), 2)
        page.locator("#viewSettings").click()
        links = page.locator("#viewLinks")
        links.uncheck()
        self.assertTrue(page.locator(".edge[data-id=L29] .wire").is_hidden())
        self.assertEqual(pulses.count(), 0)
        links.check()
        page.locator("#viewSettings").click()
        settings = page.locator("#viewSettings")
        mode = page.locator("#flowMode")
        settings.click()
        mode.select_option("inspect")
        settings.click()
        query = page.locator("#mapQuery")
        query.fill("L29")
        query.press("Enter")
        pulses.nth(1).wait_for()
        page.emulate_media(reduced_motion="reduce")
        pulses.first.wait_for(state="hidden")
        self.assertEqual(hub.evaluate(durations), [])
        page.emulate_media(reduced_motion="no-preference")
        pulses.first.wait_for()
        page.keyboard.press("Escape")
        pulses.first.wait_for(state="hidden")
        settings.click()
        mode.select_option("demo")
        page.locator("#flowDemo").wait_for()
        pulses.nth(3).wait_for()
        page.locator("#flowDemo").click()
        pulses.first.wait_for(state="hidden")
        self.assertEqual(mode.input_value(), "live")
        settings.click()
        mode.select_option("static")
        self.assertEqual(hub.evaluate(durations), [])
        page.wait_for_function("""()=>Object.keys(localStorage).some(k=>
          k.startsWith("map.view.2.pc.")&&JSON.parse(localStorage[k]).flowMode==="static")""")
        page.reload()
        page.wait_for_function("()=>document.querySelector('#flowMode').value==='static'")
        page.locator(".hub-orbit").wait_for()
        self.assertEqual(hub.evaluate(durations), [])
        self.assertEqual(
            page.locator("#diagram").evaluate("svg=>svg.getAnimations({subtree:true}).length"), 0
        )
        page.set_viewport_size({"width": 820, "height": 1180})
        settings.click()
        self.assertTrue(mode.is_hidden())
        self.assertEqual(before, self.read())
        self.assertEqual(self.errors, [])
