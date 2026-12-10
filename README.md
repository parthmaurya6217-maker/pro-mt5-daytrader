# pro-mt5-daytrader

A production-grade custom Claude skill that orchestrates the existing day-trader-skill modules into a complete automated trading workflow for market analysis, trade planning, risk sizing, and MT5 order execution through MCP.

## Features

- **Professional Market Analysis**: Multi-timeframe analysis (D1, H4, H1, M15, M5, M1) with trend, structure, support/resistance, liquidity zones
- **Trade Planning**: Entry zones, stop loss, multiple take profit levels, partial close rules, trailing stops
- **Risk Management**: Position sizing by risk percentage, reward:risk validation, daily loss limits, correlated exposure
- **Time Machine Validation**: Historical backtest and Monte Carlo simulation before risking capital
- **MT5 Execution**: Live order execution through MT5 MCP with bracket orders (SL/TP)
- **Automated Position Management**: Optional autonomous management of SL/TP, partial closes, trailing stops, invalidation handling
- **Safety First**: Dry-run by default, explicit confirmation required for live trades, mandatory SL/TP
- **Full Audit Trail**: Every decision, action, and execution logged with timestamps
- **Circuit Breaker**: Automatic protection against MCP failures, stale data, state mismatches
- **Emergency Kill Switch**: Instant automation halt with position protection

## Installation

### Prerequisites

1. **day-trader-skill** installed:
   ```bash
   /plugin marketplace add Jakeschincariol/day-trader-skill
   /plugin install day-trader-skill@day-trader-skill
   ```

2. **MT5 MCP Server** connected and authenticated in Claude Desktop

3. **Python 3.8+** with standard library only (no pip dependencies)

### Install pro-mt5-daytrader

Copy the skill folder to your Claude skills directory:

```bash
# Project-local (recommended)
cp -r .claude/skills/pro-mt5-daytrader /path/to/your/project/.claude/skills/

# Or global
cp -r .claude/skills/pro-mt5-daytrader ~/.claude/skills/
```

The skill will be available as `pro-mt5-daytrader` commands.

## Quick Start

### 1. Analyze a Market

```
/market-report EURUSD
```

This runs full analysis and creates a market report with:
- Directional bias (bullish/bearish/neutral)
- Key support/resistance levels
- Trade setup candidates
- Time Machine validation
- Recommendation: TRADE / WAIT / NO TRADE

### 2. Create a Trade Plan

```
/trade-plan EURUSD --risk-percent 0.5
```

Converts the market report into a trade plan with:
- Exact entry zone and ideal entry price
- Stop loss and take profit levels (TP1, TP2, etc.)
- Position size calculated for 0.5% risk
- Partial close and trailing stop rules
- Expiration timestamp (30 minutes default)

### 3. Execute the Trade (Dry Run First)

```
/trade-execute EURUSD --mode dry_run
```

Creates an order ticket showing:
- Symbol, side, order type
- Entry price, stop loss, take profit
- Lot size, risk amount, reward:risk
- Spread, slippage estimate
- All risk check results

**Status: DRY RUN** - No live order placed.

### 4. Execute Live (Requires Exact Confirmation)

```
/trade-execute EURUSD --mode live
```

Shows the order ticket. **To place the live order, you must type exactly:**

```
CONFIRM LIVE MT5 ORDER
```

Only after this exact phrase is the order sent to MT5.

### 5. Manage Open Positions

```
/trade-manage EURUSD
```

Shows current positions, compares with plan, suggests actions.

### 6. Review Completed Trades

```
/trade-review EURUSD
```

Generates performance review with planned vs actual metrics.

## Command Reference

| Command | Purpose | Key Options |
|---------|---------|-------------|
| `/market-report SYMBOL` | Full market analysis | `--timeframe`, `--session`, `--risk-profile`, `--dry-run` |
| `/trade-plan SYMBOL` | Create trade plan | `--report-id`, `--risk-percent`, `--style` |
| `/trade-execute SYMBOL` | Prepare/execute MT5 order | `--plan-id`, `--mode`, `--max-risk`, `--max-slippage` |
| `/trade-manage SYMBOL` | Monitor/manage positions | `--once`, `--start`, `--stop`, `--status` |
| `/trade-auto` | Control automation state | `enable`, `disable`, `status`, `emergency-stop` |
| `/trade-review SYMBOL` | Review trade performance | - |

## Configuration

Edit `config.yaml` to customize:

