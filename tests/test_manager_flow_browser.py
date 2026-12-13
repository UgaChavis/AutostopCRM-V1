"""Motion represents real telemetry or an explicit inspection/demo, never writes."""

import json
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerFlowTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_confirmed_live_motion_inspection_and_demo(self):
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
        status = {"state": "ready"}
        page.route(
            "**/api/manager_structure/qwen",
            lambda route: route.fulfill(json={"ok": True, "data": status}),
        )
        page.reload()
        page.locator("#mapFit:enabled").click()
        page.locator("#Q2Info", has_text="Свободна").wait_for()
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
        # Polling the same job must not restart the transfer or desynchronise
        # the longer A2–Q1 segment and the short Q1–Q2 segment.
        page.evaluate("""() => {
          window.arrivals=[];
          window.transfers=[];
          const wave=document.querySelector('.hub-wave');
          const light=wave.animate.bind(wave);
          wave.animate=(frames,timing)=>{
            transfers.push(frames[0].transform.includes('translate')?'incoming':'outgoing');
            return light(frames,timing);
          };
          for(const echo of document.querySelectorAll('#qBranch .signal-echo')){
            const animate=echo.animate.bind(echo);
            echo.animate=(...args)=>{
              arrivals.push(echo.closest('.node').dataset.id);
              return animate(...args);
            };
          }
        }""")
        status.update(state="running", current={"id": "sample", "seconds": 2})
        page.wait_for_function(
            "()=>document.querySelectorAll('#flowLayer canvas:not([hidden])').length===2",
            timeout=7000,
        )
        page.wait_for_function("""()=>document.querySelector('.outer-dots')
          .getAnimations()[0].playbackRate===1.5""")
        page.wait_for_function("()=>arrivals.length>=4", timeout=10000)
        self.assertEqual(page.evaluate("arrivals.slice(0,4)"), ["Q1", "Q2", "Q1", "Q2"])
        self.assertEqual(page.evaluate("transfers"), ["outgoing"])
        self.assertEqual(hub.evaluate(durations), [4000, 9000, 16000, 24000])
        page.locator("#viewSettings").click()
        links = page.locator("#viewLinks")
        links.uncheck()
        self.assertTrue(page.locator("#qBranch .q-flow").first.is_hidden())
        self.assertTrue(page.locator("#qBranch .q-port").first.is_hidden())
        self.assertTrue(page.locator("#Q2Info").is_visible())
        self.assertEqual(pulses.count(), 0)
        links.check()
        page.locator("#viewSettings").click()
        pulses.first.wait_for()
        status.update(
            state="ready",
            current=None,
            history=[{"id": "sample", "time": 100, "seconds": 4, "status": "completed"}],
        )
        page.wait_for_function("()=>transfers.includes('incoming')", timeout=7000)
        self.assertEqual(page.evaluate("transfers"), ["outgoing", "incoming"])
        pulses.first.wait_for(state="hidden", timeout=7000)
        self.assertEqual(hub.evaluate(durations), [4000, 16000, 24000])
        status.update(state="busy")
        page.locator("#Q2Info", has_text="Модель занята").wait_for()
        self.assertEqual(page.locator(".worker-state").text_content(), "Ожидание")
        self.assertEqual(pulses.count(), 0)
        self.assertEqual(page.evaluate("transfers"), ["outgoing", "incoming"])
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
