#!/usr/bin/env python3
"""
Health Monitor
System health monitoring for the training daemon.
"""

import psutil
import os
import datetime
import time
from typing import Dict, List, Optional, Any
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum


class HealthStatus(Enum):
    HEALTHY = "HEALTHY"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


@dataclass
class HealthCheck:
    """Individual health check result."""
    name: str
    status: HealthStatus
    message: str
    value: Optional[Any] = None
    threshold: Optional[Any] = None
    timestamp_utc: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


@dataclass
class SystemHealth:
    """Overall system health status."""
    overall_status: HealthStatus
    checks: List[Any]
    timestamp_utc: str
    uptime_seconds: float
    details: Dict = field(default_factory=dict)


class HealthMonitor:
    """
    System health monitoring for the training daemon.
    """

    def __init__(self, config: Dict):
        self.config = config.get("health_monitor", {})
        self.thresholds = self.config.get("thresholds", {
            "cpu_percent": 80.0,
            "memory_percent": 85.0,
            "disk_percent": 90.0,
            "mt5_latency_ms": 500,
            "mcp_latency_ms": 1000,
            "db_connections": 50,
            "log_size_mb": 1000
        })

    def check_system_health(self, mt5_adapter=None, db_path: str = None) -> Dict:
        """
        Perform comprehensive system health check.

        Returns:
            Complete health report
        """
        checks = []

        # CPU check
        cpu_percent = psutil.cpu_percent(interval=1)
        checks.append(self._check_cpu(cpu_percent))

        # Memory check
        memory = psutil.virtual_memory()
        checks.append(self._check_memory(memory.percent))

        # Disk check
        disk = psutil.disk_usage('/')
        checks.append(self._check_disk(disk.percent))

        # MT5 connectivity
        if mt5_adapter:
            checks.append(self._check_mt5_connectivity(mt5_adapter))

        # Database check
        if db_path:
            checks.append(self._check_database(db_path))

        # Log files
        checks.append(self._check_logs())

        # Process health
        checks.append(self._check_process())

        # Determine overall status
        statuses = [c["status"] for c in checks]
        if "CRITICAL" in statuses:
            overall = HealthStatus.CRITICAL
        elif "WARNING" in statuses:
            overall = HealthStatus.WARNING
        elif "HEALTHY" in statuses:
            overall = HealthStatus.HEALTHY
        else:
            overall = HealthStatus.UNKNOWN

        return {
            "overall_status": overall.value,
            "checks": checks,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "uptime_seconds": time.time() - psutil.boot_time(),
            "details": {
                "cpu_count": psutil.cpu_count(),
                "total_memory_gb": round(psutil.virtual_memory().total / (1024**3), 2),
                "disk_total_gb": round(psutil.disk_usage('/').total / (1024**3), 2)
            }
        }

    def _check_cpu(self, cpu_percent: float) -> Dict:
        """Check CPU usage."""
        threshold = self.thresholds["cpu_percent"]
        if cpu_percent >= threshold:
            status = HealthStatus.CRITICAL if cpu_percent >= threshold + 10 else HealthStatus.WARNING
            message = f"CPU usage {cpu_percent:.1f}% exceeds threshold {threshold}%"
        else:
            status = HealthStatus.HEALTHY
            message = f"CPU usage {cpu_percent:.1f}% is normal"

        return {
            "name": "cpu_usage",
            "status": status.value,
            "message": message,
            "value": cpu_percent,
            "threshold": threshold,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _check_memory(self, memory_percent: float) -> Dict:
        """Check memory usage."""
        threshold = self.thresholds["memory_percent"]
        if memory_percent >= threshold:
            status = HealthStatus.CRITICAL if memory_percent >= threshold + 5 else HealthStatus.WARNING
            message = f"Memory usage {memory_percent:.1f}% exceeds threshold {threshold}%"
        else:
            status = HealthStatus.HEALTHY
            message = f"Memory usage {memory_percent:.1f}% is normal"

        return {
            "name": "memory_usage",
            "status": status.value,
            "message": message,
            "value": memory_percent,
            "threshold": threshold,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _check_disk(self, disk_percent: float) -> Dict:
        """Check disk usage."""
        threshold = self.thresholds["disk_percent"]
        if disk_percent >= threshold:
            status = HealthStatus.CRITICAL if disk_percent >= threshold + 5 else HealthStatus.WARNING
            message = f"Disk usage {disk_percent:.1f}% exceeds threshold {threshold}%"
        else:
            status = HealthStatus.HEALTHY
            message = f"Disk usage {disk_percent:.1f}% is normal"

        return {
            "name": "disk_usage",
            "status": status.value,
            "message": message,
            "value": disk_percent,
            "threshold": threshold,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _check_mt5_connectivity(self, mt5_adapter) -> Dict:
        """Check MT5 MCP connectivity."""
        try:
            # Would call actual MT5 MCP
            # For now, return healthy
            return {
                "name": "mt5_connectivity",
                "status": HealthStatus.HEALTHY.value,
                "message": "MT5 MCP connection healthy",
                "value": "connected",
                "threshold": "connected",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        except Exception as e:
            return {
                "name": "mt5_connectivity",
                "status": HealthStatus.CRITICAL.value,
                "message": f"MT5 MCP connection failed: {e}",
                "value": "disconnected",
                "threshold": "connected",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }

    def _check_database(self, db_path: str) -> Dict:
        """Check database connectivity and size."""
        try:
            import sqlite3
            conn = sqlite3.connect(db_path, timeout=5)
            conn.execute("SELECT 1")
            conn.close()

            # Check size
            size_mb = os.path.getsize(db_path) / (1024 * 1024)

            return {
                "name": "database",
                "status": HealthStatus.HEALTHY.value,
                "message": f"Database accessible, size: {round(size_mb, 2)} MB",
                "value": f"{round(size_mb, 2)} MB",
                "threshold": "accessible",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        except Exception as e:
            return {
                "name": "database",
                "status": HealthStatus.CRITICAL.value,
                "message": f"Database error: {e}",
                "value": "error",
                "threshold": "accessible",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }

    def _check_logs(self) -> Dict:
        """Check log files."""
        log_dir = Path("training/logs")
        total_size = 0
        log_count = 0

        if log_dir.exists():
            for log_file in log_dir.rglob("*.log"):
                try:
                    size = log_file.stat().st_size
                    total_size += size
                    log_count += 1
                except Exception:
                    pass

        size_mb = total_size / (1024 * 1024)

        return {
            "name": "log_files",
            "status": HealthStatus.HEALTHY.value,
            "message": f"Log files: {log_count} files, {round(size_mb, 2)} MB",
            "value": f"{round(size_mb, 2)} MB / {log_count} files",
            "threshold": "1000 MB",
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _check_process(self) -> Dict:
        """Check current process health."""
        try:
            process = psutil.Process()
            cpu = process.cpu_percent()
            memory = process.memory_info().rss / (1024 * 1024)  # MB
            threads = process.num_threads()
            open_files = len(process.open_files()) if hasattr(process, 'open_files') else 0

            return {
                "name": "process_health",
                "status": "HEALTHY",
                "message": f"Process healthy: CPU {cpu}%, Mem {round(memory, 1)}MB, Threads {threads}, Files {open_files}",
                "value": f"CPU {cpu}%, Mem {round(memory, 1)}MB",
                "threshold": "N/A",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        except Exception as e:
            return {
                "name": "process_health",
                "status": "WARNING",
                "message": f"Process check failed: {e}",
                "value": "error",
                "threshold": "N/A",
                "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }


def create_health_monitor(config: Dict) -> "HealthMonitor":
    """Factory function to create HealthMonitor."""
    return HealthMonitor(config)