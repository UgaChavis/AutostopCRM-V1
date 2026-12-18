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
            if (['refreshAutomation','pollDiagram'].includes(callback.name)) {
              polls[callback.name] = callback;
              return 0;
            }
            return repeat(callback, delay, ...args);
          };
        }""")
        now = int(time.time())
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
            "**/api/automation_center/status",
            lambda route: route.fulfill(json={"ok": True, "data": automation}),
        )
        page.reload()
        page.locator("#mapFit:enabled").wait_for()
        toggle = page.locator("#activityToggle")
        drawer = page.locator("#activityDrawer")
        rows = drawer.locator("#activityList button[data-source]")
        self.assertTrue(page.locator("#activityCount").is_hidden())
        self.assertEqual(page.locator("#flowLayer canvas:not([hidden])").count(), 0)
        page.locator("#mapMonitor summary").click()
        self.assertTrue(page.locator("#sourceStrip").is_visible())
        self.assertEqual(page.locator("#panoramaBar #sourceStrip,.agent-totals").count(), 0)
        self.assertEqual(page.locator("#monitorCount").text_content(), "")
        toggle.click()
        drawer.wait_for()
        self.assertEqual(rows.count(), 0)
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
        self.assertEqual(rows.count(), 1)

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
        self.assertTrue(
            page.evaluate("""async () => {
              await polls.refreshAutomation();
              await new Promise(resolve=>setTimeout(resolve,200));
              return !copies&&stageBefore===document.querySelector('#stage')
                &&stageBefore.getAttribute('transform')===poseBefore;
            }""")
        )
        errors = drawer.locator("#activityErrors")
        self.assertEqual(rows.count(), 1)
        errors.check()
        self.assertEqual(rows.count(), 0)
        automation["controller"].update(overall_state="error", error_count=1)
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.first.get_attribute("data-kind"), "error")
        errors.uncheck()
        drawer.locator("#activityClear").click()
        page.evaluate("polls.refreshAutomation()")
        self.assertEqual(rows.count(), 0)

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
        }""",
            viewer,
        )
        self.assertEqual(rows.count(), 0)
        self.assertEqual(before, self.read())
        self.assertEqual(self.errors, [])
