"""Raw source ingestion orchestrator, SHA-256 provenance, and MANIFEST.csv manager."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from .date_processing import utc_now_iso
from .geonames_reader import download_geonames_files
from .nominatim_client import NominatimClient
from .wikipedia_scraper import download_wikipedia_html, load_wikipedia_dataset

MANIFEST_COLUMNS: list[str] = [
    "file",
    "source_url",
    "retrieved_at_utc",
    "sha256",
    "rows",
    "notes",
]


def compute_sha256(file_path: Path) -> str:
    """Compute hex-encoded SHA-256 digest for a file."""
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def count_file_rows(file_path: Path) -> int:
    """Count logical rows/lines for CSV/TSV/TXT/JSONL raw snapshot files."""
    if not file_path.exists():
        return 0
    suffix = file_path.suffix.lower()
    if suffix in {".txt", ".csv", ".tsv", ".jsonl"}:
        with file_path.open("r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for line in f if line.strip())
    return 0


def build_manifest(cfg: dict[str, Any], notes_map: dict[str, str] | None = None) -> pd.DataFrame:
    """Generate/refresh data/raw/MANIFEST.csv with exact SHA-256 digests and metadata."""
    project_root: Path = cfg["_project_root"]
    manifest_path: Path = cfg["_paths"]["manifest_path"]
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    notes_map = notes_map or {}

    sources = cfg.get("sources", {})
    gn_dir = cfg["_paths"]["geonames_dir"]
    wiki_dir = cfg["_paths"]["wikipedia_dir"]
    nom_dir = cfg["_paths"]["nominatim_dir"]

    wiki_cache_name = sources.get("wikipedia", {}).get("cache_filename", "list_of_cities_and_towns_in_egypt.html")
    nom_cache_name = sources.get("nominatim", {}).get("cache_filename", "nominatim_cache.jsonl")

    # Preserve previous timestamps when file hash hasn't changed
    existing_rows: dict[str, dict[str, str]] = {}
    if manifest_path.exists():
        try:
            prev = pd.read_csv(manifest_path, dtype=str, keep_default_na=False)
            for _, r in prev.iterrows():
                existing_rows[r["file"]] = dict(r)
        except Exception:
            pass

    tracked: list[tuple[Path, str, str]] = [
        (
            gn_dir / "EG.zip",
            sources.get("geonames", {}).get("eg_zip_url", ""),
            "Original compressed GeoNames Egypt dump snapshot",
        ),
        (
            gn_dir / "EG.txt",
            sources.get("geonames", {}).get("eg_zip_url", ""),
            "Extracted headerless UTF-8 tab-separated GeoNames Egypt table (19 columns)",
        ),
        (
            gn_dir / "admin1CodesASCII.txt",
            sources.get("geonames", {}).get("admin1_url", ""),
            "GeoNames administrative level 1 (governorate) code lookup table",
        ),
        (
            wiki_dir / wiki_cache_name,
            sources.get("wikipedia", {}).get("url", ""),
            "Cached HTML snapshot of Wikipedia List of cities and towns in Egypt (robots.txt verified)",
        ),
        (
            nom_dir / nom_cache_name,
            sources.get("nominatim", {}).get("base_url", ""),
            "JSONL cache of OSM Nominatim search responses (<= 1 req/sec rate limit)",
        ),
    ]

    records: list[dict[str, Any]] = []
    now_iso = utc_now_iso()
    for fpath, url, default_note in tracked:
        if not fpath.exists():
            continue
        rel = fpath.relative_to(project_root).as_posix()
        sha = compute_sha256(fpath)
        rows = count_file_rows(fpath)
        if fpath.suffix.lower() == ".html":
            try:
                rows = len(load_wikipedia_dataset(cfg))
            except Exception:
                rows = 0
        prev_entry = existing_rows.get(rel, {})
        retrieved_at = (
            prev_entry.get("retrieved_at_utc", now_iso)
            if prev_entry.get("sha256") == sha and prev_entry.get("retrieved_at_utc")
            else now_iso
        )
        records.append({
            "file": rel,
            "source_url": url,
            "retrieved_at_utc": retrieved_at,
            "sha256": sha,
            "rows": rows,
            "notes": notes_map.get(rel, default_note),
        })

    manifest_df = pd.DataFrame(records, columns=MANIFEST_COLUMNS)
    manifest_df.to_csv(manifest_path, index=False, encoding="utf-8")
    return manifest_df


def verify_manifest(cfg: dict[str, Any], logger: logging.Logger | None = None) -> dict[str, Any]:
    """Verify SHA-256 checksums for every file recorded in data/raw/MANIFEST.csv."""
    log = logger or logging.getLogger("egypt_gazetteer")
    project_root: Path = cfg["_project_root"]
    manifest_path: Path = cfg["_paths"]["manifest_path"]

    if not manifest_path.exists():
        return {"ok": False, "error": f"MANIFEST.csv missing at {manifest_path}", "checked": 0, "mismatches": []}

    manifest_df = pd.read_csv(manifest_path, dtype=str, keep_default_na=False)
    mismatches: list[dict[str, str]] = []
    checked = 0

    for _, row in manifest_df.iterrows():
        rel_file = row["file"]
        expected = row["sha256"].strip().lower()
        fpath = project_root / rel_file
        if not fpath.exists():
            mismatches.append({"file": rel_file, "issue": "file_missing", "expected": expected, "actual": ""})
            continue
        actual = compute_sha256(fpath).lower()
        checked += 1
        if actual != expected:
            mismatches.append({"file": rel_file, "issue": "hash_mismatch", "expected": expected, "actual": actual})

    ok = len(mismatches) == 0 and checked > 0
    if ok:
        log.info("MANIFEST verification PASSED (%d raw files verified via SHA-256)", checked)
    else:
        log.error("MANIFEST verification FAILED (%d mismatches out of %d checked)", len(mismatches), checked)
    return {"ok": ok, "checked": checked, "mismatches": mismatches, "manifest_rows": len(manifest_df)}


def run_download_ingestion(
    cfg: dict[str, Any],
    skip_nominatim: bool = False,
    max_nominatim_requests: int | None = None,
    logger: logging.Logger | None = None,
) -> pd.DataFrame:
    """Explicitly download raw GeoNames, Wikipedia, and Nominatim snapshots and write MANIFEST.csv."""
    log = logger or logging.getLogger("egypt_gazetteer")
    sources = cfg.get("sources", {})

    # 1. GeoNames
    gn_cfg = sources.get("geonames", {})
    download_geonames_files(
        eg_zip_url=gn_cfg["eg_zip_url"],
        admin1_url=gn_cfg["admin1_url"],
        raw_dir=cfg["_paths"]["geonames_dir"],
        timeout=int(gn_cfg.get("timeout_seconds", 60)),
        logger=log,
    )

    # 2. Wikipedia
    wiki_cfg = sources.get("wikipedia", {})
    wiki_cache_path = cfg["_paths"]["wikipedia_dir"] / wiki_cfg.get("cache_filename", "list_of_cities_and_towns_in_egypt.html")
    download_wikipedia_html(
        url=wiki_cfg["url"],
        cache_path=wiki_cache_path,
        robots_url=wiki_cfg.get("robots_url", "https://en.wikipedia.org/robots.txt"),
        user_agent=wiki_cfg.get("user_agent", "Team12EgyptGazetteer/1.0"),
        timeout=int(wiki_cfg.get("timeout_seconds", 30)),
        logger=log,
    )

    # 3. Nominatim (rate-limited <= 1 req/sec, cached)
    if not skip_nominatim:
        wiki_df = load_wikipedia_dataset(cfg)
        log.info("Loaded %d Wikipedia places for Nominatim geocoding", len(wiki_df))
        cap = max_nominatim_requests if max_nominatim_requests is not None else sources.get("nominatim", {}).get("max_live_requests")
        client = NominatimClient.from_config(cfg, offline=False, logger=log)
        nom_df = client.geocode_wikipedia_df(wiki_df, max_live_requests=cap)
        log.info("Nominatim cache now contains %d flattened candidate rows", len(nom_df))

    manifest_df = build_manifest(cfg)
    log.info("Updated %s with %d tracked files", cfg["_paths"]["manifest_path"], len(manifest_df))
    return manifest_df
