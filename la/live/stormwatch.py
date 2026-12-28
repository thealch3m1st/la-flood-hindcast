"""Storm watcher: one long-running container that runs the whole live loop unattended.
Every CHECK_MIN minutes it runs the NWS check (flood products for Los Angeles County + 24 h gridded QPF).
  start -> launches cycle.py (hourly hot-started ensemble, HRRR bias correction on, raised alert thresholds)
  stop  -> lets the running cycle finish, then goes idle
It publishes a small alerts feed (docs/live/alerts.json) to the public Pages repo after every cycle and an idle
heartbeat every HEARTBEAT_H hours, using a repo-scoped write deploy key kept in a mounted directory.
State survives container restarts (live/stormwatch_state.json)."""
import os, sys, json, time, subprocess, hashlib, signal, tarfile, shutil, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, LIVE, UTC, iso, pt, rj, wj, log, utc
from timing import first_availability, record_availability, scenario_fields, iso_z
CHECK_MIN = float(os.environ.get("SW_CHECK_MIN", 30)); HEARTBEAT_H = float(os.environ.get("SW_HEARTBEAT_H", 3))
REPO = os.environ.get("SW_REPO", "git@github.com:thealch3m1st/la-flood-hindcast.git")
KEYS = f"{DATA}/stormwatch/keys"; PAGES = f"{DATA}/stormwatch/pages"; STATE = f"{LIVE}/stormwatch_state.json"
HERE = os.path.dirname(os.path.abspath(__file__)); MAXA = 150  # 100 freeway + 50 street at most
LEGEND = {"p710_100": "I-710 pumps working (100%)", "p710_50": "I-710 pumps half capacity", "p710_0": "I-710 pumps off"}
child = None; stopping = False
def now(): return dt.datetime.now(UTC)
def nws():
    try:
        r = subprocess.run([sys.executable, f"{HERE}/nws_check.py"], capture_output=True, text=True, timeout=300)
        for l in reversed(r.stdout.splitlines()):
            if l.startswith("{"): return json.loads(l)
    except Exception as e: log("nws_check failed", repr(e))
    return dict(start=False, stop=False, alerts=[], qpf_24h_max_mm=None, errors=["nws_check failed"], checked_utc=iso(now()))
def git(*a, check=True):
    env = dict(os.environ, HOME="/tmp", GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND=f"ssh -i {KEYS}/deploy -o IdentitiesOnly=yes -o BatchMode=yes -o UserKnownHostsFile={KEYS}/known_hosts -o StrictHostKeyChecking=yes")
    return subprocess.run(["git", "-c", "user.name=la-flood-stormwatch", "-c", "user.email=stormwatch@users.noreply.github.com", *a], cwd=PAGES if os.path.isdir(PAGES) else None, env=env, capture_output=True, text=True, check=check, timeout=300)
def sync():
    if not os.path.isdir(f"{PAGES}/.git"):
        shutil.rmtree(PAGES, ignore_errors=True); os.makedirs(os.path.dirname(PAGES), exist_ok=True)
        env = dict(os.environ, HOME="/tmp", GIT_SSH_COMMAND=f"ssh -i {KEYS}/deploy -o IdentitiesOnly=yes -o BatchMode=yes -o UserKnownHostsFile={KEYS}/known_hosts -o StrictHostKeyChecking=yes")
        subprocess.run(["git", "clone", "-q", "--depth", "1", REPO, PAGES], env=env, check=True, capture_output=True, timeout=600)
    else:
        git("fetch", "-q", "--depth", "1", "origin", "main"); git("reset", "-q", "--hard", "origin/main")
