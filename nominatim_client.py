"""Policy-compliant OpenStreetMap Nominatim Search API client with JSONL caching.

Usage Policy: https://operations.osmfoundation.org/policies/nominatim/
Key safeguards implemented:
1. Strict <= 1 request/second rate limiting (`min_delay_seconds >= 1.0`).
2. Descriptive User-Agent with required real team contact email.
3. Request timeouts and exponential backoff retries on transient errors.
4. Permanent JSONL caching of every API response for deterministic offline runs.
5. Zero network calls when `offline=True` (default).
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from .config import get_nominatim_user_agent
from .date_processing import utc_now_iso


class NominatimRateLimiter:
    """Enforces a strict minimum delay between consecutive HTTP requests."""

    def __init__(self, min_delay_seconds: float = 1.15) -> None:
        if min_delay_seconds < 1.0:
            raise ValueError(
                f"Nominatim usage policy requires at least 1.0s between requests; got {min_delay_seconds}"
            )
        self.min_delay_seconds = float(min_delay_seconds)
        self._last_request_monotonic: float | None = None

    def wait(self) -> float:
        """Sleep if needed to satisfy the minimum inter-request delay; returns seconds waited."""
        now = time.monotonic()
        waited = 0.0
        if self._last_request_monotonic is not None:
            elapsed = now - self._last_request_monotonic
            remaining = self.min_delay_seconds - elapsed
            if remaining > 0:
                time.sleep(remaining)
                waited = remaining
        self._last_request_monotonic = time.monotonic()
        return waited


class NominatimClient:
    """Cached, rate-limited Nominatim Search API client supporting offline mode."""

    def __init__(
        self,
        cache_path: Path,
        base_url: str = "https://nominatim.openstreetmap.org/search",
        user_agent: str = "Team12EgyptGazetteer/1.0",
        min_delay_seconds: float = 1.15,
        timeout_seconds: int = 15,
        max_retries: int = 3,
        retry_backoff_seconds: float = 2.0,
        country_codes: str = "eg",
        max_results: int = 5,
        accept_language: str = "ar,en",
        offline: bool = True,
        logger: logging.Logger | None = None,
    ) -> None:
        self.cache_path = Path(cache_path)
        self.base_url = base_url
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.country_codes = country_codes
        self.max_results = max_results
        self.accept_language = accept_language
        self.offline = offline
        self.log = logger or logging.getLogger("egypt_gazetteer")
        self.rate_limiter = NominatimRateLimiter(min_delay_seconds=min_delay_seconds)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept-Language": self.accept_language,
        })
        self._cache: dict[str, dict[str, Any]] = {}
        self._load_cache()

    @classmethod
    def from_config(
        cls,
        cfg: dict[str, Any],
        offline: bool = True,
        logger: logging.Logger | None = None,
    ) -> "NominatimClient":
        nom = cfg.get("sources", {}).get("nominatim", {})
        cache_file = nom.get("cache_filename", "nominatim_cache.jsonl")
        cache_path = cfg["_paths"]["nominatim_dir"] / cache_file
        if offline:
            # In offline mode, allow reading cache without forcing live email check
            app_name = str(nom.get("app_name", "Team12EgyptGazetteer/1.0")).strip()
            email = str(nom.get("contact_email", "offline@local")).strip()
            ua = f"{app_name} ({email})"
        else:
            ua = get_nominatim_user_agent(cfg)
        return cls(
            cache_path=cache_path,
            base_url=str(nom.get("base_url", "https://nominatim.openstreetmap.org/search")),
            user_agent=ua,
            min_delay_seconds=float(nom.get("min_delay_seconds", 1.15)),
            timeout_seconds=int(nom.get("timeout_seconds", 15)),
            max_retries=int(nom.get("max_retries", 3)),
            retry_backoff_seconds=float(nom.get("retry_backoff_seconds", 2.0)),
            country_codes=str(nom.get("country_codes", "eg")),
            max_results=int(nom.get("max_results", 5)),
            accept_language=str(nom.get("accept_language", "ar,en")),
            offline=offline,
            logger=logger,
        )

    def _load_cache(self) -> None:
        self._cache.clear()
        if not self.cache_path.exists():
            return
        with self.cache_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    key = entry.get("query_key")
                    if key:
                        self._cache[key] = entry
                except json.JSONDecodeError:
                    continue

    def _append_cache(self, entry: dict[str, Any]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self.cache_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._cache[entry["query_key"]] = entry

    @staticmethod
    def make_query_key(query: str) -> str:
        """Create a deterministic normalized cache key for a geocoding query."""
        return " ".join(query.lower().strip().split())

    def search(self, query: str, wiki_source_id: str = "") -> dict[str, Any]:
        """Search Nominatim for `query`, reading from cache first and respecting offline mode."""
        query_clean = " ".join(query.strip().split())
        qkey = self.make_query_key(query_clean)

        if qkey in self._cache:
            return self._cache[qkey]

        if self.offline:
            return {
                "query_key": qkey,
                "query": query_clean,
                "wiki_source_id": wiki_source_id,
                "retrieved_at_utc": "",
                "status": "cache_miss_offline",
                "http_status": None,
                "results": [],
                "error": "Offline mode enabled and query not present in cache.",
            }

        params = {
            "q": query_clean,
            "format": "jsonv2",
            "addressdetails": 1,
            "namedetails": 1,
            "limit": self.max_results,
            "countrycodes": self.country_codes,
        }

        last_err = ""
        http_status: int | None = None
        for attempt in range(1, self.max_retries + 1):
            self.rate_limiter.wait()
            try:
                resp = self.session.get(self.base_url, params=params, timeout=self.timeout_seconds)
                http_status = resp.status_code
                if resp.status_code == 200:
                    data = resp.json()
                    entry = {
                        "query_key": qkey,
                        "query": query_clean,
                        "wiki_source_id": wiki_source_id,
                        "retrieved_at_utc": utc_now_iso(),
                        "status": "ok" if data else "no_results",
                        "http_status": 200,
                        "results": data if isinstance(data, list) else [],
                        "error": "",
                    }
                    self._append_cache(entry)
                    return entry

                if resp.status_code in {429, 500, 502, 503, 504}:
                    last_err = f"HTTP {resp.status_code}"
                    wait_s = self.retry_backoff_seconds * (2 ** (attempt - 1))
                    self.log.warning("Nominatim transient error (%s) for %r; retrying in %.1fs", last_err, query_clean, wait_s)
                    time.sleep(wait_s)
                    continue

                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                break
            except requests.RequestException as exc:
                last_err = str(exc)
                if attempt < self.max_retries:
                    wait_s = self.retry_backoff_seconds * (2 ** (attempt - 1))
                    self.log.warning("Nominatim request error (%s) for %r; retrying in %.1fs", last_err, query_clean, wait_s)
                    time.sleep(wait_s)

        entry = {
            "query_key": qkey,
            "query": query_clean,
            "wiki_source_id": wiki_source_id,
            "retrieved_at_utc": utc_now_iso(),
            "status": "error",
            "http_status": http_status,
            "results": [],
            "error": last_err,
        }
        # Cache permanent errors so repeated runs don't hammer the API
        if http_status not in {429, 500, 502, 503, 504, None}:
            self._append_cache(entry)
        return entry

    def geocode_wikipedia_df(
        self,
        wiki_df: pd.DataFrame,
        max_live_requests: int | None = None,
    ) -> pd.DataFrame:
        """Geocode Wikipedia rows using cache (and live API only when `offline=False`)."""
        live_made = 0
        total = len(wiki_df)
        for idx, row in enumerate(wiki_df.itertuples(index=False), start=1):
            en_name = str(getattr(row, "english_name", "") or "").strip()
            gov = str(getattr(row, "governorate", "") or "").strip()
            src_id = str(getattr(row, "source_id", "") or "").strip()
            if not en_name:
                continue

            query = f"{en_name}, {gov}, Egypt" if gov else f"{en_name}, Egypt"
            qkey = self.make_query_key(query)
            was_cached = qkey in self._cache

            if not was_cached and not self.offline:
                if max_live_requests is not None and live_made >= max_live_requests:
                    self.log.info("Reached max_live_requests=%d cap; stopping live geocoding.", max_live_requests)
                    break
                live_made += 1
                if live_made % 25 == 0 or live_made == 1:
                    self.log.info("Nominatim live geocoding progress: %d requests (row %d/%d)", live_made, idx, total)

            self.search(query, wiki_source_id=src_id)

        return self.cache_to_dataframe()

    def cache_to_dataframe(self) -> pd.DataFrame:
        """Flatten cached Nominatim JSONL responses into a structured candidates DataFrame."""
        rows: list[dict[str, Any]] = []
        for entry in self._cache.values():
            results = entry.get("results", []) or []
            qkey = entry.get("query_key", "")
            query = entry.get("query", "")
            wiki_id = entry.get("wiki_source_id", "")
            retrieved = entry.get("retrieved_at_utc", "")
            status = entry.get("status", "")

            if not results:
                rows.append({
                    "source_name": "nominatim",
                    "source_id": "",
                    "wiki_source_id": wiki_id,
                    "query": query,
                    "query_key": qkey,
                    "candidate_rank": 0,
                    "osm_type": "",
                    "osm_id": "",
                    "place_id_osm": "",
                    "display_name": "",
                    "name": "",
                    "name_ar": "",
                    "name_en": "",
                    "governorate_raw": "",
                    "category": "",
                    "type": "",
                    "importance": None,
                    "latitude_num": None,
                    "longitude_num": None,
                    "retrieved_at_utc": retrieved,
                    "status": status,
                })
                continue

            for rank, res in enumerate(results, start=1):
                osm_type = str(res.get("osm_type", "")).strip()
                osm_id = str(res.get("osm_id", "")).strip()
                addr = res.get("address", {}) or {}
                namedetails = res.get("namedetails", {}) or {}
                gov_raw = (
                    addr.get("state")
                    or addr.get("region")
                    or addr.get("county")
                    or ""
                )
                lat = pd.to_numeric(res.get("lat"), errors="coerce")
                lon = pd.to_numeric(res.get("lon"), errors="coerce")
                imp = pd.to_numeric(res.get("importance"), errors="coerce")

                rows.append({
                    "source_name": "nominatim",
                    "source_id": f"{osm_type}:{osm_id}" if osm_type and osm_id else str(res.get("place_id", "")),
                    "wiki_source_id": wiki_id,
                    "query": query,
                    "query_key": qkey,
                    "candidate_rank": rank,
                    "osm_type": osm_type,
                    "osm_id": osm_id,
                    "place_id_osm": str(res.get("place_id", "")),
                    "display_name": str(res.get("display_name", "")),
                    "name": str(res.get("name", "")),
                    "name_ar": str(namedetails.get("name:ar", "")),
                    "name_en": str(namedetails.get("name:en", "")),
                    "governorate_raw": str(gov_raw),
                    "category": str(res.get("category", "")),
                    "type": str(res.get("type", "")),
                    "importance": None if pd.isna(imp) else float(imp),
                    "latitude_num": None if pd.isna(lat) else float(lat),
                    "longitude_num": None if pd.isna(lon) else float(lon),
                    "retrieved_at_utc": retrieved,
                    "status": status,
                })

        return pd.DataFrame(rows)


def load_nominatim_dataset(cfg: dict[str, Any]) -> pd.DataFrame:
    """Load cached Nominatim candidates strictly offline."""
    client = NominatimClient.from_config(cfg, offline=True)
    return client.cache_to_dataframe()
