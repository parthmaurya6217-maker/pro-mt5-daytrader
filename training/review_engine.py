#!/usr/bin/env python3
"""
Review Engine
Automated trade review and mistake classification.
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


class MistakeType(Enum):
    """Categories of trading mistakes."""
    NO_MISTAKE_VALID_LOSS = "NO_MISTAKE_VALID_LOSS"
    BAD_MARKET_REGIME_CLASSIFICATION = "BAD_MARKET_REGIME_CLASSIFICATION"
    LATE_ENTRY = "LATE_ENTRY"
    EARLY_ENTRY = "EARLY_ENTRY"
    POOR_STOP_PLACEMENT = "POOR_STOP_PLACEMENT"
    POOR_TARGET_PLACEMENT = "POOR_TARGET_PLACEMENT"
    LOW_REWARD_RISK = "LOW_REWARD_RISK"
    NEWS_FILTER_FAILURE = "NEWS_FILTER_FAILURE"
    SPREAD_FILTER_FAILURE = "SPREAD_FILTER_FAILURE"
    SESSION_FILTER_FAILURE = "SESSION_FILTER_FAILURE"
    CORRELATION_EXPOSURE_FAILURE = "CORRELATION_EXPOSURE_FAILURE"
    POSITION_SIZE_ERROR = "POSITION_SIZE_ERROR"
    ORDER_EXECUTION_ERROR = "ORDER_EXECUTION_ERROR"
    PREMATURE_BREAK_EVEN = "PREMATURE_BREAK_EVEN"
    PREMATURE_PARTIAL_CLOSE = "PREMATURE_PARTIAL_CLOSE"
    TRAILING_STOP_TOO_TIGHT = "TRAILING_STOP_TOO_TIGHT"
    EXIT_TOO_LATE = "EXIT_TOO_LATE"
    EXIT_TOO_EARLY = "EXIT_TOO_EARLY"
    PLAN_DEVIATION = "PLAN_DEVIATION"
    DATA_QUALITY_PROBLEM = "DATA_QUALITY_PROBLEM"
    BROKER_OR_MCP_FAILURE = "BROKER_OR_MCP_FAILURE"


@dataclass
class TradeReview:
    """Complete trade review with mistake classification."""
    review_id: str
    trade_id: str
    review_time_utc: str

    # Comparison
    planned: Dict
    actual: Dict

    # Metrics
    entry_slippage_pips: float
    exit_slippage_pips: float
    spread_at_entry_vs_planned: float
    spread_at_exit_vs_planned: float

    # Performance
    planned_r: float
    actual_r: float
    max_adverse_excursion_r: float
    max_favourable_excursion_r: float

    # Compliance
    plan_compliance_score: float  # 0-1
    rule_violations: List[str] = field(default_factory=list)

    # Classification
    mistake_classification: str = "NO_MISTAKE_VALID_LOSS"
    mistake_severity: str = "NONE"  # NONE, MINOR, MAJOR, CRITICAL
    mistake_reasons: List[str] = field(default_factory=list)

    # Quality
    outcome_quality: str = "UNKNOWN"  # GOOD, POOR, UNKNOWN
    execution_quality: str = "UNKNOWN"
    management_quality: str = "UNKNOWN"

    # Summary
    summary: str = ""
    lessons_learned: List[str] = field(default_factory=list)
    actionable_improvements: List[str] = field(default_factory=list)


class ReviewEngine:
    """
    Automated trade review and mistake classification.
    """

    def __init__(self, trade_journal, config: Dict):
        self.journal = trade_journal
        self.config = config

    def review_trade(self, trade: Dict) -> Dict:
        """
        Generate comprehensive trade review.

        Args:
            trade: Completed trade dictionary

        Returns:
            Complete trade review with mistake classification
        """
        review_id = f"review_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{trade.get('trade_id', '')}"
        review_time = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Extract planned and actual
        planned = {
            "entry": trade.get("planned_entry"),
            "sl": trade.get("planned_sl"),
            "tp": trade.get("planned_tp"),
            "volume": trade.get("planned_volume"),
            "risk": trade.get("planned_risk"),
            "reward": trade.get("planned_reward"),
            "rr": trade.get("planned_rr")
        }

        actual = {
            "entry": trade.get("actual_entry"),
            "sl": trade.get("actual_sl"),
            "tp": trade.get("actual_tp"),
            "volume": trade.get("actual_volume"),
            "exit_price": trade.get("actual_exit_price"),
            "exit_reason": trade.get("exit_reason")
        }

        # Calculate metrics
        entry_slippage = self._calculate_slippage(
            trade.get("planned_entry"), trade.get("actual_entry")
        )
        exit_slippage = self._calculate_slippage(
            trade.get("planned_tp"), trade.get("actual_exit_price")
        )

        # Spread analysis
        spread_entry_diff = trade.get("spread_at_entry", 0) - 0  # Would compare to planned
        spread_exit_diff = trade.get("spread_at_exit", 0) - 0

        # R-multiple analysis
        planned_r = trade.get("planned_rr", 0)
        actual_r = trade.get("realized_r", 0)
        mae_r = trade.get("max_adverse_excursion_r", 0) / trade.get("planned_rr", 1) if trade.get("planned_rr", 0) > 0 else 0
        mfe_r = trade.get("max_favourable_excursion_r", 0) / trade.get("planned_rr", 1) if trade.get("planned_rr", 0) > 0 else 0

        # Compliance check
        compliance_score, violations = self._check_compliance(trade)

        # Classify mistake
        mistake_type, severity, reasons = self._classify_mistake(trade)

        # Quality assessment
        outcome_quality = self._assess_outcome_quality(trade)
        execution_quality = self._assess_execution_quality(trade)
        management_quality = self._assess_management_quality(trade)

        # Generate summary and lessons
        summary = self._generate_summary(trade, severity)
        lessons = self._extract_lessons(trade, severity)
        improvements = self._generate_improvements(trade, severity)

        review = TradeReview(
            review_id=f"review_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            trade_id=trade.get("trade_id", ""),
            review_time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            planned=planned,
            actual=actual,
            entry_slippage_pips=entry_slippage,
            exit_slippage_pips=exit_slippage,
            spread_at_entry_vs_planned=spread_entry_diff,
            spread_at_exit_vs_planned=spread_exit_diff,
            planned_r=planned_r,
            actual_r=actual_r,
            max_adverse_excursion_r=mae_r,
            max_favourable_excursion_r=mfe_r,
            plan_compliance_score=compliance_score,
            rule_violations=violations,
            mistake_classification=mistake_type,
            mistake_severity=severity,
            mistake_reasons=reasons,
            outcome_quality=outcome_quality,
            execution_quality=execution_quality,
            management_quality=management_quality,
            summary=summary,
            lessons_learned=lessons,
            actionable_improvements=improvements
        )

        return asdict(review)

    def _calculate_slippage(self, planned: float, actual: float) -> float:
        """Calculate slippage in pips."""
        if planned is None or actual is None:
            return 0.0
        return abs(actual - planned) * 10000

    def _check_compliance(self, trade: Dict) -> Tuple[float, List[str]]:
        """Check compliance with plan rules."""
        violations = []
        score = 1.0

        # Check entry compliance
        planned_entry = trade.get("planned_entry", 0)
        actual_entry = trade.get("actual_entry", 0)
        if abs(actual_entry - trade.get("planned_entry", 0)) * 10000 > 2:  # 2 pip tolerance
            violations.append("Entry price deviates from plan")
            score -= 0.1

        # Check stop loss compliance
        if trade.get("actual_sl") != trade.get("planned_sl"):
            violations.append("Stop loss modified from plan")
            score -= 0.15

        # Check take profit compliance
        if trade.get("actual_tp") != trade.get("planned_tp"):
            violations.append("Take profit modified from plan")
            score -= 0.1

        # Check volume compliance
        if trade.get("actual_volume") != trade.get("planned_volume"):
            violations.append("Volume differs from plan")
            score -= 0.1

        # Check management compliance
        if trade.get("exit_reason") not in ["TP", "SL", "INVALIDATION", "MAX_TIME", "EMERGENCY"]:
            violations.append("Exit reason not per plan")
            score -= 0.15

        return max(0.0, score), violations

    def _classify_mistake(self, trade: Dict) -> Tuple[str, str, List[str]]:
        """Classify the mistake type and severity."""
        outcome = trade.get("outcome", "unknown")
        violations = trade.get("rule_violations", [])

        if outcome == "win":
            # Check for rule violations despite profit
            if trade.get("rule_violations"):
                return MistakeType.PLAN_DEVIATION.value, "MINOR", ["Rule violation despite profit"]
            return MistakeType.NO_MISTAKE_VALID_LOSS.value, "NONE", []

        if outcome == "loss":
            # Check for specific mistake patterns
            reasons = []

            # Check entry timing
            entry_slippage = trade.get("entry_slippage_pips", 0)
            if entry_slippage > 2:
                return MistakeType.LATE_ENTRY.value, "MAJOR", ["Entry slippage > 2 pips"]

            # Check stop placement
            mae = trade.get("max_adverse_excursion", 0)
            if trade.get("max_adverse_excursion", 0) > trade.get("planned_risk", 1):
                return MistakeType.POOR_STOP_PLACEMENT.value, "MAJOR", ["MAE exceeded planned risk"]

            # Check target placement
            mfe = trade.get("max_favourable_excursion", 0)
            if mfe > trade.get("planned_reward", 1) * 0.5 and trade.get("outcome") == "loss":
                return MistakeType.POOR_TARGET_PLACEMENT.value, "MAJOR", ["MF did not reach target, trade failed"]

            # Check R:R
            if trade.get("planned_rr", 0) < 1.5:
                return MistakeType.LOW_REWARD_RISK.value, "MAJOR", ["R:R below minimum threshold"]

            # Check news filter
            if "news" in str(trade.get("exit_reason", "")).lower():
                return MistakeType.NEWS_FILTER_FAILURE.value, "MAJOR", ["News event not filtered"]

            # Check spread
            if trade.get("spread_at_entry", 0) > 2.0:
                return MistakeType.SPREAD_FILTER_FAILURE.value, "MINOR", ["High spread at entry"]

            # Check session
            exit_reason = trade.get("exit_reason", "").lower()
            if "session" in exit_reason:
                return MistakeType.SESSION_FILTER_FAILURE.value, "MINOR", ["Exited due to session close"]

            # Check management
            if "premature" in str(trade.get("management_actions", "")).lower():
                return MistakeType.PREMATURE_BREAK_EVEN.value, "MINOR", ["Premature management action"]

            # Valid loss - no mistake
            return MistakeType.NO_MISTAKE_VALID_LOSS.value, "NONE", ["Valid loss per plan"]

        return MistakeType.NO_MISTAKE_VALID_LOSS.value, "NONE", ["No specific mistake identified"]

    def _assess_outcome_quality(self, trade: Dict) -> str:
        """Assess quality of trade outcome."""
        if trade.get("outcome") == "win":
            return "GOOD"
        elif trade.get("outcome") == "loss":
            if trade.get("mistake_classification") == "NO_MISTAKE_VALID_LOSS":
                return "GOOD"  # Valid loss per plan
            else:
                return "POOR"
        return "UNKNOWN"

    def _assess_execution_quality(self, trade: Dict) -> str:
        """Assess execution quality."""
        slippage = abs(trade.get("entry_slippage_pips", 0)) + abs(trade.get("exit_slippage_pips", 0))
        if slippage < 1:
            return "EXCELLENT"
        elif slippage < 2:
            return "GOOD"
        elif slippage < 5:
            return "ACCEPTABLE"
        return "POOR"

    def _assess_management_quality(self, trade: Dict) -> str:
        """Assess position management quality."""
        management_actions = trade.get("management_actions", [])
        violations = 0

        for action in management_actions:
            if action.get("blocked_reasons"):
                violations += 1
            if action.get("action_type") in ["PREMATURE_BREAK_EVEN", "PREMATURE_PARTIAL_CLOSE"]:
                violations += 1

        if violations == 0:
            return "EXCELLENT"
        elif violations <= 1:
            return "GOOD"
        elif violations <= 2:
            return "ACCEPTABLE"
        return "POOR"

    def _generate_summary(self, trade: Dict, severity: str) -> str:
        """Generate human-readable summary."""
        outcome = trade.get("outcome", "unknown")
        symbol = trade.get("symbol", "UNKNOWN")
        pnl = trade.get("realized_pnl", 0)
        mistake = trade.get("mistake_classification", "unknown")

        if outcome == "win":
            return f"Profitable {symbol} trade: ${pnl:.2f}. Well executed per plan."
        else:
            if severity == "NONE":
                return f"Valid loss on {symbol}: ${pnl:.2f}. Plan followed correctly."
            else:
                return f"Losing {symbol} trade with {severity} mistake ({mistake}): ${pnl:.2f}"

    def _extract_lessons(self, trade: Dict, severity: str) -> List[str]:
        """Extract lessons learned from trade."""
        lessons = []
        mistakes = trade.get("mistake_classification", "").lower()

        if "late_entry" in mistakes:
            lessons.append("Improve entry timing - wait for confirmation candle close")
        if "poor_stop" in mistakes:
            lessons.append("Review stop placement methodology - consider ATR-based stops")
        if "poor_target" in mistakes:
            lessons.append("Review target placement - ensure realistic R:R targets")
        if "news_filter" in mistakes:
            lessons.append("Implement stricter news filtering before entry")
        if "spread" in mistakes:
            lessons.append("Add maximum spread filter to entry criteria")
        if "session" in mistakes:
            lessons.append("Avoid entering trades near session boundaries")
        if "premature" in mistakes:
            lessons.append("Allow positions more room before moving to break-even")

        if not lessons:
            lessons.append("Trade executed per plan - continue following strategy")

        return lessons

    def _generate_improvements(self, trade: Dict, severity: str) -> List[str]:
        """Generate actionable improvements."""
        improvements = []

        if trade.get("entry_slippage_pips", 0) > 1:
            improvements.append("Use limit orders instead of market orders for entry")

        if trade.get("exit_slippage_pips", 0) > 1:
            improvements.append("Consider limit orders for profit taking")

        if trade.get("spread_at_entry", 0) > 2:
            improvements.append("Add max spread filter (2 pips) to entry criteria")

        if trade.get("max_adverse_excursion_r", 0) > 1.5:
            improvements.append("Widen stop loss or reduce position size for volatility")

        if trade.get("max_favourable_excursion_r", 0) > 2 and trade.get("outcome") == "loss":
            improvements.append("Consider partial profit taking at 1R to secure gains")

        return improvements


def create_review_engine(trade_journal, config: Dict) -> "ReviewEngine":
    """Factory function to create ReviewEngine."""
    return ReviewEngine(trade_journal, {})