#!/usr/bin/env python3
"""
Training State Management
Persistent state management for the training daemon.
Handles state persistence, recovery, and serialization.
"""

import json
import sqlite3
import hashlib
import datetime
from typing import Dict, List, Optional, Any, Union
from pathlib import Path
from dataclasses import dataclass, field, asdict
from enum import Enum
from contextlib import contextmanager
import threading


class TrainingState(Enum):
    """Training daemon states."""
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    VERIFYING_DEMO_ACCOUNT = "VERIFYING_DEMO_ACCOUNT"
    RUNNING = "RUNNING"
    MARKET_CLOSED = "MARKET_CLOSED"
    PAUSED = "PAUSED"
    DEGRADED = "DEGRADED"
    CIRCUIT_BREAKER = "CIRCUIT_BREAKER"
    EMERGENCY_STOPPED = "EMERGENCY_STOPPED"
    SHUTTING_DOWN = "SHUTTING_DOWN"


@dataclass
class TrainingRun:
    """Represents a training run session."""
    run_id: str
    started_at_utc: str
    status: TrainingState
    config_snapshot: Dict
    bound_account_hash: Optional[str] = None
    bound_server: Optional[str] = None
    active_strategy_version: Optional[str] = None
    symbols: List[str] = field(default_factory=list)
    session: str = "unknown"
    cycle_count: int = 0
    total_trades: int = 0
    total_pnl: float = 0.0
    current_drawdown: float = 0.0
    consecutive_losses: int = 0
    circuit_breaker_active: bool = False
    circuit_breaker_reason: Optional[str] = None
    ended_at_utc: Optional[str] = None
    error_message: Optional[str] = None


@dataclass
class TrainingCycle:
    """Represents a single training cycle."""
    cycle_id: str
    run_id: str
    started_at_utc: str
    completed_at_utc: Optional[str] = None
    status: str = "running"  # running, completed, failed, skipped
    symbol: Optional[str] = None
    market_session: Optional[str] = None
    market_snapshot_id: Optional[str] = None
    report_id: Optional[str] = None
    plan_id: Optional[str] = None
    ticket_id: Optional[str] = None
    receipt_id: Optional[str] = None
    action: str = "HOLD"  # TRADE, WAIT, NO_TRADE, BLOCKED
    confidence: float = 0.0
    reasons_for: List[str] = field(default_factory=list)
    reasons_against: List[str] = field(default_factory=list)
    risk_checks: List[Dict] = field(default_factory=list)
    blocked_reasons: List[str] = field(default_factory=list)
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


