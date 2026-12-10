#!/usr/bin/env python3
"""
Audit Logger
Comprehensive audit logging for all trading decisions and actions.
"""

import os
import json
import datetime
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Any


class AuditLogger:
    """Audit logger for trading operations."""

    def __init__(self, log_dir: str):
        """
        Initialize audit logger.

        Args:
            log_dir: Directory for audit logs
        """
        self.log_dir = Path(log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Log files
        self.decisions_log = self.log_dir / "decisions.jsonl"
        self.actions_log = self.log_dir / "actions.jsonl"
        self.errors_log = self.log_dir / "errors.jsonl"
        self.executions_log = self.log_dir / "executions.jsonl"

    def _write_log(self, path: Path, entry: Dict):
        """Write a log entry to JSONL file."""
        entry["logged_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            with open(path, 'a') as f:
                f.write(json.dumps(entry, default=str) + '\n')
        except Exception:
            pass  # Don't let logging failures break operations

    def _hash_account_id(self, account_id: Any) -> str:
        """Hash account ID for privacy."""
        return hashlib.sha256(str(account_id).encode()).hexdigest()[:16]

    def log(self, event_type: str, data: Dict):
        """
        Log a generic event.

        Args:
            event_type: Type of event
            data: Event data
        """
        entry = {
            "event_type": event_type,
            "data": data
        }
        self._write_log(self.actions_log, entry)

    def log_decision(self, decision_type: str, context: Dict, decision: str,
                     reasoning: str, confidence: float, metadata: Optional[Dict] = None):
        """
        Log a trading decision.

        Args:
            decision_type: Type of decision (analysis, plan, execute, manage, review)
            context: Market/context data
            decision: The decision made (TRADE, WAIT, NO_TRADE, etc.)
            reasoning: Reasoning for the decision
            confidence: Confidence score (0-1)
            metadata: Additional metadata
        """
        entry = {
            "decision_type": decision_type,
            "context": context,
            "decision": decision,
            "reasoning": reasoning,
            "confidence": confidence,
            "metadata": metadata or {}
        }
        self._write_log(self.decisions_log, entry)

    def log_action(self, action: str, symbol: str, details: Dict,
                   user_confirmed: bool = False, confirmation_phrase: Optional[str] = None):
        """
        Log an action taken.

        Args:
            action: Action type (create_report, create_plan, create_ticket, execute, modify, close)
            symbol: Trading symbol
            details: Action details
            user_confirmed: Whether user explicitly confirmed
            confirmation_phrase: Exact phrase user provided (if any)
        """
        entry = {
            "action": action,
            "symbol": symbol,
            "details": details,
            "user_confirmed": user_confirmed,
            "confirmation_phrase_provided": confirmation_phrase is not None
        }
        self._write_log(self.actions_log, entry)

    def log_execution(self, ticket: Dict, receipt: Optional[Dict] = None,
                      error: Optional[str] = None):
        """
        Log order execution attempt.

        Args:
            ticket: Order ticket that was attempted
            receipt: Execution receipt (if successful)
            error: Error message (if failed)
        """
        entry = {
            "ticket_id": ticket.get("ticket_id"),
            "symbol": ticket.get("symbol"),
            "side": ticket.get("side"),
            "volume": ticket.get("volume_lots"),
            "entry_price": ticket.get("entry_price"),
            "stop_loss": ticket.get("stop_loss"),
            "take_profit": ticket.get("take_profit"),
            "mode": "live" if ticket.get("live_execution_allowed") else "dry_run",
            "receipt": receipt,
            "error": error,
            "account_hash": ticket.get("account_id_hash")
        }
        self._write_log(self.executions_log, entry)

    def log_error(self, error_code: str, message: str, context: Dict,
                  severity: str = "error"):
        """
        Log an error.

        Args:
            error_code: Standard error code
            message: Error message
            context: Context where error occurred
            severity: error, warning, info
        """
        entry = {
            "error_code": error_code,
            "message": message,
            "context": context,
            "severity": severity
        }
        self._write_log(self.errors_log, entry)

    def log_risk_check(self, symbol: str, risk_result: Any, plan: Optional[Dict] = None):
        """
        Log risk check results.

        Args:
            symbol: Trading symbol
            risk_result: RiskGuardResult object
            plan: Trade plan that was checked
        """
        entry = {
            "symbol": symbol,
            "overall_result": risk_result.overall_result if hasattr(risk_result, 'overall_result') else str(risk_result),
            "blocked_reasons": risk_result.blocked_reasons if hasattr(risk_result, 'blocked_reasons') else [],
            "checks": [
                {
                    "check_name": c.check_name,
                    "result": c.result.value if hasattr(c.result, 'value') else str(c.result),
                    "details": c.details,
                    "is_blocking": c.is_blocking
                }
                for c in (risk_result.checks if hasattr(risk_result, 'checks') else [])
            ],
            "plan_id": plan.get("plan_id") if plan else None
        }
        self._write_log(self.decisions_log, {
            "decision_type": "risk_check",
            "context": {"symbol": symbol},
            "decision": risk_result.overall_result if hasattr(risk_result, 'overall_result') else "UNKNOWN",
            "reasoning": f"Risk check: {len([c for c in (risk_result.checks if hasattr(risk_result, 'checks') else []) if c.result == 'FAIL'])} failures",
            "confidence": 1.0 if risk_result.overall_result == "PASS" else 0.0,
            "metadata": entry
        })

    def get_recent_decisions(self, limit: int = 50) -> List[Dict]:
        """Get recent decisions."""
        return self._read_log(self.decisions_log, limit)

    def get_recent_actions(self, limit: int = 50) -> List[Dict]:
        """Get recent actions."""
        return self._read_log(self.actions_log, limit)

    def get_recent_errors(self, limit: int = 50) -> List[Dict]:
        """Get recent errors."""
        return self._read_log(self.errors_log, limit)

    def get_recent_executions(self, limit: int = 50) -> List[Dict]:
        """Get recent executions."""
        return self._read_log(self.executions_log, limit)

    def _read_log(self, path: Path, limit: int) -> List[Dict]:
        """Read last N lines from JSONL log."""
        if not path.exists():
            return []

        entries = []
        try:
            with open(path, 'r') as f:
                lines = f.readlines()
                for line in lines[-limit:]:
                    try:
                        entries.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        continue
        except Exception:
            pass
        return entries

    def get_audit_summary(self, symbol: Optional[str] = None,
                          hours: int = 24) -> Dict:
        """
        Get audit summary for a period.

        Args:
            symbol: Filter by symbol
            hours: Lookback hours

        Returns:
            Summary statistics
        """
        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)

        decisions = self.get_recent_decisions(1000)
        actions = self.get_recent_actions(1000)
        errors = self.get_recent_errors(1000)
        executions = self.get_recent_executions(1000)

        # Filter by time and symbol
        def filter_by_time_and_symbol(entries):
            filtered = []
            for e in entries:
                logged = e.get("logged_at_utc")
                if logged:
                    try:
                        log_time = datetime.datetime.fromisoformat(logged.replace('Z', '+00:00'))
                        if log_time < cutoff:
                            continue
                    except Exception:
                        pass

                if symbol:
                    # Check various symbol fields
                    entry_symbol = (e.get("symbol") or
                                   e.get("context", {}).get("symbol") or
                                   e.get("data", {}).get("symbol") or
                                   e.get("details", {}).get("symbol"))
                    if entry_symbol and entry_symbol.upper() != symbol.upper():
                        continue

                filtered.append(e)
            return filtered

        decisions = filter_by_time_and_symbol(decisions)
        actions = filter_by_time_and_symbol(actions)
        errors = filter_by_time_and_symbol(errors)
        executions = filter_by_time_and_symbol(executions)

        return {
            "period_hours": hours,
            "symbol_filter": symbol,
            "decisions_count": len(decisions),
            "actions_count": len(actions),
            "errors_count": len(errors),
            "executions_count": len(executions),
            "live_executions": len([e for e in executions if e.get("mode") == "live"]),
            "dry_run_executions": len([e for e in executions if e.get("mode") == "dry_run"]),
            "failed_executions": len([e for e in executions if e.get("error")]),
            "decision_types": list(set(d.get("decision_type") for d in decisions)),
            "action_types": list(set(a.get("action") for a in actions)),
            "error_codes": list(set(e.get("error_code") for e in errors))
        }


def create_audit_logger(log_dir: str) -> AuditLogger:
    """Factory function to create AuditLogger."""
    return AuditLogger(log_dir)


if __name__ == "__main__":
    logger = create_audit_logger("./state/logs")
    print("AuditLogger initialized")

    # Test logging
    logger.log_decision("analysis", {"symbol": "EURUSD"}, "TRADE", "Breakout setup", 0.75)
    logger.log_action("create_plan", "EURUSD", {"plan_id": "plan_123"}, user_confirmed=False)
    logger.log_error("PLAN_STALE", "Plan older than 30 minutes", {"symbol": "EURUSD"})

    summary = logger.get_audit_summary()
    print("Audit summary:", json.dumps(summary, indent=2))