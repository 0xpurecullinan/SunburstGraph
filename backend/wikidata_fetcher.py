#!/usr/bin/env python3
"""
Wikidata Sunburst Data Fetcher (Wikipedia Categories Edition)

Fetches hierarchical data based on Wikipedia's Top-Level Categories:
https://en.wikipedia.org/wiki/Wikipedia:Contents/Categories

Structure:
Root -> Main Category (e.g., Technology, History) -> Subcategories -> Top Items
"""

import json
import math
import time
import hashlib
from pathlib import Path
from SPARQLWrapper import SPARQLWrapper, JSON

# --- CONFIGURATION ---
# Wikipedia Main Categories mapped to Wikidata Topic QIDs
ROOT_CATEGORIES = {
    "Reference": "Q3",              # General reference (Reference work)
    "Culture": "Q11042",            # Culture
    "Geography": "Q1071",           # Geography
    "Health": "Q12156",             # Health
    "History": "Q309",              # History
    "Human Activities": "Q1914636", # Human activity
    "Mathematics": "Q395",          # Mathematics
    "Science": "Q336",              # Science (Natural & Physical)
    "People": "Q5",                 # Human (People and self)
    "Philosophy": "Q5891",          # Philosophy
    "Religion": "Q9174",            # Religion
    "Society": "Q8425",             # Society
    "Technology": "Q11016",         # Technology
}

TOP_N_RESULTS = 100
MAX_WORKERS = 3
CACHE_DIR = Path(__file__).parent / ".cache_wikidata"
USE_CACHE = True

SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"
sparql = SPARQLWrapper(SPARQL_ENDPOINT)
sparql.setReturnFormat(JSON)
sparql.addCustomHttpHeader("User-Agent", "SunburstVisualizer/2.0 (mailto:dev@example.com)")


def get_cache_path(query: str) -> Path:
    """Generate a cache file path based on query hash."""
    CACHE_DIR.mkdir(exist_ok=True)
    query_hash = hashlib.md5(query.encode()).hexdigest()[:12]
    return CACHE_DIR / f"{query_hash}.json"


def cached_query(query: str) -> dict | None:
    """Check if query result is cached."""
    if not USE_CACHE:
        return None
    cache_path = get_cache_path(query)
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text())
        except:
            return None
    return None


def save_cache(query: str, result: dict):
    """Save query result to cache."""
    if USE_CACHE:
        cache_path = get_cache_path(query)
        cache_path.write_text(json.dumps(result))


def execute_sparql(query: str, timeout: int = 60) -> dict:
    """Execute SPARQL query with caching and error handling."""
    cached = cached_query(query)
    if cached:
        return cached
    
    sparql.setQuery(query)
    sparql.setTimeout(timeout)
    
    try:
        result = sparql.query().convert()
        save_cache(query, result)
        return result
    except Exception as e:
        print(f"⚠️  Query error: {e}")
        return {"results": {"bindings": []}}


def get_top_items_by_category(category_qid: str, category_name: str) -> list:
    """
    Fetch top items (instances or subclasses) for a category root.
    """
    print(f"   📊 Fetching top items for {category_name}...")
    
    # Query: Items that are instance of (P31) OR subclass of (P279) the category
    # Recursion depth constrained to avoid timeouts, or use structure
    # Optimized: Fetch items that DIRECTLY instance or subclass, or 1 level deep
    
    query = f"""
    SELECT ?item ?itemLabel ?sitelinks WHERE {{
      {{ 
        ?item wdt:P31/wdt:P279? wd:{category_qid} .  # Instance of cat or subcat
      }} UNION {{
        ?item wdt:P279 wd:{category_qid} .           # Subclass of cat
      }}
      ?item wikibase:sitelinks ?sitelinks .
      
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
    }}
    ORDER BY DESC(?sitelinks)
    LIMIT {TOP_N_RESULTS}
    """
    
    results = execute_sparql(query)
    entities = []
    seen_names = set()
    
    for res in results["results"]["bindings"]:
        sitelinks = int(res.get("sitelinks", {}).get("value", 1))
        name = res.get("itemLabel", {}).get("value", "Unknown")
        
        if name.startswith("Q") and name[1:].isdigit():
            continue
        if name in seen_names:
            continue
        seen_names.add(name)
        
        entities.append({
            "name": name,
            "value": 1,
            "real_value": sitelinks,
        })
    
    time.sleep(0.5)
    return entities


def get_subcategories(category_qid: str) -> list:
    """
    Get direct subclasses of a category.
    """
    query = f"""
    SELECT ?subclass ?subclassLabel WHERE {{
      ?subclass wdt:P279 wd:{category_qid} .
      ?subclass wikibase:sitelinks ?links .
      FILTER(?links > 10)  # Only meaningful subcategories
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
    }}
    ORDER BY DESC(?links)
    LIMIT 8
    """
    
    results = execute_sparql(query)
    subclasses = []
    
    for res in results["results"]["bindings"]:
        qid = res["subclass"]["value"].split("/")[-1]
        label = res.get("subclassLabel", {}).get("value", qid)
        
        if not (label.startswith("Q") and label[1:].isdigit()):
            subclasses.append({"qid": qid, "label": label})
    
    return subclasses


def build_knowledge_tree() -> dict:
    """
    Build hierarchical tree from Wikipedia Top-Level Categories.
    """
    root = {
        "name": "Wikipedia Knowledge",
        "children": []
    }
    
    for name, qid in ROOT_CATEGORIES.items():
        print(f"\n📚 Processing Category: {name} ({qid})...")
        
        category_node = {
            "name": name,
            "children": []
        }
        
        # 1. Get Top Items directly under this category
        top_items = get_top_items_by_category(qid, name)
        if top_items:
            direct_node = {
                "name": f"Top {name} Concepts",
                "entity_count": len(top_items),
                "children": top_items
            }
            category_node["children"].append(direct_node)
            
        # 2. Get Major Subcategories
        subcats = get_subcategories(qid)
        for sub in subcats:
            sub_items = get_top_items_by_category(sub["qid"], sub["label"])
            if sub_items:
                sub_node = {
                    "name": sub["label"],
                    "entity_count": len(sub_items),
                    "children": sub_items
                }
                category_node["children"].append(sub_node)
        
        # Add totals
        if category_node["children"]:
            category_node["entity_count"] = sum(
                c.get("entity_count", len(c.get("children", []))) 
                for c in category_node["children"]
            )
            root["children"].append(category_node)
    
    return root


def main():
    start_time = time.time()
    
    print("🌐 Wikidata Sunburst Fetcher (Wikipedia Categories)")
    print("=" * 50)
    
    # Build tree
    sunburst_json = build_knowledge_tree()
    
    filename = "sunburst_data.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(sunburst_json, f, indent=2)
    
    elapsed = time.time() - start_time
    print(f"\n{'='*50}")
    print(f"🎉 Success! Data saved to {filename}")
    print(f"⏱️  Total time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
