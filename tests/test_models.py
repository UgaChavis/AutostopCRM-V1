from __future__ import annotations

import math
import os
import unittest
from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import patch

if __package__:
    from tests.source_path_support import ensure_source_path
else:
    from source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.models import (  # noqa: E402
    Attachment,
    Card,
    InventoryMovement,
    _clamp_ratio,
    _parse_business_datetime_cached,
    _rgb_to_rgba,
    business_timezone,
    calculate_deadline_progress_bucket,
    calculate_deadline_progress_ratio,
    clear_business_timezone_cache,
    deadline_heat_border_color_for_bucket,
    deadline_heat_color_for_bucket,
    format_money_minor,
    format_remaining_seconds,
    normalize_int,
    normalize_money_minor,
    parse_business_datetime,
    split_seconds_to_days_hours,
)


class ModelsTests(unittest.TestCase):
    def tearDown(self) -> None:
        clear_business_timezone_cache()

    def test_business_timezone_cache_is_keyed_by_current_environment_name(self) -> None:
        clear_business_timezone_cache()
        krasnoyarsk_zone = object()
        utc_zone = object()
        with (
            patch.dict(
                os.environ,
                {
                    "AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk",
                    "AUTOSTOPCRM_TIMEZONE": "",
                },
                clear=False,
            ),
            patch(
                "minimal_kanban.models.ZoneInfo",
                side_effect=lambda name: {
                    "Asia/Krasnoyarsk": krasnoyarsk_zone,
                    "UTC": utc_zone,
                }[name],
            ) as constructor,
        ):
            first = business_timezone()
            second = business_timezone()
            os.environ["AUTOSTOPCRM_BUSINESS_TIMEZONE"] = "UTC"
            changed = business_timezone()

        self.assertIs(first, second)
        self.assertIs(first, krasnoyarsk_zone)
        self.assertIs(changed, utc_zone)
        self.assertEqual(constructor.call_count, 2)

    def test_business_timezone_invalid_name_uses_fallback_and_parsing_is_unchanged(self) -> None:
        clear_business_timezone_cache()
        with patch.dict(
            os.environ,
            {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Invalid/Autostop-Zone"},
            clear=False,
        ):
            fallback = business_timezone()
            repeated = business_timezone()
        self.assertIs(fallback, repeated)

        with patch.dict(
            os.environ,
            {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"},
            clear=False,
        ):
            parsed = parse_business_datetime("26.07.2026 14:35")
        self.assertEqual(parsed.isoformat(), "2026-07-26T14:35:00+07:00")

    def test_business_datetime_parse_cache_is_timezone_keyed(self) -> None:
        clear_business_timezone_cache()
        zones = {
            "Asia/Krasnoyarsk": timezone(timedelta(hours=7), "Asia/Krasnoyarsk"),
            "UTC": UTC,
        }
        with patch("minimal_kanban.models.ZoneInfo", side_effect=lambda name: zones[name]):
            with patch.dict(
                os.environ,
                {
                    "AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk",
                    "AUTOSTOPCRM_TIMEZONE": "",
                },
                clear=False,
            ):
                krasnoyarsk = parse_business_datetime("26.07.2026 14:35")
                repeated = parse_business_datetime("26.07.2026 14:35")
            with patch.dict(
                os.environ,
                {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "UTC", "AUTOSTOPCRM_TIMEZONE": ""},
                clear=False,
            ):
                utc = parse_business_datetime("26.07.2026 14:35")

        self.assertIs(krasnoyarsk, repeated)
        self.assertEqual(krasnoyarsk.isoformat(), "2026-07-26T14:35:00+07:00")
        self.assertEqual(utc.isoformat(), "2026-07-26T14:35:00+00:00")
        self.assertEqual(_parse_business_datetime_cached.cache_info().hits, 1)

    def test_clamp_ratio_rejects_non_finite_and_invalid_values(self) -> None:
        self.assertEqual(_clamp_ratio(True), 0.0)
        self.assertEqual(_clamp_ratio(float("nan")), 0.0)
        self.assertEqual(_clamp_ratio(float("inf")), 0.0)
        self.assertEqual(_clamp_ratio("bad"), 0.0)
        self.assertEqual(_clamp_ratio(-0.5), 0.0)
        self.assertEqual(_clamp_ratio(1.5), 1.0)

    def test_deadline_progress_helpers_tolerate_non_finite_numbers(self) -> None:
        self.assertEqual(calculate_deadline_progress_ratio(0, math.nan), 1.0)
        self.assertEqual(calculate_deadline_progress_ratio(math.nan, 3600), 1.0)
        self.assertEqual(calculate_deadline_progress_bucket(math.nan), 0)
        self.assertEqual(_rgb_to_rgba((1, 2, 3), math.nan), "rgba(1, 2, 3, 0.000)")

    def test_deadline_heat_and_duration_helpers_tolerate_invalid_numbers(self) -> None:
        self.assertEqual(deadline_heat_color_for_bucket(math.nan), "#53bf7a")
        self.assertEqual(deadline_heat_color_for_bucket(1e308), "#d46262")
        self.assertTrue(deadline_heat_border_color_for_bucket("bad").startswith("rgba("))
        self.assertEqual(format_remaining_seconds(math.nan), "0д 00:00:00")
        self.assertEqual(format_remaining_seconds(1e308), "365д 00:00:00")
        self.assertEqual(split_seconds_to_days_hours(math.nan), (0, 1))
        self.assertEqual(format_remaining_seconds(3661), "0д 01:01:01")

    def test_normalize_int_clamps_large_finite_values_when_maximum_is_set(self) -> None:
        self.assertEqual(normalize_int(1e308, default=7, minimum=1, maximum=365), 365)
        self.assertEqual(normalize_int(-1e308, default=7, minimum=1, maximum=365), 1)
        self.assertEqual(normalize_int(1e308, default=7, minimum=1), 7)

    def test_card_from_dict_clamps_oversized_deadline_total_seconds(self) -> None:
        card = Card.from_dict(
            {
                "id": "card-deadline",
                "title": "Диагностика",
                "vehicle": "Toyota",
                "deadline_total_seconds": 1e308,
            }
        )

        self.assertEqual(card.deadline_total_seconds, 31_536_000)

    def test_card_timer_fields_describe_one_instant_across_expiry(self) -> None:
        deadline = datetime(2027, 1, 1, tzinfo=UTC)
        card = Card.from_dict(
            {
                "id": "timer-boundary",
                "deadline_timestamp": deadline.isoformat(),
                "deadline_total_seconds": 100,
            }
        )
        for compact in (False, True):
            with self.subTest(compact=compact):
                clock = [deadline - timedelta(seconds=1)] + [deadline] * 10
                with patch("minimal_kanban.models.utc_now", side_effect=clock):
                    data = card.to_dict(compact=compact)
                self.assertEqual(data["remaining_seconds"], 1)
                self.assertEqual(data["status"], "critical")
                self.assertEqual(data["remaining_ratio"], 0.01)
                self.assertEqual(data["deadline_progress_ratio"], 0.99)
                self.assertEqual(data["deadline_progress_bucket"], 19)
                self.assertEqual(data["deadline_heat_color"], deadline_heat_color_for_bucket(19))
                self.assertTrue(data["is_blinking"])
                self.assertEqual(card.to_dict(deadline, compact=compact)["status"], "expired")

    def test_card_timer_state_defaults_legacy_to_running_and_supports_inactive(self) -> None:
        legacy = Card.from_dict({"id": "legacy-card", "title": "Старый таймер"})
        inactive = Card.from_dict(
            {"id": "inactive-card", "title": "Без таймера", "timer_state": "inactive"}
        )

        self.assertEqual(legacy.timer_state, "running")
        self.assertTrue(legacy.timer_is_running())
        self.assertEqual(inactive.timer_state, "inactive")
        self.assertFalse(inactive.timer_is_running())
        self.assertEqual(inactive.remaining_seconds(), 0)
        self.assertEqual(inactive.status(), "ok")
        self.assertFalse(inactive.is_blinking())
        self.assertEqual(inactive.deadline_progress_bucket(), 0)
        self.assertEqual(inactive.to_dict()["timer_active"], False)
        self.assertEqual(inactive.to_storage_dict()["timer_state"], "inactive")

    def test_money_formatter_and_card_event_count_tolerate_invalid_numbers(self) -> None:
        card = Card.from_dict({"id": "card-1", "title": "Диагностика", "vehicle": "Toyota"})

        self.assertEqual(normalize_money_minor(1e308, default=500), 500)
        self.assertEqual(normalize_money_minor(10**30), 100_000_000_000_000)
        self.assertEqual(normalize_money_minor(-(10**30)), -100_000_000_000_000)
        self.assertEqual(format_money_minor(1e308), "1 000 000 000 000,00 ₽")
        self.assertEqual(format_money_minor(math.nan), "0,00 ₽")
        self.assertEqual(format_money_minor(-12345), "-123,45 ₽")
        self.assertEqual(card.to_dict(events_count=math.nan)["events_count"], 0)
        self.assertEqual(card.to_dict(events_count="3")["events_count"], 3)
        self.assertEqual(card.to_dict(events_count=1e308)["events_count"], 1_000_000)

    def test_model_from_dict_clamps_oversized_numeric_fields(self) -> None:
        attachment = Attachment.from_dict(
            {
                "id": "attachment-1",
                "file_name": "scan.pdf",
                "stored_name": "scan.pdf",
                "size_bytes": 1e308,
            }
        )
        movement = InventoryMovement.from_dict(
            {
                "id": "movement-1",
                "item_id": "item-1",
                "repair_order_row_index": 1e308,
            }
        )
        card = Card.from_dict(
            {
                "id": "card-numbers",
                "title": "Диагностика",
                "vehicle": "Toyota",
                "position": 1e308,
                "ai_run_count": 1e308,
            }
        )

        self.assertEqual(attachment.size_bytes, 15 * 1024 * 1024)
        self.assertEqual(movement.repair_order_row_index, 100_000)
        self.assertEqual(card.position, 1_000_000)
        self.assertEqual(card.ai_run_count, 1_000_000)

    def test_card_from_dict_skips_attachment_overflow_records(self) -> None:
        with patch("minimal_kanban.models.Attachment.from_dict", side_effect=OverflowError):
            card = Card.from_dict(
                {
                    "id": "card-1",
                    "title": "Диагностика",
                    "vehicle": "Toyota",
                    "attachments": [{"id": "bad"}],
                }
            )

        self.assertEqual(card.attachments, [])

    def test_board_summary_fingerprint_tolerates_non_finite_numbers(self) -> None:
        card = Card.from_dict({"id": "card-1", "title": "Диагностика", "vehicle": "Toyota"})
        card.deadline_total_seconds = math.nan

        first = card.board_summary_content_fingerprint()
        second = card.board_summary_content_fingerprint()

        self.assertRegex(first, r"^[0-9a-f]{24}$")
        self.assertEqual(first, second)

    def test_card_deadline_methods_tolerate_non_finite_total_seconds(self) -> None:
        card = Card.from_dict({"id": "card-1", "title": "Диагностика", "vehicle": "Toyota"})
        card.deadline_total_seconds = math.nan

        self.assertGreaterEqual(card.remaining_ratio(), 0.0)
        self.assertGreaterEqual(card.deadline_progress_ratio(), 0.0)
        self.assertGreaterEqual(card.deadline_progress_bucket(), 0)


if __name__ == "__main__":
    unittest.main()