```yaml
risk:
  max_risk_per_trade_percent: 0.5      # Default risk per trade
  absolute_max_risk_per_trade_percent: 1.0  # Hard cap (never exceed)
  max_daily_loss_percent: 2.0          # Daily loss limit
  min_reward_risk: 1.5                 # Minimum R:R

freshness:
  market_report_minutes: 30            # Report validity
  trade_plan_minutes: 30               # Plan validity

execution:
  default_mode: dry_run                # dry_run or live
  require_live_confirmation_phrase: "CONFIRM LIVE MT5 ORDER"
  max_spread_pips_major_fx: 2.0        # Max spread for major pairs
  max_slippage_pips_major_fx: 1.0      # Max slippage for major pairs

automation:
  enabled: false                       # Global automation master switch
  autonomous_position_management: true # Enable autonomous SL/TP management
  autonomous_entries: false            # Keep false - entries still require confirmation
  emergency_kill_switch: false         # Emergency stop
  require_valid_trade_plan: true       # Must have valid plan for automation
  stop_if_plan_missing: true           # Stop if plan not found
  stop_if_state_unrecoverable: true    # Stop if state mismatch
  allow_stop_loss_widening: false      # Never widen SL (increase risk)
  allow_risk_increase_after_entry: false
  allow_adding_to_losing_positions: false
  allow_martingale: false
  allow_grid_recovery: false
  allow_averaging_down: false
  monitoring_interval_seconds: 30      # Management loop interval
  max_consecutive_failures: 3          # Circuit breaker threshold
  retry_attempts: 3                    # Retry failed operations
  retry_delay_seconds: 5               # Delay between retries
```

## Safety Rules (NON-NEGOTIABLE)

### Entry Execution
1. **NEVER** places live trades during analysis or planning
2. **NEVER** accepts vague confirmations ("yes", "ok", "execute", "do it")
3. **ONLY** executes live with exact phrase: `CONFIRM LIVE MT5 ORDER`
4. **ALWAYS** requires both stop loss AND take profit
5. **ALWAYS** enforces risk limits (0.5% default, 1.0% hard cap)
6. **ALWAYS** validates plan freshness (30 min default)
7. **ALWAYS** runs Time Machine validation
8. **ALWAYS** saves audit logs
9. **REFUSES** to remove safety checks if asked

### Automated Position Management
10. **Automation OFF by default** — must explicitly run `/trade-auto enable`
11. **Autonomous management ≠ autonomous entries** — entries still require `CONFIRM LIVE MT5 ORDER`
12. **Automated management NEVER**:
    - Widens stop loss (increases risk)
    - Adds to losing positions
    - Uses martingale, grid, or averaging-down
    - Removes stop loss
    - Increases original monetary risk
    - Changes trade direction
13. **Circuit breaker** activates after 3 consecutive MCP failures
14. **Emergency kill switch** (`/trade-auto emergency-stop`) stops all automation, preserves existing stops
15. **Plan-based only** — every action must come from the original trade plan rules

## File Structure

```
.claude/skills/pro-mt5-daytrader/
├── SKILL.md                    # Skill instructions
├── config.yaml                 # Configuration
├── commands/                   # Slash command definitions
│   ├── market-report.md
│   ├── trade-plan.md
│   ├── trade-execute.md
│   ├── trade-manage.md
│   ├── trade-auto.md
│   └── trade-review.md
├── scripts/                    # Python orchestration
│   ├── orchestrator.py         # Main workflow coordinator
│   ├── daytrader_adapter.py    # day-trader-skill wrapper
│   ├── mt5_mcp_adapter.py      # MT5 MCP interface
│   ├── risk_guard.py           # Risk validation
│   ├── report_writer.py        # JSON persistence
│   ├── schema_validate.py      # Schema validation
│   └── audit_logger.py         # Audit logging
├── schemas/                    # JSON schemas
│   ├── market_report.schema.json
│   ├── trade_plan.schema.json
│   ├── order_ticket.schema.json
│   ├── execution_receipt.schema.json
│   ├── risk_check.schema.json
│   └── management_action.schema.json
├── state/                      # Runtime state (auto-created)
│   ├── reports/
│   ├── plans/
│   ├── tickets/
│   ├── receipts/
│   ├── logs/
│   └── backtests/
├── tests/                      # Test suite
│   ├── test_schemas.py
│   ├── test_risk_guard.py
│   ├── test_dry_run.py
│   ├── test_order_ticket.py
│   ├── test_live_block.py
│   ├── test_invalid_symbol.py
│   ├── test_stale_report.py
│   └── test_automation.py
└── README.md
```

## Running Tests

```bash
cd .claude/skills/pro-mt5-daytrader/tests
python3 test_schemas.py
python3 test_risk_guard.py
python3 test_live_block.py
python3 test_order_ticket.py
python3 test_stale_report.py
python3 test_invalid_symbol.py
python3 test_automation.py
```

Or run all:
```bash
python3 -m pytest tests/ -v
```

## Example Workflow

### EURUSD Day Trade

