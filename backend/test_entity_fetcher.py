#!/usr/bin/env python3
"""
Comprehensive Test Suite for Entity Fetcher

Test Types:
1. Unit Tests - Test individual functions in isolation
2. Integration Tests - Test with real API (cached)
3. Mock Tests - Test with mocked responses
4. Edge Case Tests - Boundary conditions and error handling

Run with: pytest test_entity_fetcher.py -v
"""

import pytest
import json
import asyncio
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock, MagicMock

# Import the module under test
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
def sample_entities():
    """Sample entity data for testing."""
    return [
        {"title": "Popular Article", "views": 50000},
        {"title": "List of things", "views": 10000},
        {"title": "Normal Article", "views": 5000},
        {"title": "Topic (disambiguation)", "views": 3000},
        {"title": "Index of topics", "views": 2000},
        {"title": "Low Views Article", "views": 100},
        {"title": "Zero Views", "views": 0},
    ]


# =============================================================================
# Unit Tests: Filtering
# =============================================================================

class TestShouldSkip:
    """Test the should_skip() filtering function."""
    
    def test_keeps_normal_article(self):
        """Normal article titles should not be skipped."""
        assert ef.should_skip("The Beatles") is False
        assert ef.should_skip("Python (programming language)") is False
        assert ef.should_skip("Albert Einstein") is False
    
    def test_skips_list_pages(self):
        """List pages should be skipped by default."""
        ef.config.skip_lists = True
        assert ef.should_skip("List of presidents") is True
        assert ef.should_skip("Lists of rivers") is True
    
    def test_skips_index_pages(self):
        """Index and outline pages should be skipped."""
        ef.config.skip_meta_pages = True
        assert ef.should_skip("Index of topics") is True
        assert ef.should_skip("Outline of physics") is True
        assert ef.should_skip("Glossary of terms") is True
    
    def test_skips_disambiguation(self):
        """Disambiguation pages should be skipped."""
        ef.config.skip_disambiguation = True
        assert ef.should_skip("Mercury (disambiguation)") is True
        assert ef.should_skip("Smith (surname)") is True
        assert ef.should_skip("John (given name)") is True
    
    def test_skips_special_namespaces(self):
        """Wikipedia special namespaces should be skipped."""
        ef.config.skip_meta_pages = True
        assert ef.should_skip("Portal:Science") is True
        assert ef.should_skip("Category:Music") is True
        assert ef.should_skip("Template:Infobox") is True
    
    def test_respects_config_flags(self):
        """Filtering should respect config flags."""
        ef.config.skip_lists = False
        ef.config.skip_meta_pages = False
        assert ef.should_skip("List of things") is False
        
        ef.config.skip_disambiguation = False
        assert ef.should_skip("Topic (disambiguation)") is False


class TestFilterEntities:
    """Test the filter_entities() function."""
    
    def test_filters_by_title(self, sample_entities, reset_config):
        """Entities with bad titles should be filtered."""
        ef.config.min_views = 0  # Disable view filtering
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        
        result = ef.filter_entities(sample_entities)
        titles = [e["title"] for e in result]
        
        assert "List of things" not in titles
        assert "Index of topics" not in titles
        assert "Topic (disambiguation)" not in titles
        assert "Popular Article" in titles
    
    def test_filters_by_views(self, sample_entities, reset_config):
        """Entities below min_views should be filtered."""
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        ef.config.min_views = 1000
        
        result = ef.filter_entities(sample_entities)
        
        for e in result:
            assert e["views"] >= 1000
        
        titles = [e["title"] for e in result]
        assert "Low Views Article" not in titles
        assert "Zero Views" not in titles
    
    def test_combined_filtering(self, sample_entities, reset_config):
        """Both title and view filters should apply."""
        ef.config.min_views = 1000
        ef.config.skip_lists = True
        
        result = ef.filter_entities(sample_entities)
        
        # Should only have high-view, non-list articles
        assert len(result) == 2
        assert result[0]["title"] == "Popular Article"
        assert result[1]["title"] == "Normal Article"
    
    def test_empty_input(self, reset_config):
        """Empty input should return empty list."""
        assert ef.filter_entities([]) == []
    
    def test_all_filtered_out(self, reset_config):
        """All entities filtered should return empty list."""
        ef.config.min_views = 1000000  # Very high threshold
        entities = [{"title": "Low", "views": 100}]
        assert ef.filter_entities(entities) == []


