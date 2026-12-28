"""Flood Watch countdown, timestamps, scenario agreement, archived Dec 21, stale/replay."""
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "la" / "live"))

from timing import (  # noqa: E402
    availability_for,
    crossing_label,
    first_availability,
    forecast_is_stale,
    is_replay,
    is_stale,
    lead_time_min,
    record_availability,
    remaining_min,
    scenario_label,
    validation_lead_min,
)

FIX = ROOT / "tests" / "fixtures" / "dec21"
# Git commit that first published the Dec 21 17:00Z cycle (seq 201).
DEC21_AVAILABLE_AT = "2026-12-21T17:36:06Z"
DEC21_NOW_AT_GENERATION = "2026-12-21T17:36:04Z"


def load(name):
    return json.loads((FIX / name).read_text())


class TestDec21ArchivedCase(unittest.TestCase):
    def setUp(self):
        self.feed = load("alerts.json")
        self.bundle = load("bundle_alerts.json")
        self.status = load("status.json")
        self.alert = self.feed["alerts"][0]
        self.bundle_alert = self.bundle["alerts"][0]

    def test_archived_timestamps_match_repro(self):
        self.assertEqual(self.feed["cycle_utc"], "2026-12-21T17:00Z")
        self.assertEqual(self.alert["expected_time_utc"], "2026-12-21T17:16Z")
        self.assertEqual(self.feed["generated_at"], "2026-12-21T17:36:04Z")
        self.assertEqual(self.status["generated_utc"], "2026-12-21T17:35Z")
        self.assertEqual(self.alert["lead_min"], 16)
        self.assertFalse(self.alert["already_wet"])

    def test_cycle_lead_min_is_not_remaining_time_at_generation(self):
        remaining = remaining_min(self.alert["expected_time_utc"], DEC21_NOW_AT_GENERATION)
        self.assertAlmostEqual(remaining, -20.066, places=2)
        self.assertNotEqual(int(round(remaining)), self.alert["lead_min"])
        label = crossing_label(self.alert, DEC21_NOW_AT_GENERATION)
        self.assertNotIn("in 16 min", label)
        self.assertEqual(label, "modeled 20 min ago")

    def test_bundle_schema_uses_absolute_crossing_not_lead_min(self):
        remaining = remaining_min(self.bundle_alert["first_10cm_utc"], DEC21_NOW_AT_GENERATION)
        self.assertLess(remaining, 0)
        label = crossing_label(self.bundle_alert, DEC21_NOW_AT_GENERATION)
        self.assertEqual(label, "modeled 20 min ago")
        self.assertNotEqual(label, "wet now")
        self.assertNotIn("in 16 min", label)

    def test_countdown_before_crossing_uses_clock_not_cycle(self):
        # At 17:10Z the cycle-relative lead is still 16 min, but only 6 min remain.
        label = crossing_label(self.alert, "2026-12-21T17:10:00Z")
        self.assertEqual(label, "in 6 min")
        self.assertNotEqual(label, "in 16 min")

    def test_past_prediction_is_modeled_not_confirmed_wet(self):
        label = crossing_label(self.alert, "2026-12-21T18:00:00Z")
        self.assertTrue(label.startswith("modeled "))
        self.assertNotIn("wet now", label)
        self.assertNotIn("confirmed wet", label)
        confirmed = dict(self.alert, confirmed_reports=1)
        self.assertEqual(crossing_label(confirmed, "2026-12-21T18:00:00Z"), "confirmed wet")

    def test_scenario_agreement_not_probability(self):
        self.assertEqual(scenario_label(self.alert, n_members=3), "3 of 3 pump scenarios")
        self.assertEqual(scenario_label(self.bundle_alert, n_members=3), "3 of 3 pump scenarios")
        two = dict(self.alert, flagged_by=["p710_0", "p710_50"])
        self.assertEqual(scenario_label(two, n_members=3), "2 of 3 pump scenarios")
        self.assertGreater(self.alert["probability"], 0.9)

    def test_lead_time_validation_uses_first_public_availability(self):
        feed = dict(self.feed, available_at=DEC21_AVAILABLE_AT)
        lead = validation_lead_min(self.alert, feed)
        self.assertAlmostEqual(lead, -20.1, places=1)
        cycle_lead = lead_time_min(self.alert["expected_time_utc"], self.feed["cycle_utc"])
        self.assertAlmostEqual(cycle_lead, 16.0, places=1)
        self.assertLess(lead, 0)
        self.assertGreater(cycle_lead, 0)
        with self.assertRaises(ValueError):
            validation_lead_min(self.alert, self.feed)


