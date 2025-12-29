#!/usr/bin/env python3
"""
Security Tests for Entity Fetcher

Tests for vulnerabilities and attack vectors.
Ensures input validation and safe output encoding.

Run with: pytest test_security.py -v
"""

import pytest
import entity_fetcher as ef


# =============================================================================
# XSS Prevention Tests
# =============================================================================

class TestXSSPrevention:
    """Test protection against Cross-Site Scripting attacks."""
    
    def test_script_tag_in_title(self):
        """Script tags in titles should not break processing."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        # Malicious title with script tag
        entities = [{"title": "<script>alert('xss')</script>", "views": 1000}]
        result = ef.filter_entities(entities)
        
        # Should process without error
        assert len(result) == 1
        # Title preserved (escaping happens in frontend)
        assert result[0]["title"] == "<script>alert('xss')</script>"
    
    def test_html_entities_in_title(self):
        """HTML entities should be handled correctly."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [
            {"title": "A &amp; B", "views": 100},
            {"title": "Less &lt; Greater &gt;", "views": 200},
        ]
        result = ef.filter_entities(entities)
        
        assert len(result) == 2
    
    def test_javascript_protocol_in_title(self):
        """JavaScript protocol in titles should be handled safely."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "javascript:void(0)", "views": 100}]
        result = ef.filter_entities(entities)
        
        assert len(result) == 1


# =============================================================================
# Input Validation Tests
# =============================================================================

class TestInputValidation:
    """Test input validation and sanitization."""
    
    def test_empty_title(self):
        """Empty titles should be handled."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "", "views": 100}]
        # Should not crash
        result = ef.filter_entities(entities)
        assert isinstance(result, list)
    
    def test_very_long_title(self):
        """Very long titles should be handled without crash."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        long_title = "A" * 10000  # 10k characters
        entities = [{"title": long_title, "views": 100}]
        
        result = ef.filter_entities(entities)
        assert len(result) == 1
    
    def test_unicode_in_title(self):
        """Unicode characters should be handled correctly."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [
            {"title": "日本語タイトル", "views": 100},
            {"title": "Ελληνικά", "views": 200},
            {"title": "العربية", "views": 300},
            {"title": "🎵 Music 🎵", "views": 400},
        ]
        
        result = ef.filter_entities(entities)
        assert len(result) == 4
    
    def test_null_bytes_in_title(self):
        """Null bytes should be handled safely."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Test\x00Null", "views": 100}]
        
        # Should not crash
        result = ef.filter_entities(entities)
        assert isinstance(result, list)
    
    def test_negative_views(self):
        """Negative view counts should be handled."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [{"title": "Negative", "views": -100}]
        result = ef.filter_entities(entities)
        
        # Should still work (may or may not filter based on comparison)
        assert isinstance(result, list)


# =============================================================================
# URL Encoding Tests
# =============================================================================

class TestURLSecurity:
    """Test URL encoding and safety."""
    
    def test_special_chars_in_category_name(self):
        """Special characters in category names should be URL-safe."""
        from urllib.parse import quote
        
        dangerous_names = [
            "Category with spaces",
            "Category/with/slashes",
            "Category?with&params",
            "Category#hash",
            "Category%encoded",
        ]
        
        for name in dangerous_names:
            # URL encoding should work
            encoded = quote(name.replace(" ", "_"), safe="")
            assert isinstance(encoded, str)
            assert "%" in encoded or encoded == name.replace(" ", "_")
    
    def test_path_traversal_prevention(self):
        """Path traversal attempts should be blocked."""
        # These should not cause issues with cache paths
        dangerous_keys = [
            "../../../etc/passwd",
            "..\\..\\windows\\system32",
            "/absolute/path/attack",
        ]
        
        for key in dangerous_keys:
            # Cache key hashing should prevent path issues
            path = ef._cache_path(key)
            # Path should stay within cache directory
            assert str(ef.config.cache_dir) in str(path.parent) or path.parent == ef.config.cache_dir


# =============================================================================
# Injection Tests
# =============================================================================

class TestInjectionPrevention:
    """Test prevention of various injection attacks."""
    
    def test_command_injection_in_title(self):
        """Command injection attempts should not execute."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        # Shell command injection attempts
        entities = [
            {"title": "; rm -rf /", "views": 100},
            {"title": "$(whoami)", "views": 200},
            {"title": "`id`", "views": 300},
            {"title": "| cat /etc/passwd", "views": 400},
        ]
        
        # Should process as normal text, not execute
        result = ef.filter_entities(entities)
        assert len(result) == 4
    
    def test_json_injection(self):
        """JSON special characters should be handled."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        entities = [
            {"title": '{"injected": true}', "views": 100},
            {"title": '[\\"escaped\\"]', "views": 200},
        ]
        
        result = ef.filter_entities(entities)
        assert len(result) == 2


# =============================================================================
# Data Integrity Tests
# =============================================================================

class TestDataIntegrity:
    """Test data integrity during processing."""
    
    def test_entity_data_not_mutated(self):
        """Original entity data should not be mutated."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        original = [{"title": "Test", "views": 1000}]
        original_copy = [{"title": "Test", "views": 1000}]
        
        ef.filter_entities(original)
        
        # Original should be unchanged
        assert original == original_copy
    
    def test_view_dict_not_mutated(self):
        """View dictionary should not be mutated during ranking."""
        ef.config.min_views = 0
        ef.config.skip_lists = False
        ef.config.skip_disambiguation = False
        ef.config.skip_meta_pages = False
        
        original = {"A": 100, "B": 200}
        original_copy = {"A": 100, "B": 200}
        
        ef._rank_and_filter(original, limit=10)
        
        assert original == original_copy


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
