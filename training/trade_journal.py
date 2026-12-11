#!/usr/bin/env python3
"""
Trade Journal
Complete record keeping for all training activities.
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


class TradeOutcome(Enum):
    WIN = "win"
    LOSS = "loss"
    BREAKEVEN = "breakeven"


@dataclass
class CompletedTrade:
    """A completed trade with full lifecycle data."""
    trade_id: str
    training_run_id: str
    cycle_id: str
    symbol: str
    side: str
    plan_id: str
    report_id: str
    ticket_id: str
    receipt_id: str

    # Planned
    planned_entry: float
    planned_sl: float
    planned_tp: float
    planned_volume: float
    planned_risk: float
    planned_reward: float
    planned_rr: float

    # Actual
    actual_entry: float
    actual_sl: float
    actual_tp: float
    actual_volume: float
    actual_exit_price: float
    exit_reason: str  # TP, SL, INVALIDATION, MAX_TIME, EMERGENCY, MANUAL

    # Results
    realized_pnl: float
    realized_r: float
    max_favourable_excursion: float
    max_adverse_excursion: float
    outcome: str  # win, loss, breakeven

    # Timing
    entry_time_utc: str
    exit_time_utc: str
    holding_time_minutes: float

    # Execution quality
    entry_slippage_pips: float
    exit_slippage_pips: float
    spread_at_entry: float
    spread_at_exit: float
    commission: float
    swap: float

    # Management
    management_actions: List[Dict] = field(default_factory=list)
    partial_closes: List[Dict] = field(default_factory=list)
    sl_moves: List[Dict] = field(default_factory=list)
    tp_moves: List[Dict] = field(default_factory=list)

    # Review
    reviewed: bool = False
    review_id: Optional[str] = None
    mistake_classification: Optional[str] = None
    review_notes: str = ""


@dataclass
class MarketSnapshot:
    """Market state at decision time."""
    snapshot_id: str
    symbol: str
    timestamp_utc: str
    bid: float
    ask: float
    mid: float
    spread_pips: float
    session: str
    market_status: str
    d1_trend: str
    h4_trend: str
    h1_structure: str
    m15_structure: str
    support_levels: List[Dict]
    resistance_levels: List[Dict]
    liquidity_zones: List[Dict]
    volatility: Dict
    news_risk: Dict
    macro_context: Dict
    correlation_context: Dict


class TradeJournal:
    """
    Complete trade journal for training system.
    Records every decision, action, and outcome.
    """

    def __init__(self, state_dir: str = "./training/state", log_dir: str = "./training/logs"):
        self.state_dir = Path(state_dir).resolve()
        self.log_dir = Path(log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # SQLite database for journal
        self.db_path = Path("./training/state/trading_journal.db").resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize journal database."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS completed_trades (
                    trade_id TEXT PRIMARY KEY,
                    training_run_id TEXT,
                    cycle_id TEXT,
                    symbol TEXT,
                    side TEXT,
                    plan_id TEXT,
                    report_id TEXT,
                    ticket_id TEXT,
                    receipt_id TEXT,

                    planned_entry REAL,
                    planned_sl REAL,
                    planned_tp REAL,
                    planned_volume REAL,
                    planned_risk REAL,
                    planned_reward REAL,
                    planned_rr REAL,

                    actual_entry REAL,
                    actual_sl REAL,
                    actual_tp REAL,
                    actual_volume REAL,
                    actual_exit_price REAL,
                    exit_reason TEXT,

                    realized_pnl REAL,
                    realized_r REAL,
                    max_favourable_excursion REAL,
                    max_adverse_excursion REAL,
                    outcome TEXT,

                    entry_time_utc TEXT,
                    exit_time_utc TEXT,
                    holding_time_minutes REAL,

                    entry_slippage_pips REAL,
                    exit_slippage_pips REAL,
                    spread_at_entry REAL,
                    spread_at_exit REAL,
                    commission REAL,
                    swap REAL,

                    management_actions TEXT,
                    partial_closes TEXT,
                    sl_moves TEXT,
                    tp_moves TEXT,

                    reviewed INTEGER DEFAULT 0,
                    review_id TEXT,
                    mistake_classification TEXT,
                    review_notes TEXT,

                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS market_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    trade_id TEXT,
                    symbol TEXT,
                    timestamp_utc TEXT,
                    bid REAL,
                    ask REAL,
                    mid REAL,
                    spread_pips REAL,
                    session TEXT,
                    market_status TEXT,
                    d1_trend TEXT,
                    h4_trend TEXT,
                    h1_structure TEXT,
                    m15_structure TEXT,
                    support_levels TEXT,
                    resistance_levels TEXT,
                    liquidity_zones TEXT,
                    volatility TEXT,
                    news_risk TEXT,
                    macro_context TEXT,
                    correlation_context TEXT,
                    raw_data TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS management_logs (
                    log_id TEXT PRIMARY KEY,
                    trade_id TEXT,
                    action_type TEXT,
                    trigger_rule TEXT,
                    price_before REAL,
                    stop_loss_before REAL,
                    stop_loss_after REAL,
                    take_profit_before REAL,
                    take_profit_after REAL,
                    volume_before REAL,
                    volume_closed REAL,
                    volume_after REAL,
                    risk_before REAL,
                    risk_after REAL,
                    checks_passed TEXT,
                    blocked_reasons TEXT,
                    mcp_request_path TEXT,
                    mcp_response_path TEXT,
                    verification_status TEXT,
                    account_id_hash TEXT,
                    current_r_multiple REAL,
                    unrealized_pnl REAL,
                    spread_pips REAL,
                    session TEXT,
                    warnings TEXT,
                    errors TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (trade_id) REFERENCES completed_trades(trade_id)
                );

                CREATE INDEX IF NOT EXISTS idx_trades_symbol ON completed_trades(symbol);
                CREATE INDEX IF NOT EXISTS idx_trades_run ON completed_trades(training_run_id);
                CREATE INDEX IF NOT EXISTS idx_trades_cycle ON completed_trades(cycle_id);
                CREATE INDEX IF NOT EXISTS idx_snapshots_trade ON market_snapshots(trade_id);
                CREATE INDEX IF NOT EXISTS idx_mgmt_trade ON management_logs(trade_id);
            """)

    def record_completed_trade(self, trade: Dict) -> str:
        """Record a completed trade."""
        import sqlite3
        trade_id = trade.get("trade_id", f"trade_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO completed_trades (
                    trade_id, training_run_id, cycle_id, symbol, side,
                    plan_id, report_id, ticket_id, receipt_id,
                    planned_entry, planned_sl, planned_tp, planned_volume,
                    planned_risk, planned_reward, planned_rr,
                    actual_entry, actual_sl, actual_tp, actual_volume,
                    actual_exit_price, exit_reason,
                    realized_pnl, realized_r, max_favourable_excursion,
                    max_adverse_excursion, outcome,
                    entry_time_utc, exit_time_utc, holding_time_minutes,
                    entry_slippage_pips, exit_slippage_pips,
                    spread_at_entry, spread_at_exit, commission, swap,
                    management_actions, partial_closes, sl_moves, tp_moves,
                    outcome, reviewed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade.get("trade_id"),
                trade.get("training_run_id"),
                trade.get("cycle_id"),
                trade.get("symbol"),
                trade.get("side"),
                trade.get("plan_id"),
                trade.get("report_id"),
                trade.get("ticket_id"),
                trade.get("receipt_id"),
                trade.get("planned_entry"),
                trade.get("planned_sl"),
                trade.get("planned_tp"),
                trade.get("planned_volume"),
                trade.get("planned_risk"),
                trade.get("planned_reward"),
                trade.get("planned_rr"),
                trade.get("actual_entry"),
                trade.get("actual_sl"),
                trade.get("actual_tp"),
                trade.get("actual_volume"),
                trade.get("actual_exit_price"),
                trade.get("exit_reason"),
                trade.get("realized_pnl"),
                trade.get("realized_r"),
                trade.get("max_favourable_excursion"),
                trade.get("max_adverse_excursion"),
                trade.get("outcome"),
                trade.get("entry_time_utc"),
                trade.get("exit_time_utc"),
                trade.get("holding_time_minutes"),
                trade.get("entry_slippage_pips"),
                trade.get("exit_slippage_pips"),
                trade.get("spread_at_entry"),
                trade.get("spread_at_exit"),
                trade.get("commission"),
                trade.get("swap"),
                json.dumps(trade.get("management_actions", [])),
                json.dumps(trade.get("partial_closes", [])),
                json.dumps(trade.get("sl_moves", [])),
                json.dumps(trade.get("tp_moves", [])),
                trade.get("outcome"),
                trade.get("reviewed", 0)
            ))

        return trade_id

    def record_market_snapshot(self, trade_id: str, snapshot: Dict) -> str:
        """Record market snapshot at decision time."""
        import sqlite3
        snapshot_id = snapshot.get("snapshot_id", f"snap_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO market_snapshots (
                    snapshot_id, trade_id, symbol, timestamp_utc,
                    bid, ask, mid, spread_pips, session, market_status,
                    d1_trend, h4_trend, h1_structure, m15_structure,
                    support_levels, resistance_levels, liquidity_zones,
                    volatility, news_risk, macro_context, correlation_context, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                snapshot.get("snapshot_id"),
                trade_id,
                snapshot.get("symbol"),
                snapshot.get("timestamp_utc"),
                snapshot.get("bid"),
                snapshot.get("ask"),
                snapshot.get("mid"),
                snapshot.get("spread_pips"),
                snapshot.get("session"),
                snapshot.get("market_status"),
                snapshot.get("d1_trend"),
                snapshot.get("h4_trend"),
                snapshot.get("h1_structure"),
                snapshot.get("m15_structure"),
                json.dumps(snapshot.get("support_levels", [])),
                json.dumps(snapshot.get("resistance_levels", [])),
                json.dumps(snapshot.get("liquidity_zones", [])),
                json.dumps(snapshot.get("volatility", {})),
                json.dumps(snapshot.get("news_risk", {})),
                json.dumps(snapshot.get("macro_context", {})),
                json.dumps(snapshot.get("correlation_context", {})),
                json.dumps(snapshot.get("raw_data", {}))
            ))

        return snapshot_id

    def record_management_action(self, trade_id: str, action: Dict) -> str:
        """Record a management action."""
        import sqlite3
        log_id = action.get("action_id", f"mgmt_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO management_logs (
                    log_id, trade_id, action_type, trigger_rule,
                    price_before, stop_loss_before, stop_loss_after,
                    take_profit_before, take_profit_after,
                    volume_before, volume_closed, volume_after,
                    risk_before, risk_after,
                    checks_passed, blocked_reasons,
                    mcp_request_path, mcp_response_path,
                    verification_status, account_id_hash,
                    current_r_multiple, unrealized_pnl,
                    spread_pips, session,
                    warnings, errors
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                action.get("action_id"),
                trade_id,
                action.get("action_type"),
                action.get("trigger_rule"),
                action.get("price_before"),
                action.get("stop_loss_before"),
                action.get("stop_loss_after"),
                action.get("take_profit_before"),
                action.get("take_profit_after"),
                action.get("volume_before"),
                action.get("volume_closed"),
                action.get("volume_after"),
                action.get("risk_before"),
                action.get("risk_after"),
                json.dumps(action.get("checks_passed", [])),
                json.dumps(action.get("blocked_reasons", [])),
                action.get("mcp_request_path"),
                action.get("mcp_response_path"),
                action.get("verification_status"),
                action.get("account_id_hash"),
                action.get("current_r_multiple"),
                action.get("unrealized_pnl"),
                action.get("spread_pips"),
                action.get("session"),
                json.dumps(action.get("warnings", [])),
                json.dumps(action.get("errors", []))
            ))

        return log_id

    def get_trade(self, trade_id: str) -> Optional[Dict]:
        """Get a completed trade by ID."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM completed_trades WHERE trade_id = ?", (trade_id,)
            ).fetchone()

            if row:
                return dict(row)
            return None

    def get_trades_for_run(self, run_id: str) -> List[Dict]:
        """Get all trades for a training run."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM completed_trades WHERE training_run_id = ? ORDER BY entry_time_utc",
                (run_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def get_trades_by_symbol(self, symbol: str, limit: int = 100) -> List[Dict]:
        """Get recent trades for a symbol."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM completed_trades WHERE symbol = ? ORDER BY entry_time_utc DESC LIMIT ?",
                (symbol, limit)
            ).fetchall()
            return [dict(row) for row in rows]

    def get_performance_stats(self, run_id: str = None, symbol: str = None,
                               start_date: str = None, end_date: str = None) -> Dict:
        """Get performance statistics."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            where_clauses = []
            params = []

            if run_id:
                where_clauses.append("training_run_id = ?")
                params.append(run_id)
            if symbol:
                where_clauses.append("symbol = ?")
                params.append(symbol)
            if start_date:
                where_clauses.append("entry_time_utc >= ?")
                params.append(start_date)
            if end_date:
                where_clauses.append("entry_time_utc <= ?")
                params.append(end_date)

            where_clause = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

            query = f"""
                SELECT
                    COUNT(*) as total_trades,
                    SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) as wins,
                    SUM(CASE WHEN outcome = 'loss' THEN 1 ELSE 0 END) as losses,
                    SUM(realized_pnl) as total_pnl,
                    AVG(realized_r) as avg_r,
                    AVG(realized_pnl) as avg_pnl,
                    MAX(realized_pnl) as max_win,
                    MIN(realized_pnl) as max_loss,
                    AVG(holding_time_minutes) as avg_holding_minutes,
                    SUM(commission) as total_commission,
                    SUM(swap) as total_swap,
                    AVG(entry_slippage_pips) as avg_entry_slippage,
                    AVG(exit_slippage_pips) as avg_exit_slippage
                FROM completed_trades
            """ + where_clause

            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(query, params).fetchone()

                if row:
                    total = row["total_trades"]
                    wins = row["wins"] or 0
                    losses = row["losses"] or 0
                    return {
                        "total_trades": total,
                        "wins": wins,
                        "losses": losses,
                        "win_rate": wins / total if total > 0 else 0,
                        "total_pnl": row["total_pnl"] or 0,
                        "avg_r": row["avg_r"] or 0,
                        "avg_pnl": row["avg_pnl"] or 0,
                        "max_win": row["max_win"] or 0,
                        "max_loss": row["max_loss"] or 0,
                        "avg_holding_minutes": row["avg_holding_minutes"] or 0,
                        "total_commission": row["total_commission"] or 0,
                        "total_swap": row["total_swap"] or 0,
                        "avg_entry_slippage": row["avg_entry_slippage"] or 0,
                        "avg_exit_slippage": row["avg_exit_slippage"] or 0
                    }
                return {}

    def get_mistake_distribution(self, run_id: str = None) -> Dict:
        """Get distribution of mistake classifications."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            where = "WHERE 1=1"
            params = []
            if run_id:
                where += " AND training_run_id = ?"
                params.append(run_id)

            query = f"""
                SELECT mistake_classification, COUNT(*) as count
                FROM completed_trades
                {where} AND mistake_classification IS NOT NULL
                GROUP BY mistake_classification
                ORDER BY count DESC
            """
            rows = conn.execute(query, params).fetchall()
            return {row["mistake_classification"]: row["count"] for row in rows}

    def get_results_by_session(self, run_id: str = None) -> Dict:
        """Get results grouped by session."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            where = "WHERE 1=1"
            params = []
            if run_id:
                where += " AND training_run_id = ?"
                params.append(run_id)

            query = f"""
                SELECT
                    CASE
                        WHEN CAST(strftime('%H', entry_time_utc) AS INTEGER) BETWEEN 0 AND 8 THEN 'asia'
                        WHEN CAST(strftime('%H', entry_time_utc) AS INTEGER) BETWEEN 8 AND 16 THEN 'london'
                        WHEN CAST(strftime('%H', entry_time_utc) AS INTEGER) BETWEEN 13 AND 21 THEN 'new_york'
                        ELSE 'overlap'
                    END as session,
                    COUNT(*) as trades,
                    SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) as wins,
                    SUM(realized_pnl) as pnl,
                    AVG(realized_r) as avg_r
                FROM completed_trades
                {where}
                GROUP BY session
            """
            rows = conn.execute(query, params).fetchall()
            return {row["session"]: {
                "trades": row["trades"],
                "wins": row["wins"],
                "pnl": row["pnl"],
                "avg_r": row["avg_r"]
            } for row in rows}

    def export_trades_csv(self, run_id: str = None, filepath: str = None) -> str:
        """Export trades to CSV."""
        import csv
        import sqlite3

        if filepath is None:
            filepath = f"training/exports/trades_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            query = "SELECT * FROM completed_trades"
            params = []
            if run_id:
                query += " WHERE training_run_id = ?"
                params.append(run_id)
            query += " ORDER BY entry_time_utc"

            rows = conn.execute(query, params).fetchall()

            if rows:
                with open(filepath, 'w', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                    writer.writeheader()
                    for row in rows:
                        writer.writerow(dict(row))

        return filepath


def create_trade_journal(state_dir: str = "./training/state") -> TradeJournal:
    """Factory function to create TradeJournal."""
    return TradeJournal(state_dir)