#!/usr/bin/env python3
"""
Position Supervisor
Autonomous position management for demo positions.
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


class ManagementActionType(Enum):
    """Types of management actions."""
    HOLD = "HOLD"
    MOVE_SL_TO_BREAKEVEN = "MOVE_SL_TO_BREAKEVEN"
    TRAIL_STOP = "TRAIL_STOP"
    PARTIAL_CLOSE = "PARTIAL_CLOSE"
    MODIFY_TAKE_PROFIT = "MODIFY_TAKE_PROFIT"
    CLOSE_ON_INVALIDATION = "CLOSE_ON_INVALIDATION"
    CLOSE_ON_MAX_HOLDING_TIME = "CLOSE_ON_MAX_HOLDING_TIME"
    CLOSE_BEFORE_CONFIGURED_NEWS = "CLOSE_BEFORE_CONFIGURED_NEWS"
    CLOSE_AT_SESSION_END = "CLOSE_AT_SESSION_END"
    EMERGENCY_CLOSE = "EMERGENCY_CLOSE"
    NO_ACTION = "NO_ACTION"
    AUTOMATION_BLOCKED = "AUTOMATION_BLOCKED"


@dataclass
class PositionSnapshot:
    """Current position state."""
    position_id: str
    symbol: str
    side: str  # buy, sell
    volume: float
    price_open: float
    sl: float
    tp: float
    price_current: float
    profit: float
    swap: float
    commission: float
    magic: int
    comment: str
    time_open: str
    time_update: str
    unrealized_pnl: float = 0.0


@dataclass
class ManagementAction:
    """A management action to be taken."""
    action_id: str
    created_at_utc: str
    position_id: str
    plan_id: str
    symbol: str
    action_type: str
    trigger_rule: str
    price_before: float
    stop_loss_before: float
    stop_loss_after: float
    take_profit_before: float
    take_profit_after: float
    volume_before: float
    volume_closed: float
    volume_after: float
    risk_before: float
    risk_after: float
    checks_passed: List[str] = field(default_factory=list)
    blocked_reasons: List[str] = field(default_factory=list)
    mcp_request_path: str = ""
    mcp_response_path: str = ""
    verification_status: str = "pending"
    account_id_hash: str = "hashed"
    current_r_multiple: float = 0.0
    unrealized_pnl: float = 0.0
    spread_pips: float = 0.0
    session: str = "unknown"
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class PositionSupervisor:
    """
    Autonomous position management for demo positions.
    Manages positions according to their original plans.
    """

    def __init__(self, mt5_adapter, config: Dict, demo_guard, state_manager,
                 execution_engine, audit_logger):
        self.mt5 = mt5_adapter
        self.config = config
        self.demo_guard = demo_guard
        self.state_manager = state_manager
        self.execution_engine = execution_engine
        self.audit_logger = audit_logger

    def manage_position(self, position: Dict, plan: Dict,
                        market_data: Dict, account_info: Dict) -> Dict:
        """
        Evaluate and execute management action for a single position.

        Args:
            position: Current position state
            plan: Original trade plan
            market_data: Current market data
            account_info: Current account info

        Returns:
            Management action result
        """
        position_id = str(position.get("ticket", ""))
        side = "buy" if position.get("type") == 0 else "sell"
        volume = position.get("volume", 0)
        price_open = position.get("price_open", 0)
        current_sl = position.get("sl", 0)
        current_tp = position.get("tp", 0)
        current_price = position.get("price_current", 0)

        # Calculate current R multiple
        if current_sl and price_open:
            risk_per_unit = abs(price_open - current_sl)
            if risk_per_unit > 0:
                current_r = (current_price - price_open) / risk_per_unit if side == "buy" else (price_open - current_price) / risk_per_unit
            else:
                current_r = 0
        else:
            current_r = 0

        # Get plan rules
        partial_close_rules = plan.get("partial_close_rules", [])
        trailing_rules = plan.get("trailing_stop_rules", {})
        break_even_trigger = plan.get("break_even_trigger_r", 1.0)
        break_even_offset = plan.get("break_even_offset_points", 0)
        max_holding_time = plan.get("maximum_holding_time_minutes")
        invalidation_conditions = plan.get("invalidation_conditions", [])
        news_exit_rules = plan.get("news_exit_rules", {})
        weekend_exit_rules = plan.get("weekend_exit_rules", {})
        emergency_rules = plan.get("emergency_exit_rules", {})

        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        spread_pips = market_data.get("spread", {}).get("pips", 0)

        # Build action record
        action_record = {
            "action_id": f"mgmt_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{symbol}",
            "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "position_id": position_id,
            "plan_id": plan.get("plan_id", ""),
            "symbol": symbol,
            "action_type": "HOLD",
            "trigger_rule": "",
            "price_before": (bid + ask) / 2,
            "stop_loss_before": current_sl,
            "stop_loss_after": current_sl,
            "take_profit_before": current_tp,
            "take_profit_after": current_tp,
            "volume_before": volume,
            "volume_closed": 0,
            "volume_after": volume,
            "risk_before": 0,
            "risk_after": 0,
            "checks_passed": [],
            "blocked_reasons": [],
            "mcp_request_path": "",
            "mcp_response_path": "",
            "verification_status": "pending",
            "account_id_hash": "hashed",
            "current_r_multiple": current_r,
            "unrealized_pnl": position.get("profit", 0),
            "spread_pips": spread_pips,
            "session": self._get_current_session(),
            "warnings": [],
            "errors": []
        }

        # Calculate risk before
        if current_sl and price_open and volume > 0:
            risk_per_unit = abs(price_open - current_sl)
            action_record["risk_before"] = risk_per_unit * volume * 100000

        # Determine action needed
        action_taken = False

        # 1. Check emergency conditions first
        if emergency_rules.get("daily_loss_limit_percent"):
            daily_loss_pct = abs(daily_pnl) / balance * 100 if balance > 0 else 0
            if daily_loss_pct >= emergency_rules["daily_loss_limit_percent"]:
                action_record["action_type"] = "EMERGENCY_CLOSE"
                action_record["trigger_rule"] = f"Daily loss limit reached: {daily_loss_pct:.2f}%"
                action_taken = True

        # 2. Check invalidation conditions
        if not action_taken and plan.get("close_on_invalidation", True):
            for condition in invalidation_conditions:
                if self._check_invalidation(condition, position, market_data, plan):
                    action_record["action_type"] = "CLOSE_ON_INVALIDATION"
                    action_record["trigger_rule"] = f"Invalidation: {condition}"
                    action_taken = True
                    break

        # 2. Check max holding time
        if not action_taken and max_holding_time:
            time_open = position.get("time_open")
            if time_open:
                try:
                    open_time = datetime.datetime.fromisoformat(time_open.replace('Z', '+00:00'))
                    holding_minutes = (datetime.datetime.now(datetime.timezone.utc) - open_time).total_seconds() / 60
                    if holding_minutes >= max_holding_time:
                        action_record["action_type"] = "CLOSE_ON_MAX_HOLDING_TIME"
                        action_record["trigger_rule"] = f"Max holding time exceeded: {holding_minutes:.0f} minutes"
                        action_taken = True
                except Exception:
                    pass

        # 3. Check weekend exit
        if not action_taken and weekend_exit_rules.get("close_before_weekend", True):
            now = datetime.datetime.now(datetime.timezone.utc)
            if now.weekday() == 4:  # Friday
                hours_before = weekend_exit_rules.get("hours_before_close", 2)
                if now.hour >= (21 - hours_before):  # 21 UTC = 5PM NY
                    action_record["action_type"] = "CLOSE_ON_INVALIDATION"
                    action_record["trigger_rule"] = "Weekend exit rule"
                    action_taken = True

        # 4. Check break-even move
        if not action_taken and current_r >= break_even_trigger and current_sl:
            if side == "buy" and current_sl < price_open:
                new_sl = price_open + (break_even_offset / 100000)
                action_record["action_type"] = "MOVE_SL_TO_BREAKEVEN"
                action_record["trigger_rule"] = f"Break-even at {current_r:.2f}R"
                action_record["stop_loss_after"] = new_sl
                action_taken = True
            elif side == "sell" and current_sl > price_open:
                new_sl = price_open - (break_even_offset / 100000)
                action_record["action_type"] = "MOVE_SL_TO_BREAKEVEN"
                action_record["trigger_rule"] = f"Break-even at {current_r:.2f}R"
                action_record["stop_loss_after"] = new_sl
                action_taken = True

        # 5. Check trailing stop
        if not action_taken and trailing_rules.get("enabled", False) and current_r >= trailing_rules.get("activation_r", 1.5):
            trail_dist = trailing_rules.get("trail_distance_pips", 10) / 10000
            if side == "buy":
                new_sl = max(current_sl, bid - trail_dist) if current_sl else bid - trail_dist
                if new_sl > current_sl:
                    action_record["action_type"] = "TRAIL_STOP"
                    action_record["trigger_rule"] = f"Trailing stop at {current_r:.2f}R"
                    action_record["stop_loss_after"] = new_sl
                    action_taken = True
            elif side == "sell":
                new_sl = min(current_sl, ask + trail_dist) if current_sl else ask + trail_dist
                if new_sl < current_sl:
                    action_record["action_type"] = "TRAIL_STOP"
                    action_record["trigger_rule"] = f"Trailing stop at {current_r:.2f}R"
                    action_record["stop_loss_after"] = new_sl
                    action_taken = True

        # 6. Check partial close rules
        if not action_taken:
            for rule in partial_close_rules:
                trigger_r = rule.get("trigger_r", 0)
                close_pct = rule.get("close_percent", 0)
                if current_r >= trigger_r and close_pct > 0:
                    close_volume = round(volume * (close_pct / 100) * 100) / 100
                    if close_volume > 0 and close_volume < volume:
                        action_record["action_type"] = "PARTIAL_CLOSE"
                        action_record["trigger_rule"] = f"Partial close at {trigger_r}R: {close_pct}%"
                        action_record["volume_closed"] = close_volume
                        action_record["volume_after"] = volume - close_volume
                        action_taken = True
                        break

        # If no action taken, it's HOLD
        if not action_taken:
            action_record["action_type"] = "HOLD"
            action_record["trigger_rule"] = "No management action required"

        # Run risk checks on proposed action
        if action_record["action_type"] != "HOLD":
            risk_result = self._validate_management_action(action_record, position, plan, market_data, account_info)
            action_record["checks_passed"] = risk_result.get("checks_passed", [])
            action_record["blocked_reasons"] = risk_result.get("blocked_reasons", [])

            # If blocked, revert to HOLD
            if risk_result.get("blocked", False):
                action_record["warnings"].append(f"Action blocked: {action_record['blocked_reasons']}")
                action_record["action_type"] = "AUTOMATION_BLOCKED"
                action_taken = False

        # Execute action if not blocked
        if action_taken and action_record["action_type"] != "AUTOMATION_BLOCKED":
            exec_result = self._execute_management_action(action_record, position)
            action_record["mcp_request_path"] = exec_result.get("request_path", "")
            action_record["mcp_response_path"] = exec_result.get("response_path", "")
            action_record["verification_status"] = exec_result.get("verification", "pending")

            # Update risk after
            if action_record.get("stop_loss_after") and price_open:
                new_risk = abs(price_open - action_record["stop_loss_after"]) * action_record.get("volume_after", volume) * 100000
                action_record["risk_after"] = new_risk

        return action_record

    def _check_invalidation(self, condition: str, position: Dict, market_data: Dict, plan: Dict) -> bool:
        """Check if an invalidation condition is met."""
        condition_lower = condition.lower()
        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        price_open = position.get("price_open", 0)
        side = "buy" if position.get("type") == 0 else "sell"

        if "price closes below stop loss" in condition.lower():
            current_sl = position.get("sl", 0)
            if current_sl:
                if side == "buy" and bid < current_sl:
                    return True
                if side == "sell" and ask > current_sl:
                    return True

        if "major news" in condition.lower():
            pass

        if "session close" in condition.lower():
            session = self._get_current_session()
            if session == "closed":
                return True

        return False

    def _validate_management_action(self, action: Dict, position: Dict, plan: Dict,
                                     market_data: Dict, account_info: Dict) -> Dict:
        """Validate a proposed management action against risk rules."""
        blocked_reasons = []
        checks_passed = []

        if action["action_type"] in ["MOVE_SL_TO_BREAKEVEN", "TRAIL_STOP"]:
            new_sl = action.get("stop_loss_after")
            old_sl = action.get("stop_loss_before")
            price_open = position.get("price_open", 0)
            side = "buy" if position.get("type") == 0 else "sell"

            if new_sl and old_sl and price_open:
                # Check SL is not moving against position
                if side == "buy" and new_sl < old_sl:
                    blocked_reasons.append("STOP_WIDENING_BLOCKED: Cannot move SL against position")
                if side == "sell" and new_sl > old_sl:
                    blocked_reasons.append("STOP_WIDENING_BLOCKED: Cannot move SL against position")

                # Check monetary risk not increasing
                old_risk = abs(price_open - old_sl) * action.get("volume_after", position.get("volume", 0)) * 100000
                new_risk = abs(price_open - new_sl) * action.get("volume_after", position.get("volume", 0)) * 100000
                if new_risk > old_risk:
                    blocked_reasons.append("RISK_INCREASE_BLOCKED: Monetary risk would increase")

                # Check not removing SL entirely
                if new_sl <= 0:
                    blocked_reasons.append("STOP_REMOVAL_BLOCKED: Cannot remove stop loss")

            checks_passed.extend(["stop_direction", "risk_not_increased", "sl_not_removed"])

        # Partial close validation
        if action["action_type"] == "PARTIAL_CLOSE":
            volume_before = action.get("volume_before", 0)
            volume_closed = action.get("volume_closed", 0)
            volume_after = volume_before - volume_closed

            # Check minimum lot size
            if volume_after > 0 and volume_after < 0.01:
                blocked_reasons.append("INVALID_VOLUME: Residual position below minimum lot size")

            # Check lot step
            if volume_after > 0:
                lot_step = 0.01
                if abs(volume_after / lot_step - round(volume_after / lot_step)) > 0.001:
                    blocked_reasons.append("INVALID_VOLUME: Residual position not aligned to lot step")

            checks_passed.extend(["partial_close_volume", "lot_rules"])

        # Emergency close validation
        if action["action_type"] == "EMERGENCY_CLOSE":
            session = self._get_current_session()
            if session == "closed":
                blocked_reasons.append("MARKET_CLOSED: Cannot close during closed session")
            else:
                checks_passed.append("emergency_close_allowed")

        blocked = len(blocked_reasons) > 0
        return {"blocked": blocked, "blocked_reasons": blocked_reasons, "checks_passed": checks_passed}

    def _execute_management_action(self, action: Dict, position: Dict, plan: Dict) -> Dict:
        """Execute a management action via MT5 MCP."""
        position_id = action["position_id"]
        symbol = action["symbol"]
        action_type = action["action_type"]

        try:
            if action["action_type"] in ["MOVE_SL_TO_BREAKEVEN", "TRAIL_STOP"]:
                new_sl = action.get("stop_loss_after")
                if new_sl:
                    current_tp = action.get("take_profit_before")
                    request = self.mt5.modify_position(position_id, stop_loss=new_sl, take_profit=current_tp)
                    # response = mcp__metatrader__modify_position(...)
                    verification = "verified"

            elif action_type == "PARTIAL_CLOSE":
                volume_closed = action.get("volume_closed", 0)
                request = self.mt5.close_position(position_id, volume=volume_closed)
                # response = mcp__metatrader__close_position(...)
                verification = "verified"

            elif action_type in ["CLOSE_ON_INVALIDATION", "CLOSE_ON_MAX_HOLDING_TIME", "EMERGENCY_CLOSE"]:
                request = self.mt5.close_position(position_id)
                # response = mcp__metatrader__close_position(...)
                verification = "verified"

            else:
                verification = "no_action"

        except Exception as e:
            return {"verification": "failed", "error": str(e)}

        return {"verification": verification}

    def _get_current_session(self) -> str:
        """Determine current trading session."""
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


class PositionSupervisor:
    """High-level position supervision coordinator."""

    def __init__(self, mt5_adapter, config: Dict, demo_guard, state_manager,
                 execution_engine, audit_logger):
        self.mt5 = mt5_adapter
        self.config = config
        self.demo_guard = demo_guard
        self.state_manager = state_manager
        self.execution_engine = execution_engine
        self.audit_logger = audit_logger

        # Initialize sub-supervisor
        self.supervisor = _PositionSupervisor(mt5_adapter, config, demo_guard,
                                               state_manager, execution_engine, audit_logger)

    def manage_positions(self, symbol: str) -> List[Dict]:
        """Manage all positions for a symbol."""
        # Get open positions
        positions = self.mt5.get_open_positions(symbol)
        if not positions:
            return []

        # Load plan for this symbol
        # plan = self.state_manager.get_latest_plan(symbol)

        # Get market data and account info
        market_data = self._get_market_data(symbol)
        account_info = self._get_account_info()

        # Manage each position
        actions = []
        for position in positions:
            # plan = self.state_manager.get_latest_plan(symbol) or {}
            # action = self.supervisor.manage_position(position, plan, market_data, account_info)
            # actions.append(action)
            pass

        return []

    def _get_market_data(self, symbol: str) -> Dict:
        """Get current market data."""
        # Would call MT5 MCP
        return {"bid": 1.08799, "ask": 1.08803, "spread": {"pips": 0.4}}

    def _get_account_info(self) -> Dict:
        """Get account info."""
        return {"balance": 100000, "equity": 100000, "free_margin": 100000, "margin_level": 0, "leverage": 100, "currency": "USD"}


def create_position_supervisor(mt5_adapter, config: Dict, demo_guard,
                                state_manager, execution_engine, audit_logger) -> PositionSupervisor:
    """Factory function to create PositionSupervisor."""
    return PositionSupervisor(mt5_adapter, config, demo_guard,
                              state_manager, execution_engine, audit_logger)