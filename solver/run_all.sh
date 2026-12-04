#!/bin/bash
# runs INSIDE local/flood-hindcast-solver; order: small domain first
cd /data
run(){ d=$1; t=$2; p=$3; r=$4; o=runs/${d}_t${t}_p$(python -c "print(int($p*100))")_${r}
  [ -f $o/run.json ] && { echo "skip $o"; return; }
  mkdir -p $o; echo "=== $o start $(date -u +%FT%TZ)"; python /opt/flood/code/swe_inertial.py --domain $d --tier $t --pump $p --rain $r --out $o > $o/log.txt 2>&1; echo "=== $o end $(date -u +%FT%TZ) rc=$?"; tail -1 $o/log.txt | cut -c1-300; }
# priority order: headline scenarios first, then pump/tier sweep
for d in bell nlb; do run $d 2 0.5 mrms; done
run bell 1 0.5 mrms
run bell 2 0 mrms
run nlb 1 0.5 mrms
run bell 2 1 mrms
run_la(){ bw=$1; o=runs/la_t2_p50_mrms_$( [ $bw = 1 ] && echo bw || echo nobw )
  [ -f $o/run.json ] && { echo "skip $o"; return; }
  mkdir -p $o; echo "=== $o start $(date -u +%FT%TZ)"; python /data/la/swe_la.py --backwater $bw --out $o > $o/log.txt 2>&1; echo "=== $o end $(date -u +%FT%TZ) rc=$?"; tail -1 $o/log.txt | cut -c1-300; }
run_la 1
run_la 0
run bell 1 0 mrms
run bell 1 1 mrms
run bell 0 0 mrms
# LA-wide, same as la_t2_p50_mrms_bw except global freeway pump fraction 0.
# swe_la.py --pump is a single global rate on every freeway cell (masks bit 2);
# there is no per-corridor pump control, so 710-corridor pumps-off is global --pump 0.
run_la_p0(){ o=runs/la_t2_p0_mrms_bw
  [ -f $o/run.json ] && { echo "skip $o"; return; }
  mkdir -p $o; echo "=== $o start $(date -u +%FT%TZ)"; python /data/la/swe_la.py --backwater 1 --pump 0 --hours 26.0 --alpha 0.7 --dtmax 5.0 --out $o > $o/log.txt 2>&1; echo "=== $o end $(date -u +%FT%TZ) rc=$?"; tail -1 $o/log.txt | cut -c1-300; }
run_la_p0
# ---- v2 (Dec 3): inputs_v2 = main-stem-only channel width overrides + spurious DEM pits filled + corridor pump map;
# --deep-cap 8 lumps water >8 m deep in real reservoirs/quarries (speed; counted in the mass balance).
run_la_v2(){ o=runs/$1; shift
  [ -f $o/run.json ] && { echo "skip $o"; return; }
  mkdir -p $o; echo "=== $o start $(date -u +%FT%TZ)"; python /data/la/swe_la.py --inputs inputs_v2 --backwater 1 --hours 26.0 --alpha 0.7 --dtmax 5.0 --deep-cap 8 "$@" --out $o > $o/log.txt 2>&1; echo "=== $o end $(date -u +%FT%TZ) rc=$?"; tail -1 $o/log.txt | cut -c1-300; }
run_la_v2 la_v2_t2_p50_710p0_mrms_bw --pump 0.5 --pump-710 0
run_la_v2 la_v2c_t2_p50_710p0_mrms_bw --pump 0.5 --pump-710 0 --fr-chan 1.5 --ia-mm 10
run_la_v2 la_v2c_t2_p50_mrms_bw --pump 0.5 --fr-chan 1.5 --ia-mm 10
echo ALL_DONE
