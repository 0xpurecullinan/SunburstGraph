#!/usr/bin/env python3
"""
Wikipedia Entity Fetcher v2.1 (Refactored)

Fetches article entities for categories with popularity ranking based on pageviews.
Enriches the sunburst category tree with top entities per category.

Features:
- Async I/O with aiohttp for fast pageview fetching
- Smart filtering: removes lists, disambiguation, low-view articles
- Disk caching with configurable expiry
- Progress bars with tqdm
- CLI with flexible options
"""

import json
import asyncio
import hashlib
import time
import sys
import re
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import quote
from typing import Optional, Any
from dataclasses import dataclass, field
import argparse

# Optional dependencies
try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False
    import requests

try:
    from tqdm import tqdm
    HAS_TQDM = True
except ImportError:
    HAS_TQDM = False


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class Config:
    """Configuration with sensible defaults for serendipitous exploration."""
    
    # Entity limits
    max_entities: int = 50
    sample_multiplier: int = 3  # Fetch 3x to get good top-N after filtering
    
    # Pageview settings
    pageview_days: int = 30
    min_views: int = 500  # Filter articles with fewer views
    
    # Caching
    cache_dir: Path = field(default_factory=lambda: Path(__file__).parent / ".cache_entities")
    cache_expiry_hours: int = 24
    
    # Performance
    max_concurrent: int = 20
    request_timeout: int = 15
    
    # Filtering (for serendipitous discovery)
    skip_lists: bool = True        # Skip "List of..." pages
    skip_disambiguation: bool = True
    skip_meta_pages: bool = True   # Index, Outline, Glossary, etc.
    
    # Debug
    debug: bool = False


# Global config instance
config = Config()

# API endpoints
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
PAGEVIEWS_API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
USER_AGENT = "SunburstEntityFetcher/2.1 (educational)"


# =============================================================================
# Filtering
# =============================================================================

# Patterns for non-entity pages
_SKIP_PREFIXES = (
    "List of ", "Lists of ", "Index of ", "Outline of ",
    "Glossary of ", "Bibliography of ", "Timeline of ", "Comparison of ",
    "Portal:", "Category:", "Template:", "Wikipedia:", "Help:",
)

_SKIP_SUFFIXES = (
    " (disambiguation)", " (surname)", " (given name)", " (name)",
)


def should_skip(title: str) -> bool:
    """
    Check if title should be filtered out.
    
    Goal: Keep real entities (people, places, works, concepts).
    Skip: Navigation pages, meta-content, disambiguation.
    """
    # Skip list/meta pages
    if config.skip_lists or config.skip_meta_pages:
        if title.startswith(_SKIP_PREFIXES):
            return True
    
    # Skip disambiguation
    if config.skip_disambiguation:
        if title.endswith(_SKIP_SUFFIXES):
            return True
    
    return False


def filter_entities(entities: list[dict]) -> list[dict]:
    """Apply all filters to entity list."""
    result = []
    for e in entities:
        if should_skip(e["title"]):
            continue
        if config.min_views > 0 and e["views"] < config.min_views:
            continue
        result.append(e)
    return result


# =============================================================================
# Caching
# =============================================================================

def _cache_path(key: str) -> Path:
    """Generate cache file path from key."""
    config.cache_dir.mkdir(exist_ok=True)
    h = hashlib.md5(key.encode()).hexdigest()[:16]
    return config.cache_dir / f"{h}.json"


def cache_get(key: str, max_age_hours: int = None) -> Optional[dict]:
    """Load from cache if exists and not expired."""
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        if max_age_hours:
            cached = datetime.fromisoformat(data.get("_ts", "2000-01-01"))
            if datetime.now() - cached > timedelta(hours=max_age_hours):
                return None
        return data
    except Exception:
        return None


def cache_set(key: str, data: dict):
    """Save to cache with timestamp."""
    data["_ts"] = datetime.now().isoformat()
    try:
        _cache_path(key).write_text(json.dumps(data, ensure_ascii=False))
    except Exception:
        pass


# =============================================================================
# Wikipedia API
# =============================================================================

