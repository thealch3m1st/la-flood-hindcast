# Media-report scorecard v3 (aggregate only)

Third-party posts and media are not in this repository. This page gives only counts and rates for the Dec 1–2, 2026 LA County storm.

- The media list grew from 201 to 242 rows. 41 rows are new: 15 high, 13 med and 9 low location confidence, and 4 that could not be placed. 11 rows that were unplaced in v2 now have a low-confidence location.
- Each row is tagged with the kind of evidence it shows: `flood` (overland street or freeway water), `shallow` (wet or ponded, under about 5 cm), `channel` (river or storm-drain flow), `basin` (a designed detention basin), `coastal`.
- Only `flood` rows count toward the overland hit rate. `la/score_media_v3.py` applies the same hit rule as the earlier scorecard. A hit means ≥0.10 m in the report radius by report time + 30 min. Freeway cells are used for freeway reports, and `high` rows need any wet cell while `med` and `low` rows need ≥1 % of cells wet.
- The scoring script reproduces the earlier v2 result exactly: 76 of 86 hits, weighted rate 0.886, for `la_t2_p50_mrms_bw`.

Hit rates for `flood` rows (n = 115 scored; 86 old, 20 new, 9 newly placed):

| run | all | old (v2) | new | new + newly placed |
|---|---|---|---|---|
| p0 backwater (best) | 0.91 | 0.94 | 0.80 (16/20) | 0.83 (24/29) |
| p50 backwater | 0.86 | 0.88 | 0.80 (16/20) | 0.79 (23/29) |
| p50 no backwater | 0.70 | 0.67 | 0.75 (15/20) | 0.76 (22/29) |

Caveats:

- The hit rule is lenient: a `high` report counts as a hit if any 10 m cell in its radius is wet, and the radius includes DEM pits and small basins. Only 33 % of `flood` rows (20 % of new ones) have ≥10 % of their radius cells wet by report time in the best run.
- Many new rows share a location (Sherman Way/Lankershim, the 710 corridor, Polliwog Park), so they are not independent samples.
- Observed depth is known for few rows (23 timed `flood` rows in the best run). Rank correlation with simulated depth is not positive, so the sample is too small to say anything about depth skill.
- Reports are a biased sample, because they cluster where people film.

Where the new reports disagree with the best run:

- Tujunga Ave corridor (Sun Valley and North Hollywood): three reports describe street flooding (one cites 2–3 ft from dispatch). The simulated maximum depth within 200–800 m of them is only about 0.1–0.5 m.
- One South LA report was timed ≥7 h before the simulated first 10 cm.
- One early-morning transit detour on Sherman Way has under 1 % of its radius wet at report time, though the sim wets the area later.
- 1 km tiles with ≥0.05 km² simulated deeper than 0.5 m and no report within 1.5 km are concentrated in east Long Beach (shoreline and wetland-adjacent), Hawthorne, and flood-control basins.

Aggregate numbers are in `media_scorecard_v3_aggregate.json`.
