#!/usr/bin/env bash
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)}"
mkdir -p "$ROOT/ocean/tides/long"
cd "$ROOT/ocean/tides/long"
B="https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
for s in 9410660; do for y in $(seq 2003 2026); do
 e=${y}1231; [ $y = 2026 ] && e=20261206
 curl -s -m 90 "$B?begin_date=${y}0101&end_date=$e&station=$s&product=hourly_height&datum=MLLW&time_zone=gmt&units=metric&format=csv" -o ${s}_wl_$y.csv
 curl -s -m 90 "$B?begin_date=${y}0101&end_date=$e&station=$s&product=predictions&interval=h&datum=MLLW&time_zone=gmt&units=metric&format=csv" -o ${s}_pred_$y.csv
 echo "$s $y wl=$(wc -l < ${s}_wl_$y.csv) pred=$(wc -l < ${s}_pred_$y.csv)"
done; done
