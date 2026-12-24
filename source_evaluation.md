# Source Evaluation Report — Project 12: Arabic Place Names of Egypt

Generated: `2026-12-23T16:39:32Z`

## 1. Overview of Heterogeneous Sources

| Source | Ingestion Method | License / Policy | Raw / Parsed Rows | Strengths | Limitations |
| --- | --- | --- | --- | --- | --- |
| **GeoNames Egypt (`EG.zip`)** | Programmatic ZIP download (`download.geonames.org`) | CC BY 4.0 | 35,031 total (12,087 populated places, class `P`) | Comprehensive village/town coverage; coordinates; `admin1` governorate codes; alternate-name lists with Arabic names; stable `geonameid` | Headerless TSV requiring official 19-column schema; many villages have population `0` or missing; inconsistent Arabic spelling (ة/ه, hamza) |
| **Wikipedia — List of Cities and Towns in Egypt** | Ethical BeautifulSoup HTML parsing (`robots.txt` verified, cached) | CC BY-SA 4.0 | 33 parsed rows | Human-curated major cities/towns; Arabic script names (33); telephone area codes (29); census/estimate populations (33); governorates (25) | Footnote brackets `[1]`, formatting inconsistencies, no coordinates, occasional missing/mixed cells |
| **OpenStreetMap Nominatim Search API** | Rate-limited REST API (≤ 1 req/sec, JSONL cached) | ODbL / OSM Foundation Usage Policy | 33 cached queries (36 candidate hits) | Authoritative OSM coordinates, `osm_type`/`osm_id`, multilingual `namedetails` (`name:ar`, `name:en`), disambiguated candidates | Strict 1 req/sec rate limit; geocoding ambiguity for identical village names; API timeout/availability risk mitigated by permanent JSONL cache |

## 2. Detailed Source Findings

### 2.1 GeoNames Egypt (`EG.txt`)
- Total raw rows across all feature classes (`A`, `H`, `L`, `P`, `R`, `S`, `T`, `U`, `V`): **35,031**
- Filtered populated places (`feature_class == 'P'`): **12,087**
- Populated places containing at least one Unicode-detected Arabic alternate name: **9,323 (77.1%)**
- Populated places with positive reported population (`population > 0`): **264**
- Distinct Egyptian governorates mapped via `admin1CodesASCII.txt`: **27**
- Notable anomaly: GeoNames stores missing population as `0` rather than null; cleaned explicitly during profiling/cleaning so unknown populations are not conflated with uninhabited places.

### 2.2 Wikipedia (`List_of_cities_and_towns_in_Egypt`)
- Parsed table records: **33**
- Records with Arabic name: **33**
- Records with governorate: **25** distinct governorates
- Records with population value: **33**
- Records with telephone area code: **29**
- Notable anomalies: citation brackets `[...]`, comma-formatted numbers, occasional missing telephone codes, and no latitude/longitude columns (resolved via Nominatim + GeoNames linkage).

### 2.3 OpenStreetMap Nominatim
- Cached unique queries: **33**
- Returned OSM candidate rows (multiple candidates retained): **36**
- Policy compliance: enforced `min_delay_seconds >= 1.15`, descriptive `User-Agent` with team contact email, HTTP timeouts, exponential backoff retries, and permanent local JSONL cache (`data/raw/nominatim/nominatim_cache.jsonl`).

## 3. Raw Snapshot Provenance (`data/raw/MANIFEST.csv`)

| file | rows | retrieved_at_utc | sha256 |
| --- | --- | --- | --- |
| data/raw/geonames/EG.zip | 0 | 2026-12-22T08:29:26Z | a3e318aa1a7b7c4d92e4c35131e2f82110f5bcf27c45fe9d6e529f52a1fb2148 |
| data/raw/geonames/EG.txt | 35031 | 2026-12-22T08:29:26Z | 7f9074c708ef1bfc0127755052d5722bf623c464c667666e093a5387e3eb708a |
| data/raw/geonames/admin1CodesASCII.txt | 3803 | 2026-12-22T08:29:26Z | f8f097f17c62ce2d751a235be3cae5ca5d099c5794d8eab3afb0385f08f05813 |
| data/raw/wikipedia/list_of_cities_and_towns_in_egypt.html | 33 | 2026-12-22T08:29:26Z | 7cef092e02afbbdb7fa35260e4e9d3f24ed348a30e65daf750e7acaffdf4cda3 |
| data/raw/nominatim/nominatim_cache.jsonl | 33 | 2026-12-22T08:32:57Z | bbcd52a7dfd76396bda0a0edac8051a417e891a5833926ff38d01656834c9cac |

## 4. Source Limitations and Mitigations

1. **Missing header row in GeoNames**: handled explicitly using `GEONAMES_COLUMNS` from official GeoNames documentation (`quoting=3` to prevent unescaped quote crashes).
2. **Duplicate place names across governorates**: e.g., multiple Egyptian villages share identical Arabic/English names. Mitigated via governorate-aware fuzzy scoring and the mandatory `< 5 km` geographic confirmation rule.
3. **Zero-as-missing population in GeoNames**: recorded in `cleaning_changelog.csv`; values `0` converted to null for published population statistics (original raw strings preserved).
4. **Wikipedia scraping stability**: page HTML is cached locally once and never re-scraped during offline runs.
5. **Nominatim strict usage policy**: offline execution reads exclusively from `nominatim_cache.jsonl`; live requests are strictly throttled below 1 request/second.
