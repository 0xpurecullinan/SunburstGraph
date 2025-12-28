#!/usr/bin/env python3
"""
Wikidata Sunburst Data Fetcher

Fetches hierarchical data from Wikidata SPARQL endpoint for D3.js Sunburst visualization.

Advantages over DBpedia:
- P452 (industry) allows filtering by business sector
- P31 (instance of) for precise type matching
- P279 (subclass of) for taxonomy traversal
- Better maintained and more complete data
"""

import json
import math
import time
import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from SPARQLWrapper import SPARQLWrapper, JSON

# --- CONFIGURATION ---
# Industry codes (Wikidata Q-IDs)
INDUSTRIES = {
    "technology": "Q11661",      # Information technology industry
    "finance": "Q43015",         # Financial services
    "retail": "Q126793",         # Retail trade
    "automotive": "Q190117",     # Automotive industry
    "entertainment": "Q173799",  # Entertainment industry
    "healthcare": "Q189458",     # Health care industry
    "energy": "Q11451",          # Energy industry
    "telecommunications": "Q1364107",  # Telecommunications industry
}

# Choose which industries to include (or "all" for all of them)
SELECTED_INDUSTRIES = ["technology", "finance", "automotive", "entertainment"]
TOP_N_RESULTS = 100  # Increased for scrollable sunburst demo
MAX_WORKERS = 3  # Wikidata is stricter on rate limiting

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


def get_companies_by_industry(industry_qid: str, industry_name: str) -> list:
    """
    Fetch top companies in a specific industry, ranked by sitelinks (popularity proxy).
    """
    print(f"   📊 Fetching {industry_name} companies...")
    
    query = f"""
    SELECT ?company ?companyLabel ?sitelinks WHERE {{
      ?company wdt:P31/wdt:P279* wd:Q4830453 .  # instance of business or subclass
      ?company wdt:P452 wd:{industry_qid} .      # industry = specified
      ?company wikibase:sitelinks ?sitelinks .   # popularity metric
      
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
    }}
    ORDER BY DESC(?sitelinks)
    LIMIT {TOP_N_RESULTS}
    """
    
    results = execute_sparql(query)
    entities = []
    seen_names = set()  # Deduplication
    
    for res in results["results"]["bindings"]:
        sitelinks = int(res.get("sitelinks", {}).get("value", 1))
        name = res.get("companyLabel", {}).get("value", "Unknown")
        
        # Skip if name is just a Q-ID (no English label)
        if name.startswith("Q") and name[1:].isdigit():
            continue
        
        # Skip duplicates
        if name in seen_names:
            continue
        seen_names.add(name)
        
        # EQUAL ARCS: Use uniform value=1 (no log scaling)
        # real_value still stores popularity for tooltips
        entities.append({
            "name": name,
            "value": 1,  # Uniform size for all arcs
            "real_value": sitelinks,
        })
    
    time.sleep(0.5)  # Rate limiting
    return entities


def get_industry_subclasses(industry_qid: str) -> list:
    """
    Get subclasses/subdivisions of an industry for deeper hierarchy.
    """
    query = f"""
    SELECT ?subclass ?subclassLabel WHERE {{
      ?subclass wdt:P279 wd:{industry_qid} .
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
    }}
    LIMIT 10
    """
    
    results = execute_sparql(query)
    subclasses = []
    
    for res in results["results"]["bindings"]:
        qid = res["subclass"]["value"].split("/")[-1]
        label = res.get("subclassLabel", {}).get("value", qid)
        
        if not (label.startswith("Q") and label[1:].isdigit()):
            subclasses.append({"qid": qid, "label": label})
    
    return subclasses


def build_industry_tree() -> dict:
    """
    Build a hierarchical tree organized by industry sectors.
    """
    root = {
        "name": "Global Companies",
        "children": []
    }
    
    for industry_key in SELECTED_INDUSTRIES:
        if industry_key not in INDUSTRIES:
            continue
            
        industry_qid = INDUSTRIES[industry_key]
        industry_name = industry_key.title()
        
        print(f"\n🏭 Processing {industry_name} industry...")
        
        industry_node = {
            "name": industry_name,
            "children": []
        }
        
        # Get top companies in this industry
        companies = get_companies_by_industry(industry_qid, industry_name)
        
        if companies:
            # Add companies directly under industry with count
            direct_node = {
                "name": f"{industry_name} Leaders",
                "entity_count": len(companies),  # Add count
                "children": companies
            }
            industry_node["children"].append(direct_node)
        
        # Try to get industry subdivisions
        subclasses = get_industry_subclasses(industry_qid)
        
        for subclass in subclasses[:5]:  # Limit subdivisions
            sub_companies = get_companies_by_industry(subclass["qid"], subclass["label"])
            if sub_companies:
                sub_node = {
                    "name": subclass["label"],
                    "entity_count": len(sub_companies),  # Add count
                    "children": sub_companies
                }
                industry_node["children"].append(sub_node)
        
        if industry_node["children"]:
            # Add total count to industry
            industry_node["entity_count"] = sum(
                c.get("entity_count", len(c.get("children", []))) 
                for c in industry_node["children"]
            )
            root["children"].append(industry_node)
    
    return root


def main():
    start_time = time.time()
    
    print("🌐 Wikidata Sunburst Fetcher")
    print("=" * 50)
    print(f"Industries: {', '.join(SELECTED_INDUSTRIES)}")
    print(f"Top N per category: {TOP_N_RESULTS}")
    
    # Build the tree
    sunburst_json = build_industry_tree()
    
    # Save output
    filename = "sunburst_data.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(sunburst_json, f, indent=2)
    
    elapsed = time.time() - start_time
    print(f"\n{'='*50}")
    print(f"🎉 Success! Data saved to {filename}")
    print(f"⏱️  Total time: {elapsed:.1f}s")
    print(f"📊 Cache dir: {CACHE_DIR}")


if __name__ == "__main__":
    main()
