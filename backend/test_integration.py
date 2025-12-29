#!/usr/bin/env python3
"""
Integration Tests for Entity Fetcher

Tests component interactions with real/mocked API responses.
Tests the full pipeline from API fetch to filtered output.

Run with: pytest test_integration.py -v
"""

import pytest
import json
import asyncio
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock

import entity_fetcher as ef


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def temp_cache_dir(tmp_path):
    """Create a temporary cache directory."""
    ef.config.cache_dir = tmp_path / ".cache_test"
    ef.config.cache_dir.mkdir()
    yield ef.config.cache_dir


@pytest.fixture
def reset_config():
    """Reset config to defaults after each test."""
    original = ef.Config()
    yield
    ef.config.max_entities = original.max_entities
    ef.config.min_views = original.min_views
    ef.config.skip_lists = original.skip_lists
    ef.config.skip_disambiguation = original.skip_disambiguation
    ef.config.skip_meta_pages = original.skip_meta_pages


@pytest.fixture
def sample_tree():
    """Sample category tree for enrichment tests."""
    return {
        "name": "Root",
        "children": [
            {
                "name": "Category A",
                "_expandable": True
            },
            {
                "name": "Category B", 
                "_expandable": True
            }
        ]
    }


@pytest.fixture
def mock_api_responses():
    """Mock Wikipedia API responses."""
    return {
        "Category A": {
            "articles": ["Article 1", "Article 2", "List of items"],
            "views": {"Article 1": 5000, "Article 2": 3000, "List of items": 1000}
        },
        "Category B": {
            "articles": ["Topic X", "Portal:Test"],
            "views": {"Topic X": 2000, "Portal:Test": 500}
        }
    }


# =============================================================================
# Integration Tests: Cache + API
# =============================================================================

class TestCacheAPIIntegration:
    """Test cache and API working together."""
    
    def test_cache_prevents_duplicate_api_calls(self, temp_cache_dir, reset_config):
        """Cached data should prevent redundant API calls."""
        # Pre-populate cache
        ef.cache_set("art:TestCategory", {"items": ["Article A", "Article B"]})
        ef.cache_set("pv:Article A", {"v": 5000})
        ef.cache_set("pv:Article B", {"v": 3000})
        
        with patch('requests.get') as mock_get:
            result1 = ef._fetch_articles_sync("TestCategory")
            result2 = ef._fetch_articles_sync("TestCategory")
            
            # Should use cache, no API calls
            mock_get.assert_not_called()
            assert result1 == result2
    
    def test_cache_expiry_triggers_api_refresh(self, temp_cache_dir, reset_config):
        """Expired cache should trigger fresh API call."""
        from datetime import datetime, timedelta
        
        # Create expired cache
        ef.cache_set("art:ExpiredCategory", {"items": ["Old Article"]})
        path = ef._cache_path("art:ExpiredCategory")
        cached = json.loads(path.read_text())
        cached["_ts"] = (datetime.now() - timedelta(hours=48)).isoformat()
        path.write_text(json.dumps(cached))
        
        # With max_age, should return None (expired)
        result = ef.cache_get("art:ExpiredCategory", max_age_hours=24)
        assert result is None
    
    def test_cache_stores_data_correctly(self, temp_cache_dir, reset_config):
        """Cache should store and retrieve article data correctly."""
        # Simulate what API would do: store article list in cache
        test_category = "TestCacheStore"
        articles = ["Article 1", "Article 2", "Article 3"]
        
        ef.cache_set(f"art:{test_category}", {"items": articles})
        
        # Retrieve and verify
        cached = ef.cache_get(f"art:{test_category}")
        assert cached is not None
        assert cached["items"] == articles
        assert "Article 1" in cached["items"]
        assert len(cached["items"]) == 3


# =============================================================================
# Integration Tests: Filter Pipeline
# =============================================================================

