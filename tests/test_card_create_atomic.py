import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from tests.source_path_support import ensure_source_path

ensure_source_path()
from minimal_kanban.services.card_service import CardService, ServiceError
from minimal_kanban.storage import change_feed_projection
from minimal_kanban.storage.json_store import JsonStore
from tests.services_case import CardServiceCase


class AtomicCardCreateTests(CardServiceCase):
    def setUp(self):
        super().setUp()
        client = self.service.create_client(
            {"display_name": "Synthetic", "vehicles": [{"vehicle": "Synthetic Car"}]}
        )["client"]
        self.request = {
            "title": "Synthetic",
            "client_id": client["id"],
            "client_vehicle_id": client["vehicles"][0]["id"],
            "expected_client_updated_at": client["updated_at"],
            "source": "mcp",
            "idempotency_key": "synthetic.create.request.123",
        }

    def test_lookup_without_receipt_cannot_create_and_old_revision_cannot_link(self):
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as exc:
            self.service.create_card(self.request | {"receipt_only": True})
        self.assertEqual(exc.exception.code, "card_create_receipt_missing")
        with self.assertRaises(ServiceError):
            self.service.create_card(
                {"title": "Unversioned", "client_id": self.request["client_id"]},
                require_client_revision=True,
            )
        self.assertEqual(before, self.state_file.read_bytes())
        saved = self.service.create_card(self.request)
        after = self.state_file.read_bytes()
        replay = self.service.create_card(self.request | {"receipt_only": True})
        self.assertEqual(saved["card"]["id"], replay["card"]["id"])
        self.assertEqual(after, self.state_file.read_bytes())

    def test_replays_across_restart_without_relink_or_second_notification(self):
        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(self.service.create_card, [self.request] * 2)
        self.assertEqual(first["card"]["id"], second["card"]["id"])
        self.assertEqual(1, sum(bool(data.get("replayed")) for data in (first, second)))
        self.assertEqual(first["card"]["client_vehicle_id"], self.request["client_vehicle_id"])
        self.assertEqual(first["card"]["client_id"], self.request["client_id"])
        self.assertNotIn(self.request["idempotency_key"], self.state_file.read_text())
        service = CardService(
            JsonStore(state_file=self.state_file, logger=self.logger), self.logger
        )
        replay = service.create_card(self.request)
        self.assertTrue(replay["replayed"])
        self.assertEqual(first["card"]["id"], replay["card"]["id"])
        for field in ("title", "actor_name"):
            with self.assertRaises(ServiceError) as caught:
                service.create_card({**self.request, field: "different"})
            self.assertEqual("card_create_idempotency_conflict", caught.exception.code)

    def test_unlinked_receipt_reads_same_card_after_restart_without_writing(self):
        body = {
            "source": "ui",
            "actor_name": "admin",
            "title": "Unlinked",
            "idempotency_key": "synthetic-key",
        }
        check = body | {"receipt_only": True}
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as missing:
            self.service.create_card(check)
        self.assertEqual(missing.exception.code, "card_create_receipt_missing")
        self.assertEqual(self.state_file.read_bytes(), before)
        card = self.service.create_card(body)["card"]
        self.assertEqual(card["client_id"], "")
        self.assertEqual(card["client_vehicle_id"], "")
        after = self.state_file.read_bytes()
        fresh = CardService(JsonStore(state_file=self.state_file, logger=self.logger), self.logger)
        replay = fresh.create_card(check)
        self.assertTrue(replay["replayed"])
        self.assertEqual(card["id"], replay["card"]["id"])
        with self.assertRaises(ServiceError) as conflict:
            fresh.create_card(check | {"title": "Another"})
        self.assertEqual(conflict.exception.code, "card_create_idempotency_conflict")
        self.assertEqual(self.state_file.read_bytes(), after)

    def test_wrong_vehicle_or_revision_fails_before_card_is_created(self):
        other = self.service.create_client(
            {"display_name": "Other", "vehicles": [{"vehicle": "Other Car"}]}
        )["client"]
        before = self.state_file.read_bytes()
        for changes in (
            {"client_id": ""},
            {"vehicle": "Synthetic Other"},
            {"vehicle_id": "another-id"},
            {"vehicle_profile": {"vin": "SYNTHET1C12345678"}},
            {"expected_client_updated_at": None},
            {"expected_client_updated_at": "stale"},
            {"client_vehicle_id": other["vehicles"][0]["id"]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ServiceError):
                self.service.create_card({**self.request, **changes})
        self.assertEqual(before, self.state_file.read_bytes())

    def test_audit_redacts_free_text_across_pages(self):
        vin = "SYNTHET1C12345678"
        phone = "+7 900 000 00 00"
        self.service.create_card({"title": f"{vin} {phone}"})
        masked = self.service.audit_client_links({})["cards"][0]
        self.assertNotIn(vin, str(masked))
        self.assertNotIn(phone, str(masked))
        raw = self.service.audit_client_links({"redact_private": False})["cards"][0]
        self.assertIn(vin, raw["title"])

    def test_receipts_remain_private_when_saving_or_previewing_settings(self):
        created = self.service.create_card(self.request)["card"]
        for compact in (False, True):
            with self.subTest(compact=compact):
                snapshot = self.service.get_board_snapshot({"compact": compact})
                self.assertNotIn("card_create_receipts", snapshot["settings"])
        for preview in (True, False):
            with self.subTest(preview=preview):
                data = self.service.update_board_settings({"board_scale": 1.25, "dry_run": preview})
                self.assertEqual(data["settings"]["board_scale"], 1.25)
                self.assertNotIn("card_create_receipts", data["settings"])
        self.assertTrue(self.store.read_bundle()["settings"]["card_create_receipts"])
        replay = self.service.create_card(self.request | {"receipt_only": True})
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["card"]["id"], created["id"])

    def board_events(self, store):
        return [
            event
            for event in store.change_feed_store.raw_events_for_test()
            if event["entity_type"] == "board_settings"
        ]

    def test_receipt_is_not_a_board_edit_and_real_settings_are_still_published(self):
        before = self.board_events(self.store)
        self.service.create_card(self.request)
        self.assertEqual(self.board_events(self.store), before)
        self.service.update_board_settings({"board_scale": 1.25})
        self.assertEqual(len(self.board_events(self.store)), len(before) + 1)

    def test_receipt_rotation_does_not_change_the_board_revision_or_feed(self):
        self.service.create_card(self.request)
        views = [{"compact": value} for value in (True, False)]
        revisions = [self.service.get_board_revision(view)["revision"] for view in views]
        before = self.board_events(self.store)
        data, signature = self.store.read_bundle_with_signature()
        settings = data["settings"]
        receipts = settings["card_create_receipts"]
        receipts.clear()
        self.store.write_bundle(
            columns=data["columns"],
            cards=data["cards"],
            events=data["events"],
            settings=settings,
            expected_signature=signature,
        )
        self.assertFalse(self.store.read_bundle()["settings"]["card_create_receipts"])
        self.assertEqual(
            [self.service.get_board_revision(view)["revision"] for view in views], revisions
        )
        self.assertEqual(self.board_events(self.store), before)
        with self.assertRaises(ServiceError) as exc:
            self.service.create_card(self.request | {"receipt_only": True})
        self.assertEqual(exc.exception.code, "card_create_receipt_missing")

    def check_receipt_projection_upgrade(self, *, changed):
        # Simulate a baseline made by the preceding version with receipts in the settings digest.
        old = change_feed_projection._INTERNAL_SETTING_KEYS - {"card_create_receipts"}
        with patch.object(change_feed_projection, "_INTERNAL_SETTING_KEYS", old):
            created = self.service.create_card(self.request)["card"]
        before = self.board_events(self.store)
        if changed:
            data = json.loads(self.state_file.read_bytes())
            data["settings"]["board_scale"] = 1.25
            self.state_file.write_text(json.dumps(data), encoding="utf-8")
        self.store.close()
        fresh = JsonStore(state_file=self.state_file, logger=self.logger)
        self.addCleanup(fresh.close)
        fresh.reconcile_change_feed()
        self.assertEqual(len(self.board_events(fresh)), len(before) + int(changed))
        service = CardService(fresh, self.logger)
        replay = service.create_card(self.request | {"receipt_only": True})
        self.assertTrue(replay["replayed"])
        self.assertEqual(created["id"], replay["card"]["id"])
        service.create_card(
            {"title": "Second", "idempotency_key": "second.synthetic.create", "source": "mcp"}
        )
        self.assertEqual(len(self.board_events(fresh)), len(before) + int(changed))

    def test_receipt_projection_upgrade_has_no_false_setting_update(self):
        self.check_receipt_projection_upgrade(changed=False)

    def test_receipt_projection_upgrade_preserves_a_concurrent_public_edit(self):
        self.check_receipt_projection_upgrade(changed=True)