class TrainingStateManager:
    """
    Persistent state management for training daemon.
    Uses SQLite for durability and recovery.
    """

    def __init__(self, state_dir: str = "./training/state"):
        self.state_dir = Path(state_dir).resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.state_dir / "training.db"
        self.lock = threading.RLock()
        self._init_db()
        self._current_run: Optional[TrainingRun] = None
        self._current_cycle: Optional[TrainingCycle] = None

    def _init_db(self):
        """Initialize SQLite database with required tables."""
        with self._get_conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS training_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at_utc TEXT NOT NULL,
                    status TEXT NOT NULL,
                    config_snapshot TEXT NOT NULL,
                    bound_account_hash TEXT,
                    bound_server TEXT,
                    active_strategy_version TEXT,
                    symbols TEXT NOT NULL,
                    session TEXT,
                    cycle_count INTEGER DEFAULT 0,
                    total_trades INTEGER DEFAULT 0,
                    total_pnl REAL DEFAULT 0.0,
                    current_drawdown REAL DEFAULT 0.0,
                    consecutive_losses INTEGER DEFAULT 0,
                    circuit_breaker_active INTEGER DEFAULT 0,
                    circuit_breaker_reason TEXT,
                    ended_at_utc TEXT,
                    error_message TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS training_cycles (
                    cycle_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    started_at_utc TEXT NOT NULL,
                    completed_at_utc TEXT,
                    status TEXT NOT NULL,
                    symbol TEXT,
                    market_session TEXT,
                    market_snapshot_id TEXT,
                    report_id TEXT,
                    plan_id TEXT,
                    ticket_id TEXT,
                    receipt_id TEXT,
                    action TEXT,
                    confidence REAL,
                    reasons_for TEXT,
                    reasons_against TEXT,
                    risk_checks TEXT,
                    blocked_reasons TEXT,
                    error TEXT,
                    warnings TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (run_id) REFERENCES training_runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS market_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    cycle_id TEXT,
                    run_id TEXT,
                    symbol TEXT,
                    timestamp_utc TEXT,
                    bid REAL,
                    ask REAL,
                    spread_pips REAL,
                    session TEXT,
                    data TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (cycle_id) REFERENCES training_cycles(cycle_id)
                );

                CREATE TABLE IF NOT EXISTS management_actions (
                    action_id TEXT PRIMARY KEY,
                    cycle_id TEXT,
                    run_id TEXT,
                    position_id TEXT,
                    plan_id TEXT,
                    symbol TEXT,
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
                    FOREIGN KEY (cycle_id) REFERENCES training_cycles(cycle_id)
                );

                CREATE TABLE IF NOT EXISTS circuit_breaker_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    reason TEXT,
                    activated_at_utc TEXT,
                    resolved_at_utc TEXT,
                    resolved BOOLEAN DEFAULT 0,
                    resolution_method TEXT,
                    details TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE INDEX IF NOT EXISTS idx_cycles_run_id ON training_cycles(run_id);
                CREATE INDEX IF NOT EXISTS idx_cycles_symbol ON training_cycles(symbol);
                CREATE INDEX IF NOT EXISTS idx_actions_cycle_id ON management_actions(cycle_id);
                CREATE INDEX IF NOT EXISTS idx_breaker_run_id ON circuit_breaker_events(run_id);
            """)

    @contextmanager
    def _get_conn(self):
        """Get database connection with proper configuration."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_run(self, config_snapshot: Dict, symbols: List[str]) -> TrainingRun:
        """Create a new training run."""
        run_id = f"run_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        run = TrainingRun(
            run_id=run_id,
            started_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            status=TrainingState.STARTING,
            config_snapshot=config_snapshot,
            symbols=symbols
        )

        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO training_runs (
                    run_id, started_at_utc, status, config_snapshot, symbols
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                run.run_id,
                run.started_at_utc,
                run.status.value,
                json.dumps(config_snapshot),
                json.dumps(symbols)
            ))

        self._current_run = run
        return run

    def update_run_status(self, run_id: str, status: TrainingState,
                          **kwargs) -> None:
        """Update training run status."""
        with self._get_conn() as conn:
            set_clauses = ["status = ?"]
            params = [status.value]

            for key, value in kwargs.items():
                if key in ['bound_account_hash', 'bound_server', 'active_strategy_version',
                           'cycle_count', 'total_trades', 'total_pnl', 'current_drawdown',
                           'consecutive_losses', 'circuit_breaker_active',
                           'circuit_breaker_reason', 'ended_at_utc', 'error_message']:
                    set_clauses.append(f"{key} = ?")
                    params.append(value)

            params.append(run_id)
            conn.execute(f"""
                UPDATE training_runs SET {', '.join(set_clauses)} WHERE run_id = ?
            """, params)

    def get_latest_run(self) -> Optional[TrainingRun]:
        """Get the most recent training run."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM training_runs ORDER BY started_at_utc DESC LIMIT 1"
            ).fetchone()

            if row:
                return self._row_to_run(row)
            return None

    def get_run(self, run_id: str) -> Optional[TrainingRun]:
        """Get a specific training run."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM training_runs WHERE run_id = ?", (run_id,)
            ).fetchone()

            if row:
                return self._row_to_run(row)
            return None

    def _row_to_run(self, row: sqlite3.Row) -> TrainingRun:
        return TrainingRun(
            run_id=row["run_id"],
            started_at_utc=row["started_at_utc"],
            status=TrainingState(row["status"]),
            config_snapshot=json.loads(row["config_snapshot"]),
            bound_account_hash=row["bound_account_hash"],
            bound_server=row["bound_server"],
            active_strategy_version=row["active_strategy_version"],
            symbols=json.loads(row["symbols"]),
            session=row["session"],
            cycle_count=row["cycle_count"],
            total_trades=row["total_trades"],
            total_pnl=row["total_pnl"],
            current_drawdown=row["current_drawdown"],
            consecutive_losses=row["consecutive_losses"],
            circuit_breaker_active=bool(row["circuit_breaker_active"]),
            circuit_breaker_reason=row["circuit_breaker_reason"],
            ended_at_utc=row["ended_at_utc"],
            error_message=row["error_message"]
        )

    def create_cycle(self, run_id: str, symbol: str, market_session: str) -> TrainingCycle:
        """Create a new training cycle."""
        cycle_id = f"cycle_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        cycle = TrainingCycle(
            cycle_id=cycle_id,
            run_id=run_id,
            started_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            symbol=symbol,
            market_session=market_session
        )

        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO training_cycles (
                    cycle_id, run_id, started_at_utc, status, symbol,
                    market_session
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                cycle.cycle_id, cycle.run_id, cycle.started_at_utc,
                cycle.status, cycle.symbol, cycle.market_session
            ))

        self._current_cycle = cycle
        return cycle

    def update_cycle(self, cycle_id: str, **kwargs) -> None:
        """Update training cycle fields."""
        allowed_fields = [
            'completed_at_utc', 'status', 'market_snapshot_id', 'report_id',
            'plan_id', 'ticket_id', 'receipt_id', 'action', 'confidence',
            'reasons_for', 'reasons_against', 'risk_checks', 'blocked_reasons',
            'error', 'warnings'
        ]

        set_clauses = []
        params = []

        for key, value in kwargs.items():
            if key in allowed_fields:
                set_clauses.append(f"{key} = ?")
                if isinstance(value, (list, dict)):
                    params.append(json.dumps(value))
                else:
                    params.append(value)

        if not set_clauses:
            return

        params.append(cycle_id)

        with self._get_conn() as conn:
            conn.execute(f"""
                UPDATE training_cycles SET {', '.join(set_clauses)} WHERE cycle_id = ?
            """, params)

    def get_cycle(self, cycle_id: str) -> Optional[TrainingCycle]:
        """Get a specific training cycle."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM training_cycles WHERE cycle_id = ?", (cycle_id,)
            ).fetchone()

            if row:
                return self._row_to_cycle(row)
            return None

    def get_cycles_for_run(self, run_id: str) -> List[TrainingCycle]:
        """Get all cycles for a run."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM training_cycles WHERE run_id = ? ORDER BY started_at_utc",
                (run_id,)
            ).fetchall()

            return [self._row_to_cycle(row) for row in rows]

    def _row_to_cycle(self, row: sqlite3.Row) -> TrainingCycle:
        return TrainingCycle(
            cycle_id=row["cycle_id"],
            run_id=row["run_id"],
            started_at_utc=row["started_at_utc"],
            completed_at_utc=row["completed_at_utc"],
            status=row["status"],
            symbol=row["symbol"],
            market_session=row["market_session"],
            market_snapshot_id=row["market_snapshot_id"],
            report_id=row["report_id"],
            plan_id=row["plan_id"],
            ticket_id=row["ticket_id"],
            receipt_id=row["receipt_id"],
            action=row["action"],
            confidence=row["confidence"],
            reasons_for=json.loads(row["reasons_for"]) if row["reasons_for"] else [],
            reasons_against=json.loads(row["reasons_against"]) if row["reasons_against"] else [],
            risk_checks=json.loads(row["risk_checks"]) if row["risk_checks"] else [],
            blocked_reasons=json.loads(row["blocked_reasons"]) if row["blocked_reasons"] else [],
            error=row["error"],
            warnings=json.loads(row["warnings"]) if row["warnings"] else []
        )

    def save_market_snapshot(self, cycle_id: str, run_id: str, symbol: str,
                             bid: float, ask: float, spread_pips: float,
                             session: str, data: Dict) -> str:
        """Save market snapshot."""
        snapshot_id = f"snap_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO market_snapshots (
                    snapshot_id, cycle_id, run_id, symbol, timestamp_utc,
                    bid, ask, spread_pips, session, data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                snapshot_id, cycle_id, run_id, symbol, timestamp,
                bid, ask, spread_pips, session, json.dumps(data)
            ))

        return snapshot_id

    def save_management_action(self, action: Dict, cycle_id: str, run_id: str) -> None:
        """Save management action."""
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO management_actions (
                    action_id, cycle_id, run_id, position_id, plan_id, symbol,
                    action_type, trigger_rule, price_before, stop_loss_before,
                    stop_loss_after, take_profit_before, take_profit_after,
                    volume_before, volume_closed, volume_after, risk_before,
                    risk_after, checks_passed, blocked_reasons,
                    mcp_request_path, mcp_response_path, verification_status,
                    account_id_hash, current_r_multiple, unrealized_pnl,
                    spread_pips, session, warnings, errors
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                action.get("action_id"),
                cycle_id, run_id,
                action.get("position_id"),
                action.get("plan_id"),
                action.get("symbol"),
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

    def record_circuit_breaker(self, run_id: str, reason: str) -> str:
        """Record circuit breaker activation."""
        event_id = f"cb_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO circuit_breaker_events (
                    event_id, run_id, reason, activated_at_utc, details
                ) VALUES (?, ?, ?, ?, ?)
            """, (event_id, run_id, reason,
                  datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  json.dumps({"activated": True})))
        return event_id

    def resolve_circuit_breaker(self, event_id: str, resolution_method: str,
                                 details: Dict = None) -> None:
        """Mark circuit breaker as resolved."""
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE circuit_breaker_events
                SET resolved_at_utc = ?, resolved = 1, resolution_method = ?, details = ?
                WHERE event_id = ?
            """, (
                datetime.datetime.now(datetime.timezone.utc).isoformat(),
                resolution_method,
                json.dumps(details) if details else None,
                event_id
            ))

    def get_active_circuit_breakers(self, run_id: str) -> List[Dict]:
        """Get active circuit breaker events."""
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT * FROM circuit_breaker_events
                WHERE run_id = ? AND resolved = 0
                ORDER BY activated_at_utc DESC
            """, (run_id,)).fetchall()

            return [dict(row) for row in rows]

    def get_run_cycles(self, run_id: str) -> List[TrainingCycle]:
        """Get all cycles for a run."""
        return self.get_cycles_for_run(run_id)

    def get_cycles_for_run(self, run_id: str) -> List[TrainingCycle]:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM training_cycles WHERE run_id = ? ORDER BY started_at_utc",
                (run_id,)
            ).fetchall()
            return [self._row_to_cycle(row) for row in rows]

    def get_run_metrics(self, run_id: str) -> Dict:
        """Get aggregated metrics for a run."""
        with self._get_conn() as conn:
            # Total trades
            total_trades = conn.execute(
                "SELECT COUNT(*) FROM training_cycles WHERE run_id = ? AND action = 'TRADE'",
                (run_id,)
            ).fetchone()[0]

            # Wins/losses based on action and outcome (simplified - no receipts table)
            wins = conn.execute("""
                SELECT COUNT(*) FROM training_cycles c
                WHERE c.run_id = ? AND c.action = 'TRADE'
            """, (run_id,)).fetchone()[0]

            losses = conn.execute("""
                SELECT COUNT(*) FROM training_cycles c
                WHERE c.run_id = ? AND c.action = 'TRADE'
            """, (run_id,)).fetchone()[0]

            return {
                "total_trades": total_trades,
                "wins": wins,
                "losses": losses,
                "win_rate": wins / total_trades if total_trades > 0 else 0
            }

    def get_recent_cycles(self, limit: int = 50) -> List[TrainingCycle]:
        """Get recent cycles across all runs."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM training_cycles ORDER BY started_at_utc DESC LIMIT ?",
                (limit,)
            ).fetchall()
            return [self._row_to_cycle(row) for row in rows]

    def close(self):
        """Close any open connections."""
        pass


# Context manager for run lifecycle
@contextmanager
def training_run(state_manager: TrainingStateManager, config: Dict, symbols: List[str]):
    """Context manager for training run lifecycle."""
    run = state_manager.create_run(config, symbols)
    try:
        state_manager.update_run_status(run.run_id, TrainingState.RUNNING)
        yield run
    except Exception as e:
        state_manager.update_run_status(run.run_id, TrainingState.EMERGENCY_STOPPED,
                                        error_message=str(e),
                                        ended_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        raise
    finally:
        if run.status != TrainingState.EMERGENCY_STOPPED:
            state_manager.update_run_status(run.run_id, TrainingState.STOPPED,
                                            ended_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())


def create_state_manager(state_dir: str = "./training/state") -> TrainingStateManager:
    """Factory function to create TrainingStateManager."""
    return TrainingStateManager(state_dir)