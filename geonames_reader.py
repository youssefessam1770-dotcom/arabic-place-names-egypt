"""GeoNames Egypt reader and downloader following the official 19-column schema.

Official GeoNames dump schema (no header row, tab-separated, UTF-8):
https://download.geonames.org/export/dump/readme.txt
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from .arabic_detection import extract_arabic_names, extract_english_names
from .arabic_normalization import normalize_governorate

GEONAMES_COLUMNS: list[str] = [
    "geonameid",
    "name",
    "asciiname",
    "alternatenames",
    "latitude",
    "longitude",
    "feature_class",
    "feature_code",
    "country_code",
    "cc2",
    "admin1_code",
    "admin2_code",
    "admin3_code",
    "admin4_code",
    "population",
    "elevation",
    "dem",
    "timezone",
    "modification_date",
]

ADMIN1_COLUMNS: list[str] = ["code", "name", "asciiname", "geonameid"]

# Fallback official GeoNames admin1 codes for Egypt in case admin1 file is missing
EGYPT_ADMIN1_FALLBACK: dict[str, str] = {
    "01": "Dakahlia",
    "02": "Red Sea",
    "03": "Beheira",
    "04": "Faiyum",
    "05": "Gharbia",
    "06": "Alexandria",
    "07": "Ismailia",
    "08": "Giza",
    "09": "Monufia",
    "10": "Minya",
    "11": "Cairo",
    "12": "Qalyubia",
    "13": "New Valley",
    "14": "Sharqia",
    "15": "Suez",
    "16": "Aswan",
    "17": "Asyut",
    "18": "Beni Suef",
    "19": "Port Said",
    "20": "Damietta",
    "21": "Kafr El Sheikh",
    "22": "Matrouh",
    "23": "Qena",
    "24": "Sohag",
    "26": "South Sinai",
    "27": "North Sinai",
    "28": "Luxor",
}


def download_geonames_files(
    eg_zip_url: str,
    admin1_url: str,
    raw_dir: Path,
    timeout: int = 60,
    logger: logging.Logger | None = None,
) -> dict[str, Path]:
    """Download EG.zip (extracting EG.txt without modifying zip) and admin1CodesASCII.txt."""
    log = logger or logging.getLogger("egypt_gazetteer")
    raw_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Team12EgyptGazetteer/1.0 (University Data Wrangling Project)"}

    eg_zip_path = raw_dir / "EG.zip"
    eg_txt_path = raw_dir / "EG.txt"
    admin1_path = raw_dir / "admin1CodesASCII.txt"

    log.info("Downloading GeoNames Egypt dataset from %s", eg_zip_url)
    resp = requests.get(eg_zip_url, headers=headers, timeout=timeout, stream=True)
    resp.raise_for_status()
    with eg_zip_path.open("wb") as f:
        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                f.write(chunk)

    with zipfile.ZipFile(eg_zip_path, "r") as zf:
        if "EG.txt" not in zf.namelist():
            raise ValueError(f"EG.txt not found inside {eg_zip_path}; members={zf.namelist()}")
        zf.extract("EG.txt", path=raw_dir)
    log.info("Extracted %s (%d bytes)", eg_txt_path, eg_txt_path.stat().st_size)

    log.info("Downloading GeoNames admin1 codes from %s", admin1_url)
    resp_admin = requests.get(admin1_url, headers=headers, timeout=timeout)
    resp_admin.raise_for_status()
    admin1_path.write_bytes(resp_admin.content)
    log.info("Saved %s (%d bytes)", admin1_path, admin1_path.stat().st_size)

    return {"eg_zip": eg_zip_path, "eg_txt": eg_txt_path, "admin1": admin1_path}


def load_admin1_map(admin1_path: Path | None) -> dict[str, str]:
    """Load Egypt admin1 code -> canonical governorate name mapping."""
    mapping = dict(EGYPT_ADMIN1_FALLBACK)
    if admin1_path is None or not admin1_path.exists():
        return mapping

    df = pd.read_csv(
        admin1_path,
        sep="\t",
        header=None,
        names=ADMIN1_COLUMNS,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8",
    )
    eg_rows = df[df["code"].str.startswith("EG.")]
    for _, row in eg_rows.iterrows():
        admin_code = row["code"].split(".", 1)[1].strip()
        canon = normalize_governorate(row["asciiname"] or row["name"])
        if admin_code and canon:
            mapping[admin_code] = canon
    return mapping


def read_geonames_raw(
    eg_txt_path: Path,
    admin1_path: Path | None = None,
    feature_classes: list[str] | None = None,
) -> pd.DataFrame:
    """Read raw headerless EG.txt into a typed DataFrame preserving all original fields.

    If `feature_classes` is provided (e.g. ['P']), filters to those feature classes
    after counting total raw rows.
    """
    if not eg_txt_path.exists():
        raise FileNotFoundError(f"GeoNames raw file not found: {eg_txt_path}")

    df = pd.read_csv(
        eg_txt_path,
        sep="\t",
        header=None,
        names=GEONAMES_COLUMNS,
        dtype=str,
        keep_default_na=False,
        quoting=3,  # QUOTE_NONE — GeoNames files contain unescaped quotes
        encoding="utf-8",
    )

    admin1_map = load_admin1_map(admin1_path)

    # Preserve original raw columns and derive parsed helpers
    df["source_name"] = "geonames"
    df["source_id"] = df["geonameid"].str.strip()
    df["raw_total_rows"] = len(df)

    # Numeric conversions kept safely with errors='coerce'
    df["latitude_num"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude_num"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["population_num"] = pd.to_numeric(df["population"], errors="coerce")
    df["elevation_num"] = pd.to_numeric(df["elevation"], errors="coerce")

    df["governorate"] = (
        df["admin1_code"]
        .str.strip()
        .map(lambda code: admin1_map.get(code, ""))
    )

    if feature_classes:
        keep_set = {fc.strip().upper() for fc in feature_classes}
        df = df[df["feature_class"].str.upper().isin(keep_set)].copy()

    df = df.reset_index(drop=True)
    return df


def extract_geonames_names(df: pd.DataFrame) -> pd.DataFrame:
    """Extract primary English name, primary Arabic name, and alternate-name lists."""
    out = df.copy()
    arabic_lists: list[list[str]] = []
    english_lists: list[list[str]] = []
    primary_ar: list[str] = []
    primary_en: list[str] = []
    alt_counts: list[int] = []

    for row in out.itertuples(index=False):
        name_val = str(getattr(row, "name", "") or "").strip()
        ascii_val = str(getattr(row, "asciiname", "") or "").strip()
        alt_raw = str(getattr(row, "alternatenames", "") or "")
        alt_parts = [p.strip() for p in alt_raw.split(",") if p.strip()]

        # Combine primary + alternates for detection
        all_candidates = [name_val, ascii_val, *alt_parts]
        ar_names = extract_arabic_names(all_candidates)
        en_names = extract_english_names(all_candidates)

        arabic_lists.append(ar_names)
        english_lists.append(en_names)
        primary_ar.append(ar_names[0] if ar_names else "")
        primary_en.append(ascii_val or (en_names[0] if en_names else name_val))
        alt_counts.append(len(set(ar_names) | set(en_names)))

    out["arabic_name"] = primary_ar
    out["english_name"] = primary_en
    out["arabic_alt_names"] = [" | ".join(lst) for lst in arabic_lists]
    out["english_alt_names"] = [" | ".join(lst) for lst in english_lists]
    out["alt_name_count"] = alt_counts
    out["has_arabic_alt"] = [len(lst) > 0 for lst in arabic_lists]
    return out


def load_geonames_dataset(cfg: dict[str, Any], feature_classes: list[str] | None = None) -> pd.DataFrame:
    """High-level loader reading configured raw GeoNames files and extracting names."""
    gn_dir: Path = cfg["_paths"]["geonames_dir"]
    eg_txt = gn_dir / "EG.txt"
    admin1 = gn_dir / "admin1CodesASCII.txt"
    if feature_classes is None:
        feature_classes = cfg.get("sources", {}).get("geonames", {}).get("feature_classes_keep", ["P"])
    raw_df = read_geonames_raw(eg_txt, admin1_path=admin1, feature_classes=feature_classes)
    return extract_geonames_names(raw_df)
