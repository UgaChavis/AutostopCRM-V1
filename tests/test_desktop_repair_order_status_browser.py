"""A status change refreshes the orders list only when it is open."""

from tests.browser_ui_support import UiBrowserTestCase


class DesktopRepairOrderStatusBrowserTests(UiBrowserTestCase):
    def setUp(self):
        super().setUp()
        self.card = self.create_card("SYNTHETIC STATUS")
        self.runtime.service.get_repair_order({"card_id": self.card, "create_if_missing": True})
        self.load_board()
        self.row = self.page.locator(
            f'#repairOrdersList [data-open-repair-order-card="{self.card}"]'
        )
        self.loads = []
        self.page.on(
            "request",
            lambda request: (
                self.loads.append(request.url)
                if "/api/list_repair_orders?" in request.url
                else None
            ),
        )

    def change_status(self, status, expected_http=200):
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        action = "set_repair_order_status" if status == "closed" else "reopen_repair_order"
        with self.page.expect_response("**/api/" + action) as response:
            self.page.locator("#repairOrderCloseButton").click()
        self.assertEqual(response.value.status, expected_http)
        self.page.wait_for_function("!state.repairOrderMutationRequest")
        self.assertEqual(self.stored_card(self.card)["repair_order"]["status"], status)
        self.assertEqual(self.page.evaluate("state.activeCard.repair_order.status"), status)
        self.assertEqual(self.writes.count(action), 1)

    def test_card_does_not_fetch_hidden_list_on_close_or_reopen(self):
        self.open_card(self.card)
        self.page.click("#repairOrderButton")
        self.change_status("closed")
        self.assertEqual(self.loads, [])
        answers = iter(["other", "SYNTHETIC CORRECTION"])
        self.page.on(
            "dialog",
            lambda dialog: (
                dialog.accept(next(answers)) if dialog.type == "prompt" else dialog.accept()
            ),
        )

        def lose_reply(route):
            self.assertEqual(route.fetch().status, 200)
            route.fulfill(status=503, json={"ok": False, "error": {"message": "SYNTHETIC"}})

        self.page.route("**/api/reopen_repair_order", lose_reply)
        with self.page.expect_request("**/api/get_repair_order") as verification:
            self.change_status("open", expected_http=503)
        self.assertEqual(verification.value.post_data_json["card_id"], self.card)
        self.assertFalse(verification.value.post_data_json["create_if_missing"])
        self.assertIn(
            "подтвержден повторным чтением", self.page.locator("#statusLine").inner_text()
        )
        self.assertEqual(self.loads, [])
        self.page.locator('#repairOrderModal [data-close="repair-order"]').click()
        self.page.evaluate("closeCardModal()")
        self.page.click("#repairOrdersButton")
        self.row.wait_for()
        self.assertEqual(len(self.loads), 1)

    def test_order_closed_from_open_list_disappears_from_that_list(self):
        self.page.click("#repairOrdersButton")
        self.row.click()
        self.loads.clear()
        self.change_status("closed")
        self.assertTrue(self.loads)
        self.page.locator('#repairOrderModal [data-close="repair-order"]').click()
        self.assertTrue(self.page.locator("#repairOrdersModal").is_visible())
        self.assertEqual(self.row.count(), 0)
        self.page.click("#repairOrdersClosedTab")
        self.row.wait_for()

    def test_reopen_uses_only_a_complete_preview_for_this_order(self):
        self.open_card(self.card)
        self.page.click("#repairOrderButton")
        self.change_status("closed")
        dialogs = []

        def cancel(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.on("dialog", cancel)
        route = "**/api/preview_repair_order_reopen"
        preview = {"card_id": self.card}
        self.page.route(route, lambda request: request.fulfill(json={"ok": True, "data": preview}))

        def preview_reopen():
            with self.page.expect_response(route):
                self.page.locator("#repairOrderCloseButton").click()
            self.page.wait_for_function("!state.repairOrderMutationRequest")
            self.assertNotIn("reopen_repair_order", self.writes)
            self.assertEqual(self.page.evaluate("state.activeCard.repair_order.status"), "closed")

        for invalid in (
            {},
            {"card_id": "OTHER", "payroll_reversals": []},
            {"payroll_reversals": [{}]},
            {"payroll_reversals": [{"amount_minor": -1}]},
            {"payroll_reversals": [{"amount_minor": "100"}]},
            {"payroll_reversals": [{"amount_minor": 0.5}]},
            {"payroll_reversals": [{"amount_minor": 2**53 - 1}, {"amount_minor": 1}]},
        ):
            preview = {"card_id": self.card, **invalid}
            preview_reopen()
            self.assertEqual(dialogs, [])
            self.assertIn("сторно", self.page.locator("#statusLine").inner_text().lower())

        preview = {"card_id": self.card, "payroll_reversals": []}
        preview_reopen()
        self.assertIn(" 0 ₽", dialogs.pop())
        preview["payroll_reversals"] = [{"amount_minor": 50000}, {"amount_minor": 1}]
        preview_reopen()
        self.assertIn("500,01 ₽", dialogs.pop())

    def test_other_operators_correction_does_not_confirm_ours(self):
        self.open_card(self.card)
        self.page.click("#repairOrderButton")
        self.change_status("closed")
        answers = iter(("other", "SYNTHETIC OUR CHANGE"))
        self.page.on(
            "dialog",
            lambda dialog: (
                dialog.accept(next(answers)) if dialog.type == "prompt" else dialog.accept()
            ),
        )

        def other_operator(route):
            self.runtime.service.reopen_repair_order(
                {
                    **route.request.post_data_json,
                    "reason_note": "SYNTHETIC OTHER CHANGE",
                    "idempotency_key": "another-request",
                    "actor_name": "OTHER",
                }
            )
            response = route.fetch()
            self.assertEqual(response.status, 409)
            route.fulfill(response=response)

        self.page.route("**/api/reopen_repair_order", other_operator)
        with self.page.expect_request("**/api/get_repair_order") as readback:
            self.page.click("#repairOrderCloseButton")
        self.page.wait_for_function("!state.repairOrderMutationRequest")
        self.assertFalse(readback.value.post_data_json["create_if_missing"])
        self.assertEqual(self.writes.count("reopen_repair_order"), 1)
        self.assertEqual(self.page.evaluate("state.activeCard.id"), self.card)
        self.assertTrue(self.page.evaluate("repairOrderWriteNeedsVerification()"))
        self.assertTrue(self.page.locator("#repairOrderCloseButton").is_disabled())
        self.assertIn("не подтверждено", self.page.locator("#statusLine").inner_text().lower())
        correction = self.stored_card(self.card)["repair_order"]["active_correction"]
        self.assertEqual(correction["reason_note"], "SYNTHETIC OTHER CHANGE")

    def test_close_requires_a_matching_status_reply_or_readback(self):
        self.open_card(self.card)
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        before = self.writes.count("get_repair_order")

        def mismatch(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            payload = response.json()
            payload["data"]["card"]["repair_order"]["status"] = "open"
            route.fulfill(json=payload)

        self.page.route("**/api/set_repair_order_status", mismatch)
        self.change_status("closed")
        self.assertEqual(self.writes.count("get_repair_order"), before + 1)
        self.assertFalse(self.page.evaluate("repairOrderWriteNeedsVerification()"))
        self.assertIn("подтвержден", self.page.locator("#statusLine").inner_text().lower())

    def test_empty_close_reply_does_not_claim_the_order_is_closed(self):
        self.open_card(self.card)
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        before = self.writes.count("get_repair_order")
        self.page.route(
            "**/api/set_repair_order_status",
            lambda route: route.fulfill(json={"ok": True, "data": {}}),
        )
        with self.page.expect_response("**/api/set_repair_order_status"):
            self.page.click("#repairOrderCloseButton")
        self.page.wait_for_function("!state.repairOrderMutationRequest")
        self.assertEqual(self.writes.count("get_repair_order"), before + 1)
        self.assertEqual(self.writes.count("set_repair_order_status"), 1)
        self.assertEqual(self.stored_card(self.card)["repair_order"]["status"], "open")
        self.assertEqual(self.page.evaluate("state.activeCard.repair_order.status"), "open")
        self.assertIn("не подтверждено", self.page.locator("#statusLine").inner_text().lower())
