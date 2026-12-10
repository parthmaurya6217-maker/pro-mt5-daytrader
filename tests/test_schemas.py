#!/usr/bin/env python3
"""
Tests for schema validation.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from schema_validate import SchemaValidator, create_schema_validator


def test_market_report_schema():
    """Test market report schema validation."""
    schemas_dir = os.path.join(os.path.dirname(__file__), '..', 'schemas')
    validator = create_schema_validator(schemas_dir)

    # Valid report
    valid_report = {
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "asset_class": "forex",
        "broker_symbol": "EURUSD",
        "current_price": {"bid": 1.08799, "ask": 1.08803, "mid": 1.08801, "timestamp_utc": "2026-12-10T10:15:00Z"},
        "spread": {"pips": 0.4, "points": 4, "raw": 0.00004},
        "session": "london",
        "market_status": "open",
        "data_sources": ["MT5"],
        "timeframes": {"higher": ["D1", "H4"], "intraday": ["H1", "M15"], "execution": ["M5", "M1"]},
        "higher_timeframe_bias": {"direction": "bullish", "strength": "moderate", "key_levels": [], "notes": ""},
        "intraday_bias": {"direction": "bullish", "strength": "moderate", "structure": "trending", "notes": ""},
        "trend_analysis": {"primary_trend": "up", "trend_strength": "moderate", "adx_if_available": None, "notes": ""},
        "market_structure": {"structure_type": "higher_highs_higher_lows", "swing_highs": [], "swing_lows": [], "break_of_structure": False, "notes": ""},
        "support_levels": [],
        "resistance_levels": [],
        "liquidity_zones": [],
        "volatility_analysis": {"atr_pips": 15, "atr_percent": 0.1, "volatility_regime": "normal", "expected_range_pips": 30, "notes": ""},
        "news_risk": {"upcoming_events": [], "blackout_active": False, "high_impact_events": 0, "notes": ""},
        "macro_context": {"dxy_trend": "neutral", "yield_curve": "normal", "risk_sentiment": "neutral", "central_bank_bias": "neutral", "notes": ""},
        "correlation_context": {"correlated_symbols": [], "correlation_strength": "moderate", "divergence_notes": ""},
        "time_machine_results": {"available": False, "sample_size": 0, "similar_setups": 0, "win_rate": 0, "avg_r": 0, "max_adverse_excursion": 0, "max_favorable_excursion": 0, "time_to_target_estimate": "N/A", "failure_conditions": [], "limitations": "", "verdict": "N/A"},
        "setup_candidates": [],
        "no_trade_conditions": [],
        "confidence_score": 0.5,
        "recommendation": "WAIT",
        "notes": ""
    }

    valid, errors = validator.validate_market_report(valid_report)
    assert valid, f"Valid report should pass: {errors}"
    print("[OK] Valid market report passes validation")

    # Invalid report - missing required field
    invalid_report = valid_report.copy()
    del invalid_report["symbol"]

    valid, errors = validator.validate_market_report(invalid_report)
    assert not valid, "Invalid report should fail"
    assert len(errors) > 0, "Should have error messages"
    print("[OK] Invalid market report fails validation")

    print("test_market_report_schema PASSED")


def test_trade_plan_schema():
    """Test trade plan schema validation."""
    schemas_dir = os.path.join(os.path.dirname(__file__), '..', 'schemas')
    validator = create_schema_validator(schemas_dir)

    valid_plan = {
        "plan_id": "plan_20261210_101500_EURUSD",
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "expires_at_utc": "2026-12-10T10:45:00Z",
        "symbol": "EURUSD",
        "broker_symbol": "EURUSD",
        "asset_class": "forex",
        "side": "buy",
        "setup_type": "breakout",
        "entry_type": "market",
        "entry_zone": {"min": 1.0879, "max": 1.0881, "ideal": 1.0880},
        "exact_entry_if_applicable": None,
        "stop_loss": 1.0850,
        "take_profit_levels": [
            {"level": "TP1", "price": 1.0910, "action": "partial_close", "size_percent": 50},
            {"level": "TP2", "price": 1.0940, "action": "full_close", "size_percent": 50}
        ],
        "partial_take_profit_rules": {"tp1_close_percent": 50, "tp1_move_sl_to_be": True, "tp2_close_percent": 50, "tp2_trail": True, "trail_start_at_r": 1.0, "trail_distance_pips": 10},
        "trailing_stop_rules": {"enabled": True, "activation_r": 1.0, "trail_distance_pips": 10, "step_pips": 5},
        "invalidation_conditions": ["Price closes below stop loss"],
        "risk_reward": 2.0,
        "max_risk_percent": 0.5,
        "max_spread": 2.0,
        "max_slippage": 1.0,
        "news_blackout_start": None,
        "news_blackout_end": None,
        "position_size_model": {"model": "fixed_percent", "risk_amount": 500, "risk_percent": 0.5, "lot_size": 0.10, "contract_size": 100000, "margin_required": 1000, "leverage_used": 100},
        "confidence_score": 0.7,
        "execution_status": "pending",
        "reasons_for_trade": ["Breakout above resistance"],
        "reasons_against_trade": [],
        "final_decision": "TRADE"
    }

    valid, errors = validator.validate_trade_plan(valid_plan)
    assert valid, f"Valid plan should pass: {errors}"
    print("[OK] Valid trade plan passes validation")

    # Invalid plan - missing required field
    invalid_plan = valid_plan.copy()
    del invalid_plan["stop_loss"]

    valid, errors = validator.validate_trade_plan(invalid_plan)
    assert not valid, "Invalid plan should fail"
    print("[OK] Invalid trade plan fails validation")

    print("test_trade_plan_schema PASSED")


def test_order_ticket_schema():
    """Test order ticket schema validation."""
    schemas_dir = os.path.join(os.path.dirname(__file__), '..', 'schemas')
    validator = create_schema_validator(schemas_dir)

    valid_ticket = {
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "plan_id": "plan_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "broker_symbol": "EURUSD",
        "account_id_hash": "abc123",
        "side": "buy",
        "order_type": "market",
        "volume_lots": 0.10,
        "entry_price": 1.0880,
        "stop_loss": 1.0850,
        "take_profit": 1.0940,
        "take_profit_levels": [
            {"level": "TP1", "price": 1.0910, "action": "partial_close", "size_percent": 50},
            {"level": "TP2", "price": 1.0940, "action": "full_close", "size_percent": 50}
        ],
        "risk_amount_account_currency": 500,
        "risk_percent": 0.5,
        "estimated_margin": 1000,
        "estimated_commission": 7,
        "spread_at_creation": 0.4,
        "max_slippage": 1.0,
        "reward_risk_ratio": 2.0,
        "live_execution_allowed": False,
        "confirmation_required": True,
        "confirmation_phrase": "CONFIRM LIVE MT5 ORDER",
        "risk_checks_passed": ["stop_loss_present", "take_profit_present"],
        "blocked_reasons": [],
        "mcp_payload_preview": {"method": "mcp__metatrader__place_market_order", "params": {}}
    }

    valid, errors = validator.validate_order_ticket(valid_ticket)
    assert valid, f"Valid ticket should pass: {errors}"
    print("[OK] Valid order ticket passes validation")

    print("test_order_ticket_schema PASSED")


def test_execution_receipt_schema():
    """Test execution receipt schema validation."""
    schemas_dir = os.path.join(os.path.dirname(__file__), '..', 'schemas')
    validator = create_schema_validator(schemas_dir)

    valid_receipt = {
        "receipt_id": "receipt_20261210_101500_EURUSD",
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "executed_at_utc": "2026-12-10T10:15:00Z",
        "mcp_server": "metatrader",
        "broker": "MetaTrader 5",
        "account_id_hash": "abc123",
        "symbol": "EURUSD",
        "side": "buy",
        "order_type": "market",
        "requested_volume": 0.10,
        "filled_volume": 0.10,
        "requested_price": 1.0880,
        "filled_price": 1.08805,
        "stop_loss": 1.0850,
        "take_profit": 1.0940,
        "broker_order_id": "MT5_12345",
        "broker_position_id": "MT5_POS_12345",
        "status": "filled",
        "raw_response_path": "logs/mt5_response.json",
        "warnings": [],
        "next_monitoring_action": "Monitor SL at 1.0850, TP at 1.0940"
    }

    valid, errors = validator.validate_execution_receipt(valid_receipt)
    assert valid, f"Valid receipt should pass: {errors}"
    print("[OK] Valid execution receipt passes validation")

    print("test_execution_receipt_schema PASSED")


def test_risk_check_schema():
    """Test risk check schema validation."""
    schemas_dir = os.path.join(os.path.dirname(__file__), '..', 'schemas')
    validator = create_schema_validator(schemas_dir)

    valid_risk = {
        "check_id": "risk_20261210_101500_EURUSD",
        "timestamp_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "overall_result": "PASS",
        "checks": [
            {"check_name": "stop_loss_present", "result": "PASS", "details": "Stop loss present", "threshold": "SL > 0", "actual_value": "1.0850", "is_blocking": True}
        ],
        "account_snapshot": {"balance": 100000, "equity": 100000, "free_margin": 100000, "margin_level": 0, "daily_pnl": 0, "open_positions_count": 0, "open_positions_exposure": 0},
        "position_sizing": {"recommended_lots": 0.10, "risk_amount": 500, "risk_percent": 0.5, "margin_required": 1000, "max_allowed_lots": 0.20, "sizing_method": "fixed_percent"},
        "market_conditions": {"current_spread_pips": 0.4, "max_allowed_spread_pips": 2.0, "slippage_estimate_pips": 0.2, "news_blackout_active": False, "session": "london", "volatility_regime": "normal"},
        "blocked_reasons": []
    }

    valid, errors = validator.validate_risk_check(valid_risk)
    assert valid, f"Valid risk check should pass: {errors}"
    print("[OK] Valid risk check passes validation")

    print("test_risk_check_schema PASSED")


if __name__ == "__main__":
    test_market_report_schema()
    test_trade_plan_schema()
    test_order_ticket_schema()
    test_execution_receipt_schema()
    test_risk_check_schema()
    print("\n[SUCCESS] All schema tests PASSED")