"""Nominatim geocoding and institution-name parsing."""

from __future__ import annotations

import time

import requests

from scholarmap.config import Config
from scholarmap.utils import save_json

_NOMINATIM_HEADERS = {
    "User-Agent": "ScholarMap/1.0 (academic-research)",
    "Accept-Language": "en",
}


# ---------------------------------------------------------------------------
# Geocoding
# ---------------------------------------------------------------------------
def _needs_regeocode(entry: dict | None) -> bool:
    """Return ``True`` if a cached entry is missing or has non-English names."""
    if entry is None:
        return True
    country = entry.get("country", "")
    city = entry.get("city", "")
    return not country.isascii() or not city.isascii()


def geocode_institution(cfg: Config, name: str, cache: dict) -> dict | None:
    """Geocode an institution via Nominatim (OpenStreetMap).

    Returns ``{lat, lon, city, country, address}`` with English names.
    Retries previously-failed (``None``) and non-English entries.
    """
    if name in cache and not _needs_regeocode(cache[name]):
        return cache[name]

    query = clean_institution_name(name)
    if not query or len(query) < 3:
        cache[name] = None
        save_json(cfg.geocode_cache_file, cache)
        return None

    try:
        time.sleep(cfg.nominatim_delay)
        resp = requests.get(
            cfg.nominatim_url,
            params={
                "q": query,
                "format": "jsonv2",
                "limit": 1,
                "addressdetails": 1,
                "accept-language": "en",
            },
            headers=_NOMINATIM_HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        results = resp.json()

        if results:
            res = results[0]
            addr = res.get("address", {})
            country = addr.get("country", "")
            city = (
                addr.get("city", "")
                or addr.get("town", "")
                or addr.get("village", "")
                or addr.get("state", "")
            )
            result = {
                "lat": float(res.get("lat", 0)),
                "lon": float(res.get("lon", 0)),
                "address": res.get("display_name", ""),
                "city": city,
                "country": country,
            }
            cache[name] = result
            save_json(cfg.geocode_cache_file, cache)
            return result
    except Exception as exc:
        print(f"  ⚠ Nominatim geocode error for '{query}': {exc}")

    cache[name] = None
    save_json(cfg.geocode_cache_file, cache)
    return None


# ---------------------------------------------------------------------------
# Institution name cleaning / parsing
# ---------------------------------------------------------------------------
def clean_institution_name(raw: str) -> str:
    """Strip job titles, prefixes, and noise from an affiliation string.

    Examples::

        'Research Scientist @ ABB US Corporate Research Center'
            → 'ABB US Corporate Research Center'
        'TU Delft - Senior Lecturer - Zurich University of Applied Sciences'
            → 'TU Delft'
    """
    if "@" in raw:
        raw = raw.split("@", 1)[1].strip()
    if " - " in raw:
        raw = raw.split(" - ")[0].strip()
    if raw.lower().startswith("at "):
        raw = raw[3:].strip()

    prefixes = (
        "professor", "associate professor", "assistant professor",
        "postdoc", "post-doc", "postdoctoral",
        "phd student", "ph.d. student", "doctoral student",
        "research scientist", "senior researcher", "researcher",
        "lecturer", "reader", "fellow",
    )
    lower = raw.lower().strip()
    for prefix in prefixes:
        if lower.startswith(prefix):
            raw = raw[len(prefix):].strip().lstrip(",").lstrip("-").strip()
            lower = raw.lower().strip()
    return raw.strip()


def parse_institution(affiliations_str: str) -> str:
    """Extract the primary institution name from a Scholar affiliations string."""
    if not affiliations_str:
        return ""

    if "@" in affiliations_str:
        affiliations_str = affiliations_str.split("@", 1)[1].strip()

    parts = [p.strip() for p in affiliations_str.split(",")]
    keywords = (
        "university", "universit", "institut", "college", "école",
        "school", "polytechnic", "lab", "center", "centre",
        "academy", "research", "hospital", "corporation",
        "department", "faculty", "national", "federal",
        "ministry", "council", "agency", "organization",
    )
    for part in reversed(parts):
        if any(kw in part.lower() for kw in keywords):
            return part.strip()
    return parts[-1].strip() if parts else ""
