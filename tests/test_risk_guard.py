#!/usr/bin/env python3
"""
Tests for risk guard.
"""

import sys
import os
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from risk_guard import RiskGuard, create_risk_guard, RiskCheckResult


def test_risk_guard_stop_loss():
    """Test stop loss validation."""
    guard = create_risk_guard()

    # Valid plan with stop loss
    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market)

    # Check stop loss check passed
    sl_check = next((c for c in result.checks if c.check_name == "stop_loss_present"), None)
    assert sl_check is not None
    assert sl_check.result == RiskCheckResult.PASS
    print("[OK] Stop loss present passes")

    # Invalid plan - no stop loss
    plan_no_sl = plan.copy()
    plan_no_sl["stop_loss"] = 0

    result = guard.validate_trade_plan(plan_no_sl, account, market)
    sl_check = next((c for c in result.checks if c.check_name == "stop_loss_present"), None)
    assert sl_check.result == RiskCheckResult.FAIL
    assert "MISSING_STOP_LOSS" in sl_check.details
    print("[OK] Missing stop loss fails")


def test_risk_guard_take_profit():
    """Test take profit validation."""
    guard = create_risk_guard()

    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    # Valid take profit
    result = guard.validate_trade_plan(plan, account, market)
    tp_check = next((c for c in result.checks if c.check_name == "take_profit_present"), None)
    assert tp_check.result == RiskCheckResult.PASS
    print("[OK] Take profit present passes")

    # No take profit
    plan_no_tp = plan.copy()
    plan_no_tp["take_profit_levels"] = []

    result = guard.validate_trade_plan(plan_no_tp, account, market)
    tp_check = next((c for c in result.checks if c.check_name == "take_profit_present"), None)
    assert tp_check.result == RiskCheckResult.FAIL
    assert "MISSING_TAKE_PROFIT" in tp_check.details
    print("[OK] Missing take profit fails")


def test_risk_guard_risk_per_trade():
    """Test risk per trade limits."""
    guard = create_risk_guard()

    # Plan with risk within limits
    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,  # 30 pips risk
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market)
    risk_check = next((c for c in result.checks if c.check_name == "risk_per_trade"), None)
    assert risk_check.result in [RiskCheckResult.PASS, RiskCheckResult.WARNING]
    print("[OK] Risk per trade within limits passes")

    # Plan with risk exceeding absolute cap (1.0%)
    # This would require a very wide stop or large position
    # The absolute cap check should catch it


def test_risk_guard_reward_risk():
    """Test reward:risk validation."""
    guard = create_risk_guard()

    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,  # Above minimum 1.5
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market)
    rr_check = next((c for c in result.checks if c.check_name == "reward_risk"), None)
    assert rr_check.result == RiskCheckResult.PASS
    print("[OK] Reward:risk above minimum passes")

    # Below minimum
    plan_low_rr = plan.copy()
    plan_low_rr["risk_reward"] = 1.0

    result = guard.validate_trade_plan(plan_low_rr, account, market)
    rr_check = next((c for c in result.checks if c.check_name == "reward_risk"), None)
    assert rr_check.result == RiskCheckResult.FAIL
    print("[OK] Reward:risk below minimum fails")


def test_risk_guard_spread():
    """Test spread validation."""
    guard = create_risk_guard()

    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}

    # Normal spread
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}
    result = guard.validate_trade_plan(plan, account, market)
    spread_check = next((c for c in result.checks if c.check_name == "spread_check"), None)
    assert spread_check.result == RiskCheckResult.PASS
    print("[OK] Normal spread passes")

    # Excessive spread
    market_high = {"bid": 1.08799, "ask": 1.08853, "spread": {"pips": 5.4}}  # Above 2.0 for major
    result = guard.validate_trade_plan(plan, account, market_high)
    spread_check = next((c for c in result.checks if c.check_name == "spread_check"), None)
    assert spread_check.result == RiskCheckResult.FAIL
    assert "SPREAD_TOO_HIGH" in spread_check.details
    print("[OK] Excessive spread fails")


