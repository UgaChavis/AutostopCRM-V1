from __future__ import annotations

# The fixture import sets up the source path.
# ruff: noqa: I001
from tests.services_case import CardServiceCase
from minimal_kanban.services.errors import ServiceError


class RepairOrderRowRevisionTests(CardServiceCase):
    def test_replace_rows_rejects_stale_revision_without_writing(self) -> None:
        for field, operation in (
            ("works", self.service.replace_repair_order_works),
            ("materials", self.service.replace_repair_order_materials),
        ):
            with self.subTest(field=field):
                card = self.service.create_card({"title": f"Revision {field}"})["card"]
                initial_revision = card["updated_at"]
                updated = self.service.update_repair_order(
                    {
                        "card_id": card["id"],
                        "repair_order": {
                            field: [{"name": "Newer", "quantity": "1", "price": "200"}]
                        },
                        "expected_updated_at": initial_revision,
                    }
                )
                current_revision = updated["card"]["updated_at"]
                self.assertNotEqual(initial_revision, current_revision)
                before = self.state_file.read_bytes()
                with self.assertRaises(ServiceError) as error:
                    operation(
                        {
                            "card_id": card["id"],
                            "rows": [{"name": "Stale", "quantity": "1", "price": "100"}],
                            "expected_updated_at": initial_revision,
                        }
                    )
                self.assertEqual(error.exception.code, "card_update_conflict")
                self.assertEqual(error.exception.status_code, 409)
                self.assertEqual(self.state_file.read_bytes(), before)
                self.assertEqual(
                    self.service.get_repair_order({"card_id": card["id"]})["repair_order"][field][
                        0
                    ]["name"],
                    "Newer",
                )

                accepted = operation(
                    {
                        "card_id": card["id"],
                        "rows": [{"name": "Current", "quantity": "1", "price": "300"}],
                        "expected_updated_at": current_revision,
                    }
                )
                self.assertEqual(accepted["repair_order"][field][0]["name"], "Current")
                before = self.state_file.read_bytes()
                with self.assertRaises(ServiceError) as missing:
                    operation(
                        {
                            "card_id": card["id"],
                            "rows": [{"name": "Legacy", "quantity": "1", "price": "400"}],
                        }
                    )
                self.assertEqual(missing.exception.code, "card_update_conflict")
                self.assertEqual(self.state_file.read_bytes(), before)

    def test_revisions_required_before_link_archive_and_row_writes(self):
        card = self.service.create_card({"title": "Synthetic revision"})["card"]
        client = self.service.create_client({"display_name": "Synthetic"})["client"]
        base = {"card_id": card["id"]}
        link = base | {"client_id": client["id"]}
        before = self.state_file.read_bytes()
        for operation, payload, code in (
            (
                "link_card_to_client",
                link | {"expected_client_updated_at": client["updated_at"]},
                "card_update_conflict",
            ),
            (
                "link_card_to_client",
                link | {"expected_card_updated_at": card["updated_at"]},
                "client_update_conflict",
            ),
            ("archive_card", base, "card_update_conflict"),
            ("archive_card", base | {"expected_updated_at": "stale"}, "card_update_conflict"),
            (
                "update_repair_order",
                base | {"repair_order": {"payment_history": []}},
                "card_update_conflict",
            ),
            ("update_card", base | {"repair_order": {"works": []}}, "card_update_conflict"),
        ):
            with self.subTest(operation=operation), self.assertRaises(ServiceError) as error:
                getattr(self.service, operation)(payload)
            self.assertEqual(error.exception.code, code)
            self.assertEqual(error.exception.status_code, 409)
            self.assertEqual(self.state_file.read_bytes(), before)
