"""Client linking must use the observed card version."""

from tests.browser_ui_support import UiBrowserTestCase


class CardClientLinkRevisionBrowserTests(UiBrowserTestCase):
    def test_missing_card_revision_does_not_make_created_client_link_uncertain(self):
        card_id = self.create_card("SYNTHETIC CLIENT CREATION CARD")
        self.load_board()
        self.open_card(card_id)
        self.page.evaluate("state.activeCard.updated_at = ''; openCardClientCreateModal()")
        self.page.locator("#cardClientCreateNameInput").fill("SYNTHETIC CREATED CLIENT")
        self.page.locator("#cardClientCreateSaveButton").click()
        self.page.wait_for_function("state.cardClientCreateSaving === false")
        self.assertEqual(self.writes.count("create_client"), 1)
        self.assertEqual(self.writes.count("link_card_to_client"), 0)
        self.assertTrue(self.page.evaluate("Boolean(state.cardClientCreateCheckpoint.clientId)"))
        self.assertEqual(self.page.evaluate("state.cardClientCreateCheckpoint.uncertain"), "")
        self.assertEqual(
            self.page.locator("#cardClientCreateNameInput").input_value(),
            "SYNTHETIC CREATED CLIENT",
        )
        self.assertIn("НЕТ ВЕРСИИ КАРТОЧКИ", self.page.locator("#statusLine").inner_text())
        self.page.locator("#cardClientCreateSaveButton").click()
        self.page.wait_for_function("state.cardClientCreateSaving === false")
        self.assertEqual(self.writes.count("create_client"), 1)
        self.assertEqual(self.writes.count("link_card_to_client"), 0)
        self.assertEqual(self.page.evaluate("state.cardClientCreateCheckpoint.uncertain"), "")

    def test_stale_suggestion_keeps_draft_and_remote_vehicle(self):
        client = self.runtime.service.create_client({"display_name": "SYNTHETIC CLIENT"})["client"]
        vehicle = self.runtime.service.upsert_client_vehicle(
            {
                "client_id": client["id"],
                "vehicle": {"vehicle": "SYNTHETIC VEHICLE", "license_plate": "A111AA"},
            }
        )["vehicle"]
        card_id = self.create_card(
            "SYNTHETIC ORIGINAL", vehicle_profile={"registration_plate": "A111AA"}
        )
        profile = self.runtime.service.get_client({"client_id": client["id"], "order_limit": 5})
        self.load_board()
        self.open_card(card_id)
        version = self.page.evaluate("state.activeCard.updated_at")
        self.page.locator("#cardTitle").fill("SYNTHETIC UNSAVED DRAFT")
        remote = self.runtime.service.update_card(
            {
                "card_id": card_id,
                "expected_updated_at": version,
                "vehicle_profile": {"registration_plate": "B222BB"},
            }
        )["card"]
        self.assertNotEqual(remote["updated_at"], version)
        self.page.evaluate(
            """profile => {
                state.clientSuggestions = [profile.client];
                state.clientSuggestionProfiles = {[profile.client.id]: profile};
            }""",
            profile,
        )
        select = """async id => {
            const profile = state.clientSuggestionProfiles[id];
            const vehicle = profile.vehicles.find(item => !item.card_id);
            await chooseClientSuggestion(id, clientSuggestionVehicleKey(vehicle));
        }"""
        with self.page.expect_response("**/api/link_card_to_client") as response:
            self.page.evaluate(select, client["id"])
        self.assertEqual(response.value.status, 409)
        self.assertEqual(response.value.request.post_data_json["expected_card_updated_at"], version)
        self.assertEqual(
            self.stored_card(card_id)["vehicle_profile"]["registration_plate"], "b222bb"
        )
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "SYNTHETIC UNSAVED DRAFT")
        self.assertEqual(self.page.evaluate("state.pendingCardClientId"), client["id"])
        self.assertEqual(self.page.evaluate("state.pendingCardClientVehicleId"), vehicle["id"])
        self.assertEqual(self.writes.count("link_card_to_client"), 1)

        self.page.evaluate("state.activeCard.updated_at = ''")
        self.page.evaluate(
            """profile => {
                state.clientSuggestions = [profile.client];
                state.clientSuggestionProfiles = {[profile.client.id]: profile};
            }""",
            profile,
        )
        self.page.evaluate(select, client["id"])
        self.assertEqual(self.writes.count("link_card_to_client"), 1)
        self.assertIn("НЕТ ВЕРСИИ КАРТОЧКИ", self.page.locator("#statusLine").inner_text())
        self.assertEqual(self.page.locator("#cardTitle").input_value(), "SYNTHETIC UNSAVED DRAFT")

    def test_client_change_before_card_create_refuses_whole_request(self):
        client = self.runtime.service.get_client({"client_id": self.runtime.client_id})["client"]
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        title = "SYNTHETIC NEW CARD DRAFT"
        self.page.locator("#cardTitle").fill(title)
        self.page.evaluate("client => applyClientSuggestionToVehicleProfile(client)", client)
        self.runtime.service.update_client(
            {"client_id": client["id"], "display_name": "SYNTHETIC REMOTE EDIT"}
        )
        with self.page.expect_response("**/api/create_card") as response:
            self.page.locator("#saveCardButton").click()
        self.finish_save()
        self.assertEqual(response.value.status, 409)
        self.assertEqual(response.value.json()["error"]["code"], "client_update_conflict")
        self.assertEqual(
            response.value.request.post_data_json["expected_client_updated_at"],
            client["updated_at"],
        )
        self.assertEqual(self.writes.count("create_card"), 1)
        self.assertNotIn("link_card_to_client", self.writes)
        self.assertFalse(self.page.evaluate("state.editingId"))
        self.assertNotIn(
            title, [card["title"] for card in self.runtime.service.get_cards()["cards"]]
        )
        self.assertEqual(self.page.locator("#cardTitle").input_value(), title)
        self.assert_card_open()
        self.assertIn("Обновите", self.page.locator("#statusLine").inner_text())
