#!/usr/bin/env python3
"""
Training Subsystem for pro-mt5-daytrader
Autonomous training system for MT5 demo trading.
"""

from .demo_account_guard import DemoAccountGuard, TrainingDemoGuard, assert_demo_account, create_demo_account_guard
from .training_state import TrainingStateManager, TrainingState, TrainingRun, TrainingCycle, create_state_manager
from .analysis_pipeline import AnalysisPipeline, create_analysis_pipeline
from .demo_execution_engine import DemoExecutionEngine, create_demo_execution_engine
from .position_supervisor import PositionSupervisor, create_position_supervisor
from .trade_journal import TradeJournal, create_trade_journal
from .review_engine import ReviewEngine, create_review_engine
from .mistake_classifier import MistakeClassifier, create_mistake_classifier
from .performance_engine import PerformanceEngine, create_performance_engine
from .strategy_registry import StrategyRegistry, StrategyStatus, StrategyScope, create_strategy_registry
from .challenger_generator import ChallengerGenerator, create_challenger_generator
from .backtest_engine import BacktestEngine, WalkForwardValidator, create_backtest_engine, create_walk_forward_validator
from .promotion_engine import PromotionEngine, PromotionDecision, PromotionCriteria, create_promotion_engine
from .rollback_engine import RollbackEngine, RollbackReason, RollbackConfig, create_rollback_engine
from .training_daemon import TrainingDaemon, DaemonConfig, create_training_daemon
from .health_monitor import HealthMonitor, HealthStatus, HealthCheck, SystemHealth, create_health_monitor
from .market_scheduler import MarketScheduler, SessionConfig, create_market_scheduler

__all__ = [
    # Demo account guard
    "DemoAccountGuard",
    "TrainingDemoGuard",
    "assert_demo_account",
    "create_demo_account_guard",

    # Training state
    "TrainingStateManager",
    "TrainingState",
    "TrainingRun",
    "TrainingCycle",
    "create_state_manager",

    # Analysis pipeline
    "AnalysisPipeline",
    "create_analysis_pipeline",

    # Demo execution
    "DemoExecutionEngine",
    "create_demo_execution_engine",

    # Position management
    "PositionSupervisor",
    "create_position_supervisor",

    # Trade journal
    "TradeJournal",
    "create_trade_journal",

    # Review engine
    "ReviewEngine",
    "create_review_engine",

    # Mistake classifier
    "MistakeClassifier",
    "create_mistake_classifier",

    # Performance engine
    "PerformanceEngine",
    "create_performance_engine",

    # Strategy registry
    "StrategyRegistry",
    "StrategyStatus",
    "StrategyScope",
    "create_strategy_registry",

    # Challenger generator
    "ChallengerGenerator",
    "create_challenger_generator",

    # Backtest engine
    "BacktestEngine",
    "WalkForwardValidator",
    "create_backtest_engine",
    "create_walk_forward_validator",

    # Promotion engine
    "PromotionEngine",
    "PromotionDecision",
    "PromotionCriteria",
    "create_promotion_engine",

    # Rollback engine
    "RollbackEngine",
    "RollbackReason",
    "RollbackConfig",
    "create_rollback_engine",

    # Training daemon
    "TrainingDaemon",
    "DaemonConfig",
    "create_training_daemon",

    # Health monitor
    "HealthMonitor",
    "HealthStatus",
    "HealthCheck",
    "SystemHealth",
    "create_health_monitor",

    # Market scheduler
    "MarketScheduler",
    "SessionConfig",
    "create_market_scheduler",
]

# Version
__version__ = "1.0.0"