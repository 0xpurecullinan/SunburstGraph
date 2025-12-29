# Entity Fetcher - Complete Documentation

> Wikipedia article entity fetcher with popularity ranking for the Sunburst visualization.

## Overview

The `entity_fetcher.py` module enriches sunburst category nodes with **actual Wikipedia articles**, ranked by popularity using pageview data. This transforms the visualization from showing only category hierarchies to revealing the most popular content within each category.

```
Category: "American rock bands"
     ↓
Entities: Foo Fighters (892K), Nirvana (756K), Green Day (543K)...
```

---

## Architecture

```mermaid
flowchart TB
    subgraph Input
        JSON[sunburst_data_filtered.json]
    end
    
    subgraph "Entity Fetcher"
        Config[Config Dataclass]
        Filter[Filtering Engine]
        Cache[Disk Cache]
        
        subgraph "Wikipedia API"
            CatAPI[Category Members API]
            ViewAPI[Pageviews API]
        end
        
        Rank[Ranking Engine]
    end
    
    subgraph Output
        Enriched[sunburst_data_with_entities.json]
    end
    
    JSON --> Config
    Config --> CatAPI
    CatAPI --> ViewAPI
    ViewAPI --> Cache
    ViewAPI --> Filter
    Filter --> Rank
    Rank --> Enriched
```

---

## Module Structure

```
entity_fetcher.py (524 lines)
│
├── Configuration (lines 44-84)
│   ├── @dataclass Config
│   └── API endpoints
│
├── Filtering (lines 86-131)
│   ├── should_skip() - title pattern matching
│   └── filter_entities() - applies all filters
│
├── Caching (lines 134-167)
│   ├── _cache_path() - MD5 hash-based paths
│   ├── cache_get() - with expiry support
│   └── cache_set() - with timestamp
│
├── Wikipedia API (lines 170-266)
│   ├── _fetch_articles_async/sync()
│   └── _fetch_views_async/sync()
│
├── Core Logic (lines 269-363)
│   ├── _date_range() - pageview date range
│   ├── _rank_and_filter() - ranking pipeline
│   ├── get_entities_async/sync()
│   └── get_entities() - public API
│
├── Tree Enrichment (lines 366-451)
│   ├── _count_leaves() - progress tracking
│   ├── _enrich_node_async/sync()
│   ├── _enrich_tree_async/sync()
│   └── enrich_tree() - public API
│
└── CLI (lines 454-524)
    └── main() - argparse entry point
```

---

## Configuration

The module uses a `@dataclass` for type-safe configuration:

```python
@dataclass
class Config:
    # Entity limits
    max_entities: int = 50           # Top N entities per category
    sample_multiplier: int = 3       # Fetch 3x for better ranking
    
    # Pageview settings
    pageview_days: int = 30          # Rolling window for views
    min_views: int = 500             # Filter threshold
    
    # Caching
    cache_dir: Path                  # .cache_entities/
    cache_expiry_hours: int = 24     # Refresh daily
    
    # Performance
    max_concurrent: int = 20         # Async request limit
    request_timeout: int = 15        # Seconds
    
    # Filtering
    skip_lists: bool = True          # "List of..." pages
    skip_disambiguation: bool = True # "(disambiguation)" pages
    skip_meta_pages: bool = True     # Portal, Category, etc.
```

### Configuration via CLI

```bash
python entity_fetcher.py --limit 25 --min-views 1000
```

### Configuration via Code

```python
from entity_fetcher import config, get_entities

config.max_entities = 25
config.min_views = 1000
entities = get_entities("Rock music")
```

---

## Filtering System

### Purpose

Remove "noise" from results to enable **serendipitous discovery**. Users exploring "Music" want "The Beatles", not "List of music genres".

### Filter Patterns

| Pattern Type | Examples | Config Flag |
|--------------|----------|-------------|
| **List pages** | "List of...", "Lists of..." | `skip_lists` |
| **Index pages** | "Index of...", "Outline of...", "Glossary of..." | `skip_meta_pages` |
| **Meta pages** | "Portal:", "Category:", "Template:", "Wikipedia:" | `skip_meta_pages` |
| **Disambiguation** | "(disambiguation)", "(surname)", "(given name)" | `skip_disambiguation` |
| **Low views** | Articles < `min_views` | `min_views` |

### Implementation

```python
_SKIP_PREFIXES = (
    "List of ", "Lists of ", "Index of ", "Outline of ",
    "Glossary of ", "Bibliography of ", "Timeline of ", "Comparison of ",
    "Portal:", "Category:", "Template:", "Wikipedia:", "Help:",
)

_SKIP_SUFFIXES = (
    " (disambiguation)", " (surname)", " (given name)", " (name)",
)

def should_skip(title: str) -> bool:
    if config.skip_lists or config.skip_meta_pages:
        if title.startswith(_SKIP_PREFIXES):
            return True
    if config.skip_disambiguation:
        if title.endswith(_SKIP_SUFFIXES):
            return True
    return False
```

---

## Caching System

### Design Goals

1. **Reduce API calls** - Avoid hitting Wikipedia rate limits
2. **Fast reruns** - Subsequent runs use cached data
3. **Configurable expiry** - Refresh data periodically

### Cache Key Format

| Data Type | Cache Key | Example |
|-----------|-----------|---------|
| Articles | `art:{category}` | `art:Rock music` |
| Pageviews | `pv:{title}` | `pv:The Beatles` |
| Entities | `ent:{category}:{limit}:{min_views}` | `ent:Rock music:50:500` |

### Cache File Structure

```
.cache_entities/
├── a1b2c3d4e5f67890.json  # MD5 hash of key
├── f0e1d2c3b4a59876.json
└── ...
```

