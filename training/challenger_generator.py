#!/usr/bin/env python3
"""
Challenger Generator
Creates bounded challenger configurations for strategy improvement.
"""

import hashlib
import json
import datetime
import random
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple


# Parameter bounds for challenger generation
PARAMETER_BOUNDS = {
    # Entry rules
    "confidence_threshold": {"min": 0.4, "max": 0.9, "step": 0.05},
    "entry_confirmation_count": {"min": 1, "max": 3, "step": 1},
    "entry_confirmation_type": {"options": ["candle_close", "breakout", "retest", "engulfing"]},

    # Stop loss
    "atr_stop_multiplier": {"min": 1.0, "max": 3.0, "step": 0.25},
    "stop_distance_atr_ratio": {"min": 1.0, "max": 3.0, "step": 0.25},
    "use_structure_stop": {"options": [True, False]},

    # Take profit
    "target_r_multiple": {"min": 1.0, "max": 4.0, "step": 0.5},
    "target_atr_multiplier": {"min": 1.5, "max": 5.0, "step": 0.5},
    "use_structure_target": {"options": [True, False]},

    # Break-even
    "break_even_trigger_r": {"min": 0.5, "max": 2.0, "step": 0.25},
    "break_even_offset_points": {"min": 0, "max": 20, "step": 5},

    # Partial close
    "tp1_trigger_r": {"min": 0.5, "max": 1.5, "step": 0.25},
    "tp1_close_percent": {"min": 25, "max": 75, "step": 25},
    "tp1_move_sl_to_be": {"options": [True, False]},
    "tp2_trigger_r": {"min": 1.0, "max": 3.0, "step": 0.5},
    "tp2_close_percent": {"min": 25, "max": 75, "step": 25},
    "tp2_trail": {"options": [True, False]},

    # Trailing stop
    "trail_activation_r": {"min": 0.5, "max": 2.5, "step": 0.25},
    "trail_distance_pips": {"min": 5, "max": 50, "step": 5},
    "trail_distance_atr_ratio": {"min": 0.5, "max": 2.0, "step": 0.25},
    "trail_step_pips": {"min": 1, "max": 10, "step": 1},

    # Risk
    "risk_per_trade_percent": {"min": 0.1, "max": 0.5, "step": 0.05},
    "max_positions_per_symbol": {"min": 1, "max": 3, "step": 1},
    "max_simultaneous_positions": {"min": 1, "max": 5, "step": 1},

    # Filters
    "max_spread_pips": {"min": 1.0, "max": 5.0, "step": 0.5},
    "max_spread_atr_ratio": {"min": 0.1, "max": 0.5, "step": 0.05},
    "news_blackout_minutes": {"min": 5, "max": 60, "step": 5},
    "session_restrictions": {"options": [True, False]},
    "avoid_asian_session": {"options": [True, False]},
    "avoid_news_window": {"options": [True, False]},

    # Time-based
    "max_holding_time_minutes": {"min": 60, "max": 480, "step": 60},
    "close_before_news_minutes": {"min": 10, "max": 60, "step": 5},
    "close_before_weekend_hours": {"min": 1, "max": 6, "step": 1},

    # Management
    "trail_type": {"options": ["fixed", "atr", "chandelier"]},
    "chandelier_atr_multiplier": {"min": 2.0, "max": 4.0, "step": 0.5},
    "use_break_even": {"options": [True, False]},
    "use_trailing": {"options": [True, False]},
    "use_partial_close": {"options": [True, False]},
    "trailing_step_pips": {"min": 1, "max": 10, "step": 1},
}


@dataclass
class ChallengerConfig:
    """A challenger strategy configuration."""
    challenger_id: str
    parent_version_id: str
    created_at_utc: str
    parameter_changes: Dict[str, Any]
    description: str
    hypothesis: str
    priority: int = 1


