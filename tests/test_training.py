#!/usr/bin/env python3
"""
Tests for the training system.
"""

import sys
import os
import tempfile
import shutil
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

# Import training modules
from training.demo_account_guard import DemoAccountGuard, TrainingDemoGuard, assert_demo_account
from training.training_state import TrainingStateManager, TrainingState, TrainingRun, TrainingCycle
from training.analysis_pipeline import AnalysisPipeline
from training.demo_execution_engine import DemoExecutionEngine
from training.position_supervisor import PositionSupervisor
from training.trade_journal import TradeJournal
from training.review_engine import ReviewEngine
from training.mistake_classifier import MistakeClassifier
from training.performance_engine import PerformanceEngine
from training.strategy_registry import StrategyRegistry, StrategyStatus, StrategyScope
from training.challenger_generator import ChallengerGenerator
from training.backtest_engine import BacktestEngine
from training.promotion_engine import PromotionEngine
from training.rollback_engine import RollbackEngine
from training.training_daemon import TrainingDaemon
from training.health_monitor import HealthMonitor
from training.market_scheduler import MarketScheduler


def test_demo_account_guard():
    """Test demo account guard."""
    print("Testing demo account guard...")

    # Mock MT5 adapter
    class MockMT5:
        def get_account_info(self):
            return {
                "login": 123456,
                "server": "DemoServer",
                "trade_mode": "demo",
                "broker": "TestBroker",
                "currency": "USD",
                "balance": 100000.0,
                "equity": 100000.0
            }
        def get_all_symbols(self):
            return ["EURUSD", "GBPUSD", "USDJPY"]

    mt5 = MockMT5()
    guard = DemoAccountGuard(mt5)

    # Test verification
    verification = guard.verify_demo_account()
    assert verification.is_demo == True
    assert verification.account_type.value == "demo"
    print("[OK] Demo account verification passed")

    # Test assert_demo_account
    verification = guard.assert_demo_account("test")
    assert verification.is_demo == True
    print("[OK] Assert demo account passed")

    # Test live account blocking
    class LiveMT5:
        def get_account_info(self):
            return {
                "login": 123456,
                "server": "LiveServer",
                "trade_mode": "live",
                "broker": "TestBroker",
                "currency": "USD",
                "balance": 100000.0,
                "equity": 100000.0
            }
        def get_all_symbols(self):
            return ["EURUSD"]

    live_mt5 = LiveMT5()
    live_guard = DemoAccountGuard(live_mt5)

    try:
        live_guard.verify_demo_account()
        assert False, "Should have raised RuntimeError for live account"
    except RuntimeError as e:
        assert "TRAINING_LIVE_ACCOUNT_BLOCKED" in str(e)
        print("[OK] Live account blocked correctly")

    # Test unknown account type
    class UnknownMT5:
        def get_account_info(self):
            return {
                "login": 123456,
                "server": "UnknownServer",
                "trade_mode": "unknown",
                "broker": "TestBroker",
                "currency": "USD",
                "balance": 100000.0,
                "equity": 100000.0
            }
        def get_all_symbols(self):
            return ["EURUSD"]

    unknown_mt5 = UnknownMT5()
    unknown_guard = DemoAccountGuard(unknown_mt5)

    try:
        unknown_guard.verify_demo_account()
        assert False, "Should have raised RuntimeError for unknown account"
    except RuntimeError as e:
        assert "TRAINING_DEMO_ACCOUNT_NOT_VERIFIED" in str(e)
        print("[OK] Unknown account type blocked correctly")

    print("[OK] All demo account guard tests passed")


def test_training_state_manager():
    """Test training state manager."""
    print("\nTesting training state manager...")

    with tempfile.TemporaryDirectory() as tmpdir:
        manager = TrainingStateManager(state_dir=tmpdir)

        # Create a run
        config = {"risk": {"max_risk_per_trade_percent": 0.25}}
        symbols = ["EURUSD", "GBPUSD"]
        run = manager.create_run(config, symbols)

        assert run.run_id.startswith("run_")
        assert run.status == TrainingState.STARTING
        assert run.symbols == ["EURUSD", "GBPUSD"]
        print("[OK] Training run created")

        # Update status
        manager.update_run_status(run.run_id, TrainingState.RUNNING,
                                 bound_account_hash="abc123",
                                 cycle_count=5)
        run = manager.get_run(run.run_id)
        assert run.status == TrainingState.RUNNING
        assert run.cycle_count == 5
        print("[OK] Training run status updated")

        # Create cycle
        cycle = manager.create_cycle(run.run_id, "EURUSD", "london")
        assert cycle.cycle_id.startswith("cycle_")
        assert cycle.status == "running"
        print("[OK] Training cycle created")

        # Update cycle
        manager.update_cycle(cycle.cycle_id, status="completed", action="TRADE", confidence=0.8)
        cycle = manager.get_cycle(cycle.cycle_id)
        assert cycle.status == "completed"
        assert cycle.action == "TRADE"
        assert cycle.confidence == 0.8
        print("[OK] Training cycle updated")

        # Get run metrics
        metrics = manager.get_run_metrics(run.run_id)
        assert "total_trades" in metrics
        print("[OK] Run metrics retrieved")

        print("[OK] All training state manager tests passed")


