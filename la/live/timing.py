"""Flood Watch timestamps, scenario agreement, and lead-time validation.

Cycle time, generation time, and first public availability are distinct:
  cycle_utc     analysis / forecast cycle
  generated_at  when this cycle's output was written
  available_at  when that output was first published for the public viewer

Lead-time validation uses available_at versus the modeled crossing, never cycle_utc.
Countdown in the viewer uses the absolute crossing UTC versus the clock, never lead_min.
"""
from __future__ import annotations

import datetime as dt

UTC = dt.timezone.utc
DEFAULT_MEMBERS = ("p710_100", "p710_50", "p710_0")


def parse_utc(value):
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        d = value
    else:
        d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.astimezone(UTC)


def iso_z(value):
    d = parse_utc(value)
    if d is None:
        return None
    if d.second or d.microsecond:
        return d.strftime("%Y-%m-%dT%H:%M:%SZ")
    return d.strftime("%Y-%m-%dT%H:%MZ")


def minutes_between(start, end):
    a, b = parse_utc(start), parse_utc(end)
    if a is None or b is None:
        return None
    return (b - a).total_seconds() / 60.0


def remaining_min(crossing_utc, now):
    """Minutes from now until the modeled crossing. Negative means the crossing is in the past."""
    return minutes_between(now, crossing_utc)


def crossing_utc(alert):
    return alert.get("first_10cm_utc") or alert.get("expected_time_utc")


def flagged_members(alert):
    if alert.get("flagged_by"):
        return [str(m) for m in alert["flagged_by"]]
    members = alert.get("members")
    if isinstance(members, dict):
        return sorted(members)
    if isinstance(members, (list, tuple)):
        return [str(m) for m in members]
    return []


def confirmed(alert):
    if alert.get("confirmed_by"):
        return True
    try:
        return int(alert.get("confirmed_reports") or 0) > 0
    except (TypeError, ValueError):
        return False


def scenario_counts(alert, n_members=None):
    flagged = flagged_members(alert)
    n = alert.get("scenarios_flagged")
    if n is None:
        n = len(flagged)
    total = alert.get("scenarios_total")
    if total is None:
        total = n_members if n_members is not None else max(len(DEFAULT_MEMBERS), n)
    return int(n), int(total)


def scenario_label(alert, n_members=None):
    n, total = scenario_counts(alert, n_members)
    noun = "pump scenario" if total == 1 else "pump scenarios"
    return f"{n} of {total} {noun}"


def scenario_fields(alert, n_members=None):
    n, total = scenario_counts(alert, n_members)
    return dict(
        scenarios_flagged=n,
        scenarios_total=total,
        scenario_agreement=scenario_label(alert, n_members),
        flagged_by=flagged_members(alert) or list(alert.get("flagged_by") or []),
    )


def format_span(minutes):
    a = abs(minutes)
    if a < 1:
        return "now"
    if a < 60:
        return f"{int(round(a))} min"
    return f"{a / 60:.1f} h"


def crossing_label(alert, now, stale=False, replay=False):
    """Viewer label for a modeled crossing versus the current clock.

    Future crossings count down from absolute UTC. Past crossings are labeled
    modeled unless a public report confirmed water. already_wet / lead_min are ignored.
    """
    rem = remaining_min(crossing_utc(alert), now)
    if rem is None:
        text = "time unknown"
    elif confirmed(alert) and rem <= 0.5:
        text = "confirmed wet"
    elif rem > 0.5:
        text = "in " + format_span(rem)
    elif rem >= -0.5:
        text = "modeled now"
    else:
        text = "modeled " + format_span(rem) + " ago"
    prefix = []
    if replay:
        prefix.append("replay")
    if stale:
        prefix.append("stale")
    if prefix:
        return ", ".join(prefix) + ": " + text
    return text


def is_stale(feed, now):
    stale_after = parse_utc((feed or {}).get("stale_after_utc"))
    now_d = parse_utc(now)
    return bool(stale_after and now_d and now_d > stale_after)


def forecast_is_stale(status, feed, now, max_age_h=2.0):
    """A fresh idle heartbeat does not make an old last cycle current."""
    now_d = parse_utc(now)
    if now_d is None:
        return False
    gens = []
    if status and status.get("generated_utc"):
        gens.append(status["generated_utc"])
    if feed and feed.get("cycle_generated_at"):
        gens.append(feed["cycle_generated_at"])
    if feed and feed.get("state") == "storm" and feed.get("generated_at"):
        gens.append(feed["generated_at"])
    for g in gens:
        t = parse_utc(g)
        if t and (now_d - t).total_seconds() > max_age_h * 3600:
            return True
    return is_stale(feed, now)


def is_replay(status=None, feed=None):
    mode = (status or {}).get("mode") or (feed or {}).get("mode")
    return mode == "replay"


def lead_time_min(crossing, available_at):
    """Lead time for validation: modeled crossing minus first public availability.

    Positive means the public could see the forecast before the modeled crossing.
    Cycle time and generation time are not valid substitutes.
    """
    if available_at is None or available_at == "":
        raise ValueError("lead-time validation requires first public availability (available_at)")
    lead = minutes_between(available_at, crossing)
    if lead is None:
        raise ValueError("lead-time validation requires crossing UTC and available_at")
    return lead


def validation_lead_min(alert, feed):
    available = (feed or {}).get("available_at")
    return lead_time_min(crossing_utc(alert), available)


def first_availability(prev_feed, cycle_utc, now):
    """Keep the first available_at for a cycle; stamp a new cycle at publish time."""
    now_s = iso_z(now) if not isinstance(now, str) else now
    if not cycle_utc:
        return None
    prev = prev_feed or {}
    if prev.get("cycle_utc") == cycle_utc and prev.get("available_at"):
        return prev["available_at"]
    return now_s


def record_availability(log, cycle_utc, generated_at, available_at, seq=None, cycle_generated_at=None):
    """Append the first public availability of a cycle. Later publishes keep the first stamp."""
    log = dict(log or {})
    cycles = list(log.get("cycles") or [])
    if not cycle_utc or not available_at:
        log["cycles"] = cycles
        return log
    for row in cycles:
        if row.get("cycle_utc") == cycle_utc:
            log["cycles"] = cycles
            return log
    cycles.append(
        dict(
            cycle_utc=cycle_utc,
            cycle_generated_at=cycle_generated_at,
            generated_at=generated_at,
            available_at=available_at,
            seq=seq,
        )
    )
    log["cycles"] = cycles
    return log


def availability_for(log, cycle_utc):
    for row in (log or {}).get("cycles") or []:
        if row.get("cycle_utc") == cycle_utc:
            return row
    return None
