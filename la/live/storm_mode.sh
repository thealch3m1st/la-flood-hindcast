#!/bin/bash
# Storm mode for the LA flood model. Run on the GPU host; everything runs in containers.
#   storm_mode.sh check            -> one JSON line from NWS (start/stop booleans); changes nothing
#   storm_mode.sh start [EVENT]    -> start hourly live cycles (container flood-live)
#   storm_mode.sh stop             -> stop live cycles
#   storm_mode.sh status           -> container state + latest cycle summary
#   storm_mode.sh auto             -> check, then start or stop as needed (what a scheduled routine runs)
#   storm_mode.sh watch-start     -> start the unattended watcher (container flood-stormwatch, restart unless-stopped): NWS check every 30 min,
#                                    starts/stops live cycles itself, publishes docs/live/alerts.json to the public Pages repo
#   storm_mode.sh watch-stop | watch-status | watch-check (one check now, no changes)
#   storm_mode.sh replay T1,T2,... [EVENT] -> replay a past storm as if live (cycle times UTC ISO; FH_REPLAY_T0 sets event start)
set -euo pipefail
ROOT="${FH_ROOT:-$HOME/flood-hindcast}"
IMG="${FH_LIVE_IMAGE:-local/flood-hindcast-livegpu:20261203}"
NAME=flood-live
U="$(id -u):$(id -g)"
run(){ docker run --rm -v "$ROOT":/data --user "$U" -e HOME=/tmp -w /data/la/live "$IMG" python -u "$@" 2>/dev/null | grep '^{'; }
running(){ [ "$(docker inspect -f '{{.State.Running}}' $NAME 2>/dev/null || echo false)" = "true" ]; }
case "${1:-status}" in
  check) run nws_check.py ;;
  start)
    if running; then echo "already running"; exit 0; fi
    docker rm -f $NAME >/dev/null 2>&1 || true; mkdir -p "$ROOT/live"; rm -f "$ROOT/live/STOP"
    EV=(); [ -n "${2:-}" ] && EV=(--event "$2")
    docker run -d --name $NAME --restart unless-stopped --gpus all -v "$ROOT":/data --user "$U" -e HOME=/tmp -e TORCHINDUCTOR_CACHE_DIR=/data/.inductor \
      -w /data/la/live "$IMG" python -u cycle.py --mode live "${EV[@]}" > /dev/null
    echo "started $NAME" ;;
  stop)
    touch "$ROOT/live/STOP"; docker update --restart no $NAME >/dev/null 2>&1 || true
    docker stop -t 600 $NAME >/dev/null 2>&1 || true; docker rm $NAME >/dev/null 2>&1 || true; echo "stopped $NAME" ;;
  status)
    if running; then echo "live: running"; else echo "live: stopped"; fi
    if [ -f "$ROOT/live/latest_status.json" ]; then python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print(json.dumps({k:s.get(k) for k in ["event","mode","cycle_local","counts","weights","wall_s"]}))' "$ROOT/live/latest_status.json"; fi ;;
  auto)
    J=$(run nws_check.py); echo "$J"
    if echo "$J" | grep -q '"start": true'; then running || "$0" start
    elif echo "$J" | grep -q '"stop": true'; then if running; then "$0" stop; fi; fi ;;
  replay)
    T="${2:?cycle times}"; EV="${3:-replay_$(echo "$T" | cut -c1-10 | tr -d -)}"
    docker run --rm --name flood-live-replay --gpus all -v "$ROOT":/data --user "$U" -e HOME=/tmp -e TORCHINDUCTOR_CACHE_DIR=/data/.inductor \
      -w /data/la/live "$IMG" python -u cycle.py --mode replay --event "$EV" --times "$T" ${FH_REPLAY_T0:+--t0 $FH_REPLAY_T0} ;;
  watch-start)
    docker rm -f flood-stormwatch >/dev/null 2>&1 || true; mkdir -p "$ROOT/live" "$ROOT/stormwatch/keys"
    docker run -d --init --name flood-stormwatch --restart unless-stopped --gpus all -v "$ROOT":/data --user "$U" -e HOME=/tmp -e TORCHINDUCTOR_CACHE_DIR=/data/.inductor \
      -w /data/la/live "$IMG" python -u stormwatch.py >/dev/null; echo "started flood-stormwatch" ;;
  watch-stop) docker update --restart no flood-stormwatch >/dev/null 2>&1 || true; docker stop -t 120 flood-stormwatch >/dev/null 2>&1 || true; docker rm flood-stormwatch >/dev/null 2>&1 || true; echo "stopped flood-stormwatch (state kept)" ;;
  watch-status) docker ps -a --filter name=flood-stormwatch --format '{{.Names}} {{.Status}}'; cat "$ROOT/live/stormwatch_heartbeat.json" 2>/dev/null; echo; cat "$ROOT/live/stormwatch_state.json" 2>/dev/null | head -c 600; echo ;;
  watch-check) run nws_check.py ;;
  *) sed -n 2,14p "$0"; exit 2 ;;
esac