def test_mistake_classifier():
    """Test mistake classifier."""
    print("\nTesting mistake classifier...")

    config = {}
    classifier = MistakeClassifier(config)

    # Test late entry detection
    trade = {
        "outcome": "loss",
        "entry_slippage_pips": 3.5,
        "max_adverse_excursion": 50,
        "planned_risk": 30,
        "planned_rr": 1.0,
        "spread_at_entry": 1.5,
        "exit_reason": "SL hit",
        "management_actions": [],
        "planned_entry": 1.0880,
        "actual_entry": 1.08835,
        "planned_sl": 1.0850,
        "actual_sl": 1.0850,
        "planned_tp": 1.0940,
        "actual_tp": 1.0940,
        "planned_volume": 0.10,
        "actual_volume": 0.10,
        "exit_reason": "SL",
        "outcome": "loss"
    }

    result = classifier.classify_trade(trade)
    assert len(result["mistakes"]) > 0
    assert any(m["mistake_id"] == "LATE_ENTRY" for m in result["mistakes"])
    print("[OK] Late entry detected")

    # Test valid loss (no mistakes)
    valid_loss = {
        "outcome": "loss",
        "entry_slippage_pips": 0.5,
        "max_adverse_excursion": 25,
        "planned_risk": 30,
        "planned_rr": 2.0,
        "spread_at_entry": 1.0,
        "exit_reason": "SL",
        "management_actions": [],
        "planned_entry": 1.0880,
        "actual_entry": 1.08805,
        "planned_sl": 1.0850,
        "actual_sl": 1.0850,
        "planned_tp": 1.0940,
        "actual_tp": 1.0940,
        "planned_volume": 0.10,
        "actual_volume": 0.10,
        "exit_reason": "SL",
        "outcome": "loss",
        "planned_rr": 2.0,
        "planned_risk": 30,
        "max_adverse_excursion": 25,
        "spread_at_entry": 1.0
    }

    result = classifier.classify_trade(valid_loss)
    assert result["overall_severity"] == "NONE"
    assert result["primary_classification"] == "NO_MISTAKE_VALID_LOSS"
    print("[OK] Valid loss classified correctly")

    # Test win with rule violation
    win_with_violation = {
        "outcome": "win",
        "entry_slippage_pips": 1.0,
        "max_adverse_excursion": 20,
        "planned_risk": 30,
        "planned_rr": 2.0,
        "spread_at_entry": 1.0,
        "exit_reason": "TP",
        "management_actions": [],
        "planned_entry": 1.0880,
        "actual_entry": 1.0883,
        "planned_sl": 1.0850,
        "actual_sl": 1.0850,
        "planned_tp": 1.0940,
        "actual_tp": 1.0940,
        "planned_volume": 0.10,
        "actual_volume": 0.10,
        "exit_reason": "TP",
        "outcome": "win",
        "planned_rr": 2.0,
        "planned_risk": 30,
        "max_adverse_excursion": 20,
        "spread_at_entry": 1.0,
        "rule_violations": ["Entry deviates from plan"]
    }

    result = classifier.classify_trade(win_with_violation)
    assert result["primary_classification"] == "PLAN_DEVIATION"
    print("[OK] Plan deviation detected in winning trade")

    print("[OK] All mistake classifier tests passed")


def test_demo_account_guard_integration():
    """Test demo account guard integration with training."""
    print("\nTesting demo account guard integration...")

    class MockMT5:
        def get_account_info(self):
            return {
                "login": 123456,
                "server": "DemoServer",
                "trade_mode": "demo",
                "broker": "TestBroker",
                "currency": "USD",
                "balance": 100000.0,
                "equity": 100000.0
            }
        def get_all_symbols(self):
            return ["EURUSD", "GBPUSD", "USDJPY"]

    mt5 = MockMT5()
    guard = DemoAccountGuard(mt5)

    # Test context manager
    with TrainingDemoGuard(guard, "analysis_cycle") as verification:
        assert verification.is_demo == True
        print("[OK] Context manager works")

    # Test assert_demo_account function
    verification = assert_demo_account(guard, "before_order")
    assert verification.is_demo == True
    print("[OK] assert_demo_account function works")

    print("[OK] All demo account guard integration tests passed")


def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("RUNNING TRAINING SYSTEM TESTS")
    print("=" * 60)

    test_demo_account_guard()
    test_training_state_manager()
    test_mistake_classifier()
    test_demo_account_guard_integration()

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    import tempfile
    run_all_tests()