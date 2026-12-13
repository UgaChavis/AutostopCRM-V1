"""Read-only projection of the portable map in an isolated CRM session."""

import json
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerVisualTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_groups_internal_routes_filters_and_private_view(self):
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
                "idempotency_key": "visual-sample",
            },
        )
        self.assertEqual(result.status, 200)
        before = self.read()
        page = self.page
        page.set_viewport_size({"width": 1366, "height": 768})
        page.reload()
        page.locator("#mapFit:enabled").click()
        settings = page.locator("#viewSettings")
        settings.click()
        page.locator("#viewDetail").select_option("overview")
        self.assertTrue(page.locator(".node[data-id=E2]").is_hidden())
        self.assertTrue(page.locator(".node[data-id=M2]").is_hidden())
        self.assertTrue(page.locator(".bundle").first.is_visible())
        page.locator("#unfoldAll").click()
        self.assertTrue(page.locator(".node[data-id=M2]").is_visible())
        page.locator("#viewGroup").select_option("E")
        self.assertTrue(page.locator(".node[data-id=A2]").is_hidden())
        page.keyboard.press("Escape")
        self.assertTrue(page.locator("#viewOptions").is_hidden())
        page.locator("#viewHub").click()
        query = page.locator("#mapQuery")
        query.fill("E1")
        query.press("Enter")
        page.locator(".section-link").click()
        self.assertEqual(page.locator("#groupBody [data-edge]").count(), 7)
        page.locator("#groupBody [data-edge=L32]").click()
        page.locator("#innerFlow").wait_for()
        self.assertTrue(page.locator(".related[data-id=E10]").is_visible())
        page.locator("#viewBack").click()
        self.assertEqual(page.locator("#innerFlow").count(), 0)
        self.assertTrue(page.locator(".inspected[data-id=E1]").is_visible())
        page.locator("#viewForward").click()
        page.locator("#innerFlow").wait_for()
        page.keyboard.press("Escape")
        page.locator("#mapScale").click()
        page.wait_for_function("""()=>Object.keys(localStorage).some(key=>key.startsWith('map.view.2.') &&
            JSON.parse(localStorage[key]).scale===1)""")
        page.reload()
        page.wait_for_function("()=>document.getElementById('mapScale').textContent==='100%'")
        self.assertEqual(page.locator("#viewDetail").input_value(), "overview")
        self.assertTrue(page.locator("#miniWindow").is_visible())
        self.assertEqual(self.read(), before)
        self.assertEqual(self.errors, [])
