/* Flood Watch display helpers. Countdown uses absolute crossing UTC versus the clock. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.FloodWatch = api;
})(typeof self !== 'undefined' ? self : this, function () {
  const DEFAULT_MEMBERS = 3;

  function parseUtc(value) {
    if (value == null || value === '') return null;
    const t = Date.parse(String(value).replace('Z', '+00:00'));
    return Number.isFinite(t) ? t : null;
  }

  function remainingMin(crossingUtc, now) {
    const c = parseUtc(crossingUtc);
    const n = typeof now === 'number' ? now : parseUtc(now);
    if (c == null || n == null) return null;
    return (c - n) / 60000;
  }

  function crossingUtc(alert) {
    return (alert && (alert.first_10cm_utc || alert.expected_time_utc)) || null;
  }

  function flaggedMembers(alert) {
    if (!alert) return [];
    if (Array.isArray(alert.flagged_by) && alert.flagged_by.length) return alert.flagged_by.slice();
    if (alert.members && typeof alert.members === 'object' && !Array.isArray(alert.members)) return Object.keys(alert.members).sort();
    if (Array.isArray(alert.members)) return alert.members.slice();
    return [];
  }

  function confirmed(alert) {
    if (!alert) return false;
    if (Array.isArray(alert.confirmed_by) && alert.confirmed_by.length) return true;
    return Number(alert.confirmed_reports || 0) > 0;
  }

  function scenarioCounts(alert, nMembers) {
    const flagged = flaggedMembers(alert);
    const n = alert && alert.scenarios_flagged != null ? Number(alert.scenarios_flagged) : flagged.length;
    let total = alert && alert.scenarios_total != null ? Number(alert.scenarios_total) : null;
    if (total == null) total = nMembers != null ? nMembers : Math.max(DEFAULT_MEMBERS, n);
    return { flagged: n, total: total };
  }

  function scenarioLabel(alert, nMembers) {
    const c = scenarioCounts(alert, nMembers);
    const noun = c.total === 1 ? 'pump scenario' : 'pump scenarios';
    return c.flagged + ' of ' + c.total + ' ' + noun;
  }

  function formatSpan(minutes) {
    const a = Math.abs(minutes);
    if (a < 1) return 'now';
    if (a < 60) return Math.round(a) + ' min';
    return (a / 60).toFixed(1) + ' h';
  }

  function crossingLabel(alert, now, opts) {
    opts = opts || {};
    const rem = remainingMin(crossingUtc(alert), now);
    let text;
    if (rem == null) text = 'time unknown';
    else if (confirmed(alert) && rem <= 0.5) text = 'confirmed wet';
    else if (rem > 0.5) text = 'in ' + formatSpan(rem);
    else if (rem >= -0.5) text = 'modeled now';
    else text = 'modeled ' + formatSpan(rem) + ' ago';
    const prefix = [];
    if (opts.replay) prefix.push('replay');
    if (opts.stale) prefix.push('stale');
    return prefix.length ? prefix.join(', ') + ': ' + text : text;
  }

  function isStale(feed, now) {
    const t = parseUtc(feed && feed.stale_after_utc);
    const n = typeof now === 'number' ? now : parseUtc(now);
    return t != null && n != null && n > t;
  }

  function forecastIsStale(status, feed, now) {
    const n = typeof now === 'number' ? now : parseUtc(now);
    if (n == null) return false;
    const gens = [];
    if (status && status.generated_utc) gens.push(status.generated_utc);
    if (feed && feed.cycle_generated_at) gens.push(feed.cycle_generated_at);
    if (feed && feed.state === 'storm' && feed.generated_at) gens.push(feed.generated_at);
    for (let i = 0; i < gens.length; i++) {
      const t = parseUtc(gens[i]);
      if (t != null && n > t + 2 * 3600 * 1000) return true;
    }
    return isStale(feed, n);
  }

  function isReplay(status, feed) {
    const mode = (status && status.mode) || (feed && feed.mode);
    return mode === 'replay';
  }

  function leadTimeMin(crossing, availableAt) {
    if (availableAt == null || availableAt === '') {
      throw new Error('lead-time validation requires first public availability (available_at)');
    }
    const lead = remainingMin(crossing, availableAt);
    if (lead == null) throw new Error('lead-time validation requires crossing UTC and available_at');
    return lead;
  }

  function normalizeAlert(alert) {
    const a = Object.assign({}, alert);
    a.name = a.name || a.place || a.id;
    a.first_10cm_utc = a.first_10cm_utc || a.expected_time_utc;
    a.first_10cm_local = a.first_10cm_local || a.expected_time_local;
    a.confirmed_by = a.confirmed_by || [];
    if (!a.flagged_by) a.flagged_by = flaggedMembers(a);
    const counts = scenarioCounts(a);
    a.scenarios_flagged = counts.flagged;
    a.scenarios_total = counts.total;
    a.scenario_agreement = scenarioLabel(a);
    return a;
  }

  return {
    parseUtc: parseUtc,
    remainingMin: remainingMin,
    crossingUtc: crossingUtc,
    flaggedMembers: flaggedMembers,
    confirmed: confirmed,
    scenarioCounts: scenarioCounts,
    scenarioLabel: scenarioLabel,
    formatSpan: formatSpan,
    crossingLabel: crossingLabel,
    isStale: isStale,
    forecastIsStale: forecastIsStale,
    isReplay: isReplay,
    leadTimeMin: leadTimeMin,
    normalizeAlert: normalizeAlert
  };
});