```
User: "Analyze EURUSD fully and prepare a trading plan"

Claude: Runs /market-report EURUSD
        → Creates market_report.json
        → Shows: TRADE recommendation, bullish bias, breakout setup
        → Confidence: 72%, Time Machine: Leans toward target

User: "Prepare plan for EURUSD with 0.5% risk"

Claude: Runs /trade-plan EURUSD --risk-percent 0.5
        → Creates trade_plan.json
        → Entry: 1.0880, SL: 1.0850, TP1: 1.0910, TP2: 1.0940
        → Lot size: 0.10, Risk: $500 (0.5%), R:R 2.0

User: "Take trade in EURUSD according to prepared report. Take the trade in MT5. Place all essential TP and SL also."

Claude: Runs /trade-execute EURUSD --mode dry_run
        → Shows order ticket preview (DRY RUN)
        → All risk checks: PASS
        → Asks for confirmation

User: "CONFIRM LIVE MT5 ORDER"

Claude: Re-validates live conditions
        → Sends order to MT5 via MCP
        → Saves execution_receipt.json
        → Confirms: Order MT5_12345 filled at 1.08805
        → Sets monitoring alerts
```

## Error Codes

### Entry Execution
| Code | Meaning | Action |
|------|---------|--------|
| `NO_SYMBOL_PROVIDED` | Symbol required | Provide symbol |
| `MARKET_DATA_UNAVAILABLE` | Can't fetch prices | Check MT5 connection |
| `REPORT_STALE` | Report too old | Run new analysis |
| `PLAN_STALE` | Plan too old | Create new plan |
| `PLAN_NOT_FOUND` | No plan exists | Run /trade-plan first |
| `MT5_MCP_UNAVAILABLE` | MT5 not connected | Check MCP server |
| `SYMBOL_NOT_FOUND_IN_MT5` | Symbol unavailable | Check symbol name |
| `SPREAD_TOO_HIGH` | Spread exceeds limit | Wait for better spread |
| `NEWS_BLACKOUT_ACTIVE` | High-impact news | Wait for news to pass |
| `RISK_TOO_HIGH` | Risk exceeds limits | Reduce position size |
| `MISSING_STOP_LOSS` | No SL in plan | Add stop loss |
| `MISSING_TAKE_PROFIT` | No TP in plan | Add take profit |
| `INVALID_VOLUME` | Lot size invalid | Check position sizing |
| `CONFIRMATION_REQUIRED` | Need exact phrase | Type CONFIRM LIVE MT5 ORDER |
| `LIVE_EXECUTION_BLOCKED` | Risk checks failed | Fix blocking issues |

### Automated Management
| Code | Meaning | Action |
|------|---------|--------|
| `AUTOMATION_DISABLED` | Automation not enabled | Run `/trade-auto enable` |
| `AUTOMATION_PLAN_NOT_ALLOWED` | Plan doesn't allow automation | Set `automation_allowed: true` in plan |
| `AUTOMATION_PLAN_EXPIRED` | Trade plan has expired | Create new plan with `/trade-plan` |
| `AUTOMATION_STATE_MISMATCH` | Local state ≠ broker state | Reconcile with `/trade-manage --status` |
| `AUTOMATION_CIRCUIT_BREAKER` | Too many MCP failures | Check MT5, then `/trade-auto enable` to reset |
| `AUTOMATION_KILL_SWITCH_ACTIVE` | Emergency stop active | Run `/trade-auto enable` after resolving issue |
| `POSITION_NOT_LINKED` | No plan found for position | Run `/trade-plan` or disable automation |
| `POSITION_MODIFICATION_BLOCKED` | Action failed risk checks | Check blocked reasons in logs |
| `STOP_WIDENING_BLOCKED` | Attempted to widen SL | Not allowed - check automation rules |
| `RISK_INCREASE_BLOCKED` | Action would increase risk | Not allowed - check plan rules |
| `BROKER_VERIFICATION_FAILED` | Can't verify broker state | Check MT5 connection |
| `AUTONOMOUS_ACTION_FAILED` | Automated action failed | Check logs, may need manual intervention |

## Assumptions & Limitations

1. **MT5 MCP Server**: Must be connected and authenticated in Claude Desktop
2. **Symbol Mapping**: Assumes standard forex symbols (EURUSD, GBPUSD, etc.). Broker-specific suffixes (EURUSD., EURUSDm) are auto-detected
3. **Forex Focus**: Equity-only modules (earnings, Pelosi) are skipped for forex
4. **Time Machine**: Requires sufficient historical data (60 days of 5-min bars)
5. **Account Currency**: Assumes USD account for risk calculations
6. **Leverage**: Assumes 100:1 leverage for margin estimates
7. **Commission**: Estimates $7/round-trip/lot (adjust in config)

## Missing MCP Methods / Manual Setup

If these MT5 MCP methods are not available, you'll need to:

1. **Verify MT5 MCP connection** in Claude Desktop settings
2. **Check symbol availability** with `mcp__metatrader__get_all_symbols`
3. **Test basic operations**:
   - `mcp__metatrader__get_account_info`
   - `mcp__metatrader__get_symbol_price` with your symbols
   - `mcp__metatrader__place_market_order` (paper account first!)

## Support

- **Issues**: Check audit logs in `state/logs/`
- **Debug**: Enable debug logging in config.yaml
- **Safety**: Never modify safety rules - they exist to protect capital

## License

MIT - Built on day-trader-skill (MIT) by Jake Schincariol