class ChallengerGenerator:
    """
    Generates bounded challenger configurations for strategy improvement.
    """

    def __init__(self, config: Dict, strategy_registry):
        self.config = config
        self.registry = strategy_registry
        self.parameter_bounds = PARAMETER_BOUNDS

    def generate_challengers(self, champion_version_id: str,
                             performance_issues: List[Dict],
                             num_challengers: int = 5) -> List[Dict]:
        """
        Generate challenger configurations based on performance issues.

        Args:
            champion_version_id: ID of the current champion version
            performance_issues: List of diagnosed performance issues
            num_challengers: Number of challengers to generate

        Returns:
            List of challenger configurations
        """
        champion = self.registry.get_version(champion_version_id)
        if not champion:
            raise ValueError(f"Champion version {champion_version_id} not found")

        challengers = []

        for issue in performance_issues:
            issue_challengers = self._generate_for_issue(champion, issue, num_challengers // len(performance_issues) + 1)
            challengers.extend(issue_challengers)

        # Add some random exploration challengers
        exploration_count = max(1, num_challengers - len(challengers))
        exploration_challengers = self._generate_exploration_challengers(champion, exploration_count)
        challengers.extend(exploration_challengers)

        # Limit to requested number
        challengers = challengers[:num_challengers]

        # Assign IDs and metadata
        for i, challenger in enumerate(challengers):
            challenger["challenger_id"] = f"chall_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{i}"
            challenger["parent_version_id"] = champion.version_id
            challenger["created_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

        return challengers

    def _generate_for_issue(self, champion, issue: Dict, count: int) -> List[Dict]:
        """Generate challengers addressing a specific performance issue."""
        issue_type = issue.get("type", "")
        severity = issue.get("severity", "MODERATE")
        challengers = []

        if "low_win_rate" in issue.get("tags", []):
            challengers.extend(self._generate_win_rate_challengers(champion, count))

        if "high_drawdown" in issue.get("tags", []):
            challengers.extend(self._generate_drawdown_challengers(champion, count))

        if "low_expectancy" in issue.get("tags", []):
            challengers.extend(self._generate_expectancy_challengers(champion, count))

        if "high_slippage" in issue.get("tags", []):
            challengers.extend(self._generate_slippage_challengers(champion, count))

        if "poor_management" in issue.get("tags", []):
            challengers.extend(self._generate_management_challengers(champion, count))

        # If no specific tags, generate general challengers
        if not challengers:
            challengers.extend(self._generate_general_challengers(champion, count))

        return challengers[:count]

    def _generate_win_rate_challengers(self, champion, count: int) -> List[Dict]:
        """Generate challengers targeting improved win rate."""
        challengers = []

        # Tighter entry confirmation
        challengers.append({
            "parameter_changes": {
                "entry_confirmation_count": min(champion.parameter_values.get("entry_confirmation_count", 1) + 1, 3),
                "confidence_threshold": min(champion.parameter_values.get("confidence_threshold", 0.6) + 0.1, 0.8)
            },
            "description": "Stricter entry confirmation for higher win rate",
            "hypothesis": "Requiring more confirmation signals will filter out false breakouts"
        })

        # Tighter stop loss for quicker exits
        challengers.append({
            "parameter_changes": {
                "atr_stop_multiplier": max(champion.parameter_values.get("atr_stop_multiplier", 1.5) - 0.25, 1.0),
                "use_structure_stop": True
            },
            "description": "Tighter structural stops for quicker invalidation",
            "hypothesis": "Structure-based stops will reduce false signals"
        })

        # Higher confidence threshold
        challengers.append({
            "parameter_changes": {
                "confidence_threshold": min(champion.parameter_values.get("confidence_threshold", 0.6) + 0.15, 0.85)
            },
            "description": "Higher confidence threshold for entry",
            "hypothesis": "Only taking highest confidence setups improves win rate"
        })

        return challengers[:count]

    def _generate_drawdown_challengers(self, champion, count: int) -> List[Dict]:
        """Generate challengers targeting reduced drawdown."""
        challengers = []

        # Tighter risk per trade
        challengers.append({
            "parameter_changes": {
                "risk_per_trade_percent": max(champion.parameter_values.get("risk_per_trade_percent", 0.25) - 0.05, 0.1)
            },
            "description": "Reduced risk per trade",
            "hypothesis": "Lower risk per trade limits drawdown during losing streaks"
        })

        # Stricter stop loss
        challengers.append({
            "parameter_changes": {
                "atr_stop_multiplier": max(champion.parameter_values.get("atr_stop_multiplier", 1.5) - 0.25, 1.0),
                "use_structure_stop": True
            },
            "description": "Tighter structural stops",
            "hypothesis": "Tighter stops limit individual trade losses"
        })

        # Reduce max positions
        challengers.append({
            "parameter_changes": {
                "max_simultaneous_positions": max(champion.parameter_values.get("max_simultaneous_positions", 3) - 1, 1),
                "max_positions_per_symbol": 1
            },
            "description": "Reduce concurrent exposure",
            "hypothesis": "Fewer concurrent positions limit correlated drawdown"
        })

        # Stricter filters
        challengers.append({
            "parameter_changes": {
                "max_spread_pips": max(champion.parameter_values.get("max_spread_pips", 2.0) - 0.5, 1.0),
                "news_blackout_minutes": champion.parameter_values.get("news_blackout_minutes", 15) + 5,
                "session_restrictions": True
            },
            "description": "Stricter entry filters",
            "hypothesis": "Avoiding adverse conditions reduces drawdown"
        })

        return challengers[:count]

    def _generate_expectancy_challengers(self, champion, count: int) -> List[Dict]:
        """Generate challengers targeting improved expectancy."""
        challengers = []

        # Higher R targets
        challengers.append({
            "parameter_changes": {
                "target_r_multiple": min(champion.parameter_values.get("target_r_multiple", 2.0) + 0.5, 4.0),
                "target_atr_multiplier": min(champion.parameter_values.get("target_atr_multiplier", 2.0) + 0.5, 5.0)
            },
            "description": "Higher reward targets",
            "hypothesis": "Higher R targets improve expectancy if win rate holds"
        })

        # Better trailing stops to capture trends
        challengers.append({
            "parameter_changes": {
                "trail_activation_r": max(champion.parameter_values.get("trail_activation_r", 1.5) - 0.25, 0.5),
                "trail_distance_atr_ratio": max(champion.parameter_values.get("trail_distance_atr_ratio", 1.0) - 0.25, 0.5)
            },
            "description": "Earlier and tighter trailing",
            "hypothesis": "Capturing trend extensions improves average winner"
        })

        # Better partial close rules
        challengers.append({
            "parameter_changes": {
                "tp1_trigger_r": max(champion.parameter_values.get("tp1_trigger_r", 1.0) - 0.25, 0.5),
                "tp1_close_percent": min(champion.parameter_values.get("tp1_close_percent", 50) + 25, 75),
                "tp1_move_sl_to_be": True
            },
            "description": "Earlier partial profits with breakeven move",
            "hypothesis": "Earlier profit taking with breakeven protection improves risk-adjusted returns"
        })

        return challengers[:count]

    def _generate_slippage_challengers(self, champion, count: int) -> List[Dict]:
        """Generate challengers targeting reduced slippage."""
        challengers = []

        # Use limit orders
        challengers.append({
            "parameter_changes": {
                "use_limit_orders": True,
                "limit_order_offset_pips": 1
            },
            "description": "Use limit orders for entry",
            "hypothesis": "Limit orders reduce entry slippage at cost of some missed fills"
        })

        # Stricter spread filter
        challengers.append({
            "parameter_changes": {
                "max_spread_pips": max(champion.parameter_values.get("max_spread_pips", 2.0) - 0.5, 1.0),
                "max_spread_atr_ratio": 0.1
            },
            "description": "Stricter spread filter",
            "hypothesis": "Avoiding high spread periods reduces slippage"
        })

        return challengers[:count]

    def _generate_management_challengers(self, champion, count: int) -> List[Dict]:
        """Generate challengers targeting improved position management."""
        challengers = []

        # Earlier break-even
        challengers.append({
            "parameter_changes": {
                "break_even_trigger_r": max(champion.parameter_values.get("break_even_trigger_r", 1.0) - 0.25, 0.5),
                "break_even_offset_points": 5
            },
            "description": "Earlier break-even move",
            "hypothesis": "Moving to break-even earlier locks in risk-free trades"
        })

        # More aggressive trailing
        challengers.append({
            "parameter_changes": {
                "trail_activation_r": max(champion.parameter_values.get("trail_activation_r", 1.5) - 0.5, 0.5),
                "trail_distance_atr_ratio": max(champion.parameter_values.get("trail_distance_atr_ratio", 1.0) - 0.25, 0.5)
            },
            "description": "Earlier and tighter trailing",
            "hypothesis": "Captures more trend while protecting profits"
        })

        # More aggressive partial closes
        challengers.append({
            "parameter_changes": {
                "tp1_trigger_r": max(champion.parameter_values.get("tp1_trigger_r", 1.0) - 0.25, 0.5),
                "tp1_close_percent": min(champion.parameter_values.get("tp1_close_percent", 50) + 25, 75),
                "tp1_move_sl_to_be": True
            },
            "description": "Earlier and larger partial profits",
            "hypothesis": "Locking in profits earlier with breakeven protection"
        })

        return challengers[:count]

    def _generate_management_challengers(self, champion, count: int) -> List[Dict]:
        """Alias for management challengers."""
        return self._generate_management_challengers(champion, count)

    def _generate_exploration_challengers(self, champion, count: int) -> List[Dict]:
        """Generate random exploration challengers."""
        challengers = []

        for _ in range(count):
            changes = {}
            params_to_mutate = random.sample(list(self.parameter_bounds.keys()), random.randint(1, 3))

            for param in params_to_mutate:
                bounds = self.parameter_bounds[param]
                current = champion.parameter_values.get(param, bounds.get("default", bounds["min"]))

                if "options" in bounds:
                    # Categorical parameter
                    options = [o for o in bounds["options"] if o != current]
                    if options:
                        changes[param] = random.choice(options)
                elif "step" in bounds:
                    # Numeric parameter
                    step = bounds["step"]
                    direction = random.choice([-1, 1])
                    new_val = current + direction * step
                    new_val = max(bounds["min"], min(bounds["max"], new_val))
                    changes[param] = round(new_val, 2) if isinstance(step, float) else int(new_val)

            if changes:
                challengers.append({
                    "parameter_changes": changes,
                    "description": f"Exploration: {', '.join(changes.keys())}",
                    "hypothesis": f"Random exploration of {', '.join(changes.keys())}"
                })

        return challengers[:count]

    def _generate_general_challengers(self, champion, count: int) -> List[Dict]:
        """Generate general improvement challengers."""
        return self._generate_exploration_challengers(champion, count)

    def create_challenger_version(self, challenger_config: Dict) -> str:
        """Create a challenger version in the registry."""
        challenger = self.registry.create_version(
            parent_version_id=challenger_config["parent_version_id"],
            scope=StrategyScope.GLOBAL,
            parameter_values=challenger_config.get("parameter_changes", {}),
            training_evidence={},
            backtest_results={},
            walk_forward_results={},
            demo_forward_results={}
        )

        # Update status to CHALLENGER
        self.registry.update_status(challenger.version_id, StrategyStatus.CHALLENGER,
                                    training_evidence=challenger_config)

        return challenger.version_id


def create_challenger_generator(config: Dict, strategy_registry) -> ChallengerGenerator:
    """Factory function to create ChallengerGenerator."""
    return ChallengerGenerator(config, strategy_registry)