# ScholarMap

Generate interactive citation maps and force-directed network graphs from a Google Scholar profile.

## Features

- **SerpAPI-powered** — Fetches author profiles, citing papers, and affiliations via the Google Scholar API
- **Nominatim geocoding** — Resolves institutions to coordinates using OpenStreetMap (English locale)
- **Checkpoint-based** — Every batch of API calls is persisted; re-runs skip already-fetched data
- **Four output artefacts:**
  - `citation_map.html` — Interactive Folium/Leaflet map with MarkerCluster
  - `citation_data.json` — Summary statistics for your website
  - `citation_hierarchy.json` — Full publications → citing papers → authors → institutions tree
  - `citation_graph.json` — Nodes + links for a D3 force-directed graph

## Installation

```bash
pip install -e .
```

Or from the repository root:

```bash
pip install -e ScholarMap/
```

## Usage

### CLI

```bash
# Full pipeline (scrape + generate outputs)
scholarmap --scholar-id nfZ5Jc0AAAAJ --api-key YOUR_SERPAPI_KEY

# Regenerate outputs from existing checkpoint (no API calls)
scholarmap --regen

# Custom output directories
scholarmap --output-dir ./assets --data-dir ./data
```

### As a module

```bash
python -m scholarmap --scholar-id nfZ5Jc0AAAAJ
```

### API key resolution

The SerpAPI key is resolved in this order:

1. `--api-key` CLI argument
2. `SERPAPI_KEY` environment variable
3. `~/API Keys/serp_api.txt` file (legacy)

### Options

| Flag             | Default         | Description                                           |
|------------------|-----------------|-------------------------------------------------------|
| `--scholar-id`   | `nfZ5Jc0AAAAJ`  | Google Scholar author ID                              |
| `--api-key`      | *(auto-detect)* | SerpAPI key                                           |
| `--output-dir`   | `assets`        | Directory for generated HTML/JSON                     |
| `--data-dir`     | `data`          | Directory for checkpoint & geocode cache              |
| `--regen`        | `false`         | Skip scraping; regenerate from cached checkpoint      |

## Package structure

```
ScholarMap/
├── pyproject.toml
├── README.md
├── templates/
│   └── citation_graph.html      # D3.js visualisation (standalone)
├── data/                         # Runtime checkpoint & cache (git-ignored)
└── src/scholarmap/
    ├── __init__.py
    ├── __main__.py               # python -m scholarmap
    ├── cli.py                    # Argument parsing & orchestration
    ├── config.py                 # Dataclass-based configuration
    ├── api.py                    # SerpAPI wrapper functions
    ├── geocoding.py              # Nominatim geocoding & institution parsing
    ├── pipeline.py               # Core data-gathering pipeline
    ├── outputs.py                # Map, data, hierarchy, graph generators
    └── utils.py                  # JSON I/O, hashing, formatting helpers
```

## Dependencies

- [folium](https://python-visualization.github.io/folium/) — Interactive maps
- [requests](https://docs.python-requests.org/) — HTTP client
- [tqdm](https://tqdm.github.io/) — Progress bars

## License

MIT