Each file contains:
```json
{
  "_ts": "2024-12-29T15:30:00",
  "items": ["Article1", "Article2", ...]
}
```

### Cache Expiry

```python
def cache_get(key: str, max_age_hours: int = None):
    # Returns None if:
    # - File doesn't exist
    # - max_age_hours passed and cache is older
    # - JSON parse error
```

---

## Wikipedia API Integration

### API Endpoints

| Endpoint | Purpose | Rate Limit |
|----------|---------|------------|
| `en.wikipedia.org/w/api.php` | Category members | ~200 req/s |
| `wikimedia.org/api/rest_v1/metrics/pageviews` | Pageview counts | ~100 req/s |

### Category Members API

```python
params = {
    "action": "query",
    "list": "categorymembers",
    "cmtitle": "Category:Rock music",
    "cmtype": "page",      # Only articles, not subcategories
    "cmlimit": 500,        # Max per request
    "format": "json"
}
```

### Pageviews API

```
GET /metrics/pageviews/per-article/en.wikipedia/all-access/all-agents/{title}/daily/{start}/{end}
```

Returns daily view counts:
```json
{
  "items": [
    {"views": 1234, "timestamp": "2024122900"},
    {"views": 5678, "timestamp": "2024122800"},
    ...
  ]
}
```

---

## Async vs Sync Execution

The module auto-selects execution mode based on available dependencies:

```python
try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False
    import requests
```

### Performance Comparison

| Mode | Speed | Concurrency | Use Case |
|------|-------|-------------|----------|
| **Async (aiohttp)** | ~50 req/s | 20 concurrent | Production |
| **Sync (requests)** | ~10 req/s | Sequential | Fallback |

### Async Flow

```python
async def get_entities_async(category, limit):
    async with aiohttp.ClientSession() as session:
        articles = await _fetch_articles_async(session, category)
        
        sem = asyncio.Semaphore(config.max_concurrent)
        tasks = [_fetch_views_async(session, t, sem, dates) for t in sample]
        
        views = {}
        for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks)):
            title, v = await coro
            views[title] = v
    
    return _rank_and_filter(views, limit)
```

---

## Public API

### `get_entities(category: str, limit: int = None) -> list[dict]`

Fetch top entities for a Wikipedia category.

```python
from entity_fetcher import get_entities

entities = get_entities("American singers", limit=10)
# Returns:
# [
#   {"title": "Taylor Swift", "views": 15200000, "rank": 1},
#   {"title": "Beyoncé", "views": 8900000, "rank": 2},
#   ...
# ]
```

### `enrich_tree(tree: dict) -> dict`

Recursively add entities to all leaf nodes in a category tree.

```python
from entity_fetcher import enrich_tree
import json

tree = json.load(open("sunburst_data_filtered.json"))
enriched = enrich_tree(tree)
json.dump(enriched, open("sunburst_data_with_entities.json", "w"))
```

---

## CLI Reference

```
python entity_fetcher.py [OPTIONS]

Options:
  --test CAT         Test with single category (doesn't modify files)
  --limit N          Max entities per category (default: 50)
  --min-views N      Minimum pageview threshold (default: 500)
  --include-lists    Include "List of..." pages
  --include-all      Disable ALL filters (lists, disambiguation, etc.)
  --input FILE       Input JSON file
  --output FILE      Output JSON file

Examples:
  python entity_fetcher.py                      # Full enrichment
  python entity_fetcher.py --test "Music"       # Test single category
  python entity_fetcher.py --min-views 10000    # Only popular articles
  python entity_fetcher.py --include-all        # No filtering
```

---

## Output Data Format

### Before Enrichment

```json
{
  "name": "Rock music",
  "value": 1,
  "_expandable": true
}
```

### After Enrichment

```json
{
  "name": "Rock music",
  "value": 1,
  "_expandable": true,
  "entities": [
    {"title": "Rock music", "views": 73483, "rank": 1},
    {"title": "Rock and roll", "views": 46387, "rank": 2},
    {"title": "Sentimental ballad", "views": 8644, "rank": 3}
  ],
  "entity_count": 15
}
```

---

## Error Handling

| Scenario | Behavior |
|----------|----------|
| Network timeout | Returns empty list, caches `0` views |
| 404 (article not found) | Returns 0 views |
| Invalid JSON response | Silently fails, returns `[]` |
| Cache read error | Treats as cache miss |
| Cache write error | Silently continues |

---

## Testing

```bash
# Run all tests
pytest test_entity_fetcher.py -v

# Run specific test class
pytest test_entity_fetcher.py::TestFiltering -v

# Run with coverage
pytest test_entity_fetcher.py --cov=entity_fetcher
```

### Test Categories

- **Unit Tests**: Filtering, ranking, caching
- **Mock Tests**: API responses, error handling
- **Integration Tests**: Real Wikipedia API (cached)
- **Edge Cases**: Special characters, large numbers

---

## Dependencies

| Package | Purpose | Required |
|---------|---------|----------|
| `aiohttp` | Async HTTP | Optional (recommended) |
| `tqdm` | Progress bars | Optional |
| `requests` | Sync HTTP fallback | Required if no aiohttp |

Install:
```bash
pip install aiohttp tqdm
```

---

## Performance Tips

1. **First run is slow** - Must fetch all pageviews, ~30-60 min for large trees
2. **Subsequent runs are fast** - Cache hit for most data
3. **Clear cache to refresh** - Delete `.cache_entities/` folder
4. **Lower `max_entities`** - Reduces API calls per category
5. **Increase `min_views`** - Filters more, faster ranking
