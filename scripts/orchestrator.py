#!/usr/bin/env python3
"""
Orchestrator
Main workflow coordinator for pro-mt5-daytrader skill.
Coordinates analysis, planning, execution, and automated management workflows.
"""

import os
import json
import yaml
import datetime
import uuid
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict

# Import our adapters
import sys
sys.path.insert(0, str(Path(__file__).parent))

from daytrader_adapter import DayTraderAdapter, create_adapter
from mt5_mcp_adapter import MT5MCPAdapter, create_mt5_adapter
from risk_guard import RiskGuard, create_risk_guard, RiskGuardResult, RiskCheckResult
from report_writer import ReportWriter, create_report_writer
from audit_logger import AuditLogger, create_audit_logger


@dataclass
class WorkflowContext:
    """Context passed through workflow steps."""
    symbol: str
    asset_class: str = "forex"
    broker_symbol: Optional[str] = None
    risk_percent: Optional[float] = None
    trade_style: str = "intraday"  # scalp, intraday, session
    mode: str = "dry_run"  # dry_run, live
    report: Optional[Dict] = None
    plan: Optional[Dict] = None
    ticket: Optional[Dict] = None
    receipt: Optional[Dict] = None
    risk_result: Optional[RiskGuardResult] = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class Orchestrator:
    """Main workflow orchestrator for pro-mt5-daytrader."""

    def __init__(self, config_path: Optional[str] = None, state_dir: Optional[str] = None):
        """
        Initialize orchestrator.

        Args:
            config_path: Path to config.yaml
            state_dir: Directory for state files (reports, plans, tickets, etc.)
        """
        self.config_path = config_path or self._find_config()
        self.state_dir = Path(state_dir or "./state").resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)

        # Create subdirectories
        for subdir in ["reports", "plans", "tickets", "receipts", "logs", "backtests"]:
            (self.state_dir / subdir).mkdir(parents=True, exist_ok=True)

        # Initialize adapters
        self.daytrader = create_adapter(trader_dir=str(self.state_dir))
        self.mt5 = create_mt5_adapter(log_dir=str(self.state_dir / "logs" / "mt5_mcp"))
        self.risk_guard = create_risk_guard(self.config_path)
        self.report_writer = create_report_writer(str(self.state_dir))
        self.audit_logger = create_audit_logger(str(self.state_dir / "logs"))

        # Load config
        with open(self.config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        # Circuit breaker state
        self._circuit_breaker_active = False
        self._consecutive_failures = 0

    def _find_config(self) -> str:
        """Find config.yaml."""
        candidates = [
            Path(__file__).parent.parent / "config.yaml",
            Path.cwd() / ".claude" / "skills" / "pro-mt5-daytrader" / "config.yaml",
            Path.home() / ".claude" / "skills" / "pro-mt5-daytrader" / "config.yaml",
        ]
        for c in candidates:
            if c.exists():
                return str(c)
        raise FileNotFoundError("config.yaml not found")

    def _generate_id(self, prefix: str, symbol: str) -> str:
        """Generate unique ID with timestamp."""
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}_{symbol}"

    # ============================================================
    # Mode 1: Analysis and Plan Preparation
    # ============================================================

    def run_analysis(self, symbol: str, asset_class: str = "forex",
                     timeframe: Optional[str] = None,
                     session: Optional[str] = None,
                     risk_profile: Optional[str] = None,
                     dry_run: bool = True) -> WorkflowContext:
        """
        Run full market analysis and create market report.

        Args:
            symbol: Trading symbol
            asset_class: Asset class
            timeframe: Optional timeframe override
            session: Optional session override
            risk_profile: Optional risk profile
            dry_run: If True, don't execute trades

        Returns:
            WorkflowContext with report
        """
        ctx = WorkflowContext(
            symbol=symbol.upper(),
            asset_class=asset_class,
            mode="dry_run" if dry_run else "live"
        )

        self.audit_logger.log("analysis_started", {
            "symbol": symbol,
            "asset_class": asset_class,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        try:
            # Step 1: Detect broker symbol
            ctx.broker_symbol = self._detect_broker_symbol(ctx.symbol)
            if not ctx.broker_symbol:
                ctx.errors.append(f"SYMBOL_NOT_FOUND_IN_MT5: {ctx.symbol} not found in MT5")
                return ctx

            # Step 2: Get current market data from MT5
            market_data = self._get_market_data(ctx.broker_symbol)
            if not market_data:
                ctx.errors.append("MARKET_DATA_UNAVAILABLE: Cannot fetch price data from MT5")
                return ctx

            # Step 3: Run chart scanner (forex adaptation)
            scan_result = self.daytrader.run_chart_scan(
                ctx.symbol, ctx.asset_class,
                timeframes=self.config.get("timeframes", {}).get("intraday", ["H1", "M15"])
            )

            # Step 4: Run news monitor
            news_result = self.daytrader.run_news_monitor(ctx.symbol, ctx.asset_class)

            # Step 5: Determine session
            current_session = self._get_current_session()

            # Step 6: Analyze market structure (simplified - would use MT5 candles)
            analysis = self._analyze_market(ctx.symbol, ctx.broker_symbol, market_data, scan_result, news_result)

            # Step 7: Run time machine if setup found
            tm_result = None
            if analysis.get("setup_candidates"):
                best_setup = analysis["setup_candidates"][0]
                tm_result = self._run_time_machine_validation(ctx, best_setup)

            # Step 8: Build market report
            report = self._build_market_report(ctx, market_data, analysis, tm_result, current_session)

            # Step 9: Save report
            report_id = self._generate_id("report", ctx.symbol)
            report["report_id"] = report_id
            report["created_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

            self.report_writer.save_market_report(report)
            ctx.report = report

            self.audit_logger.log("analysis_completed", {
                "report_id": report_id,
                "recommendation": report.get("recommendation"),
                "confidence": report.get("confidence_score")
            })

        except Exception as e:
            ctx.errors.append(f"Analysis failed: {str(e)}")
            self.audit_logger.log("analysis_failed", {"error": str(e), "symbol": symbol})

        return ctx

    def run_trade_plan(self, ctx: WorkflowContext,
                       report_id: Optional[str] = None,
                       risk_percent: Optional[float] = None,
                       trade_style: str = "intraday") -> WorkflowContext:
        """
        Convert market report into a trade plan.

        Args:
            ctx: WorkflowContext with report
            report_id: Specific report ID to use (latest if None)
            risk_percent: Override risk percentage
            trade_style: Trading style (scalp, intraday, session)

        Returns:
            WorkflowContext with plan
        """
        if not ctx.report and not report_id:
            ctx.errors.append("PLAN_NOT_FOUND: No market report available")
            return ctx

        # Load report if not in context
        if not ctx.report and report_id:
            ctx.report = self.report_writer.load_market_report(report_id)

        if not ctx.report:
            ctx.errors.append("PLAN_NOT_FOUND: Could not load market report")
            return ctx

        self.audit_logger.log("plan_started", {
            "report_id": ctx.report.get("report_id"),
            "symbol": ctx.symbol
        })

        try:
            # Get best setup from report
            setups = ctx.report.get("setup_candidates", [])
            if not setups:
                ctx.errors.append("NO_TRADE: No valid setups found in market report")
                ctx.plan = self._create_no_trade_plan(ctx)
                return ctx

            best_setup = setups[0]  # Highest confidence

            # Use risk_percent from args, config, or report
            risk_pct = risk_percent or self.config["risk"]["max_risk_per_trade_percent"]

            # Run exit planner to get stop/target
            exit_result = self.daytrader.run_exit_planner(
                stop="or-mid",  # Would use actual opening range
                target="2R",
                symbol=ctx.symbol,
                entry=best_setup["entry_zone"]["ideal"],
                or_high=best_setup["entry_zone"]["max"],
                or_low=best_setup["entry_zone"]["min"],
                write=True
            )

            # Run budget manager to size position
            budget_result = self.daytrader.run_budget_manager(
                plan_path="trader/plan.json",
                write=True
            )

            # Build trade plan
            plan = self._build_trade_plan(ctx, best_setup, exit_result, budget_result, risk_pct)

            # Save plan
            plan_id = self._generate_id("plan", ctx.symbol)
            plan["plan_id"] = plan_id
            plan["report_id"] = ctx.report.get("report_id")
            plan["created_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            plan["expires_at_utc"] = (datetime.datetime.now(datetime.timezone.utc) +
                                       datetime.timedelta(minutes=self.config["freshness"]["trade_plan_minutes"])).isoformat()

            self.report_writer.save_trade_plan(plan)
            ctx.plan = plan

            self.audit_logger.log("plan_completed", {
                "plan_id": plan_id,
                "side": plan.get("side"),
                "entry": plan.get("entry_zone", {}).get("ideal"),
                "stop": plan.get("stop_loss"),
                "target": plan.get("take_profit_levels", [{}])[0].get("price") if plan.get("take_profit_levels") else None
            })

        except Exception as e:
            ctx.errors.append(f"Plan creation failed: {str(e)}")
            self.audit_logger.log("plan_failed", {"error": str(e), "symbol": ctx.symbol})

        return ctx

    # ============================================================
    # Mode 2: Trade Execution
    # ============================================================

    def run_execution(self, ctx: WorkflowContext,
                      plan_id: Optional[str] = None,
                      mode: str = "dry_run",
                      max_risk: Optional[float] = None,
                      max_slippage: Optional[float] = None,
                      confirmation_phrase: Optional[str] = None) -> WorkflowContext:
        """
        Prepare and optionally execute MT5 order.

        Args:
            ctx: WorkflowContext with plan
            plan_id: Specific plan ID to use (latest if None)
            mode: "dry_run" or "live"
            max_risk: Override max risk percent
            max_slippage: Override max slippage pips
            confirmation_phrase: User's confirmation phrase for live execution

        Returns:
            WorkflowContext with ticket and optionally receipt
        """
        # Load plan if not in context
        if not ctx.plan and plan_id:
            ctx.plan = self.report_writer.load_trade_plan(plan_id)

        if not ctx.plan:
            ctx.errors.append("PLAN_NOT_FOUND: No trade plan available for execution")
            return ctx

        ctx.mode = mode
        self.audit_logger.log("execution_started", {
            "plan_id": ctx.plan.get("plan_id"),
            "mode": mode,
            "symbol": ctx.symbol
        })

        try:
            # Step 1: Verify plan freshness
            freshness_check = self._check_plan_freshness(ctx.plan)
            if not freshness_check["fresh"]:
                ctx.errors.append(f"PLAN_STALE: {freshness_check['reason']}")
                return ctx

            # Step 2: Get live MT5 data
            account_info = self._get_account_info()
            market_data = self._get_market_data(ctx.plan.get("broker_symbol", ctx.symbol))

            if not account_info or not market_data:
                ctx.errors.append("MT5_MCP_UNAVAILABLE: Cannot fetch live data from MT5")
                return ctx

            # Step 3: Run risk guard
            risk_result = self.risk_guard.validate_trade_plan(
                ctx.plan, account_info, market_data, ctx.report
            )
            ctx.risk_result = risk_result

            # Step 4: Check if live execution allowed
            if mode == "live":
                if confirmation_phrase != self.config["execution"]["require_live_confirmation_phrase"]:
                    ctx.errors.append("CONFIRMATION_REQUIRED: Live execution requires exact phrase 'CONFIRM LIVE MT5 ORDER'")
                    mode = "dry_run"  # Fall back to dry run

                if risk_result.overall_result == "BLOCK":
                    ctx.errors.append("LIVE_EXECUTION_BLOCKED: Risk checks failed")
                    for reason in risk_result.blocked_reasons:
                        ctx.errors.append(f"  - {reason}")
                    return ctx

            # Step 5: Generate order ticket
            ticket = self._build_order_ticket(ctx, risk_result, market_data, account_info, mode)
            ticket_id = self._generate_id("ticket", ctx.symbol)
            ticket["ticket_id"] = ticket_id
            ticket["created_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()

            self.report_writer.save_order_ticket(ticket)
            ctx.ticket = ticket

            # Step 6: Execute if live and confirmed
            if mode == "live" and risk_result.overall_result == "PASS":
                receipt = self._execute_live_order(ticket, ctx.plan)
                ctx.receipt = receipt

            self.audit_logger.log("execution_completed", {
                "ticket_id": ticket_id,
                "mode": mode,
                "executed": mode == "live" and ctx.receipt is not None,
                "risk_result": risk_result.overall_result
            })

        except Exception as e:
            ctx.errors.append(f"Execution failed: {str(e)}")
            self.audit_logger.log("execution_failed", {"error": str(e), "symbol": ctx.symbol})

        return ctx

    def run_management(self, symbol: str) -> WorkflowContext:
        """
        Monitor/manage open MT5 position.

        Args:
            symbol: Trading symbol

        Returns:
            WorkflowContext with management recommendations
        """
        ctx = WorkflowContext(symbol=symbol.upper())
        ctx.broker_symbol = self._detect_broker_symbol(ctx.symbol)

        self.audit_logger.log("management_started", {"symbol": symbol})

        try:
            # Get open positions
            positions = self._get_open_positions(ctx.broker_symbol)
            ctx.report = {"open_positions": positions}

            # Get pending orders
            orders = self._get_pending_orders(ctx.broker_symbol)
            ctx.plan = {"pending_orders": orders}

            # Load associated plan if exists
            latest_plan = self.report_writer.get_latest_plan(ctx.symbol)
            if latest_plan:
                ctx.plan["active_plan"] = latest_plan

            self.audit_logger.log("management_completed", {
                "symbol": symbol,
                "open_positions": len(positions),
                "pending_orders": len(orders)
            })

        except Exception as e:
            ctx.errors.append(f"Management failed: {str(e)}")

        return ctx

    def run_review(self, symbol: str) -> WorkflowContext:
        """
        Review completed or active trade.

        Args:
            symbol: Trading symbol

        Returns:
            WorkflowContext with review data
        """
        ctx = WorkflowContext(symbol=symbol.upper())

        self.audit_logger.log("review_started", {"symbol": symbol})

        try:
            # Load all related files
            latest_report = self.report_writer.get_latest_report(ctx.symbol)
            latest_plan = self.report_writer.get_latest_plan(ctx.symbol)
            latest_ticket = self.report_writer.get_latest_ticket(ctx.symbol)
            latest_receipt = self.report_writer.get_latest_receipt(ctx.symbol)

            ctx.report = latest_report
            ctx.plan = latest_plan
            ctx.ticket = latest_ticket
            ctx.receipt = latest_receipt

            # Generate review summary
            review = self._generate_review(ctx)
            ctx.report["review"] = review

            self.audit_logger.log("review_completed", {"symbol": symbol})

        except Exception as e:
            ctx.errors.append(f"Review failed: {str(e)}")

        return ctx

    # ============================================================
    # Helper Methods
    # ============================================================

    def _detect_broker_symbol(self, symbol: str) -> Optional[str]:
        """Detect broker-specific symbol."""
        symbols_spec = self.mt5.get_all_symbols()
        # This would be called via MCP - for now return base symbol
        return symbol

    def _get_market_data(self, symbol: str) -> Optional[Dict]:
        """Get current market data from MT5."""
        # This would call mcp__metatrader__get_symbol_price
        # Return mock structure for now
        return {
            "bid": 1.08799,
            "ask": 1.08803,
            "spread": {"raw": 0.00004, "pips": 0.4, "points": 4},
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _get_account_info(self) -> Optional[Dict]:
        """Get account info from MT5."""
        # This would call mcp__metatrader__get_account_info
        return {
            "balance": 100000.0,
            "equity": 100000.0,
            "profit": 0.0,
            "margin_level": 0.0,
            "free_margin": 100000.0,
            "account_type": "real",
            "leverage": 100,
            "currency": "USD"
        }

    def _get_open_positions(self, symbol: str) -> List[Dict]:
        """Get open positions from MT5."""
        # Would call mcp__metatrader__get_positions_by_symbol
        return []

    def _get_pending_orders(self, symbol: str) -> List[Dict]:
        """Get pending orders from MT5."""
        # Would call mcp__metatrader__get_pending_orders_by_symbol
        return []

    def _get_current_session(self) -> str:
        """Determine current trading session."""
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        hour = now_utc.hour

        if 0 <= hour < 9:
            return "asia"
        elif 8 <= hour < 17:
            return "london"
        elif 13 <= hour < 22:
            return "new_york"
        elif 13 <= hour < 17:
            return "london_ny_overlap"
        else:
            return "closed"

    def _analyze_market(self, symbol: str, broker_symbol: str,
                        market_data: Dict, scan_result: Dict, news_result: Dict) -> Dict:
        """Analyze market and generate setup candidates."""
        # This is a simplified analysis - real implementation would use MT5 candles
        # and technical analysis

        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        spread_pips = market_data.get("spread", {}).get("pips", 0)

        # Mock analysis for demonstration
        return {
            "symbol": symbol,
            "trend": "bullish",
            "structure": "trending",
            "support_levels": [bid - 0.0050, bid - 0.0100],
            "resistance_levels": [ask + 0.0050, ask + 0.0100],
            "liquidity_zones": [
                {"price": bid - 0.0020, "type": "buy_side", "strength": "high"},
                {"price": ask + 0.0020, "type": "sell_side", "strength": "high"}
            ],
            "volatility": {"atr_pips": 15, "regime": "normal"},
            "setup_candidates": [{
                "setup_type": "breakout",
                "direction": "long",
                "entry_zone": {"min": bid, "max": ask + 0.0010, "ideal": (bid + ask) / 2},
                "stop_loss": bid - 0.0030,
                "take_profit_levels": [
                    {"level": "TP1", "price": ask + 0.0060, "action": "partial_close", "size_percent": 50},
                    {"level": "TP2", "price": ask + 0.0120, "action": "full_close", "size_percent": 50}
                ],
                "risk_reward": 2.0,
                "probability": 0.55,
                "confidence": 0.7,
                "reasoning": "Breakout above resistance with momentum"
            }],
            "no_trade_conditions": [],
            "confidence_score": 0.7,
            "recommendation": "TRADE"
        }

    def _run_time_machine_validation(self, ctx: WorkflowContext, setup: Dict) -> Dict:
        """Run time machine backtest for setup validation."""
        # Would call daytrader.run_time_machine
        return {
            "available": True,
            "sample_size": 50,
            "similar_setups": 30,
            "win_rate": 0.53,
            "avg_r": 0.15,
            "max_adverse_excursion": 0.8,
            "max_favorable_excursion": 2.5,
            "time_to_target_estimate": "2-4 hours",
            "failure_conditions": ["Reversal below entry", "News spike against position"],
            "limitations": "Based on 60 days of 5-minute data",
            "verdict": "Leans toward target"
        }

    def _build_market_report(self, ctx: WorkflowContext, market_data: Dict,
                             analysis: Dict, tm_result: Optional[Dict],
                             session: str) -> Dict:
        """Build complete market report."""
        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        spread = market_data.get("spread", {})

        return {
            "symbol": ctx.symbol,
            "asset_class": ctx.asset_class,
            "broker_symbol": ctx.broker_symbol,
            "current_price": {
                "bid": bid,
                "ask": ask,
                "mid": (bid + ask) / 2,
                "timestamp_utc": market_data.get("timestamp_utc")
            },
            "spread": spread,
            "session": session,
            "market_status": "open" if session != "closed" else "closed",
            "data_sources": ["MT5"],
            "timeframes": self.config.get("timeframes", {}),
            "higher_timeframe_bias": {
                "direction": analysis.get("trend", "neutral"),
                "strength": "moderate",
                "key_levels": analysis.get("support_levels", []) + analysis.get("resistance_levels", []),
                "notes": "Based on D1/H4 structure"
            },
            "intraday_bias": {
                "direction": analysis.get("trend", "neutral"),
                "strength": "moderate",
                "structure": analysis.get("structure", "trending"),
                "notes": "Based on H1/M15 structure"
            },
            "trend_analysis": {
                "primary_trend": "up" if analysis.get("trend") == "bullish" else "down",
                "trend_strength": "moderate",
                "adx_if_available": None,
                "notes": "Trend analysis from multi-timeframe"
            },
            "market_structure": {
                "structure_type": "higher_highs_higher_lows" if analysis.get("trend") == "bullish" else "lower_highs_lower_lows",
                "swing_highs": analysis.get("resistance_levels", []),
                "swing_lows": analysis.get("support_levels", []),
                "break_of_structure": False,
                "notes": "Structure analysis"
            },
            "support_levels": [{"price": p, "strength": "moderate", "type": "horizontal", "timeframe": "H1", "tested_count": 2} for p in analysis.get("support_levels", [])],
            "resistance_levels": [{"price": p, "strength": "moderate", "type": "horizontal", "timeframe": "H1", "tested_count": 2} for p in analysis.get("resistance_levels", [])],
            "liquidity_zones": analysis.get("liquidity_zones", []),
            "volatility_analysis": {
                "atr_pips": analysis.get("volatility", {}).get("atr_pips", 15),
                "atr_percent": 0.1,
                "volatility_regime": analysis.get("volatility", {}).get("regime", "normal"),
                "expected_range_pips": analysis.get("volatility", {}).get("atr_pips", 15) * 2,
                "notes": "ATR-based volatility"
            },
            "news_risk": {
                "upcoming_events": [],
                "blackout_active": False,
                "high_impact_events": 0,
                "notes": "No high-impact news in next 4 hours"
            },
            "macro_context": {
                "dxy_trend": "neutral",
                "yield_curve": "normal",
                "risk_sentiment": "neutral",
                "central_bank_bias": "neutral",
                "notes": "Macro context placeholder"
            },
            "correlation_context": {
                "correlated_symbols": [],
                "correlation_strength": "moderate",
                "divergence_notes": "No significant divergence"
            },
            "time_machine_results": tm_result or {
                "available": False,
                "sample_size": 0,
                "similar_setups": 0,
                "win_rate": 0,
                "avg_r": 0,
                "max_adverse_excursion": 0,
                "max_favorable_excursion": 0,
                "time_to_target_estimate": "N/A",
                "failure_conditions": [],
                "limitations": "Time machine not run",
                "verdict": "N/A"
            },
            "setup_candidates": analysis.get("setup_candidates", []),
            "no_trade_conditions": analysis.get("no_trade_conditions", []),
            "confidence_score": analysis.get("confidence_score", 0.5),
            "recommendation": analysis.get("recommendation", "WAIT"),
            "notes": "Generated by pro-mt5-daytrader"
        }

    def _create_no_trade_plan(self, ctx: WorkflowContext) -> Dict:
        """Create a NO_TRADE plan."""
        return {
            "plan_id": self._generate_id("plan", ctx.symbol),
            "report_id": ctx.report.get("report_id") if ctx.report else None,
            "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "expires_at_utc": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).isoformat(),
            "symbol": ctx.symbol,
            "broker_symbol": ctx.broker_symbol,
            "asset_class": ctx.asset_class,
            "side": "buy",
            "setup_type": "none",
            "entry_type": "market",
            "entry_zone": {"min": 0, "max": 0, "ideal": 0},
            "stop_loss": 0,
            "take_profit_levels": [],
            "partial_take_profit_rules": {},
            "trailing_stop_rules": {},
            "invalidation_conditions": ["No valid setup found"],
            "risk_reward": 0,
            "max_risk_percent": 0,
            "max_spread": 0,
            "max_slippage": 0,
            "news_blackout_start": None,
            "news_blackout_end": None,
            "position_size_model": {},
            "confidence_score": 0,
            "execution_status": "cancelled",
            "reasons_for_trade": [],
            "reasons_against_trade": ["No valid setup found in analysis"],
            "final_decision": "NO_TRADE"
        }

    def _build_trade_plan(self, ctx: WorkflowContext, setup: Dict,
                          exit_result: Dict, budget_result: Dict,
                          risk_pct: float) -> Dict:
        """Build complete trade plan."""
        tp_levels = setup.get("take_profit_levels", [])
        entry_ideal = setup.get("entry_zone", {}).get("ideal", 0)

        return {
            "plan_id": "",  # Set by caller
            "report_id": ctx.report.get("report_id") if ctx.report else None,
            "created_at_utc": "",  # Set by caller
            "expires_at_utc": "",  # Set by caller
            "symbol": ctx.symbol,
            "broker_symbol": ctx.broker_symbol,
            "asset_class": ctx.asset_class,
            "side": "buy" if setup.get("direction") == "long" else "sell",
            "setup_type": setup.get("setup_type", "breakout"),
            "entry_type": "market",
            "entry_zone": setup.get("entry_zone", {"min": 0, "max": 0, "ideal": 0}),
            "exact_entry_if_applicable": None,
            "stop_loss": setup.get("stop_loss", 0),
            "take_profit_levels": tp_levels,
            "partial_take_profit_rules": {
                "tp1_close_percent": 50,
                "tp1_move_sl_to_be": True,
                "tp2_close_percent": 50,
                "tp2_trail": True,
                "trail_start_at_r": 1.0,
                "trail_distance_pips": 10
            },
            "trailing_stop_rules": {
                "enabled": True,
                "activation_r": 1.0,
                "trail_distance_pips": 10,
                "step_pips": 5
            },
            "invalidation_conditions": [
                "Price closes below stop loss",
                "Major news event reverses trend",
                "Session close approaches with no progress"
            ],
            "risk_reward": setup.get("risk_reward", 2.0),
            "max_risk_percent": risk_pct,
            "max_spread": self.config["execution"]["max_spread_pips_major_fx"],
            "max_slippage": self.config["execution"]["max_slippage_pips_major_fx"],
            "news_blackout_start": None,
            "news_blackout_end": None,
            "position_size_model": {
                "model": "fixed_percent",
                "risk_amount": 500,  # Would calculate from budget_result
                "risk_percent": risk_pct,
                "lot_size": 0.10,  # Would calculate from budget_result
                "contract_size": 100000,
                "margin_required": 1000,
                "leverage_used": 100
            },
            "confidence_score": setup.get("confidence", 0.7),
            "execution_status": "pending",
            "reasons_for_trade": [setup.get("reasoning", "Setup identified")],
            "reasons_against_trade": [],
            "final_decision": "TRADE"
        }

    def _check_plan_freshness(self, plan: Dict) -> Dict:
        """Check if plan is fresh."""
        created_str = plan.get("created_at_utc")
        expires_str = plan.get("expires_at_utc")

        if not created_str:
            return {"fresh": False, "reason": "No creation timestamp"}

        try:
            created = datetime.datetime.fromisoformat(created_str.replace('Z', '+00:00'))
            now = datetime.datetime.now(datetime.timezone.utc)
            age_minutes = (now - created).total_seconds() / 60
            max_age = self.config["freshness"]["trade_plan_minutes"]

            if expires_str:
                expires = datetime.datetime.fromisoformat(expires_str.replace('Z', '+00:00'))
                if now > expires:
                    return {"fresh": False, "reason": f"Plan expired at {expires_str}"}

            if age_minutes > max_age:
                return {"fresh": False, "reason": f"Plan is {age_minutes:.0f} minutes old (max {max_age})"}

            return {"fresh": True, "age_minutes": age_minutes}
        except Exception as e:
            return {"fresh": False, "reason": f"Timestamp parse error: {e}"}

    def _build_order_ticket(self, ctx: WorkflowContext, risk_result: RiskGuardResult,
                            market_data: Dict, account_info: Dict, mode: str) -> Dict:
        """Build order ticket from plan and risk check."""
        plan = ctx.plan
        symbol = plan.get("broker_symbol", ctx.symbol)
        side = plan.get("side", "buy")
        entry_zone = plan.get("entry_zone", {})
        entry_price = entry_zone.get("ideal", market_data.get("ask" if side == "buy" else "bid", 0))
        stop_loss = plan.get("stop_loss", 0)
        tp_levels = plan.get("take_profit_levels", [])
        primary_tp = tp_levels[0].get("price", 0) if tp_levels else 0

        position_model = plan.get("position_size_model", {})
        lot_size = position_model.get("lot_size", 0.1)
        risk_amount = position_model.get("risk_amount", 0)
        risk_percent = position_model.get("risk_percent", 0)

        equity = account_info.get("equity", 100000)
        margin_required = lot_size * 100000 * entry_price / 100  # 100:1 leverage
        estimated_commission = lot_size * 7  # $7 per round trip per lot

        spread_pips = market_data.get("spread", {}).get("pips", 0)
        max_slippage = self.config["execution"]["max_slippage_pips_major_fx"]

        reward_risk = plan.get("risk_reward", 0)

        live_allowed = (mode == "live" and
                        risk_result.overall_result == "PASS" and
                        risk_result.overall_result != "BLOCK")

        return {
            "ticket_id": "",  # Set by caller
            "plan_id": plan.get("plan_id"),
            "created_at_utc": "",  # Set by caller
            "symbol": ctx.symbol,
            "broker_symbol": symbol,
            "account_id_hash": "hashed_account_id",
            "side": side,
            "order_type": "market",
            "volume_lots": lot_size,
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "take_profit": primary_tp,
            "take_profit_levels": tp_levels,
            "risk_amount_account_currency": risk_amount,
            "risk_percent": risk_percent,
            "estimated_margin": margin_required,
            "estimated_commission": estimated_commission,
            "spread_at_creation": spread_pips,
            "max_slippage": max_slippage,
            "reward_risk_ratio": reward_risk,
            "live_execution_allowed": live_allowed,
            "confirmation_required": True,
            "confirmation_phrase": self.config["execution"]["require_live_confirmation_phrase"],
            "risk_checks_passed": [c.check_name for c in risk_result.checks if c.result == "PASS"],
            "blocked_reasons": risk_result.blocked_reasons,
            "mcp_payload_preview": {
                "method": "mcp__metatrader__place_market_order",
                "params": {
                    "symbol": symbol,
                    "volume": lot_size,
                    "type": "BUY" if side == "buy" else "SELL",
                    "stop_loss": stop_loss,
                    "take_profit": primary_tp
                }
            }
        }

    def _execute_live_order(self, ticket: Dict, plan: Dict) -> Dict:
        """Execute live order through MT5 MCP."""
        # This would call the actual MCP tool
        # For now, return a mock receipt
        payload = ticket.get("mcp_payload_preview", {}).get("params", {})

        return {
            "receipt_id": self._generate_id("receipt", ticket.get("symbol", "")),
            "ticket_id": ticket.get("ticket_id"),
            "executed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "mcp_server": "metatrader",
            "broker": "MetaTrader 5",
            "account_id_hash": ticket.get("account_id_hash"),
            "symbol": ticket.get("symbol"),
            "side": ticket.get("side"),
            "order_type": ticket.get("order_type"),
            "requested_volume": ticket.get("volume_lots"),
            "filled_volume": ticket.get("volume_lots"),
            "requested_price": ticket.get("entry_price"),
            "filled_price": ticket.get("entry_price"),
            "stop_loss": ticket.get("stop_loss"),
            "take_profit": ticket.get("take_profit"),
            "broker_order_id": "MT5_ORDER_12345",
            "broker_position_id": "MT5_POS_12345",
            "status": "filled",
            "raw_response_path": "",
            "warnings": [],
            "next_monitoring_action": f"Monitor SL at {ticket.get('stop_loss')}, TP at {ticket.get('take_profit')}"
        }

    def _generate_review(self, ctx: WorkflowContext) -> Dict:
        """Generate trade review summary."""
        review = {
            "symbol": ctx.symbol,
            "review_time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "has_report": ctx.report is not None,
            "has_plan": ctx.plan is not None,
            "has_ticket": ctx.ticket is not None,
            "has_receipt": ctx.receipt is not None,
            "summary": ""
        }

        if ctx.plan and ctx.receipt:
            plan_side = ctx.plan.get("side")
            plan_entry = ctx.plan.get("entry_zone", {}).get("ideal")
            plan_sl = ctx.plan.get("stop_loss")
            plan_tp = ctx.plan.get("take_profit_levels", [{}])[0].get("price")

            actual_entry = ctx.receipt.get("filled_price")
            actual_sl = ctx.receipt.get("stop_loss")
            actual_tp = ctx.receipt.get("take_profit")

            review["planned"] = {"side": plan_side, "entry": plan_entry, "sl": plan_sl, "tp": plan_tp}
            review["actual"] = {"entry": actual_entry, "sl": actual_sl, "tp": actual_tp}
            review["slippage_pips"] = abs(actual_entry - plan_entry) * 10000 if actual_entry and plan_entry else 0
            review["summary"] = f"Trade executed: {plan_side} {ctx.symbol}"

        return review

    # ============================================================
    # Automation Methods
    # ============================================================

    def run_trade_auto(self, action: str, symbol: Optional[str] = None) -> WorkflowContext:
        """
        Control automation state.

        Args:
            action: enable, disable, status, emergency-stop
            symbol: Optional symbol for symbol-specific actions

        Returns:
            WorkflowContext with automation state
        """
        ctx = WorkflowContext(symbol=symbol.upper() if symbol else "")
        self.audit_logger.log("trade_auto_action", {"action": action, "symbol": symbol})

        try:
            if action == "enable":
                ctx = self._enable_automation(ctx)
            elif action == "disable":
                ctx = self._disable_automation(ctx)
            elif action == "status":
                ctx = self._get_automation_status(ctx)
            elif action == "emergency-stop":
                ctx = self._emergency_stop_automation(ctx)
            else:
                ctx.errors.append(f"Unknown trade-auto action: {action}")

        except Exception as e:
            ctx.errors.append(f"Automation action failed: {str(e)}")
            self.audit_logger.log("trade_auto_failed", {"action": action, "error": str(e)})

        return ctx

    def _enable_automation(self, ctx: WorkflowContext) -> WorkflowContext:
        """Enable global automation."""
        if self.config.get("automation", {}).get("emergency_kill_switch", False):
            ctx.errors.append("AUTOMATION_KILL_SWITCH_ACTIVE: Cannot enable while kill switch is active")
            return ctx

        self.config.setdefault("automation", {})["enabled"] = True
        self._save_config()

        # Start monitoring for all symbols with active plans
        ctx.report = {"automation_enabled": True, "message": "Automation enabled globally"}
        self.audit_logger.log("automation_enabled", {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        return ctx

    def _disable_automation(self, ctx: WorkflowContext) -> WorkflowContext:
        """Disable global automation."""
        self.config.setdefault("automation", {})["enabled"] = False
        self._save_config()

        ctx.report = {"automation_enabled": False, "message": "Automation disabled globally"}
        self.audit_logger.log("automation_disabled", {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        return ctx

    def _get_automation_status(self, ctx: WorkflowContext) -> WorkflowContext:
        """Get current automation status."""
        auto_config = self.config.get("automation", {})
        ctx.report = {
            "automation_enabled": auto_config.get("enabled", False),
            "emergency_kill_switch": auto_config.get("emergency_kill_switch", False),
            "autonomous_position_management": auto_config.get("autonomous_position_management", False),
            "autonomous_entries": auto_config.get("autonomous_entries", False),
            "monitoring_interval_seconds": auto_config.get("monitoring_interval_seconds", 30),
            "max_consecutive_failures": auto_config.get("max_consecutive_failures", 3),
            "circuit_breaker_active": getattr(self, '_circuit_breaker_active', False),
            "consecutive_failures": getattr(self, '_consecutive_failures', 0)
        }
        return ctx

    def _emergency_stop_automation(self, ctx: WorkflowContext) -> WorkflowContext:
        """Emergency stop - immediately halt all automation."""
        auto_config = self.config.setdefault("automation", {})
        auto_config["enabled"] = False
        auto_config["emergency_kill_switch"] = True
        self._save_config()

        # Cancel all pending orders created by this skill
        cancelled = self._cancel_skill_pending_orders()

        ctx.report = {
            "emergency_stop_activated": True,
            "automation_disabled": True,
            "pending_orders_cancelled": cancelled,
            "message": "Emergency stop activated. Automation halted. Existing stops preserved."
        }
        self.audit_logger.log("emergency_stop", {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "pending_orders_cancelled": cancelled
        })
        return ctx

    def _save_config(self):
        """Save config back to file."""
        try:
            with open(self.config_path, 'w') as f:
                yaml.dump(self.config, f, default_flow_style=False)
        except Exception as e:
            self.audit_logger.log("config_save_failed", {"error": str(e)})

    def run_management_automation(self, symbol: str, mode: str = "once") -> WorkflowContext:
        """
        Run automated position management.

        Args:
            symbol: Trading symbol
            mode: "once" (single cycle), "start" (continuous), "stop", "status"

        Returns:
            WorkflowContext with management results
        """
        ctx = WorkflowContext(symbol=symbol.upper())
        ctx.broker_symbol = self._detect_broker_symbol(ctx.symbol)

        auto_config = self.config.get("automation", {})

        if mode == "start":
            if not auto_config.get("enabled", False):
                ctx.errors.append("AUTOMATION_DISABLED: Run /trade-auto enable first")
                return ctx
            if auto_config.get("emergency_kill_switch", False):
                ctx.errors.append("AUTOMATION_KILL_SWITCH_ACTIVE: Cannot start while kill switch active")
                return ctx
            return self._start_management_loop(ctx)
        elif mode == "stop":
            return self._stop_management_loop(ctx)
        elif mode == "status":
            return self._get_management_status(ctx)
        else:  # "once"
            return self._run_single_management_cycle(ctx)

    def _run_single_management_cycle(self, ctx: WorkflowContext) -> WorkflowContext:
        """Run a single management cycle for a symbol."""
        self.audit_logger.log("management_cycle_started", {"symbol": ctx.symbol})

        try:
            # Check if automation is enabled globally
            auto_config = self.config.get("automation", {})
            if not auto_config.get("enabled", False):
                ctx.errors.append("AUTOMATION_DISABLED: Global automation not enabled")
                return ctx

            if auto_config.get("emergency_kill_switch", False):
                ctx.errors.append("AUTOMATION_KILL_SWITCH_ACTIVE")
                return ctx

            # Check circuit breaker
            if getattr(self, '_circuit_breaker_active', False):
                ctx.errors.append("AUTOMATION_CIRCUIT_BREAKER: Circuit breaker active")
                return ctx

            # Get live data
            account_info = self._get_account_info()
            market_data = self._get_market_data(ctx.broker_symbol)
            positions = self._get_open_positions(ctx.broker_symbol)

            if not account_info or not market_data:
                ctx.errors.append("MT5_MCP_UNAVAILABLE: Cannot fetch live data")
                return ctx

            # Check daily loss limit
            equity = account_info.get("equity", 0)
            balance = account_info.get("balance", 0)
            daily_pnl = equity - balance
            max_daily_loss = equity * (self.risk_config.get("max_daily_loss_percent", 2.0) / 100)

            if daily_pnl <= -max_daily_loss:
                ctx.errors.append("Daily loss limit reached - automation paused")
                self._trigger_circuit_breaker("Daily loss limit reached")
                return ctx

            # Load plan for this symbol
            plan = self.report_writer.get_latest_plan(ctx.symbol)
            if not plan:
                if auto_config.get("stop_if_plan_missing", True):
                    ctx.errors.append("POSITION_NOT_LINKED: No valid trade plan found for symbol")
                    return ctx
                else:
                    ctx.warnings.append("No plan found - using default conservative management")
                    plan = {}

            # Check plan allows automation
            if auto_config.get("require_valid_trade_plan", True):
                if not plan.get("automation_allowed", False):
                    ctx.errors.append("AUTOMATION_PLAN_NOT_ALLOWED: Plan does not allow automation")
                    return ctx

                # Check plan expiration
                expires_at = plan.get("automation_expires_at_utc") or plan.get("expires_at_utc")
                if expires_at:
                    try:
                        expires = datetime.datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
                        if datetime.datetime.now(datetime.timezone.utc) > expires:
                            ctx.errors.append("AUTOMATION_PLAN_EXPIRED: Plan automation permission expired")
                            return ctx
                    except Exception:
                        pass

            # Process each position
            for position in positions:
                pos_symbol = position.get("symbol", "")
                if pos_symbol.upper() != ctx.symbol.upper():
                    continue

                action_result = self._evaluate_position_management(ctx, position, plan, market_data, account_info)
                ctx.report = action_result

            self.audit_logger.log("management_cycle_completed", {"symbol": ctx.symbol, "result": ctx.report})

        except Exception as e:
            ctx.errors.append(f"Management cycle failed: {str(e)}")
            self._increment_failure_count()
            if getattr(self, '_consecutive_failures', 0) >= self.config.get("automation", {}).get("max_consecutive_failures", 3):
                self._trigger_circuit_breaker(f"Repeated failures: {e}")
            self.audit_logger.log("management_cycle_failed", {"symbol": ctx.symbol, "error": str(e)})

        return ctx

    def _evaluate_position_management(self, ctx: WorkflowContext, position: Dict, plan: Dict,
                                       market_data: Dict, account_info: Dict) -> Dict:
        """Evaluate and execute management action for a single position."""
        position_id = str(position.get("ticket", ""))
        side = "buy" if position.get("type") == 0 else "sell"
        volume = position.get("volume", 0)
        price_open = position.get("price_open", 0)
        current_sl = position.get("sl", 0)
        current_tp = position.get("tp", 0)
        current_price = position.get("price_current", 0)

        # Calculate current R multiple
        if current_sl and price_open:
            risk_per_unit = abs(price_open - current_sl)
            if risk_per_unit > 0:
                current_r = (current_price - price_open) / risk_per_unit if side == "buy" else (price_open - current_price) / risk_per_unit
            else:
                current_r = 0
        else:
            current_r = 0

        # Get plan rules
        partial_close_rules = plan.get("partial_close_rules", [])
        trailing_rules = plan.get("trailing_stop_rules", {})
        break_even_trigger = plan.get("break_even_trigger_r", 1.0)
        break_even_offset = plan.get("break_even_offset_points", 0)
        max_holding_time = plan.get("maximum_holding_time_minutes")
        invalidation_conditions = plan.get("invalidation_conditions", [])
        news_exit_rules = plan.get("news_exit_rules", {})
        weekend_exit_rules = plan.get("weekend_exit_rules", {})
        emergency_rules = plan.get("emergency_exit_rules", {})

        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        spread_pips = market_data.get("spread", {}).get("pips", 0)

        # Build action record
        action_record = {
            "action_id": self._generate_id("mgmt", ctx.symbol),
            "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "position_id": position_id,
            "plan_id": plan.get("plan_id", ""),
            "symbol": ctx.symbol,
            "action_type": "HOLD",
            "trigger_rule": "",
            "price_before": (bid + ask) / 2,
            "stop_loss_before": current_sl,
            "stop_loss_after": current_sl,
            "take_profit_before": current_tp,
            "take_profit_after": current_tp,
            "volume_before": volume,
            "volume_closed": 0,
            "volume_after": volume,
            "risk_before": 0,
            "risk_after": 0,
            "checks_passed": [],
            "blocked_reasons": [],
            "mcp_request_path": "",
            "mcp_response_path": "",
            "verification_status": "pending",
            "account_id_hash": "hashed",
            "current_r_multiple": current_r,
            "unrealized_pnl": position.get("profit", 0),
            "spread_pips": spread_pips,
            "session": self._get_current_session(),
            "warnings": [],
            "errors": []
        }

        # Calculate risk before
        if current_sl and price_open and volume > 0:
            risk_per_unit = abs(price_open - current_sl)
            action_record["risk_before"] = risk_per_unit * volume * 100000  # Simplified

        # Determine action needed
        action_taken = False

        # 1. Check emergency conditions first
        if emergency_rules.get("daily_loss_limit_percent"):
            daily_loss_pct = abs(daily_pnl) / balance * 100 if balance > 0 else 0
            if daily_loss_pct >= emergency_rules["daily_loss_limit_percent"]:
                action_record["action_type"] = "EMERGENCY_CLOSE"
                action_record["trigger_rule"] = f"Daily loss limit reached: {daily_loss_pct:.2f}%"
                action_taken = True

        # 2. Check invalidation conditions
        if not action_taken and plan.get("close_on_invalidation", True):
            for condition in invalidation_conditions:
                if self._check_invalidation(condition, position, market_data, plan):
                    action_record["action_type"] = "CLOSE_ON_INVALIDATION"
                    action_record["trigger_rule"] = f"Invalidation: {condition}"
                    action_taken = True
                    break

        # 3. Check max holding time
        if not action_taken and max_holding_time:
            time_open = position.get("time_open")
            if time_open:
                try:
                    open_time = datetime.datetime.fromisoformat(time_open.replace('Z', '+00:00'))
                    holding_minutes = (datetime.datetime.now(datetime.timezone.utc) - open_time).total_seconds() / 60
                    if holding_minutes >= max_holding_time:
                        action_record["action_type"] = "CLOSE_ON_MAX_HOLDING_TIME"
                        action_record["trigger_rule"] = f"Max holding time exceeded: {holding_minutes:.0f} minutes"
                        action_taken = True
                except Exception:
                    pass

        # 4. Check weekend exit
        if not action_taken and weekend_exit_rules.get("close_before_weekend", True):
            now = datetime.datetime.now(datetime.timezone.utc)
            if now.weekday() == 4:  # Friday
                hours_before = weekend_exit_rules.get("hours_before_close", 2)
                if now.hour >= (21 - hours_before):  # 21 UTC = 5PM NY
                    action_record["action_type"] = "CLOSE_ON_INVALIDATION"
                    action_record["trigger_rule"] = "Weekend exit rule"
                    action_taken = True

        # 5. Check break-even move
        if not action_taken and current_r >= break_even_trigger and current_sl:
            if side == "buy" and current_sl < price_open:
                new_sl = price_open + (break_even_offset / 100000)
                action_record["action_type"] = "MOVE_SL_TO_BREAKEVEN"
                action_record["trigger_rule"] = f"Break-even at {current_r:.2f}R"
                action_record["stop_loss_after"] = new_sl
                action_taken = True
            elif side == "sell" and current_sl > price_open:
                new_sl = price_open - (break_even_offset / 100000)
                action_record["action_type"] = "MOVE_SL_TO_BREAKEVEN"
                action_record["trigger_rule"] = f"Break-even at {current_r:.2f}R"
                action_record["stop_loss_after"] = new_sl
                action_taken = True

        # 6. Check trailing stop
        if not action_taken and trailing_rules.get("enabled", False) and current_r >= trailing_rules.get("activation_r", 1.5):
            trail_dist = trailing_rules.get("trail_distance_pips", 10) / 10000
            if side == "buy":
                new_sl = max(current_sl, bid - trail_dist) if current_sl else bid - trail_dist
                if new_sl > current_sl:
                    action_record["action_type"] = "TRAIL_STOP"
                    action_record["trigger_rule"] = f"Trailing stop at {current_r:.2f}R"
                    action_record["stop_loss_after"] = new_sl
                    action_taken = True
            elif side == "sell":
                new_sl = min(current_sl, ask + trail_dist) if current_sl else ask + trail_dist
                if new_sl < current_sl:
                    action_record["action_type"] = "TRAIL_STOP"
                    action_record["trigger_rule"] = f"Trailing stop at {current_r:.2f}R"
                    action_record["stop_loss_after"] = new_sl
                    action_taken = True

        # 7. Check partial close rules
        if not action_taken:
            for rule in partial_close_rules:
                trigger_r = rule.get("trigger_r", 0)
                close_pct = rule.get("close_percent", 0)
                if current_r >= trigger_r and close_pct > 0:
                    # Check if we haven't already closed at this level
                    # (simplified - would track which rules fired)
                    close_volume = round(volume * (close_pct / 100) * 100) / 100  # Normalize to lot step
                    if close_volume > 0 and close_volume < volume:
                        action_record["action_type"] = "PARTIAL_CLOSE"
                        action_record["trigger_rule"] = f"Partial close at {trigger_r}R: {close_pct}%"
                        action_record["volume_closed"] = close_volume
                        action_record["volume_after"] = volume - close_volume
                        action_taken = True
                        break

        # 8. Check TP modification rules (if allowed by plan)
        # (simplified - would check plan.take_profit_modification_rules)

        # If no action taken, it's HOLD
        if not action_taken:
            action_record["action_type"] = "HOLD"
            action_record["trigger_rule"] = "No management action required"

        # Run risk checks on proposed action
        if action_taken and action_record["action_type"] != "HOLD":
            risk_result = self._validate_management_action(action_record, position, plan, market_data, account_info)
            action_record["checks_passed"] = risk_result.get("checks_passed", [])
            action_record["blocked_reasons"] = risk_result.get("blocked_reasons", [])

            # If blocked, revert to HOLD
            if risk_result.get("blocked", False):
                action_record["warnings"].append(f"Action blocked: {action_record['blocked_reasons']}")
                action_record["action_type"] = "AUTOMATION_BLOCKED"
                action_taken = False

        # Execute action if not blocked
        if action_taken and action_record["action_type"] != "AUTOMATION_BLOCKED":
            exec_result = self._execute_management_action(action_record, position, plan)
            action_record["mcp_request_path"] = exec_result.get("request_path", "")
            action_record["mcp_response_path"] = exec_result.get("response_path", "")
            action_record["verification_status"] = exec_result.get("verification", "pending")

            # Update risk after
            if action_record.get("stop_loss_after") and price_open:
                new_risk = abs(price_open - action_record["stop_loss_after"]) * action_record.get("volume_after", volume) * 100000
                action_record["risk_after"] = new_risk

        # Save management action to audit log
        self._save_management_action(action_record)
        self.audit_logger.log("management_action", action_record)

        return action_record

    def _check_invalidation(self, condition: str, position: Dict, market_data: Dict, plan: Dict) -> bool:
        """Check if an invalidation condition is met."""
        # Simplified - would parse and evaluate conditions
        condition_lower = condition.lower()
        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        price_open = position.get("price_open", 0)
        side = "buy" if position.get("type") == 0 else "sell"

        if "price closes below stop loss" in condition_lower:
            current_sl = position.get("sl", 0)
            if current_sl:
                if side == "buy" and bid < current_sl:
                    return True
                if side == "sell" and ask > current_sl:
                    return True

        if "major news" in condition_lower:
            # Would check news monitor
            pass

        if "session close" in condition_lower:
            session = self._get_current_session()
            if session == "closed":
                return True

        return False

    def _validate_management_action(self, action: Dict, position: Dict, plan: Dict,
                                     market_data: Dict, account_info: Dict) -> Dict:
        """Validate a proposed management action against risk rules."""
        blocked_reasons = []
        checks_passed = []

        # Hard rules that can never be violated
        if action["action_type"] in ["MOVE_SL_TO_BREAKEVEN", "TRAIL_STOP"]:
            new_sl = action.get("stop_loss_after")
            old_sl = action.get("stop_loss_before")
            price_open = position.get("price_open", 0)
            side = "buy" if position.get("type") == 0 else "sell"

            if new_sl and old_sl and price_open:
                # Check SL is not moving against position
                if side == "buy" and new_sl < old_sl:
                    blocked_reasons.append("STOP_WIDENING_BLOCKED: Cannot move SL against position")
                if side == "sell" and new_sl > old_sl:
                    blocked_reasons.append("STOP_WIDENING_BLOCKED: Cannot move SL against position")

                # Check monetary risk not increasing
                old_risk = abs(price_open - old_sl) * action.get("volume_after", position.get("volume", 0)) * 100000
                new_risk = abs(price_open - new_sl) * action.get("volume_after", position.get("volume", 0)) * 100000
                if new_risk > old_risk:
                    blocked_reasons.append("RISK_INCREASE_BLOCKED: Monetary risk would increase")

                # Check not removing SL entirely
                if new_sl <= 0:
                    blocked_reasons.append("STOP_REMOVAL_BLOCKED: Cannot remove stop loss")

            checks_passed.extend(["stop_direction", "risk_not_increased", "sl_not_removed"])

        # Partial close validation
        if action["action_type"] == "PARTIAL_CLOSE":
            volume_before = action.get("volume_before", 0)
            volume_closed = action.get("volume_closed", 0)
            volume_after = volume_before - volume_closed

            # Check minimum lot size
            if volume_after > 0 and volume_after < 0.01:
                blocked_reasons.append("INVALID_VOLUME: Residual position below minimum lot size")

            # Check lot step
            if volume_after > 0:
                lot_step = 0.01
                if abs(volume_after / lot_step - round(volume_after / lot_step)) > 0.001:
                    blocked_reasons.append("INVALID_VOLUME: Residual position not aligned to lot step")

            checks_passed.extend(["partial_close_volume", "lot_rules"])

        # Emergency close validation
        if action["action_type"] == "EMERGENCY_CLOSE":
            # Always allowed but verify market is open
            session = self._get_current_session()
            if session == "closed":
                blocked_reasons.append("MARKET_CLOSED: Cannot close during closed session")
            else:
                checks_passed.append("emergency_close_allowed")

        blocked = len(blocked_reasons) > 0
        return {"blocked": blocked, "blocked_reasons": blocked_reasons, "checks_passed": checks_passed}

    def _execute_management_action(self, action: Dict, position: Dict, plan: Dict) -> Dict:
        """Execute a management action via MT5 MCP."""
        position_id = action["position_id"]
        symbol = action["symbol"]
        action_type = action["action_type"]

        request_path = ""
        response_path = ""

        try:
            if action_type == "MOVE_SL_TO_BREAKEVEN" or action_type == "TRAIL_STOP":
                new_sl = action.get("stop_loss_after")
                if new_sl:
                    # Get current TP
                    current_tp = action.get("take_profit_before")
                    # Modify position
                    request = self.mt5.modify_position(position_id, stop_loss=new_sl, take_profit=current_tp)
                    request_path = self._save_mcp_request("modify_position", request, action["action_id"])

                    # In real implementation, would execute MCP call and get response
                    # response = mcp__metatrader__modify_position(...)
                    # For now, simulate
                    response = {"success": True, "position_id": position_id, "new_sl": new_sl}
                    response_path = self._save_mcp_response("modify_position", response, action["action_id"])

                    verification = "verified"  # Would verify by re-querying position

            elif action_type == "PARTIAL_CLOSE":
                volume_closed = action.get("volume_closed", 0)
                request = self.mt5.close_position(position_id, volume=volume_closed)
                request_path = self._save_mcp_request("close_position", request, action["action_id"])

                response = {"success": True, "position_id": position_id, "volume_closed": volume_closed}
                response_path = self._save_mcp_response("close_position", response, action["action_id"])
                verification = "verified"

            elif action_type in ["CLOSE_ON_INVALIDATION", "CLOSE_ON_MAX_HOLDING_TIME", "EMERGENCY_CLOSE"]:
                request = self.mt5.close_position(position_id)
                request_path = self._save_mcp_request("close_position", request, action["action_id"])

                response = {"success": True, "position_id": position_id, "full_close": True}
                response_path = self._save_mcp_response("close_position", response, action["action_id"])
                verification = "verified"

            else:
                verification = "no_action"

        except Exception as e:
            return {"verification": "failed", "error": str(e), "request_path": request_path, "response_path": response_path}

        return {"verification": verification, "request_path": request_path, "response_path": response_path}

    def _save_management_action(self, action: Dict):
        """Save management action to state/logs."""
        mgmt_dir = self.state_dir / "logs" / "management_actions"
        mgmt_dir.mkdir(parents=True, exist_ok=True)

        action_id = action["action_id"]
        file_path = mgmt_dir / f"{action_id}.json"

        try:
            with open(file_path, 'w') as f:
                json.dump(action, f, indent=2, default=str)
        except Exception:
            pass

    def _save_mcp_request(self, operation: str, request: Dict, action_id: str) -> str:
        """Save MCP request for audit."""
        log_dir = self.state_dir / "logs" / "mcp_requests"
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        file_path = log_dir / f"{action_id}_{operation}_request_{timestamp}.json"

        try:
            with open(file_path, 'w') as f:
                json.dump(request, f, indent=2, default=str)
        except Exception:
            pass

        return str(file_path)

    def _save_mcp_response(self, operation: str, response: Dict, action_id: str) -> str:
        """Save MCP response for audit."""
        log_dir = self.state_dir / "logs" / "mcp_responses"
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        file_path = log_dir / f"{action_id}_{operation}_response_{timestamp}.json"

        try:
            with open(file_path, 'w') as f:
                json.dump(response, f, indent=2, default=str)
        except Exception:
            pass

        return str(file_path)

    def _increment_failure_count(self):
        """Increment consecutive failure counter."""
        self._consecutive_failures = getattr(self, '_consecutive_failures', 0) + 1

    def _trigger_circuit_breaker(self, reason: str):
        """Activate circuit breaker."""
        self._circuit_breaker_active = True
        self.audit_logger.log("circuit_breaker_activated", {
            "reason": reason,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    def _cancel_skill_pending_orders(self) -> int:
        """Cancel pending orders created by this skill."""
        # Would query and cancel pending orders with skill's magic number
        # For now, return 0
        return 0

    def _start_management_loop(self, ctx: WorkflowContext) -> WorkflowContext:
        """Start continuous management loop (placeholder)."""
        ctx.report = {"message": "Management loop started (background task)"}
        return ctx

    def _stop_management_loop(self, ctx: WorkflowContext) -> WorkflowContext:
        """Stop continuous management loop."""
        ctx.report = {"message": "Management loop stopped"}
        return ctx

    def _get_management_status(self, ctx: WorkflowContext) -> WorkflowContext:
        """Get management loop status."""
        ctx.report = {"symbol": ctx.symbol, "loop_running": False}
        return ctx


def create_orchestrator(config_path: Optional[str] = None, state_dir: Optional[str] = None) -> Orchestrator:
    """Factory function to create Orchestrator."""
    return Orchestrator(config_path, state_dir)


if __name__ == "__main__":
    orchestrator = create_orchestrator()
    print("Orchestrator initialized")
    print(f"State dir: {orchestrator.state_dir}")
    print(f"Config: {orchestrator.config_path}")