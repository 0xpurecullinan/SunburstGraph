#!/usr/bin/env python3
"""
Property-Based Tests for Entity Fetcher

Uses Hypothesis to test invariants instead of specific examples.
These tests automatically generate test cases to find edge cases.

Run with: pytest test_properties.py -v
"""

import pytest
from hypothesis import given, strategies as st, assume, settings
import entity_fetcher as ef


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture(autouse=True)
def reset_config():
    """Reset config for each test."""
    ef.config.min_views = 0
    ef.config.skip_lists = False
    ef.config.skip_disambiguation = False
    ef.config.skip_meta_pages = False
    yield


# Strategy for generating valid entity objects
@st.composite
def entity_strategy(draw):
    """Generate a valid entity with title and views."""
    title = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'Zs'))))
    views = draw(st.integers(min_value=0, max_value=1000000))
    return {"title": title, "views": views}


# =============================================================================
# Filter Invariants
# =============================================================================

class TestFilterInvariants:
    """Property-based tests for filter invariants."""
    
    @given(st.lists(entity_strategy(), min_size=0, max_size=100))
    @settings(max_examples=50)
    def test_filter_never_adds_entities(self, entities):
        """Filtering should never add entities, only remove or keep."""
        result = ef.filter_entities(entities)
        assert len(result) <= len(entities)
    
    @given(st.lists(entity_strategy(), min_size=0, max_size=50))
    @settings(max_examples=50)
    def test_filter_preserves_entity_data(self, entities):
        """Filtering should preserve entity data for kept entities."""
        result = ef.filter_entities(entities)
        
        for entity in result:
            assert "title" in entity
            assert "views" in entity
    
    @given(st.integers(min_value=0, max_value=100000))
    @settings(max_examples=50)
    def test_min_views_boundary(self, threshold):
        """All returned entities should have views >= min_views."""
        ef.config.min_views = threshold
        
        entities = [
            {"title": "Low", "views": threshold - 1} if threshold > 0 else {"title": "Zero", "views": 0},
            {"title": "At", "views": threshold},
            {"title": "Above", "views": threshold + 1},
        ]
        
        result = ef.filter_entities(entities)
        
        for entity in result:
            assert entity["views"] >= threshold


# =============================================================================
# Sorting Invariants
# =============================================================================

class TestSortingInvariants:
    """Property-based tests for sorting invariants."""
    
    @given(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        values=st.integers(min_value=0, max_value=1000000),
        min_size=1,
        max_size=50
    ))
    @settings(max_examples=50)
    def test_sort_is_descending(self, views):
        """Sorted result should be in descending order by views."""
        result = ef._rank_and_filter(views, limit=len(views))
        
        for i in range(len(result) - 1):
            assert result[i]["views"] >= result[i + 1]["views"]
    
    @given(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        values=st.integers(min_value=0, max_value=1000000),
        min_size=1,
        max_size=50
    ))
    @settings(max_examples=50)
    def test_ranks_are_sequential(self, views):
        """Rank numbers should be 1, 2, 3, ... N."""
        result = ef._rank_and_filter(views, limit=len(views))
        
        for i, entity in enumerate(result):
            assert entity["rank"] == i + 1
    
    @given(
        st.dictionaries(
            keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
            values=st.integers(min_value=0, max_value=1000000),
            min_size=1,
            max_size=100
        ),
        st.integers(min_value=1, max_value=100)
    )
    @settings(max_examples=50)
    def test_limit_respected(self, views, limit):
        """Result length should never exceed limit."""
        result = ef._rank_and_filter(views, limit=limit)
        assert len(result) <= limit
        assert len(result) <= len(views)


# =============================================================================
# Idempotency Properties
# =============================================================================

class TestIdempotencyProperties:
    """Test that operations are consistent when repeated."""
    
    @given(st.lists(entity_strategy(), min_size=1, max_size=20))
    @settings(max_examples=30)
    def test_filter_is_idempotent(self, entities):
        """Filtering twice should give same result."""
        result1 = ef.filter_entities(entities)
        result2 = ef.filter_entities(result1)
        
        # After filtering, filtering again shouldn't change anything
        assert len(result1) == len(result2)
    
    @given(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        values=st.integers(min_value=0, max_value=1000000),
        min_size=1,
        max_size=30
    ))
    @settings(max_examples=30)
    def test_ranking_is_deterministic(self, views):
        """Ranking same data should always give same order."""
        result1 = ef._rank_and_filter(views, limit=len(views))
        result2 = ef._rank_and_filter(views, limit=len(views))
        
        assert result1 == result2


# =============================================================================
# should_skip Properties
# =============================================================================

class TestShouldSkipProperties:
    """Property-based tests for should_skip function."""
    
    @given(st.text(min_size=1, max_size=100))
    @settings(max_examples=100)
    def test_should_skip_returns_bool(self, title):
        """should_skip should always return a boolean."""
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        
        result = ef.should_skip(title)
        assert isinstance(result, bool)
    
    @given(st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'Zs'))))
    @settings(max_examples=50)
    def test_normal_text_not_filtered(self, title):
        """Normal text without special prefixes/suffixes should not be filtered."""
        # Ensure no special patterns
        assume(not title.startswith(("List of ", "Lists of ", "Index of ", "Outline of ", 
                                      "Glossary of ", "Bibliography of ", "Timeline of ",
                                      "Comparison of ", "Portal:", "Category:", "Template:",
                                      "Wikipedia:", "Help:")))
        assume(not title.endswith((" (disambiguation)", " (surname)", " (given name)", " (name)")))
        
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        
        result = ef.should_skip(title)
        assert result is False


# =============================================================================
# Data Preservation Properties
# =============================================================================

class TestDataPreservationProperties:
    """Property-based tests for data preservation."""
    
    @given(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        values=st.integers(min_value=0, max_value=1000000),
        min_size=1,
        max_size=50
    ))
    @settings(max_examples=50)
    def test_all_result_titles_from_input(self, views):
        """All titles in result should be from original input."""
        result = ef._rank_and_filter(views, limit=len(views))
        
        for entity in result:
            assert entity["title"] in views
    
    @given(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
        values=st.integers(min_value=0, max_value=1000000),
        min_size=1,
        max_size=50
    ))
    @settings(max_examples=50)
    def test_view_counts_preserved(self, views):
        """View counts should match original values."""
        result = ef._rank_and_filter(views, limit=len(views))
        
        for entity in result:
            assert entity["views"] == views[entity["title"]]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
