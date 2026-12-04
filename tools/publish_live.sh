#!/bin/bash
# Publish the newest live-forecast bundle to the Pages site.
# Usage: <command that prints the live bundle .tgz on stdout> | tools/publish_live.sh
# The bundle holds only derived model output (alerts.json, status.json, maxdepth.png), no media or host details.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
D=docs/live/data; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/b.tgz"; [ -s "$tmp/b.tgz" ] || { echo "empty bundle"; exit 1; }
tar -xzf "$tmp/b.tgz" -C "$tmp" alerts.json status.json maxdepth.png
python3 - "$tmp/status.json" <<'PY'
import json,sys; s=json.load(open(sys.argv[1])); assert "cycle_utc" in s; print("cycle",s["cycle_local"],s.get("mode"))
PY
mkdir -p "$D"; cp "$tmp"/alerts.json "$tmp"/status.json "$tmp"/maxdepth.png "$D"/
bash tools/scan_secrets.sh
git add docs/live
if git diff --cached --quiet; then echo "no change"; exit 0; fi
C=$(python3 -c 'import json;print(json.load(open("docs/live/data/status.json"))["cycle_local"])')
git commit -q -m "Live forecast update: cycle $C" && git push -q origin HEAD && git log --oneline -1