class TestAvailabilityLog(unittest.TestCase):
    def test_first_public_availability_is_kept_across_republish(self):
        first = first_availability({}, "2026-12-21T17:00Z", "2026-12-21T17:36:06Z")
        self.assertEqual(first, "2026-12-21T17:36:06Z")
        prev = {"cycle_utc": "2026-12-21T17:00Z", "available_at": first}
        again = first_availability(prev, "2026-12-21T17:00Z", "2026-12-21T17:50:00Z")
        self.assertEqual(again, first)
        nxt = first_availability(prev, "2026-12-21T18:00Z", "2026-12-21T18:36:00Z")
        self.assertEqual(nxt, "2026-12-21T18:36:00Z")

    def test_availability_log_records_cycle_generation_and_public_separately(self):
        log = record_availability(
            {"cycles": []},
            cycle_utc="2026-12-21T17:00Z",
            generated_at="2026-12-21T17:36:04Z",
            available_at=DEC21_AVAILABLE_AT,
            seq=201,
            cycle_generated_at="2026-12-21T17:35Z",
        )
        row = availability_for(log, "2026-12-21T17:00Z")
        self.assertEqual(row["cycle_utc"], "2026-12-21T17:00Z")
        self.assertEqual(row["cycle_generated_at"], "2026-12-21T17:35Z")
        self.assertEqual(row["generated_at"], "2026-12-21T17:36:04Z")
        self.assertEqual(row["available_at"], DEC21_AVAILABLE_AT)
        self.assertNotEqual(row["available_at"], row["cycle_utc"])
        self.assertNotEqual(row["available_at"], row["generated_at"])
        again = record_availability(
            log,
            cycle_utc="2026-12-21T17:00Z",
            generated_at="2026-12-21T17:40:00Z",
            available_at="2026-12-21T17:40:00Z",
            seq=202,
        )
        self.assertEqual(len(again["cycles"]), 1)
        self.assertEqual(again["cycles"][0]["available_at"], DEC21_AVAILABLE_AT)


class TestStaleAndReplay(unittest.TestCase):
    def setUp(self):
        self.feed = load("alerts.json")
        self.alert = self.feed["alerts"][0]
        self.status = load("status.json")
        self.replay = load("status_replay.json")

    def test_feed_is_fresh_at_generation_and_stale_after_deadline(self):
        self.assertFalse(is_stale(self.feed, DEC21_NOW_AT_GENERATION))
        self.assertTrue(is_stale(self.feed, "2026-12-21T19:12:01Z"))
        self.assertTrue(is_stale(self.feed, "2026-12-28T03:00:00Z"))

    def test_stale_future_crossing_is_prefixed_and_still_uses_clock(self):
        later = dict(self.alert, expected_time_utc="2026-12-21T19:48Z")
        label = crossing_label(later, "2026-12-21T19:20:00Z", stale=True)
        self.assertEqual(label, "stale: in 28 min")
        self.assertNotIn("in 168 min", label)

    def test_stale_past_crossing_is_modeled_not_wet(self):
        label = crossing_label(self.alert, "2026-12-21T19:20:00Z", stale=True)
        self.assertEqual(label, "stale: modeled 2.1 h ago")
        self.assertNotIn("wet now", label)

    def test_replay_mode_is_labeled_and_does_not_use_cycle_lead(self):
        self.assertTrue(is_replay(self.replay, self.feed))
        self.assertFalse(is_replay(self.status, self.feed))
        label = crossing_label(self.alert, DEC21_NOW_AT_GENERATION, replay=True)
        self.assertEqual(label, "replay: modeled 20 min ago")
        self.assertNotIn("in 16 min", label)

    def test_replay_and_stale_together(self):
        label = crossing_label(self.alert, "2026-12-28T03:00:00Z", stale=True, replay=True)
        self.assertTrue(label.startswith("replay, stale: modeled "))
        self.assertNotIn("wet now", label)


class TestIdleFeed(unittest.TestCase):
    def test_idle_snapshot_has_no_alerts(self):
        idle = json.loads((ROOT / "tests" / "fixtures" / "idle_alerts.json").read_text())
        self.assertEqual(idle["state"], "idle")
        self.assertEqual(idle["alerts"], [])
        self.assertTrue(is_stale(idle, "2026-12-28T06:00:00Z"))

    def test_idle_heartbeat_does_not_hide_old_last_cycle(self):
        idle = json.loads((ROOT / "tests" / "fixtures" / "idle_alerts.json").read_text())
        last = {"mode": "live", "generated_utc": "2026-12-26T19:12Z", "cycle_utc": "2026-12-26T19:00Z"}
        self.assertTrue(forecast_is_stale(last, idle, "2026-12-28T03:10:00Z"))
        feed = load("alerts.json")
        status = load("status.json")
        self.assertFalse(forecast_is_stale(status, feed, DEC21_NOW_AT_GENERATION))


if __name__ == "__main__":
    unittest.main()
