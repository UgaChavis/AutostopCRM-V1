from __future__ import annotations

# The fixture import sets up the source path before application imports.
# ruff: noqa: I001
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tests import test_api as api_test_module
from tests.services_case import CardServiceCase

from minimal_kanban.services.errors import ServiceError

FROZEN_NOW = datetime.fromisoformat("2026-07-18T12:00:00+07:00")
INVALID_CALENDAR_MONTHS = ("2026-00", "2026-13", "0000-01", "9999-12")


class PayrollMonthValidationTests(CardServiceCase):
    @patch.dict("os.environ", {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"})
    def test_weekly_salary_in_dated_statement_stops_at_generation_time(self) -> None:
        created = datetime(2026, 12, 28, 3, tzinfo=UTC)
        patches = self._patch_time(created)
        with patches[0], patches[1], patches[2]:
            employee = self.service.save_employee(
                {"name": "Weekly", "salary_mode": "salary_only", "base_salary": "1000"}
            )["employee"]
        before = self.state_file.read_bytes()
        payday = datetime(2027, 1, 1, 13, tzinfo=UTC)  # Friday, 20:00 in Krasnoyarsk
        query = {"employee_id": employee["id"]}
        for moment, expected in (
            (payday - timedelta(microseconds=1), "0"),
            (payday, "1000"),
            (payday + timedelta(days=7), "2000"),
        ):
            with (
                self.subTest(moment=moment),
                patch("minimal_kanban.models.utc_now", return_value=moment),
            ):
                statement = self.service.get_employee_salary_reconciliation(
                    {**query, "date_from": "2027-01-01", "date_to": "2027-01-31"}
                )
                self.assertEqual(statement["period"]["date_to"], "2027-01-31")
                self.assertEqual(statement["totals"]["accrued_total"], expected)
                report = self.service.get_employee_salary_report({**query, "month": "2027-01"})
                self.assertEqual(report["totals"]["accrued_total"], expected)
                self.assertTrue(
                    all(
                        datetime.fromisoformat(row["date_iso"]) <= moment
                        for row in statement["rows"]
                    )
                )
        self.assertEqual(self.state_file.read_bytes(), before)

    @patch.dict("os.environ", {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"})
    def test_reconciliation_calendar_limits_do_not_overflow(self) -> None:
        employee = self.service.save_employee(
            {"name": "Limits", "salary_mode": "salary_only", "base_salary": "1000"}
        )["employee"]
        before = self.state_file.read_bytes()
        with self.assertRaises(ServiceError) as error:
            self.service.get_employee_salary_reconciliation(
                {"employee_id": employee["id"], "date_from": "0001-01-01", "date_to": "0001-01-01"}
            )
        self.assertEqual(error.exception.status_code, 400)
        result = self.service.get_employee_salary_reconciliation(
            {"employee_id": employee["id"], "date_from": "9999-12-31", "date_to": "9999-12-31"}
        )
        self.assertEqual(result["rows"], [])
        self.assertEqual(self.state_file.read_bytes(), before)

    def test_calendar_month_errors_are_validation_errors_and_do_not_write(self) -> None:
        employee = self.service.save_employee({"name": "Calendar boundary"})["employee"]
        before = self.state_file.read_bytes()
        for method_name in (
            "get_payroll_report",
            "list_employees",
            "get_employee_salary_report",
        ):
            for month in INVALID_CALENDAR_MONTHS:
                with self.subTest(method=method_name, month=month):
                    with self.assertRaises(ServiceError) as error:
                        getattr(self.service, method_name)(
                            {"employee_id": employee["id"], "month": month}
                        )
                    self.assertEqual(error.exception.code, "validation_error")
                    self.assertEqual(error.exception.status_code, 400)
                    self.assertEqual(error.exception.details["field"], "month")
                    self.assertEqual(self.state_file.read_bytes(), before)

    @patch("minimal_kanban.models.utc_now", return_value=FROZEN_NOW)
    def test_legacy_missing_and_malformed_months_use_current_business_month(self, _clock) -> None:
        for month in (None, "", "invalid", "2026-1"):
            with self.subTest(month=month):
                self.assertEqual(
                    self.service.get_payroll_report({"month": month})["month"], "2026-07"
                )

    def test_valid_month_and_existing_prefix_normalization_are_preserved(self) -> None:
        for month, expected in (("2026-02", "2026-02"), ("2026-10suffix", "2026-10")):
            with self.subTest(month=month):
                self.assertEqual(
                    self.service.get_payroll_report({"month": month})["month"], expected
                )

    def test_unicode_decimal_digits_use_the_same_canonical_month_for_reports(self) -> None:
        employee = self.service.save_employee({"name": "Calendar digits"})["employee"]
        for month in ("２０２６-１０", "٢٠٢٦-١٠"):
            with self.subTest(month=month):
                self.assertEqual(
                    self.service.get_payroll_report({"month": month})["month"], "2026-10"
                )
                self.service.get_employee_salary_report(
                    {"employee_id": employee["id"], "month": month}
                )


class SalaryCorrectionMonthTests(CardServiceCase):
    @patch.dict("os.environ", AUTOSTOPCRM_BUSINESS_TIMEZONE="Asia/Krasnoyarsk")
    def test_salary_detail_keeps_the_original_month_and_dates_each_reversal(self) -> None:
        midnight = datetime(2026, 12, 31, 17, tzinfo=UTC)
        clocks = self._patch_time(midnight - timedelta(minutes=1))
        with clocks[0], clocks[1], clocks[2]:
            first, second = [
                self.service.save_employee(
                    {"name": name, "work_percent": "20", "material_percent": "10"}
                )["employee"]["id"]
                for name in ("First", "Second")
            ]
            box = self.service.create_cashbox({"name": "Наличные"})["cashbox"]["id"]
            card = self.service.create_card({"vehicle": "Test", "title": "Order"})["card"]
            card_id = card["id"]
            work = {"name": "Old work", "quantity": "2", "price": "120", "executor_id": first}
            material = {
                "name": "Part",
                "quantity": "3",
                "price": "200",
                "cost_price": "130",
                "executor_id": first,
            }
            self.service.update_repair_order(
                {
                    "card_id": card_id,
                    "expected_updated_at": card["updated_at"],
                    "repair_order": {
                        "works": [work],
                        "materials": [material],
                        "payments": [
                            {"amount": "840", "cashbox_id": box, "paid_at": "31.12.2026 23:59"}
                        ],
                    },
                }
            )
            self.service.set_repair_order_status({"card_id": card_id, "status": "closed"})

        def detail(employee_id, month, expected):
            query = {"employee_id": employee_id, "month": month}
            result = self.service.get_employee_salary_report(query)
            summary = self.service.get_payroll_report(query)["summary"]
            self.assertEqual(summary[0]["accrued_total"], expected)
            self.assertEqual(result["totals"]["accrued_total"], expected)
            return result

        clocks = self._patch_time(midnight)
        with clocks[0], clocks[1], clocks[2]:
            self.service.reopen_repair_order(
                {
                    "card_id": card_id,
                    "expected_updated_at": self.card_revision(card_id),
                    "reason_code": "other",
                    "reason_note": "Change executor",
                    "idempotency_key": "january-correction",
                }
            )
            december = detail(first, "2026-12", "69")
            january = detail(first, "2027-01", "-69")
            self.assertEqual(december["days"][0]["date"], "2026-12-31")
            self.assertEqual(january["days"][0]["date"], "2027-01-01")
            order = january["days"][0]["repair_orders"][0]
            self.assertEqual(order["works"][0]["accrued_minor"], -4800)
            self.assertEqual(order["materials"][0]["accrued_minor"], -2100)
            self.assertEqual(order["material_profit_total"], "-210")
            self.assertIn("Сторно", january["text"])
            self.service.update_repair_order(
                {
                    "card_id": card_id,
                    "expected_updated_at": self.card_revision(card_id),
                    "repair_order": {
                        "works": [{**work, "name": "New work", "executor_id": second}],
                        "materials": [{**material, "executor_id": second}],
                    },
                }
            )
            self.service.set_repair_order_status(
                {
                    "card_id": card_id,
                    "status": "closed",
                    "idempotency_key": "january-reclose",
                    "expected_updated_at": self.card_revision(card_id),
                }
            )
            before = self.state_file.read_bytes()
            self.assertEqual(detail(first, "2026-12", "69"), december)
            self.assertEqual(detail(first, "2027-01", "-69"), january)
            self.assertIn("Old work", december["text"])
            self.assertEqual(order["works"][0]["quantity"], "2")
            self.assertEqual(order["materials"][0]["cost_price"], "130")
            self.assertIn("New work", detail(second, "2027-01", "69")["text"])
            self.assertEqual(self.state_file.read_bytes(), before)


class PayrollMonthValidationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = api_test_module.ApiServerTests()
        self.addCleanup(self._cleanup_api)
        self.api.setUp()

    def _cleanup_api(self) -> None:
        self.assertTrue(self.api.doCleanups(), "API fixture cleanup failed")

    def test_invalid_calendar_months_return_400_on_payroll_reads(self) -> None:
        employee = self.api.service.save_employee({"name": "HTTP calendar boundary"})["employee"]
        for operation, month in (
            ("get_payroll_report", "2026-13"),
            ("list_employees", "2026-00"),
            ("get_employee_salary_report", "9999-12"),
        ):
            with self.subTest(operation=operation, month=month):
                status, response = self.api.request(
                    f"/api/{operation}", {"employee_id": employee["id"], "month": month}
                )
                self.assertEqual(status, 400)
                self.assertEqual(response["error"]["code"], "validation_error")
                self.assertEqual(response["error"]["details"]["field"], "month")