async def _fetch_articles_async(session, category: str) -> list[str]:
    """Fetch article titles in a category (async)."""
    key = f"art:{category}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "items" in cached:
        return cached["items"]
    
    params = {
        "action": "query", "list": "categorymembers",
        "cmtitle": f"Category:{category}", "cmtype": "page",
        "cmlimit": 500, "format": "json"
    }
    
    items = []
    try:
        while True:
            async with session.get(WIKIPEDIA_API, params=params) as r:
                if r.status == 200:
                    data = await r.json()
                    pages = data.get("query", {}).get("categorymembers", [])
                    items.extend([m["title"] for m in pages])
                    
                    # Pagination - stop if we have enough for sampling or no more
                    max_needed = config.max_entities * config.sample_multiplier
                    if "continue" not in data or len(items) >= max_needed:
                        break
                    params["cmcontinue"] = data["continue"]["cmcontinue"]
                else:
                    break
        
        if items:
            cache_set(key, {"items": items})
            return items
    except Exception as e:
        if config.debug:
            print(f"Error fetching articles for {category}: {e}")
    return []


async def _fetch_views_async(session, title: str, sem: asyncio.Semaphore, dates: tuple) -> tuple[str, int]:
    """Fetch pageviews for one article (async)."""
    key = f"pv:{title}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "v" in cached:
        return (title, cached["v"])
    
    encoded = quote(title.replace(" ", "_"), safe="")
    url = f"{PAGEVIEWS_API}/en.wikipedia/all-access/all-agents/{encoded}/daily/{dates[0]}/{dates[1]}"
    
    async with sem:
        try:
            async with session.get(url) as r:
                if r.status == 200:
                    items = (await r.json()).get("items", [])
                    views = sum(i.get("views", 0) for i in items)
                    cache_set(key, {"v": views})
                    return (title, views)
        except Exception:
            pass
    cache_set(key, {"v": 0})
    return (title, 0)


def _fetch_articles_sync(category: str) -> list[str]:
    """Fetch article titles in a category (sync fallback)."""
    key = f"art:{category}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "items" in cached:
        return cached["items"]
    
    params = {
        "action": "query", "list": "categorymembers",
        "cmtitle": f"Category:{category}", "cmtype": "page",
        "cmlimit": 500, "format": "json"
    }
    try:
        r = requests.get(WIKIPEDIA_API, params=params, headers={"User-Agent": USER_AGENT}, timeout=15)
        if r.status_code == 200:
            items = [m["title"] for m in r.json().get("query", {}).get("categorymembers", [])]
            cache_set(key, {"items": items})
            return items
    except Exception:
        pass
    return []


def _fetch_views_sync(title: str, dates: tuple) -> tuple[str, int]:
    """Fetch pageviews for one article (sync fallback)."""
    key = f"pv:{title}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "v" in cached:
        return (title, cached["v"])
    
    encoded = quote(title.replace(" ", "_"), safe="")
    url = f"{PAGEVIEWS_API}/en.wikipedia/all-access/all-agents/{encoded}/daily/{dates[0]}/{dates[1]}"
    
    try:
        time.sleep(0.05)
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=10)
        if r.status_code == 200:
            items = r.json().get("items", [])
            views = sum(i.get("views", 0) for i in items)
            cache_set(key, {"v": views})
            return (title, views)
    except Exception:
        pass
    cache_set(key, {"v": 0})
    return (title, 0)


# =============================================================================
# Core Logic
# =============================================================================

def _date_range() -> tuple[str, str]:
    """Get date range for pageview queries."""
    end = datetime.now()
    start = end - timedelta(days=config.pageview_days)
    return (start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))


def _rank_and_filter(views: dict[str, int], limit: int) -> list[dict]:
    """Build ranked, filtered entity list."""
    entities = [{"title": t, "views": v} for t, v in views.items()]
    filtered = filter_entities(entities)
    ranked = sorted(filtered, key=lambda x: x["views"], reverse=True)[:limit]
    for i, e in enumerate(ranked, 1):
        e["rank"] = i
    return ranked


async def get_entities_async(category: str, limit: int = None) -> list[dict]:
    """Get top entities for category (async)."""
    limit = limit or config.max_entities
    
    # Check cache
    key = f"ent:{category}:{limit}:{config.min_views}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "e" in cached:
        return cached["e"]
    
    # Fetch articles
    timeout = aiohttp.ClientTimeout(total=config.request_timeout)
    connector = aiohttp.TCPConnector(limit=config.max_concurrent, keepalive_timeout=30)
    
    async with aiohttp.ClientSession(
        headers={"User-Agent": USER_AGENT}, timeout=timeout, connector=connector
    ) as session:
        articles = await _fetch_articles_async(session, category)
        if not articles:
            return []
        
        # Sample and fetch views
        sample = articles[:limit * config.sample_multiplier]
        sem = asyncio.Semaphore(config.max_concurrent)
        dates = _date_range()
        
        tasks = [_fetch_views_async(session, t, sem, dates) for t in sample]
        
        views = {}
        if HAS_TQDM:
            for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks), desc="Fetching pageviews"):
                title, v = await coro
                views[title] = v
        else:
            for title, v in await asyncio.gather(*tasks):
                views[title] = v
    
    ranked = _rank_and_filter(views, limit)
    cache_set(key, {"e": ranked, "total": len(articles)})
    return ranked


