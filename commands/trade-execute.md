---
name: trade-execute
description: Prepare and optionally execute MT5 order from a trade plan
argument-hint: SYMBOL [--plan-id ID] [--mode dry_run|live] [--max-risk PCT] [--max-slippage PIPS]
---

# /trade-execute

Prepare an MT5 order ticket from a trade plan and optionally execute it live.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `SYMBOL` | Yes | Trading symbol |
| `--plan-id` | No | Specific plan ID to use (default: latest) |
| `--mode` | No | Execution mode: dry_run (default) or live |
| `--max-risk` | No | Override max risk percentage |
| `--max-slippage` | No | Override max slippage in pips |

## Behavior

1. Loads the trade plan (latest or specified)
2. Verifies plan freshness (30 minutes default)
3. Fetches live MT5 data:
   - Current bid/ask/spread
   - Account balance/equity/margin
   - Symbol specifications (lot step, min/max lot)
   - Open positions and pending orders
4. Runs risk guard validation:
   - Stop loss present and valid
   - Take profit present and valid
   - Risk within limits (0.5% default, 1.0% hard cap)
   - Reward:risk ≥ minimum (1.5 default)
   - Spread acceptable
   - Price in entry zone
   - No news blackout
   - Daily loss limit not exceeded
   - Correlated exposure within limits
   - Volume valid for broker
5. Generates order_ticket.json with all details
6. Shows complete order ticket (DRY RUN)
7. **For live mode**: Requires exact confirmation phrase:
   ```
   CONFIRM LIVE MT5 ORDER
   ```
8. Only after phrase provided, sends order through MT5 MCP
9. Saves execution_receipt.json with broker response

## Output

- `state/tickets/{timestamp}_{SYMBOL}_order_ticket.json`
- `state/receipts/{timestamp}_{SYMBOL}_execution_receipt.json` (if executed)
- Human-readable order ticket preview

## Examples

```
/trade-execute EURUSD
/trade-execute GBPUSD --plan-id plan_20261210_101500_GBPUSD --mode dry_run
/trade-execute XAUUSD --mode live --max-risk 0.5 --max-slippage 1.0
/trade-execute USDJPY --mode live
# Then user types: CONFIRM LIVE MT5 ORDER
```

## Safety Rules

- **NEVER** executes live without exact confirmation phrase
- **ALWAYS** shows dry-run preview first
- **BLOCKS** execution if any risk check fails
- **REQUIRES** both stop loss AND take profit
- **ENFORCES** risk limits (0.5% default, 1.0% hard cap)