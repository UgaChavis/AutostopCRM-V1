"""Opening an order never borrows another card's identity."""

from tests.browser_ui_support import UiBrowserTestCase


class RepairOrderCardIdentityBrowserTests(UiBrowserTestCase):
    def test_order_open_does_not_rebase_card_form_on_another_operators_edit(self):
        card_id = self.create_card("SYNTHETIC ORIGINAL")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#vehicleField_engine_model").fill("SYNTHETIC DRAFT")
        self.runtime.service.update_card({"card_id": card_id, "title": "SYNTHETIC OTHER"})
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.page.locator("#repairOrderComment").fill("SYNTHETIC ORDER")
        with self.page.expect_response("**/api/update_repair_order") as order_response:
            self.page.click("#repairOrderSaveButton")
        self.assertEqual(order_response.value.status, 200)
        self.page.wait_for_function("!state.repairOrderMutationRequest")
        self.page.locator('#repairOrderModal [data-close="repair-order"]').first.click()
        self.assertTrue(self.page.locator("#cardSaveConflict").is_visible())
        self.page.click("[data-open-card-client-create]")
        self.assertFalse(self.page.locator("#cardClientCreateModal").is_visible())
        self.page.click("#signalStartButton")
        self.page.click("#saveCardButton")
        self.finish_save()
        saved = self.stored_card(card_id)
        self.assertEqual(saved["title"], "SYNTHETIC OTHER")
        self.assertEqual(saved["repair_order"]["comment"], "SYNTHETIC ORDER")
        self.assertNotIn("start_card_timer", self.writes)
        self.assertNotIn("update_card", self.writes)
        self.assert_card_open()
        self.assertEqual(
            self.page.locator("#vehicleField_engine_model").input_value(), "SYNTHETIC DRAFT"
        )
        self.assertTrue(self.page.locator("#cardSaveConflict").is_visible())
        self.page.evaluate("closeCardModal()")
        self.open_card(card_id)
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "SYNTHETIC OTHER")
        self.page.locator("#cardTitle").fill("SYNTHETIC REOPENED")
        with self.page.expect_response("**/api/update_card") as response:
            self.page.click("#saveCardButton")
        self.finish_save()
        self.assertEqual(response.value.status, 200)
        self.assertEqual(self.stored_card(card_id)["title"], "SYNTHETIC REOPENED")

    def test_order_only_change_keeps_an_unsaved_card_edit_writable(self):
        card_id = self.create_card("SYNTHETIC UNCHANGED")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("SYNTHETIC LOCAL EDIT")
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.page.locator('#repairOrderModal [data-close="repair-order"]').first.click()
        self.assertFalse(self.page.locator("#cardSaveConflict").is_visible())
        with self.page.expect_response("**/api/update_card") as response:
            self.page.click("#saveCardButton")
        self.finish_save()
        self.assertEqual(response.value.status, 200)
        self.assertEqual(self.stored_card(card_id)["title"], "SYNTHETIC LOCAL EDIT")

    def test_card_button_uses_one_request_for_click_and_keyboard(self):
        card_id = self.create_card("SYNTHETIC ORDER SINGLE OPEN")
        self.load_board()
        self.open_card(card_id)
        requests = []

        def count_open(route):
            requests.append(route.request.post_data_json["card_id"])
            route.continue_()

        self.page.route("**/api/get_repair_order", count_open)
        button = self.page.locator("#repairOrderButton")
        button.click()
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.assertEqual(requests, [card_id])
        self.page.locator("#repairOrderComment").fill("unsaved synthetic note")
        self.page.evaluate("els.repairOrderButton.click()")
        self.assertEqual(
            self.page.locator("#repairOrderComment").input_value(), "unsaved synthetic note"
        )
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.click('[data-close="repair-order"]')
        button.press("Enter")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.assertEqual(requests, [card_id, card_id])

    def test_partial_or_wrong_card_response_does_not_open_or_write(self):
        order_card = self.create_card("SYNTHETIC ORDER A")
        other_card = self.create_card("SYNTHETIC CARD B")
        self.runtime.service.get_repair_order({"card_id": order_card, "create_if_missing": True})
        self.runtime.service.update_repair_order(
            {"card_id": order_card, "repair_order": {"client": "SYNTHETIC CLIENT A"}}
        )
        self.load_board()
        self.open_card(other_card)
        writes = []

        def capture_write(route):
            writes.append(route.request.post_data_json)
            route.continue_()

        self.page.route("**/api/update_repair_order", capture_write)
        for response_mode in ("missing", "wrong_id"):

            def partial(route):
                payload = route.fetch().json()
                if response_mode == "missing":
                    del payload["data"]["card"]
                else:
                    payload["data"]["card"]["id"] = other_card
                route.fulfill(json=payload)

            self.page.route("**/api/get_repair_order", partial)
            self.page.evaluate("id => { openRepairOrderCard(id); }", order_card)
            self.page.wait_for_function(
                "document.querySelector('#statusLine').textContent.includes('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ')"
            )
            self.assertFalse(self.page.locator("#repairOrderModal").is_visible())
            self.assertEqual(self.page.evaluate("state.editingId"), other_card)
            self.assertEqual(writes, [])
            self.page.unroute("**/api/get_repair_order", partial)
            self.page.evaluate("setStatus('', false)")

        self.page.evaluate("id => { openRepairOrderCard(id); }", order_card)
        self.page.wait_for_function(
            "id => state.editingId === id && state.repairOrderWriteReady", arg=order_card
        )
        self.assertEqual(
            self.page.locator("#repairOrderClient").input_value(), "SYNTHETIC CLIENT A"
        )
        self.assertEqual(writes, [])

    def test_mobile_rejects_partial_and_wrong_card_then_opens_valid_response(self):
        order_card = self.create_card("SYNTHETIC MOBILE ORDER A")
        other_card = self.create_card("SYNTHETIC MOBILE CARD B")
        self.runtime.service.get_repair_order({"card_id": order_card, "create_if_missing": True})
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="repair-orders"]').click()
        self.page.evaluate("id => markRepairOrderPaymentVerificationPending(id)", order_card)
        for response_mode in (
            "missing",
            "wrong_id",
            "empty_order",
            "missing_version",
            "bad_payment",
            "bad_row",
            "missing_correction_flag",
            "missing_correction",
            "wrong_card_id",
            "payment_mismatch",
            "correction_mismatch",
            "correction_flag_mismatch",
        ):

            def partial(route):
                payload = route.fetch().json()
                if response_mode == "missing":
                    del payload["data"]["card"]
                elif response_mode == "wrong_id":
                    payload["data"]["card"]["id"] = other_card
                elif response_mode == "empty_order":
                    payload["data"]["repair_order"] = {}
                elif response_mode == "missing_version":
                    payload["data"]["card"]["updated_at"] = ""
                elif response_mode == "bad_payment":
                    payload["data"]["card"]["repair_order"]["payments"] = [{}]
                elif response_mode == "bad_row":
                    payload["data"]["repair_order"]["works"] = [{}]
                elif response_mode == "missing_correction_flag":
                    del payload["data"]["card"]["repair_order"]["correction_active"]
                elif response_mode == "missing_correction":
                    del payload["data"]["repair_order"]["active_correction"]
                elif response_mode == "wrong_card_id":
                    payload["data"]["card_id"] = other_card
                elif response_mode == "payment_mismatch":
                    payload["data"]["repair_order"]["payments"] = [
                        {
                            key: "synthetic"
                            for key in (
                                "id",
                                "amount",
                                "paid_at",
                                "note",
                                "payment_method",
                                "actor_name",
                                "cashbox_id",
                                "cashbox_name",
                                "cash_transaction_id",
                            )
                        }
                    ]
                elif response_mode == "correction_mismatch":
                    payload["data"]["repair_order"]["active_correction"] = {"id": "synthetic"}
                else:
                    payload["data"]["repair_order"]["correction_active"] = True
                route.fulfill(json=payload)

            self.page.route("**/api/get_repair_order", partial)
            self.page.locator(
                f'#mobileRepairOrdersList [data-open-repair-order-card="{order_card}"]'
            ).click()
            self.page.wait_for_function(
                "document.querySelector('#statusLine').textContent.includes('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ')"
            )
            self.assertFalse(self.page.evaluate("Boolean(state.mobileRepairOrderCardId)"))
            self.assertNotEqual(self.page.evaluate("state.editingId"), other_card)
            self.assertTrue(
                self.page.evaluate("id => repairOrderNeedsVerification(id)", order_card)
            )
            self.page.unroute("**/api/get_repair_order", partial)
            self.page.evaluate("setStatus('', false)")

        self.page.locator(
            f'#mobileRepairOrdersList [data-open-repair-order-card="{order_card}"]'
        ).click()
        self.page.wait_for_function(
            "id => state.mobileRepairOrderCardId === id && !state.mobileRepairOrderLoading",
            arg=order_card,
        )
        self.assertEqual(self.page.evaluate("state.editingId"), order_card)
        self.assertFalse(self.page.evaluate("id => repairOrderNeedsVerification(id)", order_card))

    def test_direct_desktop_order_rejects_wrong_card_response(self):
        card = self.create_card("SYNTHETIC DIRECT ORDER A")
        other = self.create_card("SYNTHETIC DIRECT CARD B")
        self.runtime.service.get_repair_order({"card_id": card, "create_if_missing": True})
        self.load_board()
        self.open_card(card)

        def wrong(route):
            payload = route.fetch().json()
            payload["data"]["card"]["id"] = other
            route.fulfill(json=payload)

        self.page.route("**/api/get_repair_order", wrong)
        self.page.evaluate("openRepairOrderModal()")
        self.page.wait_for_function("!state.repairOrderLoading")
        self.assertFalse(self.page.evaluate("state.repairOrderWriteReady"))
        self.assertEqual(self.page.evaluate("state.editingId"), card)
        self.assertIn("НЕ УДАЛОСЬ ПОДТВЕРДИТЬ", self.page.locator("#statusLine").text_content())

    def check_payment_readback(self, problem, *, mobile=False):
        service = self.runtime.service
        card = self.create_card("SYNTHETIC PAYMENT")
        other = self.create_card("SYNTHETIC UNRELATED")
        for key in (card, other):
            service.get_repair_order({"card_id": key, "create_if_missing": True})
        if mobile:
            self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        if mobile:
            self.page.click('[data-mobile-view="repair-orders"]')
            self.page.click(f'#mobileRepairOrdersList [data-open-repair-order-card="{card}"]')
            self.page.wait_for_function(
                "id=>state.mobileRepairOrderCardId===id && !state.mobileRepairOrderLoading",
                arg=card,
            )
            self.page.click('[data-mobile-repair-order-tab="payments"]')
            self.page.locator("#mobileRepairOrderPaymentCashbox").select_option(
                self.runtime.cashbox_id
            )
        else:
            self.page.click("#repairOrdersButton")
            self.page.click(f'#repairOrdersList [data-open-repair-order-card="{card}"]')
            self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
            self.page.click("#repairOrderPaymentsButton")
            self.page.locator("#repairOrderPaymentsModal.is-open").wait_for()

        wrong_write = problem == "write"
        requests = []

        def wrong_reply(route):
            request = route.request.post_data_json
            requests.append(request["card_id"])
            if problem == "other":
                route.fulfill(response=route.fetch(post_data={**request, "card_id": other}))
                return
            response = route.fetch()
            obj = response.json()
            data = obj["data"]
            if wrong_write:
                data["card"]["id"] = other
            elif problem == "conflict":
                data["repair_order"]["payments"][0]["cash_transaction_id"] = ""
            else:
                for order in [data["card"]["repair_order"], data["repair_order"]]:
                    order["payments"][0]["amount"] = "17.354"
            route.fulfill(response=response, json=obj)

        action = "update_repair_order" if wrong_write else "get_repair_order"
        self.page.route("**/api/" + action, wrong_reply)
        field = self.page.locator(
            "#mobileRepairOrderPaymentAmount" if mobile else "#repairOrderPaymentAmount"
        )
        field.fill("17.35")
        if mobile:
            self.page.click("#mobileRepairOrderAddPaymentButton")
            self.page.click("#mobileRepairOrderSaveButton")
            self.page.wait_for_function(
                "id=>!state.mobileRepairOrderSaving || state.mobileRepairOrderCardId!==id",
                arg=card,
            )
            self.assertEqual(self.page.evaluate("state.mobileRepairOrderCardId"), card)
            self.assertFalse(self.page.evaluate("state.mobileRepairOrderSaving"))
        else:
            self.page.click("#repairOrderPaymentAddButton")
            self.page.wait_for_function("!state.repairOrderMutationRequest")
            self.assertEqual(self.page.evaluate("state.editingId"), card)
            self.assertEqual(field.input_value(), "" if wrong_write else "17.35")
        self.assertEqual(requests, [card])
        self.assertEqual(self.page.evaluate("state.activeCard.id"), card)
        self.assertEqual(
            self.page.evaluate("id=>repairOrderNeedsVerification(id)", card), not wrong_write
        )
        self.assertEqual(self.writes.count("update_repair_order"), 1)
        self.assertEqual(
            len(service.get_card({"card_id": card})["card"]["repair_order"]["payments"]),
            1,
        )
        self.assertEqual(
            service.get_card({"card_id": other})["card"]["repair_order"]["payments"], []
        )

    def test_desktop_payment_recovers_wrong_write_card_by_rereading(self):
        self.check_payment_readback("write")

    def test_mobile_payment_recovers_wrong_write_card_by_rereading(self):
        self.check_payment_readback("write", mobile=True)

    def test_desktop_payment_readback_cannot_switch_cards(self):
        self.check_payment_readback("other")

    def test_mobile_payment_readback_cannot_switch_cards(self):
        self.check_payment_readback("other", mobile=True)

    def test_desktop_payment_requires_consistent_server_orders(self):
        self.check_payment_readback("conflict")

    def test_mobile_payment_requires_consistent_server_orders(self):
        self.check_payment_readback("conflict", mobile=True)

    def test_desktop_payment_requires_exact_kopecks(self):
        self.check_payment_readback("subkopeck")

    def duplicate_payment_order(self):
        card = self.create_card("SYNTHETIC PRIOR PAYMENT IDS")
        service = self.runtime.service
        saved = service.update_repair_order(
            {
                "card_id": card,
                "expected_updated_at": service.get_card({"card_id": card})["card"]["updated_at"],
                "repair_order": {
                    "payments": [
                        {
                            "id": note,
                            "note": note,
                            "amount": "17.35",
                            "cashbox_id": self.runtime.cashbox_id,
                        }
                        for note in ("KEEP", "REMOVE")
                    ]
                },
            }
        )["repair_order"]["payments"]
        with service._lock:
            data = self.runtime.state_store.read_bundle()
            order = next(c for c in data["cards"] if c.id == card).repair_order
            for p in order.payments:
                p.id = "prior"
            self.runtime.state_store.write_bundle(**data)
        return card, [p["cash_transaction_id"] for p in saved]

    def assert_retained_payment(self, card, links):
        order = self.runtime.service.get_card({"card_id": card})["card"]["repair_order"]
        self.assertEqual([p["note"] for p in order["payments"]], ["KEEP"])
        self.assertEqual(order["payments"][0]["cash_transaction_id"], links[0])
        tx = self.runtime.state_store.read_bundle()["cash_transactions"]
        self.assertEqual([t.id for t in tx if t.id in links], [links[0]])
        self.assertEqual(self.writes.count("update_repair_order"), 1)

    def test_desktop_removes_one_legacy_payment_by_cash_link(self):
        card, links = self.duplicate_payment_order()
        self.load_board()
        self.open_card(card)
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.page.click("#repairOrderPaymentsButton")
        self.page.locator("#repairOrderPaymentsModal.is-open").wait_for()
        rows = self.page.locator(".repair-order-payment-row")
        self.assertEqual(rows.count(), 2)
        rows.filter(has_text="REMOVE").locator("[data-remove-repair-order-payment]").click()
        self.page.wait_for_function("!state.repairOrderMutationRequest")
        self.assert_retained_payment(card, links)

    def test_mobile_removes_one_legacy_payment_by_cash_link(self):
        card, links = self.duplicate_payment_order()
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.click('[data-mobile-view="repair-orders"]')
        self.page.click(f'#mobileRepairOrdersList [data-open-repair-order-card="{card}"]')
        self.page.wait_for_function(
            "id=>state.mobileRepairOrderCardId===id && !state.mobileRepairOrderLoading", arg=card
        )
        self.page.click('[data-mobile-repair-order-tab="payments"]')
        rows = self.page.locator("[data-mobile-repair-order-payment-row]")
        self.assertEqual(rows.count(), 2)
        rows.filter(has_text="REMOVE").locator("[data-mobile-repair-order-payment-remove]").click()
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        self.assert_retained_payment(card, links)

    def test_reopen_accepts_real_payment_with_pending_verification(self):
        card = self.create_card("SYNTHETIC ORDER PAYMENT")
        self.runtime.service.get_repair_order({"card_id": card, "create_if_missing": True})
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="repair-orders"]').click()
        row = self.page.locator(f'#mobileRepairOrdersList [data-open-repair-order-card="{card}"]')
        row.click()
        self.page.wait_for_function("!state.mobileRepairOrderLoading")
        self.page.locator('[data-mobile-repair-order-tab="payments"]').click()
        self.page.locator("#mobileRepairOrderPaymentCashbox").select_option(self.runtime.cashbox_id)
        self.page.locator("#mobileRepairOrderPaymentAmount").fill("123")
        self.page.locator("#mobileRepairOrderAddPaymentButton").click()
        self.page.locator("#mobileRepairOrderSaveButton").click()
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        self.assertEqual(
            len(
                self.runtime.service.get_repair_order({"card_id": card})["repair_order"]["payments"]
            ),
            1,
        )
        self.page.locator("#mobileRepairOrderBackButton").click()
        self.page.evaluate("id => markRepairOrderPaymentVerificationPending(id)", card)
        row.click()
        self.page.wait_for_function(
            "id => state.mobileRepairOrderCardId === id && !state.mobileRepairOrderLoading",
            arg=card,
        )
        self.assertFalse(self.page.evaluate("id => repairOrderNeedsVerification(id)", card))
        self.assertEqual(
            self.page.evaluate("state.mobileRepairOrderCard.repair_order.payments.length"), 1
        )