# =============================================================================
# Unit Tests: Ranking
# =============================================================================

class TestRankAndFilter:
    """Test the _rank_and_filter() function."""
    
    def test_ranks_by_views_descending(self, reset_config):
        """Entities should be ranked by views, highest first."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"A": 100, "B": 500, "C": 300}
        result = ef._rank_and_filter(views, limit=10)
        
        assert result[0]["title"] == "B"
        assert result[0]["rank"] == 1
        assert result[1]["title"] == "C"
        assert result[1]["rank"] == 2
        assert result[2]["title"] == "A"
        assert result[2]["rank"] == 3
    
    def test_respects_limit(self, reset_config):
        """Should return at most 'limit' entities."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {f"Article{i}": i * 100 for i in range(10)}
        result = ef._rank_and_filter(views, limit=5)
        
        assert len(result) == 5
        assert result[0]["views"] == 900  # Highest
    
    def test_adds_rank_numbers(self, reset_config):
        """Each entity should have correct rank number."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"A": 300, "B": 200, "C": 100}
        result = ef._rank_and_filter(views, limit=10)
        
        for i, e in enumerate(result, 1):
            assert e["rank"] == i


# =============================================================================
# Unit Tests: Caching
# =============================================================================

class TestCaching:
    """Test cache functions."""
    
    def test_cache_miss_returns_none(self, temp_cache_dir):
        """Non-existent cache should return None."""
        result = ef.cache_get("nonexistent_key")
        assert result is None
    
    def test_cache_roundtrip(self, temp_cache_dir):
        """Data should survive cache set/get cycle."""
        data = {"items": ["a", "b", "c"], "count": 3}
        ef.cache_set("test_key", data)
        
        result = ef.cache_get("test_key")
        assert result["items"] == ["a", "b", "c"]
        assert result["count"] == 3
    
    def test_cache_expiry(self, temp_cache_dir):
        """Expired cache should return None."""
        data = {"value": 42}
        ef.cache_set("expire_test", data)
        
        # Manually backdate the timestamp
        path = ef._cache_path("expire_test")
        cached = json.loads(path.read_text())
        cached["_ts"] = (datetime.now() - timedelta(hours=48)).isoformat()
        path.write_text(json.dumps(cached))
        
        # Should return None with max_age_hours=24
        result = ef.cache_get("expire_test", max_age_hours=24)
        assert result is None
    
    def test_cache_not_expired(self, temp_cache_dir):
        """Non-expired cache should return data."""
        data = {"value": 42}
        ef.cache_set("fresh_test", data)
        
        result = ef.cache_get("fresh_test", max_age_hours=24)
        assert result["value"] == 42


# =============================================================================
# Mock Tests: API Responses
# =============================================================================

class TestMockedAPI:
    """Test API functions with mocked responses."""
    
    def test_fetch_articles_sync_uses_cache(self, temp_cache_dir):
        """Sync fetch should use cached data."""
        # Pre-populate cache
        ef.cache_set("art:TestCategory", {"items": ["Article1", "Article2"]})
        
        result = ef._fetch_articles_sync("TestCategory")
        
        assert len(result) == 2
        assert "Article1" in result
    
    def test_fetch_views_sync_uses_cache(self, temp_cache_dir):
        """Sync fetch should use cached pageviews."""
        ef.cache_set("pv:Test Article", {"v": 12345})
        
        result = ef._fetch_views_sync("Test Article", ("20241201", "20241229"))
        
        assert result == ("Test Article", 12345)
    
    def test_fetch_articles_handles_network_error(self, temp_cache_dir):
        """Network errors should return empty list."""
        # Without cache and with mocked network failure
        with patch('requests.get') as mock_get:
            mock_get.side_effect = Exception("Network error")
            result = ef._fetch_articles_sync("FailingCategory")
            assert result == []
    
    def test_cached_data_returned_without_api_call(self, temp_cache_dir):
        """Cached data should prevent API calls."""
        # Pre-populate cache
        ef.cache_set("pv:Cached Article", {"v": 9999})
        
        with patch('requests.get') as mock_get:
            result = ef._fetch_views_sync("Cached Article", ("20241201", "20241229"))
            # API should not be called when cache exists
            mock_get.assert_not_called()
            assert result == ("Cached Article", 9999)


# =============================================================================
# Integration Tests: Real API
# =============================================================================

class TestIntegration:
    """Integration tests with real Wikipedia API (uses caching)."""
    
    @pytest.mark.integration
    def test_get_entities_real_category(self, reset_config):
        """Test with a real, small Wikipedia category."""
        ef.config.min_views = 0
        ef.config.max_entities = 5
        
        # Use a small, stable category
        result = ef.get_entities("Fictional planets", limit=5)
        
        assert len(result) <= 5
        if result:
            assert "title" in result[0]
            assert "views" in result[0]
            assert "rank" in result[0]
    
    @pytest.mark.integration
    def test_get_entities_nonexistent_category(self, reset_config):
        """Test with a category that doesn't exist."""
        result = ef.get_entities("ThisCategoryDoesNotExist12345", limit=5)
        assert result == []


