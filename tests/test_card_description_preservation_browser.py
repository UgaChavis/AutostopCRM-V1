"""Preserve exact descriptions and reject oversized drafts in a disposable CRM."""

import json
from pathlib import Path

from tests.browser_ui_support import UiBrowserTestCase


class CardDescriptionPreservationBrowserTests(UiBrowserTestCase):
    def test_legacy_crlf_survives_unrelated_desktop_save(self):
        card_id = self.create_card("Legacy UI", description="initial")
        path = Path(self.runtime.temp_dir.name) / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        description = "A\r\n\r\nB\rC\u00a0D"
        next(card for card in state["cards"] if card["id"] == card_id)["description"] = description
        path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        self.load_board()
        self.open_card(card_id)
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), description)
        self.page.locator("#cardTitle").fill("Other title")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(self.stored_card(card_id)["description"], description)

    def test_removing_one_of_three_newlines_saves_the_edit(self):
        card_id = self.create_card("Newline collision", description="A\n\n\nB")
        self.load_board()
        self.open_card(card_id)
        self.page.evaluate("""() => {
          const editor = document.querySelector('#cardDescriptionEditor');
          const range = document.createRange();
          range.setStart(editor.lastChild, 0);
          range.collapse(true);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          editor.focus();
        }""")
        self.page.keyboard.press("Backspace")
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), "A\n\nB")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(self.stored_card(card_id)["description"], "A\n\nB")

    def test_legacy_crlf_noop_http_and_cas(self):
        card_id = self.create_card("Legacy CRLF", description="original")
        path = Path(self.runtime.temp_dir.name) / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        next(card for card in state["cards"] if card["id"] == card_id)["description"] = "A\r\nB\rC"
        path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        before = path.read_bytes()
        card = self.stored_card(card_id)
        version = card["updated_at"]
        headers = {"X-Operator-Session": self.session_token}

        def update(**payload):
            return self.context.request.post(
                self.runtime.base_url + "/api/update_card",
                headers=headers,
                data={"card_id": card_id, **payload},
            )

        same = update(description="A\r\nB\rC", expected_updated_at=version)
        self.assertEqual(same.status, 200)
        self.assertFalse(same.json()["data"]["meta"]["changed"])
        self.assertEqual(path.read_bytes(), before)
        changed = update(
            title="Changed title", description="A\r\nB\rC", expected_updated_at=version
        )
        self.assertEqual(changed.status, 200)
        self.assertEqual(self.stored_card(card_id)["description"], "A\r\nB\rC")
        after = json.loads(path.read_text(encoding="utf-8"))
        actions = [event["action"] for event in after["events"] if event.get("card_id") == card_id]
        self.assertNotIn("description_changed", actions)
        conflict = update(description="Another", expected_updated_at=version)
        self.assertEqual(conflict.status, 409)
        self.assertEqual(self.stored_card(card_id)["description"], "A\r\nB\rC")
        version = self.stored_card(card_id)["updated_at"]
        changed_description = update(description="New\r\ntext", expected_updated_at=version)
        self.assertEqual(changed_description.status, 200)
        self.assertEqual(self.stored_card(card_id)["description"], "New\ntext")

    def test_untouched_description_round_trips_all_codepoints(self):
        description = "First\n\n\nFinal\u00a0part\n" + "😀" * 10005
        card_id = self.create_card("Original title", description=description)
        self.load_board()
        self.open_card(card_id)
        editor = self.page.locator("#cardDescriptionEditor")
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), description)
        self.assertEqual(editor.text_content().count("😀"), 10005)
        editor.focus()
        self.page.locator("#cardTitle").fill("Changed title")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(self.stored_card(card_id)["description"], description)

    def test_edit_undo_and_link_preserve_the_correct_baseline(self):
        description = "First\n\n\nFinal\u00a0part"
        card_id = self.create_card("Original", description=description)
        client_id = self.runtime.service.create_client(
            {"client_type": "person", "display_name": "SYNTHETIC LINKED CLIENT"}
        )["client"]["id"]
        self.load_board()
        self.open_card(card_id)
        editor = self.page.locator("#cardDescriptionEditor")
        initial_html = editor.inner_html()
        editor.click()
        self.page.keyboard.press("End")
        self.page.keyboard.insert_text("X")
        self.assertNotEqual(editor.inner_html(), initial_html)
        self.assertNotEqual(self.page.evaluate("getCardDescriptionValue()"), description)
        self.page.keyboard.press("Control+z")
        self.assertEqual(editor.inner_html(), initial_html)
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), description)
        editor.fill("Edited description")
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), "Edited description")
        self.page.locator("#vehicleField_customer_name").fill("SYNTHETIC LINKED CLIENT")
        self.page.locator(f'[data-client-suggestion="{client_id}"]').click()
        self.page.wait_for_function(
            "(clientId) => state.activeCard?.client_id === clientId && !state.cardClientMutationRequest",
            arg=client_id,
        )
        self.assertEqual(self.writes.count("link_card_to_client"), 1)
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), "Edited description")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(self.stored_card(card_id)["description"], "Edited description")
        self.page.locator("[data-create-in]").first.click()
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), "")

    def test_limit_preserves_draft_and_stops_create_and_update(self):
        card_id = self.create_card("Existing", description="Original")
        self.load_board()
        self.open_card(card_id)
        editor = self.page.locator("#cardDescriptionEditor")
        oversized = "😀" * 20001
        editor.fill(oversized)
        self.page.locator("#saveCardButton").click()
        self.assert_card_open()
        self.assertIn("20000", self.page.locator("#statusLine").inner_text())
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), oversized)
        self.assertNotIn("update_card", self.writes)
        self.assertEqual(self.stored_card(card_id)["description"], "Original")
        editor.fill("😀" * 20000)
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(self.stored_card(card_id)["description"], "😀" * 20000)
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("Oversized new card")
        editor.fill(oversized)
        self.page.locator("#saveCardButton").click()
        self.assertNotIn("create_card", self.writes)
        self.assertEqual(self.page.evaluate("getCardDescriptionValue()"), oversized)
        self.assertIsNone(self.page.evaluate("ensureRepairOrderCard()"))
        self.assertNotIn("create_card", self.writes)

    def open_mobile_description(self, card_id=None):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        if card_id:
            self.page.locator(f'[data-mobile-card-id="{card_id}"]').click()
            self.page.wait_for_function(
                "id => state.mobileCardId === id && !state.mobileCardLoading", arg=card_id
            )
        else:
            self.page.locator("#mobileCardCreateButton").click()
            self.page.locator("#mobileCardTitleInput").fill("Mobile draft")
        return self.page.locator("#mobileCardDescriptionInput")

    def save_mobile_description(self):
        self.page.locator("#mobileCardSaveButton").click()
        self.page.wait_for_function("!state.mobileCardSaving")

    def test_mobile_title_change_preserves_legacy_line_endings_until_description_edit(self):
        card_id = self.create_card("Legacy mobile", description="initial")
        path = Path(self.runtime.temp_dir.name) / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        description = "A\r\n\r\nB\rC\u00a0D"
        next(card for card in state["cards"] if card["id"] == card_id)["description"] = description
        path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

        def description_changes():
            events = json.loads(path.read_text(encoding="utf-8"))["events"]
            return sum(
                e.get("card_id") == card_id and e["action"] == "description_changed" for e in events
            )

        editor = self.open_mobile_description(card_id)
        self.page.locator("#mobileCardTitleInput").fill("Different mobile title")
        self.save_mobile_description()
        saved = self.stored_card(card_id)
        self.assertEqual(saved["title"], "Different mobile title")
        self.assertEqual(saved["description"], description)
        self.assertEqual(description_changes(), 0)
        edited = editor.input_value() + "\nAdded"
        editor.fill(edited)
        self.save_mobile_description()
        self.assertEqual(self.stored_card(card_id)["description"], edited)
        self.assertEqual(description_changes(), 1)

    def test_mobile_paste_keeps_last_character_up_to_server_limit(self):
        card_id = self.create_card("Existing mobile")
        editor = self.open_mobile_description(card_id)
        description = "🚘" * 10001 + "А" * 9998 + "!"
        editor.focus()
        self.page.keyboard.insert_text(description)
        self.save_mobile_description()
        saved = self.stored_card(card_id)["description"]
        self.assertEqual(len(saved), 20000)
        self.assertEqual(saved, description)
        self.assertEqual(editor.input_value(), description)
        self.assertEqual(self.writes.count("update_card"), 1)

    def check_mobile_oversize(self, card_id=None):
        editor = self.open_mobile_description(card_id)
        description = "Т" * 19999 + "🚘!"
        editor.fill("")
        editor.focus()
        self.page.keyboard.insert_text(description)
        self.save_mobile_description()
        self.assertNotIn("create_card", self.writes)
        self.assertNotIn("update_card", self.writes)
        self.assertEqual(editor.input_value(), description)
        self.assertIn("20000", self.page.locator("#mobileStatusLine").inner_text())
        self.assertTrue(editor.evaluate("el => document.activeElement === el"))
        self.assertIsNone(
            self.page.evaluate("sessionStorage.getItem('autostop:mobile-card-create-pending')")
        )
        if card_id:
            self.assertEqual(self.stored_card(card_id)["description"], "Original")
        editor.fill(description[:-1])
        requests = self.watch_card_creations()
        self.save_mobile_description()
        if card_id:
            self.assertEqual(self.writes.count("update_card"), 1)
            self.assertFalse(requests)
        else:
            self.assert_receipt_checks(requests, 1)
        saved_id = self.page.evaluate("state.mobileCardId")
        self.assertTrue(saved_id)
        if card_id:
            self.assertEqual(saved_id, card_id)
        self.assertEqual(self.stored_card(saved_id)["description"], description[:-1])

    def test_mobile_limit_retains_new_draft_and_allows_correction(self):
        self.check_mobile_oversize()

    def test_mobile_limit_retains_existing_draft_and_allows_correction(self):
        self.check_mobile_oversize(self.create_card("Existing mobile", description="Original"))
