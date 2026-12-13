"""Exercise the read-only inspector on the complete portable map."""

import json
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerExplorerTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def test_search_navigation_and_titles_preserve_graph_and_draft(self):
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text("utf-8")
        )
        graph["elements"][0]["description"] = "Контрольная фраза"
        for node in graph["elements"]:
            if node["id"] == "E2":
                node["instruction"] = "Пример заметки"
        result = self.context.request.post(
            self.runtime.base_url + "/api/manager_structure/apply",
            headers={"X-Operator-Session": self.admin},
            data={
                "operation": "replace",
                "diagram": graph,
                "expected_version": self.read()["version"],
                "idempotency_key": "explorer-sample",
            },
        )
        self.assertEqual(result.status, 200)
        before = self.read()
        page = self.page
        page.reload()
        page.locator("#mapFit:enabled").wait_for()
        page.locator("#legendToggle").click()
        self.assertTrue(page.locator("#mapLegend").is_visible())
        search = page.locator("#mapQuery")
        search.fill("контрольная фраза")
        self.assertEqual(page.locator("#mapMatches button").count(), 1)
        search.fill("агент codex")
        search.press("Enter")
        page.locator(".inspected[data-id=A2]").wait_for()
        self.assertTrue(page.locator(".related[data-id=L1]").is_visible())
        search.fill("l29")
        search.press("Enter")
        edge = next(edge for edge in graph["relations"] if edge["id"] == "L29")
        info = page.locator("#mapInspector")
        for field in ("description", "protocol", "from", "to"):
            self.assertIn(edge[field], info.text_content())
        info.locator("button.result").first.click()
        self.assertTrue(page.locator(".node.inspected").is_visible())
        page.keyboard.press("Escape")
        self.assertTrue(info.is_hidden())
        for width, height in [(1366, 768), (1920, 1080), (2560, 1440)]:
            page.set_viewport_size({"width": width, "height": height})
            page.locator("#mapFit").click()
            labels = page.locator(".node[data-type=element]").evaluate_all("""nodes => nodes.map(n=>{
                const title=[...n.querySelectorAll('.title-main,.title-small')];
                const box=n.querySelector('.body').getBBox();
                return [n.dataset.id,title.map(t=>t.textContent).join(' '),
                  title.every(t=>{const b=t.getBBox();return b.x+b.width<=box.width && b.y>=0 && b.y+b.height<=box.height})];
            })""")
            self.assertCountEqual(labels, [[n["id"], n["title"], True] for n in graph["elements"]])
        search.fill("Q2")
        search.press("Enter")
        page.locator("#qwenPanel").wait_for()
        page.keyboard.press("Escape")
        page.locator("#modeToggle").click()
        page.locator("#jump").select_option("element:A1")
        page.locator("[name=instruction]").fill("Черновик")
        page.locator("#modeToggle").click()
        search.fill("E2")
        search.press("Enter")
        info.get_by_text("Открыть инструкцию").click()
        page.locator("#toolDialogInstruction").get_by_text("Заметка из карты CRM").click()
        self.assertIn("Пример заметки", page.locator("#toolDialogInstruction").inner_text())
        page.keyboard.press("Escape")
        page.locator("#modeToggle").click()
        self.assertEqual(page.locator("[name=instruction]").input_value(), "Черновик")
        self.assertEqual(self.read(), before)
        self.assertEqual(self.errors, [])