def get_entities_sync(category: str, limit: int = None) -> list[dict]:
    """Get top entities for category (sync fallback)."""
    limit = limit or config.max_entities
    
    key = f"ent:{category}:{limit}:{config.min_views}"
    cached = cache_get(key, config.cache_expiry_hours)
    if cached and "e" in cached:
        return cached["e"]
    
    articles = _fetch_articles_sync(category)
    if not articles:
        return []
    
    sample = articles[:limit * config.sample_multiplier]
    dates = _date_range()
    
    views = {}
    it = tqdm(sample, desc="Fetching pageviews") if HAS_TQDM else sample
    for title in it:
        _, v = _fetch_views_sync(title, dates)
        views[title] = v
    
    ranked = _rank_and_filter(views, limit)
    cache_set(key, {"e": ranked, "total": len(articles)})
    return ranked


def get_entities(category: str, limit: int = None) -> list[dict]:
    """Get top entities (auto-selects async/sync)."""
    if HAS_AIOHTTP:
        return asyncio.run(get_entities_async(category, limit))
    return get_entities_sync(category, limit)


# =============================================================================
# Tree Enrichment
# =============================================================================

def _count_leaves(node: dict) -> int:
    """Count leaf nodes for progress tracking."""
    if not node.get("children") or node.get("_expandable"):
        return 1
    return sum(_count_leaves(c) for c in node.get("children", []))


async def _enrich_node_async(node: dict, pbar=None) -> int:
    """Enrich single node (async)."""
    count = 0
    is_leaf = not node.get("children") or node.get("_expandable")
    
    if is_leaf and node.get("name"):
        entities = await get_entities_async(node["name"])
        if entities:
            node["entities"] = entities
            node["entity_count"] = len(entities)
            count = 1
        if pbar:
            pbar.update(1)
    
    for child in node.get("children", []):
        count += await _enrich_node_async(child, pbar)
    return count


async def _enrich_tree_async(tree: dict) -> dict:
    """Enrich entire tree (async with parallel processing)."""
    # 1. Collect all leaf nodes
    leaves = []
    def collect(node):
        is_leaf = not node.get("children") or node.get("_expandable")
        if is_leaf and node.get("name"):
            leaves.append(node)
        for child in node.get("children", []):
            collect(child)
    
    collect(tree)
    total = len(leaves)
    print(f"\n🔍 Enriching {total} categories in parallel...")
    
    # 2. Process in batches to avoid overwhelming the API
    sem = asyncio.Semaphore(5) # Process 5 categories concurrently
    
    async def process_leaf(node, pbar=None):
        async with sem:
            entities = await get_entities_async(node["name"])
            if entities:
                node["entities"] = entities
                node["entity_count"] = len(entities)
            if pbar:
                pbar.update(1)
    
    start = time.time()
    if HAS_TQDM:
        with tqdm(total=total, desc="Processing") as pbar:
            tasks = [process_leaf(leaf, pbar) for leaf in leaves]
            await asyncio.gather(*tasks)
    else:
        tasks = [process_leaf(leaf) for leaf in leaves]
        await asyncio.gather(*tasks)
    
    print(f"✅ Enriched tree in {time.time() - start:.1f}s")
    return tree


def _enrich_node_sync(node: dict, pbar=None) -> int:
    """Enrich single node (sync)."""
    count = 0
    is_leaf = not node.get("children") or node.get("_expandable")
    
    if is_leaf and node.get("name"):
        entities = get_entities_sync(node["name"])
        if entities:
            node["entities"] = entities
            node["entity_count"] = len(entities)
            count = 1
        if pbar:
            pbar.update(1)
    
    for child in node.get("children", []):
        count += _enrich_node_sync(child, pbar)
    return count


