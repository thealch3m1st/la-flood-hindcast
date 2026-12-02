#!/bin/bash
# runs INSIDE local/flood-hindcast-solver; order: small domain first
cd /data
run(){ d=$1; t=$2; p=$3; r=$4; o=runs/${d}_t${t}_p$(python -c "print(int($p*100))")_${r}
  [ -f $o/run.json ] && { echo "skip $o"; return; }
  mkdir -p $o; echo "=== $o start $(date -u +%FT%TZ)"; python /opt/flood/code/swe_inertial.py --domain $d --tier $t --pump $p --rain $r --out $o > $o/log.txt 2>&1; echo "=== $o end $(date -u +%FT%TZ) rc=$?"; tail -1 $o/log.txt | cut -c1-300; }
# priority order: headline scenarios first, then pump/tier sweep
for d in bell nlb; do run $d 2 0.5 mrms; done
for d in bell nlb; do run $d 1 0.5 mrms; done
for p in 0 1; do run bell 2 $p mrms; done
for p in 0 1; do run bell 1 $p mrms; done
run bell 0 0 mrms
echo ALL_DONE
