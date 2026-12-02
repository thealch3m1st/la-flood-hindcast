#!/usr/bin/env bash
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)}"
mkdir -p "$ROOT/ocean/runoff"
cd "$ROOT/ocean/runoff"
for s in 11103000 11098500 11097500 11088000 11087500 11078000 11103500 11102750 11074000 11078100 11090700 11087020 11102300 11092450 11075600; do
  curl -s -m 120 "https://waterservices.usgs.gov/nwis/dv/?format=rdb&sites=$s&parameterCd=00060&statCd=00003&startDt=1995-01-01&endDt=2026-12-03&siteStatus=all" -o dv_$s.rdb
  echo "dv $s $(grep -vc '^#' dv_$s.rdb) $(grep -v '^#' dv_$s.rdb | tail -1 | cut -f3,4)"
  curl -s -m 120 "https://waterservices.usgs.gov/nwis/iv/?format=rdb&sites=$s&parameterCd=00060&startDt=2026-11-25T00:00-08:00&endDt=2026-12-03T00:00-08:00" -o iv_$s.rdb
  echo "iv $s $(grep -vc '^#' iv_$s.rdb) $(grep -v '^#' iv_$s.rdb | tail -1 | cut -f3,4)"
done
