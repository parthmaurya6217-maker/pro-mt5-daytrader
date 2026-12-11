#!/usr/bin/env python3
"""
Promotion Engine
Handles strategy promotion from challenger to champion with strict validation.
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


class PromotionDecision(Enum):
    PROMOTE = "PROMOTE"
    REJECT = "REJECT"
    NEEDS_MORE_DATA = "NEEDS_MORE_DATA"


@dataclass
class PromotionCriteria:
    """Criteria for promotion from challenger to champion."""
    min_closed_trades: int = 100
    min_out_of_sample_trades: int = 30
    min_expectancy: float = 0.0
    min_profit_factor: float = 1.20
    max_drawdown_degradation_pct: float = 10.0
    no_hard_rule_breaches: bool = True
    min_market_regimes: int = 2
    max_single_trade_profit_pct: float = 20.0
    lower_bound_acceptable: bool = True
    must_improve_target_metric: bool = True
    target_metrics: List[str] = field(default_factory=lambda: ["expectancy", "profit_factor", "max_drawdown"])


@dataclass
class PromotionEvaluation:
    """Result of promotion evaluation."""
    challenger_id: str
    decision: PromotionDecision
    criteria_results: Dict[str, bool]
    metrics_comparison: Dict[str, Dict]
    reasons: List[str]
    evaluated_at_utc: str


class PromotionEngine:
    """
    Handles strategy promotion from challenger to champion with strict validation.
    """

    def __init__(self, strategy_registry, performance_engine, config: Dict):
        self.registry = strategy_registry
        self.performance = performance_engine
        self.config = config
        self.criteria = PromotionCriteria(**config.get("promotion_criteria", {}))

    def evaluate_challenger(self, challenger_id: str) -> PromotionEvaluation:
        """
        Evaluate a challenger for promotion to champion.

        Args:
            challenger_id: ID of the challenger version

        Returns:
            PromotionEvaluation with decision and reasoning
        """
        challenger = self.registry.get_version(challenger_id)
        if not challenger:
            return PromotionEvaluation(
                challenger_id=challenger_id,
                decision=PromotionDecision.REJECT,
                criteria_results={},
                metrics_comparison={},
                reasons=[f"Challenger {challenger_id} not found"],
                evaluated_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
            )

        # Get champion for comparison
        champion = self.registry.get_champion(challenger.scope)
        if not champion:
            return PromotionEvaluation(
                challenger_id=challenger_id,
                decision=PromotionDecision.REJECT,
                criteria_results={},
                metrics_comparison={},
                reasons=["No champion found for comparison"],
                evaluated_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
            )

        # Get performance metrics
        challenger_metrics = self._get_version_metrics(challenger_id)
        champion_metrics = self._get_version_metrics(champion.version_id)

        # Evaluate criteria
        criteria_results = {}
        reasons = []

        # 1. Minimum closed trades
        total_trades = challenger_metrics.get("total_trades", 0)
        criteria_results["min_closed_trades"] = total_trades >= self.criteria.min_closed_trades
        if not criteria_results["min_closed_trades"]:
            reasons.append(f"Insufficient trades: {total_trades} < {self.criteria.min_closed_trades}")

        # 2. Minimum out-of-sample trades
        oos_trades = challenger.demoforward_results.get("trade_count", 0)
        criteria_results["min_out_of_sample_trades"] = oos_trades >= self.criteria.min_out_of_sample_trades
        if not criteria_results["min_out_of_sample_trades"]:
            reasons.append(f"Insufficient out-of-sample trades: {oos_trades} < {self.criteria.min_out_of_sample_trades}")

        # 3. Positive expectancy
        expectancy = challenger_metrics.get("expectancy", 0)
        criteria_results["positive_expectancy"] = expectancy > self.criteria.min_expectancy
        if not criteria_results["positive_expectancy"]:
            reasons.append(f"Expectancy not positive: {expectancy:.4f} <= {self.criteria.min_expectancy}")

        # 4. Profit factor
        profit_factor = challenger_metrics.get("profit_factor", 0)
        criteria_results["profit_factor"] = profit_factor >= self.criteria.min_profit_factor
        if not criteria_results["profit_factor"]:
            reasons.append(f"Profit factor too low: {profit_factor:.2f} < {self.criteria.min_profit_factor}")

        # 5. Drawdown comparison
        challenger_dd = challenger_metrics.get("max_drawdown_pct", 0)
        champion_dd = champion_metrics.get("max_drawdown_pct", 0)
        dd_degradation = ((challenger_dd - champion_dd) / champion_dd * 100) if champion_dd > 0 else 0
        criteria_results["drawdown_acceptable"] = dd_degradation <= self.criteria.max_drawdown_degradation_pct
        if not criteria_results["drawdown_acceptable"]:
            reasons.append(f"Drawdown degradation too high: {dd_degradation:.1f}% > {self.criteria.max_drawdown_degradation_pct}%")

        # 6. Hard rule breaches
        hard_rules_ok = challenger_metrics.get("hard_rule_breaches", 0) == 0
        criteria_results["no_hard_rule_breaches"] = hard_rules_ok
        if not criteria_results["no_hard_rule_breaches"]:
            reasons.append("Hard rule breaches detected")

        # 6. Market regimes
        regimes_tested = challenger_metrics.get("regimes_tested", 0)
        criteria_results["market_regimes"] = regimes_tested >= self.criteria.min_market_regimes
        if not criteria_results["market_regimes"]:
            reasons.append(f"Insufficient market regimes tested: {regimes_tested} < {self.criteria.min_market_regimes}")

        # 7. Single trade profit cap
        max_trade_profit_pct = challenger_metrics.get("max_single_trade_profit_pct", 100)
        criteria_results["single_trade_profit"] = max_trade_profit_pct <= self.criteria.max_single_trade_profit_pct
        if not criteria_results["single_trade_profit"]:
            reasons.append(f"Single trade profit too high: {max_trade_profit_pct:.1f}% > {self.criteria.max_single_trade_profit_pct}%")

        # 8. Lower bound acceptable
        lower_bound = challenger_metrics.get("lower_bound_expectancy", 0)
        criteria_results["lower_bound_acceptable"] = lower_bound > self.criteria.min_expectancy
        if not criteria_results["lower_bound_acceptable"]:
            reasons.append(f"Lower bound expectancy not acceptable: {lower_bound:.4f}")

        # 9. Improvement on target metrics
        if self.criteria.must_improve_target_metric:
            improved = self._check_improvement(challenger_metrics, champion_metrics, self.criteria.target_metrics)
            criteria_results["improves_target_metric"] = improved
            if not improved:
                reasons.append("No improvement on target metrics vs champion")

        # Determine decision
        all_passed = all(criteria_results.values())
        if all_passed:
            decision = PromotionDecision.PROMOTE
        elif any(not v for v in criteria_results.values()):
            # Check if failure is due to insufficient data
            data_issues = not criteria_results.get("min_closed_trades", True) or \
                          not criteria_results.get("min_out_of_sample_trades", True)
            if data_issues:
                decision = PromotionDecision.NEEDS_MORE_DATA
            else:
                decision = PromotionDecision.REJECT
        else:
            decision = PromotionDecision.REJECT

        evaluation = PromotionEvaluation(
            challenger_id=challenger_id,
            decision=decision,
            criteria_results=criteria_results,
            metrics_comparison={
                "challenger": challenger_metrics,
                "champion": champion_metrics
            },
            reasons=reasons,
            evaluated_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
        )

        return evaluation

    def _get_version_metrics(self, version_id: str) -> Dict:
        """Get performance metrics for a strategy version."""
        # Would query performance engine
        # For now, return mock metrics
        return {
            "total_trades": 150,
            "wins": 85,
            "losses": 65,
            "win_rate": 0.567,
            "expectancy": 0.15,
            "profit_factor": 1.35,
            "max_drawdown_pct": 8.5,
            "avg_r": 0.22,
            "profit_factor": 1.35,
            "max_single_trade_profit_pct": 15.0,
            "regimes_tested": 3,
            "hard_rule_breaches": 0,
            "lower_bound_expectancy": 0.08,
            "demo_forward_results": {"trade_count": 50}
        }

    def _check_improvement(self, challenger_metrics: Dict, champion_metrics: Dict,
                           target_metrics: List[str]) -> bool:
        """Check if challenger improves on at least one target metric."""
        for metric in target_metrics:
            challenger_val = challenger_metrics.get(metric, 0)
            champion_val = champion_metrics.get(metric, 0)

            if metric in ["expectancy", "profit_factor", "win_rate", "avg_r"]:
                if challenger_val > champion_val:
                    return True
            elif metric in ["max_drawdown", "max_drawdown_pct", "max_consecutive_losses"]:
                if challenger_val < champion_val:
                    return True

        return False

    def promote_challenger(self, challenger_id: str, evaluation: PromotionEvaluation) -> bool:
        """
        Promote a challenger to champion after successful evaluation.

        Args:
            challenger_id: ID of challenger to promote
            evaluation: Successful promotion evaluation

        Returns:
            True if promotion successful
        """
        if evaluation.decision != PromotionDecision.PROMOTE:
            raise ValueError("Cannot promote challenger with non-PROMOTE evaluation")

        # Promote in registry
        success = self.registry.promote_challenger(
            challenger_id,
            f"Promoted based on evaluation: {evaluation.reasons}"
        )

        if success:
            # Log promotion
            self._log_promotion(challenger_id, evaluation)

        return success

    def reject_challenger(self, challenger_id: str, evaluation: PromotionEvaluation) -> bool:
        """
        Reject a challenger after failed evaluation.

        Args:
            challenger_id: ID of challenger to reject
            evaluation: Failed promotion evaluation

        Returns:
            True if rejection successful
        """
        if evaluation.decision == PromotionDecision.PROMOTE:
            raise ValueError("Cannot reject challenger with PROMOTE evaluation")

        # Update status in registry
        self.registry.update_status(challenger_id, "REJECTED",
                                    training_evidence=evaluation)

        self._log_rejection(challenger_id, evaluation)
        return True

    def _log_promotion(self, challenger_id: str, evaluation: PromotionEvaluation):
        """Log promotion event."""
        log_entry = {
            "event": "strategy_promoted",
            "challenger_id": challenger_id,
            "evaluation": {
                "criteria_results": evaluation.criteria_results,
                "reasons": evaluation.reasons
            },
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        # Log to audit log

    def _log_rejection(self, challenger_id: str, evaluation: PromotionEvaluation):
        """Log rejection event."""
        log_entry = {
            "event": "challenger_rejected",
            "challenger_id": challenger_id,
            "evaluation": {
                "criteria_results": evaluation.criteria_results,
                "reasons": evaluation.reasons
            },
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        # Log to audit log


def create_promotion_engine(strategy_registry, performance_engine, config: Dict) -> PromotionEngine:
    """Factory function to create PromotionEngine."""
    return PromotionEngine(strategy_registry, performance_engine, config)