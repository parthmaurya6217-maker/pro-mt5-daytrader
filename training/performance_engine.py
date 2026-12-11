#!/usr/bin/env python3
"""
Performance Engine
Calculates and tracks strategy performance metrics.
"""

import json
import datetime
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from typing import Dict, List, Optional, Any
from enum import Enum


@dataclass
class PerformanceMetrics:
    """Complete performance metrics for a strategy or symbol."""
    # Basic counts
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    breakeven: int = 0

    # P&L
    total_pnl: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    net_pnl: float = 0.0

    # R-metrics
    avg_r: float = 0.0
    median_r: float = 0.0
    total_r: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0

    # Risk metrics
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    max_drawdown_duration_days: int = 0
    max_consecutive_losses: int = 0
    max_consecutive_wins: int = 0
    current_consecutive_losses: int = 0
    current_consecutive_wins: int = 0

    # Distribution
    avg_win_r: float = 0.0
    avg_loss_r: float = 0.0
    largest_win_r: float = 0.0
    largest_loss_r: float = 0.0
    avg_win_pnl: float = 0.0
    avg_loss_pnl: float = 0.0

    # Risk-adjusted
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0

    # Costs
    total_commission: float = 0.0
    total_swap: float = 0.0
    avg_entry_slippage: float = 0.0
    avg_exit_slippage: float = 0.0

    # Time
    avg_holding_minutes: float = 0.0
    exposure_time_percent: float = 0.0

    # By breakdown
    by_symbol: Dict = field(default_factory=dict)
    by_session: Dict = field(default_factory=dict)
    by_setup: Dict = field(default_factory=dict)
    by_regime: Dict = field(default_factory=dict)
    by_strategy_version: Dict = field(default_factory=dict)


class PerformanceEngine:
    """
    Calculates and tracks comprehensive performance metrics.
    """

    def __init__(self, trade_journal, config: Dict):
        self.journal = trade_journal
        self.config = config

    def calculate_metrics(self, run_id: str = None, symbol: str = None,
                          start_date: str = None, end_date: str = None) -> Dict:
        """
        Calculate comprehensive performance metrics.

        Args:
            run_id: Filter by training run
            symbol: Filter by symbol
            start_date: Start date filter
            end_date: End date filter

        Returns:
            Complete performance metrics
        """
        trades = self.journal.get_trades_for_run(run_id) if run_id else \
                 self.journal.get_trades_by_symbol(symbol) if symbol else \
                 self.journal.get_performance_stats(run_id, symbol, start_date, end_date)

        if not trades:
            return self._empty_metrics()

        metrics = PerformanceMetrics()

        for trade in trades:
            self._process_trade(trade, metrics)

        # Calculate derived metrics
        self._calculate_derived_metrics(metrics)

        return asdict(metrics)

    def _process_trade(self, trade: Dict, metrics: 'PerformanceMetrics'):
        """Process a single trade into metrics."""
        metrics.total_trades += 1

        outcome = trade.get("outcome", "unknown")
        pnl = trade.get("realized_pnl", 0)
        r_multiple = trade.get("realized_r", 0)

        metrics.total_pnl += pnl
        metrics.net_pnl += pnl

        if outcome == "win":
            metrics.wins += 1
            metrics.gross_profit += pnl
        elif outcome == "loss":
            metrics.losses += 1
            metrics.gross_loss += abs(pnl)
        else:
            metrics.breakeven += 1

        metrics.total_r += r_multiple

        # Track R distribution
        if outcome == "win":
            metrics.avg_win_r = self._update_avg(metrics.avg_win_r, metrics.wins, trade.get("realized_r", 0))
            metrics.largest_win_r = max(metrics.largest_win_r, trade.get("realized_r", 0))
            metrics.avg_win_pnl = self._update_avg(metrics.avg_win_pnl, metrics.wins, trade.get("realized_pnl", 0))
        elif outcome == "loss":
            metrics.avg_loss_r = self._update_avg(metrics.avg_loss_r, metrics.losses, trade.get("realized_r", 0))
            metrics.largest_loss_r = min(metrics.largest_loss_r, trade.get("realized_r", 0))
            metrics.avg_loss_pnl = self._update_avg(metrics.avg_loss_pnl, metrics.losses, trade.get("realized_pnl", 0))

        # Update consecutive streaks
        # Would need trade sequence - simplified here

        # Costs
        metrics.total_commission += trade.get("commission", 0)
        metrics.total_swap += trade.get("swap", 0)
        metrics.avg_entry_slippage = self._update_avg(
            metrics.avg_entry_slippage, trade.get("entry_slippage_pips", 0))
        metrics.avg_exit_slippage = self._update_avg(
            metrics.avg_exit_slippage, trade.get("exit_slippage_pips", 0))

        # Holding time
        metrics.avg_holding_minutes = self._update_avg(
            metrics.avg_holding_minutes, trade.get("holding_time_minutes", 0))

    def _update_avg(self, current_avg: float, count: int, new_value: float) -> float:
        """Update running average."""
        if count <= 1:
            return new_value
        return (current_avg * (count - 1) + new_value) / count

    def _calculate_derived_metrics(self, metrics: 'PerformanceMetrics'):
        """Calculate derived metrics from raw data."""
        if metrics.total_trades == 0:
            return

        # Win rate
        metrics.win_rate = metrics.wins / metrics.total_trades

        # Profit factor
        if metrics.gross_loss > 0:
            metrics.profit_factor = metrics.gross_profit / metrics.gross_loss
        else:
            metrics.profit_factor = float('inf') if metrics.gross_profit > 0 else 0

        # Expectancy
        if metrics.total_trades > 0:
            metrics.expectancy = metrics.total_pnl / metrics.total_trades

        # Average R
        metrics.avg_r = metrics.total_r / metrics.total_trades

        # Median R would need sorted list - simplified

        # Drawdown would need equity curve - simplified

        # Sharpe ratio - simplified
        if metrics.total_trades > 1:
            # Would need daily returns - simplified
            metrics.sharpe_ratio = 0.0

    def get_metrics_by_symbol(self, run_id: str = None) -> Dict:
        """Get metrics broken down by symbol."""
        return self.journal.get_results_by_symbol(run_id)

    def get_metrics_by_session(self, run_id: str = None) -> Dict:
        """Get metrics broken down by session."""
        return self.journal.get_results_by_session(run_id)

    def get_metrics_by_setup(self, run_id: str = None) -> Dict:
        """Get metrics broken down by setup type."""
        # Would query trades by setup type
        return {}

    def get_metrics_by_regime(self, run_id: str = None) -> Dict:
        """Get metrics by market regime."""
        return {}

    def get_metrics_by_strategy_version(self, run_id: str = None) -> Dict:
        """Get metrics by strategy version."""
        return {}

    def _empty_metrics(self) -> Dict:
        """Return empty metrics structure."""
        return asdict(PerformanceMetrics())


def create_performance_engine(trade_journal, config: Dict) -> "PerformanceEngine":
    """Factory function to create PerformanceEngine."""
    return PerformanceEngine(trade_journal, {})