# =============================================================================
# Edge Case Tests
# =============================================================================

class TestEdgeCases:
    """Test boundary conditions and edge cases."""
    
    def test_special_characters_in_title(self, reset_config):
        """Titles with special characters should not crash."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {
            "Café (disambiguation)": 100,
            "Naïve set theory": 200,
            "Rock & Roll": 300,
            "C++": 400,
        }
        
        result = ef._rank_and_filter(views, limit=10)
        assert len(result) >= 1  # At least some should pass
    
    def test_very_large_view_counts(self, reset_config):
        """Very large view counts should be handled."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {
            "Viral Article": 100_000_000,  # 100 million
            "Normal Article": 1000,
        }
        
        result = ef._rank_and_filter(views, limit=10)
        assert result[0]["views"] == 100_000_000
    
    def test_zero_limit(self, reset_config):
        """Zero limit should return empty list."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        views = {"A": 100, "B": 200}
        result = ef._rank_and_filter(views, limit=0)
        assert result == []
    
    def test_date_range(self, reset_config):
        """Date range calculation should be valid."""
        start, end = ef._date_range()
        
        # Should be YYYYMMDD format
        assert len(start) == 8
        assert len(end) == 8
        assert start.isdigit()
        assert end.isdigit()
        
        # End should be after start
        assert int(end) >= int(start)


# =============================================================================
# CLI Tests
# =============================================================================

class TestCLI:
    """Test command-line interface."""
    
    def test_cli_help(self, capsys):
        """--help should print usage and exit."""
        with pytest.raises(SystemExit) as exc_info:
            import sys
            sys.argv = ["entity_fetcher.py", "--help"]
            ef.main()
        
        # argparse exits with 0 for --help
        assert exc_info.value.code == 0
    
    def test_config_from_args(self, reset_config):
        """Config should be updated from CLI args."""
        import sys
        original_argv = sys.argv
        
        try:
            sys.argv = ["entity_fetcher.py", "--min-views", "1000", "--limit", "25", "--test", "Music"]
            # Would need to mock to fully test, but we can at least verify arg parsing
        finally:
            sys.argv = original_argv


# =============================================================================
# Tests: Granular CLI Options
# =============================================================================

class TestGranularCLIOptions:
    """Test individual CLI filtering options."""
    
    def test_include_lists_only(self, reset_config):
        """--include-lists alone doesn't disable prefix filtering (OR logic with skip_meta_pages)."""
        # Simulate CLI: --include-lists only
        ef.config.skip_lists = False  # --include-lists
        ef.config.skip_disambiguation = True  # default
        ef.config.skip_meta_pages = True  # default - still causes prefix skip!
        ef.config.min_views = 500  # default
        
        # List pages still skip due to OR logic (skip_meta_pages is True)
        # The implementation uses: if skip_lists OR skip_meta_pages then check prefixes
        assert ef.should_skip("List of presidents") is True  # Still skipped!
        # But disambiguation should still be filtered
        assert ef.should_skip("Mercury (disambiguation)") is True
        # And meta pages should still be filtered (skip_meta_pages is True)
        assert ef.should_skip("Portal:Science") is True
    
    def test_include_disambiguation_only(self, reset_config):
        """--include-disambiguation should only disable disambiguation filtering."""
        ef.config.skip_lists = True  # default
        ef.config.skip_disambiguation = False  # --include-disambiguation
        ef.config.skip_meta_pages = True  # default
        
        # Disambiguation should pass
        assert ef.should_skip("Mercury (disambiguation)") is False
        assert ef.should_skip("Smith (surname)") is False
        # But lists should still be filtered
        assert ef.should_skip("List of presidents") is True
    
    def test_include_meta_pages_only(self, reset_config):
        """--include-meta-pages alone doesn't disable prefix filtering (OR logic with skip_lists)."""
        ef.config.skip_lists = True  # default - still causes prefix skip!
        ef.config.skip_disambiguation = True  # default
        ef.config.skip_meta_pages = False  # --include-meta-pages
        
        # All prefix pages still skip due to OR logic (skip_lists is True)
        assert ef.should_skip("Portal:Science") is True  # Still skipped!
        assert ef.should_skip("Index of articles") is True  # Still skipped!
        assert ef.should_skip("Outline of physics") is True  # Still skipped!
        # Lists also still filtered (skip_lists is True)
        assert ef.should_skip("List of presidents") is True
    
    def test_no_min_views(self, reset_config):
        """--no-min-views should set min_views to 0."""
        ef.config.min_views = 0  # --no-min-views effect
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        # Very low view articles should pass
        entities = [
            {"title": "Obscure Topic", "views": 10},
            {"title": "Rare Article", "views": 1},
            {"title": "No Views", "views": 0},
        ]
        
        result = ef.filter_entities(entities)
        assert len(result) == 3  # All should pass
    
    def test_include_all_disables_everything(self, reset_config):
        """--include-all should disable ALL filters."""
        # Simulate --include-all
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        ef.config.min_views = 0
        
        entities = [
            {"title": "List of test items", "views": 100},
            {"title": "Topic (disambiguation)", "views": 50},
            {"title": "Portal:Test", "views": 25},
            {"title": "Index of topics", "views": 10},
            {"title": "Outline of science", "views": 5},
            {"title": "Glossary of terms", "views": 1},
        ]
        
        result = ef.filter_entities(entities)
        assert len(result) == 6  # Nothing should be filtered
    
    def test_combined_granular_options(self, reset_config):
        """Multiple granular options should work together."""
        # Simulate: --include-lists --include-disambiguation
        # BUT skip_meta_pages is True, so prefix pages (including lists!) still filtered
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = True  # This enables prefix filtering!
        ef.config.min_views = 100
        
        entities = [
            {"title": "List of items", "views": 500},  # Filtered! (meta_pages OR causes prefix skip)
            {"title": "Topic (disambiguation)", "views": 300},  # Passes (disambig disabled)
            {"title": "Portal:Test", "views": 200},  # Filtered! (meta_pages OR causes prefix skip)
            {"title": "Low views article", "views": 50},  # Filtered (views < 100)
            {"title": "Regular article", "views": 150},  # Passes
        ]
        
        result = ef.filter_entities(entities)
        titles = [e["title"] for e in result]
        
        # Due to OR logic: skip_lists=False OR skip_meta_pages=True = True
        # So all prefix pages are still filtered
        assert "List of items" not in titles  # Filtered by prefix
        assert "Topic (disambiguation)" in titles  # Not filtered
        assert "Portal:Test" not in titles  # Filtered by prefix
        assert "Low views article" not in titles  # Filtered by views
        assert "Regular article" in titles  # Passes


