"""A chosen vehicle retains its make and model when a later link conflicts."""

from tests.browser_ui_support import UiBrowserTestCase


class ChosenVehicleIdentityBrowserTests(UiBrowserTestCase):
    def exercise(self, name_edits, expected):
        client = self.runtime.service.create_client({"display_name": "SYNTHETIC CHOSEN CLIENT"})[
            "client"
        ]
        vehicle = self.runtime.service.upsert_client_vehicle(
            {
                "client_id": client["id"],
                "vehicle": {
                    "vehicle": "Land Rover Range Rover",
                    "brand": "Land Rover",
                    "model": "Range Rover",
                    "year": 2020,
                },
            }
        )["vehicle"]
        profile = self.runtime.service.get_client({"client_id": client["id"], "order_limit": 5})
        self.assertEqual((vehicle["brand"], vehicle["model"]), ("Land Rover", "Range Rover"))
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("SYNTHETIC NEW CARD")
        self.page.evaluate(
            """profile => {
            state.clientSuggestions = [profile.client];
            state.clientSuggestionProfiles = {[profile.client.id]: profile};
        }""",
            profile,
        )
        self.page.evaluate(
            """async args => {
            const vehicle = state.clientSuggestionProfiles[args.client].vehicles.find(v => v.id === args.vehicle);
            await chooseClientSuggestion(args.client, clientSuggestionVehicleKey(vehicle));
        }""",
            {"client": client["id"], "vehicle": vehicle["id"]},
        )
        name = self.page.locator('[data-vehicle-field-input="display_name"]')
        self.assertEqual(name.input_value(), "Land Rover Range Rover")
        for edit in name_edits:
            name.fill(edit)
            # Dirty calculation reads and normalizes the profile while editing.
            self.page.evaluate("cardModalHasUnsavedChanges()")

        # A stale client must leave the complete draft and its selected make
        # and model available, without creating a detached card.
        self.runtime.service.update_client(
            {"client_id": client["id"], "display_name": "SYNTHETIC REMOTE EDIT"}
        )
        with self.page.expect_response("**/api/create_card") as result:
            self.page.locator("#saveCardButton").click()
        self.page.wait_for_function("!state.cardSaveInFlight")
        self.assertEqual(result.value.status, 409)
        sent = result.value.request.post_data_json
        self.assertEqual(sent["client_vehicle_id"], vehicle["id"])
        sent_profile = sent["vehicle_profile"]
        if name_edits != [""]:
            self.assertEqual(
                (sent_profile["make_display"], sent_profile["model_display"]), expected
            )
        self.assertTrue(self.page.locator("#cardModal").is_visible())
        self.assertEqual(
            name.input_value(), name_edits[-1] if name_edits else "Land Rover Range Rover"
        )
        self.assertNotIn(
            "SYNTHETIC NEW CARD",
            [card["title"] for card in self.runtime.service.get_cards()["cards"]],
        )
        self.assertNotIn("link_card_to_client", self.writes)

    def test_selected_name_survives_link_conflict(self):
        self.exercise([], ("Land Rover", "Range Rover"))

    def test_explicit_name_edit_survives_version_conflict(self):
        self.exercise(["Honda Civic"], ("Honda", "Civic"))

    def test_explicit_name_clear_survives_version_conflict(self):
        self.exercise([""], ("", ""))

    def test_name_edited_then_restored_retains_original_parts(self):
        self.exercise(["Honda Civic", "Land Rover Range Rover"], ("Land Rover", "Range Rover"))

    def test_switch_vehicle_preview_and_cancel_then_success(self):
        client = self.runtime.service.create_client({"display_name": "SYNTHETIC SWITCH CLIENT"})[
            "client"
        ]
        vehicles = [
            self.runtime.service.upsert_client_vehicle(
                {
                    "client_id": client["id"],
                    "vehicle": {
                        "vehicle": name,
                        "brand": brand,
                        "model": model,
                    },
                }
            )["vehicle"]
            for name, brand, model in (
                ("Land Rover Range Rover", "Land Rover", "Range Rover"),
                ("Alfa Romeo Giulia", "Alfa Romeo", "Giulia"),
            )
        ]
        profile = self.runtime.service.get_client({"client_id": client["id"], "order_limit": 5})
        self.load_board()
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("SYNTHETIC CANCEL")
        self.page.evaluate(
            """profile => {state.clientSuggestions=[profile.client]; state.clientSuggestionProfiles={[profile.client.id]:profile}}""",
            profile,
        )
        choose = """async args => {const vehicle=state.clientSuggestionProfiles[args.client].vehicles.find(v=>v.id===args.vehicle); await chooseClientSuggestion(args.client, clientSuggestionVehicleKey(vehicle));}"""
        self.page.evaluate(choose, {"client": client["id"], "vehicle": vehicles[0]["id"]})
        self.assertEqual(self.page.evaluate("state.vehicleSelectedNameBaseline.make"), "Land Rover")
        self.page.evaluate("closeCardModal()")
        self.assertIsNone(self.page.evaluate("state.vehicleSelectedNameBaseline"))
        self.page.locator("[data-create-in]").first.click()
        self.page.locator("#cardTitle").fill("SYNTHETIC SWITCH")
        self.page.evaluate(
            """profile => {state.clientSuggestions=[profile.client]; state.clientSuggestionProfiles={[profile.client.id]:profile}}""",
            profile,
        )
        self.page.evaluate(choose, {"client": client["id"], "vehicle": vehicles[0]["id"]})
        self.page.evaluate(
            """profile => {state.clientSuggestions=[profile.client]; state.clientSuggestionProfiles={[profile.client.id]:profile}}""",
            profile,
        )
        self.page.evaluate(choose, {"client": client["id"], "vehicle": vehicles[1]["id"]})
        self.assertEqual(self.page.evaluate("state.vehicleSelectedNameBaseline.make"), "Alfa Romeo")
        name = self.page.locator('[data-vehicle-field-input="display_name"]')
        self.page.evaluate(
            "state.vehicleProfileDraft.tentative_fields = ['make_display','model_display']"
        )
        name.fill("Honda Civic")
        self.page.evaluate("cardModalHasUnsavedChanges(); refreshVehiclePanel()")
        self.assertEqual(self.page.evaluate("state.vehicleProfileDraft.make_display"), "Honda")
        self.assertIn("Honda", self.page.locator("#vehiclePanelSummary").inner_text())
        name.fill("Alfa Romeo Giulia")
        with self.page.expect_request("**/api/create_card") as sent:
            self.page.click("#saveCardButton")
        self.page.wait_for_function("!state.cardSaveInFlight")
        self.assertEqual(sent.value.response().status, 200)
        self.assertEqual(sent.value.post_data_json["client_vehicle_id"], vehicles[1]["id"])
        self.assertNotIn("link_card_to_client", self.writes)
        vp = sent.value.post_data_json["vehicle_profile"]
        self.assertEqual((vp["make_display"], vp["model_display"]), ("Alfa Romeo", "Giulia"))
        card = sent.value.response().json()["data"]["card"]["id"]
        saved = self.stored_card(card)["vehicle_profile"]
        self.assertEqual((saved["make_display"], saved["model_display"]), ("Alfa Romeo", "Giulia"))
