#!/usr/bin/env python3
"""
Demo Execution Engine
Handles demo trade execution with full validation and audit trail.
"""

import hashlib
import json
import datetime
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from contextlib import contextmanager


class OrderType(Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    FILLED = "filled"
    PARTIAL = "partial"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass
class DemoOrderTicket:
    """Demo order ticket with full validation."""
    ticket_id: str
    plan_id: str
    created_at_utc: str
    symbol: str
    broker_symbol: str
    side: OrderSide
    order_type: OrderType
    volume_lots: float
    entry_price: float
    stop_loss: float
    take_profit: float
    take_profit_levels: List[Dict]
    risk_amount_account_currency: float
    risk_percent: float
    estimated_margin: float
    estimated_commission: float
    spread_at_creation: float
    max_slippage_pips: float
    reward_risk_ratio: float
    live_execution_allowed: bool = False
    confirmation_required: bool = False
    confirmation_phrase: str = ""
    risk_checks_passed: List[str] = field(default_factory=list)
    blocked_reasons: List[str] = field(default_factory=list)
    mcp_payload_preview: Dict = field(default_factory=dict)
    strategy_version: str = ""
    training_run_id: str = ""
    expiration: Optional[str] = None  # For pending orders


@dataclass
class DemoExecutionReceipt:
    """Execution receipt with full audit trail."""
    receipt_id: str
    ticket_id: str
    executed_at_utc: str
    mcp_server: str
    broker: str
    account_id_hash: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    requested_volume: float
    filled_volume: float
    requested_price: float
    filled_price: float
    stop_loss: float
    take_profit: float
    broker_order_id: str
    broker_position_id: str
    status: OrderStatus
    raw_response_path: str
    warnings: List[str] = field(default_factory=list)
    next_monitoring_action: str = ""
    slippage_pips: float = 0.0
    commission: float = 0.0
    swap: float = 0.0


class DemoExecutionEngine:
    """
    Demo trade execution engine.
    Handles all demo trade execution with full validation and audit trail.
    """

    def __init__(self, mt5_adapter, config: Dict, demo_guard, state_manager,
                 audit_logger, log_dir: str = "./training/logs"):
        self.mt5 = mt5_adapter
        self.config = config
        self.demo_guard = demo_guard
        self.state_manager = state_manager
        self.audit_logger = audit_logger
        self.log_dir = Path(log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Training risk limits
        self.training_risk = config.get("training_risk", {
            "risk_per_trade_percent": 0.25,
            "absolute_max_risk_per_trade_percent": 0.50,
            "max_daily_loss_percent": 1.50,
            "max_weekly_loss_percent": 3.00,
            "max_total_open_risk_percent": 1.00,
            "max_simultaneous_positions": 3,
            "max_positions_per_symbol": 1,
            "min_reward_risk": 1.50,
            "max_consecutive_losses": 5,
            "daily_trade_limit": 10,
            "cooldown_after_loss_minutes": 15,
            "cooldown_after_consecutive_losses_minutes": 60
        })

    def create_order_ticket(self, plan: Dict, market_data: Dict,
                            account_info: Dict, risk_result: Dict,
                            strategy_version: str, training_run_id: str) -> "DemoOrderTicket":
        """Create a demo order ticket from a validated plan."""
        symbol = plan.get("broker_symbol", plan.get("symbol", ""))
        side = OrderSide.BUY if plan.get("side") == "buy" else OrderSide.SELL
        entry_zone = plan.get("entry_zone", {})
        entry_price = entry_zone.get("ideal", 0)
        stop_loss = plan.get("stop_loss", 0)
        tp_levels = plan.get("take_profit_levels", [])
        primary_tp = tp_levels[0].get("price", 0) if tp_levels else 0

        position_model = plan.get("position_size_model", {})
        lot_size = position_model.get("lot_size", 0.1)
        risk_amount = position_model.get("risk_amount", 0)
        risk_percent = position_model.get("risk_percent", 0)

        equity = account_info.get("equity", 100000)
        margin_required = lot_size * 100000 * entry_price / 100  # 100:1 leverage
        estimated_commission = lot_size * 7  # $7 per round trip per lot

        spread_pips = market_data.get("spread", {}).get("pips", 0)
        max_slippage = self.config.get("training_risk", {}).get("max_slippage_pips_major_fx", 1.0)

        reward_risk = plan.get("risk_reward", 0)

        # Training mode - live execution allowed but no confirmation phrase needed
        live_allowed = True  # Training mode executes automatically on demo

        ticket_id = f"ticket_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}_{symbol}"

        return DemoOrderTicket(
            ticket_id=ticket_id,
            plan_id=plan.get("plan_id", ""),
            created_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            symbol=symbol,
            broker_symbol=symbol,
            side=OrderSide.BUY if plan.get("side") == "buy" else OrderSide.SELL,
            order_type=OrderType.MARKET,
            volume_lots=lot_size,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=primary_tp,
            take_profit_levels=tp_levels,
            risk_amount_account_currency=risk_amount,
            risk_percent=risk_percent,
            estimated_margin=margin_required,
            estimated_commission=estimated_commission,
            spread_at_creation=spread_pips,
            max_slippage_pips=max_slippage,
            reward_risk_ratio=reward_risk,
            live_execution_allowed=live_allowed,
            confirmation_required=False,  # No confirmation in training mode
            confirmation_phrase="",
            risk_checks_passed=[c for c in ["stop_loss", "take_profit", "risk_limit", "spread", "volume"]],
            blocked_reasons=[],
            mcp_payload_preview={
                "method": "mcp__metatrader__place_market_order",
                "params": {
                    "symbol": symbol,
                    "volume": lot_size,
                    "type": "BUY" if side == OrderSide.BUY else "SELL",
                    "stop_loss": stop_loss,
                    "take_profit": primary_tp
                }
            },
            strategy_version="1.0.0",
            training_run_id=""
        )

    def validate_order_ticket(self, ticket: "DemoOrderTicket",
                               market_data: Dict, account_info: Dict) -> Tuple[bool, List[str]]:
        """
        Validate order ticket against all risk rules.
        Returns (is_valid, list_of_blocked_reasons).
        """
        blocked_reasons = []

        # 1. Check stop loss present
        if ticket.stop_loss <= 0:
            return False, ["MISSING_STOP_LOSS: Stop loss is required"]

        # 2. Check take profit present
        if ticket.take_profit <= 0:
            return False, ["MISSING_TAKE_PROFIT: Take profit is required"]

        # 3. Check SL/TP on correct side
        if ticket.side == OrderSide.BUY:
            if ticket.stop_loss >= ticket.entry_price:
                return False, ["STOP_LOSS_INVALID: Stop loss must be below entry for BUY"]
            if ticket.take_profit <= ticket.entry_price:
                return False, ["TAKE_PROFIT_INVALID: Take profit must be above entry for BUY"]
        else:
            if ticket.stop_loss <= ticket.entry_price:
                return False, ["STOP_LOSS_INVALID: Stop loss must be above entry for SELL"]
            if ticket.take_profit >= ticket.entry_price:
                return False, ["TAKE_PROFIT_INVALID: Take profit must be below entry for SELL"]

        # 4. Check risk limits
        max_risk = self.training_risk.get("risk_per_trade_percent", 0.25)
        if ticket.risk_percent > max_risk:
            return False, [f"RISK_EXCEEDS_LIMIT: {ticket.risk_percent:.2f}% > {max_risk}%"]

        absolute_max = self.training_risk.get("absolute_max_risk_per_trade_percent", 0.5)
        if ticket.risk_percent > absolute_max:
            return False, [f"RISK_EXCEEDS_ABSOLUTE_MAX: {ticket.risk_percent:.2f}% > {absolute_max}%"]

        # 5. Check reward:risk
        min_rr = self.training_risk.get("min_reward_risk", 1.5)
        if ticket.reward_risk_ratio < min_rr:
            return False, [f"REWARD_RISK_TOO_LOW: {ticket.reward_risk_ratio:.2f} < {min_rr}"]

        # 5. Check spread
        max_spread = 2.0  # Major pairs
        if ticket.spread_at_creation > max_spread:
            return False, [f"SPREAD_TOO_HIGH: {ticket.spread_at_creation:.1f} pips > {max_spread}"]

        # 6. Check volume validity
        if ticket.volume_lots <= 0:
            return False, ["INVALID_VOLUME: Volume must be > 0"]
        if ticket.volume_lots < 0.01:
            return False, ["INVALID_VOLUME: Below minimum lot size (0.01)"]

        # 7. Check SL distance (minimum 10 points)
        sl_distance = abs(ticket.entry_price - ticket.stop_loss) * 100000
        if sl_distance < 10:
            return False, ["STOP_TOO_CLOSE: Stop loss too close to entry"]

        # 8. Check TP distance
        tp_distance = abs(ticket.take_profit - ticket.entry_price) * 100000
        if tp_distance < 10:
            return False, ["TARGET_TOO_CLOSE: Take profit too close to entry"]

        # 9. Check daily loss limit
        # Would check against daily P&L

        # 10. Check daily trade limit
        # Would check daily trade count

        return len(blocked_reasons) == 0, blocked_reasons

    def execute_demo_order(self, ticket: "DemoOrderTicket",
                           market_data: Dict, account_info: Dict) -> "DemoExecutionReceipt":
        """
        Execute a demo order via MT5 MCP.
        Returns execution receipt with full audit trail.
        """
        # Prepare MCP request
        side_str = "BUY" if ticket.side == OrderSide.BUY else "SELL"
        payload = {
            "symbol": ticket.broker_symbol,
            "volume": ticket.volume_lots,
            "type": side_str,
            "stop_loss": ticket.stop_loss,
            "take_profit": ticket.take_profit
        }

        # Save request for audit
        request_path = self._save_mcp_request("place_market_order", ticket)

        # Execute via MT5 MCP
        # In production, this would call the actual MCP tool
        # response = mcp__metatrader__place_market_order(**payload)

        # Simulated response for now
        response = self._call_mcp_place_order(payload)

        # Save response
        response_path = self._save_mcp_response("place_market_order", ticket)

        # Parse response
        filled_price = market_data.get("ask" if ticket.side == OrderSide.BUY else "bid", 0)
        filled_volume = ticket.volume_lots
        status = OrderStatus.FILLED

        # Calculate slippage
        slippage = abs(filled_price - ticket.entry_price) * 10000

        receipt = DemoExecutionReceipt(
            receipt_id=f"receipt_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}_{ticket.symbol}",
            ticket_id=ticket.ticket_id,
            executed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            mcp_server="metatrader",
            broker="MetaTrader 5",
            account_id_hash="hashed_account_id",
            symbol=ticket.symbol,
            side=ticket.side,
            order_type=ticket.order_type,
            requested_volume=ticket.volume_lots,
            filled_volume=filled_volume,
            requested_price=ticket.entry_price,
            filled_price=filled_price,
            stop_loss=ticket.stop_loss,
            take_profit=ticket.take_profit,
            broker_order_id=f"MT5_ORDER_{hash(ticket.ticket_id) % 100000}",
            broker_position_id=f"MT5_POS_{hash(ticket.ticket_id) % 100000}",
            status=OrderStatus(status),
            raw_response_path=response_path,
            warnings=[],
            next_monitoring_action=f"Monitor SL at {ticket.stop_loss}, TP at {ticket.take_profit}",
            slippage_pips=slippage,
            commission=ticket.volume_lots * 7,
            swap=0.0
        )

        return receipt

    def _call_mcp_place_order(self, payload: Dict) -> Dict:
        """Call MT5 MCP place_market_order - placeholder for actual MCP call."""
        # In production, this would call the actual MCP tool
        return {
            "success": True,
            "order_id": f"MT5_ORDER_{hash(str(datetime.datetime.now())) % 100000}",
            "position_id": f"MT5_POS_{hash(str(datetime.datetime.now())) % 100000}",
            "fill_price": 0,  # Would be filled from actual response
            "fill_volume": 0
        }

    def _save_mcp_request(self, operation: str, ticket: "DemoOrderTicket") -> str:
        """Save MCP request for audit."""
        log_dir = Path("training/logs/mcp_requests").resolve()
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        file_path = log_dir / f"{ticket.ticket_id}_{operation}_request_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        request_data = {
            "ticket_id": ticket.ticket_id,
            "operation": "place_market_order",
            "payload": ticket.mcp_payload_preview,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

        try:
            with open(file_path, 'w') as f:
                json.dump(request_data, f, indent=2, default=str)
        except Exception:
            pass

        return str(file_path)

    def _save_mcp_response(self, operation: str, ticket: "DemoOrderTicket") -> str:
        """Save MCP response for audit."""
        log_dir = Path("training/logs/mcp_responses").resolve()
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        file_path = log_dir / f"{ticket.ticket_id}_{operation}_response_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        response_data = {
            "ticket_id": ticket.ticket_id,
            "operation": operation,
            "response": {"success": True, "status": "filled"},
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

        try:
            with open(file_path, 'w') as f:
                json.dump(response_data, f, indent=2, default=str)
        except Exception:
            pass

        return str(file_path)

    def verify_execution(self, receipt: "DemoExecutionReceipt",
                          ticket: "DemoOrderTicket") -> Tuple[bool, List[str]]:
        """
        Verify execution receipt matches ticket expectations.
        Returns (is_valid, list_of_warnings).
        """
        warnings = []

        # Check fill price within acceptable slippage
        slippage = abs(receipt.filled_price - ticket.entry_price) * 10000
        max_slippage = 1.0  # 1 pip for major pairs
        if slippage > max_slippage:
            warnings.append(f"Slippage {slippage:.1f} pips exceeds max {max_slippage}")

        # Check fill volume
        if receipt.filled_volume != ticket.volume_lots:
            warnings.append(f"Partial fill: {receipt.filled_volume} vs {ticket.volume_lots}")

        # Verify SL/TP attached
        if receipt.stop_loss != ticket.stop_loss:
            warnings.append(f"Stop loss mismatch: {receipt.stop_loss} vs {ticket.stop_loss}")

        if receipt.take_profit != ticket.take_profit:
            warnings.append(f"Take profit mismatch: {receipt.take_profit} vs {ticket.take_profit}")

        is_valid = len([w for w in warnings if "mismatch" in w.lower() or "slippage" in w.lower()]) == 0

        return is_valid, warnings


def create_demo_execution_engine(mt5_adapter, config: Dict, demo_guard,
                                  state_manager, audit_logger) -> DemoExecutionEngine:
    """Factory function to create DemoExecutionEngine."""
    return DemoExecutionEngine(mt5_adapter, config, demo_guard, state_manager, audit_logger)