class LedgerReceiptTests(CardServiceCase):
    def test_append_payment_rejects_duplicates_and_keeps_previous_transactions(self):
        box = self.service.create_cashbox({"name": "Наличный"})["cashbox"]
        card = self.service.create_card({"title": "Synthetic"})["card"]

        def append(payment_id):
            return self.service.update_repair_order(
                {
                    "card_id": card["id"],
                    "expected_updated_at": card["updated_at"],
                    "expected_cashbox_id": box["id"],
                    "expected_cashbox_updated_at": box["updated_at"],
                    "repair_order": {
                        "append_payment": {
                            "id": payment_id,
                            "amount": "11.11",
                            "cashbox_id": box["id"],
                            "payment_method": "cash",
                        }
                    },
                }
            )

        for key in ("first", "second"):
            result = append(key)
            card = result["card"]
            box = self.service.get_cashbox({"cashbox_id": box["id"]})["cashbox"]
        self.assertEqual(["first", "second"], [p["id"] for p in result["repair_order"]["payments"]])
        txn = result["repair_order"]["payments"][0]["cash_transaction_id"]
        exact = self.service.get_cashbox(
            {"cashbox_id": box["id"], "transaction_limit": 1, "transaction_id": txn}
        )
        self.assertEqual([txn], [row["id"] for row in exact["transactions"]])
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as error:
            append("first")
        self.assertEqual("duplicate_payment", error.exception.code)
        self.assertEqual(before, self.state_file.read_bytes())

    def test_inventory_proof_checks_both_movement_and_line(self):
        import asyncio

        from minimal_kanban.mcp.create_readback import verify_inventory_write

        card = self.service.create_card({"title": "Synthetic"})["card"]
        item = self.service.save_inventory_item(
            {"name": "Synthetic", "quantity": "12", "sale_price": "140"}
        )["item"]
        args = {
            "item_id": item["id"],
            "card_id": card["id"],
            "quantity": "2",
            "expected_card_updated_at": card["updated_at"],
            "expected_updated_at": item["updated_at"],
        }
        written = self.service.write_off_inventory_item(args)

        def verify(operation, arguments, result, missing=""):
            async def read(name, payload):
                if name == "get_repair_order":
                    payload["create_if_missing"] = False
                data = getattr(self.service, name)(payload)
                if missing == "stock" and name == "get_inventory_item":
                    data["movements"] = []
                if missing == "line" and name == "get_repair_order":
                    data["repair_order"]["materials"] = []
                return {"ok": True, "data": data}

            return asyncio.run(
                verify_inventory_write(operation, arguments, {"ok": True, "data": result}, read)
            )["passed"]

        self.assertTrue(verify("write_off_inventory_item", args, written))
        for missing in ("stock", "line"):
            self.assertFalse(verify("write_off_inventory_item", args, written, missing))
        undo = {
            "card_id": card["id"],
            "expected_card_updated_at": written["card"]["updated_at"],
            "expected_updated_at": written["item"]["updated_at"],
            "movement_id": written["movement"]["id"],
        }
        returned = self.service.return_inventory_movement(undo)
        self.assertTrue(verify("return_inventory_movement", undo, returned))
        self.assertFalse(
            verify("return_inventory_movement", {**undo, "movement_id": "different"}, returned)
        )