def bucket(iso_s, m=30):
    d = utc(iso_s); return int(d.timestamp() // (m * 60))
def digest(al):
    key = sorted([a["id"], round(a["probability"], 2), bucket(a["expected_time_utc"]), sorted(a["flagged_by"]), round(a["max_depth_m"] * 4) / 4] for a in al)
    return hashlib.sha256(json.dumps(key, separators=(",", ":")).encode()).hexdigest()[:16]
def feed(st, chk, active, prev_seq):
    al = []; cyc = None
    if active and not st.get("stopping_only"):
        L = rj(f"{LIVE}/latest_alerts.json", {}); S = rj(f"{LIVE}/latest_status.json", {})
        if L.get("event") == st.get("event"):
            cyc = S
            for a in L.get("alerts", []):
                rid = a["id"]; road = rid.split(" @ ")[0][3:] if rid.startswith("fw:") else None
                flagged = sorted(a.get("members", {}).keys()) or list(a.get("flagged_by") or [])
                rec = dict(id=rid, place=a["name"], road=road, kind="freeway" if a["kind"] == "freeway" else "street", flood_control_basin=a["kind"] == "basin",
                    lat=a["lat"], lon=a["lon"], probability=a["probability"], max_depth_m=a["max_depth_m"], flooded_area_ha=a["area_ha"],
                    expected_time_utc=a["first_10cm_utc"], expected_time_local=a["first_10cm_local"], lead_min=a["lead_min"], already_wet=a["already_wet"],
                    flagged_by=flagged, confirmed_reports=len(a.get("confirmed_by", [])))
                rec.update(scenario_fields(rec, n_members=len(LEGEND)))
                al.append(rec)
    total = len(al); k_ = lambda a: (a["already_wet"], -a["probability"], a["lead_min"], -a["max_depth_m"])  # upcoming first
    al = sorted([a for a in al if a["kind"] == "freeway"], key=k_)[:100] + sorted([a for a in al if a["kind"] != "freeway"], key=k_)[:50]; al.sort(key=k_)
    gen = now(); stale = gen + dt.timedelta(hours=1.6 if active else HEARTBEAT_H + 0.6)
    qs = dict(alerts=[dict(event=x.get("event"), ends=x.get("ends")) for x in chk.get("alerts", [])], qpf_24h_max_mm=chk.get("qpf_24h_max_mm"), checked_utc=chk.get("checked_utc"))
    cycle_utc = (cyc or {}).get("cycle_utc")
    generated_at = gen.strftime("%Y-%m-%dT%H:%M:%SZ")
    f = dict(schema=1, generated_at=generated_at, seq=prev_seq + 1, storm_active=bool(active), state="storm" if active else "idle",
        stale_after_utc=stale.strftime("%Y-%m-%dT%H:%MZ"), event=st.get("event") if active else None, last_event=st.get("event"),
        cycle_utc=cycle_utc, cycle_local=(cyc or {}).get("cycle_local"),
        cycle_generated_at=(cyc or {}).get("generated_utc"), horizon_h=(cyc or {}).get("horizon_h"), nws=qs,
        rain=(cyc or {}).get("rain") and {k: v for k, v in cyc["rain"].items() if k in ("observed_last6h_mm", "forecast_mm", "hrrr_init_utc", "forecast_scale", "hrrr_bias")},
        member_weights=(cyc or {}).get("weights"), members=LEGEND, alert_count=total, alerts_listed=len(al),
        counts=dict(freeway=sum(a["kind"] == "freeway" for a in al), street=sum(a["kind"] == "street" for a in al), upcoming=sum(not a["already_wet"] for a in al)),
        mode=(cyc or {}).get("mode"),
        alert_digest=digest(al), alerts=al,
        note="Experimental research model output, not an official warning. Depth is the model's expected peak; expected_time is when water is first expected above 10 cm. Countdown uses expected_time versus the current clock. lead_min is minutes from the cycle time and is not remaining lead. Past crossings are modeled unless a report confirmed water. scenario_agreement is how many pump scenarios flagged the tile, not a calibrated flood probability. available_at is first public availability of this cycle and is the timestamp used for lead-time validation.")
    return f
def publish(f, with_bundle):
    try:
        sync(); D = f"{PAGES}/docs/live"; os.makedirs(f"{D}/data", exist_ok=True)
        prev = rj(f"{D}/alerts.json", {}); f["seq"] = int(prev.get("seq", 0)) + 1
        published_at = iso_z(now())
        f["available_at"] = first_availability(prev, f.get("cycle_utc"), published_at)
        if with_bundle and os.path.exists(f"{LIVE}/latest_public.tgz"):
            with tarfile.open(f"{LIVE}/latest_public.tgz") as t:
                for n in ("alerts.json", "status.json", "maxdepth.png"):
                    try: open(f"{D}/data/{n}", "wb").write(t.extractfile(n).read())
                    except Exception as e: log("bundle member", n, repr(e))
        wj(f"{D}/alerts.json", f)
        logf = rj(f"{D}/availability.json", {"cycles": []})
        logf = record_availability(logf, f.get("cycle_utc"), f.get("generated_at"), f.get("available_at"), seq=f.get("seq"), cycle_generated_at=f.get("cycle_generated_at"))
        wj(f"{D}/availability.json", logf)
        r = subprocess.run(["bash", "tools/scan_secrets.sh"], cwd=PAGES, capture_output=True, text=True)
        if "SCAN OK" not in r.stdout: log("scan failed; not publishing", r.stdout[-400:]); return False
        git("add", "docs/live"); 
        if git("diff", "--cached", "--quiet", check=False).returncode == 0: log("publish: no change"); return True
        git("commit", "-q", "-m", f"Live feed: {f['state']} {f.get('cycle_local') or f['generated_at']} (seq {f['seq']})")
        for k in range(3):
            p = git("push", "-q", "origin", "HEAD:main", check=False)
            if p.returncode == 0: log("published seq", f["seq"], f["state"], "alerts", f["alert_count"], "digest", f["alert_digest"]); return True
            log("push failed", p.stderr[-200:]); git("fetch", "-q", "origin", "main"); git("rebase", "-q", "origin/main", check=False)
    except Exception as e: log("publish error", repr(e))
    return False
def spawn(ev):
    global child
    try: os.remove(f"{LIVE}/STOP")
    except FileNotFoundError: pass
    lf = open(f"{LIVE}/stormwatch_cycle.log", "ab")
    child = subprocess.Popen([sys.executable, "-u", f"{HERE}/cycle.py", "--mode", "live", "--event", ev], stdout=lf, stderr=subprocess.STDOUT, start_new_session=True, cwd=HERE)
    log("cycle loop started", ev, "pid", child.pid)
def kill_child():
    if child and child.poll() is None:
        try: os.killpg(child.pid, signal.SIGTERM); child.wait(timeout=60)
        except Exception: pass
def onterm(*_):
    global stopping; stopping = True
def main():
    global child
    signal.signal(signal.SIGTERM, onterm); signal.signal(signal.SIGINT, onterm)
    os.makedirs(LIVE, exist_ok=True); st = rj(STATE, {}); log("stormwatch up; state", st)
    if st.get("active"): spawn(st["event"])
    next_check = 0.0; last_pub = float(st.get("last_pub_ts", 0)); chk = st.get("last_check", {})
    while not stopping:
        t = time.time(); changed = False
        if t >= next_check:
            chk = nws(); next_check = t + CHECK_MIN * 60; st["last_check"] = chk; st["last_check_ts"] = t
            log("check start=%s stop=%s qpf=%s alerts=%d" % (chk.get("start"), chk.get("stop"), chk.get("qpf_24h_max_mm"), len(chk.get("alerts", []))))
            if chk.get("start") and not st.get("active"):
                st.update(active=True, stopping=False, event="storm_" + now().strftime("%Y%m%dT%H") + "Z"); spawn(st["event"]); changed = True
            elif chk.get("stop") and st.get("active") and not st.get("stopping"):
                open(f"{LIVE}/STOP", "w").close(); st["stopping"] = True; log("stop requested; cycle loop ends after the current cycle")
            elif chk.get("start") and st.get("stopping"):
                st["stopping"] = False
                try: os.remove(f"{LIVE}/STOP")
                except FileNotFoundError: pass
                if child is None or child.poll() is not None: spawn(st["event"])
            wj(STATE, st)
        if st.get("active") and child is not None and child.poll() is not None:
            if st.get("stopping"):
                st.update(active=False, stopping=False); changed = True; log("storm ended"); wj(STATE, st)
            else:
                log("cycle loop exited rc", child.returncode, "- restarting in 60 s"); time.sleep(60); spawn(st["event"])
        if st.get("active") and changed:
            if publish(feed(st, chk, True, 0), False): last_pub = time.time(); st["last_pub_ts"] = last_pub; wj(STATE, st)
        if st.get("active"):
            S = rj(f"{LIVE}/latest_status.json", {})
            if S.get("event") == st.get("event") and S.get("cycle_utc") and S.get("cycle_utc") != st.get("pub_cycle"):
                if publish(feed(st, chk, True, 0), True): st["pub_cycle"] = S["cycle_utc"]; last_pub = time.time(); st["last_pub_ts"] = last_pub; wj(STATE, st)
        elif changed or time.time() - last_pub >= HEARTBEAT_H * 3600 or not last_pub:
            if publish(feed(st, chk, False, 0), False): last_pub = time.time(); st["last_pub_ts"] = last_pub; wj(STATE, st)
            else: last_pub = time.time() - HEARTBEAT_H * 3600 + 600
        wj(f"{LIVE}/stormwatch_heartbeat.json", dict(utc=iso(now()), active=bool(st.get("active")), event=st.get("event"), next_check_utc=iso(dt.datetime.fromtimestamp(next_check, UTC))))
        for _ in range(6):
            if stopping: break
            time.sleep(5)
    log("SIGTERM: stopping child, state kept for resume"); kill_child()
main()
