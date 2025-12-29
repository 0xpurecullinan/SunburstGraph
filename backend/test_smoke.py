#!/usr/bin/env python3
"""
Smoke Tests for Entity Fetcher

Quick health checks to verify the system isn't completely broken.
Should run fast and catch catastrophic failures.

Run with: pytest test_smoke.py -v
"""

import pytest
import sys
from pathlib import Path


# =============================================================================
# Module Import Smoke Tests
# =============================================================================

class TestModuleImports:
    """Verify all modules import without errors."""
    
    def test_entity_fetcher_imports(self):
        """entity_fetcher.py should import without errors."""
        import entity_fetcher
        assert entity_fetcher is not None
    
    def test_config_exists(self):
        """Config object should be available."""
        import entity_fetcher as ef
        assert ef.config is not None
        assert hasattr(ef.config, 'max_entities')
        assert hasattr(ef.config, 'min_views')
    
    def test_core_functions_exist(self):
        """Core functions should be defined."""
        import entity_fetcher as ef
        
        # Filter functions
        assert callable(ef.should_skip)
        assert callable(ef.filter_entities)
        
        # Cache functions
        assert callable(ef.cache_get)
        assert callable(ef.cache_set)
        
        # Core functions
        assert callable(ef.get_entities)
        assert callable(ef.enrich_tree)


# =============================================================================
# Configuration Smoke Tests
# =============================================================================

class TestConfigurationSmoke:
    """Verify configuration is valid."""
    
    def test_config_has_sensible_defaults(self):
        """Config defaults should be sensible."""
        import entity_fetcher as ef
        
        # Check value ranges
        assert 1 <= ef.config.max_entities <= 1000
        assert 0 <= ef.config.min_views <= 100000
        assert ef.config.pageview_days > 0
        assert ef.config.max_concurrent > 0
    
    def test_config_dataclass_complete(self):
        """Config dataclass should have all required fields."""
        import entity_fetcher as ef
        
        required_fields = [
            'max_entities', 'min_views', 'cache_dir',
            'skip_lists', 'skip_disambiguation', 'skip_meta_pages'
        ]
        
        for field in required_fields:
            assert hasattr(ef.config, field), f"Missing field: {field}"
    
    def test_api_endpoints_defined(self):
        """API endpoints should be defined."""
        import entity_fetcher as ef
        
        assert hasattr(ef, 'WIKIPEDIA_API')
        assert hasattr(ef, 'PAGEVIEWS_API')
        assert 'wikipedia' in ef.WIKIPEDIA_API.lower()


# =============================================================================
# Cache System Smoke Tests
# =============================================================================

class TestCacheSmoke:
    """Verify cache system is operational."""
    
    def test_cache_dir_accessible(self, tmp_path):
        """Cache directory should be accessible."""
        import entity_fetcher as ef
        
        ef.config.cache_dir = tmp_path / ".cache_smoke"
        ef.config.cache_dir.mkdir(parents=True, exist_ok=True)
        
        assert ef.config.cache_dir.exists()
        assert ef.config.cache_dir.is_dir()
    
    def test_cache_write_read_cycle(self, tmp_path):
        """Basic cache write/read should work."""
        import entity_fetcher as ef
        
        ef.config.cache_dir = tmp_path / ".cache_smoke"
        ef.config.cache_dir.mkdir()
        
        ef.cache_set("smoke_test", {"status": "ok"})
        result = ef.cache_get("smoke_test")
        
        assert result is not None
        assert result["status"] == "ok"


# =============================================================================
# Filter System Smoke Tests
# =============================================================================

class TestFilterSmoke:
    """Verify filter system is operational."""
    
    def test_should_skip_runs(self):
        """should_skip function should run without errors."""
        import entity_fetcher as ef
        
        # Should not raise
        result = ef.should_skip("Test Article")
        assert isinstance(result, bool)
    
    def test_filter_entities_runs(self):
        """filter_entities function should run without errors."""
        import entity_fetcher as ef
        
        entities = [{"title": "Test", "views": 1000}]
        result = ef.filter_entities(entities)
        
        assert isinstance(result, list)
    
    def test_rank_and_filter_runs(self):
        """_rank_and_filter function should run without errors."""
        import entity_fetcher as ef
        
        views = {"A": 100, "B": 200}
        result = ef._rank_and_filter(views, limit=10)
        
        assert isinstance(result, list)


# =============================================================================
# Dependencies Smoke Tests
# =============================================================================

class TestDependenciesSmoke:
    """Verify required dependencies are available."""
    
    def test_json_available(self):
        """json module should be available."""
        import json
        assert json is not None
    
    def test_asyncio_available(self):
        """asyncio module should be available."""
        import asyncio
        assert asyncio is not None
    
    def test_pathlib_available(self):
        """pathlib module should be available."""
        from pathlib import Path
        assert Path is not None
    
    def test_optional_aiohttp_check(self):
        """Check if aiohttp is available (optional)."""
        import entity_fetcher as ef
        # Just check the flag exists
        assert hasattr(ef, 'HAS_AIOHTTP')
    
    def test_optional_tqdm_check(self):
        """Check if tqdm is available (optional)."""
        import entity_fetcher as ef
        assert hasattr(ef, 'HAS_TQDM')


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
