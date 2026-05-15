"""Command-line interface for ScholarMap."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scholarmap import __version__
from scholarmap.config import Config, _resolve_api_key
from scholarmap.outputs import (
    generate_data_json,
    generate_graph_json,
    generate_hierarchy_json,
    generate_map,
)
from scholarmap.pipeline import run_pipeline
from scholarmap.utils import empty_checkpoint, load_json, save_json


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="scholarmap",
        description="Generate interactive citation maps and network graphs from Google Scholar.",
    )
    p.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}",
    )
    p.add_argument(
        "--scholar-id",
        default="nfZ5Jc0AAAAJ",
        help="Google Scholar author ID (default: %(default)s)",
    )
    p.add_argument(
        "--api-key",
        default=None,
        help="SerpAPI key (overrides SERPAPI_KEY env var and ~/API Keys/serp_api.txt)",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=Path("assets"),
        help="Directory for generated HTML/JSON outputs (default: %(default)s)",
    )
    p.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Directory for checkpoint & geocode cache (default: %(default)s)",
    )
    p.add_argument(
        "--regen",
        action="store_true",
        help="Skip scraping; regenerate outputs from existing checkpoint",
    )
    return p


def main(argv: list[str] | None = None) -> None:
    """Entry point for ``scholarmap`` CLI and ``python -m scholarmap``."""
    args = _build_parser().parse_args(argv)

    cfg = Config(
        scholar_id=args.scholar_id,
        serpapi_key=_resolve_api_key(args.api_key),
        output_dir=args.output_dir,
        data_dir=args.data_dir,
    )

    print("=" * 60)
    print("  ScholarMap — Citation Map Generator")
    print("=" * 60)

    checkpoint = load_json(cfg.checkpoint_file, empty_checkpoint())
    geocode_cache = load_json(cfg.geocode_cache_file, {})

    if args.regen:
        print("\n♻️  --regen: skipping scrape, regenerating outputs from checkpoint\n")
    else:
        if not cfg.serpapi_key:
            sys.exit(
                "ERROR: No SerpAPI key found. Provide one via --api-key, "
                "SERPAPI_KEY env var, or ~/API Keys/serp_api.txt"
            )

        cached_authors = len(checkpoint.get("author_cache", {}))
        cached_cites = len(checkpoint.get("processed_cites_ids", []))
        cached_papers = sum(len(v) for v in checkpoint.get("citing_papers", {}).values())
        print(
            f"\n📦 Checkpoint: {cached_cites} cites_ids, "
            f"{cached_papers} citing papers, {cached_authors} authors\n"
        )

        try:
            checkpoint = run_pipeline(cfg, checkpoint)
        except KeyboardInterrupt:
            print("\n⏸  Interrupted — saving checkpoint …")
            save_json(cfg.checkpoint_file, checkpoint)
            print("   Saved. Re-run to continue.")
            return

    # --- Outputs ---
    print("\n" + "-" * 60)
    print("  Generating outputs")
    print("-" * 60)

    geocoded_count, institution_coords = generate_map(cfg, checkpoint, geocode_cache)
    data = generate_data_json(cfg, checkpoint, institution_coords)
    generate_hierarchy_json(cfg, checkpoint, institution_coords)
    graph = generate_graph_json(cfg, checkpoint, institution_coords)

    # --- Summary ---
    print("\n" + "=" * 60)
    print("  Summary")
    print("=" * 60)
    total_scraped = sum(len(v) for v in checkpoint.get("citing_papers", {}).values())
    print(f"  Total citations  : {data['total_citations']} ({data['total_citations_display']})")
    print(f"  Papers scraped   : {total_scraped}")
    print(f"  h-index          : {data['h_index']}")
    print(f"  Citing authors   : {data['unique_authors']}")
    print(f"  Institutions     : {data['unique_institutions']}")
    print(f"  Countries        : {data['countries']}")
    print(f"  Geocoded on map  : {geocoded_count}")
    print(f"  Graph nodes      : {len(graph['nodes'])}")
    print(f"  Graph links      : {len(graph['links'])}")
    print(f"\n  Files:")
    print(f"    {cfg.map_output_file}")
    print(f"    {cfg.data_output_file}")
    print(f"    {cfg.hierarchy_output_file}")
    print(f"    {cfg.graph_output_file}")
    print("\n✅ Done!")


if __name__ == "__main__":
    main()
