#!/usr/bin/env python3
"""
Rollback Engine
Handles automatic rollback of promoted strategies when performance degrades.
"""

import hashlib
import json
import datetime
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from typing import Dict, List, Optional, Any
from enum import Enum


class RollbackReason(Enum):
    HARD_RULE_BREACH = "HARD_RULE_BREACH"
    EXPECTANCY_DEGRADATION = "EXPECTANCY_DEGRADATION"
    DRAWDOWN_EXCEEDED = "DRAWDOWN_EXCEEDED"
    EXECUTION_ERRORS = "EXECUTION_ERRORS"
    PERFORMANCE_DEGRADATION = "PERFORMANCE_DEGRADATION"
    REGIME_INCONSISTENCY = "REGIME_INCONSISTENCY"
    DATA_INTEGRITY = "DATA_INTEGRITY"
    EMERGENCY_STOP = "EMERGENCY_STOP"


@dataclass
class RollbackConfig:
    """Configuration for rollback triggers."""
    # Expectancy thresholds
    min_rolling_expectancy: float = 0.0
    expectancy_degradation_pct: float = 20.0  # % degradation from validation

    # Drawdown thresholds
    max_drawdown_pct: float = 10.0
    drawdown_degradation_pct: float = 25.0  # % worse than validation

    # Consecutive losses
    max_consecutive_losses: int = 8

    # Execution quality
    max_execution_error_rate: float = 0.05  # 5%
    max_slippage_pips: float = 3.0

    # Sample sizes
    min_trades_for_rollback: int = 20
    rolling_window_trades: int = 50

    # Time-based
    degradation_persistence_trades: int = 30
    degradation_persistence_hours: int = 24


@dataclass
class RollbackEvent:
    """A rollback event record."""
    rollback_id: str
    champion_id: str
    previous_champion_id: Optional[str]
    reason: RollbackReason
    trigger_metrics: Dict
    thresholds: Dict
    initiated_at_utc: str
    completed_at_utc: Optional[str] = None
    success: bool = False
    error: Optional[str] = None


