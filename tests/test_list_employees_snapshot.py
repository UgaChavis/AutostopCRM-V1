from __future__ import annotations

import logging
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.models import (  # noqa: E402
    _parse_aware_iso_datetime_cached,
    business_timezone,
    clear_business_timezone_cache,
)
from minimal_kanban.repair_order import RepairOrderRow  # noqa: E402
from minimal_kanban.services.card_service import CardService  # noqa: E402
from minimal_kanban.services.payroll_read_snapshot import (  # noqa: E402
    PAYROLL_READ_SETTING_KEYS,
    PayrollReadCard,
    PayrollReadOrder,
    SalaryBalanceReadTransaction,
    detach_employee_list_inputs,
)
from minimal_kanban.storage.json_store import JsonStore  # noqa: E402


class ListEmployeesSnapshotTests(unittest.TestCase):
    def test_personal_reports_only_normalize_the_requested_employees_shifts(self):
        staff = [
            self.service.save_employee({"name": name, "salary_mode": "none"})["employee"]["id"]
            for name in ("First", "Second")
        ]
        for employee_id in staff:
            self.service.create_employee_shift_accrual(
                {
                    "employee_id": employee_id,
                    "created_at": "2026-11-20T12:00:00+07:00",
                    "amount_minor": 100,
                }
            )
        selected = {"employee_id": staff[1], "month": "2026-11"}
        for read, payload, expected in [
            (self.service.get_employee_salary_report, selected, staff[1:]),
            (
                self.service.get_employee_salary_reconciliation,
                {"employee_id": staff[1], "date_from": "2026-11-01", "date_to": "2026-11-30"},
                staff[1:],
            ),
            (self.service.get_payroll_report, selected, staff[1:]),
            (self.service.get_payroll_report, {"month": "2026-11"}, staff),
        ]:
            with self.subTest(read=read.__name__, selected=len(expected)):
                with patch.object(
                    self.service,
                    "_normalized_employee_shift_accrual",
                    wraps=self.service._normalized_employee_shift_accrual,
                ) as normalize:
                    read(payload)
                self.assertCountEqual(
                    [call.args[0]["employee_id"] for call in normalize.call_args_list], expected
                )

    def test_salary_report_uses_one_snapshot_while_new_accrual_is_saved(self) -> None:
        self._check_accrual_report_snapshot(
            self.service.get_employee_salary_report,
            "_build_employee_salary_report",
            {"month": "2026-11"},
            lambda report: report["totals"]["shift_accrual_total_minor"],
        )

    def test_salary_reconciliation_uses_one_snapshot_while_new_accrual_is_saved(self) -> None:
        self._check_accrual_report_snapshot(
            self.service.get_employee_salary_reconciliation,
            "_build_employee_salary_reconciliation",
            {"date_from": "2026-11-01", "date_to": "2026-11-30"},
            lambda report: report["totals"]["accrued_total_minor"],
        )

    def test_payroll_report_uses_one_snapshot_while_new_accrual_is_saved(self) -> None:
        self._check_accrual_report_snapshot(
            self.service.get_payroll_report,
            "_build_payroll_report",
            {"month": "2026-11"},
            lambda report: Decimal(report["summary"][0]["shift_accrued_total"]) * 100,
        )

    def _check_accrual_report_snapshot(self, read, builder, period, total) -> None:
        employee = self.service.save_employee(
            {"name": "Synthetic employee", "salary_mode": "none"}
        )["employee"]
        query = {"employee_id": employee["id"], **period}
        accrual = {"employee_id": employee["id"], "created_at": "2026-11-20T12:00:00+07:00"}
        self.service.create_employee_shift_accrual({**accrual, "amount_minor": 100})
        started = threading.Event()
        resume = threading.Event()
        build = getattr(self.service, builder)

        def pause_report(*args, **kwargs):
            started.set()
            self.assertTrue(resume.wait(10))
            return build(*args, **kwargs)

        with ThreadPoolExecutor(max_workers=2) as workers:
            with patch.object(self.service, builder, side_effect=pause_report):
                pending = workers.submit(read, query)
                try:
                    self.assertTrue(started.wait(5))
                    workers.submit(
                        self.service.create_employee_shift_accrual, {**accrual, "amount_minor": 200}
                    ).result(timeout=5)
                finally:
                    resume.set()
                report = pending.result(timeout=5)

        self.assertEqual(total(report), 100)
        self.assertEqual(total(read(query)), 300)

    def test_detached_projection_matches_deepcopy_and_preserves_shared_nested_sources(self) -> None:
        employee = self.service.save_employee(
            {"name": "Общие вложенные данные", "salary_mode": "none"}
        )["employee"]
        self.service.create_card({"title": "Общий источник"})
        bundle = self.store.read_bundle()
        nested = {"values": [1, {"memo": ["synthetic"]}]}
        bundle["settings"]["employees"][0]["synthetic_extra"] = nested
        bundle["cards"][0].repair_order.payroll_postings = [nested]
        projected = {
            "settings": {key: bundle["settings"].get(key) for key in PAYROLL_READ_SETTING_KEYS},
            "cards": [
                PayrollReadCard(
                    card.id,
                    card.vehicle,
                    PayrollReadOrder(
                        number=card.repair_order.number,
                        status=card.repair_order.status,
                        closed_at=card.repair_order.closed_at,
                        vehicle=card.repair_order.vehicle,
                        payroll_postings=card.repair_order.payroll_postings,
                        works=[],
                        materials=[],
                    ),
                )
                for card in bundle["cards"]
            ],
            "cashboxes": [],
            "cash_transactions": [
                SalaryBalanceReadTransaction(
                    item.employee_id, item.transaction_kind, item.amount_minor, item.created_at
                )
                for item in bundle["cash_transactions"]
            ],
        }
        expected = deepcopy(projected)
        actual = detach_employee_list_inputs(bundle)
        self.assertEqual(actual, expected)
        self.assertIs(
            actual["settings"]["employees"][0]["synthetic_extra"],
            actual["cards"][0].repair_order.payroll_postings[0],
        )
        nested["values"][1]["memo"].append("changed")
        self.assertEqual(actual, expected)
        self.assertEqual(actual["settings"]["employees"][0]["id"], employee["id"])

    def test_unrelated_card_and_settings_payloads_are_not_copied(self) -> None:
        class UnrelatedPayload:
            def __deepcopy__(self, memo):
                raise AssertionError("payroll copied unrelated card/settings data")

        employee = self.service.save_employee({"name": "Лёгкий снимок", "salary_mode": "none"})[
            "employee"
        ]
        self.service.create_employee_shift_accrual(
            {"employee_id": employee["id"], "amount_minor": 1735}
        )
        self.service.create_card({"title": "Карточка с посторонним содержимым"})
        expected = self._old_full_result("2026-10")
        bundle = self.store.read_bundle()
        bundle["cards"][0].ai_autofill_log.append(UnrelatedPayload())
        bundle["settings"]["unrelated_large_payload"] = UnrelatedPayload()
        bundle["cards"][0].repair_order.cycles.append({"details": UnrelatedPayload()})
        bundle["cards"][0].repair_order.active_correction["metadata"] = UnrelatedPayload()
        self.assertEqual(self.service.list_employees({"month": "2026-10"}), expected)

    def test_payroll_projection_detaches_mutable_order_and_salary_inputs(self) -> None:
        employee = self.service.save_employee(
            {"name": "Независимые данные", "salary_mode": "none"}
        )["employee"]
        self.service.create_employee_shift_accrual(
            {"employee_id": employee["id"], "amount_minor": 1735}
        )
        self.service.create_card({"title": "Исходный заказ", "vehicle": "Синтетический автомобиль"})
        bundle = self.store.read_bundle()
        detached = detach_employee_list_inputs(bundle)
        before = deepcopy(detached["cards"][0].repair_order)
        bundle["cards"][0].repair_order.number = "CHANGED-AFTER-READ"
        bundle["settings"]["employee_shift_accruals"][0]["amount_minor"] = 9999
        self.assertEqual(detached["cards"][0].repair_order, before)
        self.assertEqual(detached["settings"]["employee_shift_accruals"][0]["amount_minor"], 1735)
        self.assertEqual(detached["cards"][0].vehicle, "Синтетический автомобиль")

    def test_employee_list_reads_only_postings_or_accrued_legacy_rows(self) -> None:
        employee = self.service.save_employee({"name": "Test employee", "salary_mode": "none"})[
            "employee"
        ]
        self.service.create_card({"title": "Legacy work"})
        bundle = self.store.read_bundle()
        order = bundle["cards"][0].repair_order
        order.number = "TEST-01"
        order.vehicle = "Test vehicle"
        order.status = "closed"
        order.closed_at = "12.10.2026 12:00"
        instant = "2026-10-12T05:00:00+00:00"
        other = RepairOrderRow(
            name="Unaccrued", executor_id=employee["id"], quantity="1", price="999"
        )
        work = RepairOrderRow(
            name="Work",
            quantity="1",
            price="500",
            executor_id="former",
            work_executor_id_snapshot=employee["id"],
            salary_amount="73.25",
            salary_accrued_at=instant,
        )
        material = RepairOrderRow(
            name="Material",
            quantity="2",
            price="50",
            cost_price="35",
            material_executor_id_snapshot=employee["id"],
            material_profit="30",
            material_salary_amount="4.50",
            material_salary_accrued_at=instant,
        )
        order.works = [other, work]
        order.materials = [material, other]
        expected = self._old_full_result("2026-10")
        self.assertEqual(self.service.list_employees({"month": "2026-10"}), expected)
        self.assertEqual(expected["employees"][0]["balance_total"], "77.75")
        self.assertTrue(expected["detail_rows"])
        projection = detach_employee_list_inputs(bundle)["cards"][0].repair_order
        self.assertEqual(projection.works, [work])
        self.assertEqual(projection.materials, [material])
        self.assertIsNot(projection.works[0], work)
        self.assertIsNot(projection.materials[0], material)
        posting = {
            "id": "one",
            "posting_type": "work",
            "employee_id": employee["id"],
            "created_at": instant,
            "amount_minor": 5800,
        }
        reversal = {**posting, "id": "two", "related_posting_id": "one", "amount_minor": -5800}
        for status, postings in (
            ("open", []),
            ("closed", [posting]),
            ("open", [posting, reversal]),
        ):
            with self.subTest(status=status, entries=len(postings)):
                order.status, order.payroll_postings = status, postings
                projection = detach_employee_list_inputs(bundle)["cards"][0].repair_order
                self.assertEqual(projection.payroll_postings, postings)
                self.assertEqual((projection.works, projection.materials), ([], []))
                self.assertEqual(
                    self.service.list_employees({"month": "2026-10"}),
                    self._old_full_result("2026-10"),
                )

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        logger = logging.getLogger(f"test.list_employees_snapshot.{self._testMethodName}")
        logger.addHandler(logging.NullHandler())
        self.store = JsonStore(state_file=Path(self.temp_dir.name) / "state.json", logger=logger)
        self.service = CardService(self.store, logger)

    def _old_full_result(self, month: str) -> dict:
        """Reference implementation of the former all-under-lock list path."""
        bundle = self.store.read_bundle()
        employees = self.service._employees_from_settings(bundle["settings"])
        employees_by_id = {item["id"]: item for item in employees}
        shifts = self.service._employee_shift_accruals_from_settings(
            bundle["settings"], employees_by_id=employees_by_id
        )
        orders = self.service._employee_repair_order_accruals_from_settings(
            bundle["settings"], employees_by_id=employees_by_id
        )
        resets = self.service._employee_salary_balance_resets_from_settings(
            bundle["settings"], employees_by_id=employees_by_id
        )
        report = self.service._build_payroll_report(
            bundle["cards"],
            employees,
            shift_accruals=shifts,
            repair_order_accruals=orders,
            month=month,
        )
        balances = {
            item["id"]: self.service._build_employee_salary_balance_summary(
                bundle["cards"],
                bundle["cashboxes"],
                bundle["cash_transactions"],
                item,
                shift_accruals=shifts,
                repair_order_accruals=orders,
                salary_balance_resets=resets,
                months=6,
            )["balance_total"]
            for item in employees
        }
        return {
            "employees": [
                self.service._employee_with_current_payroll_term(
                    {**item, "balance_total": balances.get(item["id"], "0")}
                )
                for item in employees
            ],
            "month": month,
            "summary": report["summary"],
            "detail_rows": report["detail_rows"],
        }

    def test_grouped_snapshot_matches_original_full_response(self) -> None:
        first = self.service.save_employee(
            {"name": "Механик Один", "salary_mode": "percent_only", "work_percent": "30"}
        )["employee"]
        second = self.service.save_employee({"name": "Механик Два", "salary_mode": "none"})[
            "employee"
        ]
        cashbox = self.service.create_cashbox({"name": "Зарплатная касса"})["cashbox"]
        card = self.service.create_card(
            {"vehicle": "Синтетический автомобиль", "title": "Зарплата", "deadline": {"hours": 2}}
        )["card"]
        self.service.update_card(
            {
                "expected_updated_at": self.service.get_card({"card_id": card["id"]})["card"][
                    "updated_at"
                ],
                "card_id": card["id"],
                "repair_order": {
                    "number": "SALARY-TEST",
                    "status": "open",
                    "client": "Синтетический клиент",
                    "vehicle": "Синтетический автомобиль",
                    "payments": [
                        {"amount": "10000", "paid_at": "23.09.2026 10:00", "payment_method": "cash"}
                    ],
                    "works": [
                        {
                            "name": "Работа",
                            "quantity": "1",
                            "price": "10000",
                            "executor_id": first["id"],
                        }
                    ],
                },
            }
        )
        self.service.set_repair_order_status({"card_id": card["id"], "status": "closed"})
        self.service.create_employee_shift_accrual(
            {"employee_id": second["id"], "amount_minor": 13579, "note": "Смена"}
        )
        self.service.create_employee_salary_transaction(
            {
                "employee_id": first["id"],
                "transaction_kind": "salary_payout",
                "amount_minor": 4200,
                "cashbox_id": cashbox["id"],
            }
        )
        self.service.create_employee_salary_transaction(
            {
                "employee_id": second["id"],
                "transaction_kind": "salary_advance",
                "amount_minor": 2500,
                "cashbox_id": cashbox["id"],
            }
        )
        bundle = self.store.read_bundle()
        settings = dict(bundle["settings"])
        created_at = datetime.now(UTC).isoformat()
        legacy_accrual = {
            "id": "synthetic-order-accrual",
            "kind": "accrual",
            "employee_id": second["id"],
            "card_id": card["id"],
            "repair_order_number": "SALARY-TEST",
            "amount_minor": 6300,
            "base_amount_minor": 210000,
            "percent": "3",
            "created_at": created_at,
        }
        settings["employee_repair_order_accruals"] = [
            legacy_accrual,
            {
                **legacy_accrual,
                "id": "synthetic-order-reversal",
                "kind": "reversal",
                "amount_minor": 1100,
                "related_accrual_id": legacy_accrual["id"],
            },
        ]
        self.store.write_bundle(**{**bundle, "settings": settings})
        month = "2026-09"
        self.assertEqual(
            self.service.list_employees({"month": month}), self._old_full_result(month)
        )

    def test_full_report_releases_lock_and_uses_one_consistent_snapshot(self) -> None:
        employee = self.service.save_employee({"name": "Сотрудник снимка", "salary_mode": "none"})[
            "employee"
        ]
        report_started = threading.Event()
        allow_report = threading.Event()
        build_report = self.service._build_payroll_report

        def delayed_report(*args, **kwargs):
            report_started.set()
            if not allow_report.wait(5):
                raise AssertionError("report did not resume")
            return build_report(*args, **kwargs)

        with patch.object(self.service, "_build_payroll_report", side_effect=delayed_report):
            with ThreadPoolExecutor(max_workers=2) as executor:
                full = executor.submit(self.service.list_employees, {"month": "2026-09"})
                self.assertTrue(report_started.wait(5))
                try:
                    reference = executor.submit(
                        self.service.list_employees,
                        {"references_only": True, "month": "2026-09"},
                    )
                    self.assertEqual(
                        reference.result(timeout=2)["employees"][0]["id"], employee["id"]
                    )
                    self.service.create_employee_shift_accrual(
                        {"employee_id": employee["id"], "amount_minor": 12345}
                    )
                finally:
                    allow_report.set()
                before_write = full.result(timeout=5)

        self.assertEqual(before_write["employees"][0]["balance_total"], "0")
        after_write = self.service.list_employees({"month": "2026-09"})
        self.assertEqual(after_write["employees"][0]["balance_total"], "123.45")

    def test_employee_salary_report_uses_the_same_local_day_for_filter_and_display(self) -> None:
        employee = self.service.save_employee({"name": "Test employee", "salary_mode": "none"})[
            "employee"
        ]
        timestamps = {
            "1": "2026-08-31T17:30:00+00:00",
            "2": "2026-09-01T00:20:00+07:00",
            "3": "2026-09-01T07:30:00+00:00",
            "4": "2026-09-30T17:00:00+00:00",
        }
        for number in timestamps:
            self.service.create_card({"title": f"Test order {number}"})
        bundle = self.store.read_bundle()
        for card, (number, timestamp) in zip(bundle["cards"], timestamps.items(), strict=True):
            order = card.repair_order
            order.number = number
            order.status = "closed"
            order.closed_at = timestamp
            order.works = [
                RepairOrderRow(
                    name="Work",
                    quantity="1",
                    price="500",
                    executor_id=employee["id"],
                    salary_amount="50",
                    salary_accrued_at=timestamp,
                )
            ]

        def report_in(zone):
            with (
                patch.dict("os.environ", AUTOSTOPCRM_BUSINESS_TIMEZONE=zone),
                patch.object(self.store, "read_bundle", return_value=bundle),
            ):
                return self.service.get_employee_salary_report(
                    {"employee_id": employee["id"], "month": "2026-09"}
                )

        local = report_in("Asia/Krasnoyarsk")
        self.assertEqual([day["date"] for day in local["days"]], ["2026-09-01"])
        self.assertEqual(local["totals"]["work_accrued_total_minor"], 15000)
        rows = local["days"][0]["repair_orders"]
        self.assertEqual([row["repair_order_number"] for row in rows], ["3", "1", "2"])
        self.assertEqual(
            [row["closed_at"] for row in rows],
            ["01.09.2026 14:30", "01.09.2026 00:30", "01.09.2026 00:20"],
        )
        self.assertNotIn("31.08.2026", local["text"])
        self.assertEqual(rows[1]["closed_at_iso"], "2026-09-01T00:30:00+07:00")
        utc = report_in("UTC")
        self.assertEqual(utc["totals"]["work_accrued_total_minor"], 10000)
        self.assertEqual([day["date"] for day in utc["days"]], ["2026-09-30", "2026-09-01"])
        self.assertEqual(utc["days"][1]["repair_orders"][0]["closed_at"], "01.09.2026 07:30")
        self.assertEqual(
            [card.repair_order.closed_at for card in bundle["cards"]], list(timestamps.values())
        )

    def test_payroll_report_uses_one_business_zone_and_sorts_each_shared_minute_once(self) -> None:
        employee = self.service.save_employee({"name": "Механик", "salary_mode": "none"})[
            "employee"
        ]
        start = "2026-08-31T17:00:00+00:00"
        end = "2026-09-30T17:00:00+00:00"
        row = {"employee_id": employee["id"], "amount_minor": 100}
        postings = [
            dict(row, created_at=timestamp, posting_type=kind, base_amount="2")
            for timestamp in (start, end)
            for kind in ("work", "repair_order")
        ]
        order = PayrollReadOrder("A", "closed", start, "Тест", postings, [], [])
        card = PayrollReadCard("one", "Тест", order)
        shifts = [dict(row, created_at=timestamp) for timestamp in (start, end)]
        for zone, included in (
            ("Asia/Krasnoyarsk", "01.09.2026 00:00"),
            ("UTC", "30.09.2026 17:00"),
        ):
            with (
                self.subTest(zone=zone),
                patch.dict("os.environ", AUTOSTOPCRM_BUSINESS_TIMEZONE=zone),
                patch(
                    "minimal_kanban.services.card_service_payroll.business_timezone",
                    wraps=business_timezone,
                ) as timezone,
                patch.object(
                    self.service,
                    "_repair_order_sortable_datetime",
                    wraps=self.service._repair_order_sortable_datetime,
                ) as sort_time,
            ):
                report = self.service._build_payroll_report(
                    [card], [employee], shift_accruals=shifts, month="2026-09"
                )
                rows = report["detail_rows"]
                self.assertCountEqual(
                    [item["row_type"] for item in rows],
                    ["work", "shift_accrual", "repair_order_accrual"],
                )
                self.assertEqual({item["closed_at"] for item in rows}, {included})
                self.assertEqual([item["salary_amount"] for item in rows], ["1"] * 3)
                timezone.assert_called_once_with()
                sort_time.assert_called_once_with(included)

    def test_payroll_sorts_totals_numerically_and_keeps_equal_time_shift_order(self) -> None:
        shifts = [
            {
                "employee_id": employee,
                "employee_name": employee,
                "amount_minor": amount,
                "created_at": "2026-09-15T09:00:00Z",
            }
            for employee, amount in (("A", 920), ("B", 1005), ("C", 920))
        ]
        report = self.service._build_payroll_report([], [], shift_accruals=shifts, month="2026-09")
        self.assertEqual(
            [(row["employee_id"], row["total_salary"]) for row in report["summary"]],
            [("B", "10.05"), ("C", "9.2"), ("A", "9.2")],
        )
        self.assertTrue(
            all(row["accrued_total"] == row["total_salary"] for row in report["summary"])
        )
        self.assertEqual(
            [(row["employee_id"], row["salary_amount"]) for row in report["detail_rows"]],
            [("A", "9.2"), ("B", "10.05"), ("C", "9.2")],
        )

    def test_shift_sort_reuses_equal_times_only_within_one_read(self) -> None:
        shift = {"employee_id": "test", "amount_minor": 100}
        settings = {
            "employee_shift_accruals": [
                dict(shift, id="b", created_at="2026-09-16T12:00:00+07:00"),
                dict(shift, id="c", created_at="2026-09-16T04:00:00+00:00"),
                dict(shift, id="a", created_at="2026-09-16T12:00:00+07:00"),
            ]
        }
        with patch.object(
            self.service,
            "_repair_order_sortable_datetime",
            wraps=self.service._repair_order_sortable_datetime,
        ) as sort_time:
            for call_count in (2, 4):
                rows = self.service._employee_shift_accruals_from_settings(settings)
                self.assertEqual([row["id"] for row in rows], ["c", "a", "b"])
                self.assertEqual(sort_time.call_count, call_count)

    def test_list_employees_is_identical_with_cold_and_warm_datetime_parse_cache(self) -> None:
        employee = self.service.save_employee(
            {
                "name": "Сотрудник кэша",
                "salary_mode": "salary_plus_percent",
                "base_salary": "40000",
            }
        )["employee"]
        bundle = self.store.read_bundle()
        settings = dict(bundle["settings"])
        timestamp = "2026-09-16T12:00:00+07:00"
        settings["employee_shift_accruals"] = [
            {
                "id": f"cache-shift-{index:03d}",
                "employee_id": employee["id"],
                "employee_name": employee["name"],
                "amount_minor": 10000 + index,
                "created_at": timestamp,
                "updated_at": timestamp,
                "note": "Синтетическая смена",
                "actor_name": "TEST",
                "source": "system",
            }
            for index in range(24)
        ]
        self.store.write_bundle(**{**bundle, "settings": settings})

        clear_business_timezone_cache()
        cold = self.service.list_employees({"month": "2026-09"})
        cold_cache_info = _parse_aware_iso_datetime_cached.cache_info()
        warm = self.service.list_employees({"month": "2026-09"})
        warm_cache_info = _parse_aware_iso_datetime_cached.cache_info()

        self.assertEqual(cold, warm)
        self.assertGreater(cold_cache_info.hits, 0)
        self.assertGreater(warm_cache_info.hits, cold_cache_info.hits)


if __name__ == "__main__":
    unittest.main()
