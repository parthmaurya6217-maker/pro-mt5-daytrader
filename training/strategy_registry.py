#!/usr/bin/env python3
"""
Strategy Registry
Versioned strategy registry with controlled self-improvement.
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


class StrategyStatus(Enum):
    DRAFT = "DRAFT"
    CHALLENGER = "CHALLENGER"
    VALIDATING = "VALIDATING"
    CHAMPION = "CHAMPION"
    REJECTED = "REJECTED"
    ROLLED_BACK = "ROLLED_BACK"
    ARCHIVED = "ARCHIVED"


class StrategyScope(Enum):
    GLOBAL = "global"
    SYMBOL_SPECIFIC = "symbol_specific"
    SESSION_SPECIFIC = "session_specific"
    REGIME_SPECIFIC = "regime_specific"


@dataclass
class StrategyVersion:
    """A versioned strategy configuration."""
    version_id: str
    parent_version_id: Optional[str]
    created_at_utc: str
    status: StrategyStatus
    scope: StrategyScope
    supported_symbols: List[str]
    supported_sessions: List[str]

    # Strategy definitions
    setup_definitions: Dict = field(default_factory=dict)
    entry_rules: Dict = field(default_factory=dict)
    exit_rules: Dict = field(default_factory=dict)
    risk_rules: Dict = field(default_factory=dict)
    management_rules: Dict = field(default_factory=dict)

    # Parameter values
    parameter_values: Dict = field(default_factory=dict)

    # Evidence
    training_evidence: Dict = field(default_factory=dict)
    backtest_results: Dict = field(default_factory=dict)
    walk_forward_results: Dict = field(default_factory=dict)
    demo_forward_results: Dict = field(default_factory=dict)

    # Lifecycle
    promotion_reason: Optional[str] = None
    rollback_conditions: Dict = field(default_factory=dict)
    promoted_at_utc: Optional[str] = None
    rolled_back_at_utc: Optional[str] = None
    rollback_reason: Optional[str] = None


class StrategyRegistry:
    """
    Versioned strategy registry with controlled self-improvement.
    """

    def __init__(self, state_dir: str = "./training/state", config: Dict = None):
        self.state_dir = Path(state_dir).resolve()
        self.config = config or {}
        self.db_path = Path("./training/state/strategy_registry.db").resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize strategy registry database."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS strategy_versions (
                    version_id TEXT PRIMARY KEY,
                    parent_version_id TEXT,
                    created_at_utc TEXT NOT NULL,
                    status TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    supported_symbols TEXT NOT NULL,
                    supported_sessions TEXT NOT NULL,
                    setup_definitions TEXT NOT NULL,
                    entry_rules TEXT NOT NULL,
                    exit_rules TEXT NOT NULL,
                    risk_rules TEXT NOT NULL,
                    management_rules TEXT NOT NULL,
                    parameter_values TEXT NOT NULL,
                    training_evidence TEXT,
                    backtest_results TEXT,
                    walk_forward_results TEXT,
                    demo_forward_results TEXT,
                    status TEXT,
                    promotion_reason TEXT,
                    rollback_conditions TEXT,
                    promoted_at_utc TEXT,
                    rolled_back_at_utc TEXT,
                    rollback_reason TEXT,
                    created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE INDEX IF NOT EXISTS idx_strategy_status ON strategy_versions(status);
                CREATE INDEX IF NOT EXISTS idx_strategy_scope ON strategy_versions(scope);
                CREATE INDEX IF NOT EXISTS idx_strategy_parent ON strategy_versions(parent_version_id);
            """)

    def create_version(self, parent_version_id: Optional[str] = None,
                       scope: StrategyScope = StrategyScope.GLOBAL,
                       supported_symbols: List[str] = None,
                       supported_sessions: List[str] = None,
                       parameter_values: Dict = None,
                       **kwargs) -> StrategyVersion:
        """Create a new strategy version."""
        version_id = f"strat_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}_{hashlib.sha256(str(datetime.datetime.now()).encode()).hexdigest()[:8]}"

        version = StrategyVersion(
            version_id=version_id,
            parent_version_id=parent_version_id,
            created_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            status=StrategyStatus.DRAFT,
            scope=scope,
            supported_symbols=supported_symbols or [],
            supported_sessions=supported_sessions or [],
            parameter_values=parameter_values or {}
        )

        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO strategy_versions (
                    version_id, parent_version_id, created_at_utc, status, scope,
                    supported_symbols, supported_sessions, setup_definitions,
                    entry_rules, exit_rules, risk_rules, management_rules,
                    parameter_values, training_evidence, backtest_results,
                    walk_forward_results, demo_forward_results, status,
                    promotion_reason, rollback_conditions
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                version.version_id,
                version.parent_version_id,
                version.created_at_utc,
                version.status.value,
                version.scope.value,
                json.dumps(version.supported_symbols),
                json.dumps(version.supported_sessions),
                json.dumps(version.setup_definitions),
                json.dumps(version.entry_rules),
                json.dumps(version.exit_rules),
                json.dumps(version.risk_rules),
                json.dumps(version.management_rules),
                json.dumps(version.parameter_values),
                json.dumps(version.training_evidence),
                json.dumps(version.backtest_results),
                json.dumps(version.walk_forward_results),
                json.dumps(version.demo_forward_results),
                version.status.value,
                version.promotion_reason,
                json.dumps(version.rollback_conditions)
            ))

        return version

    def get_version(self, version_id: str) -> Optional[StrategyVersion]:
        """Get a strategy version by ID."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM strategy_versions WHERE version_id = ?", (version_id,)
            ).fetchone()

            if row:
                return self._row_to_version(row)
            return None

    def get_champion(self, scope: StrategyScope = StrategyScope.GLOBAL,
                     symbol: str = None) -> Optional[StrategyVersion]:
        """Get the current champion version for a scope/symbol."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            query = "SELECT * FROM strategy_versions WHERE status = 'CHAMPION'"
            params = []

            if scope:
                # This would need more complex query for scope matching
                pass

            query += " ORDER BY promoted_at_utc DESC LIMIT 1"

            row = conn.execute(query).fetchone()
            if row:
                return self._row_to_version(row)
            return None

    def get_challengers(self, parent_version_id: str = None) -> List[StrategyVersion]:
        """Get all challenger versions."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            query = "SELECT * FROM strategy_versions WHERE status = 'CHALLENGER'"
            if parent_version_id:
                query += " AND parent_version_id = ?"
                rows = conn.execute(query, (parent_version_id,)).fetchall()
            else:
                rows = conn.execute(query).fetchall()

            return [self._row_to_version(row) for row in rows]

    def update_status(self, version_id: str, status: StrategyStatus,
                      **kwargs) -> bool:
        """Update strategy version status."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            set_clauses = ["status = ?"]
            params = [status.value]

            for key, value in kwargs.items():
                if key in ['promotion_reason', 'rollback_conditions',
                           'promoted_at_utc', 'rolled_back_at_utc', 'rollback_reason',
                           'training_evidence', 'backtest_results', 'walk_forward_results',
                           'demo_forward_results']:
                    set_clauses.append(f"{key} = ?")
                    if isinstance(value, (dict, list)):
                        params.append(json.dumps(value))
                    else:
                        params.append(value)

            params.append(version_id)

            conn.execute(f"""
                UPDATE strategy_versions SET {', '.join(set_clauses)} WHERE version_id = ?
            """, params)

            return conn.total_changes > 0

    def promote_challenger(self, challenger_id: str, promotion_reason: str) -> bool:
        """Promote a challenger to champion."""
        # First demote current champion
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            # Demote current champion
            conn.execute("""
                UPDATE strategy_versions
                SET status = 'ARCHIVED', rolled_back_at_utc = ?
                WHERE status = 'CHAMPION'
            """, (datetime.datetime.now(datetime.timezone.utc).isoformat(),))

            # Promote challenger
            cursor = conn.execute("""
                UPDATE strategy_versions
                SET status = 'CHAMPION', promoted_at_utc = ?, promotion_reason = ?
                WHERE version_id = ?
            """, (
                datetime.datetime.now(datetime.timezone.utc).isoformat(),
                promotion_reason,
                challenger_id
            ))

            return cursor.rowcount > 0

    def rollback_champion(self, champion_id: str, reason: str) -> bool:
        """Rollback a champion to previous version."""
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            # Get parent version
            row = conn.execute(
                "SELECT parent_version_id FROM strategy_versions WHERE version_id = ?",
                (champion_id,)
            ).fetchone()

            if not row or not row["parent_version_id"]:
                return False

            parent_id = row["parent_version_id"]

            # Demote current champion
            conn.execute("""
                UPDATE strategy_versions
                SET status = 'ROLLED_BACK', rolled_back_at_utc = ?, rollback_reason = ?
                WHERE version_id = ?
            """, (datetime.datetime.now(datetime.timezone.utc).isoformat(), reason, champion_id))

            # Promote parent
            conn.execute("""
                UPDATE strategy_versions
                SET status = 'CHAMPION', promoted_at_utc = ?, promotion_reason = ?
                WHERE version_id = ?
            """, (
                datetime.datetime.now(datetime.timezone.utc).isoformat(),
                f"Rollback from {champion_id}: {reason}",
                parent_id
            ))

            return True

    def _row_to_version(self, row) -> StrategyVersion:
        return StrategyVersion(
            version_id=row["version_id"],
            parent_version_id=row["parent_version_id"],
            created_at_utc=row["created_at_utc"],
            scope=StrategyScope(row["scope"]),
            supported_symbols=json.loads(row["supported_symbols"]),
            supported_sessions=json.loads(row["supported_sessions"]),
            setup_definitions=json.loads(row["setup_definitions"]),
            entry_rules=json.loads(row["entry_rules"]),
            exit_rules=json.loads(row["exit_rules"]),
            risk_rules=json.loads(row["risk_rules"]),
            management_rules=json.loads(row["management_rules"]),
            parameter_values=json.loads(row["parameter_values"]),
            training_evidence=json.loads(row["training_evidence"]) if row["training_evidence"] else {},
            backtest_results=json.loads(row["backtest_results"]) if row["backtest_results"] else {},
            walk_forward_results=json.loads(row["walk_forward_results"]) if row["walk_forward_results"] else {},
            demo_forward_results=json.loads(row["demo_forward_results"]) if row["demo_forward_results"] else {},
            status=StrategyStatus(row["status"]),
            promotion_reason=row["promotion_reason"],
            rollback_conditions=json.loads(row["rollback_conditions"]) if row["rollback_conditions"] else {},
            promoted_at_utc=row["promoted_at_utc"],
            rolled_back_at_utc=row["rolled_back_at_utc"],
            rollback_reason=row["rollback_reason"]
        )


def create_strategy_registry(state_dir: str = "./training/state", config: Dict = None) -> StrategyRegistry:
    """Factory function to create StrategyRegistry."""
    return StrategyRegistry(state_dir, config)