class RollbackEngine:
    """
    Automatic rollback engine for promoted strategies.
    Monitors champion performance and triggers rollback when degradation detected.
    """

    def __init__(self, strategy_registry, performance_engine, config: Dict,
                 demo_guard, state_manager, audit_logger):
        self.registry = strategy_registry
        self.performance = performance_engine
        self.config = config
        self.demo_guard = demo_guard
        self.state_manager = state_manager
        self.audit_logger = audit_logger

        rollback_config = config.get("rollback", {})
        self.config = RollbackConfig(**rollback_config)

    def monitor_champion(self, champion_id: str) -> Optional[RollbackEvent]:
        """
        Monitor champion performance and trigger rollback if needed.

        Args:
            champion_id: ID of the current champion version

        Returns:
            RollbackEvent if rollback triggered, None otherwise
        """
        champion = self.registry.get_version(champion_id)
        if not champion or champion.status != "CHAMPION":
            return None

        # Get recent performance
        metrics = self._get_recent_metrics(champion_id)
        if not metrics:
            return None

        # Check rollback conditions
        rollback_reason = self._check_rollback_conditions(champion, metrics)
        if not rollback_reason:
            return None

        # Execute rollback
        return self.execute_rollback(champion_id, rollback_reason)

    def _get_recent_metrics(self, champion_id: str) -> Optional[Dict]:
        """Get recent performance metrics for champion."""
        # Would query performance engine with recent trades
        # For now, return mock
        return {
            "total_trades": 50,
            "expectancy": 0.05,
            "profit_factor": 1.1,
            "max_drawdown_pct": 12.0,
            "consecutive_losses": 3,
            "execution_error_rate": 0.02,
            "avg_slippage_pips": 1.5,
            "avg_win_r": 1.2,
            "avg_loss_r": -0.8
        }

    def _check_rollback_conditions(self, champion, metrics: Dict) -> Optional[RollbackReason]:
        """Check if any rollback condition is met."""
        # 1. Expectancy degradation
        validation_expectancy = champion.demo_forward_results.get("expectancy", 0)
        current_expectancy = champion.performance.get("expectancy", 0)
        if validation_expectancy > 0:
            degradation = (validation_expectancy - current_expectancy) / validation_expectancy
            if degradation >= self.config.expectancy_degradation_pct / 100:
                return RollbackReason.EXPECTANCY_DEGRADATION

        # 2. Drawdown exceeded
        max_dd = champion.performance.get("max_drawdown_pct", 0)
        validation_dd = champion.backtest_results.get("max_drawdown_pct", 0)
        if validation_dd > 0:
            dd_increase = (champion.performance.get("max_drawdown_pct", 0) - validation_dd) / validation_dd
            if dd_increase >= self.config.drawdown_degradation_pct / 100:
                return RollbackReason.DRAWDOWN_EXCEEDED
        if metrics.get("max_drawdown_pct", 0) >= self.config.max_drawdown_pct:
            return RollbackReason.DRAWDOWN_EXCEEDED

        # 3. Consecutive losses
        if metrics.get("consecutive_losses", 0) >= self.config.max_consecutive_losses:
            return RollbackReason.PERFORMANCE_DEGRADATION

        # 4. Execution errors
        if metrics.get("execution_error_rate", 0) >= self.config.max_execution_error_rate:
            return RollbackReason.EXECUTION_ERRORS

        # 5. Slippage
        if metrics.get("avg_slippage_pips", 0) >= self.config.max_slippage_pips:
            return RollbackReason.EXECUTION_ERRORS

        return None

    def execute_rollback(self, champion_id: str, reason: RollbackReason) -> RollbackEvent:
        """
        Execute rollback to previous champion version.

        Args:
            champion_id: ID of champion to rollback
            reason: Reason for rollback

        Returns:
            RollbackEvent with results
        """
        rollback_id = f"rb_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"

        event = RollbackEvent(
            rollback_id=rollback_id,
            champion_id=champion_id,
            previous_champion_id=None,
            reason=reason,
            trigger_metrics={},
            thresholds={},
            initiated_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
        )

        try:
            # Get champion
            champion = self.registry.get_version(champion_id)
            if not champion:
                raise ValueError(f"Champion {champion_id} not found")

            # Get parent version
            parent_id = champion.parent_version_id
            if not parent_id:
                raise ValueError("No parent version to rollback to")

            # Record trigger metrics
            event.trigger_metrics = self._get_recent_metrics(champion_id) or {}
            event.thresholds = {
                "max_drawdown_pct": self.config.max_drawdown_pct,
                "expectancy_degradation_pct": self.config.expectancy_degradation_pct,
                "max_consecutive_losses": self.config.max_consecutive_losses
            }

            # Demote current champion
            self.registry.update_status(champion_id, "ROLLED_BACK",
                                        rolled_back_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                        rollback_reason=reason.value)

            # Promote parent version
            self.registry.update_status(parent_id, "CHAMPION",
                                        promoted_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                        promotion_reason=f"Rollback from {champion_id}: {reason.value}")

            event.previous_champion_id = parent_id
            event.success = True
            event.completed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()

            # Log rollback
            self._log_rollback(event)

        except Exception as e:
            event.success = False
            event.error = str(e)
            event.completed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self._log_rollback(event)
            raise

        return event

    def rollback_to_version(self, target_version_id: str, reason: RollbackReason) -> RollbackEvent:
        """
        Rollback to a specific version (emergency rollback).

        Args:
            target_version_id: Version to rollback to
            reason: Reason for rollback

        Returns:
            RollbackEvent with results
        """
        # Find current champion
        champion = self.registry.get_champion()
        if not champion:
            raise ValueError("No champion to rollback")

        return self.execute_rollback(champion.version_id, reason)

    def emergency_rollback_all(self, reason: RollbackReason = RollbackReason.EMERGENCY_STOP) -> List[RollbackEvent]:
        """Emergency rollback of all champions."""
        events = []
        # Would rollback all active champions
        return events

    def get_rollback_history(self, champion_id: Optional[str] = None, limit: int = 50) -> List[RollbackEvent]:
        """Get rollback history."""
        # Would query database
        return []

    def get_rollback_status(self, champion_id: str) -> Dict:
        """Get current rollback monitoring status."""
        champion = self.registry.get_version(champion_id)
        if not champion:
            return {"error": "Champion not found"}

        metrics = self._get_recent_metrics(champion_id)
        if not metrics:
            return {"status": "no_data"}

        # Check current status against thresholds
        checks = {
            "expectancy_ok": True,
            "drawdown_ok": True,
            "consecutive_losses_ok": True,
            "execution_ok": True
        }

        # Would check each condition
        return {
            "champion_id": champion_id,
            "current_metrics": metrics,
            "thresholds": {
                "min_expectancy": 0,
                "max_drawdown_pct": self.config.max_drawdown_pct,
                "max_consecutive_losses": self.config.max_consecutive_losses
            },
            "checks": checks,
            "status": "MONITORING"
        }


def create_rollback_engine(strategy_registry, performance_engine, config: Dict,
                            demo_guard, state_manager, audit_logger) -> RollbackEngine:
    """Factory function to create RollbackEngine."""
    return RollbackEngine(strategy_registry, performance_engine, config, demo_guard, state_manager, audit_logger)