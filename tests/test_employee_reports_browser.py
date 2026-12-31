import time
import unittest
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

from tests.browser_ui_support import UiBrowserTestCase


class EmployeeReportsBrowserTests(UiBrowserTestCase):
    def open_report_period(self):
        self.open_employees()
        self.page.locator(f'[data-employee-report="{self.runtime.employee_id}"]').click()
        dialog = self.page.locator("#employeeSalaryReconciliationPeriodModal.is-open")
        dialog.wait_for()
        requests = []

        def observe(request):
            url = urlsplit(request.url)
            if url.path == "/api/get_employee_salary_reconciliation":
                requests.append(parse_qs(url.query))

        self.page.on("request", observe)
        return dialog, requests

    def assert_invalid_report_period(self, dialog, requests):
        dialog.locator("#employeeSalaryReconciliationOpenButton").click()
        self.assertTrue(dialog.get_by_role("alert").is_visible())
        self.assertEqual(len(self.page.context.pages), 1)
        self.assertEqual(requests, [])

    def assert_valid_report_period(self, dialog, requests, **expected):
        self.assertFalse(dialog.get_by_role("alert").is_visible())
        with self.page.expect_popup() as popup:
            dialog.locator("#employeeSalaryReconciliationOpenButton").click()
        popup.value.locator("table").first.wait_for()
        popup.value.close()
        dialog.wait_for(state="hidden")
        self.assertEqual(requests, [{"employee_id": [self.runtime.employee_id], **expected}])

    def test_report_does_not_replace_invalid_or_cleared_day_count(self):
        dialog, requests = self.open_report_period()
        days = dialog.locator("#employeeSalaryReconciliationDaysInput")
        self.assertEqual(days.input_value(), "30")
        for value in ("", "0", "1.5", "367"):
            with self.subTest(days=value):
                days.fill(value)
                self.assertEqual(days.input_value(), value)
                self.assert_invalid_report_period(dialog, requests)
        days.fill("366")
        self.assert_valid_report_period(dialog, requests, days=["366"])

    def test_report_month_dates_and_print_use_the_service_day_on_a_remote_browser(self):
        from minimal_kanban.models import business_timezone

        service_now = datetime(2027, 1, 1, 0, 5, tzinfo=business_timezone())
        self.context.new_cdp_session(self.page).send(
            "Emulation.setTimezoneOverride", {"timezoneId": "America/Los_Angeles"}
        )
        self.page.clock.set_fixed_time(service_now.timestamp())
        dialog, _ = self.open_report_period()
        with self.subTest(field="month"):
            self.assertEqual(self.page.locator("#employeesMonthInput").input_value(), "2027-01")
        dialog.locator("#employeeSalaryReconciliationPeriodMode").select_option("dates")
        for suffix, expected in (("From", "2026-12-03"), ("To", "2027-01-01")):
            with self.subTest(field=suffix):
                field = dialog.locator(f"#employeeSalaryReconciliationDate{suffix}Input")
                self.assertEqual(field.input_value(), expected)

        def fix_print_timestamp(route):
            response = route.fetch()
            body = response.json()
            body["data"]["period"]["generated_at"] = service_now.astimezone(UTC).isoformat()
            route.fulfill(response=response, json=body)

        self.page.route("**/api/get_employee_salary_reconciliation?**", fix_print_timestamp)
        with self.page.expect_popup() as popup:
            dialog.locator("#employeeSalaryReconciliationOpenButton").click()
        self.assertIn("Дата: 01.01.2027", popup.value.locator(".signature").last.inner_text())

    def test_untouched_report_dates_count_both_ends_across_new_year(self):
        from minimal_kanban.models import business_timezone

        self.page.clock.set_fixed_time(
            datetime(2027, 1, 1, 12, tzinfo=business_timezone()).timestamp()
        )
        dialog, requests = self.open_report_period()
        mode = dialog.locator("#employeeSalaryReconciliationPeriodMode")
        for days, start in (("30", "2026-12-03"), ("1", "2027-01-01"), ("366", "2026-01-01")):
            with self.subTest(days=days):
                mode.select_option("days")
                dialog.locator("#employeeSalaryReconciliationDaysInput").fill(days)
                mode.select_option("dates")
                self.assertEqual(
                    dialog.locator("#employeeSalaryReconciliationDateFromInput").input_value(),
                    start,
                )
                self.assertEqual(
                    dialog.locator("#employeeSalaryReconciliationDateToInput").input_value(),
                    "2027-01-01",
                )
        self.assert_valid_report_period(
            dialog, requests, date_from=["2026-01-01"], date_to=["2027-01-01"]
        )

    def test_report_preserves_both_dates_until_the_range_is_valid(self):
        dialog, requests = self.open_report_period()
        mode = dialog.locator("#employeeSalaryReconciliationPeriodMode")
        mode.select_option("dates")
        start = dialog.locator("#employeeSalaryReconciliationDateFromInput")
        end = dialog.locator("#employeeSalaryReconciliationDateToInput")
        start.fill("2026-01-01")
        for value in ("2025-12-31", "", "2027-01-02"):
            with self.subTest(end=value):
                end.fill(value)
                mode.select_option("days")
                mode.select_option("dates")
                self.assertEqual(start.input_value(), "2026-01-01")
                self.assertEqual(end.input_value(), value)
                self.assert_invalid_report_period(dialog, requests)
        end.fill("2027-01-01")
        self.assert_valid_report_period(
            dialog, requests, date_from=["2026-01-01"], date_to=["2027-01-01"]
        )

    def test_old_print_reply_cannot_close_a_new_period_dialog(self):
        self.assert_new_period_survives_old_reply(self.runtime.salary_reset_employee_id)

    def test_old_print_reply_cannot_close_a_reopened_period_for_the_same_employee(self):
        self.assert_new_period_survives_old_reply(self.runtime.employee_id)

    def test_old_print_reply_cannot_close_a_period_edited_in_place(self):
        self.assert_new_period_survives_old_reply(None)

    def assert_new_period_survives_old_reply(self, new_employee_id):
        self.open_employees()
        held = []

        def hold_response(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            held.append((route, response))

        self.page.route("**/api/get_employee_salary_reconciliation?**", hold_response)
        self.page.locator(f'[data-employee-report="{self.runtime.employee_id}"]').click()
        with self.page.expect_popup() as popup_info:
            self.page.locator("#employeeSalaryReconciliationOpenButton").click()
        popup = popup_info.value
        self.wait_held(held)
        if new_employee_id is not None:
            self.page.locator("#employeeSalaryReconciliationCancelButton").click()
            self.page.locator(f'[data-employee-report="{new_employee_id}"]').click()
        self.page.locator("#employeeSalaryReconciliationDaysInput").fill("7")
        route, response = held.pop()
        route.fulfill(response=response)
        self.page.wait_for_timeout(300)
        self.assertTrue(
            self.page.locator("#employeeSalaryReconciliationPeriodModal.is-open").is_visible()
        )
        self.assertEqual(
            self.page.locator("#employeeSalaryReconciliationDaysInput").input_value(), "7"
        )
        self.assertTrue(popup.is_closed())

    def open_employees(self):
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.wait_for_function("state.employeesWorkspaceLoading === false")

    def wait_held(self, held):
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)

    def test_salary_reply_cannot_cover_a_newer_clients_window(self):
        self.open_employees()
        held = []
        self.page.route("**/api/get_employee_salary_ledger?**", lambda route: held.append(route))
        self.page.locator(f'[data-employee-salary="{self.runtime.employee_id}"]').click()
        self.wait_held(held)
        self.page.locator('[data-close="employees"]').click()
        self.page.locator("#clientsButton").click()
        self.page.locator("#clientsModal.is-open").wait_for()
        held.pop().continue_()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.evaluate("state.modalStack.at(-1)?.key"), "clients")

    def test_print_reply_after_logout_cannot_display_previous_salary_data(self):
        self.assert_pending_report_closes_on_access_loss(logout=True)

    def test_print_reply_is_discarded_when_employee_access_is_lost(self):
        self.assert_pending_report_closes_on_access_loss(logout=False)

    def assert_pending_report_closes_on_access_loss(self, *, logout):
        self.open_employees()
        held = []

        def hold_response(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            held.append((route, response))

        self.page.route("**/api/get_employee_salary_reconciliation?**", hold_response)
        self.page.locator(f'[data-employee-report="{self.runtime.employee_id}"]').click()
        self.page.locator("#employeeSalaryReconciliationPeriodModal.is-open").wait_for()
        with self.page.expect_popup() as popup_info:
            self.page.locator("#employeeSalaryReconciliationOpenButton").click()
        popup = popup_info.value
        self.wait_held(held)
        self.assertTrue(self.page.evaluate("operatorCanViewEmployees()"))
        if logout:
            self.page.evaluate("clearOperatorSession()")
        else:
            self.page.evaluate("revokeOperatorPermission(EMPLOYEES_READ_ACCESS_PERMISSION)")
            self.assertFalse(self.page.evaluate("operatorCanViewEmployees()"))
        route, response = held.pop()
        route.fulfill(response=response)
        self.page.wait_for_function("!state.employeeSalaryReportOpenRequest")
        self.assertTrue(popup.is_closed())

    def test_mobile_reentry_reads_a_peers_new_salary_balance(self):
        self.assert_mobile_reentry_reads_a_peers_balance(via_board=True)

    def test_mobile_panel_reopen_reads_a_peers_new_salary_balance(self):
        self.assert_mobile_reentry_reads_a_peers_balance(via_board=False)

    def assert_mobile_reentry_reads_a_peers_balance(self, *, via_board):
        employee = self.runtime.service.save_employee(
            {"name": "Synthetic mobile balance", "salary_mode": "none"}
        )["employee"]
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="more"]').click()
        self.page.locator('[data-mobile-open="employees"]').click()
        self.page.wait_for_function(
            "state.employeesLoadedMonth === state.payrollMonth && !state.mobileEmployeesLoading"
        )
        if via_board:
            self.page.locator('[data-mobile-view="board"]').click()
        else:
            self.page.locator("#mobileEmployeesBackButton").click()
        self.runtime.service.create_employee_shift_accrual(
            {"employee_id": employee["id"], "amount_minor": 1735}
        )
        if via_board:
            self.page.locator('[data-mobile-view="more"]').click()
        else:
            self.page.locator('[data-mobile-open="employees"]').click()
        self.page.wait_for_function("!state.mobileEmployeesLoading")
        actual = self.page.evaluate(
            "id => state.employees.find(row=>row.id===id)?.balance_total", employee["id"]
        )
        self.assertEqual(actual, "17.35")
        row = self.page.locator(f'[data-mobile-employee-id="{employee["id"]}"]')
        self.assertEqual(row.locator(".mobile-employee-row__balance").inner_text(), "17,35 ₽")
        row.click()
        amounts = self.page.locator("#mobileEmployeeDetail .mobile-employee-kpi strong")
        self.assertEqual(amounts.nth(0).inner_text(), "17,35 ₽")
        self.assertEqual(amounts.nth(1).inner_text(), "17,35 ₽")


if __name__ == "__main__":
    unittest.main()
