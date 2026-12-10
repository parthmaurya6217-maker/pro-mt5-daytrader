---
name: trade-manage
description: Monitor or manage open MT5 position according to trade plan
argument-hint: SYMBOL [--once|--start|--stop|--status]
---

# /trade-manage

Monitor and manage open MT5 positions for a symbol.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `SYMBOL` | Yes | Trading symbol |
| `--once` | No | Run a single management cycle immediately |
| `--start` | No | Start continuous autonomous monitoring |
| `--stop` | No | Stop continuous autonomous monitoring |
| `--status` | No | Show automation status for this symbol |

## Behavior

1. Queries MT5 for open positions in the symbol
2. Queries MT5 for pending orders in the symbol
3. Loads associated trade plan if exists
4. Compares current positions against plan
5. Evaluates management actions based on plan rules:
   - **HOLD**: Position aligns with plan, no action needed
   - **MOVE_SL_TO_BREAKEVEN**: Price reached break-even trigger R
   - **TRAIL_STOP**: Price reached trailing activation R
   - **PARTIAL_CLOSE**: Price reached TP1/TP2 levels
   - **MODIFY_TAKE_PROFIT**: Per plan rules
   - **CLOSE_ON_INVALIDATION**: Invalidation condition confirmed
   - **CLOSE_ON_MAX_HOLDING_TIME**: Maximum holding time expired
   - **EMERGENCY_CLOSE**: Daily loss limit, margin call, or kill switch
6. **No per-modification confirmation required** when automation is enabled
7. Executes allowed actions automatically and verifies broker response

## Output

- Current positions with P&L
- Pending orders
- Plan comparison (planned vs actual SL/TP)
- Management action taken or recommended
- Automation status
- Risk status

## Examples

```
/trade-manage EURUSD              # Show current status and recommended actions
/trade-manage EURUSD --once       # Run one management cycle now
/trade-manage EURUSD --start      # Start continuous autonomous monitoring
/trade-manage EURUSD --stop       # Stop continuous monitoring
/trade-manage EURUSD --status     # Show automation status for this symbol
```

## Notes

- **Automation must be enabled globally first** with `/trade-auto enable`
- **No CONFIRM MODIFY MT5 ORDER prompt** - actions execute automatically per plan rules
- Every action is logged with full audit trail (request, response, verification)
- Circuit breaker activates after repeated MCP failures
- Emergency stop preserves existing protective stops
- Actions only execute if: global automation enabled, plan allows automation, plan not expired, broker state verifiable