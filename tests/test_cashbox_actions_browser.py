"""Cash UI recovery on synthetic ledgers, with native business services unchanged."""

from __future__ import annotations

import json
import time
from decimal import Decimal

from tests.browser_ui_support import UiBrowserTestCase


class CashboxActionsBrowserTests(UiBrowserTestCase):
    def test_unavailable_notification_keeps_known_indicator_when_cashboxes_open(self) -> None:
        self.load_board()
        self.page.wait_for_function(
            "!state.cashboxNotificationRefreshPromise && !state.cashboxNotificationSeenPromise"
        )
        self.page.evaluate(
            """applyCashboxNotification({
                initialized: true, has_unread: true, unread_count: 2, tone: 'income',
            });"""
        )
        self.writes.clear()

        def with_unavailable_notification(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["notification"] = None
            payload["data"]["meta"]["notification_unavailable"] = True
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/get_cashbox?view=workspace**", with_unavailable_notification)
        button = self.page.locator("#cashboxesButton")
        button.click()
        self.page.locator("#cashboxesList [data-cashbox-id]").first.wait_for()
        self.page.wait_for_function("!state.cashboxesLoadController")
        self.assertEqual(button.get_attribute("data-cashbox-notification-tone"), "income")
        self.assertNotIn("mark_cashbox_notifications_seen", self.writes)

    def test_cashbox_ack_waits_until_movements_are_visible_on_desktop_and_mobile(self) -> None:
        detail_path = "**/api/get_cashbox?**"
        ack_path = "**/api/mark_cashbox_notifications_seen"
        box_id = self.runtime.cashbox_id
        for mobile in (False, True):
            with self.subTest(mobile=mobile):
                if mobile:
                    self.page.set_viewport_size({"width": 390, "height": 844})
                self.runtime.service.mark_cashbox_notifications_seen({"actor_name": "admin"})
                self.load_board()
                note = f"Synthetic notification for {'mobile' if mobile else 'desktop'}"
                movement = self.runtime.service.create_cash_transaction(
                    {
                        "cashbox_id": box_id,
                        "direction": "income",
                        "amount": "1",
                        "note": note,
                        "actor_name": "OTHER",
                    }
                )["transaction"]
                held_detail = []
                held_ack = []
                self.page.route(detail_path, lambda route: held_detail.append(route))
                self.page.route(ack_path, lambda route: held_ack.append(route))
                button = '[data-mobile-view="cashboxes"]' if mobile else "#cashboxesButton"
                self.page.locator(button).click()
                self.await_held_request(held_detail)
                self.assertEqual(held_ack, [])
                held_detail.pop().continue_()
                self.await_held_request(held_ack)
                selector = "#mobileCashboxDetail" if mobile else "#cashboxTransactions"
                row = self.page.locator(
                    f'{selector} [data-cashbox-notification-transaction-id="{movement["id"]}"]'
                )
                self.assertTrue(row.is_visible())
                self.assertIn(note, row.inner_text())
                ack = held_ack.pop()
                self.assertEqual(
                    ack.request.post_data_json["through_transaction_id"], movement["id"]
                )

                newer = self.runtime.service.create_cash_transaction(
                    {
                        "cashbox_id": box_id,
                        "direction": "income",
                        "amount": "2",
                        "actor_name": "OTHER",
                    }
                )["transaction"]
                ack.continue_()
                self.page.wait_for_function("!state.cashboxNotificationSeenPromise")
                self.assertEqual(
                    self.page.evaluate(
                        "state.cashboxNotification.unread_transactions.map(item => item.transaction_id)"
                    ),
                    [newer["id"]],
                )
                self.page.unroute(detail_path)
                self.page.unroute(ack_path)

    def test_module_timeout_restores_controls_and_late_load_cannot_send_money(self) -> None:
        self.context.add_init_script(
            "const schedule = window.setTimeout; window.setTimeout = (fn, ms, ...args) => schedule(fn, ms === 15000 ? 150 : ms, ...args);"
        )
        self.open_cashbox()
        self.page.locator("#cashboxAmountInput").fill("17.35")
        path = self.page.evaluate("BOARD_MODULE_MANIFEST.cashbox_ops")
        held = []
        self.page.route("**" + path, lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.await_held_request(held)
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertFalse(self.page.locator("#cashboxAmountInput").is_disabled())
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        held.pop().continue_()
        self.page.wait_for_timeout(100)
        self.assertEqual(self.writes.count("create_cash_transaction"), 0)
        self.page.unroute("**" + path)
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)

    def test_write_deadline_restores_the_owned_draft_without_a_blind_repeat(self) -> None:
        self.context.add_init_script(
            "const schedule = window.setTimeout; window.setTimeout = (fn, ms, ...args) => schedule(fn, ms === 90000 ? 150 : ms, ...args);"
        )
        cashbox_id = self.open_cashbox()
        self.fill_transaction()
        held = []

        def release_mock_requests():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release_mock_requests)
        self.page.route("**/api/create_cash_transaction", lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.await_held_request(held)
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.assertFalse(self.page.locator("#cashboxNoteInput").is_disabled())
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count)
        release_mock_requests()

    def open_cancellation(self) -> str:
        cashbox_id = self.runtime.cashbox_id
        transaction = self.runtime.service.create_cash_transaction(
            {
                "cashbox_id": cashbox_id,
                "amount": "17.35",
                "direction": "income",
                "note": "Synthetic cancellation target",
            }
        )["transaction"]
        self.open_cashbox()
        button = self.page.locator(f'[data-cashbox-transaction-cancel="{transaction["id"]}"]')
        self.assertEqual(button.get_attribute("title"), "Отменить платеж")
        self.assertEqual(button.get_attribute("aria-label"), "Отменить платеж")
        button.click()
        self.page.locator("#cashboxCancelPopover:not([hidden])").wait_for()
        self.page.locator("#cashboxCancelReasonInput").fill("Synthetic cancellation reason")
        return transaction["id"]

    def open_transfer_cancellation(self, *, incoming=False, older=False) -> dict:
        primary = self.runtime.cashbox_id
        other = next(
            box["id"]
            for box in self.runtime.service.list_cashboxes()["cashboxes"]
            if box["id"] != primary
        )
        transfer = self.runtime.service.create_cashbox_transfer(
            {
                "from_cashbox_id": other if incoming else primary,
                "to_cashbox_id": primary if incoming else other,
                "amount": "17.35",
                "note": "Synthetic transfer to cancel",
            }
        )
        tx = transfer["target_transaction" if incoming else "source_transaction"]
        if older:
            # Use the seeded ledger's second page. After reversal the UI reloads page one.
            stamp = self.cashbox(primary)["transactions"][120]["created_at"]
            snapshot = self.runtime.state_store.read_bundle()
            for row in snapshot["cash_transactions"]:
                if row.transfer_group_id == tx["transfer_group_id"]:
                    row.created_at = stamp
            self.runtime.state_store.write_bundle(**snapshot)
        self.open_cashbox()
        button = self.page.locator(f'[data-cashbox-transaction-cancel="{tx["id"]}"]')
        if older:
            self.assertEqual(button.count(), 0)
            self.page.locator("[data-cashbox-transactions-load-more]").click()
            button.wait_for()
        self.assertEqual(button.get_attribute("title"), "Отменить перемещение")
        self.assertEqual(button.get_attribute("aria-label"), "Отменить перемещение")
        button.click()
        self.page.locator("#cashboxCancelPopover:not([hidden])").wait_for()
        meta = self.page.locator("#cashboxCancelMeta").inner_text()
        self.assertIn("обе кассы", meta.lower())
        self.assertIn("17,35", meta)
        self.page.locator("#cashboxCancelReasonInput").fill("Synthetic paired cancellation")
        return transfer

    def test_transfer_cancellation_sends_both_revisions_and_rechecks_a_lost_reply(self) -> None:
        transfer = self.open_transfer_cancellation(incoming=True, older=True)
        posts = []
        reads = []

        def lose_reply(route):
            posts.append(route.request.post_data_json)
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.on(
            "request",
            lambda req: reads.append(req.url) if "/api/get_cashbox?" in req.url else None,
        )
        self.page.route("**/api/cancel_cash_transaction", lose_reply)
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertFalse(self.page.locator("#cashboxCancelPopover").is_visible())
        self.assertEqual(len(posts), 1)
        self.assertEqual(
            posts[0]["expected_cashbox_updated_at"], transfer["to_cashbox"]["updated_at"]
        )
        self.assertEqual(
            posts[0]["expected_related_cashbox_updated_at"], transfer["from_cashbox"]["updated_at"]
        )
        for side in ("source_transaction", "target_transaction"):
            tx = transfer[side]
            self.assertTrue(any(tx["id"] in url for url in reads))
            rows = self.cashbox(tx["cashbox_id"])["transactions"]
            self.assertEqual(
                [row["transaction_kind"] for row in rows if row["id"] == tx["id"]],
                ["cashbox_cancelled"],
            )
            self.assertEqual(sum(row["related_transaction_id"] == tx["id"] for row in rows), 1)

    def test_stale_transfer_cancellation_cannot_touch_either_cashbox(self) -> None:
        transfer = self.open_transfer_cancellation()
        self.runtime.service.create_cash_transaction(
            {"cashbox_id": transfer["to_cashbox"]["id"], "amount": "1", "direction": "income"}
        )
        ids = [transfer[name]["id"] for name in ("from_cashbox", "to_cashbox")]
        before = [self.cashbox(k)["transactions"] for k in ids]
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertEqual(self.writes.count("cancel_cash_transaction"), 1)
        self.assertIn(
            "изменилась", self.page.locator("#cashboxCancelFeedback").inner_text().lower()
        )
        self.assertEqual([self.cashbox(k)["transactions"] for k in ids], before)

    def test_unlinked_transfer_note_requires_review_instead_of_a_cancel_button(self) -> None:
        tx = self.runtime.service.create_cash_transaction(
            {
                "cashbox_id": self.runtime.cashbox_id,
                "direction": "income",
                "amount": "17.35",
                "note": "Перемещение из старой кассы",
            }
        )["transaction"]
        self.open_cashbox()
        row = self.page.locator(f'[data-cashbox-transaction-id="{tx["id"]}"]')
        self.assertIn("сверк", row.inner_text().lower())
        self.assertEqual(row.locator("[data-cashbox-transaction-cancel]").count(), 0)
        self.assertNotIn("cancel_cash_transaction", self.writes)

    def test_lost_cancellation_reply_closes_only_after_reading_the_known_target(self) -> None:
        transaction_id = self.open_cancellation()

        def lose_reply(route):
            self.assertTrue(route.request.post_data_json["expected_cashbox_updated_at"])
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.route("**/api/cancel_cash_transaction", lose_reply)
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertFalse(self.page.locator("#cashboxCancelPopover").is_visible())
        self.assertEqual(self.writes.count("cancel_cash_transaction"), 1)
        stored = self.cashbox(self.runtime.cashbox_id)["transactions"]
        original = next(item for item in stored if item["id"] == transaction_id)
        self.assertEqual(original["transaction_kind"], "cashbox_cancelled")
        self.assertEqual(
            sum(item.get("related_transaction_id") == transaction_id for item in stored), 1
        )

    def test_pending_cancellation_locks_reason_and_cannot_close_its_popover(self) -> None:
        self.open_cancellation()
        held = []
        self.page.route("**/api/cancel_cash_transaction", lambda route: held.append(route))
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.await_held_request(held)
        self.assertTrue(self.page.locator("#cashboxCancelReasonInput").is_disabled())
        self.assertFalse(self.page.evaluate("closeCashboxCancelPopover()"))
        self.assertTrue(self.page.locator("#cashboxCancelPopover").is_visible())
        held.pop().continue_()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertFalse(self.page.locator("#cashboxCancelPopover").is_visible())

    def test_rejected_cancellation_keeps_reason_and_restores_feedback_and_controls(self) -> None:
        self.open_cancellation()
        self.page.route(
            "**/api/cancel_cash_transaction",
            lambda route: route.fulfill(
                status=422,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"message": "Synthetic cancellation failure"}}
                ),
            ),
        )
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertTrue(self.page.locator("#cashboxCancelPopover").is_visible())
        self.assertEqual(
            self.page.locator("#cashboxCancelReasonInput").input_value(),
            "Synthetic cancellation reason",
        )
        self.assertFalse(self.page.locator("#cashboxCancelReasonInput").is_disabled())
        self.assertIn(
            "Synthetic cancellation failure",
            self.page.locator("#cashboxCancelFeedback").inner_text(),
        )
        self.page.unroute("**/api/cancel_cash_transaction")
        self.page.locator("#cashboxCancelConfirmButton").click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertFalse(self.page.locator("#cashboxCancelPopover").is_visible())

    def await_held_request(self, held):
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)

    def test_transfer_checks_the_typed_amount_and_previews_exact_kopecks(self) -> None:
        cashbox_id = self.open_transfer()
        field = self.page.locator("#cashboxTransferAmountInput")
        button = self.page.locator("#cashboxTransferConfirmButton")
        preview = self.page.locator("#cashboxTransferPreview")
        for invalid in ("1e3", "15руб", "12,345", "0.125", "1 23", "1.2.3", "0", "-4"):
            with self.subTest(invalid=invalid):
                field.fill(invalid)
                self.assertTrue(button.is_disabled())
                self.assertEqual(preview.locator("strong").count(), 0)
        self.assertNotIn("create_cashbox_transfer", self.writes)
        field.fill("1\u00a0234,56")
        self.assertTrue(button.is_enabled())
        rows = preview.locator(".cashbox-transfer-preview__row strong").all_text_contents()
        target_id = self.page.evaluate("state.cashboxTransferDraft.targetId")
        target_before = self.cashbox(target_id)["cashbox"]["statistics"]["balance_minor"]
        shown_minor = [
            Decimal("".join(text.removesuffix("₽").split()).replace(",", ".")) * 100
            for text in rows
        ]
        self.assertEqual(
            shown_minor,
            [
                self.balance_minor,
                self.balance_minor - 123456,
                target_before,
                target_before + 123456,
            ],
        )
        button.click()
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertEqual(self.writes.count("create_cashbox_transfer"), 1)
        box = self.cashbox(cashbox_id)
        self.assertEqual(box["cashbox"]["statistics"]["balance_minor"], self.balance_minor - 123456)
        self.assertEqual(
            self.cashbox(target_id)["cashbox"]["statistics"]["balance_minor"],
            target_before + 123456,
        )

    def test_invalid_income_and_expense_do_not_send_money_or_clear_draft(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()
        field = self.page.locator("#cashboxAmountInput")
        for button, invalid in (("Income", "1e3"), ("Expense", "1,005")):
            field.fill(invalid)
            self.page.locator(f"#cashbox{button}Button").click()
            self.finish_transaction()
            self.assertEqual(field.input_value(), invalid)
        self.assertNotIn("create_cash_transaction", self.writes)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count)
        field.fill("17,35")
        self.page.locator("#cashboxExpenseButton").click()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        box = self.cashbox(cashbox_id)
        self.assertEqual(box["cashbox"]["statistics"]["balance_minor"], self.balance_minor - 1735)

    def test_mobile_income_rejects_exponents_then_saves_an_ordinary_amount(self) -> None:
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="cashboxes"]').click()
        box_id = self.runtime.cashbox_id
        balance = self.cashbox(box_id)["cashbox"]["statistics"]["balance_minor"]
        self.page.locator(f'[data-mobile-cashbox-id="{box_id}"]').click()
        self.page.wait_for_function(
            "!state.cashboxesLoadController && state.activeCashbox?.cashbox?.updated_at"
        )
        self.page.locator("#mobileCashboxIncomeButton").click()
        field = self.page.locator("#mobileCashboxAmountInput")
        submit = self.page.locator("#mobileCashboxSubmitButton")
        field.fill("1e3")
        submit.click()
        self.page.wait_for_function("!els.mobileCashboxSubmitButton.disabled")
        self.assertNotIn("create_cash_transaction", self.writes)
        self.assertEqual(field.input_value(), "1e3")
        field.fill("1\u202f234,56")
        submit.click()
        self.page.wait_for_function("!state.cashboxMoneyRequest && !state.mobileCashboxAction")
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        box = self.cashbox(box_id)
        self.assertEqual(box["cashbox"]["statistics"]["balance_minor"], balance + 123456)

    def test_income_id_alone_does_not_confirm_a_missing_movement(self) -> None:
        box = self.open_cashbox()
        self.fill_transaction()
        path = "**/api/create_cash_transaction"
        self.page.route(
            path,
            lambda route: route.fulfill(
                status=200, json={"ok": True, "data": {"transaction": {"id": "other"}}}
            ),
        )
        self.page.click("#cashboxIncomeButton")
        self.finish_transaction()
        self.assertEqual(self.page.input_value("#cashboxAmountInput"), "17.35")
        self.assertEqual(len(self.cashbox(box)["transactions"]), self.transaction_count)
        self.page.unroute(path)
        self.page.click("#cashboxIncomeButton")
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 2)
        self.assertEqual(len(self.cashbox(box)["transactions"]), self.transaction_count + 1)
        self.assertEqual(self.page.input_value("#cashboxAmountInput"), "")

    def test_wrong_expense_amount_does_not_confirm_or_repeat_a_committed_movement(
        self,
    ) -> None:
        box = self.open_cashbox()
        self.fill_transaction()

        def wrong_amount(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["transaction"]["amount_minor"] += 1
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/create_cash_transaction", wrong_amount)
        for _ in range(2):
            self.page.click("#cashboxExpenseButton")
            self.finish_transaction()
            self.assertEqual(self.page.input_value("#cashboxAmountInput"), "17.35")
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(len(self.cashbox(box)["transactions"]), self.transaction_count + 1)

    def test_unpaired_transfer_receipt_preserves_draft_without_reposting(self) -> None:
        box = self.open_transfer()

        def wrong_peer(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["target_transaction"]["related_transaction_id"] = "different"
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/create_cashbox_transfer", wrong_peer)
        for _ in range(2):
            self.page.click("#cashboxTransferConfirmButton")
            self.page.wait_for_function("!state.cashboxMoneyRequest")
            self.assertTrue(self.page.is_visible("#cashboxTransferModal"))
            self.assertEqual(self.page.input_value("#cashboxTransferAmountInput"), "17.35")
        self.assertEqual(self.writes.count("create_cashbox_transfer"), 1)
        self.assertEqual(len(self.cashbox(box)["transactions"]), self.transaction_count + 1)

    def test_mobile_receipt_from_another_cashbox_keeps_input(self) -> None:
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="cashboxes"]').click()
        box = self.runtime.cashbox_id
        before = len(self.cashbox(box)["transactions"])
        self.page.locator(f'[data-mobile-cashbox-id="{box}"]').click()
        self.page.wait_for_function(
            "!state.cashboxesLoadController && state.activeCashbox?.cashbox?.updated_at"
        )
        self.page.click("#mobileCashboxIncomeButton")
        self.page.fill("#mobileCashboxAmountInput", "17.35")

        def wrong_box(route):
            response = route.fetch()
            payload = response.json()
            payload["data"]["transaction"]["cashbox_id"] = "another"
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/create_cash_transaction", wrong_box)
        self.page.click("#mobileCashboxSubmitButton")
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertTrue(self.page.is_visible("#mobileCashboxSubmitButton"))
        self.assertEqual(self.page.input_value("#mobileCashboxAmountInput"), "17.35")
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(len(self.cashbox(box)["transactions"]), before + 1)

    def test_uncommitted_income_retry_keeps_the_original_native_revision_guard(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()
        lost_bodies = []

        def fail_before_server(route):
            lost_bodies.append(route.request.post_data_json)
            route.abort("failed")

        self.page.route("**/api/create_cash_transaction", fail_before_server)
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count)
        self.page.unroute("**/api/create_cash_transaction")
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 2)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)
        late = self.context.request.post(
            self.runtime.base_url + "/api/create_cash_transaction",
            headers={"X-Operator-Session": self.session_token},
            data=lost_bodies[0],
        )
        self.assertEqual(late.status, 409)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)

    def test_cold_money_module_locks_fields_until_its_confirmed_action(self) -> None:
        self.open_cashbox()
        self.page.locator("#cashboxAmountInput").fill("17.35")
        module_path = self.page.evaluate("BOARD_MODULE_MANIFEST.cashbox_ops")
        held = []
        self.page.route("**" + module_path, lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.page.wait_for_timeout(60)
        self.assertEqual(len(held), 1)
        self.assertTrue(self.page.locator("#cashboxAmountInput").is_disabled())
        self.assertTrue(self.page.locator("#cashboxIncomeButton").is_disabled())
        held.pop().continue_()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "")

    def test_pending_income_keeps_its_parent_modal_open(self) -> None:
        self.open_cashbox()
        self.fill_transaction()
        held = []
        self.page.route("**/api/create_cash_transaction", lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.await_held_request(held)
        self.assertFalse(self.page.evaluate("closeNamedModal('cashboxes')"))
        self.assertTrue(self.page.locator("#cashboxesModal.is-open").is_visible())
        held.pop().continue_()
        self.finish_transaction()

    def test_native_version_conflict_retains_draft_and_releases_controls(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()
        external = self.runtime.service.create_cash_transaction(
            {
                "cashbox_id": cashbox_id,
                "amount": "3.21",
                "direction": "income",
                "note": "Synthetic second operator",
            }
        )
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.assertFalse(self.page.locator("#cashboxNoteInput").is_disabled())
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)
        self.assertTrue(external["transaction"]["id"])

    def test_native_error_preserves_draft_and_allows_a_confirmed_retry(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()
        self.page.route(
            "**/api/create_cash_transaction",
            lambda route: route.fulfill(
                status=422,
                content_type="application/json",
                body=json.dumps(
                    {
                        "ok": False,
                        "error": {
                            "code": "validation_error",
                            "message": "Synthetic validation failure",
                        },
                    }
                ),
            ),
        )
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count)
        self.page.unroute("**/api/create_cash_transaction")
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "")

    def test_mobile_lost_income_reply_does_not_repeat_the_write(self) -> None:
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="cashboxes"]').click()
        cashbox_id = self.runtime.cashbox_id
        before = len(self.cashbox(cashbox_id)["transactions"])
        self.page.locator(f'[data-mobile-cashbox-id="{cashbox_id}"]').click()
        self.page.wait_for_function(
            "!state.cashboxesLoadController && state.activeCashbox?.cashbox?.updated_at"
        )
        self.page.locator("#mobileCashboxIncomeButton").click()
        self.page.locator("#mobileCashboxAmountInput").fill("17.35")
        self.page.locator("#mobileCashboxNoteInput").fill("Synthetic mobile income")

        def lose_reply(route):
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.route("**/api/create_cash_transaction", lose_reply)
        self.page.locator("#mobileCashboxSubmitButton").click()
        self.page.wait_for_function("!els.mobileCashboxSubmitButton.disabled")
        self.page.locator("#mobileCashboxSubmitButton").click()
        self.page.wait_for_function("!els.mobileCashboxSubmitButton.disabled")
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), before + 1)
        self.assertEqual(self.page.locator("#mobileCashboxAmountInput").input_value(), "17.35")

    def open_cashbox(self) -> str:
        cashbox_id = self.runtime.cashbox_id
        before = self.cashbox(cashbox_id)
        self.transaction_count = len(before["transactions"])
        self.balance_minor = before["cashbox"]["statistics"]["balance_minor"]
        self.load_board()
        self.page.locator("#cashboxesButton").click()
        self.page.locator("#cashboxesModal.is-open").wait_for()
        self.page.locator(f'#cashboxesList [data-cashbox-id="{cashbox_id}"]').click()
        self.page.wait_for_function(
            "id => state.activeCashbox?.cashbox?.id === id && !state.cashboxesLoadController",
            arg=cashbox_id,
        )
        return cashbox_id

    def fill_transaction(self) -> None:
        self.page.locator("#cashboxAmountInput").fill("17.35")
        self.page.locator("#cashboxNoteInput").fill("Synthetic UI transaction")

    def finish_transaction(self) -> None:
        self.page.wait_for_function("!els.cashboxIncomeButton.disabled")

    def cashbox(self, cashbox_id: str) -> dict:
        return self.runtime.service.get_cashbox({"cashbox_id": cashbox_id})

    def test_timeout_then_conflict_cannot_post_the_same_income_twice(self) -> None:
        box = self.open_cashbox()
        self.fill_transaction()

        def timeout_after_posting(route):
            self.assertEqual(route.fetch().status, 200)
            route.fulfill(
                status=408,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"code": "timeout", "message": "Synthetic timeout"}}
                ),
            )

        self.page.route("**/api/create_cash_transaction", timeout_after_posting, times=1)
        for _ in range(3):
            self.page.locator("#cashboxIncomeButton").click()
            self.finish_transaction()
        result = self.cashbox(box)
        self.assertEqual(len(result["transactions"]), self.transaction_count + 1)
        self.assertEqual(
            result["cashbox"]["statistics"]["balance_minor"], self.balance_minor + 1735
        )
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(self.page.input_value("#cashboxAmountInput"), "17.35")

    def test_lost_committed_income_reply_cannot_create_a_second_receipt(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()

        def lose_reply(route):
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.route("**/api/create_cash_transaction", lose_reply)
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        stored = self.cashbox(cashbox_id)
        self.assertEqual(len(stored["transactions"]), self.transaction_count + 1)
        self.assertEqual(
            stored["cashbox"]["statistics"]["balance_minor"], self.balance_minor + 1735
        )

    def test_pending_income_freezes_inputs_and_survives_background_render(self) -> None:
        self.open_cashbox()
        self.fill_transaction()
        held = []
        self.page.route("**/api/create_cash_transaction", lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.await_held_request(held)
        self.assertTrue(self.page.locator("#cashboxAmountInput").is_disabled())
        self.assertTrue(self.page.locator("#cashboxNoteInput").is_disabled())
        self.page.evaluate("renderCashboxDetail(); createCashboxTransaction('income')")
        self.assertTrue(self.page.locator("#cashboxIncomeButton").is_disabled())
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        held.pop().continue_()
        self.finish_transaction()
        self.assertFalse(self.page.locator("#cashboxAmountInput").is_disabled())
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "")

    def test_confirmed_income_with_failed_refresh_retries_only_the_read(self) -> None:
        cashbox_id = self.open_cashbox()
        self.fill_transaction()

        def omit_optional_view(route):
            response = route.fetch()
            payload = response.json()
            self.assertIn("cashbox_view", payload["data"])
            del payload["data"]["cashbox_view"]
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/create_cash_transaction", omit_optional_view)
        self.page.route(
            "**/api/get_cashbox?view=workspace**",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps(
                    {
                        "ok": False,
                        "error": {"code": "unavailable", "message": "Synthetic refresh failure"},
                    }
                ),
            ),
        )
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.page.unroute("**/api/get_cashbox?view=workspace**")
        self.page.locator("#cashboxIncomeButton").click()
        self.finish_transaction()
        self.assertEqual(self.writes.count("create_cash_transaction"), 1)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "")

    def test_desktop_open_and_post_use_one_consistent_response_each(self) -> None:
        self.load_board()
        self.page.evaluate("stopSnapshotPolling()")
        reads = []
        self.page.on(
            "request",
            lambda req: (
                reads.append(req.url)
                if "/api/get_cashbox?" in req.url or "/api/list_cashboxes?limit=200" in req.url
                else None
            ),
        )
        self.page.click("#cashboxesButton")
        self.page.wait_for_function("state.activeCashbox && !state.cashboxesLoadController")
        self.assertEqual(len(reads), 1)
        self.assertIn("view=workspace", reads[0])
        self.assertEqual(
            self.page.evaluate(
                """() => {
                    const view = structuredClone({
                        cashboxes: state.cashboxes, detail: state.activeCashbox
                    });
                    const valid = () => cashboxViewHasPage(view, state.activeCashboxId);
                    const result = [valid()];
                    const meta = view.detail.meta;
                    meta.has_more = !meta.has_more;
                    result.push(valid());
                    meta.has_more = !meta.has_more;
                    view.cashboxes.push(view.cashboxes[0]);
                    return [...result, valid()];
                }"""
            ),
            [True, False, False],
        )
        box_id = self.page.evaluate("state.activeCashboxId")
        self.fill_transaction()
        self.page.click("#cashboxIncomeButton")
        self.finish_transaction()
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "")
        self.assertEqual(len(reads), 1)
        stored = self.cashbox(box_id)
        self.assertEqual(
            self.page.evaluate("state.activeCashbox.statistics"),
            stored["cashbox"]["statistics"],
        )
        self.assertEqual(
            self.page.evaluate("state.activeCashbox.transactions.map(row => row.id)"),
            [row["id"] for row in stored["transactions"][:100]],
        )

    def test_late_cashbox_page_cannot_change_selection_or_unlock_another_box(self) -> None:
        first = self.open_cashbox()
        other = self.page.evaluate("id => state.cashboxes.find(box => box.id !== id).id", first)
        self.fill_transaction()
        held = []
        self.page.route(
            "**/api/get_cashbox?cashbox_id=" + other + "&**", lambda route: held.append(route)
        )
        self.page.click(f'#cashboxesList [data-cashbox-id="{other}"]')
        self.await_held_request(held)
        self.assertTrue(self.page.locator("#cashboxIncomeButton").is_disabled())
        self.page.evaluate("window.staleCashRead = state.cashboxesLoadController")
        self.page.press("#cashboxAmountInput", "Enter")
        self.assertTrue(
            self.page.evaluate(
                "!state.activeCashbox && !state.cashboxMoneyRequest && !window.staleCashRead.signal.aborted"
            )
        )
        held.pop().fulfill(status=503, json={"ok": False, "error": {"message": "Offline"}})
        self.page.wait_for_function("!state.cashboxesLoadController")
        self.page.press("#cashboxAmountInput", "Enter")
        self.page.evaluate("() => createCashboxTransaction('expense')")
        self.assertTrue(self.page.evaluate("!state.activeCashbox && !state.cashboxMoneyRequest"))
        self.assertNotIn("create_cash_transaction", self.writes)
        self.page.click(f'#cashboxesList [data-cashbox-id="{other}"]')
        self.await_held_request(held)
        self.page.evaluate("window.staleCashRead = state.cashboxesLoadController")
        self.page.click(f'#cashboxesList [data-cashbox-id="{first}"]')
        self.page.wait_for_function("!state.cashboxesLoadController")
        self.assertTrue(self.page.evaluate("window.staleCashRead.signal.aborted"))
        held.pop().fulfill(
            json={"ok": True, "data": {"cashbox": {"id": other, "name": "Outdated"}}}
        )
        self.assertEqual(self.page.evaluate("state.activeCashbox.cashbox.id"), first)
        self.assertEqual(self.page.locator("#cashboxAmountInput").input_value(), "17.35")
        self.assertNotIn("Outdated", self.page.locator("#cashboxDetailTitle").inner_text())

    def test_transfer_with_stale_destination_projection_rereads_without_reposting(self) -> None:
        first = self.open_transfer()
        second = self.page.evaluate("state.cashboxTransferDraft.targetId")
        reads = []
        self.page.on(
            "request",
            lambda req: reads.append(req.url) if "/api/get_cashbox?" in req.url else None,
        )

        def stale_target(route):
            response = route.fetch()
            payload = response.json()
            boxes = payload["data"]["cashbox_view"]["cashboxes"]
            next(box for box in boxes if box["id"] == second)["updated_at"] = "old"
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/create_cashbox_transfer", stale_target)
        self.page.click("#cashboxTransferConfirmButton")
        self.page.wait_for_function("!state.cashboxMoneyRequest")
        self.assertEqual(self.writes.count("create_cashbox_transfer"), 1)
        self.assertEqual(len(reads), 1)
        self.assertIn("view=workspace", reads[0])
        for box_id in (first, second):
            self.assertEqual(
                self.page.evaluate("id => state.cashboxes.find(box => box.id === id)", box_id),
                self.cashbox(box_id)["cashbox"],
            )

    def open_transfer(self) -> str:
        cashbox_id = self.open_cashbox()
        self.page.locator("#cashboxTransferButton").click()
        self.page.locator("#cashboxTransferModal.is-open").wait_for()
        self.page.locator("#cashboxTransferAmountInput").fill("17.35")
        self.page.locator("#cashboxTransferNoteInput").fill("Synthetic UI transfer")
        return cashbox_id

    def test_lost_committed_transfer_reply_cannot_create_a_second_pair(self) -> None:
        cashbox_id = self.open_transfer()

        def lose_reply(route):
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.route("**/api/create_cashbox_transfer", lose_reply)
        self.page.locator("#cashboxTransferConfirmButton").click()
        self.page.wait_for_function("!els.cashboxTransferConfirmButton.disabled")
        self.page.locator("#cashboxTransferConfirmButton").click()
        self.page.wait_for_function("!els.cashboxTransferConfirmButton.disabled")
        self.assertEqual(self.writes.count("create_cashbox_transfer"), 1)
        self.assertEqual(len(self.cashbox(cashbox_id)["transactions"]), self.transaction_count + 1)

    def test_pending_transfer_cannot_be_reenabled_by_preview_render(self) -> None:
        self.open_transfer()
        held = []
        self.page.route("**/api/create_cashbox_transfer", lambda route: held.append(route))
        self.page.locator("#cashboxTransferConfirmButton").click()
        self.page.wait_for_timeout(60)
        self.assertEqual(len(held), 1)
        self.assertTrue(self.page.locator("#cashboxTransferAmountInput").is_disabled())
        self.page.evaluate("handleCashboxTransferAmountInput(); submitCashboxTransfer()")
        self.assertTrue(self.page.locator("#cashboxTransferConfirmButton").is_disabled())
        self.assertEqual(self.writes.count("create_cashbox_transfer"), 1)
        held.pop().continue_()
        self.page.locator("#cashboxTransferModal.is-open").wait_for(state="hidden")

    def test_logout_invalidates_pending_income_without_late_modal_reopening(self) -> None:
        self.open_cashbox()
        self.fill_transaction()
        held = []
        self.page.route("**/api/create_cash_transaction", lambda route: held.append(route))
        self.page.locator("#cashboxIncomeButton").click()
        self.await_held_request(held)
        route = held.pop()
        response = route.fetch()
        self.assertEqual(response.status, 200)
        self.page.evaluate("clearOperatorSession()")
        route.fulfill(response=response)
        self.page.wait_for_timeout(150)
        self.assertIsNone(self.page.evaluate("state.activeCashbox"))
        self.assertFalse(self.page.locator("#cashboxAmountInput").is_disabled())
        self.assertFalse(
            self.page.locator("#cashboxesModal").evaluate("e=>e.classList.contains('is-open')")
        )
