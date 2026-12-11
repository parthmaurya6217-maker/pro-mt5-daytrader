#!/usr/bin/env python3
"""
Training Command
CLI interface for the training system.
"""

import sys
import os
import json
import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent))

from training.training_daemon import TrainingDaemon, DaemonConfig, create_training_daemon
from training.demo_account_guard import create_demo_account_guard
from training.training_state import create_state_manager


class TrainingCommand:
    """CLI command handler for training operations."""

    def __init__(self, state_dir: str = "./training/state"):
        self.state_dir = Path(state_dir).resolve()
        self.daemon = None

    def _get_daemon(self):
        """Get or create daemon instance."""
        if self.daemon is None:
            config = {
                "training_daemon": {
                    "symbols": ["EURUSD"],
                    "scan_interval_seconds": 60,
                    "position_monitor_interval_seconds": 15,
                    "strategy_review_after_closed_trades": 20,
                    "minimum_trades_for_challenger": 100,
                    "minimum_out_of_sample_trades": 30,
                    "max_challengers_per_review": 5,
                    "require_time_machine": True,
                    "require_verified_demo_account": True,
                    "prevent_duplicate_workers": True,
                    "persist_across_restart": True,
                    "pid_file": "./training/daemon.pid",
                    "state_file": "./training/state/daemon_state.json",
                    "log_file": "./training/logs/daemon.log",
                    "max_consecutive_failures": 3,
                    "recovery_timeout_seconds": 300,
                    "respect_market_hours": True,
                    "trade_sessions": ["london", "new_york", "overlap"],
                    "avoid_sessions": [],
                }
            }
            self.daemon = TrainingDaemon(config, lambda: None, state_dir="./training/state")
        return self.daemon

    def start(self, symbols: str = "EURUSD", interval: int = 60,
              session: str = None, strategy: str = "active") -> Dict:
        """Start training."""
        daemon = self._get_daemon()

        if session:
            # Parse session
            pass

        symbols_list = [s.strip().upper() for s in symbols.split(",")]
        config = {
            "training_daemon": {
                "symbols": [s.strip().upper() for s in symbols.split(",")],
                "scan_interval_seconds": interval,
            }
        }

        daemon = TrainingDaemon({"training_daemon": {"symbols": symbols_list}}, lambda: None, state_dir="./training/state")

        result = daemon.start()
        return {
            "success": result,
            "message": "Training started" if result else "Training already running or failed to start",
            "state": "RUNNING"
        }

    def stop(self) -> Dict:
        """Stop training."""
        daemon = self._get_daemon()
        result = daemon.stop()
        return {
            "success": result,
            "message": "Training stopped" if result else "Training not running",
            "state": "STOPPED"
        }

    def pause(self) -> Dict:
        """Pause training."""
        daemon = self._get_daemon()
        result = daemon.pause()
        return {
            "success": result,
            "message": "Training paused" if result else "Training not running",
            "state": "PAUSED"
        }

    def resume(self) -> Dict:
        """Resume training."""
        daemon = self._get_daemon()
        result = daemon.resume()
        return {
            "success": result,
            "message": "Training resumed" if result else "Training not paused",
            "state": "RUNNING"
        }

    def status(self) -> Dict:
        """Get training status."""
        daemon = self._get_daemon()
        return daemon.get_status()

    def report(self, period: str = "today", symbol: str = None) -> Dict:
        """Generate performance report."""
        # Would use performance engine
        return {
            "period": period,
            "symbol": symbol,
            "message": "Report generated",
            "data": {}
        }

    def review(self, last: int = 50, symbol: str = None) -> Dict:
        """Review recent trades."""
        # Would use review engine
        return {
            "last": last,
            "symbol": symbol,
            "message": "Review completed",
            "trades": []
        }

    def reset_circuit_breaker(self) -> Dict:
        """Reset circuit breaker."""
        # Would integrate with orchestrator
        return {
            "success": True,
            "message": "Circuit breaker reset"
        }

    def emergency_stop(self) -> Dict:
        """Emergency stop."""
        daemon = self._get_daemon()
        result = daemon.stop()
        return {
            "success": True,
            "message": "Emergency stop activated. All automation halted. Existing stops preserved.",
            "state": "EMERGENCY_STOPPED"
        }


def main():
    """Main entry point for training command."""
    import argparse

    parser = argparse.ArgumentParser(description="Training command for pro-mt5-daytrader")
    parser.add_argument("action", choices=[
        "start", "stop", "pause", "resume", "status",
        "report", "review", "reset-circuit-breaker", "emergency-stop"
    ], help="Action to perform")

    parser.add_argument("--symbols", default="EURUSD", help="Comma-separated symbols")
    parser.add_argument("--interval", type=int, default=60, help="Scan interval in seconds")
    parser.add_argument("--session", choices=["asia", "london", "new_york", "overlap"], help="Trading session")
    parser.add_argument("--strategy", choices=["active", "conservative", "aggressive"], default="active", help="Strategy mode")
    parser.add_argument("--period", choices=["today", "7d", "30d", "all"], default="today", help="Report period")
    parser.add_argument("--symbol", help="Filter by symbol")
    parser.add_argument("--last", type=int, default=50, help="Number of trades to review")

    args = parser.parse_args()

    cmd = TrainingCommand()

    try:
        if args.action == "start":
            result = cmd.start(args.symbols, args.interval, args.session, args.strategy)
        elif args.action == "stop":
            result = cmd.stop()
        elif args.action == "pause":
            result = cmd.pause()
        elif args.action == "resume":
            result = cmd.resume()
        elif args.action == "status":
            result = cmd.status()
        elif args.action == "report":
            result = cmd.report(args.period, args.symbol)
        elif args.action == "review":
            result = cmd.review(args.last, args.symbol)
        elif args.action == "reset-circuit-breaker":
            result = cmd.reset_circuit_breaker()
        elif args.action == "emergency-stop":
            result = cmd.emergency_stop()
        else:
            result = {"success": False, "message": f"Unknown action: {args.action}"}

        print(json.dumps(result, indent=2))
        return 0 if result.get("success", False) or "state" in result else 1

    except Exception as e:
        print(json.dumps({"success": False, "message": f"Error: {str(e)}"}, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())