"""Low-level helpers: JSON I/O, hashing, formatting."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


# ---------------------------------------------------------------------------
# JSON persistence
# ---------------------------------------------------------------------------
def load_json(path: Path, default: dict | list | None = None) -> dict | list:
    """Load a JSON file, returning *default* (or ``{}``) when missing."""
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default if default is not None else {}


def save_json(path: Path, data: dict | list) -> None:
    """Atomically write *data* as pretty-printed JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------
def md5(text: str) -> str:
    """Return the hex MD5 digest of *text*."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Checkpoint scaffold
# ---------------------------------------------------------------------------
def empty_checkpoint() -> dict:
    return {
        "profile": {},
        "h_index": 0,
        "total_citations": 0,
        "articles": [],
        "citing_papers": {},
        "cites_id_expected": {},
        "author_cache": {},
        "processed_cites_ids": [],
        "institutions": {},
        "publications_hierarchy": [],
        "last_updated": None,
    }


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def format_citations_rounded(total: int) -> str:
    """``945`` → ``'900+'``, ``1089`` → ``'1000+'``."""
    return f"{(total // 100) * 100}+"


# ---------------------------------------------------------------------------
# Text parsing
# ---------------------------------------------------------------------------
def parse_summary_authors(summary: str) -> list[str]:
    """Extract author names from ``'A Smith, B Jones… - Journal, 2023'``."""
    if not summary:
        return []
    parts = summary.split(" - ")
    if not parts:
        return []
    author_part = parts[0]
    names = [n.strip().rstrip("…").strip() for n in author_part.split(",")]
    return [n for n in names if n and len(n) > 1]


def extract_year(summary: str) -> str:
    """Pull a 4-digit year from a summary string."""
    match = re.search(r"\b(19|20)\d{2}\b", summary or "")
    return match.group(0) if match else ""
