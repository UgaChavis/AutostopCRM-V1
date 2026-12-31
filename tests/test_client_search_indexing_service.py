from __future__ import annotations

# Fixture import selects this checkout before importing application modules.
# ruff: noqa: I001
import json
import os
from unittest.mock import patch

from tests.services_case import CardServiceCase
from minimal_kanban.models import ClientProfile
from minimal_kanban.services import card_service_client_search as search
from minimal_kanban.storage import json_store, readonly_context_snapshot


class ClientSearchIndexingTests(CardServiceCase):
    def test_related_index_only_collects_keys_used_by_cards(self) -> None:
        first = self.service.create_client({"display_name": "SYNTHETIC FIRST"})["client"]
        self.service.create_client({"display_name": "SYNTHETIC SECOND"})
        self.service.create_card(
            {
                "title": "SYNTHETIC CARD",
                "vehicle_profile": {"customer_name": "SYNTHETIC FIRST"},
            }
        )
        indexes = []
        build_index = self.service._client_ids_by_match_key

        def capture(*args, **kwargs):
            result = build_index(*args, **kwargs)
            indexes.append(result)
            return result

        with (
            patch.object(self.service, "_client_ids_by_match_key", side_effect=capture),
            patch.object(
                self.service, "_card_client_values", wraps=self.service._card_client_values
            ) as keys,
        ):
            found = self.service.search_clients({"query": "SYNTHETIC FIRST"})
        self.assertEqual(found["clients"][0]["stats"]["cards_total"], 1)
        self.assertEqual(indexes, [{"synthetic first": {first["id"]}}])
        keys.assert_called_once()

    def test_compact_list_rechecks_file_and_keeps_search_separate(self) -> None:
        self.service.create_client({"display_name": "SYNTHETIC AAA"})
        # Simulate a cold reader after another process published the file.
        self.store._committed_card_source = None
        payload = {"include_stats": False, "limit": 35}
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", True),
            patch.object(
                json_store, "read_bytes_limited", wraps=json_store.read_bytes_limited
            ) as read,
            patch.object(self.store, "_decode_state", wraps=self.store._decode_state) as decode,
        ):
            first = self.service.list_clients(payload)["clients"][0]
            self.assertEqual(first["name"], "SYNTHETIC AAA")
            first["name"] = "SYNTHETIC MUTATION"
            self.assertIn("stats", self.service.list_clients()["clients"][0])
            second = self.service.list_clients(payload)["clients"][0]
            self.assertEqual(second["name"], "SYNTHETIC AAA")
            self.assertNotIn("stats", second)
            self.assertEqual((read.call_count, decode.call_count), (3, 2))

            original = self.state_file.stat()
            raw = self.state_file.read_bytes()
            self.state_file.write_bytes(raw.replace(b"SYNTHETIC AAA", b"SYNTHETIC BBB"))
            os.utime(self.state_file, ns=(original.st_atime_ns, original.st_mtime_ns))
            third = self.service.list_clients(payload)["clients"][0]
            self.assertEqual(third["name"], "SYNTHETIC BBB")
            self.assertEqual((read.call_count, decode.call_count), (4, 3))
            read.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                self.service.list_clients(payload)

    def test_client_fingerprints_preserve_legacy_scalars(self) -> None:
        values = [None, float("inf"), 1, 1.0, True, 2**90, "\ud800", "null"]
        fingerprints = {
            readonly_context_snapshot._client_fingerprint({"comment": value}) for value in values
        }
        self.assertEqual(len(fingerprints), len(values))

    def test_client_search_reuses_related_cards_for_selected_results(self) -> None:
        client = self.service.create_client(
            {
                "display_name": "Оптимизация поиска",
                "vehicles": [
                    {
                        "vehicle": "Toyota Prado",
                        "vin": "JTEBU3FJX05027767",
                        "license_plate": "О777ОО124",
                    }
                ],
            }
        )["client"]
        self.service.create_card(
            {
                "title": "Связанная история",
                "vehicle": "Toyota Prado",
                "vehicle_profile": {
                    "customer_name": "Оптимизация поиска",
                    "vin": "JTEBU3FJX05027767",
                    "registration_plate": "О777ОО124",
                },
                "deadline": {"hours": 1},
            }
        )

        with patch.object(
            self.service,
            "_client_related_cards",
            wraps=self.service._client_related_cards,
        ) as related_cards:
            search = self.service.search_clients({"query": "Toyota Prado", "limit": 5})

        self.assertEqual(search["clients"][0]["id"], client["id"])
        self.assertEqual(related_cards.call_count, 0)

    def test_client_search_builds_related_vehicle_index_once_on_miss(self) -> None:
        self.service.create_client({"display_name": "Клиент без совпадения"})["client"]
        self.service.create_card(
            {
                "title": "История без совпадения",
                "vehicle": "Toyota Corolla",
                "description": "Проверка промаха поиска",
                "deadline": {"hours": 1},
                "vehicle_profile": {"vin": "NOMATCH0000000001"},
            }
        )

        with patch.object(
            self.service,
            "_client_checked_search_cards",
            wraps=self.service._client_checked_search_cards,
        ) as related_index:
            search = self.service.search_clients({"query": "ZZZ-UNKNOWN-999", "limit": 5})

        self.assertEqual(search["clients"], [])
        self.assertEqual(related_index.call_count, 1)

    def test_client_search_reuses_related_vehicle_index_between_queries(self) -> None:
        client = self.service.create_client({"display_name": "Клиент с кэшем поиска"})["client"]
        self.service.create_client({"display_name": "Клиент без связанных машин"})
        self.service.create_card(
            {
                "title": "История для кэша поиска",
                "vehicle": "Nissan Note",
                "description": "Проверка повторного поиска",
                "deadline": {"hours": 1},
                "client_id": client["id"],
                "vehicle_profile": {
                    "vin": "SJNFAAE11U0123456",
                    "registration_plate": "К456КК124",
                },
            }
        )

        with patch.object(
            self.service,
            "_client_checked_search_cards",
            wraps=self.service._client_checked_search_cards,
        ) as related_index:
            first = self.service.search_clients({"query": "SJNFAAE11U0123456", "limit": 5})
            second = self.service.search_clients({"query": "К456КК124", "limit": 5})

        self.assertEqual(first["clients"][0]["id"], client["id"])
        self.assertEqual(second["clients"][0]["id"], client["id"])
        self.assertEqual(related_index.call_count, 1)
        self.assertEqual(set(self.service._client_related_search_index_cache[1]), {client["id"]})

    def test_index_normalizes_repeated_profile_and_vehicle_text_once_per_build(self):
        contact = "+7 (000) 123-45-67"
        vin = "TESTTEST000000123"
        client = ClientProfile.from_dict(
            {
                "id": "synthetic",
                "display_name": "Повтор",
                "phone": contact,
                "phones": [contact],
                "email": "demo@example.invalid",
                "vehicles": [{"id": "demo", "vehicle": "Повтор", "model": "Повтор", "vin": vin}],
            }
        )
        expected_keys = self.service._client_match_keys(client)
        with (
            patch.object(
                self.service, "_normalize_search_text", wraps=self.service._normalize_search_text
            ) as normalize,
            patch.object(
                self.service,
                "_client_vehicle_search_vin",
                wraps=self.service._client_vehicle_search_vin,
            ) as normalize_vin,
        ):
            entry = self.service._client_search_index_for([client])[client.id]

        self.assertEqual(entry["match_keys"], expected_keys)
        self.assertIn("70001234567", entry["match_keys"])
        self.assertIn("70001234567", entry["direct_digit_values"])
        self.assertIn("000000123", entry["digits_blob"])
        self.assertNotIn("000000123", entry["direct_digit_values"])
        self.assertEqual(entry["vehicle_searchable_counts"]["повтор"], 2)
        self.assertEqual(sum(c.args[0] == "Повтор" for c in normalize.call_args_list), 1)
        normalize_vin.assert_called_once_with(vin)

    def test_index_uses_one_profile_name_for_text_digits_and_related_matches(self):
        client = ClientProfile.from_dict(
            {
                "id": "example",
                "client_type": "company",
                "short_name": "Пример 71234",
                "display_name": "Пример 71234",
                "last_name": "Тест 456",
                "vehicles": [{"id": "car", "vehicle": "Пример 71234", "model": "Пример 71234"}],
            }
        )
        expected = self.service._client_match_keys(client)
        with patch.object(
            ClientProfile, "name", autospec=True, side_effect=ClientProfile.name
        ) as name:
            entry = self.service._client_search_index_for([client])[client.id]
        self.assertEqual(entry["match_keys"], expected)
        self.assertIn("71234", entry["direct_digit_values"])
        self.assertIn("456", entry["direct_digit_values"])
        self.assertEqual(entry["searchable_counts"]["пример 71234"], 2)
        self.assertEqual(entry["vehicle_searchable_counts"]["пример 71234"], 2)
        name.assert_called_once_with(client)

    def test_index_reuses_phone_digits_without_joining_separate_fields(self):
        first = "+7 (000) 123-45-67"
        second = "8 000 456-78-90"
        client = ClientProfile.from_dict(
            {
                "id": "phones",
                "display_name": first,
                "phone": first,
                "phones": [first, second],
                "contact_person": "доб. 2 / 111-22-33-44",
                "emails": ["demo123@example.invalid", "test456@example.invalid"],
            }
        )
        with patch.object(search, "_NON_DIGITS", wraps=search._NON_DIGITS) as digits:
            entry = self.service._client_search_index_for([client])[client.id]
        for phone in client.phones:
            self.assertEqual(sum(c.args[1] == phone for c in digits.sub.call_args_list), 1)
        self.assertEqual(entry["phone_digits"], "70001234567 80004567890")
        self.assertNotIn("678000", entry["digits_blob"])
        self.assertIn("111223344", entry["match_keys"])
        self.assertEqual(entry["match_keys"], self.service._client_match_keys(client))
        self.assertEqual(
            entry["phone_variants"],
            self.service._phone_search_variants(first)
            | self.service._phone_search_variants(second),
        )

    def test_embedded_phone_and_extension_keep_separate_and_combined_match_keys(self):
        self.assertEqual(
            self.service._phone_match_keys("+7 (000) 123-45-67"),
            {"70001234567", "0001234567", "80001234567"},
        )
        for value in ("+7 (000) 123-45-67 99", "8 000 123-45-67 / 99"):
            with self.subTest(value=value):
                keys = self.service._phone_match_keys(value)
                self.assertIn("70001234567", keys)
                self.assertIn("0001234567", keys)
                self.assertTrue({"7000123456799", "8000123456799"} & keys)

    def test_profile_index_reuse_requires_unchanged_search_fields(self) -> None:
        client = self.service.create_client(
            {"client_type": "company", "short_name": "ALBATROSS", "legal_name": "SYNTHETIC LLC"}
        )["client"]
        unchanged_id = self.service.create_client({"display_name": "SYNTHETIC OTHER PROFILE"})[
            "client"
        ]["id"]
        card = self.service.create_card({"title": "Synthetic history"})["card"]
        query = {"query": "ALBATROSS"}
        checked = self.service.search_clients(query)
        index = self.service._client_search_index_cache[1]
        self.assertEqual(checked["clients"][0]["id"], client["id"])
        self.assertTrue(
            self.service.mark_card_seen({"card_id": card["id"], "actor_name": "TEST"})["meta"][
                "changed"
            ]
        )

        with patch.object(
            self.service, "_client_match_keys", wraps=self.service._client_match_keys
        ) as keys:
            self.assertEqual(self.service.search_clients(query), checked)
            self.assertEqual(
                self.service.search_clients_readonly(query)["clients"][0]["id"], client["id"]
            )
            keys.assert_not_called()
        self.assertIs(self.service._client_search_index_cache[1], index)

        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        row = next(row for row in state["clients"] if row["id"] == client["id"])
        row["short_name"] = "JUNIPER"
        replacement = self.state_file.with_suffix(".new")
        replacement.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        replacement.replace(self.state_file)

        # A replacement may preserve updated_at. Search must still see the new name.
        with patch.object(
            self.service, "_client_match_keys", wraps=self.service._client_match_keys
        ) as keys:
            for search in (self.service.search_clients, self.service.search_clients_readonly):
                with self.subTest(route=search.__name__):
                    self.assertEqual(search(query)["clients"], [])
                    self.assertEqual(search({"query": "JUNIPER"})["clients"][0]["id"], client["id"])
            self.assertEqual([call.args[0].id for call in keys.call_args_list], [client["id"]])
        new_index = self.service._client_search_index_cache[1]
        self.assertIsNot(new_index, index)
        self.assertIs(new_index[unchanged_id], index[unchanged_id])

    def test_card_change_only_reindexes_clients_with_changed_search_terms(self) -> None:
        build = self.service._client_related_search_index
        fields = {
            "old": ["Автомобиль А", "1111111"],
            "same": ["Автомобиль Б", "Б-222", "Б-222"],
            "removed": ["333"],
        }
        previous = build(fields)
        fields["old"][1] = "4444444"
        with patch.object(
            self.service, "_normalize_search_text", wraps=self.service._normalize_search_text
        ) as normalize:
            current = build(
                {"same": fields["same"], "old": fields["old"], "removed": [], "new": ["555"]}
            )
        self.assertEqual(list(current), ["same", "old", "new"])
        self.assertEqual(normalize.call_count, 3)
        self.assertIs(current["same"], previous["same"])
        self.assertEqual(previous["old"]["searchable"][-1], "1111111")
        self.assertEqual(current["old"]["searchable"][-1], "4444444")
        self.assertNotEqual(current["old"]["phone_keys"], previous["old"]["phone_keys"])
        fewer = build({"same": fields["same"][:-1]})
        self.assertEqual(len(fewer["same"]["searchable"]), 2)
        self.assertEqual(len(current["same"]["searchable"]), 3)

    def test_snapshot_reuses_profiles_but_reads_current_card_relations(self) -> None:
        client = self.service.create_client({"display_name": "SYNTHETIC PROFILE"})["client"]
        self.service.create_client({"display_name": "SYNTHETIC ANOTHER PROFILE"})
        query = {"query": "SYNTHETIC PROFILE"}
        search_clients = readonly_context_snapshot._search_clients
        with (
            patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False),
            patch.object(
                readonly_context_snapshot, "_safe_to_detach_shallow_json", return_value=True
            ),
            patch.object(
                readonly_context_snapshot, "_search_clients", wraps=search_clients
            ) as normalize,
        ):
            before = self.service.search_clients(query)["clients"][0]
            self.service.create_card(
                {
                    "title": "SYNTHETIC CARD",
                    "vehicle_profile": {"customer_name": "SYNTHETIC PROFILE"},
                }
            )
            after = self.service.search_clients(query)["clients"][0]
            self.assertEqual(before["stats"]["cards_total"], 0)
            self.assertEqual(after["stats"]["cards_total"], 1)
            self.assertEqual(after["id"], client["id"])
            normalize.assert_called_once()

            state = json.loads(self.state_file.read_text(encoding="utf-8"))
            row = next(row for row in state["clients"] if row["id"] == client["id"])
            row["display_name"] = "RENAMED PROFILE"
            replacement = self.state_file.with_suffix(".new")
            replacement.write_text(json.dumps(state), encoding="utf-8")
            replacement.replace(self.state_file)
            profile_model = readonly_context_snapshot.ClientProfile
            with patch.object(profile_model, "from_dict", wraps=profile_model.from_dict) as parse:
                renamed = self.service.search_clients({"query": "RENAMED PROFILE"})["clients"][0]
                parse.assert_called_once_with(row)
            self.assertEqual(renamed["id"], client["id"])
            self.assertEqual(renamed["name"], "RENAMED PROFILE")
            self.assertEqual(normalize.call_count, 2)

    def test_legacy_profiles_keep_synthesizing_missing_dates_and_vehicles(self) -> None:
        self.service.create_client({"display_name": "SYNTHETIC LEGACY"})
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        client = state["clients"][0]
        original = dict(client)
        for missing in ("created_at", "vehicle_id"):
            with self.subTest(missing=missing):
                client.update(original)
                if missing == "created_at":
                    del client["created_at"]
                else:
                    client["vehicles"] = [{"vehicle": "SYNTHETIC VEHICLE"}]
                text = json.dumps(state)

                def read_snapshot():
                    replacement = self.state_file.with_suffix(".new")
                    replacement.write_text(text, encoding="utf-8")
                    replacement.replace(self.state_file)
                    return self.store._read_context_bundle_snapshot(
                        domains=("clients", "client_search")
                    )["clients"][0]

                with (
                    patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False),
                    patch.object(
                        readonly_context_snapshot, "_safe_to_detach_shallow_json", return_value=True
                    ),
                    patch(
                        "minimal_kanban.models.utc_now_iso",
                        side_effect=("2026-01-01", "2026-01-02"),
                    ),
                ):
                    before, after = read_snapshot(), read_snapshot()
                if missing == "created_at":
                    self.assertNotEqual(before.created_at, after.created_at)
                else:
                    self.assertNotEqual(before.vehicles[0].id, after.vehicles[0].id)

    def test_manager_client_link_query_prefers_one_strong_identifier(self) -> None:
        created = self.service.create_card(
            {
                "vehicle": "Toyota Camry",
                "title": "Диагностика",
                "description": "Клиент Тестовый, госномер А123ВС124",
                "deadline": {"hours": 1},
                "vehicle_profile": {
                    "customer_name": "Клиент Тестовый",
                    "customer_phone": "+7 913 000-11-22",
                    "registration_plate": "А123ВС124",
                },
            }
        )
        card = next(item for item in self.store.read_cards() if item.id == created["card"]["id"])

        query = self.service._manager_client_link_query(card)

        self.assertEqual(query, "+7 913 000-11-22")
        self.assertNotIn("Toyota", query)
        self.assertNotIn("Клиент", query)

    def test_copied_search_profiles_are_reusable_only_for_shallow_json(self):
        clients = [{"id": "synthetic", "created_at": "2026-01-01", "updated_at": "2026-01-01"}]
        state = {"clients": clients}
        with (
            patch.object(
                readonly_context_snapshot, "_safe_to_detach_shallow_json", return_value=False
            ),
            patch.object(
                self.store,
                "_read_search_client_profiles",
                wraps=self.store._read_search_client_profiles,
            ) as read_profiles,
        ):

            def snapshot():
                return readonly_context_snapshot.build_context_snapshot(
                    self.store,
                    state,
                    ("clients", "client_search"),
                    read_search_clients=read_profiles,
                )

            first = snapshot()
            read_profiles.assert_called_once_with(clients)
            self.assertIsNot(read_profiles.call_args.args[0][0], clients[0])
            self.assertIs(snapshot()["clients"], first["clients"])
            read_profiles.reset_mock()
            clients[0]["unused"] = ("non-native",)
            self.assertIsNot(snapshot()["clients"], first["clients"])
            read_profiles.assert_not_called()

    def test_suggestions_read_only_the_selected_events_in_a_committed_generation(self):
        selected = self.service.create_card({"title": "Synthetic selected"})["card"]["id"]
        self.service.create_card({"title": "Synthetic other"})
        domains = ("clients", "client_search", "client_search_cards")
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False):
            snapshot = self.store._read_context_bundle_snapshot(domains=domains)
            before = self.state_file.read_bytes()
            with patch.object(
                self.store, "_normalize_events", wraps=self.store._normalize_events
            ) as normalize:
                result = self.service.suggest_clients_for_card({"card_id": selected})
            normalize.assert_called_once()
            supplied = normalize.call_args.args[0]["events"]
            self.assertEqual({row["card_id"] for row in supplied}, {selected})
            count = result["card"]["events_count"]
            self.assertGreater(count, 0)
            self.assertEqual(len(supplied), count)
            self.assertEqual(before, self.state_file.read_bytes())

            # A shared retention limit applies to all cards, not each card in isolation.
            with patch.object(json_store, "AUDIT_EVENT_RETENTION_LIMIT", 1):
                retained, _ = self.store._normalize_events({"events": snapshot._raw_events})
                with patch.object(
                    self.store, "_normalize_events", wraps=self.store._normalize_events
                ) as normalize:
                    actual = snapshot.events_for_card(self.store, selected)
                self.assertEqual(normalize.call_args.args[0]["events"], snapshot._raw_events)
                self.assertEqual(actual, [event for event in retained if event.card_id == selected])

            events = snapshot.events_for_card(self.store, selected)
            events[0].details["modified"] = True
            self.service.update_card({"card_id": selected, "title": "Synthetic changed"})
            old = snapshot.events_for_card(self.store, selected)
            self.assertEqual(len(old), count)
            self.assertNotIn("modified", old[0].details)
            latest = self.service.suggest_clients_for_card({"card_id": selected})
            self.assertEqual(latest["card"]["events_count"], count + 1)

    def test_non_search_changes_reuse_both_projections_and_report_current_events(self):
        from minimal_kanban.performance import request_performance_trace

        client = self.service.create_client({"display_name": "Synthetic Contact"})["client"]
        card = self.service.create_card({"title": "Synthetic", "client_id": client["id"]})["card"]
        query = {"query": "Synthetic"}
        with patch.object(json_store, "_SNAPSHOT_REQUIRES_FILE_LOCK", False):
            first = self.service.search_clients(query)
            first_checked = self.service.search_clients_readonly(query)
            self.service.create_cashbox({"name": "Synthetic Cashbox"})
            with (
                patch.object(
                    self.service, "_client_checked_search_cards", side_effect=AssertionError
                ),
                patch.object(
                    self.service, "_client_readonly_related_cards", side_effect=AssertionError
                ),
                request_performance_trace() as perf,
            ):
                self.assertEqual(first, self.service.search_clients(query))
                self.assertEqual(first_checked, self.service.search_clients_readonly(query))
            self.assertEqual(perf.counts["client_search_lock"], 2)
            self.assertEqual(perf.counts["client_search_rank"], 2)
            suggestion = self.service.suggest_clients_for_card({"card_id": card["id"]})["card"]
            self.assertEqual(suggestion["id"], card["id"])

            state = json.loads(self.state_file.read_text(encoding="utf-8"))
            event = next(row for row in state["events"] if row.get("card_id") == card["id"])
            state["events"].append({**event, "id": "synthetic-new-event"})
            replacement = self.state_file.with_suffix(".new")
            replacement.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            replacement.replace(self.state_file)
            current = self.service.suggest_clients_for_card({"card_id": card["id"]})["card"]
            self.assertEqual(current["events_count"], suggestion["events_count"] + 1)

    def test_link_audit_separates_payer_contact_and_archive_without_repairing_records(self):
        client = self.service.create_client(
            {"client_type": "company", "short_name": "Synthetic Payer", "phone": "+79990000001"}
        )["client"]
        card = self.service.create_card(
            {
                "title": "Synthetic",
                "vehicle_profile": {
                    "customer_name": "Synthetic Contact",
                    "customer_phone": "+79990000002",
                },
            }
        )["card"]
        updated = self.service.update_repair_order(
            {
                "card_id": card["id"],
                "repair_order": {"client": "Different Payer", "phone": "+79990000003"},
            }
        )["card"]
        linked = self.service.link_card_to_client(
            {
                "card_id": card["id"],
                "client_id": client["id"],
                "sync_fields": False,
                "expected_client_updated_at": client["updated_at"],
                "expected_card_updated_at": updated["updated_at"],
            }
        )["card"]
        closed = self.service.set_repair_order_status(
            {"card_id": card["id"], "status": "closed", "expected_updated_at": linked["updated_at"]}
        )["card"]
        self.service.archive_card(
            {"card_id": card["id"], "expected_updated_at": closed["updated_at"]}
        )
        self.service.create_card({"title": "No profile"})
        before = self.state_file.read_bytes()
        first = self.service.audit_client_links({"limit": 1})
        self.assertIn("client_unlinked", first["cards"][0]["issues"])
        self.assertTrue(first["meta"]["has_more"])
        last = self.service.audit_client_links({"limit": 1, "offset": 1})["cards"][0]
        self.assertTrue(last["archived"])
        self.assertEqual(last["candidates"], [])
        self.assertTrue(
            {
                "payer_name_differs",
                "contact_name_differs",
                "contact_phone_differs",
                "payer_contact_differ",
            }
            <= set(last["issues"])
        )
        bundle = self.store.read_bundle()
        archived = next(c for c in bundle["cards"] if c.id == card["id"])
        self.assertIsNone(self.service._print_module_client(bundle, archived))
        self.assertEqual(self.state_file.read_bytes(), before)

    def test_link_audit_ranks_each_query_once_and_projects_only_the_page(self) -> None:
        phone = "+7 913 000-11-22"
        for number in ("+7 913 000-11-23", phone, phone):
            self.service.create_card(
                {"title": "Диагностика", "vehicle_profile": {"customer_phone": number}}
            )
        self.service.create_client({"display_name": "Клиент", "phone": phone})
        with (
            patch.object(
                self.service, "_rank_client_matches", wraps=self.service._rank_client_matches
            ) as rank,
            patch.object(
                self.service,
                "_manager_client_candidate_item",
                wraps=self.service._manager_client_candidate_item,
            ) as project,
        ):
            page = self.service.audit_client_links({"limit": 1, "offset": 1})
        self.assertEqual(rank.call_count, 2)
        self.assertEqual(project.call_count, 1)
        self.assertEqual(page["meta"]["issue_counts"]["client_unlinked"], 3)
        self.assertTrue(page["meta"]["has_more"])
        self.assertNotIn("phone", page["cards"][0]["candidates"][0]["client"])
        full = self.service.audit_client_links({"redact_private": False})
        first, second, third = full["cards"]
        self.assertFalse(third["candidates"])
        self.assertTrue(first["candidates"][0]["client"]["phone"])
        self.assertEqual(first["candidates"], second["candidates"])
        self.assertIsNot(first["candidates"][0]["client"], second["candidates"][0]["client"])

    def test_audit_client_links_prepares_search_indexes_once(self) -> None:
        client = self.service.create_client(
            {
                "client_type": "person",
                "last_name": "Тестовый",
                "first_name": "Клиент",
                "phone": "+7 913 000-11-22",
            }
        )["client"]
        for suffix in ("22", "23"):
            self.service.create_card(
                {
                    "vehicle": "Toyota Camry",
                    "title": f"Диагностика {suffix}",
                    "deadline": {"hours": 1},
                    "vehicle_profile": {
                        "customer_phone": f"+7 913 000-11-{suffix}",
                    },
                }
            )

        with (
            patch.object(
                self.service,
                "_client_search_index_for",
                wraps=self.service._client_search_index_for,
            ) as search_index,
            patch.object(
                self.service,
                "_client_related_vehicle_fields_index_for",
                wraps=self.service._client_related_vehicle_fields_index_for,
            ) as related_index,
            patch.object(
                self.service,
                "_client_related_search_index",
                wraps=self.service._client_related_search_index,
            ) as related_search_index,
        ):
            result = self.service.audit_client_links({"limit": 10})

        self.assertEqual(search_index.call_count, 1)
        self.assertEqual(related_index.call_count, 1)
        self.assertEqual(related_search_index.call_count, 1)
        self.assertEqual(result["cards"][0]["candidates"][0]["client"]["id"], client["id"])

    def test_list_clients_batches_related_cards_when_stats_requested(self) -> None:
        clients = [
            self.service.create_client(
                {
                    "display_name": f"Клиент пакетной статистики {index}",
                    "phone": f"+7 900 000-00-0{index}",
                }
            )["client"]
            for index in range(1, 4)
        ]
        for index, client in enumerate(clients, start=1):
            self.service.create_card(
                {
                    "vehicle": f"Toyota Test {index}",
                    "title": f"Работа {index}",
                    "description": "Проверка пакетной клиентской статистики",
                    "deadline": {"hours": 1},
                    "client_id": client["id"],
                    "vehicle_profile": {"vin": f"TESTVIN000000000{index}"},
                }
            )

        with patch.object(
            self.service,
            "_client_related_cards",
            side_effect=AssertionError("list_clients must use batched related-card lookup"),
        ):
            listed = self.service.list_clients({"limit": 10, "include_stats": True})

        listed_by_id = {client["id"]: client for client in listed["clients"]}
        self.assertEqual(listed["meta"]["returned"], 3)
        for client in clients:
            row = listed_by_id[client["id"]]
            self.assertEqual(row["stats"]["cards_total"], 1)
            self.assertEqual(row["stats"]["vehicles_total"], 1)
            self.assertEqual(
                row["vehicles_preview"][0]["vin"],
                "TESTVIN000000000" + client["phone"][-1],
            )
