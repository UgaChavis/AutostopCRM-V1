"""Profile save ownership and recovery against disposable native employee data."""

import json
import time

from tests.browser_ui_support import UiBrowserTestCase


class EmployeeProfileBrowserTests(UiBrowserTestCase):
    def open_profile(self):
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.locator(f'[data-employee-id="{self.runtime.employee_id}"]').click()
        self.page.locator("#employeePositionInput").fill("Synthetic profile draft")

    def test_stale_editor_cannot_replace_another_operators_profile_changes(self):
        self.open_profile()
        before = self.page.evaluate("selectedEmployeeRecord().updated_at")
        changed = self.runtime.service.save_employee(
            {
                "employee_id": self.runtime.employee_id,
                "name": "Synthetic other operator",
                "position": "Other operator change",
            }
        )["employee"]
        # A background update of the shared reference must not upgrade this open draft.
        self.page.evaluate("e => Object.assign(selectedEmployeeRecord(), e)", changed)
        with self.page.expect_response("**/api/save_employee") as reply:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(reply.value.status, 409)
        self.page.evaluate("updateSnapshotStatusLine()")
        self.assertTrue(self.page.locator('#employeeProfileConflict[role="alert"]').is_visible())
        self.assertEqual(reply.value.request.post_data_json["expected_employee_updated_at"], before)
        self.assertEqual(
            self.page.locator("#employeePositionInput").input_value(), "Synthetic profile draft"
        )
        self.assertFalse(self.page.locator("#employeeSaveButton").is_disabled())
        self.assertEqual(self.writes.count("save_employee"), 1)
        saved = next(
            row
            for row in self.runtime.service.list_employees()["employees"]
            if row["id"] == self.runtime.employee_id
        )
        self.assertEqual(saved["position"], "Other operator change")
        self.assertEqual(saved["updated_at"], changed["updated_at"])

        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator('[data-close="employees"]').click()
        self.page.locator("#employeesButton").click()
        self.page.locator(f'[data-employee-id="{self.runtime.employee_id}"]').click()
        self.assertTrue(self.page.locator("#employeeProfileConflict").is_hidden())
        self.assertEqual(
            self.page.locator("#employeePositionInput").input_value(), "Other operator change"
        )
        self.page.locator("#employeePositionInput").fill("Reviewed draft")
        with self.page.expect_response("**/api/save_employee") as accepted:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(accepted.value.status, 200)
        self.assertEqual(
            accepted.value.request.post_data_json["expected_employee_updated_at"],
            changed["updated_at"],
        )
        self.assertEqual(self.writes.count("save_employee"), 2)

    def test_legacy_editor_uses_the_stored_profile_version_until_first_save(self):
        store = self.runtime.state_store
        bundle, signature = store.read_bundle_with_signature()
        profiles = [dict(row) for row in bundle["settings"]["employees"]]
        selected = next(item for item in profiles if item["id"] == self.runtime.employee_id)
        selected.pop("updated_at", None)
        selected.pop("payroll_terms", None)
        settings = {**bundle["settings"], "employees": profiles}
        store.write_bundle(**{**bundle, "settings": settings}, expected_signature=signature)

        self.open_profile()
        with self.page.expect_response("**/api/save_employee") as response:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(response.value.status, 200)
        version = response.value.request.post_data_json["expected_employee_updated_at"]
        self.assertTrue(version.startswith("legacy:"))
        item = self.page.evaluate("selectedEmployeeRecord()")
        self.assertNotIn("profile_revision", item)
        self.assertEqual(item["position"], "Synthetic profile draft")
        self.assertEqual(self.writes.count("save_employee"), 1)

    def test_deleted_employee_is_not_recreated_from_an_open_editor(self):
        employee = self.runtime.service.save_employee({"name": "Synthetic temporary"})["employee"]
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator(f'[data-employee-id="{employee["id"]}"]').click()
        self.page.locator("#employeePositionInput").fill("Old draft")
        self.runtime.service.delete_employee({"employee_id": employee["id"]})
        with self.page.expect_response("**/api/save_employee") as reply:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(reply.value.status, 404)
        self.assertTrue(self.page.locator("#employeeProfileConflict").is_visible())
        self.assertEqual(self.writes.count("save_employee"), 1)
        self.assertEqual(self.page.locator("#employeePositionInput").input_value(), "Old draft")
        remaining = self.runtime.service.list_employees()["employees"]
        self.assertNotIn(employee["id"], [e["id"] for e in remaining])

    def test_confirmed_profile_delete_does_not_restore_the_removed_employee_fields(self):
        employee = self.runtime.service.save_employee(
            {"name": "Synthetic removable UI employee", "salary_mode": "none"}
        )["employee"]
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.locator(f'[data-employee-id="{employee["id"]}"]').click()
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertNotEqual(self.page.locator("#employeeNameInput").input_value(), employee["name"])
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_profile_write_deadline_restores_controls_and_keeps_the_draft(self):
        self.context.add_init_script(
            "const schedule=window.setTimeout; window.setTimeout=(fn,ms,...a)=>schedule(fn,ms===90000?150:ms,...a);"
        )
        self.open_profile()
        held = []

        def release():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release)
        self.page.route("**/api/save_employee", lambda route: held.append(route))
        self.page.locator("#employeeSaveButton").click()
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertFalse(self.page.locator("#employeePositionInput").is_disabled())
        self.assertEqual(
            self.page.locator("#employeePositionInput").input_value(), "Synthetic profile draft"
        )
        release()

    def test_late_profile_reply_after_logout_does_not_restore_the_old_employee(self):
        self.open_profile()
        held = []

        def release():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release)
        self.page.route("**/api/save_employee", lambda route: held.append(route))
        self.page.locator("#employeeSaveButton").click()
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)
        route = held.pop()
        response = route.fetch()
        self.assertEqual(response.status, 200)
        self.page.evaluate("clearOperatorSession()")
        route.fulfill(response=response)
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.evaluate("state.activeEmployeeId"), "")
        self.assertEqual(self.page.evaluate("state.employees.length"), 0)
        self.assertFalse(
            self.page.locator("#employeesModal").evaluate("e=>e.classList.contains('is-open')")
        )
        self.assertFalse(self.page.locator("#employeePositionInput").is_disabled())

    def test_save_reply_for_another_employee_preserves_the_draft_and_prevents_replay(self):
        self.open_profile()
        original_id = self.runtime.employee_id

        def wrong_receipt(route):
            accepted = route.fetch()
            self.assertEqual(accepted.status, 200)
            envelope = accepted.json()
            envelope["data"]["employee"]["id"] = "wrong-id"
            route.fulfill(response=accepted, json=envelope)

        self.page.route("**/api/save_employee", wrong_receipt)
        for _ in range(2):
            self.page.locator("#employeeSaveButton").click()
            self.page.wait_for_function("!state.employeeEditOperation")
            self.assertEqual(self.page.evaluate("state.activeEmployeeId"), original_id)
            self.assertEqual(
                self.page.locator("#employeePositionInput").input_value(), "Synthetic profile draft"
            )
        self.assertEqual(self.writes.count("save_employee"), 1)

    def test_lost_profile_create_reply_cannot_create_another_employee(self):
        self.check_uncertain_profile_creation(None)

    def test_rate_limit_after_profile_creation_does_not_create_a_duplicate(self):
        self.check_uncertain_profile_creation(429)

    def check_uncertain_profile_creation(self, status):
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.locator("#employeesCreateButton").click()
        self.page.locator("#employeeNameInput").fill("Synthetic uncertain employee")
        self.page.locator("#employeePositionInput").fill("Synthetic draft")
        ids = []

        def lose_reply(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            ids.append(response.json()["data"]["employee"]["id"])
            if status is None:
                route.abort("failed")
            else:
                route.fulfill(status=status, json={"ok": False, "error": {"message": "Lost reply"}})

        self.page.route("**/api/save_employee", lose_reply)
        for _ in range(2):
            self.page.locator("#employeeSaveButton").click()
            self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.writes.count("save_employee"), 1)
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(
            self.page.locator("#employeeNameInput").input_value(), "Synthetic uncertain employee"
        )

    def test_known_profile_validation_error_retains_the_draft_for_a_safe_retry(self):
        self.open_profile()
        self.page.route(
            "**/api/save_employee",
            lambda route: route.fulfill(
                status=422,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"message": "Synthetic profile validation failure"}}
                ),
            ),
        )
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(
            self.page.locator("#employeePositionInput").input_value(), "Synthetic profile draft"
        )
        self.assertFalse(self.page.locator("#employeePositionInput").is_disabled())
        self.page.unroute("**/api/save_employee")
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.writes.count("save_employee"), 2)

    def test_pending_profile_save_freezes_fields_and_parent_navigation(self):
        self.open_profile()
        held = []

        def release():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release)
        self.page.route("**/api/save_employee", lambda route: held.append(route))
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("Boolean(state.employeeEditOperation)")
        self.assertTrue(self.page.locator("#employeePositionInput").is_disabled())
        self.assertTrue(self.page.locator("#employeeNameInput").is_disabled())
        self.assertFalse(self.page.evaluate("closeNamedModal('employees')"))
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)
        held.pop().continue_()
        self.page.wait_for_function("!state.employeeEditOperation")

    def test_profile_edit_keeps_the_unpaid_balance_after_a_partial_payment(self):
        employee_id = self.runtime.salary_reset_employee_id
        # The disposable browser fixture accrued 123.45 on this employee's shift.
        self.runtime.service.create_employee_salary_transaction(
            {
                "employee_id": employee_id,
                "transaction_kind": "salary_payout",
                "amount_minor": 1700,
                "cashbox_id": self.runtime.cashbox_id,
            }
        )
        self.open_profile()
        balance = self.page.locator(
            f'[data-employee-id="{employee_id}"] .employees-row__summary strong'
        )
        self.assertEqual(balance.inner_text(), "106.45")
        reads = []
        self.page.on(
            "request",
            lambda r: (
                reads.append(r.url.split("?")[0])
                if "/api/list_employees?" in r.url or "/api/get_payroll_report?" in r.url
                else None
            ),
        )
        with self.page.expect_response("**/api/save_employee") as reply:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(reply.value.status, 200)
        self.assertEqual(balance.inner_text(), "106.45")
        self.assertEqual(self.writes.count("save_employee"), 1)
        self.assertEqual(reads, [self.runtime.base_url + "/api/list_employees"])

    def test_missing_balance_does_not_turn_monthly_accruals_into_money_due(self):
        employee_id = self.runtime.salary_reset_employee_id

        def omit_balance(route):
            payload = route.fetch().json()
            for row in payload["data"]["employees"]:
                if row["id"] == employee_id:
                    row.pop("balance_total", None)
            route.fulfill(json=payload)

        self.page.route("**/api/list_employees?**", omit_balance)
        self.open_profile()
        desktop = self.page.locator(
            f'[data-employee-id="{employee_id}"] .employees-row__summary strong'
        ).inner_text()
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.load_board()
        self.page.locator('[data-mobile-view="more"]').click()
        self.page.locator('[data-mobile-open="employees"]').click()
        mobile = self.page.locator(
            f'[data-mobile-employee-id="{employee_id}"] .mobile-employee-row__balance'
        )
        self.assertEqual((desktop, mobile.inner_text()), ("—", "—"))

    def test_created_profile_is_not_duplicated_when_balance_refresh_is_retried(self):
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.locator("#employeesCreateButton").click()
        self.page.locator("#employeeNameInput").fill("Synthetic balance retry")
        self.page.route("**/api/list_employees?**", lambda route: route.fulfill(status=503))
        with self.page.expect_response("**/api/save_employee") as reply:
            self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        created_id = reply.value.json()["data"]["employee"]["id"]
        self.page.unroute("**/api/list_employees?**")
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.page.evaluate("state.activeEmployeeId"), created_id)
        self.assertEqual(self.writes.count("save_employee"), 1)
        balance = self.page.locator(
            f'[data-employee-id="{created_id}"] .employees-row__summary strong'
        )
        self.assertEqual(balance.inner_text(), "0")

    def test_confirmed_profile_save_with_failed_report_refresh_retries_only_reads(self):
        self.open_profile()
        self.page.route(
            "**/api/list_employees?**",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"message": "Synthetic report refresh failure"}}
                ),
            ),
        )
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(
            self.page.locator("#employeePositionInput").input_value(), "Synthetic profile draft"
        )
        self.page.unroute("**/api/list_employees?**")
        self.page.locator("#employeeSaveButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.writes.count("save_employee"), 1)
