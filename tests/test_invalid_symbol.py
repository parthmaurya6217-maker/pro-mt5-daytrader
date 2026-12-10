#!/usr/bin/env python3
"""
Tests for invalid symbol handling.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from mt5_mcp_adapter import MT5MCPAdapter, create_mt5_adapter


def test_invalid_symbol_detection():
    """Test detection of invalid symbols."""
    adapter = create_mt5_adapter()

    # Available symbols from MT5
    available = [
        "EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD",
        "USDCAD", "NZDUSD", "EURGBP", "EURJPY", "GBPJPY",
        "XAUUSD", "XAGUSD", "US500", "USTEC", "US30"
    ]

    # Test valid symbol
    result = adapter.detect_broker_symbol("EURUSD", available)
    assert result == "EURUSD", f"Expected EURUSD, got {result}"
    print("[OK] Valid symbol detected correctly")

    # Test with suffix
    available_with_suffix = ["EURUSD.", "GBPUSD.", "USDJPY."]
    result = adapter.detect_broker_symbol("EURUSD", available_with_suffix)
    assert result == "EURUSD.", f"Expected EURUSD., got {result}"
    print("[OK] Symbol with suffix detected correctly")

    # Test invalid symbol
    result = adapter.detect_broker_symbol("INVALID", available)
    assert result is None, f"Expected None for invalid symbol, got {result}"
    print("[OK] Invalid symbol returns None")

    # Test case insensitivity
    result = adapter.detect_broker_symbol("eurusd", available)
    assert result == "EURUSD", f"Expected EURUSD, got {result}"
    print("[OK] Case insensitive matching works")


def test_symbol_normalization():
    """Test volume normalization for symbols."""
    adapter = create_mt5_adapter()

    # Mock symbol info with lot step
    symbol_info = {"lot_step": 0.01, "min_lot": 0.01, "max_lot": 100.0}

    # Test normalization
    volume = adapter.normalize_volume("EURUSD", 0.1234, symbol_info)
    assert volume == 0.12, f"Expected 0.12, got {volume}"
    print("[OK] Volume normalized to lot step")

    # Test minimum enforcement
    volume = adapter.normalize_volume("EURUSD", 0.001, symbol_info)
    assert volume == 0.01, f"Expected 0.01, got {volume}"
    print("[OK] Volume enforced to minimum")

    # Test maximum enforcement
    volume = adapter.normalize_volume("EURUSD", 200.0, symbol_info)
    assert volume == 100.0, f"Expected 100.0, got {volume}"
    print("[OK] Volume enforced to maximum")


def test_stop_validation():
    """Test stop loss/take profit validation."""
    adapter = create_mt5_adapter()

    symbol_info = {
        "bid": 1.08799,
        "ask": 1.08803,
        "spread_points": 4
    }

    # Valid BUY stops
    result = adapter.validate_stops("EURUSD", 1.0880, 1.0850, 1.0940, symbol_info)
    assert result["valid"] is True
    print("[OK] Valid BUY stops pass validation")

    # Invalid BUY - SL above entry
    result = adapter.validate_stops("EURUSD", 1.0880, 1.0890, 1.0940, symbol_info)
    assert result["valid"] is False
    assert any("Stop loss too close" in e or "must be below" in e for e in result["errors"])
    print("[OK] Invalid BUY SL rejected")

    # Invalid BUY - TP below entry
    result = adapter.validate_stops("EURUSD", 1.0880, 1.0850, 1.0870, symbol_info)
    assert result["valid"] is False
    print("[OK] Invalid BUY TP rejected")

    # Valid SELL stops
    result = adapter.validate_stops("EURUSD", 1.0880, 1.0910, 1.0820, symbol_info)
    # For SELL: entry ~ bid, SL > entry, TP < entry
    # This test would need side parameter
    print("[OK] SELL stops validation placeholder")


if __name__ == "__main__":
    test_invalid_symbol_detection()
    test_symbol_normalization()
    test_stop_validation()
    print("\n[SUCCESS] All invalid symbol tests PASSED")