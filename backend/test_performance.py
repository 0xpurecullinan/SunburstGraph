#!/usr/bin/env python3
"""
Performance Tests for Entity Fetcher

Benchmark tests to ensure operations complete within acceptable time limits.
These tests help catch performance regressions.

Run with: pytest test_performance.py -v
"""

import pytest
import time
import random
import string
import entity_fetcher as ef


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def reset_config():
    """Reset config to defaults."""
    original = ef.Config()
    ef.config.min_views = 0
    ef.config.skip_lists = False
    ef.config.skip_disambiguation = False
    ef.config.skip_meta_pages = False
    yield
    ef.config.min_views = original.min_views
    ef.config.skip_lists = original.skip_lists
    ef.config.skip_disambiguation = original.skip_disambiguation
    ef.config.skip_meta_pages = original.skip_meta_pages


@pytest.fixture
def large_entity_list():
    """Generate a large list of entities for performance testing."""
    return [
        {"title": f"Article {i}", "views": random.randint(0, 1_000_000)}
        for i in range(1000)
    ]


@pytest.fixture
def large_view_dict():
    """Generate a large view dictionary for performance testing."""
    return {
        f"Article {i}": random.randint(0, 1_000_000)
        for i in range(1000)
    }


# =============================================================================
# Filter Performance Tests
# =============================================================================

class TestFilterPerformance:
    """Performance tests for filter functions."""
    
    def test_filter_1000_entities_under_50ms(self, large_entity_list, reset_config):
        """Filtering 1000 entities should complete in under 50ms."""
        start = time.perf_counter()
        
        result = ef.filter_entities(large_entity_list)
        
        elapsed = (time.perf_counter() - start) * 1000  # ms
        
        assert elapsed < 50, f"Filter took {elapsed:.2f}ms, expected < 50ms"
        assert len(result) > 0
    
    def test_should_skip_1000_calls_under_10ms(self, reset_config):
        """1000 should_skip calls should complete in under 10ms."""
        titles = [f"Article {i}" for i in range(1000)]
        
        start = time.perf_counter()
        
        for title in titles:
            ef.should_skip(title)
        
        elapsed = (time.perf_counter() - start) * 1000  # ms
        
        assert elapsed < 10, f"should_skip took {elapsed:.2f}ms, expected < 10ms"
    
    def test_filter_with_mixed_content_performance(self, reset_config):
        """Filter with mixed content should still be fast."""
        ef.config.skip_lists = True
        ef.config.skip_disambiguation = True
        ef.config.skip_meta_pages = True
        ef.config.min_views = 500
        
        # Create mixed entity list
        entities = []
        for i in range(500):
            entities.append({"title": f"Article {i}", "views": random.randint(0, 10000)})
            entities.append({"title": f"List of {i}", "views": random.randint(0, 10000)})
        
        start = time.perf_counter()
        
        result = ef.filter_entities(entities)
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 50, f"Filter took {elapsed:.2f}ms, expected < 50ms"


# =============================================================================
# Ranking Performance Tests
# =============================================================================

class TestRankingPerformance:
    """Performance tests for ranking functions."""
    
    def test_rank_1000_entities_under_100ms(self, large_view_dict, reset_config):
        """Ranking 1000 entities should complete in under 100ms."""
        start = time.perf_counter()
        
        result = ef._rank_and_filter(large_view_dict, limit=100)
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 100, f"Ranking took {elapsed:.2f}ms, expected < 100ms"
        assert len(result) == 100
    
    def test_rank_full_list_under_100ms(self, large_view_dict, reset_config):
        """Ranking and returning full list should complete in under 100ms."""
        start = time.perf_counter()
        
        result = ef._rank_and_filter(large_view_dict, limit=1000)
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 100, f"Full ranking took {elapsed:.2f}ms, expected < 100ms"


# =============================================================================
# Cache Performance Tests
# =============================================================================

