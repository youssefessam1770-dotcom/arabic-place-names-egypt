# Integration & Record Linkage Report — Project 12: Arabic Place Names of Egypt

Generated: `2026-12-23T16:39:47Z`

## 1. Merge Strategy & Cardinality Control

| Stage / Table | Row Count | Notes |
| --- | --- | --- |
| GeoNames cleaned (`feature_class=P`) | 12,077 | Primary spatial backbone |
| Wikipedia cleaned | 33 | Major Egyptian cities with population & area codes |
| Nominatim best candidates (1 per Wikipedia place) | 31 | OSM coordinates and `osm_type:osm_id` |
| Selected 1:1 Wikipedia ↔ GeoNames matches | 33 | Strictly 1:1 (`is_selected_match = True`) |
| Unselected candidate pairs (incl. pending/rejected/unselected confirmed) | 62 | Retained in `place_match_review.csv`, never silently merged |
| Wikipedia + Nominatim-only additions | 0 | Valid Egypt coords + Arabic & English names |
| Rejected at publish gate (no Arabic name) | 2,755 | Logged in `data/rejected/rejected_records.csv` |
| **Final `egypt_gazetteer.csv`** | **9,322** | One row per unique place |
| **Final `place_alternate_names.csv`** | **50,419** | One row per unique `(place_id, alternate_name)` |

### Cardinality Verification
- **Expected cardinality:** 1:1 (left join on validated unique source IDs)
- **Duplicate `geonames_source_id` after merge:** 0
- **Duplicate `wiki_source_id` after merge:** 0
- **Many-to-many row multiplication detected:** `False`

## 2. Candidate-Level Classification vs Selected 1:1 Matches

### 2.1 All Evaluated Candidates (`place_match_review.csv` — 95 rows)

| Candidate Status (`candidate_status`) | Candidate Pairs |
| --- | --- |
| `pending_review` | 45 |
| `confirmed_candidate` | 32 |
| `rejected_candidate` | 16 |
| `auto_accepted_candidate` | 2 |

- Total `confirmed_candidate` pairs (all satisfy `< 5.0 km` & similarity ≥ 80): **32**
- Unselected `confirmed_candidate` pairs (superseded by a higher-ranked 1:1 match): **1**
- Candidate rows flagged `pending_human_review`: **45**
- Candidate rows flagged `rejected_candidate`: **16**

### 2.2 Selected 1:1 Matches Integrated (33 unique Wikipedia cities)

| Selected Source Classification | Selected Matches |
| --- | --- |
| `confirmed_candidate` | 31 |
| `auto_accepted_candidate` | 2 |

- Selected matches geographically confirmed (`distance_km < 5.0 km`): **31**

### 2.3 Why `confirmed_candidate` Count (32) Exceeds Selected Geo-Confirmed Matches (31)

For **New Cairo** (`WIKI_0018`, Cairo governorate), two GeoNames records independently satisfied the `< 5 km` and similarity ≥ 80 rules:
- **Rank 1 (`7799991`, `New Cairo` / `القاهرة الجديدة`, gov `Cairo`)**: similarity `100.0`, distance `0.601 km` → **`selected_match`** (`is_selected_match=True`).
- **Rank 2 (`8134081`, `Al Qahirah al Jadidah` / `القاهرة الجديدة`, gov `Unknown`)**: similarity `97.0`, distance `3.404 km` → **`confirmed_candidate`** (`selection_status=unselected_confirmed_candidate`, `is_selected_match=False`). Not selected under the 1:1 linkage rule because Rank 1 is closer to the OSM centroid, has an exact English name match, and has a valid `Cairo` governorate code.

## 3. Published Gazetteer Composition by `match_status`

| Match Status | Published Places |
| --- | --- |
| `geonames_only` | 9,289 |
| `confirmed_match` | 31 |
| `auto_accepted` | 2 |

## 4. Source Reconciliation Formula

`GeoNames cleaned (12,077) - Rejected missing Arabic (2,755) + Wikipedia/Nominatim-only (0) = 9,322`

Matches `final_gazetteer_rows`: **9,322** (`True`).
