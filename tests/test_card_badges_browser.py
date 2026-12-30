"""Personal read markers must not hide failed writes or overwrite newer card data."""

from __future__ import annotations

import json
import time

from tests.browser_ui_support import UiBrowserTestCase


class CardBadgesBrowserTests(UiBrowserTestCase):
    def test_personal_clones_share_badges_and_other_user_update_survives_reload(self) -> None:
        card_id = self.create_card(
            "Personal badge copies",
            source="mcp",
            tags=[{"label": "НАДО ЧТО ТО СДЕЛАТЬ", "color": "red"}],
        )
        self.load_board()
        self.page.locator("#boardSettingsButton").click()
        self.page.locator("#extraBoardColumnToggleButton").click()
        self.page.locator('[data-virtual-column="extra"]').wait_for()
        self.page.locator('[data-close="settings"]').click()
        cards = f'.card[data-card-id="{card_id}"]'
        self.assertEqual(self.page.locator(cards).count(), 2)
        self.assertEqual(self.page.locator(cards + " .card__unread-badge").count(), 2)
        self.page.evaluate("id => markCardSeen(id)", card_id)
        self.assertEqual(self.page.locator(cards + " .card__unread-badge").count(), 0)
        self.assertFalse(self.stored_card(card_id)["is_unread"])

        user = self.context.request.post(
            self.runtime.base_url + "/api/save_operator_user",
            headers={"X-Operator-Session": self.session_token},
            data={
                "username": "review-ui",
                "password": "synthetic-review-password",
                "permissions": ["employees_read_access"],
            },
        )
        self.assertEqual(user.status, 200)
        other_context = self.browser.new_context(
            viewport={"width": 1440, "height": 960},
            extra_http_headers=self.runtime.auth_headers,
        )
        self.addCleanup(other_context.close)
        session = other_context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "review-ui", "password": "synthetic-review-password"},
        ).json()["data"]["session"]["token"]
        other_context.add_init_script(
            "localStorage.setItem('kanban-operator-session', " + json.dumps(session) + ");"
        )
        other = other_context.new_page()
        other.on("pageerror", lambda error: self.page_errors.append(str(error)))
        other.goto(self.runtime.browser_url)
        other.wait_for_function(
            "state.snapshot && state.operatorSessionToken && window.__AUTOSTOP_UI_BOUND__"
        )
        other.evaluate("stopSnapshotPolling()")
        self.assertEqual(other.locator(cards + " .card__unread-badge").count(), 1)
        other.locator(cards).click()
        other.wait_for_function("state.activeCardIsFull")
        other.locator("#cardTitle").fill("Other operator's update")
        other.locator("#saveCardButton").click()
        other.wait_for_function("state.cardSaveInFlight === false")
        self.page.evaluate("refreshSnapshot(true)")
        self.assertEqual(self.page.locator(cards + " .card__updated-badge").count(), 2)
        self.load_board()
        self.page.wait_for_function("id => boardCardElementsById(id).length === 2", arg=card_id)
        self.assertEqual(self.page.locator(cards + " .card__updated-badge").count(), 2)
        with self.page.expect_response("**/api/mark_card_seen"):
            self.page.locator(cards + ':not([data-virtual-card="true"])').hover()
        self.page.wait_for_function("id => !state.unreadSeenInFlight.has(id)", arg=card_id)
        self.assertEqual(self.page.locator(cards + " .card__updated-badge").count(), 0)
        self.assertFalse(self.stored_card(card_id)["has_unseen_update"])

    def test_stalled_seen_and_failed_readback_restore_badge_and_release_owner(self) -> None:
        self.context.add_init_script(
            "const originalTimeout = window.setTimeout; "
            "window.setTimeout = (fn, ms, ...args) => originalTimeout(fn, ms === 45000 ? 150 : ms, ...args);"
        )
        card_id = self.create_card("Unread timeout recovery", source="mcp")
        self.load_board()
        held = []
        self.page.route("**/api/mark_card_seen", lambda route: held.append(route))
        self.page.route(
            "**/api/get_card?*",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"code": "test_failure", "message": "Offline"}}
                ),
            ),
        )
        self.page.evaluate("id => markCardSeen(id)", card_id)
        self.assertEqual(
            self.page.locator(f'.card[data-card-id="{card_id}"] .card__unread-badge').count(), 1
        )
        self.assertFalse(self.page.evaluate("id => state.unreadSeenInFlight.has(id)", card_id))
        held.pop().abort("failed")

    def test_delayed_seen_after_close_only_marks_the_version_that_was_opened(self) -> None:
        for changed in (False, True):
            with self.subTest(changed=changed):
                card_id = self.create_card("Synthetic delayed view", source="mcp")
                self.load_board()
                self.page.evaluate(
                    """async () => {
                      await ensureBoardModule('card_save');
                      const schedule = window.setTimeout.bind(window);
                      const pending = new Map();
                      window.setTimeout = (fn, ms, ...args) => {
                        if (ms !== CARD_OPEN_SIDE_EFFECT_DELAY_MS) return schedule(fn, ms, ...args);
                        const timer = schedule(() => {}, 60000);
                        pending.set(timer, () => fn(...args));
                        return timer;
                      };
                      window.finishSeen = id => {
                        const timer = state.unreadSeenDeferredTimers.get(id);
                        clearTimeout(timer);
                        pending.get(timer)();
                      };
                    }"""
                )
                tile = self.page.locator(f'.card[data-card-id="{card_id}"]')
                tile.evaluate("element => element.click()")
                self.page.wait_for_function(
                    "id => state.activeCardIsFull && state.unreadSeenDeferredTimers.has(id)",
                    arg=card_id,
                )
                shown = self.page.evaluate("state.activeCard.updated_at")
                self.page.locator("#cardModalCloseButtonTop").click()
                self.assertIsNone(self.page.evaluate("state.activeCard"))
                if changed:
                    self.runtime.service.update_card(
                        {"card_id": card_id, "title": "New unseen revision", "source": "mcp"}
                    )
                    self.page.evaluate("refreshSnapshot(true)")
                    observed = self.page.evaluate("id => snapshotCardById(id).updated_at", card_id)
                    self.assertNotEqual(observed, shown)
                before = self.writes.count("mark_card_seen")
                self.page.evaluate("id => window.finishSeen(id)", card_id)
                self.page.wait_for_function(
                    "id => !state.unreadSeenDeferredTimers.has(id) && !state.unreadSeenInFlight.has(id)",
                    arg=card_id,
                )
                self.assertEqual(self.stored_card(card_id)["is_unread"], changed)
                self.assertEqual(self.writes.count("mark_card_seen") - before, int(not changed))
                self.assertEqual(tile.locator(".card__unread-badge").count(), int(changed))

    def test_opening_new_card_acknowledges_seen_once_and_survives_reload(self) -> None:
        card_id = self.create_card("Unread opening must be durable", source="mcp")
        self.load_board()
        card = self.page.locator(f'.card[data-card-id="{card_id}"]')
        with self.page.expect_response("**/api/mark_card_seen") as read:
            card.click()
        self.assertTrue(read.value.json()["data"]["meta"]["changed"])
        self.page.wait_for_function(
            "id => state.activeCardIsFull && !state.unreadSeenInFlight.has(id)", arg=card_id
        )
        self.assertFalse(self.stored_card(card_id)["is_unread"])

        self.page.locator("#cardModalCloseButtonTop").click()
        with self.page.expect_response("**/api/open_card"):
            card.click()
        self.assertEqual(self.writes.count("mark_card_seen"), 1)

        self.load_board()
        self.assertEqual(card.locator(".card__unread-badge").count(), 0)

    def hold_order_open(self, card_id):
        self.load_board()
        self.open_card(card_id)
        return self.hold_order_request("get_repair_order", "#repairOrderButton")

    def test_opening_an_order_waits_for_its_card_revision_before_marking_seen(self) -> None:
        card_id = self.create_card("Synthetic order and badge", source="mcp")
        route = self.hold_order_open(card_id)
        old_revision = self.page.evaluate("state.activeCard.updated_at")
        order = route.fetch(timeout=5000)
        self.assertEqual(order.status, 200)
        revision = order.json()["data"]["card"]["updated_at"]
        self.assertNotEqual(revision, old_revision)
        # Simulate the card-open timer expiring before this response reaches the editor.
        with self.page.expect_response("**/api/mark_card_seen", timeout=5000) as seen:
            self.page.evaluate("id => markCardSeen(id, {force:true})", card_id)
            route.fulfill(response=order)
        self.assertEqual(seen.value.status, 200)
        self.assertEqual(seen.value.request.post_data_json["expected_updated_at"], revision)
        self.page.wait_for_function(
            "id => !state.unreadSeenInFlight.has(id) && !state.unreadSeenDeferredTimers.has(id)",
            arg=card_id,
        )
        self.assertEqual(self.writes.count("mark_card_seen"), 1)
        self.assertFalse(self.stored_card(card_id)["is_unread"])

    def test_slow_order_delays_only_its_badge_and_failed_open_releases_it(self) -> None:
        card_id = self.create_card("Synthetic blocked order", source="mcp")
        other = self.create_card("Synthetic unrelated card", source="mcp")
        route = self.hold_order_open(card_id)
        self.page.evaluate("id => markCardSeen(id, {force:true})", card_id)
        self.assertTrue(self.page.evaluate("id => state.unreadSeenDeferredTimers.has(id)", card_id))
        self.page.evaluate("id => markCardSeen(id)", other)
        self.assertEqual(self.writes.count("mark_card_seen"), 1)
        self.assertFalse(self.stored_card(other)["is_unread"])
        self.assertTrue(self.stored_card(card_id)["is_unread"])
        with self.page.expect_response("**/api/mark_card_seen", timeout=5000) as seen:
            route.fulfill(status=503, json={"ok": False, "error": {"message": "SYNTHETIC"}})
        self.assertEqual(seen.value.status, 200)
        self.assertEqual(seen.value.request.post_data_json["card_id"], card_id)
        self.assertEqual(self.writes.count("mark_card_seen"), 2)
        self.assertFalse(self.stored_card(card_id)["is_unread"])

    def hold_order_save(self, card_id):
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#repairOrderButton").click()
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderOpenRequest")
        self.page.locator("#repairOrderAddWorkRowButton").click()
        row = self.page.locator("#repairOrderWorksBody tr[data-repair-order-row]").last
        for key, value in (("name", "Synthetic work"), ("quantity", "1"), ("price", "30")):
            row.locator(f'[data-repair-order-cell="{key}"]').fill(value)
        return self.hold_order_request("update_repair_order", "#repairOrderSaveButton")

    def test_order_save_cannot_send_a_receipt_for_the_old_card(self) -> None:
        card_id = self.create_card("Synthetic concurrent order", source="mcp")
        route = self.hold_order_save(card_id)
        before = self.page.evaluate("state.activeCard.updated_at")
        saved = route.fetch(timeout=5000)
        self.assertEqual(saved.status, 200)
        revision = saved.json()["data"]["card"]["updated_at"]
        self.assertNotEqual(revision, before)
        self.page.evaluate(
            "([id, rev]) => markCardSeen(id, {force:true, expectedUpdatedAt:rev})",
            [card_id, before],
        )
        try:
            self.assertNotIn("mark_card_seen", self.writes)
            self.assertTrue(
                self.page.evaluate("id => state.unreadSeenDeferredTimers.has(id)", card_id)
            )
        finally:
            route.fulfill(response=saved)
        self.page.wait_for_function(
            "id => !state.repairOrderMutationRequest && !state.unreadSeenInFlight.has(id)"
            " && !state.unreadSeenDeferredTimers.has(id)",
            arg=card_id,
        )
        self.assertEqual(self.page.evaluate("state.activeCard.updated_at"), revision)
        self.assertNotIn("mark_card_seen", self.writes)
        self.assertFalse(self.stored_card(card_id)["is_unread"])

    def test_rejected_order_save_releases_its_own_badge(self) -> None:
        card_id = self.create_card("Synthetic rejected order", source="mcp")
        self.runtime.service.get_repair_order({"card_id": card_id, "create_if_missing": True})
        self.runtime.service.update_card(
            {"card_id": card_id, "title": "Changed before opening", "source": "mcp"}
        )
        other = self.create_card("Synthetic separate card", source="mcp")
        route = self.hold_order_save(card_id)
        revision = self.page.evaluate("state.activeCard.updated_at")
        self.page.evaluate("id => markCardSeen(id, {force:true})", card_id)
        self.page.evaluate("id => markCardSeen(id)", other)
        self.assertEqual(self.writes.count("mark_card_seen"), 1)
        self.assertFalse(self.stored_card(other)["is_unread"])
        self.assertTrue(self.stored_card(card_id)["is_unread"])
        with self.page.expect_response("**/api/mark_card_seen", timeout=5000) as seen:
            route.fulfill(status=400, json={"ok": False, "error": {"message": "SYNTHETIC"}})
        self.assertEqual(seen.value.status, 200)
        self.assertEqual(seen.value.request.post_data_json["expected_updated_at"], revision)
        self.assertEqual(self.writes.count("mark_card_seen"), 2)
        self.assertFalse(self.stored_card(card_id)["is_unread"])

    def test_opening_mobile_card_acknowledges_seen_once(self) -> None:
        card_id = self.create_card("Unread mobile opening must be durable", source="mcp")
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        card = self.page.locator(f'[data-mobile-card-id="{card_id}"]')
        with self.page.expect_response("**/api/mark_card_seen") as read:
            card.click()
        self.assertTrue(read.value.json()["data"]["meta"]["changed"])
        self.assertFalse(self.stored_card(card_id)["is_unread"])

        self.page.locator("#mobileCardBackButton").click()
        with self.page.expect_response("**/api/open_card"):
            card.click()
        self.assertEqual(self.writes.count("mark_card_seen"), 1)

    def test_deferred_open_deduplicates_only_a_confirmed_visible_revision(self) -> None:
        pattern = "**/api/mark_card_seen"
        for scenario, expected_requests in (
            ("confirmed", 1),
            ("committed_with_lost_response", 1),
            ("failed_before_commit", 2),
            ("newer_open_revision", 2),
        ):
            with self.subTest(scenario=scenario):
                self.page.mouse.move(0, 0)
                card_id = self.create_card(f"Synthetic seen overlap {scenario}", source="mcp")
                self.load_board()
                requests = []
                held = []

                def intercept(route):
                    requests.append(route.request)
                    if len(requests) == 1:
                        held.append(route)
                    else:
                        route.continue_()

                self.page.route(pattern, intercept)
                try:
                    card = self.page.locator(f'.card[data-card-id="{card_id}"]')
                    card.hover()
                    deadline = time.monotonic() + 5
                    while not held and time.monotonic() < deadline:
                        self.page.wait_for_timeout(20)
                    self.assertEqual(len(held), 1)

                    response = None
                    if scenario in {"committed_with_lost_response", "newer_open_revision"}:
                        response = held[0].fetch(timeout=5000)
                        self.assertTrue(response.json()["data"]["meta"]["changed"])
                    if scenario == "newer_open_revision":
                        self.runtime.service.update_card(
                            {"card_id": card_id, "title": "New external revision", "source": "mcp"}
                        )

                    card.click()
                    self.page.wait_for_function(
                        "id => state.activeCardIsFull && state.unreadSeenDeferredTimers.has(id)",
                        arg=card_id,
                    )
                    route = held.pop()
                    if scenario in {"committed_with_lost_response", "failed_before_commit"}:
                        route.abort("failed")
                    elif response is not None:
                        route.fulfill(response=response)
                    else:
                        route.continue_()
                    self.page.wait_for_function(
                        "id => !state.unreadSeenInFlight.has(id) && !state.unreadSeenDeferredTimers.has(id)",
                        arg=card_id,
                    )
                    self.assertEqual(len(requests), expected_requests)
                    stored_card = self.stored_card(card_id)
                    self.assertFalse(stored_card["is_unread"] or stored_card["has_unseen_update"])
                finally:
                    for route in held:
                        route.abort("failed")
                    self.page.unroute(pattern, intercept)

    def test_failed_mark_seen_restores_new_badge_from_server(self) -> None:
        card_id = self.create_card("Unread with failed acknowledgement", source="mcp")
        self.load_board()
        selector = f'.card[data-card-id="{card_id}"] .card__unread-badge'
        self.assertEqual(self.page.locator(selector).count(), 1)
        self.page.route(
            "**/api/mark_card_seen",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"code": "test_failure", "message": "Test unavailable"}}
                ),
            ),
        )
        self.page.evaluate("id => markCardSeen(id)", card_id)
        self.assertEqual(self.page.locator(selector).count(), 1)
        self.assertTrue(self.stored_card(card_id)["is_unread"])

    def test_late_seen_reply_cannot_replace_newer_saved_card(self) -> None:
        card_id = self.create_card("Before old seen reply")
        self.load_board()
        held = []
        pending_routes = []
        self.addCleanup(lambda: [route.abort("failed") for route in pending_routes])

        def hold_seen(route):
            pending_routes.append(route)
            held.append((route, route.fetch(timeout=5000)))

        self.page.route("**/api/mark_card_seen", hold_seen)
        self.page.evaluate("id => { void markCardSeen(id, {force:true}); }", card_id)
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Saved after old seen request")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        route, response = held.pop()
        route.fulfill(response=response)
        pending_routes.remove(route)
        self.page.wait_for_function("id => !state.unreadSeenInFlight.has(id)", arg=card_id)
        self.assertEqual(
            self.page.evaluate("id => snapshotCardById(id).title", card_id),
            "Saved after old seen request",
        )
        self.assertEqual(self.stored_card(card_id)["title"], "Saved after old seen request")
