#!/usr/bin/env python3
"""
Wikipedia Category Fetcher

Fetches category hierarchy from Wikipedia API for Sunburst visualization.
Supports both static pre-fetch and dynamic API endpoints.
"""

import json
import time
import hashlib
import requests
from pathlib import Path

# Configuration
CACHE_DIR = Path(__file__).parent / ".cache_wikipedia"
USE_CACHE = True
MAX_DEPTH = 3  # Initial static fetch depth
MAX_SUBCATS = 20  # Max subcategories per category

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "SunburstCategoryExplorer/1.0 (github.com/example)"


def get_cache_path(key: str) -> Path:
    """Generate cache file path."""
    CACHE_DIR.mkdir(exist_ok=True)
    key_hash = hashlib.md5(key.encode()).hexdigest()[:12]
    return CACHE_DIR / f"{key_hash}.json"


def cached_request(key: str) -> dict | None:
    """Check cache for previous request."""
    if not USE_CACHE:
        return None
    path = get_cache_path(key)
    if path.exists():
        try:
            return json.loads(path.read_text())
        except:
            return None
    return None


def save_cache(key: str, data: dict):
    """Save response to cache."""
    if USE_CACHE:
        path = get_cache_path(key)
        path.write_text(json.dumps(data))


def get_subcategories(category_name: str) -> list[dict]:
    """
    Fetch subcategories of a Wikipedia category.
    
    Args:
        category_name: Category name without "Category:" prefix
    
    Returns:
        List of {name, title} dicts
    """
    cache_key = f"subcats:{category_name}"
    cached = cached_request(cache_key)
    if cached:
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
        resp = requests.get(
            WIKIPEDIA_API, 
            params=params, 
            headers={"User-Agent": USER_AGENT},
            timeout=10
        )
        data = resp.json()
        
        subcats = []
        for member in data.get("query", {}).get("categorymembers", []):
            title = member["title"].replace("Category:", "")
            subcats.append({
                "name": title,
                "title": member["title"]
            })
        
        save_cache(cache_key, subcats)
        time.sleep(0.2)  # Rate limiting
        return subcats
        
    except Exception as e:
        print(f"⚠️ Error fetching {category_name}: {e}")
        return []


def build_category_tree(root_name: str, depth: int = 0) -> dict:
    """
    Recursively build category tree up to MAX_DEPTH.
    
    Args:
        root_name: Starting category name (without "Category:" prefix)
        depth: Current recursion depth
    
    Returns:
        Tree node dict with children
    """
    print(f"{'  ' * depth}📂 {root_name}")
    
    node = {
        "name": root_name,
        "value": 1,  # Equal arc sizing
    }
    
    if depth >= MAX_DEPTH:
        node["_expandable"] = True  # Mark as expandable for frontend
        return node
    
    subcats = get_subcategories(root_name)
    
    if subcats:
        node["children"] = []
        node["entity_count"] = len(subcats)
        
        for subcat in subcats:
            child = build_category_tree(subcat["name"], depth + 1)
            node["children"].append(child)
    else:
        node["value"] = 1
    
    return node


def main():
    """Build initial category tree from Wikipedia."""
    start_time = time.time()
    
    print("🌐 Wikipedia Category Fetcher")
    print("=" * 50)
    print(f"Starting from: Main_topic_classifications")
    print(f"Max depth: {MAX_DEPTH}")
    print()
    
    # Build tree
    tree = build_category_tree("Main_topic_classifications")
    
    # Wrap in root
    sunburst_data = {
        "name": "Wikipedia",
        "children": tree.get("children", [tree])
    }
    
    # Save
    output_file = Path(__file__).parent / "sunburst_data.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(sunburst_data, f, indent=2)
    
    elapsed = time.time() - start_time
    print(f"\n{'=' * 50}")
    print(f"🎉 Done! Saved to sunburst_data.json")
    print(f"⏱️  Time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
