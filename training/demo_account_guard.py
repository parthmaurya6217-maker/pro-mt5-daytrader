#!/usr/bin/env python3
"""
Demo Account Guard
Strict verification that the MT5 account is a demo account.
All training operations are permanently restricted to demo accounts only.
"""

import hashlib
import json
import datetime
from typing import Dict, List, Optional, Any, Tuple, Union
from pathlib import Path
from dataclasses import dataclass
from enum import Enum


class AccountType(Enum):
    DEMO = "demo"
    LIVE = "live"
    CONTEST = "contest"
    UNKNOWN = "unknown"


@dataclass
class DemoAccountVerification:
    """Result of demo account verification."""
    is_demo: bool
    account_id: str
    server: str
    account_type: AccountType
    broker: str
    currency: str
    balance: float
    equity: float
    trade_mode: str
    permissions: List[str]
    symbols_available: List[str]
    verified_at_utc: str
    account_id_hash: str
    verification_id: str
    raw_response: Dict
    error: Optional[str] = None


class DemoAccountGuard:
    """
    Strict demo account verification for training mode.
    Training mode must NEVER connect to, modify, or trade on a live account.
    """

    # Hardcoded demo indicators - these MUST be verified against MT5
    DEMO_TRADE_MODES = ["demo", "demo_account"]
    LIVE_TRADE_MODES = ["live", "real", "contest"]

    def __init__(self, mt5_adapter, log_dir: str = "./training/logs"):
        self.mt5 = mt5_adapter
        self.log_dir = Path(log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._bound_account_hash: Optional[str] = None
        self._bound_server: Optional[str] = None
        self._verification_cache: Optional[DemoAccountVerification] = None
        self._cache_expiry: Optional[datetime.datetime] = None

    def _hash_account_id(self, account_id: Union[str, int]) -> str:
        """Hash account ID for logging (never log actual account number)."""
        return hashlib.sha256(str(account_id).encode()).hexdigest()[:16]

    def _get_account_info(self) -> Optional[Dict]:
        """Get account info from MT5 via MCP."""
        try:
            # Try to call the actual MT5 adapter method directly
            if hasattr(self.mt5, 'get_account_info'):
                result = self.mt5.get_account_info()
                if result:
                    return result
            # Fallback to MCP call
            return self._call_mcp("get_account_info", {})
        except Exception as e:
            self._log_error("get_account_info", str(e))
            return None

    def _call_mcp(self, method: str, params: Dict) -> Dict:
        """Call MT5 MCP method - wrapper for actual MCP calls."""
        # This would call the actual MCP tool
        # In production, this would use the actual MCP client
        return {}

    def verify_demo_account(self) -> DemoAccountVerification:
        """
        Verify the MT5 account is a demo account.
        MUST be called before starting training and at critical checkpoints.

        Returns:
            DemoAccountVerification with verification result

        Raises:
            RuntimeError: If account cannot be verified as demo
        """
        verification_id = f"verify_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        # Get raw account info from MT5
        raw_response = self._get_account_info()

        if not raw_response:
            return DemoAccountVerification(
                is_demo=False,
                account_id="unknown",
                server="unknown",
                account_type=AccountType.UNKNOWN,
                broker="unknown",
                currency="unknown",
                balance=0.0,
                equity=0.0,
                trade_mode="unknown",
                permissions=[],
                symbols_available=[],
                verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                account_id_hash="",
                verification_id=verification_id,
                raw_response={},
                error="MT5_MCP_UNAVAILABLE: Cannot fetch account info from MT5"
            )

        # Extract account details
        account_id = str(raw_response.get("login", raw_response.get("account_id", "unknown")))
        server = str(raw_response.get("server", raw_response.get("trade_server", "unknown")))
        trade_mode = str(raw_response.get("trade_mode", raw_response.get("trade_mode_name", "unknown"))).lower()
        broker = str(raw_response.get("broker", raw_response.get("company", "unknown")))
        currency = str(raw_response.get("currency", "unknown"))
        balance = float(raw_response.get("balance", 0))
        equity = float(raw_response.get("equity", 0))

        # Hash account ID for logging
        account_id_hash = self._hash_account_id(account_id)

        # Determine account type
        is_demo = trade_mode in self.DEMO_TRADE_MODES
        is_live = trade_mode in self.LIVE_TRADE_MODES

        if is_demo:
            account_type = AccountType.DEMO
        elif is_live:
            account_type = AccountType.LIVE
        else:
            account_type = AccountType.UNKNOWN

        # Get permissions and symbols
        permissions = raw_response.get("permissions", [])
        symbols_available = []
        try:
            symbols_result = self.mt5.get_all_symbols()
            if isinstance(symbols_result, dict) and "symbols" in symbols_result:
                symbols_available = symbols_result["symbols"]
            elif isinstance(symbols_result, list):
                symbols_available = symbols_result
        except Exception:
            pass

        # Build verification result
        verification = DemoAccountVerification(
            is_demo=is_demo,
            account_id=account_id,
            server=server,
            account_type=account_type,
            broker=broker,
            currency=currency,
            balance=balance,
            equity=equity,
            trade_mode=trade_mode,
            permissions=permissions,
            symbols_available=symbols_available,
            verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            account_id_hash=account_id_hash,
            verification_id=verification_id,
            raw_response=raw_response
        )

        # Cache verification
        self._verification_cache = verification
        self._cache_expiry = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)

        # Bind account if not already bound
        if self._bound_account_hash is None:
            self._bound_account_hash = account_id_hash
            self._bound_server = server
            self._log_verification(verification)

        # Check if account is verified as demo
        if not is_demo:
            if account_type == AccountType.LIVE:
                self._log_error("verify_demo_account", "TRAINING_LIVE_ACCOUNT_BLOCKED: Account is LIVE - training blocked")
                raise RuntimeError("TRAINING_LIVE_ACCOUNT_BLOCKED: Account is LIVE - training blocked")
            else:
                self._log_error("verify_demo_account", "TRAINING_DEMO_ACCOUNT_NOT_VERIFIED: Account type unknown or not demo")
                raise RuntimeError("TRAINING_DEMO_ACCOUNT_NOT_VERIFIED: Account type unknown or not demo")

        return verification

    def assert_demo_account(self, context: str = "") -> DemoAccountVerification:
        """
        Assert that the account is a verified demo account.
        Must be called at every critical checkpoint in training execution.

        Args:
            context: Description of where this check is being called

        Returns:
            DemoAccountVerification if account is verified demo

        Raises:
            RuntimeError: If account cannot be verified as demo or has changed
        """
        # Check cache
        if self._verification_cache and self._cache_expiry and \
           datetime.datetime.now(datetime.timezone.utc) < self._cache_expiry:
            verification = self._verification_cache
        else:
            # Re-verify
            verification = self.verify_demo_account()

        # Check account binding
        if self._bound_account_hash and self._bound_account_hash != self._hash_account_id(verification.account_id):
            self._log_error("assert_demo_account", f"ACCOUNT_IDENTITY_CHANGED: Account ID changed from {self._bound_account_hash} to {self._hash_account_id(verification.account_id)}")
            raise RuntimeError("ACCOUNT_IDENTITY_CHANGED: Account ID has changed - circuit breaker activated")

        if self._bound_server and self._bound_server != verification.server:
            self._log_error("assert_demo_account", f"SERVER_CHANGED: Server changed from {self._bound_server} to {verification.server}")
            raise RuntimeError("SERVER_CHANGED: Trading server has changed - circuit breaker activated")

        if not verification.is_demo:
            raise RuntimeError("TRAINING_DEMO_ACCOUNT_NOT_VERIFIED: Account is not a verified demo account")

        return verification

    def bind_account(self, account_id: str, server: str) -> None:
        """Bind training to a specific demo account."""
        self._bound_account_hash = self._hash_account_id(account_id)
        self._bound_server = server

    def unbind_account(self) -> None:
        """Unbind training from account (e.g., on emergency stop)."""
        self._bound_account_hash = None
        self._bound_server = None

    def is_bound(self) -> bool:
        """Check if training is bound to an account."""
        return self._bound_account_hash is not None

    def get_bound_account_hash(self) -> Optional[str]:
        """Get hash of bound account ID."""
        return self._bound_account_hash

    def get_bound_server(self) -> Optional[str]:
        """Get bound server."""
        return self._bound_server

    def _log_verification(self, verification: DemoAccountVerification):
        """Log verification for audit."""
        log_entry = {
            "event": "demo_account_verified",
            "verification_id": verification.verification_id,
            "timestamp_utc": verification.verified_at_utc,
            "account_id_hash": verification.account_id_hash,
            "server": verification.server,
            "account_type": verification.account_type.value,
            "broker": verification.broker,
            "currency": verification.currency,
            "balance": verification.balance,
            "equity": verification.equity,
            "trade_mode": verification.trade_mode,
            "symbols_count": len(verification.symbols_available),
            "context": "training_start"
        }
        self._log_audit(log_entry)

    def _log_audit(self, entry: Dict):
        """Log audit entry."""
        log_file = self.log_dir / "audit.jsonl"
        try:
            with open(log_file, 'a') as f:
                f.write(json.dumps(entry, default=str) + '\n')
        except Exception:
            pass

    def _log_error(self, operation: str, error: str):
        """Log error for audit."""
        log_entry = {
            "event": "demo_account_error",
            "operation": operation,
            "error": error,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self._log_audit(log_entry)


class TrainingDemoGuard:
    """
    Context manager and decorator for demo account verification.
    Use to protect all training execution paths.
    """

    def __init__(self, guard: DemoAccountGuard, context: str = ""):
        self.guard = guard
        self.context = context
        self.verification = None

    def __enter__(self):
        self.verification = self.guard.assert_demo_account(self.context)
        return self.verification

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass

    def assert_demo(self) -> DemoAccountVerification:
        """Explicit assertion for use in functions."""
        return self.guard.assert_demo_account(self.context)


def assert_demo_account(guard: DemoAccountGuard, context: str = "") -> DemoAccountVerification:
    """
    Standalone function to assert demo account.
    Must be called at every critical checkpoint:
    1. Before starting the worker
    2. At the beginning of every analysis cycle
    3. Before creating an order ticket
    4. Immediately before placing an order
    5. Before modifying a position
    6. Before partially closing a position
    7. Before fully closing a position
    8. After reconnecting to MT5
    9. Whenever the account identity changes
    """
    return guard.assert_demo_account(context)


# Usage example:
# guard = DemoAccountGuard(mt5_adapter)
#
# # At startup
# guard.verify_demo_account()
#
# # In training cycle
# with TrainingDemoGuard(guard, "analysis_cycle") as verification:
#     # Safe to proceed with training
#     pass
#
# # Before order placement
# guard.assert_demo_account("before_order_placement")
# place_demo_order(...)


def create_demo_account_guard(mt5_adapter, log_dir: str = "./training/logs") -> DemoAccountGuard:
    """Factory function to create DemoAccountGuard."""
    return DemoAccountGuard(mt5_adapter, log_dir)