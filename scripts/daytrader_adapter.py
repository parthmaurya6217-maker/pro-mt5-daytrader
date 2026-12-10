#!/usr/bin/env python3
"""
Day Trader Skill Adapter
Wraps the existing day-trader-skill modules for use in pro-mt5-daytrader.
Provides unified interface to: scanner, news, entry, exit, timemachine, budget, risk, alerts.
"""

import os
import sys
import json
import subprocess
import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Union


class DayTraderAdapter:
    """Adapter for day-trader-skill modules."""

    def __init__(self, skill_root: Optional[str] = None, trader_dir: Optional[str] = None):
        """
        Initialize adapter.

        Args:
            skill_root: Path to day-trader-skill installation
            trader_dir: Path to trader/ working directory (default: ./trader)
        """
        # Find day-trader-skill root
        self.skill_root = skill_root or self._find_skill_root()
        self.trader_dir = Path(trader_dir or "./trader").resolve()
        self.trader_dir.mkdir(parents=True, exist_ok=True)

        # Module paths
        self.modules = {
            "scanner": self.skill_root / "trader-scanner" / "scan.py",
            "news": self.skill_root / "trader-news" / "news.py",
            "entry": self.skill_root / "trader-entry" / "entry.py",
            "exit": self.skill_root / "trader-exit" / "exit.py",
            "timemachine": self.skill_root / "trader-timemachine" / "timemachine.py",
            "budget": self.skill_root / "trader-budget" / "size.py",
            "risk": self.skill_root / "trader-risk" / "check.py",
            "alerts": self.skill_root / "trader-alerts" / "alerts.py",
            "broker": self.skill_root / "trader-broker" / "ticket.py",
        }

        # Verify critical modules exist
        self._verify_modules()

    def _find_skill_root(self) -> Path:
        """Find day-trader-skill installation directory."""
        # Check common locations
        candidates = [
            Path.home() / ".claude" / "plugins" / "cache" / "day-trader-skill" / "day-trader-skill" / "2.0.0",
            Path.home() / ".claude" / "skills" / "day-trader-skill",
            Path.cwd() / ".claude" / "skills" / "day-trader-skill",
            Path("/c/Users/parth/.claude/plugins/cache/day-trader-skill/day-trader-skill/2.0.0"),
        ]

        for candidate in candidates:
            if candidate.exists() and (candidate / "trader-scanner" / "scan.py").exists():
                return candidate

        raise FileNotFoundError(
            "day-trader-skill not found. Install with: "
            "/plugin marketplace add Jakeschincariol/day-trader-skill"
        )

    def _verify_modules(self):
        """Verify critical modules exist."""
        critical = ["scanner", "news", "entry", "exit", "timemachine", "budget", "risk"]
        missing = []
        for name in critical:
            if not self.modules[name].exists():
                missing.append(name)

        if missing:
            raise FileNotFoundError(f"Critical day-trader-skill modules missing: {missing}")

    def _run_module(self, module: str, args: List[str], cwd: Optional[Path] = None) -> Dict[str, Any]:
        """Run a day-trader-skill module and return parsed output."""
        script = self.modules[module]
        cwd = cwd or self.trader_dir

        cmd = [sys.executable, str(script)] + args

        try:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=120
            )

            # Try to parse JSON output
            stdout = result.stdout.strip()
            stderr = result.stderr.strip()

            output = {
                "success": result.returncode == 0,
                "returncode": result.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "command": " ".join(cmd)
            }

            if stdout:
                try:
                    output["json"] = json.loads(stdout)
                except json.JSONDecodeError:
                    output["json"] = None

            return output

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": f"Module {module} timed out after 120 seconds",
                "command": " ".join(cmd)
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "command": " ".join(cmd)
            }

    # ============================================================
    # Scanner (Chart Scanner)
    # ============================================================

    def run_chart_scan(self, symbol: str, asset_class: str = "forex",
                       timeframes: List[str] = None, mode: str = "daily") -> Dict[str, Any]:
        """
        Run chart scanner for a symbol.

        Args:
            symbol: Trading symbol (e.g., EURUSD)
            asset_class: Asset class (forex, index, commodity, crypto)
            timeframes: Timeframes to scan
            mode: Scan mode (universe, daily, orb)

        Returns:
            Scan results with watchlist
        """
        # For forex, we use a custom approach since day-trader-skill is US equity focused
        # This adapter provides a unified interface; for forex we use MT5 data directly
        if asset_class == "forex":
            return self._scan_forex_symbol(symbol, timeframes)

        # For equities, use the actual scanner
        args = [mode]
        if mode == "orb":
            args.extend(["--symbols", symbol])
        else:
            args.extend(["--symbols", symbol])

        return self._run_module("scanner", args)

    def _scan_forex_symbol(self, symbol: str, timeframes: List[str] = None) -> Dict[str, Any]:
        """Scan a forex symbol using MT5 data (placeholder for MT5 integration)."""
        # This would integrate with MT5 MCP to get multi-timeframe data
        # For now, return a structure compatible with the rest of the workflow
        return {
            "success": True,
            "symbol": symbol,
            "asset_class": "forex",
            "mode": "forex_scan",
            "data_source": "mt5_mcp",
            "watchlist": [{
                "symbol": symbol,
                "setup": "forex_analysis",
                "timeframes": timeframes or ["D1", "H4", "H1", "M15", "M5"]
            }]
        }

    # ============================================================
    # News Monitor
    # ============================================================

    def run_news_monitor(self, symbol: str, asset_class: str = "forex",
                         hours: int = 12, include_sec: bool = True) -> Dict[str, Any]:
        """
        Run news monitor for a symbol.

        Args:
            symbol: Trading symbol
            asset_class: Asset class
            hours: Hours of news to fetch
            include_sec: Include SEC filings (equities only)

        Returns:
            News items with impact tags
        """
        if asset_class == "forex":
            # For forex, we'd use forex-specific news sources
            # This is a placeholder - real implementation would call forex news APIs
            return {
                "success": True,
                "symbol": symbol,
                "asset_class": "forex",
                "news": [],
                "note": "Forex news monitoring requires integration with forex news sources (ForexFactory, Investing.com, DailyFX)"
            }

        # For equities, use the actual news monitor
        args = ["--tickers", symbol, "--hours", str(hours)]
        if not include_sec:
            args.append("--no-sec")

        return self._run_module("news", args)

    # ============================================================
    # Entry Timer
    # ============================================================

    def run_entry_timer(self, symbol: str, setup: str = "orb",
                        interval: str = "5m", level: Optional[float] = None,
                        write: bool = True) -> Dict[str, Any]:
        """
        Run entry timer for a symbol.

        Args:
            symbol: Trading symbol
            setup: Setup type (orb, level)
            interval: Bar interval (1m, 5m)
            level: Price level for level setup
            write: Write entry.json

        Returns:
            Entry signal (waiting/triggered/expired)
        """
        args = ["check", symbol, "--setup", setup, "--interval", interval]

        if level:
            args.extend(["--level", str(level)])

        if write:
            args.append("--write")

        return self._run_module("entry", args)

    # ============================================================
    # Exit Planner
    # ============================================================

    def run_exit_planner(self, stop: str = "or-mid", target: str = "2R",
                         symbol: Optional[str] = None, entry: Optional[float] = None,
                         or_high: Optional[float] = None, or_low: Optional[float] = None,
                         flat_by: str = "15:55", write: bool = True) -> Dict[str, Any]:
        """
        Run exit planner to create trade plan.

        Args:
            stop: Stop type (or-mid, or-low, price:X, pct:X, atr:K)
            target: Target type (1R, 2R, price:X)
            symbol: Symbol (if not using entry.json)
            entry: Entry price (if not using entry.json)
            or_high: Opening range high
            or_low: Opening range low
            flat_by: Flat by time (NY time)
            write: Write plan.json

        Returns:
            Trade plan with stop, target, risk/reward
        """
        args = ["plan", "--stop", stop, "--target", target, "--flat-by", flat_by]

        if symbol:
            args.extend(["--symbol", symbol])
        if entry:
            args.extend(["--entry", str(entry)])
        if or_high:
            args.extend(["--or-high", str(or_high)])
        if or_low:
            args.extend(["--or-low", str(or_low)])
        if write:
            args.append("--write")

        return self._run_module("exit", args)

    # ============================================================
    # Time Machine
    # ============================================================

    def run_time_machine(self, plan_path: Optional[str] = None,
                         symbol: Optional[str] = None, date: Optional[str] = None,
                         entry: Optional[float] = None, stop: Optional[float] = None,
                         target: Optional[float] = None, entry_time: Optional[str] = None,
                         until: str = "15:55", replays: int = 10000, seed: int = 19,
                         write: bool = True) -> Dict[str, Any]:
        """
        Run time machine backtest/replay.

        Args:
            plan_path: Path to plan.json
            symbol: Symbol (if not using plan.json)
            date: Trade date
            entry: Entry price
            stop: Stop loss price
            target: Take profit price
            entry_time: Entry time (e.g., "10:15 AM")
            until: End time for replays
            replays: Number of Monte Carlo replays
            seed: Random seed
            write: Write timemachine.json

        Returns:
            Backtest results with odds, average R, verdict
        """
        args = ["run", "--until", until, "--replays", str(replays), "--seed", str(seed)]

        if plan_path:
            args.insert(1, plan_path)
        else:
            if symbol:
                args.extend(["--symbol", symbol])
            if date:
                args.extend(["--date", date])
            if entry:
                args.extend(["--entry", str(entry)])
            if stop:
                args.extend(["--stop", str(stop)])
            if target:
                args.extend(["--target", str(target)])
            if entry_time:
                args.extend(["--entry-time", entry_time])

        if write:
            args.append("--write")

        return self._run_module("timemachine", args)

    # ============================================================
    # Budget Manager
    # ============================================================

    def run_budget_manager(self, plan_path: str = "trader/plan.json",
                           config_path: str = "trader/config.json",
                           budget: Optional[float] = None,
                           limit: Optional[float] = None,
                           write: bool = True) -> Dict[str, Any]:
        """
        Run budget manager to size position.

        Args:
            plan_path: Path to plan.json
            config_path: Path to config.json
            budget: Override budget
            limit: Limit order price (None for market)
            write: Write orders.json

        Returns:
            Position sizing with lot size, risk, reward:risk
        """
        args = ["--plan", plan_path, "--config", config_path]

        if budget:
            args.extend(["--budget", str(budget)])

        if limit is not None:
            if limit == "plan":
                args.append("--limit")
            else:
                args.extend(["--limit", str(limit)])

        if write:
            args.append("--write")

        return self._run_module("budget", args)

    # ============================================================
    # Risk Manager
    # ============================================================

    def run_risk_manager(self, orders_path: str = "trader/orders.json",
                         config_path: str = "trader/config.json",
                         portfolio_path: str = "trader/portfolio.json",
                         prices_path: str = "trader/prices.json",
                         state_path: str = "trader/state/broker.json",
                         no_write: bool = False) -> Dict[str, Any]:
        """
        Run risk manager to validate orders.

        Args:
            orders_path: Path to orders.json
            config_path: Path to config.json
            portfolio_path: Path to portfolio.json
            prices_path: Path to prices.json
            state_path: Path to broker state
            no_write: Don't write risk verdicts

        Returns:
            Risk check results (PASS/BLOCK per order)
        """
        args = [
            "--orders", orders_path,
            "--config", config_path,
            "--portfolio", portfolio_path,
            "--prices", prices_path,
            "--state", state_path
        ]

        if no_write:
            args.append("--no-write")

        return self._run_module("risk", args)

    # ============================================================
    # Price Alerts
    # ============================================================

    def run_alerts(self, symbol: str, plan_path: str = "trader/plan.json",
                   action: str = "add") -> Dict[str, Any]:
        """
        Run price alerts for a symbol.

        Args:
            symbol: Trading symbol
            plan_path: Path to plan.json
            action: Action (add, check, quote)

        Returns:
            Alert configuration or check results
        """
        if action == "add":
            args = ["add", "--from-plan"]
        elif action == "check":
            args = ["check"]
        elif action == "quote":
            args = ["quote", symbol, "--write"]
        else:
            raise ValueError(f"Unknown alert action: {action}")

        return self._run_module("alerts", args)


def create_adapter(skill_root: Optional[str] = None, trader_dir: Optional[str] = None) -> DayTraderAdapter:
    """Factory function to create DayTraderAdapter."""
    return DayTraderAdapter(skill_root, trader_dir)


if __name__ == "__main__":
    # Test the adapter
    adapter = create_adapter()
    print("DayTraderAdapter initialized successfully")
    print(f"Skill root: {adapter.skill_root}")
    print(f"Trader dir: {adapter.trader_dir}")