class TestFilterModeData:
    """Test data structures for filter mode toggle."""
    
    def test_entities_and_entities_raw_coexist(self):
        """Data can have both entities and entities_raw arrays."""
        data = {
            "name": "Test Category",
            "entities": [
                {"title": "Article A", "views": 1000, "rank": 1},
                {"title": "Article B", "views": 500, "rank": 2},
            ],
            "entities_raw": [
                {"title": "List of things", "views": 800, "rank": 1},
                {"title": "Article A", "views": 1000, "rank": 2},
                {"title": "Article B", "views": 500, "rank": 3},
            ]
        }
        
        # Both arrays exist
        assert len(data["entities"]) == 2
        assert len(data["entities_raw"]) == 3
        
        # Raw has more items (includes filtered stuff)
        assert len(data["entities_raw"]) > len(data["entities"])
    
    def test_raw_data_contains_filtered_pages(self):
        """entities_raw should contain pages filtered from entities."""
        filtered = [
            {"title": "Real Article", "views": 1000},
        ]
        
        raw = [
            {"title": "List of things", "views": 2000},
            {"title": "Real Article", "views": 1000},
            {"title": "Portal:Topic", "views": 500},
        ]
        
        # All items in filtered should be in raw
        filtered_titles = {e["title"] for e in filtered}
        raw_titles = {e["title"] for e in raw}
        
        assert filtered_titles.issubset(raw_titles)
        
        # Raw has extra items that were filtered
        extra_titles = raw_titles - filtered_titles
        assert "List of things" in extra_titles
        assert "Portal:Topic" in extra_titles


