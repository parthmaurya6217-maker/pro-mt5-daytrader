#!/usr/bin/env python3
"""
Tests for stale report/plan handling.
"""

import sys
import os
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from risk_guard import RiskGuard, create_risk_guard, RiskCheckResult
from report_writer import ReportWriter, create_report_writer


def test_stale_market_report_blocked():
    """Test that stale market report is detected."""
    guard = create_risk_guard()

    # Fresh plan but stale report
    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending",
        "position_size_model": {"lot_size": 0.10},
        "created_at_utc": datetime.now(timezone.utc).isoformat()
    }

    # Stale report (45 minutes old)
    stale_report = {
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat(),
        "symbol": "EURUSD",
        "recommendation": "TRADE"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market, stale_report)

    # Should have report freshness warning/failure
    report_check = next((c for c in result.checks if c.check_name == "report_freshness"), None)
    assert report_check is not None
    # With default 30 min freshness, 45 min old report should fail
    assert report_check.result == RiskCheckResult.FAIL
    assert "REPORT_STALE" in report_check.details
    print("[OK] Stale market report detected and blocked")


def test_fresh_market_report_passes():
    """Test that fresh market report passes."""
    guard = create_risk_guard()

    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending",
        "position_size_model": {"lot_size": 0.10},
        "created_at_utc": datetime.now(timezone.utc).isoformat()
    }

    # Fresh report (5 minutes old)
    fresh_report = {
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "symbol": "EURUSD",
        "recommendation": "TRADE"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market, fresh_report)

    report_check = next((c for c in result.checks if c.check_name == "report_freshness"), None)
    assert report_check is not None
    assert report_check.result == RiskCheckResult.PASS
    print("[OK] Fresh market report passes")


def test_stale_plan_blocked():
    """Test that stale trade plan is blocked."""
    guard = create_risk_guard()

    # Stale plan (45 minutes old)
    stale_plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending",
        "position_size_model": {"lot_size": 0.10},
        "created_at_utc": (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(stale_plan, account, market)

    plan_check = next((c for c in result.checks if c.check_name == "plan_freshness"), None)
    assert plan_check is not None
    assert plan_check.result == RiskCheckResult.FAIL
    assert "PLAN_STALE" in plan_check.details
    print("[OK] Stale trade plan detected and blocked")


def test_expired_plan_blocked():
    """Test that expired plan is blocked."""
    guard = create_risk_guard()

    # Plan with expiration in the past
    expired_plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending",
        "position_size_model": {"lot_size": 0.10},
        "created_at_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        "expires_at_utc": (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()  # Expired 30 min ago
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(expired_plan, account, market)

    plan_check = next((c for c in result.checks if c.check_name == "plan_freshness"), None)
    assert plan_check is not None
    assert plan_check.result == RiskCheckResult.FAIL
    assert "expired" in plan_check.details.lower()
    print("[OK] Expired trade plan detected and blocked")


def test_report_loading_with_timestamps():
    """Test that report writer handles timestamps correctly."""
    writer = create_report_writer("./test_state")

    # Save report with specific timestamp
    report = {
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "recommendation": "TRADE"
    }

    path = writer.save_market_report(report)
    loaded = writer.load_market_report("report_20261210_101500_EURUSD")
    assert loaded is not None
    assert loaded["created_at_utc"] == "2026-12-10T10:15:00Z"
    print("[OK] Report saved and loaded with timestamp")

    # Get latest
    latest = writer.get_latest_report("EURUSD")
    assert latest is not None
    assert latest["report_id"] == "report_20261210_101500_EURUSD"
    print("[OK] Latest report retrieved")

    # Cleanup
    import shutil
    shutil.rmtree("./test_state", ignore_errors=True)

    print("test_report_loading_with_timestamps PASSED")


if __name__ == "__main__":
    test_stale_market_report_blocked()
    test_fresh_market_report_passes()
    test_stale_plan_blocked()
    test_expired_plan_blocked()
    test_report_loading_with_timestamps()
    print("\n[SUCCESS] All stale report/plan tests PASSED")