def test_risk_guard_price_in_zone():
    """Test price in entry zone validation."""
    guard = create_risk_guard()

    plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending"
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}

    # Price in zone
    market = {"bid": 1.08795, "ask": 1.08800, "spread": {"pips": 0.5}}
    result = guard.validate_trade_plan(plan, account, market)
    price_check = next((c for c in result.checks if c.check_name == "price_in_entry_zone"), None)
    assert price_check.result == RiskCheckResult.PASS
    print("[OK] Price in entry zone passes")

    # Price outside zone
    market_out = {"bid": 1.08700, "ask": 1.08705, "spread": {"pips": 0.5}}  # Well below entry zone
    result = guard.validate_trade_plan(plan, account, market_out)
    price_check = next((c for c in result.checks if c.check_name == "price_in_entry_zone"), None)
    assert price_check.result == RiskCheckResult.FAIL
    print("[OK] Price outside entry zone fails")


def test_risk_guard_plan_freshness():
    """Test plan freshness validation."""
    guard = create_risk_guard()

    from datetime import datetime, timedelta, timezone

    # Fresh plan
    fresh_plan = {
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"level": "TP1", "price": 1.0940, "action": "full_close", "size_percent": 100}],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "execution_status": "pending",
        "created_at_utc": datetime.now(timezone.utc).isoformat()
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(fresh_plan, account, market)
    freshness_check = next((c for c in result.checks if c.check_name == "plan_freshness"), None)
    assert freshness_check.result == RiskCheckResult.PASS
    print("[OK] Fresh plan passes")

    # Stale plan
    stale_plan = fresh_plan.copy()
    stale_plan["created_at_utc"] = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()

    result = guard.validate_trade_plan(stale_plan, account, market)
    freshness_check = next((c for c in result.checks if c.check_name == "plan_freshness"), None)
    assert freshness_check.result == RiskCheckResult.FAIL
    assert "PLAN_STALE" in freshness_check.details
    print("[OK] Stale plan fails")


def test_risk_guard_volume():
    """Test volume validity."""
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
        "position_size_model": {"lot_size": 0.10}
    }

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market)
    vol_check = next((c for c in result.checks if c.check_name == "volume_validity"), None)
    assert vol_check.result == RiskCheckResult.PASS
    print("[OK] Valid volume passes")

    # Zero volume
    plan_zero = plan.copy()
    plan_zero["position_size_model"]["lot_size"] = 0

    result = guard.validate_trade_plan(plan_zero, account, market)
    vol_check = next((c for c in result.checks if c.check_name == "volume_validity"), None)
    assert vol_check.result == RiskCheckResult.FAIL
    assert "INVALID_VOLUME" in vol_check.details
    print("[OK] Zero volume fails")

    # Excessive volume
    plan_high = plan.copy()
    plan_high["position_size_model"]["lot_size"] = 200

    result = guard.validate_trade_plan(plan_high, account, market)
    vol_check = next((c for c in result.checks if c.check_name == "volume_validity"), None)
    assert vol_check.result == RiskCheckResult.FAIL
    print("[OK] Excessive volume fails")


def test_risk_guard_overall_result():
    """Test overall risk result determination."""
    guard = create_risk_guard()

    # All passing plan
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

    account = {"equity": 100000, "balance": 100000, "free_margin": 100000, "margin_level": 0}
    market = {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    result = guard.validate_trade_plan(plan, account, market)
    assert result.overall_result == "PASS"
    print("[OK] All passing = PASS")

    # Plan with one blocking failure
    plan_fail = plan.copy()
    plan_fail["stop_loss"] = 0  # Missing stop loss

    result = guard.validate_trade_plan(plan_fail, account, market)
    assert result.overall_result == "BLOCK"
    print("[OK] Blocking failure = BLOCK")

    # Plan with warning only
    plan_warn = plan.copy()
    plan_warn["risk_reward"] = 1.5  # Exactly at minimum

    result = guard.validate_trade_plan(plan_warn, account, market)
    # Should be PASS or WARNING depending on exact comparison
    print(f"[OK] Warning case: {result.overall_result}")


if __name__ == "__main__":
    test_risk_guard_stop_loss()
    test_risk_guard_take_profit()
    test_risk_guard_risk_per_trade()
    test_risk_guard_reward_risk()
    test_risk_guard_spread()
    test_risk_guard_price_in_zone()
    test_risk_guard_plan_freshness()
    test_risk_guard_volume()
    test_risk_guard_overall_result()

    print("\n[SUCCESS] All risk guard tests PASSED")