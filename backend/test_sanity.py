#!/usr/bin/env python3
"""
Sanity Tests for Entity Fetcher

Focused functionality checks to verify specific features work after changes.
More targeted than smoke tests, less comprehensive than unit tests.

Run with: pytest test_sanity.py -v
"""

import pytest
import entity_fetcher as ef


# =============================================================================
# Filter Functions Sanity
# =============================================================================

class TestFilterSanity:
    """Sanity checks for filter functions."""
    
    def test_normal_article_passes(self):
        """A normal article title should not be filtered."""
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        
        assert ef.should_skip("Albert Einstein") is False
        assert ef.should_skip("Python programming") is False
        assert ef.should_skip("New York City") is False
    
    def test_obvious_list_filtered(self):
        """Obvious list pages should be filtered."""
        ef.config.skip_lists = True
        ef.config.skip_meta_pages = True
        
        assert ef.should_skip("List of countries") is True
        assert ef.should_skip("List of presidents") is True
    
    def test_entities_preserve_data(self):
        """filter_entities should preserve entity data."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Test", "views": 1234, "extra": "data"}]
        result = ef.filter_entities(entities)
        
        assert len(result) == 1
        assert result[0]["title"] == "Test"
        assert result[0]["views"] == 1234
        assert result[0]["extra"] == "data"


# =============================================================================
# Sorting Sanity
# =============================================================================

class TestSortingSanity:
    """Sanity checks for sorting functions."""
    
    def test_sort_produces_ordered_output(self):
        """Sorted output should be in correct order."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False  
        ef.config.skip_meta_pages = False
        
        views = {"Low": 10, "High": 1000, "Medium": 100}
        result = ef._rank_and_filter(views, limit=10)
        
        # Should be descending by views
        assert result[0]["views"] >= result[1]["views"]
        assert result[1]["views"] >= result[2]["views"]
    
    def test_rank_numbers_sequential(self):
        """Rank numbers should be sequential starting at 1."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"A": 300, "B": 200, "C": 100}
        result = ef._rank_and_filter(views, limit=10)
        
        ranks = [e["rank"] for e in result]
        assert ranks == [1, 2, 3]


# =============================================================================
# View Count Sanity
# =============================================================================

class TestViewCountSanity:
    """Sanity checks for view count handling."""
    
    def test_zero_views_handled(self):
        """Zero view count should be handled correctly."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Zero", "views": 0}]
        result = ef.filter_entities(entities)
        
        assert len(result) == 1
        assert result[0]["views"] == 0
    
    def test_large_views_handled(self):
        """Large view counts should be handled correctly."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"Viral": 100_000_000}  # 100 million
        result = ef._rank_and_filter(views, limit=10)
        
        assert result[0]["views"] == 100_000_000
    
    def test_min_views_threshold(self):
        """min_views threshold should work correctly."""
        ef.config.min_views = 500
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [
            {"title": "Above", "views": 501},
            {"title": "At", "views": 500},
            {"title": "Below", "views": 499},
        ]
        
        result = ef.filter_entities(entities)
        titles = [e["title"] for e in result]
        
        assert "Above" in titles
        assert "At" in titles
        assert "Below" not in titles


# =============================================================================
# Config Sanity
# =============================================================================

class TestConfigSanity:
    """Sanity checks for configuration."""
    
    def test_config_changes_affect_filtering(self):
        """Changing config should affect filter behavior."""
        # With filtering on
        ef.config.skip_lists = True
        ef.config.skip_meta_pages = True
        assert ef.should_skip("List of things") is True
        
        # With filtering off
        ef.config.skip_lists = False
        ef.config.skip_meta_pages = False
        assert ef.should_skip("List of things") is False
    
    def test_config_min_views_affects_filter(self):
        """Changing min_views should affect filter behavior."""
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Test", "views": 100}]
        
        ef.config.min_views = 50
        result1 = ef.filter_entities(entities)
        
        ef.config.min_views = 500
        result2 = ef.filter_entities(entities)
        
        assert len(result1) == 1
        assert len(result2) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
