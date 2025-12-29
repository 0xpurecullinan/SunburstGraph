#!/usr/bin/env python3
"""
Wikipedia Category Fetcher (Optimized)

Fetches category hierarchy from Wikipedia API for Sunburst visualization.
Uses concurrent requests and efficient caching for fast fetching.
"""

import json
import time
import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import requests

# Configuration
CACHE_DIR = Path(__file__).parent / ".cache_wikipedia"
USE_CACHE = True
MAX_DEPTH = 3
MAX_SUBCATS = 500  # Fetch all (no artificial limit)
MAX_WORKERS = 8  # Parallel request threads

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "SunburstCategoryExplorer/1.0 (github.com/example)"

# Reusable session for connection pooling
session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT})


def get_cache_path(key: str) -> Path:
    """Generate cache file path."""
    CACHE_DIR.mkdir(exist_ok=True)
    return CACHE_DIR / f"{hashlib.md5(key.encode()).hexdigest()[:12]}.json"


def load_cache(key: str) -> list | None:
    """Load from disk cache."""
    if not USE_CACHE:
        return None
    path = get_cache_path(key)
    if path.exists():
        try:
            return json.loads(path.read_text())
        except:
            pass
    return None


def save_cache(key: str, data: list):
    """Save to disk cache."""
    if USE_CACHE:
        get_cache_path(key).write_text(json.dumps(data))


def fetch_subcategories(category_name: str) -> list[str]:
    """
    Fetch subcategory names for a category. Returns list of names only.
    """
    cache_key = f"sub:{category_name}"
    cached = load_cache(cache_key)
    if cached is not None:
        return cached
    
    params = {
        "action": "query",
        "list": "categorymembers",
        "cmtitle": f"Category:{category_name}",
        "cmtype": "subcat",
        "cmlimit": MAX_SUBCATS,
        "format": "json"
    }
    
    try:
        resp = session.get(WIKIPEDIA_API, params=params, timeout=10)
        members = resp.json().get("query", {}).get("categorymembers", [])
        names = [m["title"].replace("Category:", "") for m in members]
        save_cache(cache_key, names)
        return names
    except Exception as e:
        print(f"⚠️ {category_name}: {e}")
        return []


# Global set to track visited categories (prevents cycles and duplicates)
visited_categories = set()


def build_tree_parallel(root_name: str, depth: int = 0) -> dict | None:
    """
    Build category tree with parallel fetching at each level.
    Skips already-visited categories to prevent duplicates and cycles.
    """
    # Cycle/duplicate detection
    if root_name in visited_categories:
        return None  # Skip - already processed via another path
    
    visited_categories.add(root_name)
    node = {"name": root_name, "value": 1}
    
    if depth >= MAX_DEPTH:
        node["_expandable"] = True
        return node
    
    subcats = fetch_subcategories(root_name)
    if not subcats:
        return node
    
    node["entity_count"] = len(subcats)
    
    # Parallel fetch children at this level
    if depth < MAX_DEPTH - 1:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {
                executor.submit(build_tree_parallel, name, depth + 1): name 
                for name in subcats
            }
            children = []
            for future in as_completed(futures):
                try:
                    result = future.result()
                    if result is not None:  # Skip None (duplicates)
                        children.append(result)
                except Exception as e:
                    print(f"⚠️ {futures[future]}: {e}")
            node["children"] = children if children else None
    else:
        # Last level - simple iteration, still check for duplicates
        children = []
        for name in subcats:
            if name not in visited_categories:
                visited_categories.add(name)
                children.append({"name": name, "value": 1, "_expandable": True})
        node["children"] = children if children else None
    
    # Remove empty children key
    if not node.get("children"):
        node.pop("children", None)
    
    return node



def count_nodes(node: dict) -> int:
    """Count total nodes in tree."""
    total = 1
    for child in node.get("children", []):
        total += count_nodes(child)
    return total


def main():
    """Build category tree from Wikipedia."""
    global visited_categories
    visited_categories.clear()  # Reset for fresh run
    
    start = time.time()
    
    # The 13 main categories from Wikipedia:Contents/Categories
    # https://en.wikipedia.org/wiki/Wikipedia:Contents/Categories
    ROOT_CATEGORIES = [
        "Culture",
        "Geography",
        "Health",
        "History",
        "Human_activities",
        "Mathematics",
        "Nature",
        "People",
        "Philosophy",
        "Religion",
        "Society",
        "Technology",
        "Reference_works",
    ]
    
    print("🌐 Wikipedia Category Fetcher (Deduplicated)")
    print("=" * 50)
    print(f"Roots: {len(ROOT_CATEGORIES)} main categories | Depth: {MAX_DEPTH} | Workers: {MAX_WORKERS}")
    print()

    
    # Build trees for each root category in parallel
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(build_tree_parallel, cat, 0): cat 
            for cat in ROOT_CATEGORIES
        }
        
        children = []
        for future in as_completed(futures):
            try:
                children.append(future.result())
                print(f"✓ {futures[future]}")
            except Exception as e:
                print(f"⚠️ {futures[future]}: {e}")
    
    sunburst_data = {
        "name": "Wikipedia",
        "children": children
    }
    
    output = Path(__file__).parent / "sunburst_dataNOTOP20.json"
    output.write_text(json.dumps(sunburst_data, indent=2))
    
    elapsed = time.time() - start
    node_count = count_nodes(sunburst_data)
    unique_count = len(visited_categories)
    
    print(f"\n{'=' * 50}")
    print(f"🎉 Done! {node_count} nodes in tree")
    print(f"📊 {unique_count} unique categories (duplicates prevented)")
    print(f"⏱️  Completed in {elapsed:.1f}s")
    print(f"📄 Saved to {output.name}")


if __name__ == "__main__":
    main()

