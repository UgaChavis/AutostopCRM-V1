"""Repair-order amounts display kopecks without changing saved values."""

from tests.browser_ui_support import UiBrowserTestCase


class RepairOrderCentsDisplayBrowserTests(UiBrowserTestCase):
    def make_order(self, order=None):
        card = self.create_card("SYNTHETIC CENTS")
        self.runtime.service.update_repair_order(
            {
                "expected_updated_at": self.runtime.service.get_card({"card_id": card})["card"][
                    "updated_at"
                ],
                "card_id": card,
                "repair_order": order
                or {
                    "works": [
                        {"name": "SYNTHETIC A", "quantity": "1", "price": "0.49"},
                        {"name": "SYNTHETIC B", "quantity": "1", "price": "1.50"},
                        {"name": "SYNTHETIC C", "quantity": "1", "price": "10"},
                    ],
                    "materials": [{"name": "SYNTHETIC MATERIAL", "quantity": "1", "price": "0.49"}],
                },
            }
        )
        return card

    def open_order_for_edit(self, card, *, mobile):
        if mobile:
            self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        if mobile:
            self.page.locator('[data-mobile-view="repair-orders"]').click()
            self.page.locator(
                f'#mobileRepairOrdersList [data-open-repair-order-card="{card}"]'
            ).click()
            self.page.wait_for_function(
                "id => state.mobileRepairOrderCardId === id && !state.mobileRepairOrderLoading",
                arg=card,
            )
        else:
            self.open_card(card)
            self.page.click("#repairOrderButton")
            self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")

    def test_desktop_recalculates_edited_row_to_the_kopeck(self):
        self.check_edited_row_totals(mobile=False)

    def test_mobile_recalculates_edited_row_to_the_kopeck(self):
        self.check_edited_row_totals(mobile=True)

    def check_edited_row_totals(self, *, mobile):
        card = self.make_order(
            {
                "works": [
                    {"name": "A", "quantity": "1", "price": "0.49"},
                    {"name": "B", "quantity": "1", "price": "1"},
                    {"name": "C", "quantity": "0.5", "price": "1"},
                    {"name": "D", "quantity": "0.5", "price": "1"},
                    {"name": "E", "quantity": "1", "price": "2", "total": "2.01"},
                    {"name": "F", "total": "3.25"},
                ]
            }
        )
        self.open_order_for_edit(card, mobile=mobile)
        if mobile:
            self.page.locator('[data-mobile-repair-order-tab="works"]').click()
            rows = self.page.locator("#mobileRepairOrderWorks [data-mobile-repair-order-row]")
            key, mark = "data-mobile-repair-row-field", "[data-mobile-repair-row-total]"
        else:
            rows = self.page.locator("#repairOrderWorksBody [data-repair-order-row]")
            key, mark = "data-repair-order-cell", "[data-repair-order-row-total]"
        edits = [
            ("price", "0,50"),
            ("quantity", "0.99"),
            ("price", "2.01"),
            ("price", "-2.01"),
            ("name", "E2"),
            ("name", "F2"),
        ]
        for index, (field, value) in enumerate(edits):
            rows.nth(index).locator(f'[{key}="{field}"]').fill(value)
        self.assertEqual(
            rows.locator(mark).all_inner_texts(),
            ["0,50 ₽", "0,99 ₽", "1,01 ₽", "-1,01 ₽", "2,01 ₽", "3,25 ₽"],
        )
        expected = ["0.5", "0.99", "1.01", "-1.01", "2.01", "3.25"]
        if mobile:
            self.assertEqual(
                rows.locator('[data-mobile-repair-row-field="total"]').evaluate_all(
                    "rows=>rows.map(el=>el.value)"
                ),
                expected,
            )
        self.page.click("#mobileRepairOrderSaveButton" if mobile else "#repairOrderSaveButton")
        self.page.wait_for_function(
            "!state.mobileRepairOrderSaving" if mobile else "!state.repairOrderSaveInFlight"
        )
        saved = self.runtime.service.get_repair_order({"card_id": card})["repair_order"]
        self.assertEqual([row["total"] for row in saved["works"]], expected)
        self.assertEqual(saved["subtotal_total"], "6.75")

    def open_mobile_amounts(self):
        card = self.make_order(
            {
                "works": [
                    {"name": "A", "quantity": "2", "price": "250"},
                    {"name": "B", "total": "500"},
                ],
                "materials": [{"name": "C", "total": "12"}],
            }
        )
        self.open_order_for_edit(card, mobile=True)
        self.page.locator('[data-mobile-repair-order-tab="works"]').click()
        return card, self.page.locator("#mobileRepairOrderWorks [data-mobile-repair-order-row]")

    def test_mobile_manual_total_must_agree_before_replacing_rows_or_saving(self):
        card, rows = self.open_mobile_amounts()
        writes = []
        self.page.on(
            "request",
            lambda req: (
                writes.append(req.url) if req.url.endswith("/api/update_repair_order") else None
            ),
        )
        amounts = rows.locator('[data-mobile-repair-row-field="total"]')
        amounts.first.fill("750")
        self.page.locator('[data-mobile-repair-order-add-row="works"]').click()
        self.assertEqual(rows.count(), 2)
        self.assertEqual(amounts.first.input_value(), "750")
        rows.last.locator("[data-mobile-repair-order-remove]").click()
        self.assertEqual(rows.count(), 2)
        self.assertIn("ИТОГ", self.page.locator("#mobileRepairOrderTotals").inner_text().upper())
        self.page.locator('[data-mobile-repair-order-tab="client"]').click()
        self.page.click("#mobileRepairOrderSaveButton")
        self.assertTrue(amounts.first.evaluate("field=>document.activeElement===field"))
        price = rows.first.locator('[data-mobile-repair-row-field="price"]')
        price.fill("375")
        amounts.first.fill("500")
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        self.assertEqual(writes, [])
        self.assertEqual(amounts.first.input_value(), "500")
        price.fill("250")
        amounts.first.fill("500,01")
        for invalid in ("1т2", "1e3", "12,345", "2 00"):
            amounts.last.fill(invalid)
            self.page.click("#mobileRepairOrderSaveButton")
            self.assertEqual(amounts.last.input_value(), invalid)
            self.assertTrue(amounts.last.evaluate("field=>document.activeElement===field"))
        self.assertEqual(writes, [])
        amounts.last.fill("-1 234,56")
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        self.assertEqual(len(writes), 1)
        saved = self.runtime.service.get_repair_order({"card_id": card})["repair_order"]
        self.assertEqual([r["total"] for r in saved["works"]], ["500.01", "-1234.56"])
        self.assertEqual(saved["materials"][0]["total"], "12")

    def test_mobile_row_removal_respects_saving_and_read_only_drafts(self):
        _, rows = self.open_mobile_amounts()
        remove = rows.first.locator("[data-mobile-repair-order-remove]")
        self.assertTrue(remove.is_enabled())
        self.page.evaluate("lockMobileRepairOrderEditor()")
        self.assertTrue(remove.is_disabled())
        self.page.evaluate("""() => {
            state.mobileRepairOrderConflictMessage = 'SYNTHETIC CONFLICT';
            renderMobileRepairOrderDetail({preserveDraft:true});
        }""")
        self.assertTrue(remove.is_disabled())
        remove.evaluate("button=>button.click()")
        self.assertEqual(rows.count(), 2)
        self.assertTrue(
            rows.first.locator('[data-mobile-repair-row-field="name"]').evaluate("f=>f.readOnly")
        )

    def test_desktop_cashless_half_kopeck_keeps_unpaid_balance(self):
        self.check_cashless_balance(mobile=False)

    def test_mobile_cashless_half_kopeck_keeps_unpaid_balance(self):
        self.check_cashless_balance(mobile=True)

    def check_cashless_balance(self, *, mobile):
        cashbox = self.runtime.service.create_cashbox(
            {"name": "Безналичный " + ("M" if mobile else "D"), "actor_name": "ADMIN"}
        )["cashbox"]
        card = self.make_order(
            {
                "works": [{"name": "SYNTHETIC", "quantity": "1", "price": "850.09"}],
                "payments": [{"cashbox_id": cashbox["id"], "amount": "1000.10"}],
            }
        )
        stored = self.stored_card(card)["repair_order"]
        self.assertEqual(stored["taxes_total"], "150.02")
        self.assertEqual(stored["due_total"], "0.01")
        self.open_order_for_edit(card, mobile=mobile)
        if mobile:
            due = self.page.locator(
                "#mobileRepairOrderTotals .mobile-repair-order-total--grand strong"
            )
            self.assertEqual(due.text_content(), "0,01 ₽")
        else:
            self.assertEqual(
                self.page.locator('[data-repair-order-total="taxes"]').first.text_content(),
                "150,02 ₽",
            )
            self.assertEqual(
                self.page.locator('[data-repair-order-total="cash_due"]').first.text_content(),
                "0,01 ₽",
            )
            self.assertTrue(self.page.locator("#repairOrderCloseButton").is_disabled())
        self.assertNotIn("update_repair_order", self.writes)
        self.assertNotIn("set_repair_order_status", self.writes)

    def test_desktop_load_recalculate_and_save(self):
        card = self.make_order()
        self.open_order_for_edit(card, mobile=False)
        rows = self.page.locator("#repairOrderWorksBody [data-repair-order-row]")
        totals = rows.locator("[data-repair-order-row-total]")
        self.assertEqual(totals.all_inner_texts(), ["0,49 ₽", "1,50 ₽", "10 ₽"])
        self.assertEqual(
            self.page.locator('[data-repair-order-total="works"]').inner_text(), "11,99 ₽"
        )
        self.assertEqual(
            self.page.locator('[data-repair-order-total="materials"]').inner_text(), "0,49 ₽"
        )
        rows.first.locator('[data-repair-order-cell="price"]').fill("1.49")
        self.assertEqual(totals.first.inner_text(), "1,49 ₽")
        self.assertEqual(
            self.page.locator('[data-repair-order-total="works"]').inner_text(), "12,99 ₽"
        )
        self.page.click("#repairOrderSaveButton")
        self.page.wait_for_function("!state.repairOrderSaveInFlight")
        saved = self.runtime.service.get_repair_order({"card_id": card})["repair_order"]
        self.assertEqual([row["price"] for row in saved["works"]], ["1.49", "1.50", "10"])
        self.assertEqual(saved["materials"][0]["price"], "0.49")
        extras = self.page.evaluate("""() => {
          const container = document.createElement('tbody');
          container.innerHTML = repairOrderRowHtml('works', {}, 0) + repairOrderRowHtml('works', {total:'-0.49'}, 1);
          return Array.from(container.querySelectorAll('[data-repair-order-row-total]'), node => node.textContent);
        }""")
        self.assertEqual(extras, ["-", "-0,49 ₽"])

    def test_mobile_load_recalculate_save_and_payment_render(self):
        card = self.make_order()
        self.open_order_for_edit(card, mobile=True)
        self.page.locator('[data-mobile-repair-order-tab="works"]').click()
        rows = self.page.locator("#mobileRepairOrderWorks [data-mobile-repair-order-row]")
        totals = rows.locator("[data-mobile-repair-row-total]")
        self.assertEqual(totals.all_inner_texts(), ["0,49 ₽", "1,50 ₽", "10 ₽"])
        self.assertIn("11,99 ₽", self.page.locator("#mobileRepairOrderTotals").text_content())
        rows.first.locator('[data-mobile-repair-row-field="price"]').fill("1.49")
        self.assertEqual(totals.first.inner_text(), "1,49 ₽")
        self.assertIn("12,99 ₽", self.page.locator("#mobileRepairOrderTotals").text_content())
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        saved = self.runtime.service.get_repair_order({"card_id": card})["repair_order"]
        self.assertEqual([row["price"] for row in saved["works"]], ["1.49", "1.50", "10"])
        self.assertEqual(saved["materials"][0]["price"], "0.49")
        amounts = self.page.evaluate("""() => ['0.49','1.50','10','-0.49'].map(amount => {
          const box=document.createElement('div');
          box.innerHTML=mobileRepairOrderPaymentRowHtml({id:'synthetic', amount});
          return [box.querySelector('strong').textContent, box.firstElementChild.dataset.mobileRepairOrderPaymentAmount];
        })""")
        self.assertEqual(
            amounts, [["0,49 ₽", "0.49"], ["1,50 ₽", "1.5"], ["10 ₽", "10"], ["-0,49 ₽", "-0.49"]]
        )

    def create_order_with_linked_payments(self):
        card = self.create_card("SYNTHETIC SAVED PAYMENTS")
        service = self.runtime.service
        order = service.update_repair_order(
            {
                "card_id": card,
                "expected_updated_at": service.get_card({"card_id": card})["card"]["updated_at"],
                "repair_order": {
                    "payments": [
                        {
                            "id": f"paid-{i}",
                            "cashbox_id": self.runtime.cashbox_id,
                            "amount": amount,
                        }
                        for i, amount in enumerate(("1e3", "1 000,00", "17.50", "12E-2"))
                    ]
                },
            }
        )["repair_order"]
        self.assertEqual(order["paid_total"], "2017.62")
        self.assertTrue(all(p["cash_transaction_id"] for p in order["payments"]))
        return card, order["payments"]

    def assert_preserved_payments(self, card, previous, shown):
        order = self.runtime.service.get_card({"card_id": card})["card"]["repair_order"]
        self.assertEqual(order["client"], "SYNTHETIC EDIT")
        self.assertEqual([p["amount"] for p in order["payments"]], [p["amount"] for p in previous])
        self.assertEqual(order["payments"], previous)
        linked = {
            t.id: t.amount_minor
            for t in self.runtime.state_store.read_bundle()["cash_transactions"]
        }
        self.assertEqual(
            [linked[p["cash_transaction_id"]] for p in previous],
            [100000, 100000, 1750, 12],
        )
        self.assertCountEqual(
            ["".join(s.split()) for s in shown], ["1000₽", "1000₽", "17,50₽", "0,12₽"]
        )
        self.assertEqual(self.writes.count("update_repair_order"), 1)

    def test_desktop_keeps_original_cash_links_on_client_edit(self):
        card, payments = self.create_order_with_linked_payments()
        self.open_order_for_edit(card, mobile=False)
        self.page.click("#repairOrderPaymentsButton")
        self.page.locator("#repairOrderPaymentsModal.is-open").wait_for()
        shown = self.page.locator(".repair-order-payment-row__amount").all_inner_texts()
        self.page.locator('#repairOrderPaymentsModal [data-close="repair-order-payments"]').click()
        self.page.locator("#repairOrderClient").fill("SYNTHETIC EDIT")
        self.page.click("#repairOrderSaveButton")
        self.page.wait_for_function(
            "!state.repairOrderSaveInFlight && !state.repairOrderMutationRequest"
        )
        self.assert_preserved_payments(card, payments, shown)

    def test_mobile_keeps_original_cash_links_on_client_edit(self):
        card, payments = self.create_order_with_linked_payments()
        self.open_order_for_edit(card, mobile=True)
        self.page.locator("#mobileRepairOrderClient").fill("SYNTHETIC EDIT")
        self.page.locator('[data-mobile-repair-order-tab="payments"]').click()
        shown = self.page.locator(".mobile-repair-order-payment-row__line strong").all_inner_texts()
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        self.assert_preserved_payments(card, payments, shown)

        self.page.locator('[data-mobile-repair-order-tab="payments"]').click()
        self.page.locator("#mobileRepairOrderPaymentCashbox").select_option(self.runtime.cashbox_id)
        self.page.locator("#mobileRepairOrderPaymentAmount").fill("10,25")
        self.page.click("#mobileRepairOrderAddPaymentButton")
        self.page.click("#mobileRepairOrderSaveButton")
        self.page.wait_for_function("!state.mobileRepairOrderSaving")
        updated = self.runtime.service.get_card({"card_id": card})["card"]["repair_order"]
        self.assertEqual(updated["payments"][:-1], payments)
        self.assertEqual(updated["paid_total"], "2027.87")
        self.assertTrue(updated["payments"][-1]["cash_transaction_id"])
        self.assertFalse(self.page.evaluate("repairOrderNeedsVerification()"))
        self.assertEqual(self.writes.count("update_repair_order"), 2)

    def test_client_profile_shows_order_cents_without_changing_debt_rounding(self):
        client = self.runtime.service.create_client({"display_name": "SYNTHETIC CLIENT"})["client"][
            "id"
        ]
        card = self.create_card("SYNTHETIC CLIENT ORDER", client_id=client)
        self.runtime.service.update_repair_order(
            {
                "expected_updated_at": self.runtime.service.get_card({"card_id": card})["card"][
                    "updated_at"
                ],
                "card_id": card,
                "repair_order": {
                    "works": [{"name": "SYNTHETIC WORK", "quantity": "1", "price": "0.49"}],
                },
            }
        )
        self.load_board()
        self.page.locator("#clientsButton").click()
        self.page.locator(f'#clientsList [data-client-id="{client}"]').click()
        self.page.wait_for_function(
            "id => state.clientsActiveProfile?.client?.id === id", arg=client
        )
        self.assertEqual(
            self.page.locator("#clientOrdersList .client-mini__order-total-value").inner_text(),
            "0,49 ₽",
        )
        self.assertEqual(self.page.locator("#clientDebtValue").inner_text(), "0 ₽")
        self.page.locator('[data-close="clients"]').click()
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.page.locator('[data-mobile-view="more"]').click()
        self.page.locator('[data-mobile-open="clients"]').click()
        self.page.locator(f'#mobileClientsList [data-mobile-client-id="{client}"]').click()
        self.page.wait_for_function(
            "id => state.clientsActiveProfile?.client?.id === id && !state.mobileClientProfileLoading",
            arg=client,
        )
        self.assertIn(
            "0,49 ₽",
            self.page.locator(
                f'#mobileClientDetail [data-mobile-client-order-card="{card}"]'
            ).inner_text(),
        )
        self.assertEqual(self.page.locator(".mobile-client-detail__debt").inner_text(), "0 ₽")
