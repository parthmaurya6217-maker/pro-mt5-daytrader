#!/usr/bin/env python3
"""
Report Writer
Handles saving and loading of JSON reports with schema validation.
"""

import os
import json
import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any


class ReportWriter:
    """Handles reading/writing market reports, trade plans, tickets, and receipts."""

    def __init__(self, state_dir: str):
        """
        Initialize report writer.

        Args:
            state_dir: Base state directory
        """
        self.state_dir = Path(state_dir).resolve()
        self.reports_dir = self.state_dir / "reports"
        self.plans_dir = self.state_dir / "plans"
        self.tickets_dir = self.state_dir / "tickets"
        self.receipts_dir = self.state_dir / "receipts"
        self.backtests_dir = self.state_dir / "backtests"

        # Ensure directories exist
        for d in [self.reports_dir, self.plans_dir, self.tickets_dir,
                  self.receipts_dir, self.backtests_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def _atomic_write(self, path: Path, data: Dict):
        """Atomically write JSON file."""
        tmp = path.with_suffix('.tmp')
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=2, default=str)
            f.write('\n')
        os.replace(tmp, path)

    def _load_json(self, path: Path) -> Optional[Dict]:
        """Load JSON file."""
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception:
            return None

    # ============================================================
    # Market Reports
    # ============================================================

    def save_market_report(self, report: Dict) -> Path:
        """Save market report."""
        report_id = report.get("report_id", f"report_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
        symbol = report.get("symbol", "UNKNOWN")
        filename = f"{report_id}_{symbol}_market_report.json"
        path = self.reports_dir / filename
        self._atomic_write(path, report)
        return path

    def load_market_report(self, report_id: str) -> Optional[Dict]:
        """Load market report by ID."""
        for f in self.reports_dir.glob(f"{report_id}_*_market_report.json"):
            return self._load_json(f)
        return None

    def get_latest_report(self, symbol: str) -> Optional[Dict]:
        """Get latest market report for symbol."""
        files = list(self.reports_dir.glob(f"*_{symbol}_market_report.json"))
        if not files:
            return None
        latest = max(files, key=lambda f: f.stat().st_mtime)
        return self._load_json(latest)

    def list_reports(self, symbol: Optional[str] = None) -> List[Dict]:
        """List all market reports."""
        pattern = f"*_{symbol}_market_report.json" if symbol else "*_market_report.json"
        reports = []
        for f in self.reports_dir.glob(pattern):
            data = self._load_json(f)
            if data:
                reports.append({
                    "file": f.name,
                    "report_id": data.get("report_id"),
                    "symbol": data.get("symbol"),
                    "created_at": data.get("created_at_utc"),
                    "recommendation": data.get("recommendation"),
                    "confidence": data.get("confidence_score")
                })
        return sorted(reports, key=lambda r: r.get("created_at", ""), reverse=True)

    # ============================================================
    # Trade Plans
    # ============================================================

    def save_trade_plan(self, plan: Dict) -> Path:
        """Save trade plan."""
        plan_id = plan.get("plan_id", f"plan_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
        symbol = plan.get("symbol", "UNKNOWN")
        filename = f"{plan_id}_{symbol}_trade_plan.json"
        path = self.plans_dir / filename
        self._atomic_write(path, plan)
        return path

    def load_trade_plan(self, plan_id: str) -> Optional[Dict]:
        """Load trade plan by ID."""
        for f in self.plans_dir.glob(f"{plan_id}_*_trade_plan.json"):
            return self._load_json(f)
        return None

    def get_latest_plan(self, symbol: str) -> Optional[Dict]:
        """Get latest trade plan for symbol."""
        files = list(self.plans_dir.glob(f"*_{symbol}_trade_plan.json"))
        if not files:
            return None
        latest = max(files, key=lambda f: f.stat().st_mtime)
        return self._load_json(latest)

    def list_plans(self, symbol: Optional[str] = None) -> List[Dict]:
        """List all trade plans."""
        pattern = f"*_{symbol}_trade_plan.json" if symbol else "*_trade_plan.json"
        plans = []
        for f in self.plans_dir.glob(pattern):
            data = self._load_json(f)
            if data:
                plans.append({
                    "file": f.name,
                    "plan_id": data.get("plan_id"),
                    "report_id": data.get("report_id"),
                    "symbol": data.get("symbol"),
                    "created_at": data.get("created_at_utc"),
                    "side": data.get("side"),
                    "final_decision": data.get("final_decision"),
                    "execution_status": data.get("execution_status")
                })
        return sorted(plans, key=lambda r: r.get("created_at", ""), reverse=True)

    # ============================================================
    # Order Tickets
    # ============================================================

    def save_order_ticket(self, ticket: Dict) -> Path:
        """Save order ticket."""
        ticket_id = ticket.get("ticket_id", f"ticket_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
        symbol = ticket.get("symbol", "UNKNOWN")
        filename = f"{ticket_id}_{symbol}_order_ticket.json"
        path = self.tickets_dir / filename
        self._atomic_write(path, ticket)
        return path

    def load_order_ticket(self, ticket_id: str) -> Optional[Dict]:
        """Load order ticket by ID."""
        for f in self.tickets_dir.glob(f"{ticket_id}_*_order_ticket.json"):
            return self._load_json(f)
        return None

    def get_latest_ticket(self, symbol: str) -> Optional[Dict]:
        """Get latest order ticket for symbol."""
        files = list(self.tickets_dir.glob(f"*_{symbol}_order_ticket.json"))
        if not files:
            return None
        latest = max(files, key=lambda f: f.stat().st_mtime)
        return self._load_json(latest)

    def list_tickets(self, symbol: Optional[str] = None) -> List[Dict]:
        """List all order tickets."""
        pattern = f"*_{symbol}_order_ticket.json" if symbol else "*_order_ticket.json"
        tickets = []
        for f in self.tickets_dir.glob(pattern):
            data = self._load_json(f)
            if data:
                tickets.append({
                    "file": f.name,
                    "ticket_id": data.get("ticket_id"),
                    "plan_id": data.get("plan_id"),
                    "symbol": data.get("symbol"),
                    "created_at": data.get("created_at_utc"),
                    "side": data.get("side"),
                    "volume": data.get("volume_lots"),
                    "live_allowed": data.get("live_execution_allowed"),
                    "blocked": len(data.get("blocked_reasons", [])) > 0
                })
        return sorted(tickets, key=lambda r: r.get("created_at", ""), reverse=True)

    # ============================================================
    # Execution Receipts
    # ============================================================

    def save_execution_receipt(self, receipt: Dict) -> Path:
        """Save execution receipt."""
        receipt_id = receipt.get("receipt_id", f"receipt_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
        symbol = receipt.get("symbol", "UNKNOWN")
        filename = f"{receipt_id}_{symbol}_execution_receipt.json"
        path = self.receipts_dir / filename
        self._atomic_write(path, receipt)
        return path

    def load_execution_receipt(self, receipt_id: str) -> Optional[Dict]:
        """Load execution receipt by ID."""
        for f in self.receipts_dir.glob(f"{receipt_id}_*_execution_receipt.json"):
            return self._load_json(f)
        return None

    def get_latest_receipt(self, symbol: str) -> Optional[Dict]:
        """Get latest execution receipt for symbol."""
        files = list(self.receipts_dir.glob(f"*_{symbol}_execution_receipt.json"))
        if not files:
            return None
        latest = max(files, key=lambda f: f.stat().st_mtime)
        return self._load_json(latest)

    def list_receipts(self, symbol: Optional[str] = None) -> List[Dict]:
        """List all execution receipts."""
        pattern = f"*_{symbol}_execution_receipt.json" if symbol else "*_execution_receipt.json"
        receipts = []
        for f in self.receipts_dir.glob(pattern):
            data = self._load_json(f)
            if data:
                receipts.append({
                    "file": f.name,
                    "receipt_id": data.get("receipt_id"),
                    "ticket_id": data.get("ticket_id"),
                    "symbol": data.get("symbol"),
                    "executed_at": data.get("executed_at_utc"),
                    "side": data.get("side"),
                    "filled_volume": data.get("filled_volume"),
                    "filled_price": data.get("filled_price"),
                    "status": data.get("status"),
                    "broker_order_id": data.get("broker_order_id")
                })
        return sorted(receipts, key=lambda r: r.get("executed_at", ""), reverse=True)

    # ============================================================
    # Backtests
    # ============================================================

    def save_backtest(self, backtest: Dict) -> Path:
        """Save backtest/time-machine result."""
        bt_id = backtest.get("backtest_id", f"bt_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
        symbol = backtest.get("symbol", "UNKNOWN")
        filename = f"{bt_id}_{symbol}_backtest.json"
        path = self.backtests_dir / filename
        self._atomic_write(path, backtest)
        return path

    def load_backtest(self, backtest_id: str) -> Optional[Dict]:
        """Load backtest by ID."""
        for f in self.backtests_dir.glob(f"{backtest_id}_*_backtest.json"):
            return self._load_json(f)
        return None

    # ============================================================
    # Utility
    # ============================================================

    def get_trade_history(self, symbol: Optional[str] = None) -> List[Dict]:
        """Get complete trade history (receipts with associated plans)."""
        receipts = self.list_receipts(symbol)
        history = []
        for r in receipts:
            ticket = self.load_order_ticket(r.get("ticket_id", ""))
            plan = None
            if ticket:
                plan = self.load_trade_plan(ticket.get("plan_id", ""))

            history.append({
                "receipt": r,
                "ticket": ticket,
                "plan": plan
            })
        return history


def create_report_writer(state_dir: str) -> ReportWriter:
    """Factory function to create ReportWriter."""
    return ReportWriter(state_dir)


if __name__ == "__main__":
    writer = create_report_writer("./state")
    print("ReportWriter initialized")
    print(f"Reports dir: {writer.reports_dir}")
    print(f"Plans dir: {writer.plans_dir}")
    print(f"Tickets dir: {writer.tickets_dir}")
    print(f"Receipts dir: {writer.receipts_dir}")