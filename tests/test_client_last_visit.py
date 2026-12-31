"""Client search dates keep repair-order day/month and use the service timezone for instants."""

import os
import shutil
import subprocess
import unittest

from tests.web_asset_function_support import functions


@unittest.skipUnless(shutil.which("node"), "Node.js is required")
class ClientLastVisitTests(unittest.TestCase):
    def test_last_visit_renderers_preserve_business_dates_and_iso_behavior(self):
        source = functions(
            "app_main_before_printing.js",
            "formatDate",
            "formatJournalTime",
            "repairOrderListDateDisplayValue",
            "clientLastVisit",
            "clientMetaLine",
            "clientRowAriaLabel",
            "clientRowChipsHtml",
            "mobileClientOrderMeta",
        )
        script = (
            source
            + r"""
const assert = require('node:assert/strict');
let businessDateFormatter;
const document = {querySelector() {return {content: 'Asia/Krasnoyarsk'};}};
const compactPhoneLine = () => '';
const clientDisplayName = () => 'Synthetic';
const clientTypeDisplayLabel = () => 'Физ. лицо';
const clientHasUnverifiedLinks = () => false;
const escapeHtml = value => value;
for (const date of ['04.11.2026 19:30', '13.11.2026 19:30', '4.11.2026 19:30', '04.11.26 19:30']) {
  const client = {stats: {last_visit: date}};
  assert.ok(clientMetaLine(client).includes(date));
  assert.ok(clientRowAriaLabel(client).includes(date));
  assert.ok(clientRowChipsHtml(client).includes(date));
  assert.equal(mobileClientOrderMeta({opened_at: date}), date);
  assert.equal(mobileClientOrderMeta({date}), date);
}
const iso = '2026-11-04T19:30:00Z';
const expected = '05.11.26, 02:30';
assert.equal(formatDate(iso), expected);
assert.equal(formatJournalTime(iso), '02:30');
assert.equal(repairOrderListDateDisplayValue(iso), '05.11.26');
for (const value of [
  '2027-01-01T00:05:44+07:00', '2026-12-31T17:05:44.123456Z',
  '2026-12-31T20:05:44+0300', '2027-01-01t00:05+07', '2027-01-01 00:05',
  '01.01.2027 00:05', new Date('2026-12-31T17:05:44Z')
]) {
  assert.equal(formatDate(value), '01.01.27, 00:05', String(value));
  assert.equal(repairOrderListDateDisplayValue(value), '01.01.27', String(value));
  assert.equal(formatJournalTime(value), '00:05', String(value));
}
assert.equal(formatDate('04.01.2026 05:07'), '04.01.26, 05:07');
assert.equal(formatDate('2027-03-14T02:05:11'), '14.03.27, 02:05');
assert.equal(formatDate('2027-01-01'), '01.01.27');
assert.equal(formatDate('04.01.2026'), '04.01.26');
assert.equal(formatDate('2005-01-20T20:00:00Z'), '21.01.05, 03:00');
assert.equal(formatDate('2005-05-20T20:00:00Z'), '21.05.05, 04:00');
assert.equal(formatDate('2027-02-30T22:30:00Z'), '2027-02-30T22:30:00Z');
assert.equal(formatDate(''), 'нет даты');
assert.equal(formatJournalTime(''), '—');
assert.ok(clientMetaLine({stats: {last_visit: iso}}).includes(expected));
assert.equal(mobileClientOrderMeta({opened_at: iso}), expected);
assert.equal(mobileClientOrderMeta({opened_at: '', date: iso}), expected);
assert.equal(mobileClientOrderMeta({opened_at: '2026-11-04'}), '04.11.26');
assert.ok(clientMetaLine({stats: {last_visit: '2026-11-04'}}).includes('04.11.26'));
assert.equal(clientMetaLine({stats: {last_visit: ''}}), 'нет данных');
assert.ok(clientMetaLine({stats: {last_visit: 'invalid'}}).includes('invalid'));
"""
        )
        for timezone in ("America/New_York", "Asia/Krasnoyarsk"):
            with self.subTest(timezone=timezone):
                result = subprocess.run(
                    ["node"],
                    input=script,
                    text=True,
                    capture_output=True,
                    timeout=15,
                    env={**os.environ, "TZ": timezone},
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
