#!/usr/bin/env bash
set -euo pipefail
ROOT="${FH_ROOT:-$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)}"
mkdir -p "$ROOT/ocean/waves"
cd "$ROOT/ocean/waves"
mkdir -p hist
for s in 46222 46221 46025 46253; do for y in $(seq 2000 2025); do
 f=hist/${s}_$y.txt.gz
 curl -s -m 60 -o $f "https://www.ndbc.noaa.gov/data/historical/stdmet/${s}h$y.txt.gz"
 if ! gzip -t $f 2>/dev/null; then rm -f $f; fi
done; echo "$s: $(ls hist/${s}_* 2>/dev/null | wc -l) years"; done
# 2026 monthly + realtime
for s in 46222 46221 46025 46253; do for m in Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov; do
 curl -s -m 40 -o hist/${s}_2026_$m.txt "https://www.ndbc.noaa.gov/data/stdmet/$m/$s.txt"
 grep -q '^#YY\|^YY\|^20' hist/${s}_2026_$m.txt || rm -f hist/${s}_2026_$m.txt
done; done
echo finished
