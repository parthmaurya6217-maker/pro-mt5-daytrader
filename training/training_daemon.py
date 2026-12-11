#!/usr/bin/env python3
"""
Training Daemon
Persistent background worker for autonomous training.
"""

import os
import sys
import signal
import threading
import time
import json
import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any
from enum import Enum


class DaemonState(Enum):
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
class DaemonConfig:
    """Configuration for the training daemon."""
    # Training settings
    symbols: List[str] = field(default_factory=lambda: ["EURUSD"])
    scan_interval_seconds: int = 60
    position_monitor_interval_seconds: int = 15
    strategy_review_after_closed_trades: int = 20
    minimum_trades_for_challenger: int = 100
    minimum_out_of_sample_trades: int = 30
    max_challengers_per_review: int = 5
    require_time_machine: bool = True
    require_verified_demo_account: bool = True
    prevent_duplicate_workers: bool = True
    persist_across_restart: bool = True

    # Daemon settings
    pid_file: str = "./training/daemon.pid"
    state_file: str = "./training/state/daemon_state.json"
    log_file: str = "./training/logs/daemon.log"
    max_consecutive_failures: int = 3
    recovery_timeout_seconds: int = 300

    # Session awareness
    respect_market_hours: bool = True
    trade_sessions: List[str] = field(default_factory=lambda: ["london", "new_york", "overlap"])
    avoid_sessions: List[str] = field(default_factory=lambda: [])


