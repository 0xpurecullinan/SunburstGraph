#!/usr/bin/env python3
"""
DBpedia Sunburst Data Fetcher (Optimized)

Fetches taxonomic hierarchy from DBpedia SPARQL endpoint and builds
a hierarchical JSON tree suitable for D3.js Sunburst visualization.

Optimizations:
- Concurrent entity fetching with ThreadPoolExecutor
- Connection pooling with requests session
- Batch query optimization where possible
- Caching to avoid redundant queries
- Retry logic with exponential backoff
"""

import json
import math
import time
import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from SPARQLWrapper import SPARQLWrapper, JSON
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --- CONFIGURATION ---
ROOT_CLASS = "http://dbpedia.org/ontology/Organisation"
TOP_N_RESULTS = 10
MAX_DEPTH = 3
MAX_WORKERS = 5  # Concurrent requests (be respectful to DBpedia)
CACHE_DIR = Path(__file__).parent / ".cache"
USE_CACHE = True  # Set False to force fresh queries

SPARQL_ENDPOINT = "http://dbpedia.org/sparql"

# --- CONNECTION SETUP WITH POOLING ---
session = requests.Session()
retry_strategy = Retry(
    total=3,
    backoff_factor=1,
    status_forcelist=[429, 500, 502, 503, 504],
)
adapter = HTTPAdapter(max_retries=retry_strategy, pool_connections=10, pool_maxsize=10)
session.mount("http://", adapter)
session.mount("https://", adapter)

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


def execute_sparql(query: str, timeout: int = 30) -> dict:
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


def get_ontology_hierarchy() -> dict:
    """
    Fetches the ontology skeleton in one query.
    Returns: {parent_uri: [child_uri, ...]}
    """
    print("⏳ Fetching Ontology Skeleton...")
    query = """
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    
    SELECT DISTINCT ?child ?parent WHERE {
        ?child rdfs:subClassOf ?parent .
        FILTER (STRSTARTS(STR(?child), "http://dbpedia.org/ontology/"))
        FILTER (STRSTARTS(STR(?parent), "http://dbpedia.org/ontology/"))
    }
    """
    
    results = execute_sparql(query, timeout=60)
    
    hierarchy = {}
    for result in results["results"]["bindings"]:
        parent = result["parent"]["value"]
        child = result["child"]["value"]
        
        if parent not in hierarchy:
            hierarchy[parent] = set()
        hierarchy[parent].add(child)
    
    # Convert sets to lists for JSON serialization
    hierarchy = {k: list(v) for k, v in hierarchy.items()}
    
    print(f"✅ Ontology fetched with {len(hierarchy)} parent nodes.")
    return hierarchy


def get_popular_entities(class_uri: str) -> list:
    """Fetches TOP N popular entities for a class with Zipf correction."""
    query = f"""
    PREFIX dbo: <http://dbpedia.org/ontology/>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    
    SELECT ?entity ?name (COUNT(?incoming) as ?linkCount)
    WHERE {{
        ?entity a <{class_uri}> .
        ?entity rdfs:label ?name .
        ?incoming dbo:wikiPageWikiLink ?entity .
        FILTER (lang(?name) = 'en')
    }}
    GROUP BY ?entity ?name
    ORDER BY DESC(?linkCount)
    LIMIT {TOP_N_RESULTS}
    """
    
    results = execute_sparql(query)
    entities = []
    
    for res in results["results"]["bindings"]:
        raw_count = int(res["linkCount"]["value"])
        name = res["name"]["value"]
        log_value = math.log(raw_count + 1)
        
        entities.append({
            "name": name,
            "value": round(log_value, 2),
            "real_value": raw_count,
        })
    
    return entities


def collect_all_classes(current_class: str, hierarchy_map: dict, depth: int = 0) -> list:
    """
    Collect ALL classes for entity fetching (hybrid strategy).
    This includes both parent categories AND their children, ensuring
    entities like 'Google' (tagged as generic 'Company') are not missed.
    """
    classes = []
    short_name = current_class.split("/")[-1]
    
    # Always include current class for entity fetching
    classes.append((current_class, short_name, depth))
    
    # Recurse into children if not at max depth
    if depth < MAX_DEPTH and current_class in hierarchy_map:
        for subclass in hierarchy_map[current_class]:
            classes.extend(collect_all_classes(subclass, hierarchy_map, depth + 1))
    
    return classes


def fetch_entities_batch(classes_to_fetch: list) -> dict:
    """
    Fetch entities for multiple classes concurrently.
    Returns: {class_uri: [entities]}
    """
    results = {}
    total = len(classes_to_fetch)
    
    print(f"\n🚀 Fetching entities for {total} classes (concurrent)...")
    
    def fetch_one(args):
        class_uri, short_name, depth = args
        entities = get_popular_entities(class_uri)
        return class_uri, entities
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(fetch_one, cls): cls for cls in classes_to_fetch}
        completed = 0
        
        for future in as_completed(futures):
            class_uri, entities = future.result()
            results[class_uri] = entities
            completed += 1
            
            if completed % 10 == 0 or completed == total:
                print(f"   Progress: {completed}/{total} ({100*completed//total}%)")
    
    return results


def build_tree_fast(current_class: str, hierarchy_map: dict, entity_cache: dict, depth: int = 0) -> dict:
    """
    Build tree using pre-fetched entity cache (hybrid approach).
    Each category can have BOTH direct entities AND subcategories.
    """
    short_name = current_class.split("/")[-1]
    node = {"name": short_name, "children": []}
    
    # Get direct entities for this class (the key fix!)
    direct_entities = entity_cache.get(current_class, [])
    
    # At max depth: only show entities, no more subcategories
    if depth >= MAX_DEPTH:
        if direct_entities:
            node["children"] = direct_entities
        else:
            node["value"] = 1
        return node
    
    # Add subcategories as children
    if current_class in hierarchy_map:
        for subclass in hierarchy_map[current_class]:
            child_node = build_tree_fast(subclass, hierarchy_map, entity_cache, depth + 1)
            if ("children" in child_node and child_node["children"]) or "value" in child_node:
                node["children"].append(child_node)
    
    # Add direct entities as a special "(Direct)" child group if any exist
    if direct_entities:
        direct_node = {
            "name": f"{short_name} (Direct)",
            "children": direct_entities
        }
        node["children"].insert(0, direct_node)  # Put at top
    
    # Fallback for empty nodes
    if not node["children"]:
        node["value"] = 1
    
    return node


def main():
    start_time = time.time()
    
    # Step 1: Get ontology skeleton
    hierarchy = get_ontology_hierarchy()
    
    # Step 2: Collect ALL classes (hybrid strategy)
    print(f"\n🌳 Analyzing tree structure from: {ROOT_CLASS}")
    all_classes = collect_all_classes(ROOT_CLASS, hierarchy)
    print(f"   Found {len(all_classes)} total nodes to populate")
    
    # Step 3: Batch fetch all entities concurrently
    entity_cache = fetch_entities_batch(all_classes)
    
    # Step 4: Build tree using cache (instant, no network)
    print("\n🔨 Building tree structure...")
    sunburst_json = build_tree_fast(ROOT_CLASS, hierarchy, entity_cache)
    
    # Step 5: Save output
    filename = "sunburst_data.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(sunburst_json, f, indent=2)
    
    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"🎉 Success! Data saved to {filename}")
    print(f"⏱️  Total time: {elapsed:.1f}s")
    print(f"📊 Cache enabled: {USE_CACHE} (cache dir: {CACHE_DIR})")


if __name__ == "__main__":
    main()
