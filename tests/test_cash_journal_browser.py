"""Synthetic journal rendering, transfer pairing and period filtering."""

from tests.browser_ui_support import UiBrowserTestCase


class CashJournalBrowserTests(UiBrowserTestCase):
    def test_transfers_require_consistent_links_and_unambiguous_legacy_peers(self):
        self.load_board()
        self.page.locator("#cashboxesButton").click()
        self.page.locator("#cashboxesModal.is-open").wait_for()
        self.page.locator("#cashboxJournalButton").click()
        self.page.wait_for_function("state.cashboxJournalData?.meta?.schema_version")
        visible = self.page.locator("#cashboxJournalText .cashbox-journal-operation-row")
        item = {
            "business_date": "2026-12-31",
            "source_label": "перемещение",
            "time_short": "19:00",
            "amount_minor": 100,
        }
        out = dict(item, id="out", direction="expense", cashbox_name="A", note="Перемещение в B")
        inc = dict(item, id="in", direction="income", cashbox_name="B", note="Перемещение из A")
        linked = dict(out, transfer_group_id="g", related_transaction_id="in")
        peer = dict(inc, transfer_group_id="g", related_transaction_id="out")
        for entries, count in [
            ([linked, peer], 1),
            ([linked, dict(peer, amount_minor=200)], 2),
            ([linked, dict(peer, related_transaction_id="another")], 2),
            ([dict(linked, related_transaction_id="missing"), inc], 2),
            ([out, dict(out, id="second"), inc], 3),
            ([out, dict(inc, id="second"), inc], 3),
            ([out, inc], 1),
        ]:
            for rows in (entries, entries[::-1]):
                with self.subTest(entries=rows):
                    self.page.evaluate(
                        """entries => {
                          state.cashboxJournalData.entries = entries;
                          state.cashboxJournalData.days = [{key: entries[0].business_date}];
                          document.querySelector('#cashboxJournalLedgerButton').click();
                        }""",
                        rows,
                    )
                    self.assertEqual(visible.count(), count)

    def test_transfer_pairs_and_period_filter(self):
        def entry(identifier, direction, date, cashbox, name, **extra):
            return {
                "id": identifier,
                "direction": direction,
                "business_date": date,
                "date": date,
                "time_short": "12:30",
                "cashbox_id": cashbox,
                "cashbox_name": name,
                "amount_minor": 10000,
                "note": "synthetic",
                "actor_name": "synthetic",
                **extra,
            }

        entries = [
            entry(
                "linked-out",
                "expense",
                "2026-10-02",
                "a",
                "Alpha",
                source_label="перемещение",
                related_transaction_id="linked-in",
            ),
            entry(
                "linked-in",
                "income",
                "2026-10-02",
                "b",
                "Beta",
                source_label="перемещение",
                related_transaction_id="linked-out",
            ),
            entry(
                "legacy-out",
                "expense",
                "2026-10-03",
                "a",
                "Alpha",
                source_label="перемещение",
                note="перемещение в Beta",
            ),
            entry(
                "legacy-in",
                "income",
                "2026-10-03",
                "b",
                "Beta",
                source_label="перемещение",
                note="перемещение из Alpha",
            ),
            entry("unpaired", "expense", "2026-10-04", "a", "Alpha", source_label="перемещение"),
            entry(
                "regular",
                "income",
                "2026-10-04",
                "b",
                "Beta",
                source_label="ручное",
                note="ordinary synthetic income",
            ),
            entry("older", "income", "2026-09-20", "a", "Alpha", note="older synthetic income"),
        ]
        days = [
            {"key": date, "date": date, "label": date}
            for date in ("2026-10-04", "2026-10-03", "2026-10-02", "2026-09-20")
        ]
        journal = {
            "entries": entries,
            "days": days,
            "weeks": [],
            "months": [],
            "totals": {"count": len(entries)},
            "meta": {"months": 3, "total": len(entries), "returned": len(entries)},
            "markdown": "# Synthetic cash journal\n\nOpening balance: 0",
        }
        self.page.route(
            "**/api/get_cash_journal?**",
            lambda route: route.fulfill(status=200, json={"ok": True, "data": journal}),
        )
        self.load_board()
        self.page.locator("#cashboxesButton").click()
        self.page.locator("#cashboxesModal.is-open").wait_for()
        self.page.wait_for_function("state.cashboxesLoaded && !state.cashboxesLoadController")
        redundant_lists = []

        def fail_cashbox_list(route):
            redundant_lists.append(route.request.url)
            route.fulfill(status=503, json={"ok": False, "error": {"message": "Unavailable"}})

        self.page.route("**/api/list_cashboxes?limit=200", fail_cashbox_list)
        self.page.locator("#cashboxJournalButton").click()
        self.page.locator(
            "#cashboxJournalModal.is-open .cashbox-journal-operation-row"
        ).first.wait_for()

        rows = self.page.locator("#cashboxJournalModal .cashbox-journal-operation-row")
        transfers = self.page.locator(
            "#cashboxJournalModal .cashbox-journal-operation-row--transfer"
        )
        self.assertEqual(rows.count(), 5)
        self.assertEqual(transfers.count(), 2)
        self.assertIn("Alpha → Beta", transfers.nth(0).inner_text())
        self.assertIn("Alpha → Beta", transfers.nth(1).inner_text())
        self.assertIn(
            "ordinary synthetic income", self.page.locator("#cashboxJournalText").inner_text()
        )

        def apply_filters(filters):
            self.page.evaluate("filters => { state.cashboxJournalFilters = filters; }", filters)
            self.page.locator("#cashboxJournalLedgerButton").click()

        apply_filters({"period": "7"})
        self.assertEqual(rows.count(), 4)
        self.assertNotIn(
            "older synthetic income", self.page.locator("#cashboxJournalText").inner_text()
        )
        apply_filters({"type": "transfer"})
        self.assertEqual(rows.count(), 2)
        self.assertEqual(transfers.count(), 2)
        apply_filters({"cashbox": "b"})
        self.assertEqual(rows.count(), 3)
        apply_filters({"query": "ordinary synthetic income"})
        self.assertEqual(rows.count(), 1)
        self.assertIn("ordinary synthetic income", rows.first.inner_text())
        apply_filters({})

        self.page.locator("#cashboxJournalStatsButton").click()
        self.page.locator(
            '[data-cash-journal-period-kind="day"][data-cash-journal-period-key="2026-10-03"]'
        ).click()
        self.page.locator(
            "#cashboxJournalModal .cashbox-journal-operation-row--transfer"
        ).wait_for()
        self.assertEqual(rows.count(), 1)
        self.assertEqual(transfers.count(), 1)
        self.assertIn("Alpha → Beta", transfers.first.inner_text())
        self.assertNotIn(
            "ordinary synthetic income", self.page.locator("#cashboxJournalText").inner_text()
        )
        self.page.locator('[data-close="cashbox-journal"]').click()
        session = self.context.new_cdp_session(self.page)
        session.send("Emulation.setTimezoneOverride", {"timezoneId": "Asia/Krasnoyarsk"})
        self.page.clock.set_fixed_time("2026-12-31T17:05:00Z")
        with self.page.expect_download() as download:
            self.page.locator("#cashboxJournalDownloadButton").click()
        self.assertEqual(download.value.suggested_filename, "cash-journal-2027-01-01.md")
        self.assertEqual(
            download.value.path().read_text(encoding="utf-8"), journal["markdown"] + "\n"
        )
        self.assertEqual(redundant_lists, [])