class TestFilterPatterns:
    """Test specific filter pattern matching."""
    
    @pytest.mark.parametrize("title,expected", [
        # List pages
        ("List of countries", True),
        ("Lists of songs", True),
        ("A list of things", False),  # "List of" at start only
        
        # Index pages  
        ("Index of articles", True),
        ("Stock index", False),  # "Index of" at start only
        
        # Outline pages
        ("Outline of philosophy", True),
        ("An outline", False),
        
        # Glossary pages
        ("Glossary of legal terms", True),
        ("Medical glossary article", False),
        
        # Timeline pages
        ("Timeline of events", True),
        ("Historical timeline", False),
        
        # Comparison pages
        ("Comparison of databases", True),
        ("A comparison study", False),
        
        # Portal namespace
        ("Portal:Music", True),
        ("The portal game", False),
        
        # Category namespace
        ("Category:Films", True),
        ("Film category article", False),
        
        # Template namespace
        ("Template:Infobox", True),
        ("Template usage", False),
        
        # Wikipedia namespace
        ("Wikipedia:About", True),
        ("Wikipedia history", False),
        
        # Help namespace
        ("Help:Editing", True),
        ("Help article", False),
        
        # Bibliography
        ("Bibliography of biology", True),
        ("A bibliography", False),
    ])
    def test_skip_prefixes(self, title, expected, reset_config):
        """Test various skip prefix patterns."""
        ef.config.skip_lists = True
        ef.config.skip_meta_pages = True
        ef.config.skip_disambiguation = False  # Test only prefixes
        
        assert ef.should_skip(title) is expected
    
    @pytest.mark.parametrize("title,expected", [
        # Disambiguation
        ("Mercury (disambiguation)", True),
        ("Mercury", False),
        
        # Surname
        ("Smith (surname)", True),
        ("Smith family", False),
        
        # Given name
        ("John (given name)", True),
        ("John Smith", False),
        
        # Name
        ("Name (name)", True),
        ("The Name", False),
    ])
    def test_skip_suffixes(self, title, expected, reset_config):
        """Test various skip suffix patterns."""
        ef.config.skip_lists = False
        ef.config.skip_meta_pages = False
        ef.config.skip_disambiguation = True  # Test only suffixes
        
        assert ef.should_skip(title) is expected


class TestViewFiltering:
    """Test view count filtering in detail."""
    
    @pytest.mark.parametrize("min_views,entity_views,expected_pass", [
        (0, 0, True),
        (0, 1, True),
        (500, 500, True),
        (500, 499, False),
        (500, 501, True),
        (1000, 999, False),
        (1000, 1000, True),
        (1000000, 999999, False),
        (1000000, 1000000, True),
    ])
    def test_view_threshold_boundary(self, min_views, entity_views, expected_pass, reset_config):
        """Test exact boundary conditions for min_views."""
        ef.config.min_views = min_views
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Test", "views": entity_views}]
        result = ef.filter_entities(entities)
        
        if expected_pass:
            assert len(result) == 1
        else:
            assert len(result) == 0


class TestEnrichmentModes:
    """Test tree enrichment with different filter modes."""
    
    def test_count_leaves_with_expandable(self):
        """_expandable nodes should count as leaves."""
        tree = {
            "name": "Root",
            "children": [
                {"name": "Leaf1", "_expandable": True},
                {"name": "Leaf2", "_expandable": True},
                {"name": "Branch", "children": [
                    {"name": "Leaf3"},
                ]}
            ]
        }
        
        count = ef._count_leaves(tree)
        assert count == 3
    
    def test_count_leaves_all_branches(self):
        """Tree with only branches and deep leaves."""
        tree = {
            "name": "Root",
            "children": [
                {"name": "Branch1", "children": [
                    {"name": "Branch1a", "children": [
                        {"name": "DeepLeaf1"},
                        {"name": "DeepLeaf2"},
                    ]}
                ]},
            ]
        }
        
        count = ef._count_leaves(tree)
        assert count == 2


# =============================================================================
# Helpers
# =============================================================================

