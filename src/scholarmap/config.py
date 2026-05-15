"""Runtime configuration resolved from CLI args, env vars, or defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _resolve_api_key(explicit: str | None = None) -> str:
    """Return a SerpAPI key from (in priority order):

    1. *explicit* argument (e.g. passed via ``--api-key``)
    2. ``SERPAPI_KEY`` environment variable
    3. Contents of ``~/API Keys/serp_api.txt`` (legacy convenience path)
    """
    if explicit:
        return explicit.strip()

    from_env = os.environ.get("SERPAPI_KEY", "").strip()
    if from_env:
        return from_env

    legacy = Path.home() / "API Keys" / "serp_api.txt"
    if legacy.exists():
        return legacy.read_text().strip()

    return ""


@dataclass(slots=True)
class Config:
    """Immutable-ish bag of settings consumed by every sub-module."""

    scholar_id: str = "nfZ5Jc0AAAAJ"
    serpapi_key: str = ""

    # Directories
    output_dir: Path = field(default_factory=lambda: Path("assets"))
    data_dir: Path = field(default_factory=lambda: Path("data"))

    # Endpoints
    serpapi_base: str = "https://serpapi.com/search.json"
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"

    # Rate-limiting
    serp_delay: float = 1.2
    nominatim_delay: float = 1.1
    results_per_page: int = 20
    max_citing_pages: int = 50
    max_retries: int = 4

    # Derived paths (set in __post_init__)
    checkpoint_file: Path = field(init=False)
    geocode_cache_file: Path = field(init=False)
    map_output_file: Path = field(init=False)
    data_output_file: Path = field(init=False)
    hierarchy_output_file: Path = field(init=False)
    graph_output_file: Path = field(init=False)

    def __post_init__(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.checkpoint_file = self.data_dir / "citation_checkpoint.json"
        self.geocode_cache_file = self.data_dir / "geocode_cache.json"
        self.map_output_file = self.output_dir / "citation_map.html"
        self.data_output_file = self.output_dir / "citation_data.json"
        self.hierarchy_output_file = self.output_dir / "citation_hierarchy.json"
        self.graph_output_file = self.output_dir / "citation_graph.json"
