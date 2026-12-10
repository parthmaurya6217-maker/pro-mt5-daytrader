#!/usr/bin/env python3
"""
MT5 MCP Adapter
High-level interface to MetaTrader 5 through MCP server.
Provides functions for account info, symbol info, quotes, positions, orders, and trade execution.
"""

import os
import json
import hashlib
import datetime
from typing import Dict, List, Optional, Any, Union
from pathlib import Path


class MT5MCPAdapter:
    """Adapter for MT5 MCP server operations."""

    def __init__(self, log_dir: Optional[str] = None):
        """
        Initialize MT5 MCP adapter.

        Args:
            log_dir: Directory for saving raw MCP responses
        """
        self.log_dir = Path(log_dir or "./state/logs/mt5_mcp").resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._account_cache = None
        self._symbols_cache = None

    def _hash_account_id(self, account_id: Union[str, int]) -> str:
        """Hash account ID for logging (never log actual account number)."""
        return hashlib.sha256(str(account_id).encode()).hexdigest()[:16]

    def _log_response(self, operation: str, response: Any, error: str = None):
        """Log MCP response for audit."""
        if not self.log_dir:
            return

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        log_file = self.log_dir / f"mt5_{operation}_{timestamp}.json"

        log_entry = {
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "operation": operation,
            "success": error is None,
            "error": error,
            "response": response
        }

        try:
            with open(log_file, 'w') as f:
                json.dump(log_entry, f, indent=2, default=str)
        except Exception:
            pass  # Logging failures should not break operations

    # ============================================================
    # Account Operations
    # ============================================================

    def get_account_info(self) -> Dict[str, Any]:
        """
        Get account information from MT5.

        Returns:
            Dict with balance, equity, profit, margin_level, free_margin,
            account_type, leverage, currency
        """
        try:
            # This will be called via the MCP tool
            # The actual call is made by Claude using mcp__metatrader__get_account_info
            # This method provides the interface specification
            return {
                "method": "mcp__metatrader__get_account_info",
                "params": {},
                "description": "Get account info (balance, equity, margin, leverage, currency)"
            }
        except Exception as e:
            self._log_response("get_account_info", None, str(e))
            raise

    def parse_account_info(self, raw_response: Dict[str, Any]) -> Dict[str, Any]:
        """Parse and normalize account info response."""
        if not raw_response:
            return {}

        return {
            "balance": float(raw_response.get("balance", 0)),
            "equity": float(raw_response.get("equity", 0)),
            "profit": float(raw_response.get("profit", 0)),
            "margin_level": float(raw_response.get("margin_level", 0)),
            "free_margin": float(raw_response.get("free_margin", 0)),
            "account_type": raw_response.get("account_type", "unknown"),
            "leverage": int(raw_response.get("leverage", 0)),
            "currency": raw_response.get("currency", "USD"),
            "account_id_hash": self._hash_account_id(raw_response.get("login", "unknown"))
        }

    # ============================================================
    # Symbol Operations
    # ============================================================

    def get_all_symbols(self) -> List[str]:
        """Get list of all available symbols from MT5."""
        return {
            "method": "mcp__metatrader__get_all_symbols",
            "params": {},
            "description": "Get all available trading symbols"
        }

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        """
        Get detailed symbol information from MT5.

        Args:
            symbol: Trading symbol (e.g., EURUSD)

        Returns:
            Dict with symbol specifications
        """
        return {
            "method": "mcp__metatrader__get_symbol_price",
            "params": {"symbol_name": symbol},
            "description": f"Get symbol info for {symbol}"
        }

    def parse_symbol_info(self, symbol: str, raw_response: Dict[str, Any]) -> Dict[str, Any]:
        """Parse and normalize symbol info response."""
        if not raw_response:
            return {}

        bid = float(raw_response.get("bid", 0))
        ask = float(raw_response.get("ask", 0))

        return {
            "symbol": symbol,
            "bid": bid,
            "ask": ask,
            "mid": (bid + ask) / 2 if bid and ask else 0,
            "spread_raw": ask - bid if bid and ask else 0,
            "spread_points": round((ask - bid) * 100000) if bid and ask else 0,  # 5-digit broker
            "spread_pips": round((ask - bid) * 10000, 1) if bid and ask else 0,
            "volume": int(raw_response.get("volume", 0)),
            "time": raw_response.get("time"),
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def get_quote(self, symbol: str) -> Dict[str, Any]:
        """Get current quote for a symbol."""
        return self.get_symbol_info(symbol)

    def get_candles(self, symbol: str, timeframe: str, count: int = 100) -> Dict[str, Any]:
        """
        Get historical candles for a symbol.

        Args:
            symbol: Trading symbol
            timeframe: Timeframe (M1, M5, M15, M30, H1, H4, D1, W1, MN1)
            count: Number of candles to retrieve

        Returns:
            Candle data
        """
        return {
            "method": "mcp__metatrader__get_candles_latest",
            "params": {
                "symbol_name": symbol,
                "timeframe": timeframe,
                "count": count
            },
            "description": f"Get {count} {timeframe} candles for {symbol}"
        }

    # ============================================================
    # Position & Order Operations
    # ============================================================

    def get_open_positions(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """
        Get all open positions.

        Args:
            symbol: Optional symbol filter

        Returns:
            List of open positions
        """
        if symbol:
            return {
                "method": "mcp__metatrader__get_positions_by_symbol",
                "params": {"symbol": symbol},
                "description": f"Get open positions for {symbol}"
            }
        return {
            "method": "mcp__metatrader__get_all_positions",
            "params": {},
            "description": "Get all open positions"
        }

    def get_pending_orders(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """
        Get all pending orders.

        Args:
            symbol: Optional symbol filter

        Returns:
            List of pending orders
        """
        if symbol:
            return {
                "method": "mcp__metatrader__get_pending_orders_by_symbol",
                "params": {"symbol": symbol},
                "description": f"Get pending orders for {symbol}"
            }
        return {
            "method": "mcp__metatrader__get_all_pending_orders",
            "params": {},
            "description": "Get all pending orders"
        }

    def parse_positions(self, raw_response: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Parse and normalize positions response."""
        if not raw_response:
            return []

        positions = []
        for pos in raw_response:
            positions.append({
                "ticket": pos.get("ticket"),
                "symbol": pos.get("symbol"),
                "type": pos.get("type"),  # 0=buy, 1=sell
                "volume": float(pos.get("volume", 0)),
                "price_open": float(pos.get("price_open", 0)),
                "sl": float(pos.get("sl", 0)) if pos.get("sl") else None,
                "tp": float(pos.get("tp", 0)) if pos.get("tp") else None,
                "price_current": float(pos.get("price_current", 0)),
                "profit": float(pos.get("profit", 0)),
                "swap": float(pos.get("swap", 0)),
                "commission": float(pos.get("commission", 0)),
                "magic": pos.get("magic"),
                "comment": pos.get("comment"),
                "time_open": pos.get("time_open"),
                "time_update": pos.get("time_update")
            })
        return positions

    # ============================================================
    # Trade Execution
    # ============================================================

    def place_market_order(self, symbol: str, volume: float, order_type: str,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None,
                           comment: str = "", magic: int = 0) -> Dict[str, Any]:
        """
        Place a market order.

        Args:
            symbol: Trading symbol
            volume: Lot size
            order_type: "BUY" or "SELL"
            stop_loss: Stop loss price
            take_profit: Take profit price
            comment: Order comment
            magic: Magic number

        Returns:
            Order result
        """
        params = {
            "symbol": symbol,
            "volume": volume,
            "type": order_type.upper()
        }

        if stop_loss:
            params["stop_loss"] = stop_loss
        if take_profit:
            params["take_profit"] = take_profit
        if comment:
            params["comment"] = comment
        if magic:
            params["magic"] = magic

        return {
            "method": "mcp__metatrader__place_market_order",
            "params": params,
            "description": f"Place {order_type} market order: {volume} lots {symbol}"
        }

    def place_pending_order(self, symbol: str, volume: float, order_type: str,
                            price: float, stop_loss: Optional[float] = None,
                            take_profit: Optional[float] = None,
                            comment: str = "", magic: int = 0,
                            expiration: Optional[str] = None) -> Dict[str, Any]:
        """
        Place a pending order.

        Args:
            symbol: Trading symbol
            volume: Lot size
            order_type: "BUY_LIMIT", "SELL_LIMIT", "BUY_STOP", "SELL_STOP"
            price: Pending order price
            stop_loss: Stop loss price
            take_profit: Take profit price
            comment: Order comment
            magic: Magic number
            expiration: Expiration datetime (ISO format)

        Returns:
            Order result
        """
        params = {
            "symbol": symbol,
            "volume": volume,
            "type": order_type.upper(),
            "price": price
        }

        if stop_loss:
            params["stop_loss"] = stop_loss
        if take_profit:
            params["take_profit"] = take_profit
        if comment:
            params["comment"] = comment
        if magic:
            params["magic"] = magic
        if expiration:
            params["expiration"] = expiration

        return {
            "method": "mcp__metatrader__place_pending_order",
            "params": params,
            "description": f"Place {order_type} pending order: {volume} lots {symbol} @ {price}"
        }

    def modify_position(self, ticket: int, stop_loss: Optional[float] = None,
                        take_profit: Optional[float] = None) -> Dict[str, Any]:
        """
        Modify an open position's SL/TP.

        Args:
            ticket: Position ticket
            stop_loss: New stop loss
            take_profit: New take profit

        Returns:
            Modification result
        """
        params = {"id": ticket}

        if stop_loss is not None:
            params["stop_loss"] = stop_loss
        if take_profit is not None:
            params["take_profit"] = take_profit

        return {
            "method": "mcp__metatrader__modify_position",
            "params": params,
            "description": f"Modify position {ticket}: SL={stop_loss}, TP={take_profit}"
        }

    def close_position(self, ticket: int, volume: Optional[float] = None) -> Dict[str, Any]:
        """
        Close an open position.

        Args:
            ticket: Position ticket
            volume: Volume to close (None = full close)

        Returns:
            Close result
        """
        params = {"id": ticket}

        if volume is not None:
            params["volume"] = volume

        return {
            "method": "mcp__metatrader__close_position",
            "params": params,
            "description": f"Close position {ticket}" + (f" ({volume} lots)" if volume else " (full)")
        }

    def close_all_positions(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Close all open positions, optionally filtered by symbol."""
        if symbol:
            return {
                "method": "mcp__metatrader__close_all_positions_by_symbol",
                "params": {"symbol": symbol},
                "description": f"Close all positions for {symbol}"
            }
        return {
            "method": "mcp__metatrader__close_all_positions",
            "params": {},
            "description": "Close all open positions"
        }

    # ============================================================
    # Utility Functions
    # ============================================================

    def normalize_volume(self, symbol: str, volume: float, symbol_info: Dict[str, Any]) -> float:
        """
        Normalize volume to broker's lot step.

        Args:
            symbol: Trading symbol
            volume: Requested volume
            symbol_info: Symbol info from get_symbol_info

        Returns:
            Normalized volume
        """
        # MT5 typically uses 0.01 lot step for forex
        # This would need symbol-specific lot_step from symbol_info
        lot_step = 0.01
        min_lot = 0.01
        max_lot = 100.0

        # Round to lot step
        normalized = round(volume / lot_step) * lot_step

        # Enforce limits
        normalized = max(min_lot, min(max_lot, normalized))

        return round(normalized, 2)

    def validate_stops(self, symbol: str, entry: float, stop_loss: float,
                       take_profit: float, symbol_info: Dict[str, Any],
                       side: str = "buy") -> Dict[str, Any]:
        """
        Validate stop loss and take profit against broker rules.

        Args:
            symbol: Trading symbol
            entry: Entry price
            stop_loss: Stop loss price
            take_profit: Take profit price
            symbol_info: Symbol info
            side: "buy" or "sell" (default: "buy")

        Returns:
            Validation result with any errors
        """
        errors = []
        warnings = []

        bid = symbol_info.get("bid", 0)
        ask = symbol_info.get("ask", 0)
        spread = symbol_info.get("spread_points", 0)

        side = side.lower()

        # Check SL/TP are on correct side of entry
        if side == "buy":
            if stop_loss > 0 and stop_loss >= entry:
                errors.append(f"Stop loss ({stop_loss}) must be below entry ({entry}) for BUY")
            if take_profit > 0 and take_profit <= entry:
                errors.append(f"Take profit ({take_profit}) must be above entry ({entry}) for BUY")
        elif side == "sell":
            if stop_loss > 0 and stop_loss <= entry:
                errors.append(f"Stop loss ({stop_loss}) must be above entry ({entry}) for SELL")
            if take_profit > 0 and take_profit >= entry:
                errors.append(f"Take profit ({take_profit}) must be below entry ({entry}) for SELL")

        # Check minimum distance from entry (usually 10-20 points for forex)
        min_distance_points = 10  # Broker dependent

        if stop_loss > 0:
            sl_distance = abs(entry - stop_loss) * 100000  # Convert to points
            if sl_distance < min_distance_points:
                errors.append(f"Stop loss too close to entry: {sl_distance:.0f} points (min {min_distance_points})")

        if take_profit > 0:
            tp_distance = abs(take_profit - entry) * 100000
            if tp_distance < min_distance_points:
                errors.append(f"Take profit too close to entry: {tp_distance:.0f} points (min {min_distance_points})")

        # Check spread impact
        if spread > 20:  # 2 pips on 5-digit broker
            warnings.append(f"High spread detected: {spread/10:.1f} pips")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "spread_points": spread
        }

    def calculate_margin(self, symbol: str, side: str, volume: float,
                         price: float, leverage: int = 100) -> Dict[str, Any]:
        """
        Calculate required margin for a position.

        Args:
            symbol: Trading symbol
            side: "BUY" or "SELL"
            volume: Lot size
            price: Entry price
            leverage: Account leverage

        Returns:
            Margin calculation
        """
        # Simplified margin calculation
        # Actual margin depends on symbol contract size, margin currency, etc.
        contract_size = 100000  # Standard forex lot

        notional_value = volume * contract_size * price
        margin_required = notional_value / leverage

        return {
            "notional_value": notional_value,
            "margin_required": margin_required,
            "leverage": leverage,
            "free_margin_after": 0,  # Would need account info
            "margin_level_estimate": 0  # Would need account info
        }

    def detect_broker_symbol(self, base_symbol: str, available_symbols: List[str]) -> Optional[str]:
        """
        Detect broker-specific symbol suffix.

        Args:
            base_symbol: Base symbol (e.g., EURUSD)
            available_symbols: List of symbols from MT5

        Returns:
            Broker symbol or None if not found
        """
        suffixes = ["", ".", "m", "pro", "raw", "ecn", "a", "b", "c"]

        for suffix in suffixes:
            candidate = f"{base_symbol}{suffix}"
            if candidate in available_symbols:
                return candidate

        # Try case-insensitive match
        base_upper = base_symbol.upper()
        for sym in available_symbols:
            if sym.upper().startswith(base_upper):
                return sym

        return None


def create_mt5_adapter(log_dir: Optional[str] = None) -> MT5MCPAdapter:
    """Factory function to create MT5MCPAdapter."""
    return MT5MCPAdapter(log_dir)


if __name__ == "__main__":
    adapter = create_mt5_adapter()
    print("MT5MCPAdapter initialized")
    print("Available methods:")
    for method in dir(adapter):
        if not method.startswith("_"):
            print(f"  - {method}")