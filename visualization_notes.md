# Visualization Notes — Project 12: Arabic Place Names of Egypt

Generated: `2026-12-23T16:39:50Z`

All six mandatory figures are generated automatically using `pandas` plotting APIs and `matplotlib` from actual pipeline outputs (no pie charts, no synthetic values).

## Figure 1 — `01_arabic_name_parts.png`
**Most Common Arabic Name Parts (Horizontal Bar Chart)**
- Top 5 recurring Arabic name tokens (stopwords excluded): `عزبه` (4,850), `ابو` (640), `كفر` (604), `عبد` (281), `قريه` (235).
- Linguistic insight: Rural settlement prefixes such as `عزبه` (estate/hamlet), `كفر` (village), `نجع` (hamlet), `منشيه` (planned settlement), and `كوم` (mound) dominate Egyptian toponymy — reflecting centuries of Nile Delta and Upper Egypt agrarian settlement history.

## Figure 2 — `02_places_per_governorate.png`
**Published Places per Governorate (Sorted Bar Chart)**
- Highest place counts: Sharqia (1,728), Beheira (1,575), Kafr El Sheikh (1,139).
- Lowest place counts: Aswan (25), South Sinai (10), Suez (9).
- Geographic insight: Nile Delta agricultural governorates (large clusters of villages and hamlets) hold dramatically higher settlement density than arid frontier/desert governorates such as South Sinai, New Valley, and Red Sea.

## Figure 3 — `03_matched_distance_histogram.png`
**Geographic Distance Between Matched Places (Histogram)**
- Median distance = **0.60 km**, mean = **1.00 km**, **31/31** pairs fall strictly under the 5 km confirmation rule.
- The dashed vertical reference line marks the mandatory `< 5 km` confirmation rule separating reliable co-located city matches from potentially ambiguous namesakes.

## Figure 4 — `04_missing_before_after.png`
**Missing-Value Share Before vs After Cleaning (Horizontal Grouped Bars)**
- Published `arabic_name`, `english_name`, `latitude`, and `longitude` reach **0.0% missing** after enforcing the publish quality gate (records lacking Arabic names are preserved in `data/rejected/rejected_records.csv` rather than silently dropped).
- `population (>0)` reflects honest null conversion of GeoNames sentinel zeros rather than hiding missingness behind fake `0` values.
- `telephone_code` and `osm_id` enrichments come specifically from Wikipedia and Nominatim, so village-only GeoNames rows naturally retain `null`.

## Figure 5 — `05_population_before_after.png`
**Population Distribution Before vs After Cleaning (Log-Scale Histograms)**
- Before cleaning: **11,823** GeoNames populated places stored `0` as a sentinel for unknown population, creating a massive artificial spike at `log10(0 + 1) = 0`.
- After cleaning: sentinel zeros are converted to `NaN` and Wikipedia's updated city estimates are integrated; remaining valid positive populations span median **68,901** up to max **10,000,000**.

## Figure 6 — `06_match_status_bar.png`
**Wikipedia ↔ GeoNames Record Linkage Outcomes (Bar Chart)**
- Candidate pairs by status: `{'pending_review': 45, 'confirmed_candidate': 32, 'rejected_candidate': 16, 'auto_accepted_candidate': 2}`.
- Demonstrates transparent linkage: confirmed and auto-accepted links are integrated, while any ambiguous or distant matches remain segregated for human review.
