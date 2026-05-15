"""SerpAPI wrapper functions for Google Scholar endpoints."""

from __future__ import annotations

import time

import requests

from scholarmap.config import Config


# ---------------------------------------------------------------------------
# Low-level request helper
# ---------------------------------------------------------------------------
def serpapi_get(cfg: Config, params: dict) -> dict:
    """Issue a SerpAPI request with automatic retry on HTTP 429."""
    params["api_key"] = cfg.serpapi_key
    resp: requests.Response | None = None

    for attempt in range(cfg.max_retries + 1):
        time.sleep(cfg.serp_delay)
        resp = requests.get(cfg.serpapi_base, params=params, timeout=60)
        if resp.status_code == 429:
            wait = min(2 ** (attempt + 2), 120)
            print(f"  ⏳ Rate-limited (429). Waiting {wait}s … (attempt {attempt + 1})")
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp.json()

    # Final attempt still failed
    if resp is not None:
        resp.raise_for_status()
    return {}


# ---------------------------------------------------------------------------
# High-level Scholar endpoints
# ---------------------------------------------------------------------------
def fetch_author_profile(cfg: Config, scholar_id: str) -> dict:
    """Fetch the full author profile (articles, cited_by, etc.)."""
    return serpapi_get(cfg, {
        "engine": "google_scholar_author",
        "author_id": scholar_id,
        "hl": "en",
        "num": 100,
    })


def fetch_citing_papers(
    cfg: Config,
    cites_id: str,
    expected: int,
    existing: list[dict] | None = None,
) -> list[dict]:
    """Fetch **all** citing papers for *cites_id* with full pagination.

    Resumes from ``len(existing)`` offset when provided.
    """
    all_results: list[dict] = list(existing) if existing else []
    start = len(all_results)
    pages_needed = min(cfg.max_citing_pages, (expected // cfg.results_per_page) + 2)
    pages_done = start // cfg.results_per_page

    for _ in range(pages_done, pages_needed):
        data = serpapi_get(cfg, {
            "engine": "google_scholar",
            "cites": cites_id,
            "hl": "en",
            "num": cfg.results_per_page,
            "start": start,
        })
        results = data.get("organic_results", [])
        if not results:
            break
        all_results.extend(results)

        if "next" not in data.get("serpapi_pagination", {}):
            break
        start += cfg.results_per_page

    return all_results


def fetch_author_affiliation(cfg: Config, author_id: str) -> dict | None:
    """Fetch an author's name + affiliations via ``google_scholar_author``."""
    if not author_id or len(author_id) < 5:
        return None
    try:
        data = serpapi_get(cfg, {
            "engine": "google_scholar_author",
            "author_id": author_id,
            "hl": "en",
        })
        author = data.get("author", {})
        if author:
            return {
                "name": author.get("name", ""),
                "affiliations": author.get("affiliations", ""),
            }
    except Exception as exc:
        print(f"  ⚠ Error fetching author {author_id}: {exc}")
    return None