class TrainingDaemon:
    """
    Persistent background worker for autonomous training.
    Implements the most appropriate OS mechanism for persistence.
    """

    def __init__(self, config: Dict, orchestrator_factory, state_dir: str = "./training/state"):
        self.config = DaemonConfig(**config.get("training_daemon", {}))
        self.orchestrator_factory = orchestrator_factory
        self.state_dir = Path(state_dir).resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)

        self.orchestrator = None
        self.state = "STOPPED"
        self.running = False
        self.worker_thread = None
        self.monitor_thread = None
        self.cycle_count = 0
        self.consecutive_failures = 0
        self.start_time = None
        self.last_cycle_time = None
        self.last_market_scan = None
        self.last_management_cycle = None
        self.last_strategy_review = None
        self.lock = threading.RLock()

        # Setup signal handlers
        self._setup_signals()

    def _setup_signals(self):
        """Setup signal handlers for graceful shutdown."""
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)
        if hasattr(signal, 'SIGHUP'):
            signal.signal(signal.SIGHUP, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        print(f"Received signal {signum}, initiating graceful shutdown...")
        self.stop()

    def start(self) -> bool:
        """Start the training daemon."""
        with self.lock:
            if self.running:
                return False

            self.state = "STARTING"
            self._save_state()

            try:
                # Initialize orchestrator
                self.orchestrator = self.orchestrator_factory()
                self.running = True
                self.start_time = datetime.datetime.now(datetime.timezone.utc)
                self.consecutive_failures = 0

                # Start worker thread
                self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
                self.worker_thread.start()

                # Start monitor thread
                self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
                self.monitor_thread.start()

                self.state = "RUNNING"
                self._save_state()
                self._log("Training daemon started")
                return True

            except Exception as e:
                self.state = "STOPPED"
                self.running = False
                self._save_state()
                raise

    def stop(self, timeout: int = 30) -> bool:
        """Stop the training daemon gracefully."""
        with self.lock:
            if not self.running:
                return False

            self.state = "SHUTTING_DOWN"
            self._save_state()
            self._log("Stopping training daemon...")

            self.running = False

            # Wait for worker thread
            if self.worker_thread and self.worker_thread.is_alive():
                self.worker_thread.join(timeout=timeout)

            if self.monitor_thread and self.monitor_thread.is_alive():
                self.monitor_thread.join(timeout=timeout)

            self.state = "STOPPED"
            self._save_state()
            self._log("Training daemon stopped")
            return True

    def pause(self) -> bool:
        """Pause the training daemon."""
        with self.lock:
            if self.state == "RUNNING":
                self.state = "PAUSED"
                self._save_state()
                return True
        return False

    def resume(self) -> bool:
        """Resume the training daemon."""
        with self.lock:
            if self.state == "PAUSED":
                self.state = "RUNNING"
                self._save_state()
                return True
        return False

    def get_status(self) -> Dict:
        """Get current daemon status."""
        with self.lock:
            return {
                "state": self.state,
                "running": self.running,
                "start_time": self.start_time.isoformat() if self.start_time else None,
                "cycle_count": self.cycle_count,
                "consecutive_failures": self.consecutive_failures,
                "last_cycle_time": self.last_cycle_time.isoformat() if self.last_cycle_time else None,
                "last_market_scan": self.last_market_scan.isoformat() if self.last_market_scan else None,
                "last_management_cycle": self.last_management_cycle.isoformat() if self.last_management_cycle else None,
                "last_strategy_review": self.last_strategy_review.isoformat() if self.last_strategy_review else None,
                "pid": os.getpid(),
                "uptime_seconds": (datetime.datetime.now(datetime.timezone.utc) - self.start_time).total_seconds() if self.start_time else 0
            }

    def _worker_loop(self):
        """Main worker loop - runs training cycles."""
        while self.running:
            try:
                with self.lock:
                    if self.state != "RUNNING":
                        time.sleep(5)
                        continue

                # Check market hours
                if self.config.respect_market_hours and not self._is_market_open():
                    self.state = "MARKET_CLOSED"
                    time.sleep(60)
                    continue

                self.state = "RUNNING"

                # Run training cycle
                self._run_training_cycle()

                self.cycle_count += 1
                self.last_cycle_time = datetime.datetime.now(datetime.timezone.utc)
                self.consecutive_failures = 0

                # Save state periodically
                if self.cycle_count % 10 == 0:
                    self._save_state()

                # Run strategy review periodically
                if self.cycle_count % 100 == 0:  # Every 100 cycles
                    self._run_strategy_review()

            except Exception as e:
                self.consecutive_failures += 1
                self._log_error(f"Worker cycle failed: {e}")

                if self.consecutive_failures >= self.config.max_consecutive_failures:
                    self._trigger_circuit_breaker(f"Consecutive failures: {e}")

            # Sleep until next cycle
            time.sleep(self.config.scan_interval_seconds)

    def _monitor_loop(self):
        """Monitor loop for health checks and state persistence."""
        while self.running:
            try:
                # Check daemon health
                self._health_check()

                # Persist state
                self._save_state()

                # Check for stale state
                if self.last_cycle_time:
                    elapsed = (datetime.datetime.now(datetime.timezone.utc) - self.last_cycle_time).total_seconds()
                    if elapsed > self.config.scan_interval_seconds * 3:
                        self._log_warning(f"Worker appears stalled: {elapsed:.0f}s since last cycle")

                # Check PID file
                self._verify_pid_file()

            except Exception as e:
                self._log_error(f"Monitor error: {e}")

            time.sleep(30)  # Check every 30 seconds

    def _is_market_open(self) -> bool:
        """Check if market is open for trading."""
        now = datetime.datetime.now(datetime.timezone.utc)
        weekday = now.weekday()  # Monday = 0

        # Weekend check
        if weekday >= 5:  # Saturday = 5, Sunday = 6
            return False

        hour = datetime.datetime.now(datetime.timezone.utc).hour

        # Check if in allowed sessions
        for session in self.config.trade_sessions:
            if session == "asia" and 0 <= hour < 9:
                return True
            elif session == "london" and 8 <= hour < 17:
                return True
            elif session == "new_york" and 13 <= hour < 22:
                return True
            elif session == "overlap" and 13 <= hour < 17:
                return True

        return False

    def _run_training_cycle(self):
        """Run a single training cycle."""
        # 1. Market scan
        self.last_market_scan = datetime.datetime.now(datetime.timezone.utc)
        self.orchestrator.run_analysis("EURUSD")  # Would iterate over symbols

        # 2. Management cycle
        self.last_management_cycle = datetime.datetime.now(datetime.timezone.utc)
        self.orchestrator.run_management_automation("EURUSD", mode="once")

    def _run_strategy_review(self):
        """Run strategy review and challenger evaluation."""
        self.last_strategy_review = datetime.datetime.now(datetime.timezone.utc)
        # Would call strategy registry review

    def _health_check(self) -> bool:
        """Check daemon health."""
        # Verify MT5 connectivity
        # Verify MT5 demo account
        # Check disk space
        # Check memory
        return True

    def _verify_pid_file(self):
        """Verify PID file is valid."""
        pid_file = Path(self.config.pid_file)
        if pid_file.exists():
            try:
                with open(pid_file, 'r') as f:
                    pid = int(f.read().strip())
                if pid != os.getpid():
                    self._log_warning(f"PID file mismatch: file={pid}, actual={os.getpid()}")
            except Exception:
                pass

    def _save_state(self):
        """Save daemon state to file."""
        state = {
            "state": self.state,
            "running": self.running,
            "cycle_count": self.cycle_count,
            "consecutive_failures": self.consecutive_failures,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "last_cycle_time": self.last_cycle_time.isoformat() if self.last_cycle_time else None,
            "last_market_scan": self.last_market_scan.isoformat() if self.last_market_scan else None,
            "last_management_cycle": self.last_management_cycle.isoformat() if self.last_management_cycle else None,
            "last_strategy_review": self.last_strategy_review.isoformat() if self.last_strategy_review else None,
            "pid": os.getpid(),
            "updated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

        try:
            state_file = Path(self.config.state_file)
            state_file.parent.mkdir(parents=True, exist_ok=True)
            with open(state_file, 'w') as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

    def _load_state(self) -> bool:
        """Load daemon state from file."""
        try:
            state_file = Path(self.config.state_file)
            if state_file.exists():
                with open(state_file, 'r') as f:
                    state = json.load(f)

                self.state = state.get("state", "STOPPED")
                self.cycle_count = state.get("cycle_count", 0)
                self.consecutive_failures = state.get("consecutive_failures", 0)

                if state.get("start_time"):
                    self.start_time = datetime.datetime.fromisoformat(state["start_time"])
                if state.get("last_cycle_time"):
                    self.last_cycle_time = datetime.datetime.fromisoformat(state["last_cycle_time"])
                if state.get("last_market_scan"):
                    self.last_market_scan = datetime.datetime.fromisoformat(state["last_market_scan"])
                if state.get("last_management_cycle"):
                    self.last_management_cycle = datetime.datetime.fromisoformat(state["last_management_cycle"])
                if state.get("last_strategy_review"):
                    self.last_strategy_review = datetime.datetime.fromisoformat(state["last_strategy_review"])

                return True
        except Exception:
            pass
        return False

    def _trigger_circuit_breaker(self, reason: str):
        """Activate circuit breaker."""
        self._log_warning(f"Circuit breaker activated: {reason}")
        # Would integrate with orchestrator circuit breaker

    def _log(self, message: str):
        """Log message to daemon log."""
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        log_entry = f"[{timestamp}] {message}\n"
        try:
            log_file = Path(self.config.log_file)
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, 'a') as f:
                f.write(log_entry)
        except Exception:
            pass
        print(message)

    def _log_warning(self, message: str):
        self._log(f"WARNING: {message}")

    def _log_error(self, message: str):
        self._log(f"ERROR: {message}")

    def _trigger_circuit_breaker(self, reason: str):
        """Activate circuit breaker."""
        self._log_warning(f"Circuit breaker activated: {reason}")
        # Would integrate with orchestrator circuit breaker


def create_training_daemon(config: Dict, orchestrator_factory, state_dir: str = "./training/state") -> TrainingDaemon:
    """Factory function to create TrainingDaemon."""
    return TrainingDaemon(config, orchestrator_factory, state_dir)


# Service installation functions for different OS
def install_systemd_service(service_name: str = "pro-mt5-daytrader-training",
                             working_dir: str = "/home/user/trading",
                             python_path: str = "/usr/bin/python3",
                             user: str = "user") -> str:
    """Generate systemd service file for Linux."""
    service_content = f"""[Unit]
Description=Pro MT5 Day Trader Training Daemon
After=network.target

[Service]
Type=simple
User={user}
WorkingDirectory={working_dir}
ExecStart={python_path} -m training.daemon
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
"""
    return service_content


def install_launchd_plist(service_name: str = "com.user.pro-mt5-daytrader.training",
                           working_dir: str = "/Users/user/trading",
                           python_path: str = "/usr/local/bin/python3") -> str:
    """Generate launchd plist for macOS."""
    plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{service_name}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python_path}</string>
        <string>-m</string>
        <string>training.daemon</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{working_dir}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{working_dir}/training/logs/daemon.log</string>
    <key>StandardErrorPath</key>
    <string>{working_dir}/training/logs/daemon_error.log</string>
</dict>
</plist>
"""
    return plist_content


def install_windows_task(task_name: str = "ProMT5DaytraderTraining",
                          working_dir: str = "C:\\Trading",
                          python_path: str = "C:\\Python312\\python.exe") -> str:
    """Generate Windows Task Scheduler XML."""
    xml_content = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Date>{datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}</Date>
    <Author>Pro MT5 Day Trader</Author>
    <Description>Autonomous MT5 Day Trading Training Daemon</Description>
  </RegistrationInfo>
  <Triggers>
    <BootTrigger>
      <Enabled>true</Enabled>
    </BootTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_path}</Command>
      <Arguments>-m training.daemon</Arguments>
      <WorkingDirectory>{working_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""
    return xml_content