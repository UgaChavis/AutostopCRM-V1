"""Ambiguous card creation responses must not cause a blind repeat."""

import shutil
import subprocess
import unittest

from tests.web_asset_function_support import functions


@unittest.skipUnless(shutil.which("node"), "Node.js is required")
class CardPersistErrorClassificationTests(unittest.TestCase):
    def test_ambiguous_statuses_keep_create_checkpoint(self):
        source = functions("app_main_before_printing.js", "persistCardPayload")
        script = (
            source
            + r"""
const assert = require('node:assert/strict');
const window = {setTimeout, clearTimeout, crypto: require('node:crypto').webcrypto};
const state = {
  viewerStateGeneration: 1, operatorSessionToken: 'synthetic', cardEditingGeneration: 1,
  pendingCardClientId: '', pendingCardClientVehicleId: '', pendingCreateClientVehicleFromCard: false,
  editingId: '', cardPersistCheckpoint: null,
};
let status, code, creates, reads;
const requests = [];
async function api(path, {body}) {
  requests.push({path, body});
  if (body.receipt_only === true) reads++;
  else creates++;
  throw Object.assign(new Error('synthetic'), {status, code});
}
async function attempt() {
  try { await persistCardPayload({title: 'SYNTHETIC', tags: [], vehicle_profile: {}}); }
  catch (_) { return; }
  assert.fail('Expected failure');
}
(async () => {
  for (const value of [408, 429, 500]) {
    status = value; code = ''; creates = 0; reads = 0; state.cardPersistCheckpoint = null;
    await attempt();
    const original = requests.at(-1);
    assert.equal(original.path, '/api/create_card');
    assert.ok(original.body.idempotency_key);
    assert.equal(original.body.receipt_only, undefined);
    assert.deepEqual(state.cardPersistCheckpoint.createBody, original.body);
    await attempt();
    assert.equal(creates, 1, String(value));
    assert.equal(reads, 1, String(value));
    assert.deepEqual(requests.at(-1), {path: original.path, body: {...original.body, receipt_only: true}});
  }
  status = 400; code = 'validation_error'; creates = 0; reads = 0; state.cardPersistCheckpoint = null;
  await attempt(); await attempt();
  assert.equal(creates, 2);
  assert.equal(reads, 0);
  assert.notEqual(requests.at(-1).body.idempotency_key, requests.at(-2).body.idempotency_key);
  for (const value of [400, 401, 403, 404, 409, 422, 499]) {
    assert.equal(cardPersistErrorIsDefinite({status: value, code: 'other'}), true, String(value));
  }
  assert.equal(cardPersistErrorIsDefinite({status: 400, code: 'invalid_json'}), false);
  assert.equal(cardPersistErrorIsDefinite({}), false);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        )
        result = subprocess.run(
            ["node"], input=script, text=True, capture_output=True, timeout=15, check=False
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