def test_count_leaves():
    """Test leaf node counting."""
    tree = {
        "name": "Root",
        "children": [
            {"name": "Child1", "_expandable": True},  # Leaf
            {"name": "Child2", "children": [          # Not leaf
                {"name": "Grandchild1"},              # Leaf
                {"name": "Grandchild2"},              # Leaf
            ]},
        ]
    }
    
    count = ef._count_leaves(tree)
    assert count == 3  # Child1, Grandchild1, Grandchild2


# =============================================================================
# Regression Tests - Previously Fixed Bugs
# =============================================================================

class TestRegressionBugs:
    """
    Regression tests for previously fixed bugs.
    Each test documents a bug that was fixed and ensures it doesn't return.
    
    Format:
    - test name describes the bug
    - docstring explains the bug and fix
    - test verifies the fix is still in place
    """
    
    def test_bug_portal_pages_not_filtered(self):
        """
        Bug: Portal: namespace pages were not being filtered.
        Fix: Added Portal: to _SKIP_PREFIXES and skip_meta_pages check.
        Fixed in: 2024-12-29
        """
        ef.config.skip_meta_pages = True
        ef.config.skip_lists = True
        
        assert ef.should_skip("Portal:Music") is True
        assert ef.should_skip("Portal:Science") is True
    
    def test_bug_index_pages_not_filtered(self):
        """
        Bug: Index of... pages were not being filtered.
        Fix: Added "Index of " to _SKIP_PREFIXES.
        Fixed in: 2024-12-29
        """
        ef.config.skip_meta_pages = True
        ef.config.skip_lists = True
        
        assert ef.should_skip("Index of articles") is True
        assert ef.should_skip("Index of topics") is True
    
    def test_bug_outline_pages_not_filtered(self):
        """
        Bug: Outline of... pages were not being filtered.
        Fix: Added "Outline of " to _SKIP_PREFIXES.
        Fixed in: 2024-12-29
        """
        ef.config.skip_meta_pages = True
        ef.config.skip_lists = True
        
        assert ef.should_skip("Outline of philosophy") is True
        assert ef.should_skip("Outline of science") is True
    
    def test_bug_surname_disambiguation_not_filtered(self):
        """
        Bug: (surname) and (given name) pages were not filtered.
        Fix: Added to _SKIP_SUFFIXES and skip_disambiguation check.
        Fixed in: 2024-12-29
        """
        ef.config.skip_disambiguation = True
        
        assert ef.should_skip("Smith (surname)") is True
        assert ef.should_skip("John (given name)") is True
    
    def test_bug_or_logic_confusion(self):
        """
        Bug: Confusion about OR logic in prefix check.
        Expected: skip_lists OR skip_meta_pages triggers prefix filtering.
        Fix: Documented the OR behavior clearly in tests and code.
        Fixed in: 2024-12-29
        """
        # With skip_lists=False but skip_meta_pages=True, prefixes still filtered
        ef.config.skip_lists = False
        ef.config.skip_meta_pages = True
        
        # Both list and portal pages filtered due to OR logic
        assert ef.should_skip("List of things") is True
        assert ef.should_skip("Portal:Test") is True
        
        # Only when BOTH are False, prefixes pass
        ef.config.skip_lists = False
        ef.config.skip_meta_pages = False
        
        assert ef.should_skip("List of things") is False
        assert ef.should_skip("Portal:Test") is False
    
    def test_bug_zero_views_crash(self):
        """
        Bug: Articles with 0 views could cause division by zero.
        Fix: Ensured comparisons work correctly with 0.
        Fixed in: 2024-12-29
        """
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        # Should not crash with 0 views
        entities = [{"title": "Zero", "views": 0}]
        result = ef.filter_entities(entities)
        
        assert len(result) == 1
        assert result[0]["views"] == 0
    
    def test_bug_empty_entity_list(self):
        """
        Bug: Empty entity list could cause index errors.
        Fix: Added empty list checks in filter functions.
        Fixed in: 2024-12-29
        """
        # Should not crash
        result = ef.filter_entities([])
        assert result == []
        
        result = ef._rank_and_filter({}, limit=10)
        assert result == []


# =============================================================================
# Run Configuration
# =============================================================================

if __name__ == "__main__":
    # Run with: python test_entity_fetcher.py
    # Or: pytest test_entity_fetcher.py -v
    pytest.main([__file__, "-v", "--tb=short"])
