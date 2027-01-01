from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.logging_setup import close_logger  # noqa: E402
from minimal_kanban.models import utc_now  # noqa: E402
from minimal_kanban.operator_activity import OperatorActivityService  # noqa: E402
from minimal_kanban.services.errors import ServiceError  # noqa: E402


class OperatorActivityServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.activity_dir = Path(self.temp_dir.name) / "operator-activity"
        self.logger = logging.getLogger(f"test.operator_activity.{self._testMethodName}")
        close_logger(self.logger)
        self.logger.addHandler(logging.NullHandler())
        self.logger.propagate = False
        self.service = OperatorActivityService(activity_dir=self.activity_dir, logger=self.logger)

    def test_records_lists_filters_and_loads_details(self) -> None:
        first = self.service.record_activity(
            {
                "timestamp": "2026-05-23T10:41:00+07:00",
                "username": "admin",
                "module": "cashbox",
                "action": "cash_transaction_created",
                "action_label": "Расход",
                "object_type": "cashbox",
                "object_id": "cashbox-main",
                "object_label": "Основная касса",
                "summary": "Покупка расходников; комментарий указан",
                "amount": "-1250",
                "source": "ui",
                "details": {"cashbox_id": "cashbox-main", "note": "Покупка расходников"},
            }
        )["activity"]
        self.service.record_activity(
            {
                "timestamp": "2026-05-23T11:24:00+07:00",
                "username": "mekh",
                "module": "card",
                "action": "card_opened",
                "action_label": "Открыл карточку",
                "object_type": "card",
                "object_id": "card-bmw",
                "object_label": "BMW X5 / диагностика N63",
                "summary": "Просмотр без изменения данных",
                "source": "ui",
            }
        )

        listed = self.service.list_activity({"limit": 10})
        self.assertEqual([row["username"] for row in listed["activities"]], ["MEKH", "ADMIN"])
        self.assertEqual(listed["meta"]["total"], 2)

        admin_cashbox = self.service.list_activity(
            {"username": "admin", "module": "cashbox", "query": "расходников"}
        )
        self.assertEqual(admin_cashbox["meta"]["total"], 1)
        self.assertEqual(admin_cashbox["activities"][0]["id"], first["id"])
        self.assertNotIn("details", admin_cashbox["activities"][0])

        details = self.service.get_activity_details({"activity_id": first["id"]})
        self.assertEqual(details["activity"]["id"], first["id"])
        self.assertEqual(details["details"]["note"], "Покупка расходников")

    def test_calendar_dates_include_the_whole_business_day_and_sort_by_instant(self) -> None:
        timestamps = {
            "prev": "2026-12-31T16:59:59.999999Z",
            "first": "2027-01-01T00:00:00+07:00",
            "later": "2026-12-31T19:00:00Z",
            "noon": "2027-01-01T12:00:00+07:00",
            "last": "2027-01-01T23:59:59.999999+07:00",
            "next": "2027-01-01T17:00:00Z",
        }
        for key, value in timestamps.items():
            self.service.record_activity({"username": "OPS", "id": key, "timestamp": value})
        with patch.dict(os.environ, {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"}):
            for request in (
                {"date_from": "2027-01-01", "date_to": "2027-01-01"},
                {"from": "01.01.2027", "to": "01.01.2027"},
                {"start": timestamps["first"], "end": timestamps["last"]},
            ):
                rows = self.service.list_activity(request)["activities"]
                self.assertEqual([row["id"] for row in rows], ["last", "noon", "later", "first"])
            restricted = self.service.list_activity(
                {"date_from": "2027-01-01", "date_to": timestamps["first"]}
            )
            self.assertEqual([row["id"] for row in restricted["activities"]], ["first"])

    def test_invalid_activity_calendar_bound_does_not_return_an_unfiltered_log(self) -> None:
        for field in ("date_from", "date_to"):
            with self.assertRaises(ServiceError) as error:
                self.service.list_activity({field: "2027-02-29"})
            self.assertEqual(error.exception.details["field"], field)

    def test_activity_aggregates_apply_detail_filters_without_old_months(self) -> None:
        for age in (1, 2, 140):
            self.service.record_activity(
                {
                    "timestamp": (utc_now() - timedelta(days=age)).isoformat(),
                    "username": "OPS",
                    "summary": f"test-{age}-event",
                }
            )
        self.service.compact_activity({"apply": True, "backup": True})
        with patch.object(
            self.service, "_read_aggregate_text", wraps=self.service._read_aggregate_text
        ) as read:
            all_events = self.service.get_activity_aggregates({"username": "OPS"})
        self.assertEqual(read.call_count, 1)
        self.assertEqual(all_events["meta"]["total"], 3)
        for request in [
            {"days": 3},
            {"date_from": (utc_now() - timedelta(days=10)).isoformat()},
            {"query": "test-1-event"},
            {"search": "absent"},
        ]:
            with self.subTest(request=request):
                report = self.service.get_activity_aggregates(request)
                total = self.service.list_activity(request)["meta"]["total"]
                self.assertEqual(report["meta"]["source"], "current")
                self.assertEqual(report["meta"]["total"], total)
                for key in ("by_user", "by_module", "by_action", "by_source"):
                    self.assertEqual(sum(report[key].values()), total)

    def test_activity_list_reuses_unchanged_files_and_reads_a_replacement(self) -> None:
        current = self.activity_dir / "current"
        current.mkdir(parents=True)
        file_path = current / "2026-05.jsonl"
        original = (
            b'{"id":"fixture","timestamp":"2026-05-23T10:41:00Z","username":"OPERATOR","value":1}\n'
        )
        file_path.write_bytes(original)
        with patch.object(
            self.service, "_decode_jsonl_record", wraps=self.service._decode_jsonl_record
        ) as decode:
            first = self.service.list_activity({"username": "operator"})
            first["activities"][0]["value"] = 7
            second = self.service.list_activity({"username": "operator"})
        self.assertEqual(second["activities"][0]["value"], 1)
        self.assertEqual(decode.call_count, 2 if sys.platform == "win32" else 1)

        previous = file_path.stat()
        file_path.write_bytes(original.replace(b'"value":1', b'"value":2'))
        os.utime(file_path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
        self.assertEqual(file_path.stat().st_size, previous.st_size)
        self.assertEqual(file_path.stat().st_mtime_ns, previous.st_mtime_ns)
        refreshed = self.service.list_activity({"username": "operator"})
        self.assertEqual(refreshed["activities"][0]["value"], 2)

    def test_same_size_write_with_an_identical_file_stamp_refreshes_the_cache(self) -> None:
        path = self.activity_dir / "current" / "2026-05.jsonl"
        path.parent.mkdir(parents=True)
        original = b'{"username":"OP","timestamp":"2026-05-01T00:00:00Z","summary":"old"}\n'
        stamp = (1, 2, 3, 4, len(original))
        with patch("minimal_kanban.operator_activity._file_version", return_value=stamp):
            for word in ("old", "new", "old"):
                path.write_bytes(original.replace(b"old", word.encode()))
                page = self.service.list_activity()
                self.assertEqual(page["activities"][0]["summary"], word)

    def test_legacy_nested_history_uses_fresh_rows(self) -> None:
        current = self.activity_dir / "current"
        current.mkdir(parents=True)
        file_path = current / "2026-05.jsonl"
        original = b'{"id":"fixture","timestamp":"2026-05-23T10:41:00Z","legacy":{"value":1}}\n'
        file_path.write_bytes(original)
        first = self.service.list_activity()
        first["activities"][0]["legacy"]["value"] = 7
        self.assertEqual(self.service.list_activity()["activities"][0]["legacy"]["value"], 1)
        self.assertEqual(file_path.read_bytes(), original)

    def test_interrupted_activity_read_does_not_cache_partial_rows(self) -> None:
        for day in (22, 23):
            self.service.record_activity(
                {"username": "operator", "timestamp": f"2026-05-{day}T10:41:00Z"}
            )
        iter_lines = self.service._iter_jsonl_lines

        def interrupted(handle):
            yield next(iter_lines(handle))
            raise OSError("synthetic read failure")

        with patch.object(self.service, "_iter_jsonl_lines", side_effect=interrupted):
            self.assertEqual(self.service.list_activity()["meta"]["total"], 1)
        self.assertEqual(self.service.list_activity()["meta"]["total"], 2)

    def test_record_activity_sanitizes_nonfinite_details(self) -> None:
        recorded = self.service.record_activity(
            {
                "timestamp": "2026-05-23T10:41:00+07:00",
                "username": "admin",
                "module": "card",
                "action": "card_opened",
                "summary": "Просмотр",
                "details": {"score": float("nan"), "items": [float("inf")]},
            }
        )["activity"]

        raw_details = (self.activity_dir / "details" / "2026-05.jsonl").read_text(encoding="utf-8")
        loaded = self.service.get_activity_details({"activity_id": recorded["id"]})

        self.assertNotIn("NaN", raw_details)
        self.assertNotIn("Infinity", raw_details)
        self.assertEqual(loaded["details"], {"score": None, "items": [None]})

    def test_record_activity_redacts_sensitive_detail_values(self) -> None:
        recorded = self.service.record_activity(
            {
                "timestamp": "2026-05-23T10:41:00+07:00",
                "username": "admin",
                "module": "auth",
                "action": "login",
                "summary": "Вход",
                "details": {
                    "password": "plain-secret",
                    "nested": {
                        "Authorization": "Bearer token-secret",
                        "client_secret": "oauth-secret",
                    },
                    "card_id": "card-1",
                },
            }
        )["activity"]

        raw_details = (self.activity_dir / "details" / "2026-05.jsonl").read_text(encoding="utf-8")
        loaded = self.service.get_activity_details({"activity_id": recorded["id"]})

        self.assertNotIn("plain-secret", raw_details)
        self.assertNotIn("token-secret", raw_details)
        self.assertNotIn("oauth-secret", raw_details)
        self.assertEqual(loaded["details"]["password"], "<redacted>")
        self.assertEqual(loaded["details"]["nested"]["Authorization"], "<redacted>")
        self.assertEqual(loaded["details"]["nested"]["client_secret"], "<redacted>")
        self.assertEqual(loaded["details"]["card_id"], "card-1")

    def test_record_activity_handles_self_referential_details(self) -> None:
        details: dict[str, object] = {"kind": "cyclic"}
        details["self"] = details
        recorded = self.service.record_activity(
            {
                "timestamp": "2026-05-23T10:41:00+07:00",
                "username": "admin",
                "module": "card",
                "action": "card_opened",
                "summary": "Просмотр",
                "details": details,
            }
        )["activity"]

        loaded = self.service.get_activity_details({"activity_id": recorded["id"]})
        node = loaded["details"]
        for _ in range(7):
            node = node["self"]

        self.assertIsInstance(node, str)

    def test_bad_jsonl_rows_with_nonstandard_constants_are_skipped(self) -> None:
        current_file = self.activity_dir / "current" / "2026-05.jsonl"
        current_file.parent.mkdir(parents=True, exist_ok=True)
        current_file.write_text(
            '{"id":"bad","timestamp":"2026-05-23T10:00:00+07:00","username":"ADMIN","module":"card","action":"card_opened","summary":NaN}\n'
            + json.dumps(
                {
                    "id": "good",
                    "timestamp": "2026-05-23T11:00:00+07:00",
                    "username": "ADMIN",
                    "module": "card",
                    "action": "card_opened",
                    "summary": "ok",
                    "source": "ui",
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

        listed = self.service.list_activity({"limit": 10})

        self.assertEqual([row["id"] for row in listed["activities"]], ["good"])

    def test_oversized_jsonl_reads_bounded_tail(self) -> None:
        current_file = self.activity_dir / "current" / "2026-05.jsonl"
        current_file.parent.mkdir(parents=True, exist_ok=True)
        old_line = json.dumps(
            {
                "id": "old",
                "timestamp": "2026-05-23T10:00:00+07:00",
                "username": "ADMIN",
                "module": "card",
                "action": "card_opened",
            },
            ensure_ascii=False,
        )
        fresh_line = json.dumps(
            {
                "id": "fresh",
                "timestamp": "2026-05-23T11:00:00+07:00",
                "username": "ADMIN",
                "module": "card",
                "action": "card_opened",
                "source": "ui",
            },
            ensure_ascii=False,
        )
        current_file.write_text((old_line + "\n") * 20 + fresh_line + "\n", encoding="utf-8")

        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES", 512):
            listed = self.service.list_activity({"limit": 10})

        self.assertGreaterEqual(len(listed["activities"]), 1)
        self.assertEqual(listed["activities"][0]["id"], "fresh")

    def test_tail_keeps_a_complete_first_line_and_discloses_the_read_limit(self) -> None:
        path = self.activity_dir / "current" / "2026-05.jsonl"
        path.parent.mkdir(parents=True)
        lines = [
            (
                json.dumps(
                    {
                        "id": str(i),
                        "timestamp": f"2026-05-02T10:00:0{i}Z",
                        "username": "ADMIN",
                    }
                )
                + "\n"
            ).encode()
            for i in range(6)
        ]
        path.write_bytes(b"".join(lines))
        self.assertFalse(self.service.list_activity()["meta"]["tail_limited"])
        for delta, expected in [(-1, ["5", "4"]), (0, ["5", "4", "3"]), (1, ["5", "4", "3"])]:
            with (
                self.subTest(delta=delta),
                patch(
                    "minimal_kanban.operator_activity.OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES",
                    sum(map(len, lines[3:])) + delta,
                ),
            ):
                page = self.service.list_activity()
                report = self.service.get_activity_aggregates()
                export = self.service.export_activity()
                self.assertEqual([row["id"] for row in page["activities"]], expected)
                for result in [page, report, export]:
                    self.assertTrue(result["meta"]["tail_limited"])
                    self.assertEqual(result["meta"]["total"], len(expected))
                self.assertIn("конец", export["text"])
        self.assertFalse(self.service.export_activity()["meta"]["tail_limited"])

    def test_legacy_totals_do_not_assign_team_activity_to_one_user(self) -> None:
        path = self.activity_dir / "aggregates" / "2026-05.json"
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                {
                    "by_user": {"STAFF": 1, "ADMIN": 3},
                    "by_action": {"opened": 4},
                    "by_module": {"card": 3, "file": 1},
                    "by_source": {"ui": 4},
                    "by_user_module": {"STAFF": {"file": 1}},
                }
            ),
            encoding="utf-8",
        )
        team = self.service.get_activity_aggregates()
        self.assertEqual(team["by_action"], {"opened": 4})
        self.assertFalse(team["meta"]["aggregate_incomplete"])
        own = self.service.get_activity_aggregates({"username": "STAFF"})
        self.assertEqual(own["by_user"], {"STAFF": 1})
        self.assertEqual(own["by_module"], {"file": 1})
        self.assertEqual(own["by_action"], {})
        self.assertEqual(own["by_source"], {})
        self.assertTrue(own["meta"]["aggregate_incomplete"])
        absent = self.service.get_activity_aggregates({"username": "OTHER"})
        self.assertEqual(absent["meta"]["total"], 0)
        self.assertFalse(absent["by_action"])

    def test_filtered_totals_mix_only_compatible_monthly_counters(self) -> None:
        folder = self.activity_dir / "aggregates"
        folder.mkdir(parents=True)
        (folder / "2026-05.json").write_text(
            json.dumps(
                {
                    "by_user": {"STAFF": 50},
                    "by_action": {"opened": 50},
                }
            ),
            encoding="utf-8",
        )
        (folder / "2026-06.json").write_text(
            json.dumps({"buckets": {"STAFF|card|opened|ui": 2, "ADMIN|file|edited|api": 1}}),
            encoding="utf-8",
        )
        self.service.record_activity(
            {"username": "STAFF", "module": "card", "action": "opened", "source": "ui"}
        )
        for request in [{"module": "card"}, {"action": "opened"}, {"source": "ui"}]:
            with self.subTest(request=request):
                report = self.service.get_activity_aggregates(request)
                self.assertEqual(report["meta"]["total"], 3)
                self.assertEqual(report["by_user"], {"STAFF": 3})
                self.assertEqual(report["by_action"], {"opened": 3})
                self.assertTrue(report["meta"]["aggregate_incomplete"])
        (folder / "2026-05.json").unlink()
        self.assertFalse(
            self.service.get_activity_aggregates({"action": "opened"})["meta"][
                "aggregate_incomplete"
            ]
        )

    def test_jsonl_reader_skips_oversized_lines(self) -> None:
        current_file = self.activity_dir / "current" / "2026-05.jsonl"
        current_file.parent.mkdir(parents=True, exist_ok=True)
        oversized_line = json.dumps(
            {
                "id": "oversized",
                "timestamp": "2026-05-23T10:00:00+07:00",
                "username": "ADMIN",
                "blob": "x" * 512,
            },
            ensure_ascii=False,
        )
        good_line = json.dumps(
            {
                "id": "good",
                "timestamp": "2026-05-23T11:00:00+07:00",
                "username": "ADMIN",
                "module": "card",
                "action": "card_opened",
            },
            ensure_ascii=False,
        )
        current_file.write_text(oversized_line + "\n" + good_line + "\n", encoding="utf-8")

        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES", 256):
            listed = self.service.list_activity({"limit": 10})

        self.assertEqual([row["id"] for row in listed["activities"]], ["good"])

    def test_oversized_details_record_is_not_written_as_unreadable_jsonl(self) -> None:
        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_JSONL_LINE_MAX_BYTES", 1024):
            recorded = self.service.record_activity(
                {
                    "timestamp": "2026-05-23T10:00:00+07:00",
                    "username": "admin",
                    "module": "card",
                    "action": "card_opened",
                    "details": {"blob": "x" * 2048},
                }
            )["activity"]

        self.assertEqual(recorded["details_ref"], "")
        listed = self.service.list_activity({"limit": 10})
        self.assertEqual([row["id"] for row in listed["activities"]], [recorded["id"]])
        loaded = self.service.get_activity_details({"activity_id": recorded["id"]})
        self.assertEqual(loaded["details"], {})

    def test_export_returns_readable_text(self) -> None:
        self.service.record_activity(
            {
                "timestamp": "2026-05-23T10:58:00+07:00",
                "username": "admin",
                "module": "repair_order",
                "action": "repair_order_updated",
                "action_label": "Обновил работы",
                "object_type": "repair_order",
                "object_id": "order-124",
                "object_label": "ЗН 000124 • Toyota Camry",
                "summary": "Добавлена работа: замена масла; исполнитель: Иван",
                "amount": "4800",
                "source": "ui",
            }
        )

        exported = self.service.export_activity({"username": "ADMIN"})

        self.assertEqual(exported["file_name"], "operator-activity-admin.txt")
        self.assertIn("ЖУРНАЛ ДЕЙСТВИЙ ОПЕРАТОРОВ", exported["text"])
        self.assertIn("ADMIN | Заказ-наряд | Обновил работы", exported["text"])
        self.assertIn("ЗН 000124", exported["text"])

    def test_export_keeps_a_fixed_range_between_pages(self) -> None:
        now = utc_now()
        start = now - timedelta(days=1)
        current = self.activity_dir / "current"
        current.mkdir(parents=True)
        rows = [
            {
                "username": "ADMIN",
                "timestamp": (start + timedelta(seconds=i // 2)).isoformat(),
                "summary": f"row-{i}",
            }
            for i in range(1203)
        ]
        rows.extend(
            [
                {**rows[-1], "username": "SECOND"},
                {**rows[0], "timestamp": (start - timedelta(microseconds=1)).isoformat()},
            ]
        )
        (current / "sample.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        payload = {"username": "admin", "days": 1, "operator_token": "private"}
        exported = []
        names = set()
        for index, size in enumerate([500, 500, 203]):
            with patch(
                "minimal_kanban.operator_activity.utc_now",
                return_value=now + timedelta(minutes=index),
            ):
                result = self.service.export_activity(payload)
            names.add(result["file_name"])
            meta = result["meta"]
            self.assertEqual(meta["total"], 1203)
            self.assertEqual(meta["offset"], index * 500)
            self.assertEqual(meta["limit"], 500)
            self.assertEqual(meta["has_more"], index < 2)
            self.assertNotIn("private", str(result))
            self.assertIn("из 1203", result["text"])
            page = [
                line.split(" | ")[5]
                for line in result["text"].splitlines()
                if " | ADMIN | " in line
            ]
            self.assertEqual(len(page), size)
            exported.extend(page)
            if index < 2:
                self.service.record_activity(
                    {
                        "username": "admin",
                        "timestamp": (now + timedelta(minutes=index)).isoformat(),
                        "action": "operator_activity_exported",
                    }
                )
                payload.update(meta["next_page"])
            else:
                self.assertIsNone(meta["next_page"])
        self.assertEqual(len(names), 3)
        expected = sorted(rows[:1203], key=lambda row: row["timestamp"], reverse=True)
        self.assertEqual(exported, [row["summary"] for row in expected])

    def test_export_uses_the_requested_day_on_every_page(self) -> None:
        with patch.dict(os.environ, {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"}):
            for hour in (0, 1, 2, 23):
                self.service.record_activity(
                    {
                        "timestamp": f"2027-01-01T{hour:02d}:00:00+07:00",
                        "username": "operator",
                    }
                )
            self.service.record_activity(
                {"username": "operator", "timestamp": "2027-01-02T00:00:00+07:00"}
            )
            payload = {"from": "2027-01-01", "to": "01.01.2027"}
            with patch("minimal_kanban.operator_activity.MAX_ACTIVITY_PAGE_SIZE", 1):
                for hour in (23, 2, 1, 0):
                    result = self.service.export_activity(payload)
                    self.assertEqual(result["meta"]["total"], 4)
                    self.assertIn(f"T{hour:02d}:00:00+07:00 | OPERATOR", result["text"])
                    payload.update(result["meta"]["next_page"] or {})
        empty = self.service.export_activity({"offset": 99})
        self.assertIn("Строк: 0", empty["text"])
        self.assertIsNone(empty["meta"]["next_page"])

    def test_compact_activity_dry_run_and_apply_updates_aggregates(self) -> None:
        old_timestamp = (utc_now() - timedelta(days=120)).isoformat()
        recent_timestamp = (utc_now() - timedelta(days=2)).isoformat()
        old = self.service.record_activity(
            {
                "timestamp": old_timestamp,
                "username": "admin",
                "module": "card",
                "action": "card_opened",
                "action_label": "Открыл карточку",
                "object_type": "card",
                "object_id": "old-card",
                "object_label": "Старая карточка",
                "summary": "Старый просмотр",
                "source": "ui",
                "details": {"card_id": "old-card", "snapshot": "old"},
            }
        )["activity"]
        recent = self.service.record_activity(
            {
                "timestamp": recent_timestamp,
                "username": "mekh",
                "module": "repair_order",
                "action": "repair_order_updated",
                "action_label": "Обновил работы",
                "object_type": "repair_order",
                "object_id": "recent-order",
                "object_label": "Свежий ЗН",
                "summary": "Свежая строка",
                "source": "ui",
                "details": {"repair_order_id": "recent-order", "snapshot": "recent"},
            }
        )["activity"]

        dry_run = self.service.compact_activity({"dry_run": True, "retention_days": 90})
        self.assertTrue(dry_run["dry_run"])
        self.assertEqual(dry_run["eligible_rows"], 1)
        self.assertEqual(dry_run["removed_rows"], 0)
        self.assertEqual(self.service.list_activity({"limit": 10})["meta"]["total"], 2)

        applied = self.service.compact_activity(
            {"apply": True, "backup": True, "retention_days": 90}
        )
        self.assertFalse(applied["dry_run"])
        self.assertEqual(applied["eligible_rows"], 1)
        self.assertEqual(applied["removed_rows"], 1)
        self.assertTrue(applied["backup_dir"])

        listed = self.service.list_activity({"limit": 10})
        self.assertEqual([row["id"] for row in listed["activities"]], [recent["id"]])
        aggregates = self.service.get_activity_aggregates({})
        self.assertEqual(aggregates["by_user"]["ADMIN"], 1)
        self.assertEqual(aggregates["by_user"]["MEKH"], 1)
        self.assertEqual(aggregates["by_action"]["card_opened"], 1)
        self.assertEqual(aggregates["by_action"]["repair_order_updated"], 1)
        admin_aggregates = self.service.get_activity_aggregates({"username": "admin"})
        self.assertEqual(admin_aggregates["by_user"], {"ADMIN": 1})
        self.assertEqual(admin_aggregates["by_action"], {"card_opened": 1})
        self.assertNotIn("repair_order_updated", admin_aggregates["by_action"])
        recent_details = self.service.get_activity_details({"activity_id": recent["id"]})
        self.assertEqual(recent_details["details"]["snapshot"], "recent")
        detail_records = []
        for detail_file in (self.activity_dir / "details").glob("*.jsonl"):
            for line in detail_file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    detail_records.append(json.loads(line))
        self.assertEqual([record["activity_id"] for record in detail_records], [recent["id"]])
        self.assertNotEqual(old["id"], recent["id"])

    def test_compaction_reads_complete_files_and_preserves_recent_rows(self) -> None:
        now = utc_now()
        events = []
        for index in range(10):
            at = now - timedelta(days=120 if index % 2 else 2)
            events.append(
                self.service.record_activity(
                    {
                        "timestamp": at.isoformat(),
                        "username": "OPERATOR",
                        "module": "card",
                        "details": {"index": index, "note": "x" * 256},
                    }
                )["activity"]
            )
        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_JSONL_TAIL_MAX_BYTES", 700):
            self.assertLess(self.service.list_activity()["meta"]["total"], len(events))
            dry = self.service.compact_activity({"dry_run": True})
            self.assertEqual((dry["current_rows_total"], dry["eligible_rows"]), (10, 5))
            result = self.service.compact_activity({"apply": True, "backup": True})
        self.assertEqual((result["removed_rows"], result["remaining_rows"]), (5, 5))
        self.assertEqual(self.service.get_activity_aggregates()["meta"]["total"], 10)
        self.assertTrue(Path(result["backup_dir"]).is_dir())
        for index in range(0, 10, 2):
            details = self.service.get_activity_details({"activity_id": events[index]["id"]})
            self.assertEqual(details["details"]["index"], index)
        before = self._journal_contents()
        again = self.service.compact_activity({"apply": True, "backup": True})
        self.assertEqual(again["eligible_rows"], 0)
        self.assertEqual(before, self._journal_contents())

    def _journal_contents(self):
        return {path: path.read_bytes() for path in self.activity_dir.glob("*/*") if path.is_file()}

    def test_compaction_refuses_incomplete_source_before_replacement(self) -> None:
        at = (utc_now() - timedelta(days=120)).isoformat()
        self.service.record_activity({"timestamp": at, "username": "ADMIN", "details": {"a": 1}})
        aggregate = self.activity_dir / "aggregates" / f"{at[:7]}.json"
        aggregate.parent.mkdir()
        aggregate.write_text('{"rows_total":1}', encoding="utf-8")
        for path, data in [
            (next((self.activity_dir / "current").glob("*.jsonl")), b'{"incomplete":'),
            (next((self.activity_dir / "details").glob("*.jsonl")), b"not-json\n"),
            (aggregate, b"broken"),
        ]:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + data)
                before = self._journal_contents()
                for request in ({"dry_run": True}, {"apply": True, "backup": True}):
                    with self.assertRaises(ValueError):
                        self.service.compact_activity(request)
                    self.assertEqual(before, self._journal_contents())
                path.write_bytes(original)

    def test_compaction_preserves_legacy_counters_without_matching_buckets(self) -> None:
        timestamp = (utc_now() - timedelta(days=120)).isoformat()
        self.service.record_activity({"timestamp": timestamp, "username": "ADMIN"})
        summary = self.activity_dir / "aggregates" / f"{timestamp[:7]}.json"
        summary.parent.mkdir()
        summary.write_text('{"rows_total": 3, "by_user": {"ADMIN": 3}}', encoding="utf-8")
        before = self._journal_contents()
        with self.assertRaisesRegex(ValueError, "Incomplete operator activity aggregate"):
            self.service.compact_activity({"apply": True, "backup": True})
        self.assertEqual(before, self._journal_contents())
        self.assertEqual(self.service.get_activity_aggregates()["meta"]["total"], 4)

    def test_compaction_rolls_back_if_installation_stops_part_way(self) -> None:
        for age in (2, 120, 180):
            self.service.record_activity(
                {
                    "timestamp": (utc_now() - timedelta(days=age)).isoformat(),
                    "username": "ADMIN",
                    "details": {"days": age},
                }
            )
        before = self._journal_contents()
        replace = Path.replace
        writes = 0

        def fail_second(source, target):
            nonlocal writes
            if Path(target).parent.parent == self.activity_dir:
                writes += 1
                if writes == 2:
                    raise OSError("storage unavailable")
            return replace(source, target)

        with patch.object(Path, "replace", fail_second), self.assertRaises(OSError):
            self.service.compact_activity({"apply": True, "backup": True})
        self.assertGreaterEqual(writes, 2)
        self.assertEqual(before, self._journal_contents())
        self.service.compact_activity({"apply": True, "backup": True})
        self.assertEqual(self.service.get_activity_aggregates()["meta"]["total"], 3)

    def test_oversized_aggregate_file_is_ignored(self) -> None:
        aggregate_dir = self.activity_dir / "aggregates"
        aggregate_dir.mkdir(parents=True)
        aggregate_path = aggregate_dir / "2026-05.json"
        aggregate_path.write_text(
            '{"schema_version":1,"month":"2026-05","by_user":{"ADMIN":1},"padding":"xxxxxxxx"}',
            encoding="utf-8",
        )

        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_AGGREGATE_MAX_BYTES", 8):
            aggregates = self.service.get_activity_aggregates({})

        self.assertEqual(aggregates["by_user"], {})
        self.assertEqual(aggregates["by_action"], {})

    def test_numeric_activity_inputs_reject_bool_fractional_and_nonfinite_values(self) -> None:
        listed = self.service.list_activity({"offset": True, "limit": float("inf")})
        huge = self.service.list_activity({"offset": 1e308, "limit": 1e308})
        compacted = self.service.compact_activity(
            {"retention_days": 1.5, "dry_run": True, "backup": False}
        )
        capped_retention = self.service.compact_activity(
            {"retention_days": 1e308, "dry_run": True, "backup": False}
        )

        self.assertEqual(listed["meta"]["offset"], 0)
        self.assertEqual(listed["meta"]["limit"], 100)
        self.assertEqual(huge["meta"]["offset"], 1_000_000)
        self.assertEqual(huge["meta"]["limit"], 500)
        self.assertEqual(compacted["retention_days"], 90)
        self.assertEqual(capped_retention["retention_days"], 3650)

    def test_aggregate_counts_skip_bool_fractional_and_invalid_values(self) -> None:
        aggregate_dir = self.activity_dir / "aggregates"
        aggregate_dir.mkdir(parents=True)
        aggregate_path = aggregate_dir / "2026-05.json"
        aggregate_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "month": "2026-05",
                    "rows_total": 1e308,
                    "by_user": {
                        "ADMIN": True,
                        "MEKH": 2,
                        "FRACTION": 1.5,
                        "HUGE": 1e308,
                        "TEXT": "bad",
                    },
                    "by_action": {"card_opened": "3"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        aggregates = self.service.get_activity_aggregates({})

        self.assertEqual(aggregates["by_user"], {"MEKH": 2, "HUGE": 1_000_000_000})
        self.assertEqual(aggregates["by_action"], {"card_opened": 3})
        self.assertEqual(aggregates["meta"]["total"], 1_000_000_002)

    def test_aggregate_write_keeps_existing_file_when_temp_write_fails(self) -> None:
        aggregate_dir = self.activity_dir / "aggregates"
        aggregate_dir.mkdir(parents=True)
        aggregate_path = aggregate_dir / "2026-05.json"
        original_payload = {"schema_version": 1, "month": "2026-05", "rows_total": 1}
        aggregate_path.write_text(json.dumps(original_payload), encoding="utf-8")
        original_write_text = Path.write_text

        def partial_temp_write(path: Path, data: str, *args, **kwargs) -> int:
            original_write_text(path, "partial", *args, **kwargs)
            raise OSError("disk full")

        with (
            patch.object(Path, "write_text", partial_temp_write),
            self.assertRaises(OSError),
        ):
            self.service._write_aggregates(
                [
                    {
                        "timestamp": "2026-05-23T10:41:00+07:00",
                        "username": "admin",
                        "module": "card",
                        "action": "card_opened",
                        "source": "ui",
                    }
                ]
            )

        self.assertEqual(json.loads(aggregate_path.read_text(encoding="utf-8")), original_payload)
        self.assertEqual(list(aggregate_dir.glob("*.tmp")), [])

    def test_aggregate_write_rejects_payload_larger_than_read_limit_without_clobbering(
        self,
    ) -> None:
        aggregate_dir = self.activity_dir / "aggregates"
        aggregate_dir.mkdir(parents=True)
        aggregate_path = aggregate_dir / "2026-05.json"
        original_payload = {"schema_version": 1, "month": "2026-05", "rows_total": 1}
        aggregate_path.write_text(json.dumps(original_payload), encoding="utf-8")

        with patch("minimal_kanban.operator_activity.OPERATOR_ACTIVITY_AGGREGATE_MAX_BYTES", 256):
            with self.assertRaisesRegex(ValueError, "operator activity aggregate is too large"):
                self.service._write_aggregates(
                    [
                        {
                            "timestamp": "2026-05-23T10:41:00+07:00",
                            "username": "ADMIN" + "X" * 512,
                            "module": "card",
                            "action": "card_opened",
                            "source": "ui",
                        }
                    ]
                )

        self.assertEqual(json.loads(aggregate_path.read_text(encoding="utf-8")), original_payload)
        self.assertEqual(list(aggregate_dir.glob("*.tmp")), [])

    def test_activity_backup_preserves_symlinks_without_following_targets(self) -> None:
        self.activity_dir.mkdir(parents=True)
        (self.activity_dir / ".operator-activity.lock").write_text("", encoding="utf-8")

        with patch("minimal_kanban.operator_activity.shutil.copytree") as copytree:
            backup_dir = self.service._backup_activity_dir()

        self.assertTrue(backup_dir)
        copytree.assert_called_once()
        self.assertTrue(copytree.call_args.kwargs["symlinks"])


if __name__ == "__main__":
    unittest.main()