def _enrich_tree_sync(tree: dict) -> dict:
    """Enrich entire tree (sync)."""
    total = _count_leaves(tree)
    print(f"\n🔍 Enriching {total} categories...")
    
    start = time.time()
    if HAS_TQDM:
        with tqdm(total=total, desc="Processing") as pbar:
            count = _enrich_node_sync(tree, pbar)
    else:
        count = _enrich_node_sync(tree)
    
    print(f"✅ Enriched {count} categories in {time.time() - start:.1f}s")
    return tree


def enrich_tree(tree: dict) -> dict:
    """Enrich tree (auto-selects async/sync)."""
    if HAS_AIOHTTP:
        return asyncio.run(_enrich_tree_async(tree))
    return _enrich_tree_sync(tree)


# =============================================================================
# CLI
# =============================================================================

def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Wikipedia Entity Fetcher - Add articles to sunburst categories",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python entity_fetcher.py                              # Enrich tree (filtered)
  python entity_fetcher.py --test "Music"               # Test single category  
  python entity_fetcher.py --min-views 1000             # Higher threshold
  python entity_fetcher.py --include-all                # Disable ALL filters
  python entity_fetcher.py --include-lists              # Allow list pages only
  python entity_fetcher.py --include-disambiguation     # Allow disambiguation pages
  python entity_fetcher.py --include-meta-pages         # Allow Portal/Index pages
  python entity_fetcher.py --no-min-views               # No view count filter
  
Filter Modes:
  Default:  Filters out lists, disambiguation, meta-pages, and low-view (<500) articles
  --include-all: Shows EVERYTHING from Wikipedia API with no filtering
"""
    )
    parser.add_argument("--test", metavar="CAT", help="Test single category")
    parser.add_argument("--limit", type=int, default=50, help="Max entities (default: 50)")
    parser.add_argument("--min-views", type=int, default=500, help="Min views threshold (default: 500)")
    parser.add_argument("--no-min-views", action="store_true", help="Disable view count filter")
    parser.add_argument("--include-lists", action="store_true", help="Include 'List of...' pages")
    parser.add_argument("--include-disambiguation", action="store_true", help="Include disambiguation pages")
    parser.add_argument("--include-meta-pages", action="store_true", help="Include Portal/Index/Outline pages")
    parser.add_argument("--include-all", action="store_true", help="Disable ALL filters (shows everything)")
    parser.add_argument("--input", metavar="FILE", help="Input JSON file")
    parser.add_argument("--output", metavar="FILE", help="Output JSON file")
    
    args = parser.parse_args()
    
    # Apply config - order matters (--include-all overrides individual flags)
    config.max_entities = args.limit
    config.min_views = args.min_views
    
    # Individual filter toggles
    if args.include_lists:
        config.skip_lists = False
    if args.include_disambiguation:
        config.skip_disambiguation = False
    if args.include_meta_pages:
        config.skip_meta_pages = False
    if args.no_min_views:
        config.min_views = 0
    
    # Master switch - disable ALL filtering
    if args.include_all:
        config.skip_lists = False
        config.skip_disambiguation = False
        config.skip_meta_pages = False
        config.min_views = 0
    
    print("📚 Wikipedia Entity Fetcher v2.1")
    print("=" * 40)
    print(f"Mode: {'Async' if HAS_AIOHTTP else 'Sync'}")
    print(f"Limit: {config.max_entities} | Min views: {config.min_views:,}")
    print(f"Filters: lists={config.skip_lists}, disambig={config.skip_disambiguation}, meta={config.skip_meta_pages}")
    print()
    
    if args.test:
        print(f"🧪 Testing: {args.test}\n")
        entities = get_entities(args.test, limit=15)
        print(f"Found {len(entities)} entities:\n")
        for e in entities:
            print(f"  {e['rank']:2}. {e['title'][:45]:<45} {e['views']:>10,} views")
        return
    
    # Full enrichment
    infile = Path(args.input) if args.input else Path(__file__).parent / "sunburst_data_filtered.json"
    outfile = Path(args.output) if args.output else Path(__file__).parent / "sunburst_data_with_entities.json"
    
    if not infile.exists():
        print(f"❌ Not found: {infile}")
        sys.exit(1)
    
    print(f"📂 {infile.name} → {outfile.name}")
    tree = json.loads(infile.read_text())
    enriched = enrich_tree(tree)
    outfile.write_text(json.dumps(enriched, indent=2, ensure_ascii=False))
    print(f"\n🎉 Saved to {outfile.name}")


if __name__ == "__main__":
    main()
