---
name: trade-plan
description: Convert market report into a trade plan with entry, stop, target, and position sizing
argument-hint: SYMBOL [--report-id ID] [--risk-percent PCT] [--style STYLE]
---

# /trade-plan

Convert a market report into a complete trade plan with position sizing.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `SYMBOL` | Yes | Trading symbol |
| `--report-id` | No | Specific report ID to use (default: latest) |
| `--risk-percent` | No | Risk per trade as percentage (default: 0.5%) |
| `--style` | No | Trading style: scalp, intraday, session (default: intraday) |

## Behavior

1. Loads the market report (latest or specified)
2. Selects best setup candidate from report
3. Runs exit planner to determine stop loss and take profit levels
4. Runs budget manager to calculate position size based on risk
5. Creates trade_plan.json with:
   - Exact entry zone and ideal entry
   - Stop loss and multiple take profit levels
   - Partial TP rules and trailing stop rules
   - Position size and risk amount
   - Invalidation conditions
   - Risk/reward ratio
   - Expiration timestamp

## Output

- `state/plans/{timestamp}_{SYMBOL}_trade_plan.json`
- Human-readable trade plan summary

## Examples

```
/trade-plan EURUSD
/trade-plan GBPUSD --report-id report_20261210_101500_GBPUSD --risk-percent 0.5
/trade-plan XAUUSD --style scalp --risk-percent 0.25
/trade-plan USDJPY --style session
```

## Notes

- Plan freshness: 30 minutes default for forex intraday
- Requires valid market report with TRADE recommendation
- Stop loss and take profit are mandatory
- Position sized to risk percentage of account equity