"""Save must finish once, preserve drafts on failure and never recreate a saved ID."""

from __future__ import annotations

from tests.browser_ui_support import UiBrowserTestCase


class CardSaveBrowserTests(UiBrowserTestCase):
    def test_saved_card_releases_the_hidden_description_caret(self):
        card_id = self.create_card("Editable")
        self.load_board()
        self.open_card(card_id)
        self.page.fill("#cardDescriptionEditor", "Saved once")
        self.assertTrue(self.page.evaluate("!!descriptionSelectionRange()"))
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_closed()
        self.assertFalse(self.page.evaluate("!!descriptionSelectionRange()"))
        self.assertEqual(self.stored_card(card_id)["description"], "Saved once")
        self.assertEqual(self.writes.count("update_card"), 1)

    def test_close_clears_only_the_editor_selection_and_keeps_drafts_on_failure(self):
        card_id = self.create_card("Editable")
        self.load_board()
        self.open_card(card_id)
        self.page.fill("#cardDescriptionEditor", "Draft")
        self.runtime.service.update_card(
            {"card_id": card_id, "title": "Updated elsewhere", "actor_name": "other"}
        )
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(self.page.locator("#cardDescriptionEditor").inner_text(), "Draft")
        self.assertTrue(self.page.evaluate("!!descriptionSelectionRange()"))
        self.page.click("#cardModalCloseButtonTop")
        self.assert_card_closed()
        self.assertFalse(self.page.evaluate("!!descriptionSelectionRange()"))
        self.open_card(card_id)
        result = self.page.evaluate("""() => {
          const other = document.body.appendChild(document.createElement('p'));
          other.textContent = 'Other text';
          getSelection().selectAllChildren(other);
          const before = getSelection().toString();
          return [before, closeCardModal(), getSelection().toString()];
        }""")
        self.assertEqual(result, ["Other text", True, "Other text"])

    def test_wrong_update_id_keeps_draft_until_exact_card_is_read_back(self) -> None:
        card_id = self.create_card("Original")
        other_id = self.create_card("Other card")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Confirmed by readback")

        def wrong_id(route):
            response = route.fetch()
            body = response.json()
            body["data"]["card"]["id"] = other_id
            route.fulfill(response=response, json=body)

        self.page.route("**/api/update_card", wrong_id)
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(self.page.evaluate("state.editingId"), card_id)
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "Confirmed by readback")
        self.assertEqual(
            self.page.evaluate("id => snapshotCardById(id).title", other_id), "Other card"
        )
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(self.stored_card(card_id)["title"], "Confirmed by readback")

    def test_missing_revision_does_not_confirm_save_or_trigger_another_write(self):
        card_id = self.create_card("Original")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Draft without revision")

        def omit_revision(route):
            response = route.fetch()
            body = response.json()
            del body["data"]["card"]["updated_at"]
            route.fulfill(response=response, json=body)

        self.page.route("**/api/update_card", omit_revision)
        self.page.route("**/api/get_card?**", omit_revision)
        for _ in range(2):
            self.page.locator("#saveCardButton").click()
            self.finish_save()
            self.assert_card_open()
        self.page.unroute("**/api/get_card?**")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)

    def test_wrong_readback_id_with_matching_revision_cannot_allow_another_write(self):
        card_id = self.create_card("Original")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Keep this draft")
        other = {**self.stored_card(card_id), "id": "different-card"}
        self.page.route("**/api/update_card", lambda route: route.abort("failed"))
        self.page.route(
            "**/api/get_card?**",
            lambda route: route.fulfill(json={"ok": True, "data": {"card": other}}),
        )
        for _ in range(2):
            self.page.locator("#saveCardButton").click()
            self.finish_save()
            self.assert_card_open()
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "Keep this draft")

    def test_reconciled_noop_save_still_acknowledges_read_before_reload(self) -> None:
        card_id = self.create_card("Unchanged card with lost request", source="mcp")
        self.load_board()
        with self.page.expect_response("**/api/mark_card_seen", timeout=5000) as seen:
            self.page.locator(f'.card[data-card-id="{card_id}"]').click()
            self.page.wait_for_function("state.activeCardIsFull === true")
            self.page.route("**/api/update_card", lambda route: route.abort("failed"))
            self.page.locator("#saveCardButton").click()
            self.finish_save()
            self.assert_card_closed()
        self.assertEqual(seen.value.status, 200)
        self.assertEqual(seen.value.request.post_data_json["card_id"], card_id)
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(self.writes.count("mark_card_seen"), 1)
        self.assertFalse(self.stored_card(card_id)["is_unread"])
        self.load_board()
        self.assertEqual(
            self.page.locator(f'.card[data-card-id="{card_id}"] .card__unread-badge').count(), 0
        )

    def test_snapshot_sampled_before_save_cannot_restore_previous_card_content(self) -> None:
        card_id = self.create_card("Before held snapshot")
        self.load_board()
        self.open_card(card_id)
        held = []

        def hold_snapshot(route):
            held.append((route, route.fetch()))

        self.page.route("**/api/get_board_snapshot?*", hold_snapshot)
        self.page.evaluate("() => { void refreshSnapshot(true); }")
        self.page.wait_for_timeout(150)
        self.assertEqual(len(held), 1)
        self.page.locator("#cardTitle").fill("Saved after held snapshot")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        route, response = held.pop()
        route.fulfill(response=response)
        self.page.wait_for_timeout(150)
        self.assertEqual(
            self.page.evaluate("id => snapshotCardById(id).title", card_id),
            "Saved after held snapshot",
        )

    def test_lost_update_reply_is_read_back_before_success_without_second_write(self) -> None:
        card_id = self.create_card("Lost update before")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Lost update confirmed")

        def lose_reply(route):
            self.assertEqual(route.fetch().status, 200)
            route.abort("failed")

        self.page.route("**/api/update_card", lose_reply)
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(self.stored_card(card_id)["title"], "Lost update confirmed")

    def start_unlinked_creation(self, title):
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill(title)
        self.page.locator("#cardDescriptionEditor").fill("Do not replace this draft")

    def save_unlinked_creation(self):
        self.page.locator("#saveCardButton").click()
        self.finish_save()

    def test_lost_create_reply_keeps_draft_and_never_blindly_recreates_card(self) -> None:
        title = "Synthetic duplicate titles"
        duplicate = self.create_card(title, description="Do not replace this draft")
        self.start_unlinked_creation(title)
        requests = []
        saved = []
        reads = []

        def lose_first(route):
            requests.append(route.request.post_data_json)
            if len(requests) == 1:
                response = route.fetch()
                self.assertEqual(response.status, 200)
                saved.append(response.json()["data"]["card"]["id"])
                route.abort("failed")
            else:
                route.continue_()

        def read_card(route):
            reads.append(route.request.url.split("card_id=")[1])
            route.continue_()

        self.page.route("**/api/get_card?card_id=*", read_card)
        self.page.route("**/api/create_card", lose_first)
        self.save_unlinked_creation()
        self.assert_card_open()
        self.assertFalse(self.page.evaluate("state.editingId"))
        self.assertEqual(self.page.locator("#cardTitle").input_value(), title)
        self.page.locator("#cardTitle").fill("Changed after lost response")
        self.save_unlinked_creation()
        self.assert_card_open()
        self.assertEqual(len(requests), 1)
        self.page.locator("#cardTitle").fill(title)
        self.save_unlinked_creation()
        self.assertEqual(len(requests), 2)
        self.assertTrue(requests[0]["idempotency_key"])
        self.assertEqual(requests[1], requests[0] | {"receipt_only": True})
        self.assertEqual(reads, saved)
        self.assertNotEqual(duplicate, saved[0])
        self.assert_card_closed()
        self.assertEqual(
            {c["id"] for c in self.runtime.service.get_cards()["cards"] if c["title"] == title},
            {duplicate, saved[0]},
        )
        self.assertEqual(self.stored_card(saved[0])["client_id"], "")

    def test_lost_request_and_missing_receipt_cannot_recreate_an_unlinked_card(self):
        title = "Synthetic missing receipt"
        self.start_unlinked_creation(title)
        requests = []
        codes = []

        def miss(route):
            body = route.request.post_data_json
            requests.append(body)
            if len(requests) == 1:
                route.abort("failed")
            else:
                response = route.fetch()
                codes.append(response.status)
                route.fulfill(response=response)

        self.page.route("**/api/create_card", miss)
        for _ in range(3):
            self.save_unlinked_creation()
            self.assert_card_open()
            self.assertFalse(self.page.evaluate("state.editingId"))
        self.assertEqual(codes, [409, 409])
        self.assertTrue(requests[0]["idempotency_key"])
        self.assertEqual(requests[1:], [requests[0] | {"receipt_only": True}] * 2)
        self.assertFalse(
            any(c["title"] == title for c in self.runtime.service.get_cards()["cards"])
        )
        self.assertEqual(
            self.page.evaluate("getCardDescriptionValue()"), "Do not replace this draft"
        )

    def test_partial_unlinked_success_cannot_close_draft_or_adopt_wrong_created_card(self):
        title = "Synthetic partial receipt"
        self.start_unlinked_creation(title)
        requests = []
        saved = []

        def change_response(route):
            requests.append(route.request.post_data_json)
            response = route.fetch()
            reply = response.json()
            card = reply["data"]["card"]
            if len(requests) == 1:
                saved.append(card["id"])
                reply["data"]["card"] = {k: card[k] for k in ("id", "updated_at")}
            elif len(requests) == 2:
                reply["data"].pop("replayed", None)
            elif len(requests) == 3:
                card["id"] = "00000000-0000-4000-8000-000000000001"
            route.fulfill(response=response, json=reply)

        self.page.route("**/api/create_card", change_response)
        for _ in range(3):
            self.save_unlinked_creation()
            self.assert_card_open()
            self.assertFalse(self.page.evaluate("state.editingId"))
            self.assertEqual(
                self.page.evaluate("getCardDescriptionValue()"), "Do not replace this draft"
            )
        self.save_unlinked_creation()
        self.assert_card_closed()
        self.assertEqual(requests[1:], [requests[0] | {"receipt_only": True}] * 3)
        self.assertEqual(
            [c["id"] for c in self.runtime.service.get_cards()["cards"] if c["title"] == title],
            saved,
        )

    def test_later_edit_cannot_be_accepted_as_unlinked_creation_receipt(self):
        title = "Synthetic second editor"
        self.start_unlinked_creation(title)
        requests = []
        saved = []

        def lose_first(route):
            requests.append(route.request.post_data_json)
            if len(requests) == 1:
                response = route.fetch()
                self.assertEqual(response.status, 200)
                saved.append(response.json()["data"]["card"])
                route.abort("failed")
            else:
                route.continue_()

        self.page.route("**/api/create_card", lose_first)
        self.save_unlinked_creation()
        self.assert_card_open()
        self.runtime.service.update_card(
            {
                "source": "ui",
                "actor_name": "admin",
                "card_id": saved[0]["id"],
                "expected_updated_at": saved[0]["updated_at"],
                "description": "Different editor",
            }
        )
        self.save_unlinked_creation()
        self.assert_card_open()
        self.assertEqual(requests[1:], [requests[0] | {"receipt_only": True}])
        self.assertFalse(self.page.evaluate("state.editingId"))
        self.assertEqual(
            self.page.evaluate("getCardDescriptionValue()"), "Do not replace this draft"
        )
        self.assertEqual(self.stored_card(saved[0]["id"])["description"], "Different editor")
        self.assertNotIn("update_card", self.writes)

    def test_lost_linked_create_reply_checks_receipt_and_reads_exact_card(self) -> None:
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("Lost link confirmed")
        client = self.runtime.service.get_client({"client_id": self.runtime.client_id})["client"]
        self.page.evaluate("client => applyClientSuggestionToVehicleProfile(client)", client)
        requests = []
        saved = []

        def lose_reply(route):
            requests.append(route.request.post_data_json)
            if len(requests) == 1:
                response = route.fetch()
                self.assertEqual(response.status, 200)
                saved.append(response.json()["data"]["card"]["id"])
                route.abort("failed")
            else:
                route.continue_()

        self.page.route("**/api/create_card", lose_reply)
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "Lost link confirmed")
        self.page.locator("#cardTitle").fill("Edited after lost response")
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(len(requests), 1)
        self.page.locator("#cardTitle").fill("Lost link confirmed")
        with self.page.expect_request("**/api/get_card?card_id=" + saved[0]):
            self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertFalse(self.page.locator("#cardModal").is_visible())
        self.assertTrue(requests[0]["idempotency_key"])
        self.assertEqual(requests[1], requests[0] | {"receipt_only": True})
        self.assertEqual(self.writes.count("link_card_to_client"), 0)
        self.assertEqual(self.stored_card(saved[0])["client_id"], self.runtime.client_id)
        self.assertEqual(
            sum(
                card["title"] == "Lost link confirmed"
                for card in self.runtime.service.get_cards()["cards"]
            ),
            1,
        )

    def test_stalled_module_load_restores_controls_and_cannot_write_on_late_load(self) -> None:
        self.context.add_init_script(
            "const originalTimeout = window.setTimeout; "
            "window.setTimeout = (fn, ms, ...args) => originalTimeout(fn, ms === 15000 ? 150 : ms, ...args);"
        )
        card_id = self.create_card("Cold save module")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Cold save module draft")
        module_path = self.page.evaluate("BOARD_MODULE_MANIFEST.card_save")
        held = []
        self.page.route("**" + module_path, lambda route: held.append(route))
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertTrue(self.page.locator("#cardTitle").is_editable())
        self.assertFalse(self.page.locator("#saveCardButton").is_disabled())
        held.pop().continue_()
        self.page.wait_for_timeout(100)
        self.assertEqual(self.writes.count("update_card"), 0)
        self.assertEqual(self.stored_card(card_id)["title"], "Cold save module")
        self.page.unroute("**" + module_path)
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.stored_card(card_id)["title"], "Cold save module draft")

    def test_one_click_waits_for_own_reply_and_freezes_conflicting_edits(self) -> None:
        card_id = self.create_card("Save lock before", description="Original full description")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Save lock after")
        held = []
        self.page.route("**/api/update_card", lambda route: held.append(route))
        self.page.locator("#saveCardButton").click()
        self.page.wait_for_function("state.cardSaveInFlight")
        self.page.wait_for_timeout(60)
        self.assert_card_open()
        self.assertTrue(self.page.locator("#cardTitle").is_disabled())
        self.assertEqual(
            self.page.locator("#cardDescriptionEditor").get_attribute("contenteditable"),
            "false",
        )
        # Repeated dispatch and close attempts exercise the actual event handlers.
        self.page.evaluate("els.saveCardButton.click(); closeCardModal();")
        self.assertEqual(len(held), 1)
        self.assertEqual(self.writes.count("update_card"), 1)
        held.pop().continue_()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.stored_card(card_id)["title"], "Save lock after")
        self.assertFalse(self.page.locator("#cardTitle").is_disabled())

    def test_single_create_includes_observed_client_and_selected_vehicle(self) -> None:
        service = self.runtime.service
        client = service.create_client({"display_name": "Synthetic buyer"})["client"]
        vehicle = service.upsert_client_vehicle(
            {
                "client_id": client["id"],
                "vehicle": {"vehicle": "Synthetic sedan", "license_plate": "A123AA"},
            }
        )["vehicle"]
        client = service.get_client({"client_id": client["id"]})["client"]
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("One write with selected vehicle")
        self.page.evaluate(
            "client => applyClientSuggestionToVehicleProfile(client,client.vehicles[0])", client
        )
        requests = self.watch_card_creations()
        with self.page.expect_response("**/api/create_card") as created:
            self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(created.value.status, 200)
        body = created.value.request.post_data_json
        self.assertEqual(body["expected_client_updated_at"], client["updated_at"])
        self.assertEqual(body["client_id"], client["id"])
        self.assertEqual(body["client_vehicle_id"], vehicle["id"])
        self.assertFalse(body["create_vehicle_from_card"])
        card = self.stored_card(created.value.json()["data"]["card"]["id"])
        self.assertEqual(card["client_id"], client["id"])
        self.assertEqual(card["client_vehicle_id"], vehicle["id"])
        self.assertFalse(self.page.locator("#cardModal").is_visible())
        self.assert_receipt_checks(requests, 1)
        self.assertEqual(self.writes.count("update_card"), 0)
        self.assertEqual(self.writes.count("link_card_to_client"), 0)

    def test_new_vehicle_wrong_readback_id_rechecks_without_another_vehicle(self):
        service = self.runtime.service
        client = service.create_client({"display_name": "SYNTHETIC RECEIPT"})["client"]
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("Synthetic new vehicle")
        self.page.locator('[data-vehicle-field-input="display_name"]').fill("Honda Civic")
        self.page.evaluate(
            "c => applyClientSuggestionToVehicleProfile(c,null,{createNewVehicle:true})", client
        )
        seen = []

        def wrong_card(route):
            if not route.request.post_data_json.get("receipt_only") or seen:
                return route.continue_()
            reply = route.fetch().json()
            seen.append(reply["data"]["card"]["id"])
            reply["data"]["card"]["id"] = "other-card"
            route.fulfill(json=reply)

        requests = self.watch_card_creations()
        self.page.route("**/api/create_card", wrong_card)
        with self.page.expect_response("**/api/create_card") as original:
            self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertFalse(self.page.evaluate("state.editingId"))
        self.assertEqual(original.value.status, 200)
        card = original.value.json()["data"]["card"]
        self.assertTrue(card["client_vehicle_id"])
        self.assertEqual(seen, [card["id"]])
        self.assert_receipt_checks(requests, 1)
        with (
            self.page.expect_request("**/api/get_card?card_id=" + card["id"]),
            self.page.expect_request("**/api/create_card") as check,
        ):
            self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(
            check.value.post_data_json,
            original.value.request.post_data_json | {"receipt_only": True},
        )
        self.assert_receipt_checks(requests, 2)
        vehicles = service.get_client({"client_id": client["id"]})["client"]["vehicles"]
        self.assertEqual([v["id"] for v in vehicles], [card["client_vehicle_id"]])
        self.assertNotIn("link_card_to_client", self.writes)

    def test_native_version_conflict_preserves_draft_and_restores_controls(self) -> None:
        card_id = self.create_card("Conflict before")
        next_id = self.create_card("Unrelated card")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Retained conflicting draft")
        self.runtime.service.update_card(
            {"card_id": card_id, "title": "Other user's title", "actor_name": "other"}
        )
        self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(
            self.page.locator("#cardTitle").input_value(), "Retained conflicting draft"
        )
        self.assertTrue(self.page.locator("#cardTitle").is_editable())
        self.assertFalse(self.page.locator("#saveCardButton").is_disabled())
        self.assertEqual(self.stored_card(card_id)["title"], "Other user's title")
        self.assertEqual(self.writes.count("update_card"), 1)
        alert = self.page.locator('#cardModal .dialog__foot--card [role="alert"]')
        self.assertTrue(alert.is_visible())
        self.assertIn("Правки не сохранены", alert.inner_text())
        self.page.evaluate("resetCardModalState(); popModal('card')")
        self.open_card(next_id)
        self.assertFalse(alert.is_visible())

    def test_same_card_repair_workspace_refresh_does_not_cancel_confirmed_save(self) -> None:
        card_id = self.create_card("Workspace save before")
        self.load_board()
        self.open_card(card_id)
        self.page.locator("#cardTitle").fill("Workspace save after")
        held = []
        self.page.route("**/api/update_card", lambda route: held.append(route))
        self.page.locator("#saveCardButton").click()
        self.page.wait_for_function("state.cardSaveInFlight")
        self.page.wait_for_timeout(60)
        self.page.evaluate("refreshRepairOrderEntry(state.activeCard)")
        held.pop().continue_()
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.stored_card(card_id)["title"], "Workspace save after")

    def test_reply_for_closed_workspace_cannot_touch_next_card(self) -> None:
        first = self.create_card("Previous save workspace")
        second = self.create_card("Next save workspace")
        self.load_board()
        self.open_card(first)
        self.page.locator("#cardTitle").fill("Previous request saved")
        held = []
        self.page.route("**/api/update_card", lambda route: held.append(route))
        self.page.locator("#saveCardButton").click()
        self.page.wait_for_function("state.cardSaveInFlight")
        self.page.wait_for_timeout(60)
        # Model a session/UI reset, which legitimately invalidates the old workspace.
        self.page.evaluate("resetCardModalState(); popModal('card')")
        self.open_card(second)
        self.page.locator("#cardTitle").fill("Next card draft")
        held.pop().continue_()
        self.page.wait_for_timeout(150)
        self.assert_card_open()
        self.assertEqual(self.page.evaluate("state.editingId"), second)
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "Next card draft")
        self.assertEqual(self.stored_card(second)["title"], "Next save workspace")

    def test_truncated_compact_reply_preserves_draft_and_checks_saved_version(self):
        card_id = self.create_card("Original")
        self.load_board()
        self.open_card(card_id)
        self.page.fill("#cardTitle", "Complete reply required")

        def partial(route):
            reply = route.fetch()
            body = reply.json()
            card = body["data"]["card"]
            body["data"]["card"] = {key: card[key] for key in ("id", "updated_at")}
            route.fulfill(response=reply, json=body)

        self.page.route("**/api/update_card", partial)
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(self.page.input_value("#cardTitle"), "Complete reply required")
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(self.stored_card(card_id)["title"], "Complete reply required")

    def test_earlier_noop_cannot_confirm_changed_description(self):
        card_id = self.create_card("Original", description="Before")
        self.load_board()
        self.open_card(card_id)
        prior = self.runtime.service.update_card(
            {"card_id": card_id, "title": "Original", "response_mode": "compact"}
        )
        self.assertFalse(prior["meta"]["changed"])
        self.page.fill("#cardDescriptionEditor", "Keep this new description")
        self.page.route(
            "**/api/update_card", lambda route: route.fulfill(json={"ok": True, "data": prior})
        )
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(
            self.page.locator("#cardDescriptionEditor").inner_text(), "Keep this new description"
        )
        self.assertEqual(self.stored_card(card_id)["description"], "Before")
        self.assertEqual(self.writes.count("update_card"), 1)

    def test_mismatched_update_receipt_keeps_draft(self):
        card_id = self.create_card("Original")
        self.load_board()
        self.open_card(card_id)
        before = self.stored_card(card_id)
        self.page.fill("#cardTitle", "Saved with new version")

        def wrong_version(route):
            reply = route.fetch()
            body = reply.json()
            body["data"]["meta"]["verification"]["updated_at"] = before["updated_at"]
            route.fulfill(response=reply, json=body)

        self.page.route("**/api/update_card", wrong_version)
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_open()
        self.assertEqual(self.page.input_value("#cardTitle"), "Saved with new version")
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)

    def test_late_save_does_not_roll_back_a_newer_board_revision(self):
        for mobile, lost_reply in ((False, False), (True, False), (False, True)):
            with self.subTest(mobile=mobile, lost_reply=lost_reply):
                card_id = self.create_card("Before two edits")
                self.page.set_viewport_size({"width": 390 if mobile else 1440, "height": 860})
                self.load_board()
                if mobile:
                    self.page.locator(f'[data-mobile-card-id="{card_id}"]').click()
                    self.page.wait_for_function("!state.mobileCardLoading && !!state.mobileCardId")
                else:
                    self.open_card(card_id)
                field = "#mobileCardTitleInput" if mobile else "#cardTitle"
                save = "#mobileCardSaveButton" if mobile else "#saveCardButton"
                self.page.fill(field, "First edit")
                route = self.hold_order_request("update_card", save)
                reply = route.fetch()
                self.assertEqual(reply.status, 200)
                first = reply.json()["data"]["card"]
                self.assertEqual(first["title"], "First edit")
                if lost_reply:
                    held_read = self.stored_card(card_id)
                second = self.runtime.service.update_card(
                    {
                        "card_id": card_id,
                        "expected_updated_at": first["updated_at"],
                        "title": "Second edit",
                        "source": "mcp",
                    }
                )["card"]
                self.page.evaluate("refreshSnapshot(true)")
                revision = "id => snapshotCardById(id).updated_at"
                self.assertEqual(self.page.evaluate(revision, card_id), second["updated_at"])
                if lost_reply:
                    self.page.route(
                        "**/api/get_card?**",
                        lambda read: read.fulfill(json={"ok": True, "data": {"card": held_read}}),
                    )
                    route.abort("failed")
                else:
                    route.fulfill(response=reply)
                self.page.unroute("**/api/update_card")
                self.page.wait_for_function("!state.cardSaveInFlight && !state.mobileCardSaving")
                if lost_reply:
                    self.page.unroute("**/api/get_card?**")
                self.assertEqual(self.page.evaluate(revision, card_id), second["updated_at"])
                self.assertEqual(self.page.input_value(field), "First edit")
                self.assertEqual(self.stored_card(card_id)["title"], "Second edit")
                self.assertNotEqual(
                    self.page.evaluate("id => state.fullCardCache.get(id)?.updated_at", card_id),
                    first["updated_at"],
                )
                if mobile:
                    self.assertTrue(self.page.locator(save).is_disabled())
                else:
                    self.assert_card_open()

    def test_unchanged_compact_reply_closes_without_extra_read(self):
        card_id = self.create_card("No changes", description="Still the same")
        self.load_board()
        self.open_card(card_id)
        reads = []
        self.page.on(
            "request", lambda req: reads.append(req.url) if "/api/get_card?" in req.url else None
        )
        self.page.click("#saveCardButton")
        self.finish_save()
        self.assert_card_closed()
        self.assertEqual(self.writes.count("update_card"), 1)
        self.assertEqual(reads, [])

    def replace_initial_create_reply(self, other_id):
        saved = []

        def reply(route):
            payload = route.fetch().json()
            card = payload["data"]["card"]
            saved.append(card["id"])
            other = self.runtime.service.get_card({"card_id": other_id})["card"]
            for field in ("title", "column", "description", "client_id", "client_vehicle_id"):
                self.assertEqual(card[field], other[field])
            self.assertNotEqual(card["id"], other_id)
            payload["data"]["card"] = other
            route.fulfill(json=payload)

        self.page.route("**/api/create_card", reply, times=1)
        return saved

    def test_matching_existing_card_cannot_confirm_an_unlinked_create(self):
        title = "Synthetic identical draft"
        other = self.create_card(title, description="Do not replace this draft")
        self.start_unlinked_creation(title)
        requests = self.watch_card_creations()
        saved = self.replace_initial_create_reply(other)

        for checks in (1, 2):
            self.save_unlinked_creation()
            self.assert_card_open()
            self.assertFalse(self.page.evaluate("state.editingId"))
            self.assertEqual(self.page.locator("#cardTitle").input_value(), title)
            self.assertEqual(
                self.page.locator("#cardDescriptionEditor").inner_text(),
                "Do not replace this draft",
            )
            self.assert_receipt_checks(requests, checks)
        self.assertEqual(len(saved), 1)
        self.assertEqual(self.stored_card(saved[0])["title"], title)
        self.assertNotIn("update_card", self.writes)

    def test_order_cannot_target_an_identical_card_of_the_same_client(self):
        service = self.runtime.service
        title = "Synthetic identical linked order"
        client_id = service.create_client({"display_name": "Synthetic receipt"})["client"]["id"]
        vehicle = service.upsert_client_vehicle(
            {
                "client_id": client_id,
                "vehicle": {"vehicle": "Synthetic sedan", "license_plate": "A123AA"},
            }
        )["vehicle"]
        other = self.create_card(title, client_id=client_id, client_vehicle_id=vehicle["id"])
        client = service.get_client({"client_id": client_id})["client"]
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill(title)
        self.page.evaluate("c => applyClientSuggestionToVehicleProfile(c,c.vehicles[0])", client)
        self.page.locator("#repairOrderButton").click()
        self.page.locator("#repairOrderModal.is-open").wait_for()
        self.page.locator("#repairOrderClient").fill("SYNTHETIC ORDER DRAFT")
        before = self.stored_card(other)["updated_at"]
        requests = self.watch_card_creations()
        saved = self.replace_initial_create_reply(other)

        for checks in (1, 2):
            self.page.locator("#repairOrderSaveButton").click()
            self.page.wait_for_function("!state.repairOrderSaveInFlight")
            self.assertNotIn("update_repair_order", self.writes)
            self.assertFalse(self.page.evaluate("state.editingId"))
            self.assertEqual(
                self.page.locator("#repairOrderClient").input_value(), "SYNTHETIC ORDER DRAFT"
            )
            self.assert_receipt_checks(requests, checks)
        self.assertEqual(len(saved), 1)
        self.assertEqual(self.stored_card(other)["updated_at"], before)
        self.assertEqual(self.stored_card(saved[0])["client_vehicle_id"], vehicle["id"])
