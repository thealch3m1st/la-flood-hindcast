# LA-wide hindcast runs (Dec 1–2, 2026)

Two finished 10 m LA-basin runs of the local-inertial solver, forced with MRMS rain, drain tier 2, and a global freeway pump fraction of 50 percent:

- `la_t2_p50_mrms_bw` — channel backwater on. 36 / 45 report-point hits. 33.21 km² at or above 30 cm.
- `la_t2_p50_mrms_nobw` — channel backwater off. 27 / 45 hits. 26.67 km² at or above 30 cm.

Almost all of the skill difference is on the lower I-710. With backwater, Long Beach Blvd is about 0.9–1.3 m deep; without it, the same cells fall under 10 cm. Florence Ave in Bell Gardens drops from 0.53 m to 0.16 m. Inland sites (Sepulveda Basin, Tujunga Ave in North Hollywood, downtown) barely change. The comparison is in `la_backwater_comparison.json`.

`swe_la.py --pump` is a single global rate on every freeway cell, not a per-corridor control. A pumps-off companion (`la_t2_p0_mrms_bw`, backwater on, pump 0) was queued after these two finished.

## DEM pit artifacts

The raw cell maximum of 58.8 m at 33.74446, −118.31944 (Rancho Palos Verdes, under 4465 Miraleste Drive) is a three-cell DEM hole, not a lake or street flood. Other deep peaks in Diamond Bar, Sylmar, and along West Fork Red Box Road look like similar pits or steep-canyon cells. The 2D and 3D Pages viewers mark these sites and use a 0.05–2+ m log color scale, so the pits saturate rather than stretching the map to 58 m.

Scorecards, summaries, and comparison tables in this folder are the source for the GitHub Pages map. Raster water and figures live under `docs/`.
