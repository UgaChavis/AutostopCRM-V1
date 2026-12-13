"""The activity feed observes existing browser polls without saving to the map."""

import json
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerActivityTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_activity_history_changes_clear_and_session_switch(self):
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
                "idempotency_key": "activity-sample",
            },
        )
        self.assertEqual(result.status, 200)
        before = self.read()
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        # Exercise the actual browser poll handlers without waiting 15s per transition.
        page.add_init_script("""{
          const repeat = window.setInterval;
          window.polls = {};
          window.setInterval = (callback, delay, ...args) => {
            if (['refreshQwen','refreshAutomation','pollDiagram'].includes(callback.name)) {
              polls[callback.name] = callback;
              return 0;
            }
            return repeat(callback, delay, ...args);
          };
        }""")
        now = int(time.time())
        history = [{"id": "ab12345678", "time": now - 30, "seconds": 2, "status": "completed"}]
        qwen = {"state": "ready", "at": now, "history": history, "completed": 1, "errors": 0}
        job = {
            "id": "private-job",
            "name": "private-label",
            "last_run_at": datetime.fromtimestamp(now - 100, UTC).isoformat(),
            "actual_state": "on",
        }
        automation = {
            "can_manage": True,
            "controller": {"overall_state": "on", "enabled_jobs": 1, "error_count": 0},
            "jobs": [job],
            "system_timers": [{"id": "timer", "enabled": True, "active": True}],
        }
        page.route(
            "**/api/manager_structure/qwen",
            lambda route: route.fulfill(json={"ok": True, "data": qwen}),
        )
        page.route(
            "**/api/automation_center/status",
            lambda route: route.fulfill(json={"ok": True, "data": automation}),
        )
        page.reload()
        page.locator("#Q2Info", has_text="Свободна").wait_for()
        toggle = page.locator("#activityToggle")
        drawer = page.locator("#activityDrawer")
        rows = drawer.locator("#activityList button[data-source]")
        self.assertTrue(page.locator("#activityCount").is_hidden())
        self.assertEqual(page.locator("#flowLayer canvas:not([hidden])").count(), 0)
        page.locator("#mapMonitor summary").click()
        self.assertTrue(page.locator("#sourceStrip").is_visible())
        self.assertEqual(page.locator("#panoramaBar #sourceStrip,.agent-totals").count(), 0)
        self.assertEqual(page.locator("#monitorCount").text_content(), "")
        qwen.update(state="busy", current=None)
        page.evaluate("polls.refreshQwen()")
        self.assertTrue(page.locator(".node[data-id=Q2][data-busy]").is_visible())
        self.assertEqual(page.locator("#flowLayer canvas:not([hidden])").count(), 0)
        toggle.click()
        drawer.wait_for()
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.first.get_attribute("data-kind"), "success")
        self.assertNotIn(history[0]["id"], drawer.inner_text())
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(page.locator("#sourceJobs b").inner_text(), "Включены")
        self.assertIn("Таймеров 1", page.locator("#monitorDetail").text_content())
        job["actual_state"] = "running"
        job["last_run_at"] = datetime.fromtimestamp(now, UTC).isoformat()
        page.evaluate("polls.refreshAutomation()")
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(drawer.locator("button[data-source=G1][data-kind=start]").count(), 1)
        self.assertNotIn("private-", drawer.inner_text())
        self.assertEqual(page.locator("#sourceJobs b").inner_text(), "В работе · 1")
        automation["controller"]["stale"] = True
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(page.locator("#sourceJobs b").inner_text(), "—")
        self.assertEqual(page.locator("#monitorDetail").text_content(), "")
        automation["controller"]["stale"] = False
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(rows.count(), 2)

        qwen.update(state="running", current={"id": "cd12345678", "seconds": 2})
        page.evaluate("polls.refreshQwen()")
        # Polling one job only touches live readings, never the diagram, its
        # camera, or a bitmap snapshot of the whole SVG.
        page.evaluate("""() => {
          window.stageBefore=document.querySelector('#stage');
          window.poseBefore=stageBefore.getAttribute('transform');
          window.copies=0;
          const serialize=XMLSerializer.prototype.serializeToString;
          XMLSerializer.prototype.serializeToString=function(root){
            if(root.querySelector?.('#stage'))copies++;
            return serialize.call(this,root);
          };
        }""")
        qwen["current"]["seconds"] = 3
        qwen["gpu"] = {"util_pct": 88, "used_mib": 32000, "total_mib": 36864}
        page.evaluate("polls.refreshQwen()")
        self.assertEqual(page.locator("#qBranch .util").text_content(), "88%")
        self.assertIn("0:03", page.locator("#Q1Info").text_content())
        self.assertTrue(
            page.evaluate("""async () => {
              const observer=new MutationObserver(() => { changed=true });
              let changed=false;
              observer.observe(stageBefore,{subtree:true,attributes:true,childList:true});
              await polls.refreshQwen();
              await new Promise(resolve=>setTimeout(resolve,200));
              observer.disconnect();
              return !changed&&!copies&&stageBefore===document.querySelector('#stage')
                &&stageBefore.getAttribute('transform')===poseBefore;
            }""")
        )
        self.assertEqual(drawer.locator("button[data-source=Q1][data-kind=start]").count(), 1)
        history.insert(0, {"id": "cd12345678", "time": now - 3, "seconds": 3, "status": "failed"})
        qwen.update(state="ready", current=None, errors=1)
        page.evaluate("polls.refreshQwen()")
        page.evaluate("polls.refreshQwen()")
        self.assertEqual(page.locator("#sourceErrors b").inner_text(), "1")
        self.assertEqual(rows.count(), 4)
        source = drawer.locator("#activitySource")
        errors = drawer.locator("#activityErrors")
        source.select_option("G1")
        self.assertEqual(rows.count(), 1)
        errors.check()
        self.assertEqual(rows.count(), 0)
        source.select_option("all")
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.first.get_attribute("data-kind"), "error")
        errors.uncheck()
        drawer.locator("#activityClear").click()
        qwen.update(state="unknown", fresh_for_ms=0)
        page.evaluate("polls.refreshQwen()")
        qwen.update(state="ready", fresh_for_ms=10000)
        page.evaluate("polls.refreshQwen()")
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(rows.count(), 0)

        history.insert(
            0, {"id": "ef12345678", "time": now - 1, "seconds": 1, "status": "completed"}
        )
        page.evaluate("polls.refreshQwen()")
        self.assertEqual(rows.count(), 1)
        # The whole job fell between snapshots. Observe both directions on A2–Q1.
        motion = page.evaluate("""async () => {
          const samples=[];
          const start=performance.now();
          while(performance.now()-start<2400){
            await new Promise(requestAnimationFrame);
            const pulse=document.querySelector('#flowLayer canvas:not([hidden])');
            if(pulse)samples.push(pulse.getBoundingClientRect().y);
            else if(samples.length)break;
          }
          return samples;
        }""")
        self.assertGreater(len(motion), 3)
        self.assertGreater(motion[0] - min(motion), 35)
        self.assertGreater(motion[-1] - min(motion), 35)
        page.evaluate("polls.refreshQwen()")
        page.wait_for_timeout(100)
        self.assertEqual(page.locator("#flowLayer canvas:not([hidden])").count(), 0)
        page.locator("#errorsToggle").click()
        self.assertEqual(rows.count(), 0)
        page.locator("#statusToggle").click()
        self.assertTrue(drawer.is_hidden())
        created = self.context.request.post(
            self.runtime.base_url + "/api/save_operator_user",
            headers={"X-Operator-Session": self.admin},
            data={"username": "viewer", "password": "viewer-password-001", "role": "operator"},
        )
        self.assertEqual(created.status, 200)
        viewer = self.context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "viewer", "password": "viewer-password-001"},
        ).json()["data"]["session"]["token"]
        automation.update(can_manage=False, jobs=[], system_timers=[])
        page.evaluate(
            """async token => {
          const key='kanban-operator-session';
          localStorage.setItem(key,token);
          window.dispatchEvent(new StorageEvent('storage',{key,newValue:token}));
          await polls.pollDiagram();
          await polls.refreshQwen();
        }""",
            viewer,
        )
        self.assertEqual(page.locator("#qBranch").count(), 0)
        self.assertEqual(rows.count(), 0)
        self.assertTrue(page.locator("#sourceGPU").is_hidden())
        self.assertEqual(before, self.read())
        self.assertEqual(self.errors, [])
