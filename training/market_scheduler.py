#!/usr/bin/env python3
"""
Market Scheduler
Schedules analysis cycles based on market sessions and timing.
"""

import datetime
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from typing import Dict, List, Optional, Any
from enum import Enum


class MarketSession(Enum):
    ASIA = "asia"
    LONDON = "london"
    NEW_YORK = "new_york"
    LONDON_NY_OVERLAP = "london_ny_overlap"
    CLOSED = "closed"


@dataclass
class SessionConfig:
    """Configuration for a trading session."""
    name: str
    start_hour_utc: int
    end_hour_utc: int
    enabled: bool = True
    symbols: List[str] = field(default_factory=list)
    scan_interval_seconds: int = 60
    position_monitor_interval_seconds: int = 15


@dataclass
class ScheduledTask:
    """A scheduled task."""
    task_id: str
    scheduled_time_utc: datetime.datetime
    task_type: str  # "scan", "manage", "review", "health_check"
    symbol: Optional[str] = None
    priority: int = 1
    metadata: Dict = field(default_factory=dict)


class MarketScheduler:
    """
    Schedules analysis and management tasks based on market sessions.
    """

    def __init__(self, config: Dict):
        self.config = config
        self.sessions = self._load_session_config()
        self.scheduled_tasks: List[ScheduledTask] = []
        self.completed_tasks: List[ScheduledTask] = []

    def _load_session_config(self) -> Dict[str, SessionConfig]:
        """Load session configurations from config."""
        session_config = self.config.get("sessions", {})
        sessions = {}

        # Default sessions
        defaults = {
            "asia": SessionConfig("asia", 0, 9, True, [], 60, 15),
            "london": SessionConfig("london", 8, 17, True, [], 60, 15),
            "new_york": SessionConfig("new_york", 13, 22, True, [], 60, 15),
            "london_ny_overlap": SessionConfig("london_ny_overlap", 13, 17, True, [], 30, 10),
        }

        for name, default in defaults.items():
            config = session_config.get(name, {})
            sessions[name] = SessionConfig(
                name=name,
                start_hour_utc=config.get("start_hour_utc", default.start_hour_utc),
                end_hour_utc=config.get("end_hour_utc", default.end_hour_utc),
                enabled=config.get("enabled", default.enabled),
                symbols=config.get("symbols", default.symbols),
                scan_interval_seconds=config.get("scan_interval_seconds", default.scan_interval_seconds),
                position_monitor_interval_seconds=config.get("position_monitor_interval_seconds", default.position_monitor_interval_seconds)
            )

        return sessions

    def get_current_session(self) -> str:
        """Get current trading session."""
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

    def get_active_sessions(self) -> List[str]:
        """Get list of currently active sessions."""
        current = self.get_current_session()
        active = []

        for name, session in self.sessions.items():
            if not session.enabled:
                continue
            if session.start_hour_utc <= datetime.datetime.now(datetime.timezone.utc).hour < session.end_hour_utc:
                active.append(name)

        return active

    def is_session_active(self, session_name: str) -> bool:
        """Check if a specific session is active."""
        return session_name in self.get_active_sessions()

    def get_session_config(self, session_name: str) -> Optional[SessionConfig]:
        """Get configuration for a session."""
        return self.sessions.get(session_name)

    def is_market_open(self) -> bool:
        """Check if market is currently open."""
        return self.get_current_session() != "closed"

    def get_next_session_change(self) -> Optional[datetime.datetime]:
        """Get time of next session change."""
        now = datetime.datetime.now(datetime.timezone.utc)
        hour = now.hour

        # Find next session boundary
        boundaries = [
            (9, "asia -> london"),
            (13, "london -> overlap"),
            (17, "overlap -> london_close"),
            (22, "new_york -> closed"),
        ]

        for boundary_hour, _ in boundaries:
            if hour < boundary_hour:
                next_change = datetime.datetime(now.year, now.month, now.day, boundary_hour, 0, 0, tzinfo=datetime.timezone.utc)
                if next_change <= now:
                    next_change += datetime.timedelta(days=1)
                return next_change

        # Next day's asia open
        next_day = now + datetime.timedelta(days=1)
        return datetime.datetime(next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=datetime.timezone.utc)

    def schedule_analysis_cycle(self, symbol: str, interval_seconds: int = 60) -> List[ScheduledTask]:
        """Schedule analysis cycles for a symbol."""
        tasks = []
        now = datetime.datetime.now(datetime.timezone.utc)

        # Schedule immediate scan
        task = ScheduledTask(
            task_id=f"scan_{symbol}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            scheduled_time_utc=datetime.datetime.now(datetime.timezone.utc),
            task_type="scan",
            symbol=symbol,
            priority=1
        )
        tasks.append(task)

        return tasks

    def schedule_management_cycle(self, symbol: str, interval_seconds: int = 15) -> List[ScheduledTask]:
        """Schedule position management cycles."""
        tasks = []

        task = ScheduledTask(
            task_id=f"mgmt_{symbol}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            scheduled_time_utc=datetime.datetime.now(datetime.timezone.utc),
            task_type="manage",
            symbol=symbol,
            priority=2
        )
        tasks.append(task)

        return tasks

    def schedule_strategy_review(self, interval_cycles: int = 100) -> ScheduledTask:
        """Schedule periodic strategy review."""
        return ScheduledTask(
            task_id=f"review_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            scheduled_time_utc=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24),
            task_type="review",
            priority=3
        )

    def schedule_health_check(self, interval_seconds: int = 300) -> ScheduledTask:
        """Schedule periodic health check."""
        return ScheduledTask(
            task_id=f"health_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            scheduled_time_utc=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=300),
            task_type="health_check",
            priority=3
        )

    def get_pending_tasks(self, limit: int = 10) -> List[ScheduledTask]:
        """Get pending tasks sorted by priority and time."""
        pending = [t for t in self.scheduled_tasks if t.scheduled_time_utc <= datetime.datetime.now(datetime.timezone.utc)]
        pending.sort(key=lambda t: (t.priority, t.scheduled_time_utc))
        return pending[:limit]

    def complete_task(self, task_id: str) -> bool:
        """Mark a task as completed."""
        for i, task in enumerate(self.scheduled_tasks):
            if task.task_id == task_id:
                self.completed_tasks.append(self.scheduled_tasks.pop(i))
                return True
        return False

    def get_session_info(self) -> Dict:
        """Get current session information."""
        current = self.get_current_session()
        next_change = self.get_next_session_change()

        return {
            "current_session": current,
            "is_market_open": self.is_market_open(),
            "active_sessions": self.get_active_sessions(),
            "next_session_change": next_change.isoformat() if next_change else None,
            "sessions": {name: {
                "enabled": s.enabled,
                "start_hour_utc": s.start_hour_utc,
                "end_hour_utc": s.end_hour_utc,
                "scan_interval": s.scan_interval_seconds,
                "management_interval": s.position_monitor_interval_seconds
            } for name, s in self.sessions.items()}
        }

    def get_schedule_for_session(self, session_name: str) -> Dict:
        """Get scheduled tasks for a specific session."""
        session = self.sessions.get(session_name)
        if not session:
            return {}

        return {
            "session": session_name,
            "scan_interval_seconds": session.scan_interval_seconds,
            "management_interval_seconds": session.position_monitor_interval_seconds,
            "enabled": session.enabled
        }


def create_market_scheduler(config: Dict) -> "MarketScheduler":
    """Factory function to create MarketScheduler."""
    return MarketScheduler(config)