#!/usr/bin/env python3
"""
Mistake Classifier
Detailed mistake classification system for trade review.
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


class MistakeCategory(Enum):
    """High-level mistake categories."""
    ENTRY_TIMING = "ENTRY_TIMING"
    STOP_PLACEMENT = "STOP_PLACEMENT"
    TARGET_PLACEMENT = "TARGET_PLACEMENT"
    RISK_MANAGEMENT = "RISK_MANAGEMENT"
    FILTER_FAILURE = "FILTER_FAILURE"
    POSITION_SIZING = "POSITION_SIZING"
    EXECUTION = "EXECUTION"
    MANAGEMENT = "MANAGEMENT"
    PLAN_COMPLIANCE = "PLAN_COMPLIANCE"
    DATA_QUALITY = "DATA_QUALITY"
    INFRASTRUCTURE = "INFRASTRUCTURE"


class MistakeSeverity(Enum):
    NONE = "NONE"
    MINOR = "MINOR"
    MODERATE = "MODERATE"
    MAJOR = "MAJOR"
    CRITICAL = "CRITICAL"


@dataclass
class MistakeRule:
    """A rule for detecting a specific mistake pattern."""
    mistake_id: str
    category: MistakeCategory
    name: str
    description: str
    severity: MistakeSeverity
    detection_logic: str  # Expression or function name
    conditions: Dict  # Conditions to check
    threshold: Optional[float] = None
    weight: float = 1.0  # Weight in overall scoring
    enabled: bool = True


class MistakeClassifier:
    """
    Detailed mistake classification system.
    Classifies trading mistakes with high precision.
    """

    def __init__(self, config: Dict):
        self.config = config
        self.rules = self._load_default_rules()

    def _load_default_rules(self) -> List[Dict]:
        """Load default mistake classification rules."""
        return [
            # ENTRY TIMING
            {
                "mistake_id": "LATE_ENTRY",
                "category": "ENTRY_TIMING",
                "name": "Late Entry",
                "description": "Entered after the optimal entry window closed",
                "severity": "MAJOR",
                "conditions": {
                    "entry_slippage_pips": {"gt": 2.0}
                },
                "threshold": 2.0
            },
            {
                "mistake_id": "EARLY_ENTRY",
                "category": "ENTRY_TIMING",
                "name": "Early Entry",
                "description": "Entered before confirmation signal",
                "severity": "MAJOR",
                "conditions": {
                    "entry_before_confirmation": True
                },
                "threshold": None
            },

            # STOP PLACEMENT
            {
                "mistake_id": "POOR_STOP_PLACEMENT",
                "category": "STOP_PLACEMENT",
                "name": "Poor Stop Loss Placement",
                "description": "Stop loss too tight or poorly placed",
                "severity": "MAJOR",
                "conditions": {
                    "mae_exceeds_planned_risk": True
                },
                "threshold": None
            },
            {
                "mistake_id": "STOP_TOO_TIGHT",
                "category": "STOP_PLACEMENT",
                "name": "Stop Loss Too Tight",
                "description": "Stop loss within normal market noise",
                "severity": "MAJOR",
                "conditions": {
                    "stop_distance_atr_ratio": {"lt": 1.0}
                },
                "threshold": 1.0
            },
            {
                "mistake_id": "STOP_TOO_WIDE",
                "category": "STOP_PLACEMENT",
                "name": "Stop Loss Too Wide",
                "description": "Stop loss excessively wide reducing R:R",
                "severity": "MODERATE",
                "conditions": {
                    "stop_distance_atr_ratio": {"gt": 3.0}
                },
                "threshold": 3.0
            },

            # TARGET PLACEMENT
            {
                "mistake_id": "POOR_TARGET_PLACEMENT",
                "category": "TARGET_PLACEMENT",
                "name": "Poor Take Profit Placement",
                "description": "Take profit unrealistic or too conservative",
                "severity": "MAJOR",
                "conditions": {
                    "mfe_exceeds_target_but_loss": True
                },
                "threshold": None
            },
            {
                "mistake_id": "TARGET_TOO_CLOSE",
                "category": "TARGET_PLACEMENT",
                "name": "Take Profit Too Close",
                "description": "Take profit within normal noise",
                "severity": "MODERATE",
                "conditions": {
                    "target_distance_atr_ratio": {"lt": 0.5}
                },
                "threshold": 0.5
            },
            {
                "mistake_id": "TARGET_TOO_FAR",
                "category": "TARGET_PLACEMENT",
                "name": "Take Profit Too Far",
                "description": "Target unrealistic for timeframe",
                "severity": "MODERATE",
                "conditions": {
                    "target_distance_atr_ratio": {"gt": 5.0}
                },
                "threshold": 5.0
            },

            # RISK MANAGEMENT
            {
                "mistake_id": "LOW_REWARD_RISK",
                "category": "RISK_MANAGEMENT",
                "name": "Insufficient Reward-to-Risk",
                "description": "R:R ratio below minimum threshold",
                "severity": "MAJOR",
                "conditions": {
                    "planned_rr": {"lt": 1.5}
                },
                "threshold": 1.5
            },
            {
                "mistake_id": "RISK_EXCEEDS_LIMIT",
                "category": "RISK_MANAGEMENT",
                "name": "Risk Exceeds Limit",
                "description": "Position risk exceeds allowed percentage",
                "severity": "CRITICAL",
                "conditions": {
                    "risk_percent": {"gt": 0.5}  # 0.5% for training
                },
                "threshold": 0.5
            },
            {
                "mistake_id": "POSITION_SIZE_ERROR",
                "category": "POSITION_SIZING",
                "name": "Incorrect Position Size",
                "description": "Position size doesn't match risk calculation",
                "severity": "MAJOR",
                "conditions": {
                    "position_size_mismatch": True
                },
                "threshold": None
            },

            # FILTER FAILURES
            {
                "mistake_id": "NEWS_FILTER_FAILURE",
                "category": "FILTER_FAILURE",
                "name": "News Filter Failure",
                "description": "High-impact news not filtered before entry",
                "severity": "MAJOR",
                "conditions": {
                    "news_event_during_trade": True
                },
                "threshold": None
            },
            {
                "mistake_id": "SPREAD_FILTER_FAILURE",
                "category": "FILTER_FAILURE",
                "name": "Spread Filter Failure",
                "description": "Entered during excessive spread",
                "severity": "MAJOR",
                "conditions": {
                    "spread_at_entry": {"gt": 2.0}
                },
                "threshold": 2.0
            },
            {
                "mistake_id": "SESSION_FILTER_FAILURE",
                "category": "FILTER_FAILURE",
                "name": "Session Filter Failure",
                "description": "Traded during unfavorable session",
                "severity": "MINOR",
                "conditions": {
                    "unfavorable_session": True
                },
                "threshold": None
            },
            {
                "mistake_id": "CORRELATION_FILTER_FAILURE",
                "category": "FILTER_FAILURE",
                "name": "Correlation Filter Failure",
                "description": "Ignored correlated position exposure",
                "severity": "MAJOR",
                "conditions": {
                    "correlated_exposure_exceeded": True
                },
                "threshold": None
            },

            # POSITION SIZING
            {
                "mistake_id": "POSITION_SIZE_TOO_LARGE",
                "category": "POSITION_SIZING",
                "name": "Position Size Too Large",
                "description": "Position exceeds maximum allowed size",
                "severity": "CRITICAL",
                "conditions": {
                    "volume_exceeds_max": True
                },
                "threshold": None
            },
            {
                "mistake_id": "POSITION_SIZE_TOO_SMALL",
                "category": "POSITION_SIZING",
                "name": "Position Size Too Small",
                "description": "Position below minimum viable size",
                "severity": "MINOR",
                "conditions": {
                    "volume_below_min": True
                },
                "threshold": None
            },

            # EXECUTION
            {
                "mistake_id": "ENTRY_SLIPPAGE",
                "category": "EXECUTION",
                "name": "Excessive Entry Slippage",
                "description": "Entry fill significantly worse than expected",
                "severity": "MODERATE",
                "conditions": {
                    "entry_slippage_pips": {"gt": 2.0}
                },
                "threshold": 2.0
            },
            {
                "mistake_id": "EXIT_SLIPPAGE",
                "category": "EXECUTION",
                "name": "Excessive Exit Slippage",
                "description": "Exit fill significantly worse than expected",
                "severity": "MODERATE",
                "conditions": {
                    "exit_slippage_pips": {"gt": 2.0}
                },
                "threshold": 2.0
            },
            {
                "mistake_id": "ORDER_EXECUTION_ERROR",
                "category": "EXECUTION",
                "name": "Order Execution Error",
                "description": "Order rejected, partial fill, or technical error",
                "severity": "MAJOR",
                "conditions": {
                    "execution_error": True
                },
                "threshold": None
            },

            # MANAGEMENT
            {
                "mistake_id": "PREMATURE_BREAK_EVEN",
                "category": "MANAGEMENT",
                "name": "Premature Break-Even Move",
                "description": "Moved stop to break-even before sufficient profit",
                "severity": "MINOR",
                "conditions": {
                    "break_even_before_1r": True
                },
                "threshold": 1.0
            },
            {
                "mistake_id": "PREMATURE_PARTIAL_CLOSE",
                "category": "MANAGEMENT",
                "name": "Premature Partial Close",
                "description": "Closed partial position before target reached",
                "severity": "MINOR",
                "conditions": {
                    "partial_close_before_tp1": True
                },
                "threshold": None
            },
            {
                "mistake_id": "TRAILING_STOP_TOO_TIGHT",
                "category": "MANAGEMENT",
                "name": "Trailing Stop Too Tight",
                "description": "Trailing stop distance too small for volatility",
                "severity": "MODERATE",
                "conditions": {
                    "trail_distance_atr_ratio": {"lt": 0.5}
                },
                "threshold": 0.5
            },
            {
                "mistake_id": "EXIT_TOO_LATE",
                "category": "MANAGEMENT",
                "name": "Exit Too Late",
                "description": "Held position past valid exit signal",
                "severity": "MODERATE",
                "conditions": {
                    "exit_after_invalidation": True
                },
                "threshold": None
            },
            {
                "mistake_id": "EXIT_TOO_EARLY",
                "category": "MANAGEMENT",
                "name": "Exit Too Early",
                "description": "Closed position before valid exit signal",
                "severity": "MODERATE",
                "conditions": {
                    "exit_before_valid_signal": True
                },
                "threshold": None
            },
            {
                "mistake_id": "PLAN_DEVIATION",
                "category": "PLAN_COMPLIANCE",
                "name": "Plan Deviation",
                "description": "Deviated from original trade plan",
                "severity": "MAJOR",
                "conditions": {
                    "rule_violations": {"neq": []}
                },
                "threshold": None
            },

            # DATA QUALITY
            {
                "mistake_id": "DATA_QUALITY_PROBLEM",
                "category": "DATA_QUALITY",
                "name": "Data Quality Issue",
                "description": "Trade based on poor quality data",
                "severity": "MAJOR",
                "conditions": {
                    "stale_data_used": True
                },
                "threshold": None
            },
            {
                "mistake_id": "STALE_PRICES",
                "category": "DATA_QUALITY",
                "name": "Stale Prices",
                "description": "Decision based on stale price data",
                "severity": "MAJOR",
                "conditions": {
                    "price_age_seconds": {"gt": 60}
                },
                "threshold": 60
            },

            # INFRASTRUCTURE
            {
                "mistake_id": "BROKER_OR_MCP_FAILURE",
                "category": "INFRASTRUCTURE",
                "name": "Broker or MCP Failure",
                "description": "Trade affected by broker or MCP issues",
                "severity": "MAJOR",
                "conditions": {
                    "broker_error": True
                },
                "threshold": None
            },
            {
                "mistake_id": "MCP_TIMEOUT",
                "category": "INFRASTRUCTURE",
                "name": "MCP Timeout",
                "description": "MCP request timed out",
                "severity": "MODERATE",
                "conditions": {
                    "mcp_timeout": True
                },
                "threshold": None
            }
        ]

    def _evaluate_rule(self, trade: Dict, rule: Dict) -> bool:
        """Evaluate a single rule against trade data."""
        conditions = rule.get("conditions", {})
        if not conditions:
            return False

        for key, condition in conditions.items():
            trade_value = trade.get(key)
            if trade_value is None:
                return False

            if isinstance(condition, dict):
                # Handle comparison operators
                for op, threshold in condition.items():
                    if op == "gt" and not (trade_value > threshold):
                        return False
                    elif op == "lt" and not (trade_value < threshold):
                        return False
                    elif op == "gte" and not (trade_value >= threshold):
                        return False
                    elif op == "lte" and not (trade_value <= threshold):
                        return False
                    elif op == "eq" and not (trade_value == threshold):
                        return False
                    elif op == "neq" and not (trade_value != threshold):
                        return False
            elif condition is True:
                # Boolean condition
                if not trade_value:
                    return False
            elif condition is False:
                if trade_value:
                    return False
            else:
                # Direct value comparison
                if trade_value != condition:
                    return False

        return True

    def classify_trade(self, trade: Dict) -> Dict:
        """
        Classify all mistakes in a trade.

        Args:
            trade: Trade dictionary with all trade data

        Returns:
            Classification result with mistakes found
        """
        mistakes_found = []
        total_severity_score = 0

        severity_weights = {
            "NONE": 0,
            "MINOR": 1,
            "MODERATE": 3,
            "MAJOR": 5,
            "CRITICAL": 10
        }

        for rule in self.rules:
            if not rule.get("enabled", True):
                continue

            if self._evaluate_rule(trade, rule):
                severity = rule.get("severity", "MINOR")
                score = severity_weights.get(severity, 1)
                total_severity_score += score

                mistakes_found.append({
                    "mistake_id": rule["mistake_id"],
                    "category": rule["category"].value if hasattr(rule["category"], 'value') else rule["category"],
                    "name": rule["name"],
                    "description": rule["description"],
                    "severity": rule["severity"],
                    "weight": rule.get("weight", 1.0)
                })

        # Determine overall severity
        if total_severity_score >= 20:
            overall_severity = "CRITICAL"
        elif total_severity_score >= 10:
            overall_severity = "MAJOR"
        elif total_severity_score >= 5:
            overall_severity = "MODERATE"
        elif total_severity_score > 0:
            overall_severity = "MINOR"
        else:
            overall_severity = "NONE"

        # If profitable and no critical mistakes, it's a valid outcome
        outcome = trade.get("outcome", "unknown")
        if outcome == "win" and overall_severity in ["NONE", "MINOR"]:
            return {
                "mistakes": [],
                "overall_severity": "NONE",
                "primary_classification": "NO_MISTAKE_VALID_WIN",
                "score": 0
            }

        if outcome == "loss" and total_severity_score == 0:
            return {
                "mistakes": [],
                "overall_severity": "NONE",
                "primary_classification": "NO_MISTAKE_VALID_LOSS",
                "score": 0
            }

        # Determine primary classification
        if mistakes_found:
            primary = max(mistakes_found, key=lambda m: severity_weights.get(m["severity"], 1))
            primary_classification = primary["mistake_id"]
        else:
            primary_classification = "NO_MISTAKE_VALID_LOSS" if trade.get("outcome") == "loss" else "NO_MISTAKE_VALID_WIN"

        return {
            "mistakes": mistakes_found,
            "overall_severity": overall_severity,
            "primary_classification": primary_classification,
            "score": total_severity_score
        }

    def get_mistake_details(self, mistake_id: str) -> Optional[Dict]:
        """Get details for a specific mistake type."""
        for rule in self.rules:
            if rule["mistake_id"] == mistake_id:
                return rule
        return None

    def get_mistakes_by_category(self, category: MistakeCategory) -> List[Dict]:
        """Get all mistakes in a category."""
        return [r for r in self.rules if r["category"] == category]


def create_mistake_classifier(config: Dict) -> MistakeClassifier:
    """Factory function to create MistakeClassifier."""
    return MistakeClassifier(config)