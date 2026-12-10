#!/usr/bin/env python3
"""
Tests for order ticket generation.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from report_writer import ReportWriter, create_report_writer


def test_order_ticket_generation():
    """Test order ticket creation and saving."""
    writer = create_report_writer("./test_state")

    ticket = {
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "plan_id": "plan_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "broker_symbol": "EURUSD",
        "account_id_hash": "abc123",
        "side": "buy",
        "order_type": "market",
        "volume_lots": 0.10,
        "entry_price": 1.0880,
        "stop_loss": 1.0850,
        "take_profit": 1.0940,
        "take_profit_levels": [
            {"level": "TP1", "price": 1.0910, "action": "partial_close", "size_percent": 50},
            {"level": "TP2", "price": 1.0940, "action": "full_close", "size_percent": 50}
        ],
        "risk_amount_account_currency": 500,
        "risk_percent": 0.5,
        "estimated_margin": 1000,
        "estimated_commission": 7,
        "spread_at_creation": 0.4,
        "max_slippage": 1.0,
        "reward_risk_ratio": 2.0,
        "live_execution_allowed": False,
        "confirmation_required": True,
        "confirmation_phrase": "CONFIRM LIVE MT5 ORDER",
        "risk_checks_passed": ["stop_loss_present", "take_profit_present", "risk_per_trade"],
        "blocked_reasons": [],
        "mcp_payload_preview": {
            "method": "mcp__metatrader__place_market_order",
            "params": {"symbol": "EURUSD", "volume": 0.10, "type": "BUY", "stop_loss": 1.0850, "take_profit": 1.0940}
        }
    }

    # Save ticket
    path = writer.save_order_ticket(ticket)
    assert path.exists(), "Ticket file should be created"
    print(f"[OK] Ticket saved to {path}")

    # Load ticket
    loaded = writer.load_order_ticket("ticket_20261210_101500_EURUSD")
    assert loaded is not None, "Ticket should be loadable"
    assert loaded["ticket_id"] == ticket["ticket_id"]
    assert loaded["volume_lots"] == ticket["volume_lots"]
    print("[OK] Ticket loaded correctly")

    # Get latest ticket
    latest = writer.get_latest_ticket("EURUSD")
    assert latest is not None
    assert latest["ticket_id"] == ticket["ticket_id"]
    print("[OK] Latest ticket retrieved")

    # List tickets
    tickets = writer.list_tickets("EURUSD")
    assert len(tickets) == 1
    print("[OK] Ticket listed")

    # Cleanup
    import shutil
    shutil.rmtree("./test_state", ignore_errors=True)

    print("test_order_ticket_generation PASSED")


def test_execution_receipt_generation():
    """Test execution receipt creation and saving."""
    writer = create_report_writer("./test_state")

    receipt = {
        "receipt_id": "receipt_20261210_101500_EURUSD",
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "executed_at_utc": "2026-12-10T10:15:00Z",
        "mcp_server": "metatrader",
        "broker": "MetaTrader 5",
        "account_id_hash": "abc123",
        "symbol": "EURUSD",
        "side": "buy",
        "order_type": "market",
        "requested_volume": 0.10,
        "filled_volume": 0.10,
        "requested_price": 1.0880,
        "filled_price": 1.08805,
        "stop_loss": 1.0850,
        "take_profit": 1.0940,
        "broker_order_id": "MT5_12345",
        "broker_position_id": "MT5_POS_12345",
        "status": "filled",
        "raw_response_path": "logs/mt5_response.json",
        "warnings": [],
        "next_monitoring_action": "Monitor SL at 1.0850, TP at 1.0940"
    }

    # Save receipt
    path = writer.save_execution_receipt(receipt)
    assert path.exists(), "Receipt file should be created"
    print(f"[OK] Receipt saved to {path}")

    # Load receipt
    loaded = writer.load_execution_receipt("receipt_20261210_101500_EURUSD")
    assert loaded is not None
    assert loaded["receipt_id"] == receipt["receipt_id"]
    assert loaded["filled_price"] == receipt["filled_price"]
    print("[OK] Receipt loaded correctly")

    # Get latest receipt
    latest = writer.get_latest_receipt("EURUSD")
    assert latest is not None
    print("[OK] Latest receipt retrieved")

    # Cleanup
    import shutil
    shutil.rmtree("./test_state", ignore_errors=True)

    print("test_execution_receipt_generation PASSED")


def test_trade_history():
    """Test complete trade history retrieval."""
    writer = create_report_writer("./test_state")

    # Save a plan, ticket, and receipt
    plan = {
        "plan_id": "plan_20261210_101500_EURUSD",
        "symbol": "EURUSD",
        "side": "buy",
        "entry_zone": {"ideal": 1.0880},
        "stop_loss": 1.0850,
        "take_profit_levels": [{"price": 1.0940}]
    }
    writer.save_trade_plan(plan)

    ticket = {
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "plan_id": "plan_20261210_101500_EURUSD",
        "symbol": "EURUSD",
        "volume_lots": 0.10
    }
    writer.save_order_ticket(ticket)

    receipt = {
        "receipt_id": "receipt_20261210_101500_EURUSD",
        "ticket_id": "ticket_20261210_101500_EURUSD",
        "symbol": "EURUSD",
        "filled_price": 1.08805,
        "status": "filled"
    }
    writer.save_execution_receipt(receipt)

    # Get history
    history = writer.get_trade_history("EURUSD")
    assert len(history) == 1
    assert history[0]["receipt"]["receipt_id"] == receipt["receipt_id"]
    assert history[0]["ticket"]["ticket_id"] == ticket["ticket_id"]
    assert history[0]["plan"]["plan_id"] == plan["plan_id"]
    print("[OK] Trade history retrieved with all components")

    # Cleanup
    import shutil
    shutil.rmtree("./test_state", ignore_errors=True)

    print("test_trade_history PASSED")


if __name__ == "__main__":
    test_order_ticket_generation()
    test_execution_receipt_generation()
    test_trade_history()
    print("\n[SUCCESS] All order ticket tests PASSED")