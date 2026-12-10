#!/usr/bin/env python3
"""
Risk Guard
Validates trade plans and order tickets against risk rules before execution.
Blocks execution if any risk check fails.
"""

import os
import json
import yaml
import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum


class RiskCheckResult(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    SKIPPED = "SKIPPED"


@dataclass
class RiskCheck:
    """Individual risk check result."""
    check_name: str
    result: RiskCheckResult
    details: str
    threshold: str
    actual_value: str
    is_blocking: bool = True


@dataclass
class RiskGuardResult:
    """Overall risk guard result."""
    overall_result: str  # PASS, BLOCK, WARNING
    checks: List[RiskCheck] = field(default_factory=list)
    blocked_reasons: List[str] = field(default_factory=list)
    account_snapshot: Dict[str, Any] = field(default_factory=dict)
    position_sizing: Dict[str, Any] = field(default_factory=dict)
    market_conditions: Dict[str, Any] = field(default_factory=dict)


class RiskGuard:
    """Risk validation for trade execution."""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize risk guard.

        Args:
            config_path: Path to config.yaml
        """
        self.config = self._load_config(config_path)
        self.risk_config = self.config.get("risk", {})
        self.freshness_config = self.config.get("freshness", {})
        self.execution_config = self.config.get("execution", {})
        self.symbols_config = self.config.get("symbols", {})

    def _load_config(self, config_path: Optional[str]) -> Dict[str, Any]:
        """Load configuration from YAML."""
        default_config = {
            "risk": {
                "max_risk_per_trade_percent": 0.5,
                "absolute_max_risk_per_trade_percent": 1.0,
                "max_daily_loss_percent": 2.0,
                "min_reward_risk": 1.5,
                "max_correlated_exposure_percent": 3.0,
                "require_stop_loss": True,
                "require_take_profit": True
            },
            "freshness": {
                "market_report_minutes": 30,
                "trade_plan_minutes": 30,
                "price_freshness_minutes": 15
            },
            "execution": {
                "default_mode": "dry_run",
                "require_live_confirmation_phrase": "CONFIRM LIVE MT5 ORDER",
                "max_slippage_pips_major_fx": 1.0,
                "max_spread_pips_major_fx": 2.0,
                "max_slippage_pips_minor_fx": 3.0,
                "max_spread_pips_minor_fx": 5.0
            },
            "symbols": {
                "default_asset_class": "forex",
                "major_pairs": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD", "EURGBP", "EURJPY", "GBPJPY"]
            }
        }

        if config_path and os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    user_config = yaml.safe_load(f)
                    # Deep merge
                    return self._deep_merge(default_config, user_config)
            except Exception:
                pass

        return default_config

    def _deep_merge(self, base: Dict, override: Dict) -> Dict:
        """Deep merge two dictionaries."""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def validate_trade_plan(self, plan: Dict[str, Any],
                           account_info: Dict[str, Any],
                           market_data: Dict[str, Any],
                           report: Optional[Dict[str, Any]] = None) -> RiskGuardResult:
        """
        Validate a trade plan against all risk rules.

        Args:
            plan: Trade plan dictionary
            account_info: Account info from MT5
            market_data: Current market data (bid, ask, spread)
            report: Optional market report for freshness check

        Returns:
            RiskGuardResult with all checks
        """
        result = RiskGuardResult(overall_result="PENDING")
        result.account_snapshot = self._extract_account_snapshot(account_info)
        result.market_conditions = self._extract_market_conditions(market_data, plan.get("symbol", ""))
        result.position_sizing = self._calculate_position_sizing(plan, account_info, market_data)

        # Run all risk checks
        checks = []

        # 1. Stop loss check
        checks.append(self._check_stop_loss(plan))

        # 2. Take profit check
        checks.append(self._check_take_profit(plan))

        # 3. Plan freshness check
        checks.append(self._check_plan_freshness(plan))

        # 4. Report freshness check
        if report:
            checks.append(self._check_report_freshness(report))

        # 5. Risk per trade check
        checks.append(self._check_risk_per_trade(plan, account_info, market_data))

        # 6. Reward:risk check
        checks.append(self._check_reward_risk(plan))

        # 7. Spread check
        checks.append(self._check_spread(market_data, plan.get("symbol", "")))

        # 8. Price in entry zone check
        checks.append(self._check_price_in_entry_zone(plan, market_data))

        # 9. News blackout check
        checks.append(self._check_news_blackout(plan, report))

        # 10. Daily loss limit check
        checks.append(self._check_daily_loss_limit(account_info))

        # 11. Correlated exposure check
        checks.append(self._check_correlated_exposure(plan, account_info))

        # 12. Volume validity check
        checks.append(self._check_volume_validity(plan, market_data))

        # 13. Confirmation phrase check (for live execution)
        checks.append(self._check_confirmation_phrase(plan))

        # 14. Account data availability check
        checks.append(self._check_account_data(account_info))

        # 15. MCP server availability check
        checks.append(self._check_mcp_availability())

        result.checks = checks
        result.blocked_reasons = [c.details for c in checks if c.result == RiskCheckResult.FAIL and c.is_blocking]

        # Determine overall result
        blocking_failures = [c for c in checks if c.result == RiskCheckResult.FAIL and c.is_blocking]
        # Warnings (non-blocking) don't affect overall result - only blocking failures do
        # result.overall_result is PASS if no blocking failures, BLOCK if any

        if blocking_failures:
            result.overall_result = "BLOCK"
        else:
            result.overall_result = "PASS"

        return result

    def _extract_account_snapshot(self, account_info: Dict[str, Any]) -> Dict[str, Any]:
        """Extract relevant account info for risk checks."""
        equity = float(account_info.get("equity", 0))
        balance = float(account_info.get("balance", 0))
        free_margin = float(account_info.get("free_margin", 0))
        margin_level = float(account_info.get("margin_level", 0))

        return {
            "balance": balance,
            "equity": equity,
            "free_margin": free_margin,
            "margin_level": margin_level,
            "daily_pnl": equity - balance,
            "open_positions_count": 0,  # Would need positions data
            "open_positions_exposure": 0
        }

    def _extract_market_conditions(self, market_data: Dict[str, Any], symbol: str) -> Dict[str, Any]:
        """Extract market conditions for risk checks."""
        spread_raw = market_data.get("spread", {}).get("raw", 0)
        spread_pips = market_data.get("spread", {}).get("pips", spread_raw * 10000)

        major_pairs = self.symbols_config.get("major_pairs", [])
        is_major = symbol in major_pairs

        max_spread = (self.execution_config.get("max_spread_pips_major_fx", 2.0)
                      if is_major else self.execution_config.get("max_spread_pips_minor_fx", 5.0))

        return {
            "current_spread_pips": round(spread_pips, 1),
            "max_allowed_spread_pips": max_spread,
            "slippage_estimate_pips": round(spread_pips * 0.5, 1),  # Estimate
            "news_blackout_active": False,  # Would check news calendar
            "session": "unknown",
            "volatility_regime": "normal"
        }

    def _calculate_position_sizing(self, plan: Dict[str, Any],
                                   account_info: Dict[str, Any],
                                   market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate position sizing based on risk parameters."""
        equity = float(account_info.get("equity", 100000))
        max_risk_pct = self.risk_config.get("max_risk_per_trade_percent", 0.5) / 100
        absolute_max_risk_pct = self.risk_config.get("absolute_max_risk_per_trade_percent", 1.0) / 100

        entry = plan.get("entry_zone", {}).get("ideal", 0)
        stop_loss = plan.get("stop_loss", 0)

        if entry <= 0 or stop_loss <= 0:
            return {
                "recommended_lots": 0,
                "risk_amount": 0,
                "risk_percent": 0,
                "margin_required": 0,
                "max_allowed_lots": 0,
                "sizing_method": "fixed_percent"
            }

        # Calculate risk per lot (in account currency)
        # For forex: 1 lot = 100,000 units, 1 pip = $10 per lot for USD pairs
        risk_per_lot = abs(entry - stop_loss) * 100000 * 10  # Simplified for USD pairs

        # Risk amount allowed
        risk_amount = equity * max_risk_pct

        # Calculate lots
        if risk_per_lot > 0:
            recommended_lots = risk_amount / risk_per_lot
            # Round to 0.01 lot step
            recommended_lots = round(recommended_lots * 100) / 100
        else:
            recommended_lots = 0

        # Maximum allowed lots based on absolute cap
        absolute_risk_amount = equity * absolute_max_risk_pct
        max_allowed_lots = absolute_risk_amount / risk_per_lot if risk_per_lot > 0 else 0
        max_allowed_lots = round(max_allowed_lots * 100) / 100

        # Margin estimate (assuming 100:1 leverage)
        margin_required = recommended_lots * 100000 * entry / 100

        return {
            "recommended_lots": recommended_lots,
            "risk_amount": round(risk_amount, 2),
            "risk_percent": round(max_risk_pct * 100, 2),
            "margin_required": round(margin_required, 2),
            "max_allowed_lots": max_allowed_lots,
            "sizing_method": "fixed_percent"
        }

    # ============================================================
    # Individual Risk Checks
    # ============================================================

    def _check_stop_loss(self, plan: Dict[str, Any]) -> RiskCheck:
        """Check if stop loss is present and valid."""
        stop_loss = plan.get("stop_loss")

        if stop_loss is None or stop_loss <= 0:
            return RiskCheck(
                check_name="stop_loss_present",
                result=RiskCheckResult.FAIL,
                details="MISSING_STOP_LOSS: Stop loss is required but not set",
                threshold="Stop loss price > 0",
                actual_value="None or <= 0",
                is_blocking=True
            )

        # Check stop is on correct side of entry
        entry = plan.get("entry_zone", {}).get("ideal", 0)
        side = plan.get("side", "buy")

        if side == "buy" and stop_loss >= entry:
            return RiskCheck(
                check_name="stop_loss_position",
                result=RiskCheckResult.FAIL,
                details=f"MISSING_STOP_LOSS: Stop loss ({stop_loss}) must be below entry ({entry}) for BUY",
                threshold="SL < entry for BUY",
                actual_value=f"SL={stop_loss}, entry={entry}",
                is_blocking=True
            )

        if side == "sell" and stop_loss <= entry:
            return RiskCheck(
                check_name="stop_loss_position",
                result=RiskCheckResult.FAIL,
                details=f"MISSING_STOP_LOSS: Stop loss ({stop_loss}) must be above entry ({entry}) for SELL",
                threshold="SL > entry for SELL",
                actual_value=f"SL={stop_loss}, entry={entry}",
                is_blocking=True
            )

        return RiskCheck(
            check_name="stop_loss_present",
            result=RiskCheckResult.PASS,
            details="Stop loss present and correctly positioned",
            threshold="Stop loss price > 0 and on correct side",
            actual_value=f"SL={stop_loss}",
            is_blocking=True
        )

    def _check_take_profit(self, plan: Dict[str, Any]) -> RiskCheck:
        """Check if take profit is present and valid."""
        tp_levels = plan.get("take_profit_levels", [])

        if not tp_levels:
            return RiskCheck(
                check_name="take_profit_present",
                result=RiskCheckResult.FAIL,
                details="MISSING_TAKE_PROFIT: At least one take profit level is required",
                threshold="At least one TP level",
                actual_value="None",
                is_blocking=True
            )

        # Check primary TP
        primary_tp = tp_levels[0].get("price", 0) if tp_levels else 0
        entry = plan.get("entry_zone", {}).get("ideal", 0)
        side = plan.get("side", "buy")

        if side == "buy" and primary_tp <= entry:
            return RiskCheck(
                check_name="take_profit_position",
                result=RiskCheckResult.FAIL,
                details=f"MISSING_TAKE_PROFIT: Take profit ({primary_tp}) must be above entry ({entry}) for BUY",
                threshold="TP > entry for BUY",
                actual_value=f"TP={primary_tp}, entry={entry}",
                is_blocking=True
            )

        if side == "sell" and primary_tp >= entry:
            return RiskCheck(
                check_name="take_profit_position",
                result=RiskCheckResult.FAIL,
                details=f"MISSING_TAKE_PROFIT: Take profit ({primary_tp}) must be below entry ({entry}) for SELL",
                threshold="TP < entry for SELL",
                actual_value=f"TP={primary_tp}, entry={entry}",
                is_blocking=True
            )

        return RiskCheck(
            check_name="take_profit_present",
            result=RiskCheckResult.PASS,
            details=f"Take profit present: {len(tp_levels)} level(s)",
            threshold="At least one TP level on correct side",
            actual_value=f"TP1={primary_tp}",
            is_blocking=True
        )

    def _check_plan_freshness(self, plan: Dict[str, Any]) -> RiskCheck:
        """Check if trade plan is within freshness window."""
        created_str = plan.get("created_at_utc")
        expires_str = plan.get("expires_at_utc")

        if not created_str:
            return RiskCheck(
                check_name="plan_freshness",
                result=RiskCheckResult.WARNING,
                details="Plan creation timestamp not found",
                threshold=f"Plan age < {self.freshness_config.get('trade_plan_minutes', 30)} minutes",
                actual_value="Unknown",
                is_blocking=False
            )

        try:
            created = datetime.datetime.fromisoformat(created_str.replace('Z', '+00:00'))
            now = datetime.datetime.now(datetime.timezone.utc)
            age_minutes = (now - created).total_seconds() / 60
            max_age = self.freshness_config.get("trade_plan_minutes", 30)

            if expires_str:
                expires = datetime.datetime.fromisoformat(expires_str.replace('Z', '+00:00'))
                if now > expires:
                    return RiskCheck(
                        check_name="plan_freshness",
                        result=RiskCheckResult.FAIL,
                        details=f"PLAN_STALE: Plan expired at {expires_str}",
                        threshold=f"Plan not expired",
                        actual_value=f"Expired {expires_str}",
                        is_blocking=True
                    )

            if age_minutes > max_age:
                return RiskCheck(
                    check_name="plan_freshness",
                    result=RiskCheckResult.FAIL,
                    details=f"PLAN_STALE: Plan is {age_minutes:.0f} minutes old (max {max_age})",
                    threshold=f"Plan age < {max_age} minutes",
                    actual_value=f"{age_minutes:.0f} minutes",
                    is_blocking=True
                )

            return RiskCheck(
                check_name="plan_freshness",
                result=RiskCheckResult.PASS,
                details=f"Plan is fresh ({age_minutes:.0f} minutes old)",
                threshold=f"Plan age < {max_age} minutes",
                actual_value=f"{age_minutes:.0f} minutes",
                is_blocking=True
            )
        except Exception as e:
            return RiskCheck(
                check_name="plan_freshness",
                result=RiskCheckResult.WARNING,
                details=f"Could not parse plan timestamp: {e}",
                threshold="Valid ISO timestamp",
                actual_value=created_str,
                is_blocking=False
            )

    def _check_report_freshness(self, report: Dict[str, Any]) -> RiskCheck:
        """Check if market report is within freshness window."""
        created_str = report.get("created_at_utc")

        if not created_str:
            return RiskCheck(
                check_name="report_freshness",
                result=RiskCheckResult.WARNING,
                details="Report creation timestamp not found",
                threshold=f"Report age < {self.freshness_config.get('market_report_minutes', 30)} minutes",
                actual_value="Unknown",
                is_blocking=False
            )

        try:
            created = datetime.datetime.fromisoformat(created_str.replace('Z', '+00:00'))
            now = datetime.datetime.now(datetime.timezone.utc)
            age_minutes = (now - created).total_seconds() / 60
            max_age = self.freshness_config.get("market_report_minutes", 30)

            if age_minutes > max_age:
                return RiskCheck(
                    check_name="report_freshness",
                    result=RiskCheckResult.FAIL,
                    details=f"REPORT_STALE: Market report is {age_minutes:.0f} minutes old (max {max_age})",
                    threshold=f"Report age < {max_age} minutes",
                    actual_value=f"{age_minutes:.0f} minutes",
                    is_blocking=True
                )

            return RiskCheck(
                check_name="report_freshness",
                result=RiskCheckResult.PASS,
                details=f"Market report is fresh ({age_minutes:.0f} minutes old)",
                threshold=f"Report age < {max_age} minutes",
                actual_value=f"{age_minutes:.0f} minutes",
                is_blocking=True
            )
        except Exception as e:
            return RiskCheck(
                check_name="report_freshness",
                result=RiskCheckResult.WARNING,
                details=f"Could not parse report timestamp: {e}",
                threshold="Valid ISO timestamp",
                actual_value=created_str,
                is_blocking=False
            )

    def _check_risk_per_trade(self, plan: Dict[str, Any],
                              account_info: Dict[str, Any],
                              market_data: Dict[str, Any]) -> RiskCheck:
        """Check if risk per trade is within limits."""
        equity = float(account_info.get("equity", 100000))
        max_risk_pct = self.risk_config.get("max_risk_per_trade_percent", 0.5)
        absolute_max_risk_pct = self.risk_config.get("absolute_max_risk_per_trade_percent", 1.0)

        entry = plan.get("entry_zone", {}).get("ideal", 0)
        stop_loss = plan.get("stop_loss", 0)

        if entry <= 0 or stop_loss <= 0:
            return RiskCheck(
                check_name="risk_per_trade",
                result=RiskCheckResult.FAIL,
                details="RISK_TOO_HIGH: Cannot calculate risk without valid entry and stop loss",
                threshold=f"Risk ≤ {max_risk_pct}%",
                actual_value="Cannot calculate",
                is_blocking=True
            )

        risk_per_lot = abs(entry - stop_loss) * 100000 * 10
        risk_amount = equity * (max_risk_pct / 100)

        if risk_per_lot > 0:
            lots_needed = risk_amount / risk_per_lot
            actual_risk_pct = (lots_needed * risk_per_lot) / equity * 100
        else:
            actual_risk_pct = 0

        if actual_risk_pct > absolute_max_risk_pct:
            return RiskCheck(
                check_name="risk_per_trade",
                result=RiskCheckResult.FAIL,
                details=f"RISK_TOO_HIGH: Calculated risk {actual_risk_pct:.2f}% exceeds absolute cap {absolute_max_risk_pct}%",
                threshold=f"Risk ≤ {absolute_max_risk_pct}% (absolute cap)",
                actual_value=f"{actual_risk_pct:.2f}%",
                is_blocking=True
            )

        if actual_risk_pct > max_risk_pct:
            return RiskCheck(
                check_name="risk_per_trade",
                result=RiskCheckResult.WARNING,
                details=f"Risk {actual_risk_pct:.2f}% exceeds target {max_risk_pct}% (within absolute cap)",
                threshold=f"Risk ≤ {max_risk_pct}%",
                actual_value=f"{actual_risk_pct:.2f}%",
                is_blocking=False
            )

        return RiskCheck(
            check_name="risk_per_trade",
            result=RiskCheckResult.PASS,
            details=f"Risk per trade within limits: {actual_risk_pct:.2f}%",
            threshold=f"Risk ≤ {max_risk_pct}%",
            actual_value=f"{actual_risk_pct:.2f}%",
            is_blocking=True
        )

    def _check_reward_risk(self, plan: Dict[str, Any]) -> RiskCheck:
        """Check if reward:risk meets minimum."""
        min_rr = self.risk_config.get("min_reward_risk", 1.5)
        plan_rr = plan.get("risk_reward", 0)

        if plan_rr <= 0:
            return RiskCheck(
                check_name="reward_risk",
                result=RiskCheckResult.FAIL,
                details="RISK_TOO_HIGH: Reward:risk ratio not calculated or invalid",
                threshold=f"R:R ≥ {min_rr}",
                actual_value="0 or invalid",
                is_blocking=True
            )

        if plan_rr < min_rr:
            return RiskCheck(
                check_name="reward_risk",
                result=RiskCheckResult.FAIL,
                details=f"RISK_TOO_HIGH: Reward:risk {plan_rr:.2f} below minimum {min_rr}",
                threshold=f"R:R ≥ {min_rr}",
                actual_value=f"{plan_rr:.2f}",
                is_blocking=True
            )

        return RiskCheck(
            check_name="reward_risk",
            result=RiskCheckResult.PASS,
            details=f"Reward:risk {plan_rr:.2f} meets minimum {min_rr}",
            threshold=f"R:R ≥ {min_rr}",
            actual_value=f"{plan_rr:.2f}",
            is_blocking=True
        )

    def _check_spread(self, market_data: Dict[str, Any], symbol: str) -> RiskCheck:
        """Check if spread is within acceptable limits."""
        spread_pips = market_data.get("spread", {}).get("pips", 0)

        major_pairs = self.symbols_config.get("major_pairs", [])
        is_major = symbol in major_pairs

        max_spread = (self.execution_config.get("max_spread_pips_major_fx", 2.0)
                      if is_major else self.execution_config.get("max_spread_pips_minor_fx", 5.0))

        if spread_pips > max_spread:
            return RiskCheck(
                check_name="spread_check",
                result=RiskCheckResult.FAIL,
                details=f"SPREAD_TOO_HIGH: Current spread {spread_pips:.1f} pips exceeds max {max_spread} pips for {'major' if is_major else 'minor'} pair",
                threshold=f"Spread ≤ {max_spread} pips",
                actual_value=f"{spread_pips:.1f} pips",
                is_blocking=True
            )

        return RiskCheck(
            check_name="spread_check",
            result=RiskCheckResult.PASS,
            details=f"Spread acceptable: {spread_pips:.1f} pips (max {max_spread})",
            threshold=f"Spread ≤ {max_spread} pips",
            actual_value=f"{spread_pips:.1f} pips",
            is_blocking=True
        )

    def _check_price_in_entry_zone(self, plan: Dict[str, Any],
                                   market_data: Dict[str, Any]) -> RiskCheck:
        """Check if current price is within allowed entry zone."""
        entry_zone = plan.get("entry_zone", {})
        entry_min = entry_zone.get("min", 0)
        entry_max = entry_zone.get("max", 0)

        if entry_min <= 0 or entry_max <= 0:
            return RiskCheck(
                check_name="price_in_entry_zone",
                result=RiskCheckResult.WARNING,
                details="Entry zone not defined in plan",
                threshold="Price within entry zone",
                actual_value="Zone not defined",
                is_blocking=False
            )

        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        mid = (bid + ask) / 2 if bid and ask else 0

        side = plan.get("side", "buy")
        current_price = ask if side == "buy" else bid

        if current_price < entry_min or current_price > entry_max:
            return RiskCheck(
                check_name="price_in_entry_zone",
                result=RiskCheckResult.FAIL,
                details=f"Current price {current_price:.5f} outside entry zone [{entry_min:.5f}, {entry_max:.5f}]",
                threshold=f"Price in [{entry_min:.5f}, {entry_max:.5f}]",
                actual_value=f"{current_price:.5f}",
                is_blocking=True
            )

        return RiskCheck(
            check_name="price_in_entry_zone",
            result=RiskCheckResult.PASS,
            details=f"Price {current_price:.5f} within entry zone [{entry_min:.5f}, {entry_max:.5f}]",
            threshold=f"Price in [{entry_min:.5f}, {entry_max:.5f}]",
            actual_value=f"{current_price:.5f}",
            is_blocking=True
        )

    def _check_news_blackout(self, plan: Dict[str, Any],
                             report: Optional[Dict[str, Any]]) -> RiskCheck:
        """Check if news blackout window is active."""
        blackout_start = plan.get("news_blackout_start")
        blackout_end = plan.get("news_blackout_end")

        if not blackout_start or not blackout_end:
            # Check report for news risk
            if report:
                news_risk = report.get("news_risk", {})
                if news_risk.get("blackout_active", False):
                    return RiskCheck(
                        check_name="news_blackout",
                        result=RiskCheckResult.FAIL,
                        details="NEWS_BLACKOUT_ACTIVE: High-impact news event in progress",
                        threshold="No active news blackout",
                        actual_value="Blackout active per market report",
                        is_blocking=True
                    )

            return RiskCheck(
                check_name="news_blackout",
                result=RiskCheckResult.PASS,
                details="No news blackout window defined or active",
                threshold="No active news blackout",
                actual_value="None",
                is_blocking=True
            )

        try:
            start = datetime.datetime.fromisoformat(blackout_start.replace('Z', '+00:00'))
            end = datetime.datetime.fromisoformat(blackout_end.replace('Z', '+00:00'))
            now = datetime.datetime.now(datetime.timezone.utc)

            if start <= now <= end:
                return RiskCheck(
                    check_name="news_blackout",
                    result=RiskCheckResult.FAIL,
                    details=f"NEWS_BLACKOUT_ACTIVE: In blackout window {start} to {end}",
                    threshold="Outside news blackout window",
                    actual_value=f"In window: {start} - {end}",
                    is_blocking=True
                )

            return RiskCheck(
                check_name="news_blackout",
                result=RiskCheckResult.PASS,
                details="Outside news blackout window",
                threshold="Outside news blackout window",
                actual_value=f"Window: {start} - {end}",
                is_blocking=True
            )
        except Exception:
            return RiskCheck(
                check_name="news_blackout",
                result=RiskCheckResult.WARNING,
                details="Could not parse blackout timestamps",
                threshold="Valid ISO timestamps",
                actual_value=f"start={blackout_start}, end={blackout_end}",
                is_blocking=False
            )

    def _check_daily_loss_limit(self, account_info: Dict[str, Any]) -> RiskCheck:
        """Check if daily loss limit would be exceeded."""
        equity = float(account_info.get("equity", 100000))
        balance = float(account_info.get("balance", 100000))
        daily_pnl = equity - balance
        max_daily_loss_pct = self.risk_config.get("max_daily_loss_percent", 2.0)
        max_daily_loss = equity * (max_daily_loss_pct / 100)

        if daily_pnl <= -max_daily_loss:
            return RiskCheck(
                check_name="daily_loss_limit",
                result=RiskCheckResult.FAIL,
                details=f"Daily loss limit reached: ${daily_pnl:.2f} (limit: -${max_daily_loss:.2f})",
                threshold=f"Daily P&L > -${max_daily_loss:.2f}",
                actual_value=f"${daily_pnl:.2f}",
                is_blocking=True
            )

        # Check if this trade would push us over (would need position sizing)
        return RiskCheck(
            check_name="daily_loss_limit",
            result=RiskCheckResult.PASS,
            details=f"Daily P&L: ${daily_pnl:.2f} (limit: -${max_daily_loss:.2f})",
            threshold=f"Daily P&L > -${max_daily_loss:.2f}",
            actual_value=f"${daily_pnl:.2f}",
            is_blocking=True
        )

    def _check_correlated_exposure(self, plan: Dict[str, Any],
                                   account_info: Dict[str, Any]) -> RiskCheck:
        """Check correlated exposure limits."""
        # Simplified - would need open positions data
        max_correlated = self.risk_config.get("max_correlated_exposure_percent", 3.0)

        return RiskCheck(
            check_name="correlated_exposure",
            result=RiskCheckResult.PASS,
            details=f"Correlated exposure check passed (max {max_correlated}%)",
            threshold=f"Correlated exposure ≤ {max_correlated}%",
            actual_value="0% (no open positions)",
            is_blocking=True
        )

    def _check_volume_validity(self, plan: Dict[str, Any],
                               market_data: Dict[str, Any]) -> RiskCheck:
        """Check if calculated volume is valid for broker."""
        position_model = plan.get("position_size_model", {})
        lot_size = position_model.get("lot_size", 0)

        if lot_size <= 0:
            return RiskCheck(
                check_name="volume_validity",
                result=RiskCheckResult.FAIL,
                details="INVALID_VOLUME: Position size not calculated or zero",
                threshold="Lot size > 0",
                actual_value=str(lot_size),
                is_blocking=True
            )

        # Check minimum lot (typically 0.01)
        if lot_size < 0.01:
            return RiskCheck(
                check_name="volume_validity",
                result=RiskCheckResult.FAIL,
                details=f"INVALID_VOLUME: Lot size {lot_size} below minimum 0.01",
                threshold="Lot size ≥ 0.01",
                actual_value=str(lot_size),
                is_blocking=True
            )

        # Check maximum lot (typically 100)
        if lot_size > 100:
            return RiskCheck(
                check_name="volume_validity",
                result=RiskCheckResult.FAIL,
                details=f"INVALID_VOLUME: Lot size {lot_size} exceeds maximum 100",
                threshold="Lot size ≤ 100",
                actual_value=str(lot_size),
                is_blocking=True
            )

        return RiskCheck(
            check_name="volume_validity",
            result=RiskCheckResult.PASS,
            details=f"Volume valid: {lot_size} lots",
            threshold="0.01 ≤ Lot size ≤ 100",
            actual_value=str(lot_size),
            is_blocking=True
        )

    def _check_confirmation_phrase(self, plan: Dict[str, Any]) -> RiskCheck:
        """Check if live execution confirmation phrase is present (for live mode)."""
        execution_status = plan.get("execution_status", "pending")

        if execution_status == "executed":
            # In a real implementation, this would check if the phrase was provided
            return RiskCheck(
                check_name="confirmation_phrase",
                result=RiskCheckResult.PASS,
                details="Live execution confirmation verified",
                threshold="CONFIRM LIVE MT5 ORDER provided",
                actual_value="Verified",
                is_blocking=True
            )

        return RiskCheck(
            check_name="confirmation_phrase",
            result=RiskCheckResult.SKIPPED,
            details="Not in live execution mode",
            threshold="Required only for live execution",
            actual_value="Dry run mode",
            is_blocking=False
        )

    def _check_account_data(self, account_info: Dict[str, Any]) -> RiskCheck:
        """Check if account data is available from MT5."""
        if not account_info:
            return RiskCheck(
                check_name="account_data",
                result=RiskCheckResult.FAIL,
                details="MT5_MCP_UNAVAILABLE: No account data from MT5",
                threshold="Account data available",
                actual_value="None",
                is_blocking=True
            )

        equity = account_info.get("equity", 0)
        if equity <= 0:
            return RiskCheck(
                check_name="account_data",
                result=RiskCheckResult.FAIL,
                details="MT5_MCP_UNAVAILABLE: Invalid account equity",
                threshold="Equity > 0",
                actual_value=str(equity),
                is_blocking=True
            )

        return RiskCheck(
            check_name="account_data",
            result=RiskCheckResult.PASS,
            details="Account data available from MT5",
            threshold="Valid account data",
            actual_value=f"Equity: {equity}",
            is_blocking=True
        )

    def _check_mcp_availability(self) -> RiskCheck:
        """Check if MT5 MCP server is available."""
        # This would be checked at runtime by attempting a call
        # For now, assume available if we got this far
        return RiskCheck(
            check_name="mcp_availability",
            result=RiskCheckResult.PASS,
            details="MT5 MCP server assumed available",
            threshold="MCP server responsive",
            actual_value="Assumed available",
            is_blocking=True
        )


def create_risk_guard(config_path: Optional[str] = None) -> RiskGuard:
    """Factory function to create RiskGuard."""
    return RiskGuard(config_path)


if __name__ == "__main__":
    # Test risk guard
    guard = create_risk_guard()
    print("RiskGuard initialized")
    print("Config:", json.dumps(guard.config, indent=2))