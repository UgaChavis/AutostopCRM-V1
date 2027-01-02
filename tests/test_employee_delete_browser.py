import json
import time

from tests.browser_ui_support import UiBrowserTestCase


class EmployeeDeleteRecoveryBrowserTests(UiBrowserTestCase):
    def open_target(self):
        employee = self.runtime.service.save_employee(
            {"name": "Synthetic removable recovery employee", "salary_mode": "none"}
        )["employee"]
        self.load_board()
        self.page.locator("#employeesButton").click()
        self.page.locator("#employeesModal.is-open").wait_for()
        self.page.locator(f'[data-employee-id="{employee["id"]}"]').click()
        self.page.on("dialog", lambda dialog: dialog.accept())
        return employee["id"]

    def test_unknown_profile_save_prevents_conflicting_delete_until_its_result_is_known(self):
        self.context.add_init_script(
            "const schedule=window.setTimeout; window.setTimeout=(fn,ms,...a)=>schedule(fn,ms===90000?150:ms,...a);"
        )
        employee_id = self.open_target()
        self.page.locator("#employeePositionInput").fill("Synthetic pending profile write")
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
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.writes.count("delete_employee"), 0)
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        release()

    def test_native_delete_conflict_preserves_the_record_and_can_retry_after_readback(self):
        employee_id = self.open_target()
        self.runtime.service.save_employee(
            {
                "employee_id": employee_id,
                "name": "Synthetic removable recovery employee",
                "position": "Synthetic peer edit",
            }
        )
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertFalse(self.page.locator("#employeeNameInput").is_disabled())
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertFalse(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertEqual(self.writes.count("delete_employee"), 2)

    def test_native_linked_employee_delete_guard_stays_unchanged(self):
        employee_id = self.open_target()
        self.runtime.service.create_employee_shift_accrual(
            {
                "employee_id": employee_id,
                "amount": "17.35",
                "note": "Synthetic protected delete case",
            }
        )
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertFalse(self.page.locator("#employeeNameInput").is_disabled())
        # The board can finish a revision or snapshot read after the rejected write.
        self.page.evaluate("async () => { await refreshSnapshot(false); }")
        status = self.page.locator("#statusLine")
        self.assertIn("нельзя удалить", status.text_content())
        self.page.evaluate("async () => { await refreshSnapshotRevision(); }")
        self.assertIn("нельзя удалить", status.text_content())
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_workspace_warning_does_not_hide_connection_recovery_or_manual_refresh(self):
        self.open_target()
        self.page.evaluate(
            "async () => { stopSnapshotPolling(); await state.snapshotRevisionRequest?.promise; }"
        )
        status = self.page.locator("#statusLine")
        self.page.evaluate("setStatus('НЕТ СВЯЗИ', true, 'offline')")
        self.page.evaluate("async () => { await refreshSnapshot(false); }")
        self.assertEqual(status.get_attribute("data-connection"), "online")
        self.assertEqual(status.get_attribute("data-tone"), "normal")
        self.page.route(
            "**/api/get_board_revision?**",
            lambda route: route.fulfill(
                json={"ok": False, "error": {"message": "SYNTHETIC BOARD FAILURE"}}
            ),
        )
        self.page.evaluate("async () => { await refreshSnapshotRevision(); }")
        self.assertEqual(status.text_content(), "SYNTHETIC BOARD FAILURE")
        self.page.unroute("**/api/get_board_revision?**")
        self.page.evaluate("async () => { await refreshSnapshotRevision(); }")
        self.assertEqual(status.get_attribute("data-tone"), "normal")
        self.page.evaluate("setStatus('SYNTHETIC WARNING', true)")
        self.page.evaluate("async () => { await refreshSnapshot(true); }")
        self.assertIn("ДОСКА ОБНОВЛЕНА", status.text_content())
        self.page.evaluate("setStatus('SYNTHETIC WARNING', true); popModal('employees')")
        self.page.locator("#employeesModal.is-open").wait_for(state="detached")
        self.page.evaluate("async () => { await refreshSnapshot(false); }")
        self.assertEqual(status.get_attribute("data-tone"), "normal")
        self.assertEqual(status.text_content(), "СВЯЗЬ ЕСТЬ")

    def test_uncommitted_delete_can_retry_with_its_existing_native_version_guard(self):
        employee_id = self.open_target()
        bodies = []

        def lose_before_commit(route):
            bodies.append(route.request.post_data_json)
            route.abort("failed")

        self.page.route("**/api/delete_employee", lose_before_commit)
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertTrue(bodies[0]["expected_updated_at"])
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.page.unroute("**/api/delete_employee")
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertFalse(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        late = self.context.request.post(
            self.runtime.base_url + "/api/delete_employee",
            headers={"X-Operator-Session": self.session_token},
            data=bodies[0],
        )
        self.assertEqual(late.status, 404)

    def test_delete_keeps_the_balance_of_other_employees_after_a_partial_payment(self):
        employee_id = self.runtime.salary_reset_employee_id
        self.runtime.service.create_employee_salary_transaction(
            {
                "employee_id": employee_id,
                "transaction_kind": "salary_payout",
                "amount_minor": 1700,
                "cashbox_id": self.runtime.cashbox_id,
            }
        )
        self.open_target()
        balance = self.page.locator(
            f'[data-employee-id="{employee_id}"] .employees-row__summary strong'
        )
        self.assertEqual(balance.inner_text(), "106.45")
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(balance.inner_text(), "106.45")
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_confirmed_delete_with_failed_report_refresh_keeps_the_removed_record_out(self):
        employee_id = self.open_target()
        self.page.route(
            "**/api/list_employees?**",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps(
                    {"ok": False, "error": {"message": "Synthetic report failure after delete"}}
                ),
            ),
        )
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertFalse(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertNotEqual(
            self.page.locator("#employeeNameInput").input_value(),
            "Synthetic removable recovery employee",
        )
        self.assertEqual(self.writes.count("delete_employee"), 1)
        balance = self.page.locator(
            f'[data-employee-id="{self.runtime.salary_reset_employee_id}"] .employees-row__summary strong'
        )
        self.assertEqual(balance.inner_text(), "—")
        self.assertEqual(self.page.evaluate("state.employeesLoadedMonth"), "")

    def test_logout_ignores_a_late_confirmed_delete_reply(self):
        self.open_target()
        held = []

        def release():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release)
        self.page.route("**/api/delete_employee", lambda route: held.append(route))
        self.page.locator("#employeeDeleteButton").click()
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
        self.assertEqual(self.page.evaluate("state.employees.length"), 0)
        self.assertEqual(self.page.evaluate("state.activeEmployeeId"), "")
        self.assertFalse(self.page.locator("#employeeNameInput").is_disabled())

    def test_delete_deadline_releases_fields_without_a_blind_repeat(self):
        self.context.add_init_script(
            "const schedule=window.setTimeout; window.setTimeout=(fn,ms,...a)=>schedule(fn,ms===90000?150:ms,...a);"
        )
        self.open_target()
        held = []

        def release():
            while held:
                held.pop().abort("failed")

        self.addCleanup(release)
        self.page.route("**/api/delete_employee", lambda route: held.append(route))
        self.page.locator("#employeeDeleteButton").click()
        deadline = time.monotonic() + 5
        while not held and time.monotonic() < deadline:
            self.page.wait_for_timeout(20)
        self.assertEqual(len(held), 1)
        self.page.wait_for_function("!state.employeeEditOperation", timeout=3000)
        self.assertFalse(self.page.locator("#employeeNameInput").is_disabled())
        self.assertEqual(self.writes.count("delete_employee"), 1)
        release()

    def test_lost_confirmed_delete_reply_reconciles_the_known_employee_id(self):
        self.check_uncertain_employee_deletion(None)

    def test_timeout_after_delete_reads_the_roster_before_showing_the_employee(self):
        self.check_uncertain_employee_deletion(408)

    def check_uncertain_employee_deletion(self, status):
        employee_id = self.open_target()

        def lose_reply(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            if status is None:
                route.abort("failed")
            else:
                route.fulfill(status=status, json={"ok": False, "error": {"message": "Lost reply"}})

        self.page.route("**/api/delete_employee", lose_reply)
        reads = []
        self.page.on(
            "request",
            lambda r: (
                reads.append(r.url.split("?")[0])
                if "/api/list_employees?" in r.url or "/api/get_payroll_report?" in r.url
                else None
            ),
        )
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertFalse(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertEqual(self.writes.count("delete_employee"), 1)
        self.assertEqual(reads, [self.runtime.base_url + "/api/list_employees"])

    def test_delete_receipt_for_another_employee_cannot_confirm_the_action(self):
        employee_id = self.open_target()
        self.page.route(
            "**/api/delete_employee",
            lambda route: route.fulfill(
                json={
                    "ok": True,
                    "data": {"deleted": True, "employee_id": "other", "employees": []},
                }
            ),
        )
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.page.evaluate("state.activeEmployeeId"), employee_id)
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_incomplete_delete_reply_recovers_only_by_reading_the_full_list(self):
        other = self.runtime.service.save_employee(
            {"name": "Synthetic remaining employee", "salary_mode": "none"}
        )["employee"]
        employee_id = self.open_target()

        def truncate(route):
            response = route.fetch()
            self.assertEqual(response.status, 200)
            receipt = response.json()
            del receipt["data"]["employees"]
            route.fulfill(json=receipt)

        self.page.route("**/api/delete_employee", truncate)
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        ids = self.page.evaluate("state.employees.map(e => e.id)")
        self.assertIn(other["id"], ids)
        self.assertNotIn(employee_id, ids)
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_another_month_cannot_confirm_a_lost_delete_reply(self):
        employee_id = self.open_target()
        self.page.route("**/api/delete_employee", lambda route: route.abort("failed"))

        def wrong_month(route):
            payload = route.fetch().json()
            payload["data"].update(employees=[], month="1998-02", summary=[], detail_rows=[])
            route.fulfill(json=payload)

        self.page.route("**/api/list_employees?**", wrong_month)
        self.page.locator("#employeeDeleteButton").click()
        self.page.wait_for_function("!state.employeeEditOperation")
        self.assertEqual(self.page.evaluate("state.activeEmployeeId"), employee_id)
        self.assertTrue(self.page.evaluate("id=>state.employees.some(e=>e.id===id)", employee_id))
        self.assertEqual(self.writes.count("delete_employee"), 1)

    def test_references_only_read_cannot_confirm_a_lost_delete_reply(self):
        self.open_target()
        held = []
        self.page.route("**/api/get_operator_profile*", lambda route: held.append(route))
        self.page.route("**/api/delete_employee", lambda route: route.abort("failed"))

        def abbreviated(route):
            payload = route.fetch().json()
            payload["data"].update(employees=[], meta={"references_only": True})
            route.fulfill(json=payload)

        self.page.route("**/api/list_employees?**", abbreviated)
        try:
            with self.page.expect_request("**/api/get_operator_profile*"):
                self.page.locator("#employeeDeleteButton").click()
            self.page.wait_for_function(
                "!operatorCanViewEmployees() && !state.activeEmployeeId && !state.employees.length"
            )
            self.assertTrue(self.page.locator("#employeesModal").is_hidden())
            self.assertEqual(self.writes.count("delete_employee"), 1)
        finally:
            for request in held:
                request.continue_()
