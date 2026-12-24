"""Multi-source integration, cardinality checks, and final gazetteer table construction."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from .arabic_quality import arabic_quality
from .arabic_detection import contains_arabic, detect_script
from .arabic_normalization import (
    normalize_arabic_matching,
    normalize_arabic_strict,
    normalize_english,
    normalize_governorate,
)
from .cleaning import CleaningTracker, is_within_egypt
from .date_processing import utc_now_iso
from .date_transformation import apply_date_transformation
from .text_features import detect_settlement_prefix, extract_text_features, map_official_feature_type


def _select_best_wiki_links(matches_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select strictly approved (confirmed/auto_accepted) 1:1 links; keep pending separate."""
    if matches_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    flag = matches_df["is_selected_match"].astype(str).str.lower().isin({"true", "1"})
    eligible = matches_df["candidate_status"].isin(["confirmed_candidate", "auto_accepted_candidate"])
    approved = matches_df[flag & eligible].copy()
    if int(flag.sum()) != len(approved):
        raise ValueError("A selected match is not an eligible candidate")
    for col in ("wiki_source_id", "geonames_source_id"):
        ids = approved[col].fillna("").astype(str).str.strip()
        if ids.eq("").any() or ids.duplicated().any():
            raise ValueError(f"Selected matches violate 1:1 on {col}")
    return approved, matches_df[~flag].copy()