class TestCachePerformance:
    """Performance tests for cache operations."""
    
    def test_cache_write_under_5ms(self, tmp_path):
        """Cache write should complete in under 5ms."""
        ef.config.cache_dir = tmp_path / ".cache_perf"
        ef.config.cache_dir.mkdir()
        
        data = {"items": list(range(100)), "count": 100}
        
        start = time.perf_counter()
        
        ef.cache_set("perf_test", data)
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 5, f"Cache write took {elapsed:.2f}ms, expected < 5ms"
    
    def test_cache_read_under_5ms(self, tmp_path):
        """Cache read should complete in under 5ms."""
        ef.config.cache_dir = tmp_path / ".cache_perf"
        ef.config.cache_dir.mkdir()
        
        # Pre-populate
        ef.cache_set("read_test", {"data": "test"})
        
        start = time.perf_counter()
        
        result = ef.cache_get("read_test")
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 5, f"Cache read took {elapsed:.2f}ms, expected < 5ms"
        assert result is not None
    
    def test_100_cache_operations_under_100ms(self, tmp_path):
        """100 cache read/write cycles should complete in under 100ms."""
        ef.config.cache_dir = tmp_path / ".cache_perf"
        ef.config.cache_dir.mkdir()
        
        start = time.perf_counter()
        
        for i in range(100):
            ef.cache_set(f"bulk_{i}", {"index": i})
            ef.cache_get(f"bulk_{i}")
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 100, f"Bulk cache ops took {elapsed:.2f}ms, expected < 100ms"


# =============================================================================
# Memory/Scale Tests  
# =============================================================================

class TestScalePerformance:
    """Performance tests for larger scale operations."""
    
    def test_10000_entities_under_500ms(self, reset_config):
        """Processing 10000 entities should complete in under 500ms."""
        entities = [
            {"title": f"Article {i}", "views": random.randint(0, 1_000_000)}
            for i in range(10000)
        ]
        
        start = time.perf_counter()
        
        result = ef.filter_entities(entities)
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 500, f"10k filter took {elapsed:.2f}ms, expected < 500ms"
    
    def test_date_range_calculation_fast(self):
        """Date range calculation should be fast."""
        start = time.perf_counter()
        
        for _ in range(1000):
            ef._date_range()
        
        elapsed = (time.perf_counter() - start) * 1000
        
        assert elapsed < 50, f"1000 date ranges took {elapsed:.2f}ms, expected < 50ms"


# =============================================================================
# Benchmark Report
# =============================================================================

class TestBenchmarkReport:
    """Generate a simple benchmark report."""
    
    def test_benchmark_summary(self, large_entity_list, large_view_dict, tmp_path, reset_config, capsys):
        """Print benchmark summary for reference."""
        ef.config.cache_dir = tmp_path / ".cache_bench"
        ef.config.cache_dir.mkdir()
        
        results = {}
        
        # Filter benchmark
        start = time.perf_counter()
        ef.filter_entities(large_entity_list)
        results['filter_1000'] = (time.perf_counter() - start) * 1000
        
        # Rank benchmark
        start = time.perf_counter()
        ef._rank_and_filter(large_view_dict, limit=100)
        results['rank_1000'] = (time.perf_counter() - start) * 1000
        
        # Cache write benchmark
        start = time.perf_counter()
        ef.cache_set("bench", {"data": list(range(100))})
        results['cache_write'] = (time.perf_counter() - start) * 1000
        
        # Cache read benchmark
        start = time.perf_counter()
        ef.cache_get("bench")
        results['cache_read'] = (time.perf_counter() - start) * 1000
        
        # Print summary
        print("\n" + "="*50)
        print("PERFORMANCE BENCHMARK RESULTS")
        print("="*50)
        for name, ms in results.items():
            print(f"  {name:20} {ms:8.2f} ms")
        print("="*50)
        
        # All benchmarks should complete
        assert all(v > 0 for v in results.values())


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
