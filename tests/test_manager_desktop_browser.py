"""Panoramic view keeps graph data and editor coordinates independent."""

import json
import unittest
from pathlib import Path

from tests import test_manager_structure_browser as support


class ManagerDesktopTests(unittest.TestCase):
    setUpClass = classmethod(support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = support.ManagerStructureBrowserTests.setUp
    read = support.ManagerStructureBrowserTests.read

    def load_map(self, graph, key):
        result = self.context.request.post(
            self.runtime.base_url + "/api/manager_structure/apply",
            headers={"X-Operator-Session": self.admin},
            data={
                "operation": "replace",
                "diagram": graph,
                "expected_version": self.read()["version"],
                "idempotency_key": key,
            },
        )
        self.assertEqual(result.status, 200)
        self.page.reload()
        self.page.locator("#mapFit:enabled").wait_for()

    def test_desktop_projection_navigation_and_original_editor(self):
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text()
        )
        self.load_map(graph, "panoramic-template")
        before = self.read()
        page.locator("body.panoramic").wait_for()
        stage = page.locator("#stage")
        self.assertTrue(page.locator("#miniMap").is_hidden())
        self.assertEqual(stage.locator(".node[data-type]:visible").count(), 48)
        self.assertEqual(stage.locator(".edge").count(), 38)
        self.assertLessEqual(stage.locator(".bridge").count(), 2)
        self.assertEqual(page.locator("#mapScale").inner_text(), "98%")
        self.assertTrue(0.82 <= stage.bounding_box()["width"] / 3440 <= 0.92)
        titles = stage.evaluate("""stage=>Object.fromEntries(
          [...stage.querySelectorAll('.node[data-type]')].map(node=>[
            node.dataset.id,
            [...node.querySelectorAll('.title-main,.title-small')].map(t=>t.textContent).join(' ')
          ]))""")
        self.assertEqual(titles, {n["id"]: n["title"] for n in graph["elements"]})
        self.assertEqual(
            stage.locator(".title-main[textLength],.title-small[textLength]").count(), 0
        )
        self.assertTrue(
            page.evaluate("""()=>['Inter','JetBrains Mono'].every(
          family=>[...document.fonts].filter(f=>f.family.includes(family)&&f.status==='loaded').length>=2
        )""")
        )
        overlaps = stage.evaluate("""stage=>{
          const cards=[...stage.querySelectorAll('.node:not(.in-shell)')];
          const pairs=[];
          for(const [index,node] of cards.entries()){
            const a=node.querySelector('rect').getBoundingClientRect();
            for(const other of cards.slice(index+1)){
              const b=other.querySelector('rect').getBoundingClientRect();
              if(a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom)
                pairs.push([node.dataset.id,other.dataset.id]);
            }
          }
          return pairs;
        }""")
        self.assertEqual(overlaps, [])
        self.assertTrue(
            stage.evaluate("""stage=>{
              const svg=stage.ownerSVGElement,previous=svg.dataset.detail;
              svg.dataset.detail='full';
              const hub=stage.querySelector('.node[data-id=A2]');
              const count=hub.querySelector('.technical').getBoundingClientRect();
              const orbit=hub.querySelector('.hub-orbit').getBoundingClientRect();
              svg.dataset.detail=previous;
              return count.width>0&&orbit.width>0&&count.right<orbit.left;
            }""")
        )
        bad_labels = stage.evaluate("""stage=>[...stage.querySelectorAll(
          '.title-main,.title-small,.sub,.code-big,.code-small'
        )].filter(t=>{
          const a=t.getBoundingClientRect(),b=t.closest('.node').querySelector('.body').getBoundingClientRect();
          return a.width>0&&(parseFloat(getComputedStyle(t).fontSize)*t.getScreenCTM().a<14||
            a.right>b.right||a.left<b.left||a.top<b.top||a.bottom>b.bottom);
        }).map(t=>t.textContent)""")
        self.assertEqual(bad_labels, [])
        self.assertEqual(
            stage.evaluate(
                """(stage,endpoints)=>[...stage.querySelectorAll('.edge')].filter(edge=>{
          const hit=edge.querySelector('.hit'),id=edge.dataset.id;
          const data=endpoints[id];
          return data.some((key,i)=>{
            const node=stage.querySelector('.node[data-id="'+key+'"]');
            const b=node.querySelector('.body').getBBox(),m=node.transform.baseVal.getItem(0).matrix;
            const p=hit.getPointAtLength(i?hit.getTotalLength():0);
            const x=p.x-m.e,y=p.y-m.f;
            return x<0||x>b.width||y<0||y>b.height||Math.min(x,b.width-x,y,b.height-y)>.01
          })
        }).map(edge=>edge.dataset.id)""",
                {e["id"]: [e["from"], e["to"]] for e in graph["relations"]},
            ),
            [],
        )
        setting = page.locator("#desktopLayout")
        page.locator("#viewSettings").click()
        setting.select_option("wide")
        page.locator("#viewSettings").click()
        for pair in (("H1", "H2"), ("I1", "I2")):
            first, second = (stage.locator(f".node[data-id={key}]") for key in pair)
            self.assertAlmostEqual(first.bounding_box()["y"], second.bounding_box()["y"])
        stage.locator(".node[data-id=A2]").hover()
        stage.locator(".node.nearby[data-id=Q1]").wait_for()
        self.assertTrue(stage.locator(".node.nearby[data-id=Q2]").is_visible())
        self.assertFalse(stage.locator(".node[data-id=F2].nearby").count())
        page.mouse.move(10, 10)
        self.assertEqual(self.read(), before)
        page.locator("#viewSettings").click()
        setting.select_option("auto")
        page.locator("#viewSettings").click()
        original = stage.get_attribute("transform")
        page.keyboard.press("Control+k")
        page.keyboard.type("L29")
        page.keyboard.press("Enter")
        page.wait_for_function(
            """()=>document.querySelector('#stage').transform.baseVal.consolidate().matrix.a>1.3"""
        )
        for key in ["A2", "H1"]:
            box = page.locator(f'.related[data-id="{key}"]').bounding_box()
            self.assertGreater(box["x"], 0)
            self.assertLess(
                box["x"] + box["width"], page.locator("#mapInspector").bounding_box()["x"]
            )
        page.keyboard.press("Escape")
        page.wait_for_function(
            "t=>document.querySelector('#stage').getAttribute('transform')===t", arg=original
        )
        page.locator("#mapQuery").fill("A2")
        page.locator("#mapQuery").press("Enter")
        page.locator('.related[data-id="G1"]').wait_for()
        page.wait_for_function(
            "t=>document.querySelector('#stage').getAttribute('transform')!==t", arg=original
        )
        for neighbor in page.locator(".node.related").all():
            box = neighbor.bounding_box()
            self.assertGreater(box["y"], 0)
            self.assertLess(box["y"] + box["height"], 1440)
        page.keyboard.press("Escape")
        page.wait_for_function(
            "t=>document.querySelector('#stage').getAttribute('transform')===t", arg=original
        )
        page.keyboard.press("m")
        self.assertTrue(page.locator("#miniMap").is_visible())
        page.locator(".structure-button").click()
        self.assertEqual(page.locator("#groupBody [data-edge]").count(), 7)
        page.locator("#groupBody [data-edge=L32]").click()
        page.locator("#innerFlow").wait_for()
        page.keyboard.press("Escape")
        page.locator("#modeToggle").click()
        stored = next(n for n in graph["elements"] if n["id"] == "A2")
        self.assertEqual(
            stage.locator("[data-id=A2]").get_attribute("transform"),
            f"translate({stored['x']} {stored['y']})",
        )
        self.assertEqual(self.read(), before)
        # Preserve a custom layout with identical IDs and topology.
        next(n for n in graph["elements"] if n["id"] == "C4")["width"] += 1
        self.load_map(graph, "panoramic-personal")
        self.assertFalse(page.locator("body.panoramic").count())
        self.assertEqual(self.errors, [])

    def test_panorama_previews_and_overlay_panels_keep_the_camera_fixed(self):
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        page.emulate_media(reduced_motion="reduce")
        page.route(
            "**/api/manager_structure/qwen",
            lambda route: route.fulfill(
                json={
                    "ok": True,
                    "data": {
                        "state": "running",
                        "current": {"id": "overlay", "seconds": 12},
                        "gpu": {"util_pct": 81, "used_mib": 32512, "total_mib": 36864},
                    },
                }
            ),
        )
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text("utf-8")
        )
        self.load_map(graph, "panorama-panel-overlay")
        page.locator("#qBranch.running").wait_for()
        before = self.read()
        stage = page.locator("#stage")
        camera = stage.get_attribute("transform")
        hint = page.locator("#nodeHint")
        right = stage.locator(".node[data-id=F1]")
        right.hover()
        hint.wait_for()
        self.assertIn("Адаптер Store", hint.text_content())
        self.assertIn("Входящих", hint.text_content())
        self.assertIn("Исходящих", hint.text_content())
        self.assertEqual(right.get_attribute("aria-describedby"), "nodeHint")
        self.assertTrue(
            right.evaluate("""el=>{
              const a=el.querySelector('rect').getBoundingClientRect();
              const b=document.querySelector('#nodeHint').getBoundingClientRect();
              return b.right<=a.left||b.left>=a.right||b.bottom<=a.top||b.top>=a.bottom;
            }""")
        )
        self.assertEqual(
            page.locator("#qBranch .node").first.evaluate("n => getComputedStyle(n).opacity"),
            "1",
        )
        right.click()
        reader = page.locator("#toolDialog")
        reader.wait_for()
        self.assertTrue(hint.is_hidden())
        self.assertEqual(reader.get_attribute("data-side"), "left")
        self.assertLess(reader.bounding_box()["x"], 32)
        grip = reader.get_by_role("separator")
        grip.press("Home")
        grip.press("ArrowRight")
        self.assertEqual(reader.bounding_box()["width"], 580)
        self.assertEqual(stage.get_attribute("transform"), camera)
        page.keyboard.press("Escape")
        self.assertEqual(page.locator("#mapInspector").get_attribute("data-side"), "left")
        page.keyboard.press("Escape")
        self.assertEqual(stage.get_attribute("transform"), camera)

        model = stage.locator(".node[data-id=Q2]")
        model.focus()
        hint.wait_for()
        self.assertIn("VRAM", hint.text_content())
        model.press("Enter")
        page.locator("#qwenPanel").wait_for()
        self.assertTrue(hint.is_hidden())
        self.assertEqual(stage.get_attribute("transform"), camera)
        page.keyboard.press("Escape")
        stage.locator(".edge[data-id=L2]").press("Enter")
        sheet = page.locator("#mapInspector")
        sheet.wait_for()
        self.assertEqual(sheet.get_attribute("data-side"), "right")
        sheet.get_by_role("separator").press("End")
        self.assertEqual(stage.get_attribute("transform"), camera)
        page.keyboard.press("Escape")
        self.assertEqual(stage.get_attribute("transform"), camera)
        self.assertEqual(self.read(), before)
        self.assertEqual(self.errors, [])

    def test_owner_network_shares_camera_but_not_editor_or_graph(self):
        page = self.page
        page.set_viewport_size({"width": 3440, "height": 1440})
        private = {
            "svg": "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciLz4=",
            "devices": [
                dict(
                    x=1300,
                    y=430,
                    width=290,
                    height=55,
                    name="TEST-PC",
                    label="Workstation",
                    date="01.01.2026",
                )
            ],
        }
        page.route(
            "**/api/manager_structure/network",
            lambda route: route.fulfill(json={"ok": True, "data": private}),
        )
        graph = json.loads(
            (Path(__file__).parents[1] / "templates/manager_structure.json").read_text()
        )
        self.load_map(graph, "network-map")
        before = self.read()
        page.locator("body.panoramic").wait_for()
        page.locator("#viewNetwork").click()
        layer = page.locator("#networkMap")
        page.wait_for_function(
            """()=>document.querySelector('#networkMap image').getBoundingClientRect().right<=innerWidth"""
        )
        self.assertTrue(
            page.evaluate("""()=>document.querySelector('#networkMap').getBoundingClientRect().left >
            Math.max(...Array.from(document.querySelectorAll('#stage .node'),n=>n.getBoundingClientRect().right))""")
        )
        layer.locator("rect").first.click()
        self.assertEqual(page.locator("#deviceName").text_content(), "TEST-PC")
        page.keyboard.press("Escape")
        page.locator("#modeToggle").click()
        self.assertEqual(layer.count(), 0)
        page.locator("#modeToggle").click()
        layer.wait_for()
        page.evaluate("""()=>{localStorage.removeItem('kanban-operator-session');
            dispatchEvent(new StorageEvent('storage',{key:'kanban-operator-session'}))}""")
        self.assertEqual(layer.count(), 0)
        self.assertTrue(page.locator("#viewNetwork").is_hidden())
        self.assertEqual(self.read(), before)
        self.assertEqual(self.errors, [])
