"""
Wikipedia API Service

Provides functions to fetch categories and articles from Wikipedia API.
Extracted and refactored from wikipedia_category_fetcher.py.
"""
import json
import hashlib
import aiohttp
from pathlib import Path
from typing import Optional

# Configuration
CACHE_DIR = Path(__file__).parent.parent.parent / ".cache_wikipedia"
USE_CACHE = True
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "SunburstCategoryExplorer/2.0"


def _cache_path(key: str) -> Path:
    """Generate cache file path from key."""
    CACHE_DIR.mkdir(exist_ok=True)
    return CACHE_DIR / f"{hashlib.md5(key.encode()).hexdigest()[:12]}.json"


def _load_cache(key: str) -> Optional[list]:
    """Load from disk cache."""
    if not USE_CACHE:
        return None
    path = _cache_path(key)
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            pass
    return None


def _save_cache(key: str, data: list):
    """Save to disk cache."""
    if USE_CACHE:
        _cache_path(key).write_text(json.dumps(data))


async def get_subcategories(category_name: str, limit: int = 500) -> list[dict]:
    """
    Fetch subcategories of a category.
    
    Returns: [{"name": "Subcategory_Name", "hasChildren": true/false}, ...]
    """
    cache_key = f"sub:{category_name}"
    cached = _load_cache(cache_key)
    if cached is not None:
        return cached[:limit]
    
    params = {
        "action": "query",
        "list": "categorymembers",
        "cmtitle": f"Category:{category_name}",
        "cmtype": "subcat",
        "cmlimit": min(limit, 500),
        "format": "json"
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                WIKIPEDIA_API, 
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json()
    except Exception as e:
        print(f"❌ Error in get_subcategories for {category_name}: {e}")
        import traceback
        traceback.print_exc()
        raise e
    
    members = data.get("query", {}).get("categorymembers", [])
    result = [
        {
            "name": m["title"].replace("Category:", ""),
            "hasChildren": True  # Assume subcategories have children (lazy check)
        }
        for m in members
    ]
    
    _save_cache(cache_key, result)
    return result[:limit]


async def get_articles(category_name: str, limit: int = 50, offset: int = 0) -> dict:
    """
    Fetch articles in a category.
    
    Returns: {"articles": [...], "total": N, "hasMore": bool}
    """
    cache_key = f"art:{category_name}"
    cached = _load_cache(cache_key)
    
    if cached is None:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": f"Category:{category_name}",
            "cmtype": "page",
            "cmlimit": 500,  # Fetch all, cache, then paginate
            "format": "json"
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                WIKIPEDIA_API,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json()
        
        members = data.get("query", {}).get("categorymembers", [])
        cached = [{"name": m["title"], "pageid": m["pageid"]} for m in members]
        _save_cache(cache_key, cached)
    
    total = len(cached)
    page = cached[offset:offset + limit]
    
    return {
        "articles": page,
        "total": total,
        "hasMore": offset + limit < total
    }


async def check_has_children(category_name: str) -> bool:
    """Quick check if a category has subcategories."""
    cache_key = f"has:{category_name}"
    cached = _load_cache(cache_key)
    if cached is not None:
        return cached
    
    params = {
        "action": "query",
        "list": "categorymembers",
        "cmtitle": f"Category:{category_name}",
        "cmtype": "subcat",
        "cmlimit": 1,
        "format": "json"
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.get(
            WIKIPEDIA_API,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            data = await resp.json()
    
    has_children = len(data.get("query", {}).get("categorymembers", [])) > 0
    _save_cache(cache_key, has_children)
    return has_children
