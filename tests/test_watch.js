'use strict';
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const W = require('../docs/live/watch.js');

const FIX = path.join(__dirname, 'fixtures', 'dec21');
const feed = JSON.parse(fs.readFileSync(path.join(FIX, 'alerts.json'), 'utf8'));
const bundle = JSON.parse(fs.readFileSync(path.join(FIX, 'bundle_alerts.json'), 'utf8'));
const status = JSON.parse(fs.readFileSync(path.join(FIX, 'status.json'), 'utf8'));
const replay = JSON.parse(fs.readFileSync(path.join(FIX, 'status_replay.json'), 'utf8'));
const alert = feed.alerts[0];
const bundleAlert = bundle.alerts[0];
const generated = '2026-12-21T17:36:04Z';
const available = '2026-12-21T17:36:06Z';

function test(name, fn) {
  try { fn(); console.log('ok', name); }
  catch (e) { console.error('FAIL', name, e && e.message); process.exitCode = 1; }
}

test('archived repro timestamps', () => {
  assert.strictEqual(feed.cycle_utc, '2026-12-21T17:00Z');
  assert.strictEqual(alert.expected_time_utc, '2026-12-21T17:16Z');
  assert.strictEqual(feed.generated_at, generated);
  assert.strictEqual(alert.lead_min, 16);
});

test('at generation the viewer must not say in 16 min', () => {
  const rem = W.remainingMin(alert.expected_time_utc, generated);
  assert.ok(rem < -20 && rem > -21);
  const label = W.crossingLabel(alert, generated);
  assert.strictEqual(label, 'modeled 20 min ago');
  assert.ok(!label.includes('in 16 min'));
  assert.notStrictEqual(label, 'wet now');
});

test('bundle crossing uses absolute UTC versus clock', () => {
  const label = W.crossingLabel(bundleAlert, generated);
  assert.strictEqual(label, 'modeled 20 min ago');
});

test('countdown at 17:10Z is 6 min, not cycle lead 16', () => {
  assert.strictEqual(W.crossingLabel(alert, '2026-12-21T17:10:00Z'), 'in 6 min');
});

test('past prediction is modeled unless a report confirmed water', () => {
  assert.strictEqual(W.crossingLabel(alert, '2026-12-21T18:00:00Z'), 'modeled 44 min ago');
  assert.strictEqual(W.crossingLabel(Object.assign({}, alert, { confirmed_reports: 1 }), '2026-12-21T18:00:00Z'), 'confirmed wet');
});

test('scenario agreement is shown instead of probability', () => {
  assert.strictEqual(W.scenarioLabel(alert, 3), '3 of 3 pump scenarios');
  assert.strictEqual(W.scenarioLabel(bundleAlert, 3), '3 of 3 pump scenarios');
  assert.strictEqual(W.scenarioLabel(Object.assign({}, alert, { flagged_by: ['p710_0'] }), 3), '1 of 3 pump scenarios');
});

test('lead-time validation uses available_at', () => {
  const lead = W.leadTimeMin(alert.expected_time_utc, available);
  assert.ok(lead < -20 && lead > -21);
  assert.throws(() => W.leadTimeMin(alert.expected_time_utc, null));
});

test('stale feed after stale_after_utc', () => {
  assert.strictEqual(W.isStale(feed, generated), false);
  assert.strictEqual(W.forecastIsStale(status, feed, generated), false);
  assert.strictEqual(W.isStale(feed, '2026-12-21T19:12:01Z'), true);
  const later = Object.assign({}, alert, { expected_time_utc: '2026-12-21T19:48Z' });
  assert.strictEqual(W.crossingLabel(later, '2026-12-21T19:20:00Z', { stale: true }), 'stale: in 28 min');
  assert.strictEqual(W.crossingLabel(alert, '2026-12-21T19:20:00Z', { stale: true }), 'stale: modeled 2.1 h ago');
});

test('idle heartbeat does not hide an old last cycle', () => {
  const idle = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'idle_alerts.json'), 'utf8'));
  const last = { mode: 'live', generated_utc: '2026-12-26T19:12Z', cycle_utc: '2026-12-26T19:00Z' };
  assert.strictEqual(W.forecastIsStale(last, idle, '2026-12-28T03:10:00Z'), true);
});

test('replay labels modeled output and ignores cycle lead_min', () => {
  assert.strictEqual(W.isReplay(replay, feed), true);
  assert.strictEqual(W.isReplay(status, feed), false);
  assert.strictEqual(W.crossingLabel(alert, generated, { replay: true }), 'replay: modeled 20 min ago');
  const both = W.crossingLabel(alert, '2026-12-28T03:00:00Z', { replay: true, stale: true });
  assert.ok(both.startsWith('replay, stale: modeled '));
});

test('normalizeAlert accepts feed and bundle schemas', () => {
  const a = W.normalizeAlert(alert);
  const b = W.normalizeAlert(bundleAlert);
  assert.strictEqual(a.name, 'I 210 near Pasadena');
  assert.strictEqual(a.first_10cm_utc, '2026-12-21T17:16Z');
  assert.strictEqual(b.scenario_agreement, '3 of 3 pump scenarios');
});

if (!process.exitCode) console.log('all watch.js tests passed');
