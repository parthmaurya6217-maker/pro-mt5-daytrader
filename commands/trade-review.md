---
name: trade-review
description: Review completed or active trade performance and lessons
argument-hint: SYMBOL
---

# /trade-review

Review a completed or active trade for performance analysis and lessons.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `SYMBOL` | Yes | Trading symbol |

## Behavior

1. Loads all related files for the symbol:
   - Latest market report
   - Latest trade plan
   - Latest order ticket
   - Latest execution receipt
2. Compares planned vs actual:
   - Entry price (planned vs filled)
   - Stop loss (planned vs actual)
   - Take profit (planned vs actual)
   - Position size (planned vs actual)
   - Risk/reward (planned vs actual)
3. Identifies:
   - Slippage
   - Plan adherence
   - Timing quality
   - Risk management effectiveness
4. Generates journal entry with:
   - What went well
   - What went wrong
   - Lessons learned
   - Adjustments for future trades

## Output

- Human-readable trade review
- Performance metrics
- Journal entry for trading log

## Examples

```
/trade-review EURUSD
/trade-review GBPUSD
```

## Metrics Calculated

- Entry slippage (pips)
- Stop loss adherence
- Take profit achievement
- Max adverse excursion (MAE)
- Max favorable excursion (MFE)
- Time to target/stop
- Risk:reward actual vs planned
- Plan compliance score