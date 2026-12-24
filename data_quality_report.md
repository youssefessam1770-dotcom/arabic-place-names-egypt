# Data Quality Report — Project 12: Arabic Place Names of Egypt

Generated: `2026-12-23T16:39:47Z`

## 1. Executive Summary

- **Total rejected records (tracked with reasons, never silently dropped):** 2,765
- **Duplicate records resolved:** 9
- **Total logged cleaning operations:** 14

## 2. Missing-Value Policies

| Column | Policy | Rationale |
| --- | --- | --- |
| `arabic_name` | Reject from published gazetteer if missing | Project requirement: every published place must have at least one Arabic name |
| `english_name` | Reject from published gazetteer if missing | Project requirement: every published place must have at least one English name |
| `latitude` / `longitude` | Reject if null, non-numeric, or outside Egypt bounding box (`21.7–31.85°N`, `24.5–37.1°E`) | Geographic integrity requirement; never invent missing coordinates |
| `population` | Convert GeoNames sentinel `0` and invalid values to `NaN` and flag | Prevents misleading mean/median statistics caused by unknown population encoded as zero |
| `governorate` | Infer from `admin1_code` (GeoNames) or canonical alias lookup; mark `Unknown` if unresolved | Preserves valid places while clearly surfacing administrative gaps |
| `telephone_code` | Leave `null` when unavailable from Wikipedia | Only major cities/towns have published Wikipedia area codes; imputation would fabricate data |

## 3. Missing Values BEFORE Cleaning — GeoNames Populated Places

| column | total_rows | missing_count | non_missing_count | missing_pct | unique_non_null | dtype |
| --- | --- | --- | --- | --- | --- | --- |
| english_name | 12087 | 0 | 12087 | 0.0 | 10418 | str |
| arabic_name | 12087 | 2764 | 9323 | 22.87 | 7941 | str |
| governorate | 12087 | 22 | 12065 | 0.18 | 27 | str |
| latitude_num | 12087 | 0 | 12087 | 0.0 | 10789 | float64 |
| longitude_num | 12087 | 0 | 12087 | 0.0 | 10678 | float64 |
| population_num | 12087 | 0 | 12087 | 0.0 | 260 | int64 |
| alt_name_count | 12087 | 0 | 12087 | 0.0 | 35 | int64 |

## 4. Missing Values BEFORE Cleaning — Wikipedia Cities & Towns

| column | total_rows | missing_count | non_missing_count | missing_pct | unique_non_null | dtype |
| --- | --- | --- | --- | --- | --- | --- |
| english_name | 33 | 0 | 33 | 0.0 | 33 | str |
| arabic_name | 33 | 0 | 33 | 0.0 | 33 | str |
| governorate | 33 | 0 | 33 | 0.0 | 25 | str |
| telephone_code | 33 | 4 | 29 | 12.12 | 23 | str |
| population_num | 33 | 0 | 33 | 0.0 | 33 | int64 |

## 5. Missing Values AFTER Cleaning — Published Gazetteer (`egypt_gazetteer.csv`)

| column | total_rows | missing_count | non_missing_count | missing_pct | unique_non_null | dtype |
| --- | --- | --- | --- | --- | --- | --- |
| english_name | 9322 | 0 | 9322 | 0.0 | 7961 | str |
| arabic_name | 9322 | 0 | 9322 | 0.0 | 7942 | str |
| governorate | 9322 | 0 | 9322 | 0.0 | 27 | str |
| population | 9322 | 9103 | 219 | 97.65 | 218 | Int64 |
| telephone_code | 9322 | 9293 | 29 | 99.69 | 23 | str |
| latitude | 9322 | 0 | 9322 | 0.0 | 9039 | float64 |
| longitude | 9322 | 0 | 9322 | 0.0 | 9093 | float64 |
| osm_id | 9322 | 9291 | 31 | 99.67 | 31 | str |
| match_status | 9322 | 0 | 9322 | 0.0 | 3 | str |

## 6. Numeric Quality Check — `population` Before vs After Cleaning

| Metric | Before Cleaning (GeoNames Raw `population`) | After Cleaning (Published `population`) |
| --- | --- | --- |
| Non-null Count | 12,087 | 219 |
| Missing / Null | 0 | 9,103 |
| Zeros (Sentinel) | 11,823 | 0 |
| Negatives | 0 | 0 |
| Min | 0.0 | 450.0 |
| Median | 0.0 | 68901.0 |
| Mean | 3951.89 | 207951.01 |
| Max | 9606916.0 | 10000000.0 |

## 7. Rejected Records Breakdown

| reject_reason | count |
| --- | --- |
| missing_arabic_name_for_publish | 2755 |
| coordinates_outside_egypt_bounds | 1 |
| near_duplicate_same_gov_within_0.5km_of_362396 | 1 |
| near_duplicate_same_gov_within_0.5km_of_358109 | 1 |
| near_duplicate_same_gov_within_0.5km_of_354217 | 1 |
| near_duplicate_same_gov_within_0.5km_of_358778 | 1 |
| near_duplicate_same_gov_within_0.5km_of_419712 | 1 |
| near_duplicate_same_gov_within_0.5km_of_361241 | 1 |
| near_duplicate_same_gov_within_0.5km_of_10645322 | 1 |
| near_duplicate_same_gov_within_0.5km_of_354795 | 1 |
| near_duplicate_same_gov_within_0.5km_of_357298 | 1 |

## 8. Spatial Boundary Audit (`reports/coordinates_outside_governorate.csv`)

- **362** published GeoNames records have coordinates falling outside their assigned GeoNames `admin1_code` polygon in `egypt_governorates.geojson` (Natural Earth 1:10m boundaries).
- **213 (58.8%)** lie within ~5 km of the assigned governorate border (Nile Delta/Valley boundary simplification edge cases, e.g., Sharqia/Ismailia, Gharbia/Kafr El Sheikh, Luxor/Qena).
- **20 (5.5%)** fall outside all land polygons along coastlines/lakes (e.g., 16 in Port Said along Lake Manzala/Mediterranean).
- **28 (7.7%)** lie > 20 km from their assigned governorate (upstream GeoNames `admin1_code` anomalies, e.g., `EG_01990` `Al Hajayizah`).
- **Policy:** Records are preserved unchanged (never deleted or overwritten) and documented transparently in `reports/coordinates_outside_governorate.csv`.

## 9. Cleaning Changelog Summary

| step | source | column | action | rows_affected |
| --- | --- | --- | --- | --- |
| 1 | geonames | all | input_snapshot | 12087 |
| 2 | geonames | governorate | canonicalize_governorate | 12065 |
| 3 | geonames | governorate | spatial_governorate_fallback | 20 |
| 4 | geonames | latitude/longitude | reject_outside_egypt | 1 |
| 5 | geonames | population | sentinel_zero_and_outlier_to_null | 11822 |
| 6 | geonames | arabic_name/english_name | normalize_names | 12086 |
| 7 | wikipedia | all | input_snapshot | 33 |
| 8 | wikipedia | governorate | canonicalize_governorate | 33 |
| 9 | wikipedia | telephone_code | standardize_format | 29 |
| 10 | nominatim | all | input_snapshot | 38 |
| 11 | nominatim | coordinates | filter_valid_egypt_candidates | 36 |
| 12 | geonames | english_name_norm+governorate+coords | drop_spatial_near_duplicates | 9 |
| 13 | integration | arabic_name | reject_missing_arabic_name | 2755 |
| 14 | integration | all | multi_source_integration | 9322 |
