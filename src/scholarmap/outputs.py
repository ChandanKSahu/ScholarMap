"""Generate the four output artefacts: map HTML, data/hierarchy/graph JSONs."""

from __future__ import annotations

from datetime import datetime

import folium
from folium.plugins import MarkerCluster
from tqdm import tqdm

from scholarmap.config import Config
from scholarmap.geocoding import geocode_institution
from scholarmap.utils import format_citations_rounded, md5, save_json


# ---------------------------------------------------------------------------
# Folium map
# ---------------------------------------------------------------------------
def generate_map(cfg: Config, checkpoint: dict, geocode_cache: dict) -> tuple[int, dict]:
    """Create an interactive Leaflet map of citing institutions.

    Returns ``(geocoded_count, institution_coords)`` for downstream use.
    """
    print("\n🗺  Generating citation map …")
    institutions = checkpoint.get("institutions", {})

    m = folium.Map(location=[20, 0], zoom_start=2, tiles="CartoDB positron")
    cluster = MarkerCluster(
        options={
            "maxClusterRadius": 50,
            "spiderfyOnMaxZoom": True,
            "showCoverageOnHover": True,
            "zoomToBoundsOnClick": True,
        }
    ).add_to(m)

    geocoded_count = 0
    institution_coords: dict[str, dict] = {}

    for inst_name, _data in tqdm(institutions.items(), desc="Geocoding"):
        coords = geocode_institution(cfg, inst_name, geocode_cache)
        if not coords:
            continue

        geocoded_count += 1
        institution_coords[inst_name] = coords

        popup_html = (
            '<div style="min-width:220px;font-family:system-ui,sans-serif">'
            f'<h4 style="margin:0 0 8px;color:#494e52">{inst_name}</h4>'
            "</div>"
        )
        folium.Marker(
            location=[coords["lat"], coords["lon"]],
            popup=folium.Popup(popup_html, max_width=320),
            icon=folium.Icon(color="purple", icon="graduation-cap", prefix="fa"),
        ).add_to(cluster)

    m.save(str(cfg.map_output_file))
    print(f"   → Map saved: {cfg.map_output_file}")
    return geocoded_count, institution_coords


# ---------------------------------------------------------------------------
# Data JSON
# ---------------------------------------------------------------------------
def generate_data_json(
    cfg: Config, checkpoint: dict, institution_coords: dict
) -> dict:
    """Write a summary JSON consumed by the Impact / Recognition page."""
    institutions = checkpoint.get("institutions", {})
    total_citations = checkpoint.get("total_citations", 0)
    all_authors_count = checkpoint.get("all_author_count", 0)

    countries: set[str] = set()
    institution_list: list[dict] = []

    for name, data in institutions.items():
        coords = institution_coords.get(name)
        country = coords["country"] if coords else ""
        city = coords.get("city", "") if coords else ""
        if country:
            countries.add(country)

        institution_list.append({
            "name": name,
            "citation_count": data.get("citation_count", 0),
            "author_count": len(data.get("authors", [])),
            "lat": coords["lat"] if coords else None,
            "lon": coords["lon"] if coords else None,
            "city": city,
            "country": country,
            "location": coords.get("address", "") if coords else "",
        })

    institution_list.sort(key=lambda x: x["citation_count"], reverse=True)

    output = {
        "total_citations": total_citations,
        "total_citations_display": format_citations_rounded(total_citations),
        "h_index": checkpoint.get("h_index", 0),
        "unique_authors": all_authors_count,
        "unique_institutions": len(institutions),
        "countries": len(countries),
        "country_list": sorted(countries),
        "institutions": institution_list[:50],
        "last_updated": datetime.now().isoformat(),
    }

    save_json(cfg.data_output_file, output)
    print(f"   → Data JSON saved: {cfg.data_output_file}")
    return output


# ---------------------------------------------------------------------------
# Hierarchy JSON
# ---------------------------------------------------------------------------
def generate_hierarchy_json(
    cfg: Config, checkpoint: dict, institution_coords: dict
) -> None:
    """Write a publications-hierarchy JSON with geo coordinates."""
    pub_hierarchy = checkpoint.get("publications_hierarchy", [])
    for pub in pub_hierarchy:
        for citing in pub.get("citing_papers", []):
            for author in citing.get("authors", []):
                for inst in author.get("institutions", []):
                    coords = institution_coords.get(inst["name"])
                    if coords:
                        inst["city"] = coords.get("city", "")
                        inst["country"] = coords.get("country", "")
                        inst["lat"] = coords.get("lat")
                        inst["lon"] = coords.get("lon")

    save_json(cfg.hierarchy_output_file, {
        "scholar_id": cfg.scholar_id,
        "last_updated": datetime.now().isoformat(),
        "publications": pub_hierarchy,
    })
    print(f"   → Hierarchy JSON saved: {cfg.hierarchy_output_file}")


# ---------------------------------------------------------------------------
# Graph JSON (D3 force-directed)
# ---------------------------------------------------------------------------
def generate_graph_json(
    cfg: Config, checkpoint: dict, institution_coords: dict
) -> dict:
    """Write a nodes + links graph JSON for D3 visualisation."""
    nodes: dict[str, dict] = {}
    links: list[dict] = []

    def add_node(nid: str, label: str, ntype: str, **extra: str) -> None:
        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": label, "type": ntype, **extra}

    for pub in checkpoint.get("publications_hierarchy", []):
        pub_id = f"pub_{md5(pub['title'])}"
        add_node(pub_id, pub["title"], "my_paper", year=pub.get("year", ""))

        for citing in pub.get("citing_papers", []):
            c_id = f"cite_{md5(citing['title'])}"
            add_node(c_id, citing["title"], "citing_paper", year=citing.get("year", ""))
            links.append({"source": c_id, "target": pub_id, "type": "cites"})

            for author in citing.get("authors", []):
                a_id = f"author_{md5(author['name'])}"
                add_node(a_id, author["name"], "author")
                links.append({"source": a_id, "target": c_id, "type": "authored"})

                for inst in author.get("institutions", []):
                    i_id = f"inst_{md5(inst['name'])}"
                    coords = institution_coords.get(inst["name"])
                    country = coords.get("country", "") if coords else inst.get("country", "")
                    city = coords.get("city", "") if coords else inst.get("city", "")
                    add_node(i_id, inst["name"], "institution", city=city, country=country)
                    links.append({"source": a_id, "target": i_id, "type": "affiliated"})

                    if country:
                        co_id = f"country_{md5(country)}"
                        add_node(co_id, country, "country")
                        links.append({"source": i_id, "target": co_id, "type": "located_in"})

    graph = {
        "nodes": list(nodes.values()),
        "links": links,
        "last_updated": datetime.now().isoformat(),
    }
    save_json(cfg.graph_output_file, graph)
    print(f"   → Graph JSON saved: {cfg.graph_output_file}")
    return graph
