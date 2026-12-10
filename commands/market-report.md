---
name: market-report
description: Run full market analysis and create a market report for a symbol
argument-hint: SYMBOL [--timeframe TF] [--session SESSION] [--risk-profile PROFILE] [--dry-run]
---

# /market-report

Run comprehensive market analysis for a symbol and create a market report.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `SYMBOL` | Yes | Trading symbol (e.g., EURUSD, GBPUSD, XAUUSD) |
| `--timeframe` | No | Timeframe for analysis (default: auto multi-timeframe) |
| `--session` | No | Trading session focus: asia, london, new_york, overlap |
| `--risk-profile` | No | Risk profile: conservative, moderate, aggressive |
| `--dry-run` | No | Analysis only, no trade planning (default: true) |

## Behavior

1. Detects symbol and asset class
2. Determines relevant trading session
3. Runs chart scanner (adapted for forex via MT5)
4. Runs news monitor for relevant events
5. Analyzes multi-timeframe market structure:
   - Higher timeframe bias (D1, H4)
   - Intraday structure (H1, M15)
   - Execution timing (M5, M1)
6. Identifies key levels, liquidity zones, volatility
7. Runs time-machine backtest validation
8. Creates market_report.json with:
   - Directional bias
   - Trade setup candidates
   - Entry/exit levels
   - Risk/reward
   - Confidence score
   - Recommendation: TRADE / WAIT / NO_TRADE

## Output

- `state/reports/{timestamp}_{SYMBOL}_market_report.json`
- Human-readable report summary

## Examples

```
/market-report EURUSD
/market-report GBPUSD --session london --risk-profile conservative
/market-report XAUUSD --timeframe H1
/market-report USDJPY --dry-run
```

## Notes

- For forex pairs, equity-only modules (earnings, Pelosi) are skipped
- Analysis uses MT5 MCP for real-time data
- Report freshness: 30 minutes default for forex intraday