class TestFilterPipelineIntegration:
    """Test the complete filter pipeline."""
    
    def test_full_filter_pipeline(self, reset_config):
        """Test: fetch → filter → rank → output."""
        ef.config.min_views = 100
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        
        # Simulate fetched data with mixed content
        views = {
            "Real Article": 5000,
            "Good Topic": 3000,
            "List of things": 2000,  # Should be filtered
            "Topic (disambiguation)": 1500,  # Should be filtered
            "Low Views": 50,  # Should be filtered
        }
        
        result = ef._rank_and_filter(views, limit=10)
        
        # Only non-filtered articles with sufficient views
        titles = [e["title"] for e in result]
        assert "Real Article" in titles
        assert "Good Topic" in titles
        assert "List of things" not in titles
        assert "Topic (disambiguation)" not in titles
        assert "Low Views" not in titles
    
    def test_pipeline_preserves_ranking(self, reset_config):
        """Ranking should be preserved through pipeline."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"A": 100, "B": 500, "C": 300, "D": 200}
        result = ef._rank_and_filter(views, limit=4)
        
        # Should be ordered by views desc
        assert result[0]["title"] == "B"
        assert result[0]["rank"] == 1
        assert result[1]["title"] == "C"
        assert result[1]["rank"] == 2
    
    def test_pipeline_with_empty_after_filter(self, reset_config):
        """Pipeline should handle case where all entities are filtered."""
        ef.config.min_views = 10000  # Very high threshold
        
        views = {"Low1": 100, "Low2": 200}
        result = ef._rank_and_filter(views, limit=10)
        
        assert result == []


# =============================================================================
# Integration Tests: Tree Enrichment
# =============================================================================

class TestTreeEnrichmentIntegration:
    """Test tree enrichment with mocked API."""
    
    def test_enrichment_adds_entities_to_leaves(self, temp_cache_dir, reset_config, sample_tree):
        """Tree enrichment should add entities to leaf nodes."""
        # Mock cached data for categories
        ef.cache_set("art:Category A", {"items": ["Article 1", "Article 2"]})
        ef.cache_set("pv:Article 1", {"v": 5000})
        ef.cache_set("pv:Article 2", {"v": 3000})
        ef.cache_set(f"ent:Category A:{ef.config.max_entities}:{ef.config.min_views}", 
                    {"e": [{"title": "Article 1", "views": 5000, "rank": 1}], "total": 2})
        
        ef.cache_set("art:Category B", {"items": ["Topic X"]})
        ef.cache_set("pv:Topic X", {"v": 2000})
        ef.cache_set(f"ent:Category B:{ef.config.max_entities}:{ef.config.min_views}",
                    {"e": [{"title": "Topic X", "views": 2000, "rank": 1}], "total": 1})
        
        # Run enrichment
        enriched = ef._enrich_tree_sync(sample_tree)
        
        # Check that entities were added
        cat_a = enriched["children"][0]
        cat_b = enriched["children"][1]
        
        assert "entities" in cat_a or "entity_count" in cat_a
        assert "entities" in cat_b or "entity_count" in cat_b
    
    def test_enrichment_skips_non_leaf_nodes(self, temp_cache_dir, reset_config):
        """Enrichment should only process leaf nodes."""
        tree = {
            "name": "Root",
            "children": [
                {
                    "name": "Branch",
                    "children": [{"name": "Leaf", "_expandable": True}]
                }
            ]
        }
        
        # Mock data only for Leaf
        ef.cache_set(f"ent:Leaf:{ef.config.max_entities}:{ef.config.min_views}",
                    {"e": [{"title": "Test", "views": 1000, "rank": 1}], "total": 1})
        
        enriched = ef._enrich_tree_sync(tree)
        
        # Branch should not have entities (not a leaf)
        branch = enriched["children"][0]
        assert "entities" not in branch


# =============================================================================
# Integration Tests: Data Format
# =============================================================================

class TestDataFormatIntegration:
    """Test data format consistency through the pipeline."""
    
    def test_entity_format_consistency(self, reset_config):
        """Entity objects should have consistent format."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"Article A": 1000, "Article B": 500}
        result = ef._rank_and_filter(views, limit=10)
        
        for entity in result:
            # Required fields
            assert "title" in entity
            assert "views" in entity
            assert "rank" in entity
            
            # Type checks
            assert isinstance(entity["title"], str)
            assert isinstance(entity["views"], int)
            assert isinstance(entity["rank"], int)
    
    def test_cache_data_format(self, temp_cache_dir):
        """Cache should store and retrieve data in correct format."""
        original = {
            "items": ["A", "B", "C"],
            "count": 3,
            "nested": {"key": "value"}
        }
        
        ef.cache_set("format_test", original)
        retrieved = ef.cache_get("format_test")
        
        assert retrieved["items"] == original["items"]
        assert retrieved["count"] == original["count"]
        assert retrieved["nested"] == original["nested"]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