class StockIdentityTests(CardServiceCase):
    def test_no_phantom_creation_or_converting_units_with_history(self):
        original = self.service.save_inventory_item(
            {
                "name": "Fluid",
                "catalog_number": "T1",
                "unit": "л",
                "quantity": "1",
                "cost_price": "41",
                "sale_price": "82",
            }
        )["item"]
        update = {
            "item_id": original["id"],
            "name": "Fluid renamed",
            "expected_updated_at": original["updated_at"],
        }
        before = self.state_file.read_bytes()
        for changes in ({"item_id": "missing"}, {"item_id": ""}, {"unit": "шт"}):
            with self.subTest(changes), self.assertRaises(ServiceError):
                self.service.save_inventory_item(update | changes)
        self.assertEqual(before, self.state_file.read_bytes())
        current = self.service.save_inventory_item(update)["item"]
        for field in ("unit", "catalog_number", "quantity", "cost_price", "sale_price"):
            self.assertEqual(original[field], current[field])
        card = self.service.create_card({"title": "Test"})["card"]
        used = self.service.write_off_inventory_item(
            {"item_id": current["id"], "card_id": card["id"], "quantity": "1"}
        )
        with self.assertRaises(ServiceError):
            self.service.save_inventory_item(
                update | {"expected_updated_at": used["item"]["updated_at"], "unit": "шт"}
            )
