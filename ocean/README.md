# Ocean loading and earthquake analysis

Scripts in `ocean/scripts/` fetch public wave, tide, runoff, chemistry, microseism and earthquake series
and test them against past quakes near Los Angeles. Set `FH_ROOT` to the data pack root if you are not
running from a checkout that also holds the downloaded `ocean/` data directories (the default is two
levels above this scripts folder, i.e. the repository root).

Run from a Python environment with pandas, numpy, xarray, netCDF4, requests and matplotlib.
Suggested order: `fetch_*.sh` / `fetch_caloos.py`, then `build_series.py`, then the analysis scripts
listed below.

## Notes from the Dec 2026 storm analysis

Hypothesis (S J, https://x.com/qbitstream/status/2128219204365234465): *"A rush of freshwater into the ocean gives it more ability to dissolve things. I wonder how that affects the seabed / faults."* Context: LA storm Dec 1–2 2026 (main rain Dec 1 10 AM–7 PM PST; Long Beach burst Dec 1 9–11 PM PST). Parent claim being tested: a M5–6 LA quake was "likely in 36 h".
All times PST (UTC−8) unless marked UTC. Data end = box time of the run, **Dec 2 2026 ~1:15 PM PST (21:15Z)**; nothing exists yet for Dec 3–4. Never-invented-data rule: every number below is from files in this folder.

## Bottom line
* No M5–6 quake in the 100 km LA disc since the 36-h call. Largest since Dec 1 10 AM PST is M2.21 (5 km W of Hermosa Beach, Dec 2 7:41 AM PST). Largest since Nov 29 is M3.95 (Nov 28 8:09 PM PST). Largest event of the 60-day window is the **Nov 28 M5.01 (9:30 AM PST), 5 km SW of Manhattan Beach, with M4.5 and M4.02 aftershocks, i.e. 3 days BEFORE the storm** and so cannot be rain-caused.
* After the rain began: observed M≥2.0 count 2 vs 2.5 expected from a fitted Omori decay (Poisson p=1); M≥2.5: 0 vs 0.15. Background M≥1.5 rate 1.56/day before Nov 28. No rate change attributable to rain (only 0.9 d of post-rain data, so very low power).
* Freshwater plume physics argue against a seabed effect: observed plume is a thin surface lens (SCCWRP 3–5 m, Santa Monica Pier salinity −3.5 PSU, OC mooring at 20 m depth: salinity −0.05 PSU only). Dissolution effect on rock/seabed is chemical on year–millennium scales; a 5 m fresher lens changes bottom pressure by ~0.2 kPa, about 1% of the tidal bottom-pressure swing (LA tide range ~2 m ≈ 20 kPa) and ~10% of the 1–3.5 kPa wave bed pressure computed here. (The 0.2 kPa figure is a hand calculation, not coded.)
* Statistically: nothing survives multiple-comparison correction in the superposed-epoch analysis of 41 declustered M≥4 quakes (2005–2026) vs random controls (smallest BH q = 0.079, see below). Tide phase at quake origin is not special (Rayleigh M2 p=0.98, spring–neap p=0.72, tidal range rank p=0.40).
Verdict: **not supported; not falsified in a strict sense** (the storm is only 1 day old, small, and sub-sea fault stress is not measurable from this data). It is a reasonable "chemistry/ocean-loading as a trigger" idea but every quantified pathway is 1–3 orders of magnitude too small, and the one nominal signal below fails correction.

## Storm numbers (storm_summary.json, storm_chemistry_summary.json)
* Rain→discharge: 4 active USGS gauges (Sepulveda Dam / LA R, SGR above Whittier Narrows, Rio Hondo below WN, Santa Ana R @ Santa Ana): peaks 9,000 / 9,390 / 10,100 / 1,740 cfs; volumes 14.1 / 10.6 / 12.0 / 1.7 Mm³ = **~38 Mm³** so far (≈ small: below all 25 ranked storms since 1995 whose 5-day volume ranges 59–581 Mm³; Jan 2005 581, Dec 2010 213, Feb 2024 198). Prado Dam outflow (11074000) is not additive. The USGS river-mouth gauges (LA R Long Beach 11103000, Ballona, Dominguez etc.) are discontinued / not returned by NWIS → mouth discharge is *unmeasured*; upstream-of-mouth gauges overstate the arriving volume wherever dams/spreading grounds retain water, and miss the lower-basin local runoff (e.g. Compton Creek).
* Tide/surge (CO-OPS 6-min, LA 9410660 plus Santa Monica 9410840, La Jolla, San Diego, Santa Barbara): max surge 0.36 m at LA (Dec 1 8:54 PM PST), 0.34 m at Santa Monica (Dec 1 7:06 AM PST), 0.41 San Diego; pressure min 993.9 hPa (Dec 1 5:30 PM PST) → inverse-barometer 0.23 m; surge–IB correlation 0.91; max observed 2.13 m (99.7th pct since 2003; record 2.48 m was Oct 27 2026). Peak discharge occurred at predicted tide 0.2–1.2 m, i.e. mixed phases, none was a king-tide.
* Waves: CDIP 092 (476 m), 028 (387 m), 213 (71 m): Hs max 2.53 / 3.09 / 2.59 m at Dec 1 7–7:30 AM PST (median Hs prior two weeks 1.3–1.6 m). Near-bed orbital velocity (linear theory, 20 m depth) max 0.26–0.28 m/s; bed pressure rms max 3.1–3.5 kPa at 20 m (1.0–1.3 kPa at 66 m). A larger swell (Hs 3.3 m, Tp 20 s) occurred Nov 26 *before* the storm. Reflection/bimodality proxy and r1/r2 show no storm anomaly (indicative only; 3-point spectral moments, not full directional spectra).
* Microseisms (CI.RPV LHZ 1 Hz, Welch band powers, no response removal): secondary band tracks Hs (Spearman 0.49, Hs·Tp 0.55, Ub 0.54, 42,818 hours 2004–2026); primary tracks less (0.32–0.39). Large local spikes Nov 28 are the M5.0 sequence (masked in analysis).
* Chemistry in storm (CalOOS ERDDAP: SCCOOS Santa Monica Pier & Newport Pier shore stations, OC San mini-mooring, hourly means, **no QC flags applied**):
  * Santa Monica Pier surface salinity 33.65 → 30.12 (−3.5 PSU) at Dec 1 9 AM PST (rising Sepulveda/LA R discharge, before rain peak), recovered to ~33.3 by Dec 2; temp −0.6 °C; turbidity 25.7→42 NTU.
  * Newport Pier: salinity −0.06 only through data end (Dec 1 6 AM PST; **salinity and DO data stop Dec 1 14Z, before the main rain**), turbidity 0.3→3.4 NTU (Dec 2 7 AM PST); pH within 0.01.
  * OC mooring (20 m): salinity −0.05; pH 7.69–7.84 (swings ±0.07 consistent with internal tide/mixing, not freshwater), DO 1.8–3.8 mg/L, turbidity spikes to 95 NTU Dec 1 6 PM PST. Surface-plume freshwater did not reach 20 m.
  * Not obtained: Dec 2–3 satellite plume imagery (CoastWatch ERDDAP returned empty for the latest time slice; VIIRS daily products lag and the storm is cloud-covered). `imagery/` is empty.

## Past storms: what freshwater did to the nearshore (past_storm_chemistry_response.csv, plot 09)
Δ = minimum in window vs median of days −16..−7: Santa Monica Pier salinity (storm → Δ min, hours >0.5 PSU below base within 20 d): Dec 2010 −7.5 (513 h), Feb 2019 −5.5 (154 h), Jan 2008 −4.0 (56 h), Feb 2023 −3.0 (123 h), Jan 2023 −1.6 (67 h). Newport Pier: Feb 2024 −9.5 (221 h; 23.5 PSU), Feb 2023 −9.1 (356 h), Mar 2023 −5.5, Jan 2023 −4.6, Jan 2017 −1.7; Newport pH min Δ −0.02 to −0.16 (Feb 2023), DO −0.5 to −1.9 mg/L. So plume dilution at the shore lasts days–3 weeks after large storms; the Dec 2026 event (~38 Mm³, below every ranked storm) is at the small end (and incompletely observed). Plume-spread literature (SCCWRP Southern California Bight 2003/2008 storm plume surveys, Ahn et al. 2005; Warrick et al. 2007): plumes extend 5–30 km offshore, persist 3–10 days, 1–5 m thick surface layer, often detectable by SeaWiFS/MODIS ocean colour; I did not re-verify the numbers online this run, so treat as recalled, to be checked before citing.

## Long-term baselines and tide/wave/runoff state (baseline_stats_nearshore.csv, chem_by_tide_wave_storm_state_nearshore.csv, plot 10; PMEL CCE1/CCE2 offshore: chem_by_tide_and_wave_state_CCE.csv, plot 04)
Newport salinity 2013–2026 (112,760 h): mean 33.20, sd 1.04, p01 27.7, p99 34.1. Differences by tide phase or spring/neap are **tiny** (|z| ≲0.1 SD even where the day-block-bootstrap 95% CI excludes 0); wave-state and runoff-pulse effects are larger (e.g. runoff pulse: salinity z −0.45 to −0.63 at SMP/Newport/OC, OC pH +0.47, OC DO +0.81; big-wave tercile: OC pH −0.31, DO −0.1 to −0.5 z, which probably reflects wind/upwelling/season co-variation, not wave loading). No multiplicity correction on these descriptive CIs (≈150 cells; ~7 expected false hits at 95%).

## Superposed epoch around past quakes (quakes/superposed_epoch_results.csv, plots 03/03b, scripts/epoch_analysis.py)
41 declustered M≥4 events within ~100 km (2005–2026; 5 d/25 km declustering; plus 5 pre-2005 events not used for lack of buoy data), window −10..+2 days, vs 100 random control times (two-sample label permutation, 10,000×). Variables: tide/surge, predicted range, Hs, Tp, Ub, wave direction, reflection proxy, bed pressure, microseism primary/secondary, discharge, SST, pressure, wind-sea fraction, chemistry (SMP, Newport, OC) + joint scores (PCA PC1/PC2, Mahalanobis log D²: A local 2005+, B +microseism/reflection, C +chemistry 2014+). Family: 66 pre-event tests. Result: **0 of 66 pass BH or Bonferroni (min q = 0.079)**.
Nominal hits (raw p<0.05): joint score C (chem) pre10 p=0.002 (n=12), Newport pH pre3 −0.67 z (n=15, p=0.007), Newport DO (n=18), OC pH (n=9), SMP temp, SST (+0.34 z, n=41, p=0.009), cosMWD. Fragility (quakes/leave_one_out_pre10.json): Newport pH is driven by a single event (Nov 3 2023, z −3.2; dropping it p=0.20), SST and SMP temp lose significance dropping Nov 28 2026; the joint-C hit has 4 of 12 events inside the Jan–Feb 2024 wet period (not independent), p stays <0.02 on leave-one-out but q=0.079 and the score also includes in-sample fitted weights. Interpret as hypothesis-generating at best.
Chemistry-subset sample sizes are 7–29 events; pre-event variables are seasonal-anomaly (day-of-year) z-scores.
Other quake-loading tests: tide phase at origin n=41 (above); Ide-style rank test p=0.40.

## Literature (not re-verified online in this run; check before quoting)
Ide, Yabe & Tanaka 2016 Nature Geoscience (the very largest earthquakes start preferentially near peak tidal stress; tidal stress ~1–10 kPa); Cochran, Vidale & Tanaka 2004 Science (tidal triggering of shallow thrust events, ~1 kPa); Johnson et al. 2017 Science (groundwater loading modulates San Andreas-system seismicity); Bettinelli et al. 2008 EPSL (Himalayan seasonal hydrologic loading); Stein 1999 Nature / King et al. 1994 BSSA (Coulomb stress; ~0.01–0.1 MPa triggers). All cited from memory, not re-checked online in this run; verify before quoting. Takeaway: statistically marginal modulation of rates by kPa-scale loads is claimed in some tectonic settings, never as a forecast for an individual M5–6 event, and I know of no published case for fresh-plume dissolution acting on a fault at depth.

## Data gaps and caveats
* River-mouth gauges missing (see above); Dec 2–3 imagery not found; Newport salinity/DO stop at Dec 1 14Z; CalOOS chemistry has no QC flags applied; sensors differ in depth/type (SMP surface pier, Newport SeaFET external pH, OC 20 m).
* No seafloor pressure sensor near LA (the DART 46411 file I pulled is not near LA; OOI/MARS not in the LA bight) → wave loading is from CDIP spectra via linear theory, not measured; CDIP depths 71–477 m are not at the plume.
* Directional reflection metrics are proxies from r1/r2 only.
* Microseisms are uncorrected counts from RPV.
* Quakes within the plume area are only located to ±1–3 km; epoch analysis has low power (n≈41, ~10-day windows, autocorrelated predictors).
* ComCat last event in the 100 km disc: Dec 2 7:41 AM PST. Re-pull on Dec 4+ needed to close the 36-h window.

## What a better test needs
Preregistered variable/window; full QC'd Newport/SMP/OC/LA Sanitation + OC San outfall data; LA County DPW mouth gauges; DART/OBP or bottom-pressure sensors near the shelf; ETAS-declustered M≥2.5 catalogue (statistical power); fault-resolved Coulomb stress (tide + wave + plume load) in the Newport–Inglewood/Palos Verdes fault geometry; Dec 2–3 ocean-colour image; repeat for ≥10 storms with ≥1 prior-storm quake series.

## Files
plots/01_storm_stacked_timeline.png · 02_wave_loading_reflection_storm.png · 03_superposed_epoch_all_variables.png · 03b_epoch_zheatmap.png · 04_chem_by_tide_wave_state_CCE.png · 05_tide_phase_at_quake_origin.png · 06_quake_timeline_recent.png · 07_microseism_vs_waves.png · 08_storm_chemistry.png · 09_past_storms_chem_response.png · 10_nearshore_chem_by_tide_wave_storm_state.png
Data: tides/ waves/ runoff/ chem/ micro/ quakes/ series_hourly_master.csv · scripts/ (`.venvocean` rebuildable; run order: fetch_*, build_series.py, storm_analysis.py, past_storms.py, chem_baseline.py, chem_storms.py, tide_phase_test.py, quake_rate.py, micro_vs_waves.py, epoch_analysis.py).