class CashJournalLivePagesBrowserTests(UiBrowserTestCase):
    def test_pages_keep_nodes_totals_filters_and_restart_on_write(self):
        from datetime import datetime, timedelta

        from minimal_kanban.models import CashTransaction, business_timezone

        service = self.runtime.service
        box = service.create_cashbox({"name": "Synthetic pages"})["cashbox"]["id"]
        store = self.runtime.state_store
        snapshot = store.read_bundle()
        today = datetime.now(business_timezone()).replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = today - timedelta(days=2)
        snapshot["cash_transactions"] = [
            CashTransaction(
                id=f"demo-{i:04d}",
                cashbox_id=box,
                direction="income",
                amount_minor=100,
                created_at=(today if i else yesterday).isoformat(),
                actor_name="Test",
                source="ui",
                note=f"Demo journal {i:04d}",
            )
            for i in range(91)
        ]
        store.write_bundle(**snapshot)
        self.load_board()
        self.page.locator("#cashboxesButton").click()
        self.page.wait_for_function("state.cashboxesLoaded && !state.cashboxesLoadController")
        self.page.locator("#cashboxJournalButton").click()
        rows = self.page.locator("#cashboxJournalText .cashbox-journal-operation-row")
        more = self.page.locator("[data-cash-journal-load-more]")
        more.wait_for(timeout=8000)
        self.assertEqual(rows.count(), 60)
        self.assertEqual(self.page.evaluate("state.cashboxJournalData.totals.count"), 91)
        self.assertIn(
            "90 оп.", self.page.locator("[data-cash-journal-compact-day]").first.text_content()
        )
        reads = []
        self.page.on(
            "request", lambda r: reads.append(r.method) if "get_cash_journal" in r.url else None
        )
        self.page.locator("#cashboxJournalStatsButton").click()
        self.page.locator(
            f'[data-cash-journal-period-kind="month"][data-cash-journal-period-key="{today.strftime("%Y-%m")}"]'
        ).click()
        more.wait_for(timeout=8000)
        self.assertFalse(reads)
        rows.first.evaluate("row => { window.firstJournalRow = row; }")
        more.click()
        rows.nth(89).wait_for(timeout=8000)
        self.assertTrue(rows.first.evaluate("row => row === window.firstJournalRow"))
        self.assertEqual(
            self.page.locator(".cashbox-journal-day").count(),
            2 if today.month == yesterday.month else 1,
        )
        self.page.locator('[data-close="cashbox-journal"]').click()
        self.page.locator("#cashboxJournalButton").click()
        more.wait_for(timeout=8000)
        self.page.locator("#cashboxJournalStatsButton").click()
        self.page.locator(
            f'[data-cash-journal-period-kind="day"][data-cash-journal-period-key="{yesterday.date()}"]'
        ).click()
        rows.first.wait_for(timeout=8000)
        self.assertEqual(rows.count(), 1)
        self.assertIn("Demo journal 0000", rows.first.text_content())
        self.page.locator("#cashboxJournalStatsButton").click()
        self.page.locator(
            f'[data-cash-journal-period-kind="day"][data-cash-journal-period-key="{today.date()}"]'
        ).click()
        more.wait_for(timeout=8000)
        service.create_cash_transaction(
            {"cashbox_id": box, "amount_minor": 200, "note": "New income"}
        )
        more.click()
        self.page.wait_for_function("state.cashboxJournalData.meta.page_reset", timeout=8000)
        # The explicit "more" request asks for up to 250 rows, even after a reset.
        self.assertEqual(rows.count(), 91)
        self.assertEqual(self.page.evaluate("state.cashboxJournalData.totals.count"), 92)
        self.assertIn("New income", rows.first.text_content())
        self.assertIn("Журнал изменился", self.page.locator("#cashboxJournalText").text_content())
        self.assertEqual(more.count(), 0)
        self.assertNotIn(
            "Demo journal 0000", self.page.locator("#cashboxJournalText").text_content()
        )

        self.page.locator('[data-close="cashbox-journal"]').click()
        with self.page.expect_download(timeout=10000) as download:
            self.page.locator("#cashboxJournalDownloadButton").click()
        export = download.value.path().read_text(encoding="utf-8")
        self.assertIn("Demo journal 0000", export)
        self.assertIn("New income", export)
        self.assertIn("92 из 92", export)
