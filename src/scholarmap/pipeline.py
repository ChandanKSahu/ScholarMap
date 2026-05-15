"""Core data-gathering pipeline: profile → citing papers → affiliations → institutions."""

from __future__ import annotations

from datetime import datetime

from tqdm import tqdm

from scholarmap.api import (
    fetch_author_affiliation,
    fetch_author_profile,
    fetch_citing_papers,
)
from scholarmap.config import Config
from scholarmap.geocoding import parse_institution
from scholarmap.utils import parse_summary_authors, extract_year, save_json


def run_pipeline(cfg: Config, checkpoint: dict) -> dict:
    """Execute the full scraping pipeline, persisting progress after each batch."""

    # ── Step 1: Fetch own profile ─────────────────────────────────────
    if not checkpoint.get("articles"):
        print("📥 Fetching author profile …")
        profile_data = fetch_author_profile(cfg, cfg.scholar_id)
        author_info = profile_data.get("author", {})
        cited_by_table = profile_data.get("cited_by", {}).get("table", [])

        total_citations = 0
        h_index = 0
        for row in cited_by_table:
            if "citations" in row:
                total_citations = row["citations"].get("all", 0)
            if "h_index" in row:
                h_index = row["h_index"].get("all", 0)

        checkpoint["profile"] = author_info
        checkpoint["h_index"] = h_index
        checkpoint["total_citations"] = total_citations
        checkpoint["articles"] = profile_data.get("articles", [])
        checkpoint["last_updated"] = datetime.now().isoformat()
        save_json(cfg.checkpoint_file, checkpoint)
        print(
            f"   → {author_info.get('name')}, h-index={h_index}, "
            f"citations={total_citations}, articles={len(checkpoint['articles'])}"
        )
    else:
        print(
            f"✅ Profile cached ({len(checkpoint['articles'])} articles, "
            f"h-index={checkpoint.get('h_index')}, "
            f"citations={checkpoint.get('total_citations')})"
        )

    # ── Step 2: Fetch citing papers (full pagination) ─────────────────
    processed_cites_ids: set[str] = set(checkpoint.get("processed_cites_ids", []))
    citing_papers_cache: dict[str, list] = checkpoint.get("citing_papers", {})
    cites_id_expected: dict[str, int] = checkpoint.get("cites_id_expected", {})

    articles_with_citations = [
        a for a in checkpoint["articles"]
        if a.get("cited_by", {}).get("cites_id")
    ]

    to_fetch: list[dict] = []
    for article in articles_with_citations:
        cites_id = article["cited_by"]["cites_id"]
        expected = article["cited_by"].get("value", 0)
        cites_id_expected[cites_id] = expected

        if cites_id not in processed_cites_ids:
            to_fetch.append(article)
        elif len(citing_papers_cache.get(cites_id, [])) < expected:
            print(
                f"   ↻ Re-fetching '{article.get('title', '?')[:50]}' "
                f"(had {len(citing_papers_cache.get(cites_id, []))}/{expected})"
            )
            processed_cites_ids.discard(cites_id)
            to_fetch.append(article)

    checkpoint["cites_id_expected"] = cites_id_expected

    total_scraped_before = sum(len(v) for v in citing_papers_cache.values())
    print(f"\n📄 {len(to_fetch)} articles to fetch ({total_scraped_before} papers already cached)")

    for article in tqdm(to_fetch, desc="Fetching citing papers"):
        cites_id = article["cited_by"]["cites_id"]
        expected = article["cited_by"].get("value", 0)
        title = article.get("title", "?")[:55]
        print(f"\n   → '{title}' (expected={expected})")

        existing = citing_papers_cache.get(cites_id, [])
        try:
            papers = fetch_citing_papers(cfg, cites_id, expected, existing=existing)
            citing_papers_cache[cites_id] = papers
            processed_cites_ids.add(cites_id)
            print(f"     Fetched {len(papers)} citing papers")
        except Exception as exc:
            print(f"     ⚠ Error: {exc}")
            continue

        checkpoint["citing_papers"] = citing_papers_cache
        checkpoint["processed_cites_ids"] = list(processed_cites_ids)
        save_json(cfg.checkpoint_file, checkpoint)

    total_scraped = sum(len(v) for v in citing_papers_cache.values())
    total_expected = sum(cites_id_expected.values())
    print(f"\n   Total citing papers: {total_scraped} scraped / {total_expected} expected")

    # ── Step 3: Resolve author affiliations ───────────────────────────
    author_cache: dict[str, dict] = checkpoint.get("author_cache", {})

    author_ids_to_fetch: dict[str, str] = {}
    for papers in citing_papers_cache.values():
        for paper in papers:
            for author in paper.get("publication_info", {}).get("authors", []):
                aid = author.get("author_id", "")
                aname = author.get("name", "")
                if aid and aid not in author_cache and aid not in author_ids_to_fetch:
                    author_ids_to_fetch[aid] = aname

    print(
        f"\n👤 {len(author_ids_to_fetch)} new authors to look up "
        f"({len(author_cache)} already cached)"
    )

    fetched = 0
    for aid, aname in tqdm(author_ids_to_fetch.items(), desc="Resolving authors"):
        result = fetch_author_affiliation(cfg, aid)
        author_cache[aid] = result if result else {"name": aname, "affiliations": ""}
        fetched += 1
        if fetched % 25 == 0:
            checkpoint["author_cache"] = author_cache
            save_json(cfg.checkpoint_file, checkpoint)

    checkpoint["author_cache"] = author_cache
    save_json(cfg.checkpoint_file, checkpoint)

    # ── Step 4: Build institutions + hierarchy ────────────────────────
    print("\n🏛  Building institution map …")
    institutions: dict[str, dict] = {}
    publications_hierarchy: list[dict] = []
    all_author_names: set[str] = set()

    for article in checkpoint["articles"]:
        cites_id = article.get("cited_by", {}).get("cites_id", "")
        pub_entry: dict = {
            "title": article.get("title", ""),
            "year": article.get("year", ""),
            "publication": article.get("publication", ""),
            "num_citations": article.get("cited_by", {}).get("value", 0),
            "citing_papers": [],
        }

        for paper in citing_papers_cache.get(cites_id, []):
            pub_info = paper.get("publication_info", {})
            authors_in_paper = pub_info.get("authors", [])
            summary = pub_info.get("summary", "")
            summary_authors = parse_summary_authors(summary)

            citing_entry: dict = {
                "title": paper.get("title", ""),
                "year": extract_year(summary),
                "authors": [],
            }

            processed_names: set[str] = set()
            for author in authors_in_paper:
                aid = author.get("author_id", "")
                aname = author.get("name", "")
                cached = author_cache.get(aid, {})
                full_name = cached.get("name", aname) if cached else aname
                affiliation_str = cached.get("affiliations", "") if cached else ""
                institution = parse_institution(affiliation_str)

                author_entry = {"name": full_name, "institutions": []}
                all_author_names.add(full_name)
                processed_names.add(aname)

                if institution:
                    author_entry["institutions"].append({"name": institution})
                    if institution not in institutions:
                        institutions[institution] = {"authors": [], "citation_count": 0}
                    if full_name not in institutions[institution]["authors"]:
                        institutions[institution]["authors"].append(full_name)
                    institutions[institution]["citation_count"] += 1

                citing_entry["authors"].append(author_entry)

            for sa_name in summary_authors:
                if sa_name not in processed_names:
                    all_author_names.add(sa_name)
                    citing_entry["authors"].append({"name": sa_name, "institutions": []})

            pub_entry["citing_papers"].append(citing_entry)
        publications_hierarchy.append(pub_entry)

    checkpoint["institutions"] = {
        k: {"authors": v["authors"], "citation_count": v["citation_count"]}
        for k, v in institutions.items()
    }
    checkpoint["publications_hierarchy"] = publications_hierarchy
    checkpoint["all_author_count"] = len(all_author_names)
    save_json(cfg.checkpoint_file, checkpoint)

    print(f"   → {len(institutions)} institutions, {len(all_author_names)} unique citing authors")
    return checkpoint
