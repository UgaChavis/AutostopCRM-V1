"""Browser regressions for delayed reads and uncertain manual-status writes."""

from __future__ import annotations

import json
import unittest
from uuid import uuid4

if __package__:
    from tests import test_manager_structure_browser as browser_support
else:
    import test_manager_structure_browser as browser_support


class ManagerToolConcurrencyBrowserTests(unittest.TestCase):
    setUpClass = classmethod(browser_support.ManagerStructureBrowserTests.setUpClass.__func__)
    setUp = browser_support.ManagerStructureBrowserTests.setUp
    read = browser_support.ManagerStructureBrowserTests.read
    automotive_fixture = browser_support.ManagerStructureBrowserTests.automotive_fixture

    def observe_redraws(self):
        self.page.evaluate("""() => {
            window.diagramRedraws = 0;
            new MutationObserver(() => { window.diagramRedraws++; })
                .observe(document.getElementById('diagram'), {childList: true});
        }""")

    def test_status_age_hidden_tab_and_compact_refresh_without_svg_replacement(self):
        self.page.clock.install()
        full = self.read()
        full["elements"] = [
            dict(id=key, title=key, kind="module", x=40 + index * 220, y=90, width=200, height=100)
            for index, key in enumerate(("A2", "G1"))
        ]
        full["relations"] = []
        counts = {"graph": 0, "automation": 0, "qwen": 0}

        def graph(route):
            counts["graph"] += 1
            if route.request.method == "GET":
                route.fulfill(json={"ok": True, "data": full})
            else:
                self.assertEqual(route.request.post_data_json, {"known_version": full["version"]})
                route.continue_()

        def automation(route):
            counts["automation"] += 1
            state = "on" if counts["automation"] == 1 else "stale"
            route.fulfill(json={"ok": True, "data": {"controller": {"overall_state": state}}})

        def qwen(route):
            counts["qwen"] += 1
            route.fulfill(json={"ok": True, "data": {"state": "ready", "fresh_for_ms": 900}})

        self.page.route("**/api/manager_structure", graph)
        self.page.route("**/api/automation_center/status", automation)
        self.page.route("**/api/manager_structure/qwen", qwen)
        self.page.reload()
        self.page.locator("#Q2Info").filter(has_text="Свободна").wait_for(timeout=3000)
        self.page.locator('.status-light[fill="#65d9a0"]').wait_for()
        self.observe_redraws()
        self.page.clock.fast_forward(1000)
        self.assertIn("Нет свежих", self.page.locator("#Q2Info").text_content())

        def hidden(value):
            self.page.evaluate(
                """value => {
                    Object.defineProperty(document,'hidden',{value,configurable:true});
                    document.dispatchEvent(new Event('visibilitychange'));
                }""",
                value,
            )

        hidden(True)
        previous = counts.copy()
        self.page.clock.fast_forward(30000)
        self.assertEqual(counts, previous)
        hidden(False)
        self.page.wait_for_load_state("networkidle")
        self.assertEqual(counts, {key: n + 1 for key, n in previous.items()})
        self.assertEqual(self.page.locator(".status-light").get_attribute("fill"), "#a6b5be")
        self.assertEqual(self.page.evaluate("window.diagramRedraws"), 0)
        self.assertEqual(self.errors, [])

    def test_initial_automation_reply_preserves_focused_module_and_enter(self):
        bundle = self.automotive_fixture()
        self.page.clock.install()
        self.page.add_init_script("""(() => {
            const fetch = window.fetch;
            window.heldAutomationReplies = [];
            window.fetch = (url, options) => {
                const response = fetch(url, options);
                if (String(url) === '/api/automation_center/status') {
                    return response.then(response => new Promise(resolve => {
                        window.heldAutomationReplies.push({response, resolve});
                    }));
                }
                return response;
            };
        })();""")
        self.page.reload()
        module = self.page.locator('.node[data-id="E1"]')
        module.wait_for()
        self.page.wait_for_function("window.heldAutomationReplies.length === 1")
        self.observe_redraws()
        module.focus()
        self.assertTrue(module.evaluate("el => el === document.activeElement"))
        self.page.evaluate("""() => {
            const held = window.heldAutomationReplies.shift();
            held.resolve(held.response);
        }""")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.evaluate("window.diagramRedraws"), 0)
        self.assertTrue(module.evaluate("el => el === document.activeElement"))
        self.page.keyboard.press("Enter")
        self.page.locator(".tool-card").first.wait_for()
        expected = next(
            item["tool_ids"] for item in bundle["modules"] if item["element_id"] == "E1"
        )
        self.assertEqual(
            self.page.locator(".tool-card").evaluate_all(
                "cards => cards.map(card => card.dataset.toolId)"
            ),
            expected,
        )
        # An automation reply must also leave an already open dialog's focus alone.
        self.page.locator("#closeToolDialog").focus()
        self.observe_redraws()
        self.page.clock.fast_forward(15000)
        self.page.wait_for_function("window.heldAutomationReplies.length === 1")
        self.page.evaluate("""() => {
            const held = window.heldAutomationReplies.shift();
            held.resolve(held.response);
        }""")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.evaluate("window.diagramRedraws"), 0)
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "closeToolDialog")
        self.assertEqual(self.errors, [])

    def test_version_poll_preserves_focused_selected_relation_and_controls(self):
        self.automotive_fixture()
        snapshot = self.read()
        diagram = {
            field: snapshot[field]
            for field in ("schema_version", "canvas", "elements", "relations")
        }
        diagram["elements"][1].update(parent=None, kind="module", x=520, y=320)
        diagram["relations"] = [
            {
                "id": "R1",
                "from": "E1",
                "to": "E2",
                "kind": "exchange",
                "direction": "forward",
                "path": "M350 140 H450 V347.5 H520",
                "label_x": 450,
                "label_y": 240,
                "label": "Initial relation",
            }
        ]
        result = self.context.request.post(
            self.runtime.base_url + "/api/manager_structure/apply",
            headers={"X-Operator-Session": self.admin},
            data={
                "operation": "replace",
                "diagram": diagram,
                "expected_version": snapshot["version"],
                "idempotency_key": "focus-relation-fixture",
            },
        )
        self.assertEqual(result.status, 200, result.text())
        self.page.clock.install()
        self.page.reload()
        self.page.locator("#modeToggle").click()
        self.page.locator("#mode").get_by_text("Владелец", exact=False).wait_for()
        self.page.wait_for_load_state("networkidle")
        edge = self.read()["relations"][0]
        self.page.locator("#jump").select_option("relation:" + edge["id"])
        label = self.page.locator('[name="label"]')
        self.assertTrue(label.evaluate("el => el === document.activeElement"))
        relation = self.page.locator(f'.edge[data-id="{edge["id"]}"]')
        relation.focus()
        self.assertTrue(relation.evaluate("el => el === document.activeElement"))
        labels = iter(
            ["First external revision", "Second external revision", "Third external revision"]
        )
        revisions = []

        def graph(route):
            # Simulate an external revision by fetching a complete snapshot.
            response = route.fetch(post_data={})
            payload = response.json()
            payload["data"]["version"] += len(revisions) + 1
            if len(revisions) == 3:
                payload["data"]["relations"] = []
            else:
                updated = next(
                    item for item in payload["data"]["relations"] if item["id"] == edge["id"]
                )
                updated["label"] = next(labels)
            revisions.append(payload["data"]["version"])
            route.fulfill(response=response, body=json.dumps(payload))

        self.page.route(self.runtime.base_url + "/api/manager_structure", graph)
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function(
            "document.querySelector('[name=label]').value === 'First external revision'"
        )
        self.assertTrue(relation.evaluate("el => el === document.activeElement"))
        # Explicit activation still moves focus into the relation editor.
        self.page.keyboard.press("Enter")
        self.assertTrue(label.evaluate("el => el === document.activeElement"))
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function(
            "document.querySelector('[name=label]').value === 'Second external revision'"
        )
        self.assertTrue(label.evaluate("el => el === document.activeElement"))
        self.page.locator("#fit").focus()
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function(
            "document.querySelector('[name=label]').value === 'Third external revision'"
        )
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "fit")
        relation.focus()
        self.page.clock.fast_forward(5000)
        relation.wait_for(state="detached")
        self.assertFalse(
            self.page.evaluate("Boolean(document.activeElement.closest('.node,.edge,#editor'))")
        )
        self.assertEqual(len(revisions), 4)
        self.assertEqual(self.errors, [])

    def open_cards(self):
        self.page.clock.install()
        bundle = self.automotive_fixture()
        self.page.locator('.node[data-id="E2"]').click()
        self.page.locator(".tool-card").first.wait_for()
        return bundle, self.page.locator(".tool-card").first

    def hold_poll(self):
        self.page.evaluate("""() => {
            const fetch = window.fetch;
            window.heldDiagramReads = [];
            let holdNext = true;
            window.fetch = (url, options) => {
                const response = fetch(url, options);
                if (String(url) === '/api/manager_structure' && holdNext) {
                    holdNext = false;
                    return response.then(response => new Promise(resolve => {
                        window.heldDiagramReads.push({response, resolve});
                    }));
                }
                return response;
            };
        }""")
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function("window.heldDiagramReads.length === 1")

    def release_poll(self):
        self.page.evaluate("""() => {
            const held = window.heldDiagramReads.shift();
            held.resolve(held.response);
        }""")

    def test_delayed_poll_cannot_revert_confirmed_status_or_version(self):
        _bundle, card = self.open_cards()
        self.hold_poll()
        before = self.read()["version"]
        card.locator("select").select_option("working")
        card.get_by_role("button", name="Сохранить отметку", exact=True).click()
        card.get_by_text("Сохранено", exact=True).wait_for()
        self.release_poll()
        self.page.wait_for_timeout(100)
        card.locator(".tool-status-label").get_by_text("Работает нормально", exact=True).wait_for()
        self.assertEqual(self.read()["version"], before + 1)
        card.locator("select").select_option("temporarily_unavailable")
        card.get_by_role("button", name="Сохранить отметку", exact=True).click()
        card.get_by_text("Сохранено", exact=True).wait_for()
        self.assertEqual(self.read()["version"], before + 2)
        self.assertEqual(self.errors, [])

    def test_same_hash_new_source_refreshes_catalog_and_keeps_draft_scroll_and_focus(self):
        bundle, card = self.open_cards()
        revision = "a" * 40
        fetched = []

        def graph(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["catalog_metadata"]["source_revision"] = revision
            route.fulfill(response=response, body=json.dumps(payload))

        def catalog(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["source_revision"] = revision
            fetched.append(payload["data"]["content_hash"])
            route.fulfill(response=response, body=json.dumps(payload))

        self.page.route(self.runtime.base_url + "/api/manager_structure", graph)
        self.page.route(self.runtime.base_url + "/api/manager_structure/tool_catalog", catalog)
        card.locator("select").select_option("temporarily_unavailable")
        self.page.evaluate("document.getElementById('toolDialogScroll').scrollTop=220")
        scroll = self.page.locator("#toolDialogScroll").evaluate("el => el.scrollTop")
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function(
            'revision => document.getElementById("toolDialogMeta").title.includes(revision)',
            arg=revision,
        )
        self.assertEqual(fetched, [bundle["content_hash"]])
        self.assertIn(
            f"/blob/{revision}/",
            self.page.locator("#toolDialogMeta a").get_attribute("href"),
        )
        self.assertTrue(
            self.page.locator(".tool-card .tool-technical a").evaluate_all(
                "(links, revision) => links.length > 0 && links.every(link => "
                "link.href.includes('/blob/' + revision + '/'))",
                revision,
            )
        )
        self.assertEqual(card.locator("select").input_value(), "temporarily_unavailable")
        self.assertEqual(
            self.page.locator("#toolDialogScroll").evaluate("el => el.scrollTop"), scroll
        )
        self.page.locator("#closeToolDialog").focus()
        self.page.keyboard.press("Shift+Tab")
        self.assertTrue(
            self.page.evaluate('Boolean(document.activeElement.closest("#toolDialog"))')
        )
        self.page.keyboard.press("Tab")
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "closeToolDialog")
        self.assertEqual(self.errors, [])

    def test_pending_initial_catalog_cannot_render_a_replaced_source_pin(self):
        self.page.clock.install()
        bundle = self.automotive_fixture()
        revision = "b" * 40
        self.page.evaluate("""() => {
            const fetch = window.fetch;
            let holdNext = true;
            window.heldCatalog = null;
            window.renderedCatalogPins = [];
            new MutationObserver(() => {
                window.renderedCatalogPins.push(document.getElementById('toolDialogMeta').title);
            }).observe(document.getElementById('toolDialogMeta'), {attributes: true});
            window.fetch = (url, options) => {
                const response = fetch(url, options);
                if (String(url) === '/api/manager_structure/tool_catalog' && holdNext) {
                    holdNext = false;
                    return response.then(response => new Promise(resolve => {
                        window.heldCatalog = {response, resolve};
                    }));
                }
                return response;
            };
        }""")
        self.page.locator('.node[data-id="E2"]').click()
        self.page.wait_for_function("window.heldCatalog !== null")
        fetched = []

        def graph(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["catalog_metadata"]["source_revision"] = revision
            route.fulfill(response=response, body=json.dumps(payload))

        def catalog(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["source_revision"] = revision
            fetched.append(revision)
            route.fulfill(response=response, body=json.dumps(payload))

        self.page.route(self.runtime.base_url + "/api/manager_structure", graph)
        self.page.route(self.runtime.base_url + "/api/manager_structure/tool_catalog", catalog)
        self.page.clock.fast_forward(5000)
        self.page.wait_for_timeout(200)
        self.page.evaluate("window.heldCatalog.resolve(window.heldCatalog.response)")
        self.page.wait_for_function(
            'revision => document.getElementById("toolDialogMeta").title.includes(revision)',
            arg=revision,
        )
        self.assertEqual(fetched, [revision])
        pins = self.page.evaluate("window.renderedCatalogPins")
        self.assertFalse(any(bundle["source_revision"] in pin for pin in pins))
        self.assertEqual(self.errors, [])

    def test_lost_apply_response_replays_original_key_body_after_reopen(self):
        _bundle, card = self.open_cards()
        attempts, receipts = [], []

        def uncertain(route):
            attempts.append(route.request.post_data_json)
            response = route.fetch()
            receipts.append(response.json()["data"])
            if len(attempts) == 1:
                route.abort("failed")
            else:
                route.fulfill(response=response)

        self.page.route(self.runtime.base_url + "/api/manager_structure/apply", uncertain)
        before = self.read()["version"]
        card.locator("select").select_option("working")
        card.get_by_role("button", name="Сохранить отметку", exact=True).click()
        card.get_by_text("Ответ не подтверждён.", exact=False).wait_for()
        self.assertTrue(card.locator("select").is_disabled())
        self.assertEqual(self.read()["version"], before + 1)
        self.page.keyboard.press("Escape")
        self.page.locator('.node[data-id="E2"]').click()
        card = self.page.locator(".tool-card").first
        card.get_by_role("button", name="Проверить запись", exact=True).click()
        card.get_by_text("Сохранено", exact=True).wait_for()
        self.assertEqual(attempts[0], attempts[1])
        self.assertTrue(receipts[1]["deduplicated"])
        self.assertEqual(self.read()["version"], before + 1)
        ident = card.get_attribute("data-tool-id")
        self.assertEqual(self.read()["tool_statuses"][ident], receipts[0]["tool_status"])
        card.locator("select").select_option("not_commissioned")
        card.get_by_role("button", name="Сохранить отметку", exact=True).click()
        card.get_by_text("Сохранено", exact=True).wait_for()
        self.assertNotEqual(attempts[0]["idempotency_key"], attempts[2]["idempotency_key"])
        self.assertEqual(self.read()["version"], before + 2)
        self.assertEqual(self.errors, [])

    def test_late_owner_read_cannot_restore_controls_in_viewer_session(self):
        _bundle, _card = self.open_cards()
        created = self.context.request.post(
            self.runtime.base_url + "/api/save_operator_user",
            headers={"X-Operator-Session": self.admin},
            data={
                "username": "status-viewer",
                "password": "viewer-password-001",
                "role": "operator",
            },
        )
        self.assertEqual(created.status, 200)
        token = self.context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "status-viewer", "password": "viewer-password-001"},
        ).json()["data"]["session"]["token"]
        self.hold_poll()
        self.page.evaluate("token => localStorage.setItem('kanban-operator-session',token)", token)
        self.page.clock.fast_forward(5000)
        self.page.wait_for_function('document.querySelector(".tool-card select")?.hidden === true')
        self.release_poll()
        self.page.wait_for_timeout(100)
        self.assertFalse(self.page.locator(".tool-card select").first.is_visible())
        self.assertFalse(
            self.page.get_by_role("button", name="Сохранить отметку").first.is_visible()
        )
        self.assertEqual(self.errors, [])

    def conflicted_readback(self):
        self.automotive_fixture()
        tool = self.context.request.get(
            self.runtime.base_url + "/api/manager_structure/tool_catalog",
            headers={"X-Operator-Session": self.admin},
        ).json()["data"]["modules"]
        ident = next(item for item in tool if item["element_id"] == "E2")["tool_ids"][0]

        def external_status(state):
            response = self.context.request.post(
                self.runtime.base_url + "/api/manager_structure/apply",
                headers={"X-Operator-Session": self.admin},
                data={
                    "operation": "set_tool_status",
                    "expected_version": self.read()["version"],
                    "idempotency_key": f"readback-external-{uuid4()}",
                    "tool_status": {"operation_id": ident, "state": state},
                },
            )
            self.assertEqual(response.status, 200, response.text())

        external_status("working")
        self.page.reload()
        self.page.locator('.node[data-id="E2"]').click()
        card = self.page.locator(".tool-card").first
        card.get_by_text("Работает нормально", exact=True).first.wait_for()
        card.locator("select").select_option("not_commissioned")
        self.page.evaluate("""() => {
            const original = window.fetch;
            window.readbackRequests = {reads:0,writes:0};
            window.fetch = (url, options) => {
                if (String(url) === '/api/manager_structure') window.readbackRequests.reads++;
                if (String(url) === '/api/manager_structure/apply') window.readbackRequests.writes++;
                return original(url, options);
            };
        }""")
        held, gate = [], {"holding": True}

        def hold(route):
            if gate["holding"]:
                held.append(route)
            else:
                route.continue_()

        def release(*, fail=False):
            gate["holding"] = False
            routes, held[:] = list(held), []
            for route in routes:
                if fail:
                    route.fulfill(
                        status=503,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "ok": False,
                                "error": {
                                    "code": "synthetic_read_failure",
                                    "message": "Синтетический отказ перечитывания",
                                },
                            },
                        ),
                    )
                else:
                    route.continue_()

        self.page.route("**/api/manager_structure", hold)
        self.addCleanup(release)
        external_status("temporarily_unavailable")
        card.get_by_role("button", name="Сохранить отметку", exact=True).click()
        card.get_by_role("button", name="Перечитать состояние", exact=True).wait_for()
        self.assertEqual(card.locator("select").input_value(), "not_commissioned")
        return card, ident, held, release

    def test_readback_blocks_save_and_duplicate_read_until_fresh_version(self):
        card, ident, held, release = self.conflicted_readback()
        reread = card.get_by_role("button", name="Перечитать состояние", exact=True)
        save = card.get_by_role("button", name="Сохранить отметку", exact=True)
        reread.click()
        self.page.wait_for_function("window.readbackRequests.reads > 0")
        self.assertTrue(held)
        self.assertTrue(save.is_disabled())
        self.assertTrue(reread.is_disabled())
        self.assertTrue(card.locator("select").is_disabled())
        counts = card.evaluate("""card => {
            const before = {...window.readbackRequests};
            for (const button of card.querySelectorAll('.tool-status-row button')) {
                button.dispatchEvent(new MouseEvent('click', {bubbles:true}));
            }
            return {before,after:{...window.readbackRequests}};
        }""")
        self.assertEqual(counts["before"], counts["after"])
        self.assertEqual(self.read()["tool_statuses"][ident]["state"], "temporarily_unavailable")
        release()
        card.get_by_text(
            "Актуальное состояние прочитано; подтвердите сохранение вашего выбора.", exact=True
        ).wait_for()
        self.assertEqual(card.locator("select").input_value(), "not_commissioned")
        self.assertEqual(self.read()["tool_statuses"][ident]["state"], "temporarily_unavailable")
        save.click()
        card.locator(".tool-status-error").get_by_text("Сохранено", exact=True).wait_for()
        self.assertEqual(self.read()["tool_statuses"][ident]["state"], "not_commissioned")
        self.assertTrue(save.is_disabled())
        self.page.reload()
        self.page.locator('.node[data-id="E2"]').click()
        self.page.locator(".tool-card").first.get_by_text(
            "Ещё не введена", exact=True
        ).first.wait_for()
        self.assertEqual(self.errors, [])

    def test_failed_readback_restores_controls_and_preserves_unsaved_choice(self):
        card, ident, held, release = self.conflicted_readback()
        reread = card.get_by_role("button", name="Перечитать состояние", exact=True)
        save = card.get_by_role("button", name="Сохранить отметку", exact=True)
        reread.click()
        self.page.wait_for_function("window.readbackRequests.reads > 0")
        self.assertTrue(held)
        self.assertTrue(save.is_disabled())
        release(fail=True)
        card.locator(".tool-status-error").get_by_text(
            "Синтетический отказ перечитывания", exact=True
        ).wait_for()
        self.assertEqual(card.locator("select").input_value(), "not_commissioned")
        self.assertTrue(save.is_enabled())
        self.assertTrue(reread.is_enabled())
        self.assertEqual(self.read()["tool_statuses"][ident]["state"], "temporarily_unavailable")
        self.assertEqual(self.page.evaluate("window.readbackRequests.writes"), 1)
        reread.click()
        card.get_by_text(
            "Актуальное состояние прочитано; подтвердите сохранение вашего выбора.", exact=True
        ).wait_for()
        save.click()
        card.locator(".tool-status-error").get_by_text("Сохранено", exact=True).wait_for()
        self.assertEqual(self.read()["tool_statuses"][ident]["state"], "not_commissioned")
        self.assertEqual(self.errors, [])