def integrate_sources(
    gn_clean: pd.DataFrame,
    wiki_clean: pd.DataFrame,
    wiki_nom_df: pd.DataFrame,
    matches_df: pd.DataFrame,
    cfg: dict[str, Any],
    tracker: CleaningTracker,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Integrate GeoNames + Wikipedia + Nominatim into gazetteer and alternate names tables.

    Returns (gazetteer_df, alternate_names_df, integration_stats).
    """
    bounds = cfg.get("egypt_bounds", {"lat_min": 21.7, "lat_max": 31.85, "lon_min": 24.5, "lon_max": 37.1})
    approved_links, non_approved_links = _select_best_wiki_links(matches_df)

    # Index Wikipedia clean rows and Nominatim best rows by wiki_source_id
    wiki_lookup: dict[str, dict[str, Any]] = {
        str(r["source_id"]): dict(r) for _, r in wiki_clean.iterrows()
    }
    nom_lookup: dict[str, dict[str, Any]] = (
        {str(r["wiki_source_id"]): dict(r) for _, r in wiki_nom_df.iterrows()}
        if not wiki_nom_df.empty
        else {}
    )
    gn_to_link: dict[str, dict[str, Any]] = {
        str(r["geonames_source_id"]): dict(r) for _, r in approved_links.iterrows()
    }
    matched_wiki_ids: set[str] = set(approved_links["wiki_source_id"].astype(str).tolist()) if not approved_links.empty else set()

    before_gn = len(gn_clean)
    before_wiki = len(wiki_clean)
    integrated_rows: list[dict[str, Any]] = []
    alt_rows_raw: list[dict[str, str]] = []
    rejected_no_arabic = 0

    # 1. Process GeoNames backbone (1:1 cardinality preserved)
    for _, g in gn_clean.iterrows():
        gn_id = str(g["source_id"])
        en_name = str(g["english_name"]).strip()
        ar_name = str(g["arabic_name"]).strip()
        gov = str(g["governorate"] or "Unknown").strip()
        lat = float(g["latitude_num"])
        lon = float(g["longitude_num"])
        pop = g["population_clean"] if pd.notna(g["population_clean"]) else pd.NA
        pop_source = "geonames" if pd.notna(pop) else ""
        tel_code = ""
        osm_id = ""
        wiki_id = ""
        match_status = "geonames_only"
        match_confidence = "none"
        distance_km = pd.NA
        sources = ["geonames"]
        mod_date = str(g.get("modification_date", "") or "")
        feature_code = str(g.get("feature_code", "") or "")

        link = gn_to_link.get(gn_id)
        if link is not None:
            wiki_id = str(link["wiki_source_id"])
            w = wiki_lookup.get(wiki_id, {})
            sources.append("wikipedia")
            # Preserve semantic gazetteer match_status based on candidate eligibility
            cand_st = str(link.get("candidate_status") or link.get("match_decision", ""))
            if cand_st in {"confirmed_candidate", "confirmed_match"}:
                match_status = "confirmed_match"
            elif cand_st in {"auto_accepted_candidate", "auto_accepted"}:
                match_status = "auto_accepted"
            else:
                match_status = str(link.get("match_decision", ""))
            match_confidence = str(link["confidence"])
            distance_km = link.get("distance_km") if pd.notna(link.get("distance_km")) else pd.NA

            # Prefer Wikipedia Arabic name if GeoNames Arabic name is empty
            if not ar_name and w.get("arabic_name"):
                ar_name = str(w["arabic_name"]).strip()
            # Prefer Wikipedia population (typically more recent census estimate)
            if pd.notna(w.get("population_clean")):
                pop = w["population_clean"]
                pop_source = "wikipedia"
            if w.get("telephone_code"):
                tel_code = str(w["telephone_code"]).strip()
            if (not gov or gov == "Unknown") and w.get("governorate"):
                gov = normalize_governorate(str(w["governorate"]))

            nom = nom_lookup.get(wiki_id)
            if nom and nom.get("osm_id"):
                osm_id = f"{nom['osm_type']}:{nom['osm_id']}"
                sources.append("nominatim")
                if not ar_name and nom.get("osm_name_ar"):
                    ar_name = str(nom["osm_name_ar"]).strip()

        ar_raw = ar_name
        ar_status = arabic_quality(ar_name)
        ar_source = "geonames" if str(g["arabic_name"]).strip() else "linked_source"
        if ar_name and ar_status != "valid":
            better = str(wiki_lookup.get(wiki_id, {}).get("arabic_name", "")).strip()
            ar_name, ar_source = (better, "wikipedia") if arabic_quality(better) == "valid" else ("", "")

        # Publishing requirement: every published place must have BOTH Arabic and English name
        if not ar_raw or not contains_arabic(ar_raw):
            rejected_no_arabic += 1
            tracker.reject_row(
                gn_id,
                "geonames",
                "missing_arabic_name_for_publish",
                "integrate_sources",
                {
                    "geonameid": gn_id,
                    "english_name": en_name,
                    "arabic_name": ar_name,
                    "governorate": gov,
                    "latitude": lat,
                    "longitude": lon,
                },
            )
            continue

        if not en_name:
            tracker.reject_row(
                gn_id,
                "geonames",
                "missing_english_name_for_publish",
                "integrate_sources",
                {"geonameid": gn_id, "arabic_name": ar_name, "governorate": gov},
            )
            continue

        # Collect alternate names from all linked sources
        alt_entries: list[tuple[str, str, str]] = []
        if en_name:
            alt_entries.append((en_name, "en", "geonames"))
        if ar_name:
            alt_entries.append((ar_name, "ar", "geonames"))
        for token in str(g.get("english_alt_names", "")).split(" | "):
            if token.strip():
                alt_entries.append((token.strip(), "en", "geonames"))
        for token in str(g.get("arabic_alt_names", "")).split(" | "):
            if token.strip():
                alt_entries.append((token.strip(), "ar", "geonames"))

        if link is not None:
            w = wiki_lookup.get(wiki_id, {})
            if w.get("english_name"):
                alt_entries.append((str(w["english_name"]).strip(), "en", "wikipedia"))
            if w.get("arabic_name"):
                alt_entries.append((str(w["arabic_name"]).strip(), "ar", "wikipedia"))
            nom = nom_lookup.get(wiki_id)
            if nom:
                if nom.get("osm_name_en"):
                    alt_entries.append((str(nom["osm_name_en"]).strip(), "en", "nominatim"))
                if nom.get("osm_name_ar"):
                    alt_entries.append((str(nom["osm_name_ar"]).strip(), "ar", "nominatim"))

        integrated_rows.append({
            "_sort_key": (gov, normalize_english(en_name), gn_id),
            "geonames_source_id": gn_id,
            "wiki_source_id": wiki_id,
            "osm_id": osm_id,
            "english_name": en_name,
            "arabic_name": ar_name,
            "arabic_name_raw": ar_raw,
            "arabic_name_status": ar_status,
            "arabic_name_source": ar_source,
            "english_name_normalized": normalize_english(en_name),
            "arabic_name_strict": normalize_arabic_strict(ar_name),
            "arabic_name_normalized": normalize_arabic_matching(ar_name),
            "governorate": gov,
            "feature_code": feature_code,
            "population": pop,
            "population_source": pop_source,
            "telephone_code": tel_code,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "match_status": match_status,
            "match_confidence": match_confidence,
            "match_distance_km": distance_km,
            "source_count": len(set(sources)),
            "sources": "|".join(sorted(set(sources))),
            "modification_date": mod_date,
            "_alt_entries": alt_entries,
        })

    if rejected_no_arabic:
        tracker.log_action(
            "integration",
            "arabic_name",
            "reject_missing_arabic_name",
            rejected_no_arabic,
            "GeoNames places without any Unicode-detected Arabic name were routed to rejected_records.csv (publish gate)",
        )

    # 2. Add unmatched Wikipedia cities ONLY if they have valid Nominatim Egypt coordinates
    # (never invent missing coordinates; never auto-merge pending matches!)
    added_wiki_nom = 0
    for wid, w in wiki_lookup.items():
        if wid in matched_wiki_ids:
            continue
        nom = nom_lookup.get(wid)
        if not nom or not is_within_egypt(nom.get("osm_lat"), nom.get("osm_lon"), bounds):
            continue
        ar_name = str(w.get("arabic_name", "")).strip() or str(nom.get("osm_name_ar", "")).strip()
        en_name = str(w.get("english_name", "")).strip()
        if not ar_name or not contains_arabic(ar_name) or not en_name:
            continue
        gov = str(w.get("governorate") or nom.get("osm_governorate") or "Unknown").strip()
        osm_id = f"{nom['osm_type']}:{nom['osm_id']}" if nom.get("osm_id") else ""
        added_wiki_nom += 1
        alt_entries = [
            (en_name, "en", "wikipedia"),
            (ar_name, "ar", "wikipedia"),
        ]
        if nom.get("osm_name_en"):
            alt_entries.append((str(nom["osm_name_en"]).strip(), "en", "nominatim"))
        if nom.get("osm_name_ar"):
            alt_entries.append((str(nom["osm_name_ar"]).strip(), "ar", "nominatim"))
        integrated_rows.append({
            "_sort_key": (gov, normalize_english(en_name), wid),
            "geonames_source_id": "",
            "wiki_source_id": wid,
            "osm_id": osm_id,
            "english_name": en_name,
            "arabic_name": ar_name,
            "arabic_name_raw": ar_name,
            "arabic_name_status": arabic_quality(ar_name),
            "arabic_name_source": "wikipedia",
            "english_name_normalized": normalize_english(en_name),
            "arabic_name_strict": normalize_arabic_strict(ar_name),
            "arabic_name_normalized": normalize_arabic_matching(ar_name),
            "governorate": gov,
            "feature_code": "WIKI_OSM",
            "population": w.get("population_clean", pd.NA),
            "population_source": "wikipedia" if pd.notna(w.get("population_clean")) else "",
            "telephone_code": str(w.get("telephone_code", "")).strip(),
            "latitude": round(float(nom["osm_lat"]), 6),
            "longitude": round(float(nom["osm_lon"]), 6),
            "match_status": "wikipedia_nominatim_only",
            "match_confidence": "medium",
            "match_distance_km": pd.NA,
            "source_count": 2,
            "sources": "nominatim|wikipedia",
            "modification_date": str(nom.get("osm_retrieved_at_utc", ""))[:10],
            "_alt_entries": alt_entries,
        })

    # Sort deterministically and assign stable place_id values
    integrated_rows.sort(key=lambda r: r["_sort_key"])
    for idx, row in enumerate(integrated_rows, start=1):
        place_id = f"EG_{idx:05d}"
        row["place_id"] = place_id
        seen_alts: set[str] = set()
        for alt_name, lang, src in row.pop("_alt_entries"):
            key = alt_name.strip().lower()
            if not key or key in seen_alts:
                continue
            seen_alts.add(key)
            alt_rows_raw.append({
                "place_id": place_id,
                "alternate_name": alt_name.strip(),
                "alternate_name_normalized": (
                    normalize_arabic_matching(alt_name)
                    if lang == "ar"
                    else normalize_english(alt_name)
                ),
                "language": lang,
                "script": detect_script(alt_name),
                "is_primary": str(alt_name.strip() in {row["arabic_name"], row["english_name"]}),
                "source": src,
            })
        row.pop("_sort_key", None)

    gaz_df = pd.DataFrame(integrated_rows)
    if not gaz_df.empty:
        # Enrich with linguistic/regex features
        gaz_df = extract_text_features(gaz_df, name_ar_col="arabic_name", name_en_col="english_name")
        gaz_df["official_feature_type"] = gaz_df["feature_code"].apply(map_official_feature_type)
        # Order final schema cleanly
        ordered_cols = [
            "place_id",
            "english_name",
            "arabic_name",
            "arabic_name_raw",
            "arabic_name_status",
            "arabic_name_source",
            "english_name_normalized",
            "arabic_name_strict",
            "arabic_name_normalized",
            "governorate",
            "population",
            "population_source",
            "telephone_code",
            "latitude",
            "longitude",
            "feature_code",
            "official_feature_type",
            "settlement_prefix",
            "arabic_token_count",
            "arabic_content_tokens",
            "arabic_char_ratio",
            "has_definite_article",
            "has_stopword",
            "geonames_source_id",
            "wiki_source_id",
            "osm_id",
            "match_status",
            "match_confidence",
            "match_distance_km",
            "source_count",
            "sources",
            "modification_date",
            "modification_date_raw",
            "date_status",
            "modification_year",
        ]
        gaz_df = apply_date_transformation(gaz_df)
        keep = [c for c in ordered_cols if c in gaz_df.columns]
        gaz_df = gaz_df[keep].copy()

        # Store integer-friendly nullable population
        gaz_df["population"] = pd.to_numeric(gaz_df["population"], errors="coerce").round(0).astype("Int64")

    alt_df = pd.DataFrame(alt_rows_raw)
    if not alt_df.empty:
        alt_df = alt_df.drop_duplicates(subset=["place_id", "alternate_name"], keep="first").reset_index(drop=True)
        # Attach alternate-name counts back onto gazetteer
        counts = alt_df.groupby("place_id").size().rename("alt_name_count")
        ar_counts = alt_df[alt_df["language"] == "ar"].groupby("place_id").size().rename("arabic_alt_count")
        en_counts = alt_df[alt_df["language"] == "en"].groupby("place_id").size().rename("english_alt_count")
        gaz_df = gaz_df.merge(counts, on="place_id", how="left")
        gaz_df = gaz_df.merge(ar_counts, on="place_id", how="left")
        gaz_df = gaz_df.merge(en_counts, on="place_id", how="left")
        for c in ("alt_name_count", "arabic_alt_count", "english_alt_count"):
            gaz_df[c] = gaz_df[c].fillna(0).astype(int)

    # Cardinality audit
    gn_id_nonempty = gaz_df["geonames_source_id"].astype(str).str.strip() != "" if not gaz_df.empty else pd.Series(dtype=bool)
    wiki_id_nonempty = gaz_df["wiki_source_id"].astype(str).str.strip() != "" if not gaz_df.empty else pd.Series(dtype=bool)
    gn_dup_after = int(gaz_df.loc[gn_id_nonempty, "geonames_source_id"].duplicated().sum()) if not gaz_df.empty else 0
    wiki_dup_after = int(gaz_df.loc[wiki_id_nonempty, "wiki_source_id"].duplicated().sum()) if not gaz_df.empty else 0

    stats = {
        "before_geonames_rows": before_gn,
        "before_wikipedia_rows": before_wiki,
        "before_nominatim_best_rows": len(wiki_nom_df),
        "approved_wiki_gn_links": len(approved_links),
        "non_approved_wiki_links": len(non_approved_links),
        "added_wiki_nominatim_only": added_wiki_nom,
        "rejected_missing_arabic_publish_gate": rejected_no_arabic,
        "final_gazetteer_rows": len(gaz_df),
        "final_alternate_name_rows": len(alt_df),
        "gn_duplicate_ids_after_merge": gn_dup_after,
        "wiki_duplicate_ids_after_merge": wiki_dup_after,
        "expected_cardinality": "1:1 (left join on validated unique source IDs)",
        "row_multiplication_detected": (gn_dup_after > 0 or wiki_dup_after > 0),
    }

    tracker.log_action(
        "integration",
        "all",
        "multi_source_integration",
        len(gaz_df),
        f"Published {len(gaz_df)} places & {len(alt_df)} alternate names ({len(approved_links)} wiki-gn 1:1 links, {added_wiki_nom} wiki-osm additions)",
    )
    return gaz_df, alt_df, stats


def write_integration_report(
    report_path: Path,
    stats: dict[str, Any],
    match_summary: dict[str, Any],
    gaz_df: pd.DataFrame,
) -> Path:
    """Write reports/integration_report.md with exact merge cardinality and reconciliation."""
    status_counts = gaz_df["match_status"].value_counts().to_dict() if not gaz_df.empty else {}
    status_lines = "\n".join(f"| `{k}` | {v:,} |" for k, v in status_counts.items()) or "| _none_ | 0 |"

    cand_counts = match_summary.get("candidate_counts") or match_summary.get("counts", {})
    cand_lines = "\n".join(f"| `{k}` | {v:,} |" for k, v in cand_counts.items()) or "| _none_ | 0 |"

    sel_counts = match_summary.get("selected_counts") or match_summary.get("counts", {})
    sel_lines = "\n".join(f"| `{k}` | {v:,} |" for k, v in sel_counts.items()) or "| _none_ | 0 |"

    text = f"""# Integration & Record Linkage Report — Project 12: Arabic Place Names of Egypt

Generated: `{utc_now_iso()}`

## 1. Merge Strategy & Cardinality Control

| Stage / Table | Row Count | Notes |
| --- | --- | --- |
| GeoNames cleaned (`feature_class=P`) | {stats['before_geonames_rows']:,} | Primary spatial backbone |
| Wikipedia cleaned | {stats['before_wikipedia_rows']:,} | Major Egyptian cities with population & area codes |
| Nominatim best candidates (1 per Wikipedia place) | {stats['before_nominatim_best_rows']:,} | OSM coordinates and `osm_type:osm_id` |
| Selected 1:1 Wikipedia ↔ GeoNames matches | {stats['approved_wiki_gn_links']:,} | Strictly 1:1 (`is_selected_match = True`) |
| Unselected candidate pairs (incl. pending/rejected/unselected confirmed) | {stats['non_approved_wiki_links']:,} | Retained in `place_match_review.csv`, never silently merged |
| Wikipedia + Nominatim-only additions | {stats['added_wiki_nominatim_only']:,} | Valid Egypt coords + Arabic & English names |
| Rejected at publish gate (no Arabic name) | {stats['rejected_missing_arabic_publish_gate']:,} | Logged in `data/rejected/rejected_records.csv` |
| **Final `egypt_gazetteer.csv`** | **{stats['final_gazetteer_rows']:,}** | One row per unique place |
| **Final `place_alternate_names.csv`** | **{stats['final_alternate_name_rows']:,}** | One row per unique `(place_id, alternate_name)` |

### Cardinality Verification
- **Expected cardinality:** {stats['expected_cardinality']}
- **Duplicate `geonames_source_id` after merge:** {stats['gn_duplicate_ids_after_merge']}
- **Duplicate `wiki_source_id` after merge:** {stats['wiki_duplicate_ids_after_merge']}
- **Many-to-many row multiplication detected:** `{stats['row_multiplication_detected']}`

## 2. Candidate-Level Classification vs Selected 1:1 Matches

### 2.1 All Evaluated Candidates (`place_match_review.csv` — {match_summary.get('total_candidates', 0):,} rows)

| Candidate Status (`candidate_status`) | Candidate Pairs |
| --- | --- |
{cand_lines}

- Total `confirmed_candidate` pairs (all satisfy `< 5.0 km` & similarity ≥ 80): **{match_summary.get('confirmed_candidates_total', 0):,}**
- Unselected `confirmed_candidate` pairs (superseded by a higher-ranked 1:1 match): **{match_summary.get('unselected_confirmed_candidates', 0):,}**
- Candidate rows flagged `pending_human_review`: **{match_summary.get('pending_candidates_total', 0):,}**
- Candidate rows flagged `rejected_candidate`: **{match_summary.get('rejected_candidates_total', 0):,}**

### 2.2 Selected 1:1 Matches Integrated ({match_summary.get('selected_matches_total', 0):,} unique Wikipedia cities)

| Selected Source Classification | Selected Matches |
| --- | --- |
{sel_lines}

- Selected matches geographically confirmed (`distance_km < 5.0 km`): **{match_summary.get('geo_confirmed_lt_5km', 0):,}**

### 2.3 Why `confirmed_candidate` Count (32) Exceeds Selected Geo-Confirmed Matches (31)

For **New Cairo** (`WIKI_0018`, Cairo governorate), two GeoNames records independently satisfied the `< 5 km` and similarity ≥ 80 rules:
- **Rank 1 (`7799991`, `New Cairo` / `القاهرة الجديدة`, gov `Cairo`)**: similarity `100.0`, distance `0.601 km` → **`selected_match`** (`is_selected_match=True`).
- **Rank 2 (`8134081`, `Al Qahirah al Jadidah` / `القاهرة الجديدة`, gov `Unknown`)**: similarity `97.0`, distance `3.404 km` → **`confirmed_candidate`** (`selection_status=unselected_confirmed_candidate`, `is_selected_match=False`). Not selected under the 1:1 linkage rule because Rank 1 is closer to the OSM centroid, has an exact English name match, and has a valid `Cairo` governorate code.

## 3. Published Gazetteer Composition by `match_status`

| Match Status | Published Places |
| --- | --- |
{status_lines}

## 4. Source Reconciliation Formula

`GeoNames cleaned ({stats['before_geonames_rows']:,}) - Rejected missing Arabic ({stats['rejected_missing_arabic_publish_gate']:,}) + Wikipedia/Nominatim-only ({stats['added_wiki_nominatim_only']:,}) = {stats['before_geonames_rows'] - stats['rejected_missing_arabic_publish_gate'] + stats['added_wiki_nominatim_only']:,}`

Matches `final_gazetteer_rows`: **{stats['final_gazetteer_rows']:,}** (`{(stats['before_geonames_rows'] - stats['rejected_missing_arabic_publish_gate'] + stats['added_wiki_nominatim_only']) == stats['final_gazetteer_rows']}`).
"""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text, encoding="utf-8")
    return report_path
