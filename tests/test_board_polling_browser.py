from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tests.browser_ui_support import UiBrowserTestCase


class BoardPollingBrowserTests(UiBrowserTestCase):
    def load_board_before_first_poll(self) -> None:
        # Stopping a timer cannot cancel a watch that already started during navigation.
        # Its timeout would change the interval or absorb a later request under test.
        now = datetime.now(UTC)
        self.page.clock.install(time=now)
        self.page.clock.pause_at(now + timedelta(minutes=1))
        self.load_board()
        self.assertTrue(self.page.evaluate("!state.snapshotRevisionRequest"))

    def test_payment_and_salary_selectors_share_only_current_read(self):
        self.load_board()
        self.page.evaluate("openEmployeesModal()")
        self.page.wait_for_function("Boolean(els.employeeSalaryPayoutButton)")
        path = "**/api/list_cashboxes?limit=200"
        held = []
        self.page.expose_function("cashboxReadCount", lambda: len(held))
        self.page.route(path, lambda route: held.append(route))
        with self.page.expect_request(path):
            self.page.evaluate("""() => {
                invalidateCashboxesCache();
                void ensureRepairOrderPaymentCashboxes();
                handleEmployeeSalaryActionButtonsClick({target: els.employeeSalaryPayoutButton});
                if (state.employeeSalaryActionKind !== "salary_payout") throw Error("Salary form did not start");
            }""")
        self.page.wait_for_function("async () => (await cashboxReadCount()) >= 1")
        self.assertEqual(len(held), 1)
        with self.page.expect_request(path):
            self.page.evaluate(
                "invalidateCashboxesCache(); void ensureRepairOrderPaymentCashboxes()"
            )
        self.page.wait_for_function("async () => (await cashboxReadCount()) >= 2")
        self.assertEqual(len(held), 2)
        held[1].continue_()
        self.page.wait_for_function("state.cashboxesLoaded")
        before = self.page.evaluate("state.cashboxes")
        held[0].fulfill(status=200, json={"ok": True, "data": {"cashboxes": []}})
        self.page.wait_for_load_state("networkidle")
        self.assertTrue(before)
        self.assertEqual(self.page.evaluate("state.cashboxes"), before)

    # The browser clock is advanced in 8 s steps. Do not also add real server
    # waiting time, which would expire the intentionally held 10 s cash read.
    @patch("minimal_kanban.services.board_watch._BOARD_WAIT_SECONDS", 0)
    def test_board_poll_continues_while_cash_read_and_receipt_are_held(self) -> None:
        self.load_board_before_first_poll()
        self.page.wait_for_function(
            "!state.cashboxNotificationRefreshPromise && !state.cashboxNotificationSeenPromise"
        )
        self.page.evaluate(
            """() => {
                Object.defineProperty(document, 'hidden', {configurable:true, get: () => false});
            }"""
        )
        cash_reads, receipts = [], []
        self.page.route(
            re.compile(r"/api/list_cashboxes\?limit=1$"), lambda route: cash_reads.append(route)
        )
        self.page.route(
            "**/api/mark_cashbox_notifications_seen", lambda route: receipts.append(route)
        )
        self.page.evaluate("startSnapshotPolling()")

        def advance_board_poll():
            with self.page.expect_request(
                lambda request: "/api/get_board_revision?" in request.url
            ):
                self.page.clock.run_for(8000)
            self.page.wait_for_function(
                "state.pollHandle !== null && !state.snapshotRevisionRequest"
            )

        advance_board_poll()
        self.page.wait_for_function("Boolean(state.cashboxNotificationRefreshPromise)")
        advance_board_poll()
        self.assertEqual(len(cash_reads), 1)
        with self.page.expect_request("**/api/mark_cashbox_notifications_seen"):
            cash_reads[0].fulfill(
                json={
                    "ok": True,
                    "data": {"notification": {"initialized": False, "through_transaction_id": ""}},
                }
            )
        advance_board_poll()
        self.assertEqual(len(receipts), 1)
        self.assertIs(receipts[0].request.post_data_json["initialize_only"], True)
        self.assertEqual(len(cash_reads), 1)
        advance_board_poll()
        self.page.wait_for_function("!state.cashboxNotificationSeenPromise")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(len(cash_reads), 2, "polling must resume after the receipt times out")
        receipts.pop().abort("failed")
        cash_reads[1].fulfill(json={"ok": True, "data": {"notification": {"initialized": True}}})
        self.page.wait_for_function(
            "!state.cashboxNotificationSeenPromise && state.cashboxNotification?.initialized === true"
        )

    def hold_startup_profile(self):
        path = "**/api/get_operator_profile*"
        held = []
        self.page.route(path, lambda route: held.append(route))
        with self.page.expect_request(path):
            self.page.goto(self.runtime.browser_url, wait_until="domcontentloaded")
        self.page.wait_for_function("state.snapshot && window.__AUTOSTOP_UI_BOUND__")
        self.page.evaluate("stopSnapshotPolling()")
        self.assertEqual(len(held), 1)
        return held[0]

    def test_first_clients_click_waits_for_the_restored_operator(self) -> None:
        profile = self.hold_startup_profile()
        clients = self.page.locator("#clientsButton")
        self.assertTrue(clients.is_hidden())
        self.assertTrue(self.page.locator(".shell").evaluate("shell => shell.inert"))
        self.assertTrue(self.page.locator("#identityModal").is_hidden())
        self.page.evaluate("void refreshOperatorProfileIfDue({force: true})")
        self.assertTrue(self.page.evaluate("state.operatorProfileRequest.boardOnly"))
        profile.continue_()
        clients.click()
        self.page.locator("#clientsModal.is-open").wait_for()
        self.assertTrue(self.page.locator("#cashboxesModal").is_hidden())
        self.assertTrue(self.page.locator("#identityModal").is_hidden())

    def test_profile_network_failure_keeps_session_and_recovers_the_board(self) -> None:
        profile = self.hold_startup_profile()
        profile.abort("failed")
        self.page.locator("#identityModal.is-open").wait_for()
        self.assertEqual(self.page.locator("#identityMeta").get_attribute("data-tone"), "error")
        self.assertTrue(self.page.evaluate("Boolean(state.operatorSessionToken)"))
        self.assertTrue(self.page.locator("#clientsButton").is_hidden())
        self.page.unroute("**/api/get_operator_profile*")
        self.page.evaluate("refreshOperatorProfileIfDue({force: true})")
        self.assertTrue(self.page.locator("#identityModal").is_hidden())
        self.assertTrue(self.page.locator("#clientsButton").is_visible())
        self.assertFalse(self.page.locator(".shell").evaluate("shell => shell.inert"))

    def test_board_profile_poll_cannot_replace_the_full_profile_on_open(self):
        with self.page.expect_request("**/api/get_operator_profile*") as resumed:
            self.load_board()
        self.assertTrue(resumed.value.url.endswith("/api/get_operator_profile?view=board"))
        self.page.wait_for_function("!state.operatorProfileRequest")
        self.assertTrue(
            self.page.evaluate(
                "!('stats' in state.operatorProfile) && !('recent_actions' in state.operatorProfile)"
            )
        )
        fields = self.page.evaluate(
            "async () => Object.keys(await refreshOperatorProfileIfDue({force: true}))"
        )
        self.assertIn("board_preferences", fields)
        self.assertNotIn("stats", fields)
        self.assertNotIn("recent_actions", fields)

        held = []
        path = "**/api/get_operator_profile?view=board"
        self.page.route(path, lambda route: held.append(route))
        with self.page.expect_request(path):
            self.page.evaluate("void refreshOperatorProfileIfDue({force: true})")
        with self.page.expect_request("**/api/get_operator_profile"):
            self.page.locator("#operatorButton").click()
        self.page.wait_for_function(
            "!state.operatorProfileRequest && !!state.operatorProfile?.stats"
        )
        held.pop().abort("failed")
        self.assertTrue(self.page.locator("#operatorProfileModal").is_visible())
        self.assertIn("ОТКРЫТО КАРТОЧЕК", self.page.locator("#operatorStatsGrid").inner_text())
        with self.page.expect_request("**/api/get_operator_profile"):
            self.page.evaluate("refreshOperatorProfileIfDue({force: true})")

    def test_profile_shell_opens_during_background_load_and_late_read_cannot_reopen_it(
        self,
    ) -> None:
        self.load_board()
        profile_path = "**/api/get_operator_profile"
        held = []
        self.page.route(profile_path, lambda route: held.append(route))
        modal = self.page.locator("#operatorProfileModal")
        with self.page.expect_request(profile_path):
            self.page.evaluate("void loadOperatorProfile()")
        self.page.locator("#operatorButton").click()
        self.assertTrue(modal.is_visible())
        self.assertEqual(modal.get_attribute("aria-busy"), "true")
        self.assertIn("ЗАГРУЗКА ПРОФИЛЯ", self.page.locator("#operatorProfileMeta").inner_text())
        self.assertEqual(len(held), 1)

        self.page.locator('#operatorProfileModal [data-close="operator-profile"]').click()
        held.pop().continue_()
        self.page.wait_for_function("!state.operatorProfileRequest")
        self.assertFalse(modal.is_visible())

        with self.page.expect_request(profile_path):
            self.page.locator("#operatorButton").click()
        self.assertTrue(modal.is_visible())
        self.page.locator("#operatorLogoutButton").click()
        self.page.wait_for_function("!state.operatorSessionToken && !state.operatorProfileRequest")
        held.pop().abort("failed")
        self.assertFalse(modal.is_visible())

    def test_confirmed_cashbox_denial_clears_protected_view_before_profile_response(self) -> None:
        self.load_board()
        profile_path = "**/api/get_operator_profile"
        held = []
        self.page.route(profile_path, lambda route: held.append(route))
        self.page.route(
            "**/api/get_cashbox?**",
            lambda route: route.fulfill(
                status=403,
                json={
                    "ok": False,
                    "error": {
                        "code": "forbidden",
                        "message": "Synthetic cashbox denial",
                        "details": {
                            "auth_type": "operator_session",
                            "permission": "employees_cashboxes_access",
                        },
                    },
                },
            ),
        )
        with self.page.expect_request(profile_path):
            self.page.locator("#cashboxesButton").click()
        self.page.wait_for_function(
            """state.operatorProfileRequest
                && !operatorCanAccessEmployeesCashboxes()
                && !state.activeCashbox && !state.cashboxes.length"""
        )
        self.assertTrue(self.page.locator("#cashboxesButton").is_hidden())
        self.assertTrue(self.page.locator("#cashboxesModal").is_hidden())
        self.assertEqual(len(held), 1)
        held.pop().continue_()
        self.page.wait_for_function("!state.operatorProfileRequest")

    def test_first_payment_click_accepts_references_after_cashbox_permission_revocation(self):
        card_id = self.create_card("Synthetic payment references")
        self.runtime.service.get_repair_order({"card_id": card_id, "create_if_missing": True})
        self.load_board()
        self.page.click("#repairOrdersButton")
        self.page.locator(f'#repairOrdersList [data-open-repair-order-card="{card_id}"]').click()
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        self.page.wait_for_function(
            "!state.cashboxNotificationRefreshPromise && !state.operatorProfileRequest"
        )
        self.assertFalse(self.page.evaluate("state.cashboxesLoaded"))
        permissions = self.page.evaluate("state.operatorProfile.user.permissions")
        self.assertIn("employees_cashboxes_access", permissions)

        def set_permissions(values):
            response = self.context.request.post(
                self.runtime.base_url + "/api/save_operator_user",
                headers={"X-Operator-Session": self.session_token},
                data={"username": "admin", "permissions": values},
            )
            self.assertTrue(response.ok)

        self.addCleanup(set_permissions, permissions)
        set_permissions([item for item in permissions if item != "employees_cashboxes_access"])
        self.assertTrue(self.page.evaluate("state.employeesCashboxesAccess"))
        with self.page.expect_response("**/api/list_cashboxes?limit=200") as listed:
            self.page.click("#repairOrderPaymentsButton")
        data = listed.value.json()["data"]
        self.assertTrue(data["meta"]["references_only"])
        self.page.locator("#repairOrderPaymentsModal.is-open").wait_for()
        self.assertEqual(
            self.page.locator("#repairOrderPaymentCashbox").input_value(), self.runtime.cashbox_id
        )
        self.assertEqual(self.page.evaluate("state.cashboxes"), data["cashboxes"])
        self.assertTrue(self.page.evaluate("state.cashboxesReferencesOnly"))
        self.assertTrue(all("statistics" not in item for item in data["cashboxes"]))
        self.assertTrue(self.page.locator("#cashboxesButton").is_hidden())

    def test_hidden_board_pauses_reads_and_catches_up_on_return(self):
        self.load_board_before_first_poll()
        self.page.evaluate("""() => {
            window.setHidden = hidden => {
                Object.defineProperty(document, 'hidden', {configurable: true, value: hidden});
                document.dispatchEvent(new Event('visibilitychange'));
            };
            setHidden(true);
        }""")
        card_id = self.create_card("Пока доска скрыта")
        self.page.clock.fast_forward(120001)
        self.assertTrue(
            self.page.evaluate("state.pollHandle === null && !state.snapshotRevisionRequest")
        )
        self.assertFalse(self.page.evaluate("id => !!snapshotCardById(id)", card_id))
        with self.page.expect_request("**/api/get_board_revision?**") as request:
            self.page.evaluate("setHidden(false)")
        self.assertNotIn("wait_revision=", request.value.url)
        self.page.wait_for_function("id => !!snapshotCardById(id)", arg=card_id)
        self.assertTrue(
            self.page.evaluate("state.pollHandle !== null || !!state.snapshotRevisionRequest")
        )

    def test_open_card_switches_pending_board_timer_to_modal_interval(self):
        self.load_board_before_first_poll()
        self.page.evaluate("""() => {
            window.polls = [];
            refreshSnapshotRevision = async ({watch = false} = {}) => polls.push(watch);
            startSnapshotPolling();
            pushModal('card', els.cardModal);
        }""")
        self.page.clock.run_for(1000)
        self.assertEqual(self.page.evaluate("polls"), [])
        self.page.clock.run_for(15000)
        self.assertEqual(self.page.evaluate("polls"), [False])
        self.page.evaluate("popModal('card')")
        self.page.clock.run_for(499)
        self.assertEqual(self.page.evaluate("polls"), [False])
        self.page.clock.run_for(1)
        self.assertEqual(self.page.evaluate("polls"), [False, True])

    def test_late_watch_defers_changed_snapshot_until_card_closes(self):
        self.load_board_before_first_poll()
        reply = {"ok": True, "data": {"revision": "changed", "meta": {"watch_supported": True}}}
        self.page.route("**/api/get_board_revision?**", lambda route: route.fulfill(json=reply))
        self.page.evaluate("""async () => {
            window.originalRevision = state.lastSnapshotRevision;
            window.snapshots = 0;
            refreshSnapshot = async () => snapshots++;
            const pending = refreshSnapshotRevision({watch: true});
            pushModal('card', els.cardModal);
            await pending;
        }""")
        self.assertTrue(self.page.evaluate("state.lastSnapshotRevision === originalRevision"))
        self.assertEqual(self.page.evaluate("snapshots"), 0)
        self.page.evaluate("popModal('card'); refreshSnapshotRevision({watch: true})")
        self.assertEqual(self.page.evaluate("snapshots"), 1)

    def test_closing_profile_advances_only_the_board_timer(self):
        self.load_board_before_first_poll()
        self.page.evaluate(
            """() => {
                Object.defineProperty(document, 'hidden', {configurable:true, get: () => false});
                pushModal('operator-profile', els.operatorProfileModal);
                startSnapshotPolling();
                window.receiptTimer = state.cashboxNotificationPollHandle;
                window.profileTimer = state.pollHandle;
                popModal('operator-profile');
            }"""
        )
        self.assertTrue(self.page.evaluate("window.profileTimer !== state.pollHandle"))
        self.assertTrue(
            self.page.evaluate("window.receiptTimer === state.cashboxNotificationPollHandle")
        )
        self.page.route(
            "**/api/get_board_revision?**",
            lambda route: route.fulfill(json={"ok": True, "data": {"revision": "test"}}),
        )
        with self.page.expect_request("**/api/get_board_revision?**") as request:
            self.page.clock.run_for(1000)
        self.assertIn("wait_revision=", request.value.url)

    def test_resume_coalesces_revision_and_late_failure_cannot_affect_new_session(self) -> None:
        self.load_board_before_first_poll()
        self.page.evaluate(
            """() => {
                window.testHidden = false;
                Object.defineProperty(document, 'hidden', {configurable:true, get: () => window.testHidden});
            }"""
        )
        revisions = []
        self.page.route("**/api/get_board_revision?**", lambda route: revisions.append(route))
        with self.page.expect_request("**/api/get_board_revision?**"):
            self.page.evaluate("void (window.oldRevision = refreshSnapshotRevision())")
        self.page.evaluate(
            """() => {
                window.testHidden = true;
                document.dispatchEvent(new Event('visibilitychange'));
                window.testHidden = false;
                document.dispatchEvent(new Event('visibilitychange'));
            }"""
        )
        self.page.wait_for_function("!state.operatorProfileRequest")
        self.assertEqual(len(revisions), 1)

        response = self.context.request.post(
            self.runtime.base_url + "/api/login_operator",
            data={"username": "admin", "password": "admin"},
        )
        self.assertTrue(response.ok)
        self.page.evaluate(
            """profile => {
                clearOperatorSession();
                renderOperatorProfile(profile);
                startSnapshotPolling();
                setStatus('НОВЫЙ СЕАНС', false);
                window.newBoardTimer = state.pollHandle;
            }""",
            response.json()["data"],
        )
        revisions[0].abort("failed")
        self.page.evaluate("window.oldRevision")
        self.assertEqual(len(revisions), 1)
        self.assertTrue(self.page.evaluate("state.pollHandle === window.newBoardTimer"))
        self.assertEqual(self.page.evaluate("els.statusLine.textContent"), "НОВЫЙ СЕАНС")
