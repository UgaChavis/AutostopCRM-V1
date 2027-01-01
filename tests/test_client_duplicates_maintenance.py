from __future__ import annotations

import json
import logging
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

if __package__:
    from tests.module_loader_support import load_module_from_file
else:
    from module_loader_support import load_module_from_file

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPT_PATH = ROOT / "scripts" / "client_duplicates_maintenance.py"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.logging_setup import close_logger
from minimal_kanban.services.card_service import CardService
from minimal_kanban.storage.json_store import JsonStore


def load_client_duplicates_module() -> ModuleType:
    return load_module_from_file("client_duplicates_maintenance", SCRIPT_PATH)


class ClientDuplicatesMaintenanceTests(unittest.TestCase):
    def test_loader_restores_previous_module_entry(self) -> None:
        module_name = "client_duplicates_maintenance"
        previous_module = sys.modules.get(module_name)
        had_previous_module = module_name in sys.modules
        sentinel = ModuleType(module_name)
        sys.modules[module_name] = sentinel

        try:
            loaded_module = load_client_duplicates_module()

            self.assertIsNot(loaded_module, sentinel)
            self.assertIs(sys.modules[module_name], sentinel)
        finally:
            if had_previous_module:
                sys.modules[module_name] = previous_module
            else:
                sys.modules.pop(module_name, None)

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.state_file = Path(self.temp_dir.name) / "state.json"
        self.logger = logging.getLogger(f"test.client_duplicates.{self._testMethodName}")
        close_logger(self.logger)
        self.addCleanup(close_logger, self.logger)
        self.logger.addHandler(logging.NullHandler())
        self.logger.propagate = False
        self.store = JsonStore(state_file=self.state_file, logger=self.logger)
        self.service = CardService(self.store, self.logger)
        self.module = load_client_duplicates_module()

    def test_dry_run_reports_exact_phone_name_duplicates(self) -> None:
        first = self.service.create_client(
            {
                "display_name": "Точный дубль",
                "phone": "8 983 154-66-68",
                "vehicles": [{"vehicle": "Kia Spectra", "license_plate": "Т896ТЕ124"}],
            }
        )["client"]
        second = self.service.create_client(
            {
                "client_id": "explicit-duplicate",
                "display_name": "Точный дубль",
                "phone": "+7 983 154-66-68",
                "vehicles": [{"vehicle": "Kia Spectra", "license_plate": "т896те124"}],
            }
        )["client"]
        self.service.create_client({"display_name": "Другой клиент", "phone": "+7 983 154-66-68"})

        plan = self.module.build_client_duplicate_plan(self.state_file)

        self.assertTrue(plan["read_only"])
        self.assertEqual(plan["summary"]["groups_total"], 1)
        group = plan["groups"][0]
        self.assertEqual(
            {group["canonical_id"], *group["duplicate_ids"]}, {first["id"], second["id"]}
        )
        self.assertEqual(group["phone_key"], "79831546668")

    def test_dry_run_reports_phone_only_name_duplicate_with_real_client_phone(self) -> None:
        phone_only = self.service.create_client(
            {
                "display_name": "89504235457",
                "vehicles": [{"vin": "JTMBH31V905017850"}],
            }
        )["client"]
        named = self.service.create_client(
            {
                "display_name": "Анцифиров Вячеслав Геннадьевич",
                "phone": "8 950 423-54-57",
                "vehicles": [
                    {
                        "vehicle": "Toyota Rav 4 2006",
                        "vin": "JTMBH31V905017850",
                        "license_plate": "н104кт124",
                    }
                ],
            }
        )["client"]

        plan = self.module.build_client_duplicate_plan(self.state_file)

        self.assertEqual(plan["summary"]["groups_total"], 1)
        group = plan["groups"][0]
        self.assertEqual(group["phone_key"], "79504235457")
        self.assertEqual(group["name_key"], "phone-only-name:79504235457")
        self.assertEqual(group["canonical_id"], named["id"])
        self.assertEqual(group["duplicate_ids"], [phone_only["id"]])
        self.assertEqual(group["vehicles_to_merge"], 0)

    def test_apply_phone_only_name_duplicate_keeps_richer_existing_vehicle(self) -> None:
        phone_only = self.service.create_client(
            {
                "display_name": "89504235457",
                "vehicles": [{"vin": "JTMBH31V905017850"}],
            }
        )["client"]
        named = self.service.create_client(
            {
                "display_name": "Анцифиров Вячеслав Геннадьевич",
                "phone": "8 950 423-54-57",
                "vehicles": [
                    {
                        "vehicle": "Toyota Rav 4 2006",
                        "vin": "JTMBH31V905017850",
                        "license_plate": "н104кт124",
                    }
                ],
            }
        )["client"]

        result = self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        bundle = self.store.read_bundle()
        clients = {client.id: client for client in bundle["clients"]}

        self.assertTrue(result["applied"])
        self.assertIn(named["id"], clients)
        self.assertNotIn(phone_only["id"], clients)
        self.assertEqual(len(clients[named["id"]].vehicles), 1)
        self.assertEqual(clients[named["id"]].vehicles[0].vehicle, "Toyota Rav 4 2006")
        self.assertEqual(clients[named["id"]].vehicles[0].vin, "JTMBH31V905017850")

    def test_apply_merges_duplicate_clients_relinks_cards_and_creates_backup(self) -> None:
        first = self.service.create_client(
            {
                "display_name": "Клиент для merge",
                "phone": "8 923 378-61-81",
                "vehicles": [{"vehicle": "Nissan Murano", "license_plate": "Х660ТЕ"}],
            }
        )["client"]
        second = self.service.create_client(
            {
                "client_id": "explicit-duplicate",
                "display_name": "Клиент для merge",
                "phone": "+7 923 378-61-81",
                "vehicles": [{"vehicle": "Nissan Murano", "license_plate": "х660те"}],
            }
        )["client"]
        duplicate_card = self.service.create_card(
            {
                "title": "Связанная карточка дубля",
                "vehicle": "Nissan Murano",
                "deadline": {"hours": 2},
            }
        )["card"]
        canonical_card_one = self.service.create_card(
            {
                "title": "Первая карточка канонического клиента",
                "vehicle": "Nissan Murano",
                "deadline": {"hours": 2},
            }
        )["card"]
        canonical_card_two = self.service.create_card(
            {
                "title": "Вторая карточка канонического клиента",
                "vehicle": "Nissan Murano",
                "deadline": {"hours": 2},
            }
        )["card"]
        self.service.link_card_to_client(
            {
                "expected_card_updated_at": self.service.get_card(
                    {"card_id": duplicate_card["id"]}
                )["card"]["updated_at"],
                "expected_client_updated_at": self.service.get_client({"client_id": first["id"]})[
                    "client"
                ]["updated_at"],
                "card_id": duplicate_card["id"],
                "client_id": first["id"],
            }
        )
        self.service.link_card_to_client(
            {
                "expected_card_updated_at": self.service.get_card(
                    {"card_id": canonical_card_one["id"]}
                )["card"]["updated_at"],
                "expected_client_updated_at": self.service.get_client({"client_id": second["id"]})[
                    "client"
                ]["updated_at"],
                "card_id": canonical_card_one["id"],
                "client_id": second["id"],
            }
        )
        self.service.link_card_to_client(
            {
                "expected_card_updated_at": self.service.get_card(
                    {"card_id": canonical_card_two["id"]}
                )["card"]["updated_at"],
                "expected_client_updated_at": self.service.get_client({"client_id": second["id"]})[
                    "client"
                ]["updated_at"],
                "card_id": canonical_card_two["id"],
                "client_id": second["id"],
            }
        )

        result = self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        bundle = self.store.read_bundle()
        clients = {client.id: client for client in bundle["clients"]}
        cards = {stored_card.id: stored_card for stored_card in bundle["cards"]}

        self.assertFalse(result["read_only"])
        self.assertTrue(result["applied"])
        self.assertTrue(Path(result["backup_file"]).exists())
        self.assertEqual(result["summary"]["clients_removed"], 1)
        self.assertEqual(result["summary"]["cards_relinked"], 1)
        self.assertEqual(len(clients), 1)
        self.assertIn(second["id"], clients)
        self.assertNotIn(first["id"], clients)
        self.assertEqual(cards[duplicate_card["id"]].client_id, second["id"])
        self.assertTrue(
            any(event.action == "client_duplicates_merged" for event in bundle["events"])
        )

    def test_apply_backup_does_not_overwrite_existing_backup(self) -> None:
        self.service.create_client(
            {
                "display_name": "Клиент для merge",
                "phone": "8 923 378-61-81",
                "vehicles": [{"vehicle": "Nissan Murano", "license_plate": "Х660ТЕ"}],
            }
        )
        self.service.create_client(
            {
                "client_id": "explicit-duplicate",
                "display_name": "Клиент для merge",
                "phone": "+7 923 378-61-81",
                "vehicles": [{"vehicle": "Nissan Murano", "license_plate": "х660те"}],
            }
        )
        existing_backup = self.state_file.with_name(
            "state.json.backup-client-duplicates-20260601T010203Z"
        )
        existing_backup.write_text("previous backup", encoding="utf-8")
        fixed_now = datetime(2026, 6, 1, 1, 2, 3, tzinfo=UTC)

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed_now if tz is not None else fixed_now.replace(tzinfo=None)

        with patch.object(self.module, "datetime", FixedDateTime):
            result = self.module.apply_client_duplicate_plan(self.state_file, backup=True)

        backup_file = self.state_file.with_name(
            "state.json.backup-client-duplicates-20260601T010203Z-002"
        )
        self.assertEqual(existing_backup.read_text(encoding="utf-8"), "previous backup")
        self.assertEqual(Path(result["backup_file"]), backup_file)
        self.assertTrue(backup_file.exists())

    def _seed_two_profiles(self) -> None:
        for key in ("original", "duplicate"):
            self.service.create_client(
                {"client_id": key, "display_name": "Тестовый профиль", "phone": "+7 000 000-00-11"}
            )

    def test_apply_rejects_a_prepared_plan_if_bytes_change_before_backup(self) -> None:
        self._seed_two_profiles()
        before = self.state_file.read_bytes()
        build = self.module.build_client_duplicate_plan

        def change_name(path):
            plan = build(path)
            data = json.loads(before)
            data["clients"][0]["display_name"] = "Другой профиль"
            path.write_bytes(json.dumps(data).encode())
            return plan

        with (
            patch.object(self.module, "build_client_duplicate_plan", side_effect=change_name),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertEqual(len(json.loads(self.state_file.read_bytes())["clients"]), 2)

    def test_apply_rejects_replacement_after_backup(self) -> None:
        self._seed_two_profiles()
        backup = self.module._backup_state_file
        expected = self.state_file.read_bytes() + b"\n"

        def change_after_backup(path):
            copy = backup(path)
            path.write_bytes(expected)
            return copy

        with (
            patch.object(self.module, "_backup_state_file", side_effect=change_after_backup),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertEqual(self.state_file.read_bytes(), expected)

    def test_apply_never_overwrites_a_concurrent_card_save(self) -> None:
        self._seed_two_profiles()
        previous = self.state_file.read_bytes()
        apply_group = self.module._apply_client_duplicate_group
        committed = []

        def save_another_card(*args, **kwargs):
            result = apply_group(*args, **kwargs)
            self.service.create_card({"title": "Параллельно созданная карточка"})
            committed.append(self.state_file.read_bytes())
            return result

        with (
            patch.object(
                self.module, "_apply_client_duplicate_group", side_effect=save_another_card
            ),
            self.assertRaises(RuntimeError),
        ):
            self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertEqual(committed, [self.state_file.read_bytes()])
        bundle = JsonStore(self.state_file, self.logger).read_bundle()
        self.assertEqual((len(bundle["clients"]), len(bundle["cards"])), (2, 1))
        (backup,) = self.state_file.parent.glob("state.json.backup-client-duplicates-*")
        self.assertEqual(backup.read_bytes(), previous)

    def test_disappearance_after_backup_does_not_recreate_an_empty_board(self) -> None:
        self._seed_two_profiles()
        original = self.state_file.read_bytes()
        backup = self.module._backup_state_file

        def remove_after_backup(path):
            copy = backup(path)
            path.unlink()
            return copy

        with (
            patch.object(self.module, "_backup_state_file", side_effect=remove_after_backup),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertFalse(self.state_file.exists())
        (copy,) = self.state_file.parent.glob("state.json.backup-client-duplicates-*")
        self.assertEqual(copy.read_bytes(), original)

    def _write_merge_sample(self, rows, *, link=None):
        if link:
            self.service.create_card({"title": "Карточка автомобиля"})
        raw = json.loads(self.state_file.read_bytes())
        raw["clients"] = [
            self.module.ClientProfile.from_dict(
                {
                    "id": str(i),
                    "display_name": "Профиль",
                    "phone": "+7 000 000-00-11",
                    **row,
                }
            ).to_storage_dict()
            for i, row in enumerate(rows, 1)
        ]
        if link:
            raw["cards"][0].update(client_id=link[0], client_vehicle_id=link[1])
        self.state_file.write_bytes(
            json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode()
        )
        JsonStore(self.state_file, self.logger).read_bundle()

    def _assert_blocked(self, reason):
        before = self.state_file.read_bytes()
        plan = self.module.build_client_duplicate_plan(self.state_file)
        self.assertIn(reason, [row.get("blocked_reason") for row in plan["groups"]])
        self.assertGreater(plan["summary"]["blocked_groups"], 0)
        self.assertIn(reason, self.module._format_text(plan))
        with self.assertRaisesRegex(ValueError, "review"):
            self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertEqual(self.state_file.read_bytes(), before)
        self.assertEqual(list(self.state_file.parent.glob("*.backup-client-*")), [])

    def test_phone_placeholder_cannot_merge_different_owners_of_a_shared_number(self):
        self._write_merge_sample(
            [
                {"display_name": "Первый клиент"},
                {"display_name": "Второй клиент"},
                {"display_name": "8 000 000-00-11", "phone": ""},
            ]
        )
        self._assert_blocked("shared_phone")

    def test_contract_number_in_a_name_is_not_a_phone_placeholder(self):
        self._write_merge_sample([{}, {"display_name": "Договор 70000000011", "phone": ""}])
        plan = self.module.build_client_duplicate_plan(self.state_file)
        self.assertEqual(plan["groups"], [])

    def test_overlapping_groups_cannot_remove_a_profile_twice(self):
        self._write_merge_sample([{}, {}, {"display_name": "70000000011", "phone": ""}])
        self._assert_blocked("overlapping_groups")

    def test_transitive_phone_links_need_a_common_number(self):
        self._write_merge_sample(
            [
                {},
                {"phones": ["+7 000 000-00-11", "+7 000 000-00-22"]},
                {"phone": "+7 000 000-00-22"},
            ]
        )
        self._assert_blocked("no_common_phone")

    def test_overflow_and_conflicting_vehicle_ids_require_review_before_backup(self):
        cars = [{"id": str(i), "vehicle": f"Машина {i}"} for i in range(50)]
        self._write_merge_sample(
            [
                {"vehicles": cars},
                {"vehicles": [{"id": "extra", "vehicle": "Ещё одна"}]},
            ]
        )
        self._assert_blocked("vehicle_limit")
        self._write_merge_sample(
            [
                {"vehicles": [cars[0]]},
                {"vehicles": [{"id": "0", "vehicle": "Другая машина"}]},
            ]
        )
        self._assert_blocked("vehicle_id_conflict")

    def test_a_plate_match_is_insufficient_if_vehicle_details_conflict(self):
        self._write_merge_sample(
            [
                {"vehicles": [{"id": "a", "vehicle": "Одна", "license_plate": "Т001ТЕ00"}]},
                {"vehicles": [{"id": "b", "vehicle": "Другая", "license_plate": "Т001ТЕ00"}]},
            ]
        )
        self._assert_blocked("vehicle_conflict")

    def test_merge_maps_a_partial_vehicle_to_a_richer_canonical_vehicle(self):
        common = {"vehicle": "Автомобиль", "license_plate": "Т001ТЕ00"}
        self._write_merge_sample(
            [
                {"vehicles": [{**common, "brand": "Марка", "id": "full"}]},
                {
                    "display_name": "70000000011",
                    "phone": "",
                    "vehicles": [{**common, "id": "short"}],
                },
            ],
            link=("2", "short"),
        )
        result = self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        self.assertTrue(result["applied"])
        stored = JsonStore(self.state_file, self.logger).read_bundle()
        (card,) = stored["cards"]
        (client,) = stored["clients"]
        self.assertEqual((card.client_id, card.client_vehicle_id), (client.id, "full"))
        self.assertEqual([(v.id, v.brand) for v in client.vehicles], [("full", "Марка")])

    def test_merge_rejects_a_missing_vehicle_reference(self):
        self._write_merge_sample([{}, {}], link=("2", "gone"))
        self._assert_blocked("vehicle_link_missing")

    def test_preserve_secondary_email_and_both_comments(self):
        self._write_merge_sample(
            [
                {"emails": ["one@example.invalid", "two@example.invalid"], "comment": "Один"},
                {"emails": ["two@example.invalid", "three@example.invalid"], "comment": "Два"},
            ]
        )
        self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        (client,) = JsonStore(self.state_file, self.logger).read_bundle()["clients"]
        self.assertCountEqual(
            client.emails, [f"{k}@example.invalid" for k in ("one", "two", "three")]
        )
        self.assertCountEqual(client.comment.splitlines(), ["Один", "Два"])

    def test_four_emails_or_conflicting_company_fields_cannot_be_silently_lost(self):
        self._write_merge_sample(
            [
                {"emails": ["one@example.invalid", "two@example.invalid"]},
                {"emails": ["three@example.invalid", "four@example.invalid"]},
            ]
        )
        self._assert_blocked("contact_limit")
        self._write_merge_sample(
            [
                {"client_type": "ooo", "short_name": "Название", "inn": "0000000011"},
                {"client_type": "ooo", "short_name": "Название", "inn": "0000000022"},
            ]
        )
        self._assert_blocked("profile_conflict")

    def test_long_numeric_name_cannot_match_by_its_last_digits(self):
        self._write_merge_sample([{}, {"display_name": "12370000000011", "phone": ""}])
        plan = self.module.build_client_duplicate_plan(self.state_file)
        self.assertEqual(plan["groups"], [])

    def test_phone_in_last_name_cannot_displace_the_named_client(self):
        self._write_merge_sample(
            [
                {"display_name": "Имя клиента"},
                {"last_name": "70000000011", "display_name": "", "phone": ""},
            ]
        )
        self.module.apply_client_duplicate_plan(self.state_file, backup=True)
        (client,) = JsonStore(self.state_file, self.logger).read_bundle()["clients"]
        self.assertEqual(client.name(), "Имя клиента")

    def test_one_blocked_group_keeps_the_whole_plan_read_only(self):
        self._write_merge_sample(
            [
                {},
                {},
                {"display_name": "Один", "phone": "+7 000 000-00-22"},
                {"display_name": "Два", "phone": "+7 000 000-00-22"},
                {"display_name": "70000000022", "phone": ""},
            ]
        )
        self._assert_blocked("shared_phone")
        plan = self.module.build_client_duplicate_plan(self.state_file)
        self.assertEqual(plan["summary"]["clients_to_remove"], 0)
        self.assertEqual(plan["summary"]["groups_total"], 2)

    def test_invalid_legacy_profile_must_not_be_repaired_by_merge(self):
        self._write_merge_sample([{}, {}])
        raw = json.loads(self.state_file.read_bytes())
        raw["clients"][0]["vehicles"] = [{"id": str(i), "vehicle": f"Авто {i}"} for i in range(51)]
        self.state_file.write_bytes(json.dumps(raw).encode())
        self._assert_blocked("incomplete_source")

    def test_excess_phones_or_comment_length_require_review(self):
        self._write_merge_sample(
            [
                {"phones": ["70000000011", "70000000012", "70000000013"]},
                {"phones": ["70000000011", "70000000014"]},
            ]
        )
        self._assert_blocked("contact_limit")
        self._write_merge_sample([{"comment": "Я" * 1500}, {"comment": "Он" * 500}])
        self._assert_blocked("comment_limit")

    def test_a_fourth_contact_outside_legacy_list_keeps_all_data_for_review(self):
        self._write_merge_sample([{}, {}])
        state = json.loads(self.state_file.read_bytes())
        profile = state["clients"][0]
        profile["email"] = "separate@example.invalid"
        profile["emails"] = [f"{i}@example.invalid" for i in range(3)]
        self.state_file.write_bytes(json.dumps(state).encode())
        self._assert_blocked("incomplete_source")

    def test_blocked_cli_shows_review_before_any_merge(self):
        self._write_merge_sample(
            [
                {"display_name": "Один владелец"},
                {"display_name": "Другой владелец"},
                {"display_name": "8 000 000-00-11", "phone": ""},
            ]
        )
        before = self.state_file.read_bytes()
        argv = ["--state-file", str(self.state_file), "--format", "json"]
        for extra in ([], ["--apply", "--backup"]):
            output = StringIO()
            with redirect_stdout(output):
                exit_code = self.module.main([*argv, *extra])
            data = json.loads(output.getvalue())
            if extra:
                self.assertEqual(exit_code, 2)
                self.assertFalse(data["ok"])
                self.assertIn("review", data["error"])
            else:
                self.assertEqual(exit_code, 0)
                self.assertTrue(data["read_only"])
                self.assertEqual(data["groups"][0]["blocked_reason"], "shared_phone")
            self.assertEqual(self.state_file.read_bytes(), before)

    def test_apply_requires_backup(self) -> None:
        with self.assertRaisesRegex(ValueError, "backup"):
            self.module.apply_client_duplicate_plan(self.state_file, backup=False)

    def test_dry_run_invalid_json_does_not_mutate_state_file(self) -> None:
        self.state_file.write_text("{broken", encoding="utf-8")

        with self.assertRaises(json.JSONDecodeError):
            self.module.build_client_duplicate_plan(self.state_file)

        self.assertEqual(self.state_file.read_text(encoding="utf-8"), "{broken")
        self.assertEqual(list(self.state_file.parent.glob("state.corrupted*.json")), [])

    def test_dry_run_oversized_state_does_not_mutate_state_file(self) -> None:
        self.state_file.write_text("x" * 16, encoding="utf-8")

        with patch.object(self.module, "STATE_FILE_MAX_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "client duplicates state file is too large"):
                self.module.build_client_duplicate_plan(self.state_file)

        self.assertEqual(self.state_file.read_text(encoding="utf-8"), "x" * 16)
        self.assertEqual(list(self.state_file.parent.glob("state.corrupted*.json")), [])

    def test_state_model_loaders_skip_overflow_records(self) -> None:
        with patch.object(self.module.ClientProfile, "from_dict", side_effect=OverflowError):
            self.assertEqual(self.module._clients_from_state({"clients": [{"id": "bad"}]}), [])

        with patch.object(self.module.Card, "from_dict", side_effect=OverflowError):
            self.assertEqual(self.module._cards_from_state({"cards": [{"id": "bad"}]}), [])

    def test_json_dumps_sanitizes_nonfinite_values(self) -> None:
        encoded = self.module._json_dumps({"ok": True, "value": float("nan"), "ratio": 1.25})

        self.assertNotIn("NaN", encoded)
        self.assertEqual(json.loads(encoded), {"ok": True, "value": None, "ratio": 1.25})

    def test_json_dumps_handles_self_referential_payload(self) -> None:
        payload: dict[str, object] = {"ok": True}
        payload["self"] = payload

        encoded = self.module._json_dumps(payload)
        decoded = json.loads(encoded)
        node = decoded
        for _ in range(8):
            node = node["self"]

        self.assertIsInstance(node, str)

    def test_main_reports_json_error_without_traceback(self) -> None:
        output = StringIO()

        with (
            patch.object(
                self.module,
                "build_client_duplicate_plan",
                side_effect=ValueError("bad state"),
            ),
            redirect_stdout(output),
        ):
            exit_code = self.module.main(["--state-file", str(self.state_file), "--format", "json"])

        payload = json.loads(output.getvalue())
        self.assertEqual(exit_code, 2)
        self.assertFalse(payload["ok"])
        self.assertIn("bad state", payload["error"])


if __name__ == "__main__":
    unittest.main()
