---
name: pro-mt5-daytrader
description: >
  Professional MT5 Day Trader. Orchestrates the day-trader-skill modules for
  market analysis, trade planning, risk sizing, and MT5 order execution through
  MCP. Supports forex, indices, commodities, and crypto symbols. Enforces
  strict safety rules: dry-run by default, explicit confirmation phrase required
  for live execution, mandatory stop-loss and take-profit, risk limits, and
  full audit logging.
argument-hint: "[analyze|plan|execute|manage|review] SYMBOL [options]"
---

# pro-mt5-daytrader

A production-grade custom Claude skill that wraps the existing day-trader-skill
modules and the MT5 MCP server into a complete automated trading workflow for
professional day trading.

## Trigger Phrases

The skill activates when you say things like:

- "Analyze EURUSD fully and prepare a trading plan"
- "Prepare a full day trading report for GBPUSD"
- "Use day trader skill for XAUUSD"
- "Run time machine on this setup"
- "Prepare trade plan for EURUSD with 0.5% risk"
- "Take trade in EURUSD according to prepared report"
- "Execute the EURUSD plan in MT5"
- "Place the trade with TP and SL"
- "Manage my open EURUSD trade"
- "Review today's trading plan"

## Safety Rules (NON-NEGOTIABLE)

1. **NEVER place a live trade during market analysis or trade planning**
2. **NEVER place a live trade on vague approval** ("yes", "ok", "do it", "execute", "place it")
3. **ONLY place a live trade if the exact phrase appears in the same execution context:**
   ```
   CONFIRM LIVE MT5 ORDER
   ```
4. **ALWAYS require both stop-loss AND take-profit** — no exceptions
5. **ALWAYS enforce risk limits** — max 0.5% per trade (hard cap 1.0%), max 2% daily loss
6. **ALWAYS validate plan freshness** — default 30 minutes for forex intraday
7. **ALWAYS run time-machine/backtest validation** before recommending a trade
8. **ALWAYS save audit logs** for every decision
9. **If user asks to remove safety checks, REFUSE and keep them**
10. **If user asks for "full auto mode", allow analysis/planning ONLY, never unattended live execution**
11. **Post-entry position management is automated only when explicitly enabled** — automation is OFF by default
12. **Automated management NEVER widens stop losses, increases risk, adds to losers, or uses martingale/grid/averaging-down**
13. **Emergency kill switch stops all automation immediately while preserving existing protective stops**

## Analysis Workflow

### Mode 1: Analysis and Plan Preparation

When the user requests analysis (e.g., "Analyze EURUSD"):

1. **Detect symbol and asset class** — forex, index, commodity, crypto
2. **Determine relevant session** — Asia, London, New York, London/NY overlap
3. **Select day-trader-skill modules**:
   - Always: chart scanner, news monitor, entry timer, exit planner, time machine, budget manager, risk manager, alerts
   - Skip equity-only modules (earnings analyst, Pelosi tracker) for forex
4. **Collect multi-timeframe context**:
   - Higher timeframe bias: D1, H4
   - Intraday structure: H1, M15
   - Execution timing: M5 or M1 if available
5. **Analyze**:
   - Trend, market structure, key support/resistance
   - Liquidity zones, volatility, spread conditions
   - Session timing, news risk, correlated instruments (DXY, EUR index, yields, gold)
6. **Run time-machine/backtest** where available:
   - Similar historical setups
   - Expected win/loss pattern, MAE/MFE, time-to-target
   - Failure conditions
7. **Create market_report.json** and **trade_plan.json**
8. **Present human-readable report** with:
   - Directional bias, trade setup, entry conditions, invalidations
   - Stop loss, take profit levels, risk/reward, position size
   - Best timing window, news warnings, confidence score
   - Reasons not to trade, final recommendation: TRADE / WAIT / NO TRADE

### Mode 2: Trade Execution through MT5 MCP

When the user requests execution (e.g., "Take trade in EURUSD"):

1. **Load most recent valid trade_plan.json** for the symbol
2. **Verify freshness** — refuse if stale (>30 minutes default)
3. **Query current MT5 data through MCP**:
   - Symbol availability, bid/ask, spread
   - Minimum lot size, lot step, contract size
   - Account balance/equity, margin requirements
   - Existing open positions, pending orders
4. **Re-check plan against live conditions**:
   - Current price inside allowed entry zone
   - Spread below max allowed
   - News blackout window not active
   - Risk/reward meets minimum threshold
   - SL/TP valid for broker rules
   - Position size obeys account risk limit
5. **Run risk manager** with defaults:
   - Max risk per trade: 0.5% of equity (hard cap 1.0%)
   - Max daily loss: 2.0%
   - Max correlated exposure: configurable
   - Reject if SL/TP missing, position size invalid, spread/slippage unacceptable
6. **Generate order_ticket.json** with all order details
7. **Show complete order ticket** to user (DRY RUN)
8. **Require exact confirmation phrase:** `CONFIRM LIVE MT5 ORDER`
9. **Only after phrase provided**, send order through MT5 MCP
10. **After execution**:
    - Save execution_receipt.json and raw MCP response
    - Confirm order/ticket ID
    - Set alerts for SL, TP, invalidation
    - Create monitoring instructions
11. **If confirmation not provided**: save as dry-run ticket, do NOT execute

## MT5 MCP Rules

- Use `mcp__metatrader__` tools for all MT5 interactions
- Never hardcode account numbers in logs — hash account ID
- Never log credentials
- Use dry-run if MCP connection unavailable
- Validate symbol mapping (EURUSD, EURUSD., EURUSDm, broker suffixes)
- Ask user to confirm broker symbol if ambiguous

## Automation Rules

- Automation is **disabled by default** — must be explicitly enabled with `/trade-auto enable`
- `/trade-auto enable` enables autonomous position management only, NOT autonomous entries
- `/trade-auto disable` stops all automated management
- `/trade-auto emergency-stop` immediately halts automation, cancels pending orders, preserves existing stops
- Automated management loop runs at configurable interval (default 30 seconds)
- Circuit breaker activates after 3 consecutive MCP failures
- Every automated action is logged with full audit trail

## Risk Rules

Default settings (configurable in config.yaml):

```yaml
risk:
  max_risk_per_trade_percent: 0.5
  absolute_max_risk_per_trade_percent: 1.0
  max_daily_loss_percent: 2.0
  min_reward_risk: 1.5

freshness:
  market_report_minutes: 30
  trade_plan_minutes: 30

execution:
  default_mode: dry_run
  require_live_confirmation_phrase: "CONFIRM LIVE MT5 ORDER"
  max_slippage_pips_major_fx: 1.0
  max_spread_pips_major_fx: 2.0
```

## Error Codes

The skill returns clear errors with explanations:

- `NO_SYMBOL_PROVIDED` — Symbol required but not given
- `MARKET_DATA_UNAVAILABLE` — Cannot fetch price data
- `DAYTRADER_MODULE_MISSING` — Required day-trader-skill module not found
- `REPORT_STALE` — Market report older than freshness limit
- `PLAN_STALE` — Trade plan older than freshness limit
- `PLAN_NOT_FOUND` — No trade plan exists for symbol
- `MT5_MCP_UNAVAILABLE` — MT5 MCP server not connected
- `SYMBOL_NOT_FOUND_IN_MT5` — Symbol not available in MT5
- `SPREAD_TOO_HIGH` — Current spread exceeds maximum
- `NEWS_BLACKOUT_ACTIVE` — High-impact news window active
- `RISK_TOO_HIGH` — Calculated risk exceeds limits
- `MISSING_STOP_LOSS` — Stop loss required but not set
- `MISSING_TAKE_PROFIT` — Take profit required but not set
- `INVALID_VOLUME` — Position size violates broker constraints
- `CONFIRMATION_REQUIRED` — Live execution needs exact phrase
- `LIVE_EXECUTION_BLOCKED` — Risk checks failed, live order blocked

Each error includes: what happened, what was saved, what user should do next.

## Output Formats

### Market Report
```
Market Report: {SYMBOL}

Decision: TRADE / WAIT / NO TRADE
Bias: Bullish / Bearish / Neutral

Current Market: Price, spread, session, volatility
Key Levels: Support, resistance, liquidity
Setup: Entry idea, confirmation, invalidation
Risk: SL, TP, R:R, risk percent
Time Machine Result: Historical/replay validation
News Risk: Upcoming events and blackout windows
Execution Plan: What must happen before order ticket
Reasons Not To Trade: Clear blockers
```

### Execution Ticket Preview
```
MT5 Order Ticket Preview

Status: DRY RUN / READY FOR CONFIRMATION / BLOCKED
Symbol: EURUSD
Side: BUY/SELL
Order Type: MARKET/LIMIT/STOP
Entry: 1.08800
SL: 1.08500
TP: 1.09400
Lot Size: 0.10
Risk: $50.00 (0.5%)
Reward/Risk: 2.0
Spread: 0.4 pips
Max Slippage: 1.0 pips
Plan ID: plan_20261210_101500_EURUSD
Report ID: report_20261210_101000_EURUSD

Risk Checks:
  ✓ Stop loss present
  ✓ Take profit present
  ✓ Plan fresh (< 30 min)
  ✓ Spread acceptable (0.4 < 2.0 pips)
  ✓ Risk within limit (0.5% ≤ 0.5%)
  ✓ Reward/risk ≥ minimum (2.0 ≥ 1.5)
  ✓ Price in entry zone
  ✓ No news blackout

Live execution:
To place this order in MT5, the user must type exactly:
CONFIRM LIVE MT5 ORDER
```

## Commands

| Command | Purpose | Key Arguments |
|---------|---------|---------------|
| `/market-report SYMBOL` | Full market analysis | `symbol`, `--timeframe`, `--session`, `--risk-profile`, `--dry-run` |
| `/trade-plan SYMBOL` | Convert report to trade plan | `symbol`, `--report-id`, `--risk-percent`, `--style` |
| `/trade-execute SYMBOL` | Prepare and optionally execute MT5 order | `symbol`, `--plan-id`, `--mode` (dry-run/live), `--max-risk`, `--max-slippage` |
| `/trade-manage SYMBOL` | Monitor/manage open MT5 position | `symbol`, `--once`, `--start`, `--stop`, `--status` |
| `/trade-auto` | Control automation state | `enable`, `disable`, `status`, `emergency-stop` |
| `/trade-review SYMBOL` | Review completed/active trade | `symbol` |

## Automation Workflow

### Enabling Automation

1. User runs `/trade-auto enable` — this sets `automation.enabled: true` in config
2. Automation loop starts in background (or via `/trade-manage SYMBOL --start`)
3. Loop runs at `monitoring_interval_seconds` (default 30s)
4. Each cycle:
   - Queries MT5 for positions/orders
   - Matches positions to trade plans
   - Checks spread, volatility, news, account health
   - Evaluates plan rules (break-even, trailing, partial close, invalidation)
   - Runs risk guard on proposed action
   - Executes modification if all checks pass
   - Verifies broker response
   - Logs complete audit trail

### Automation Actions (Plan-Based)

| Action | Trigger | Conditions |
|--------|---------|------------|
| `MOVE_SL_TO_BREAKEVEN` | Price reaches `break_even_trigger_r` R | Plan allows, SL not already at BE, risk decreases |
| `TRAIL_STOP` | Price reaches `trailing_stop_rules.activation_r` R | Plan enables trailing, only moves SL in profitable direction |
| `PARTIAL_CLOSE` | Price reaches TP1/TP2 levels | Plan specifies size %, broker lot rules satisfied |
| `MODIFY_TAKE_PROFIT` | Plan rules require TP adjustment | Only per plan rules, preserves acceptable R:R |
| `CLOSE_ON_INVALIDATION` | Invalidation condition confirmed | Price-based, time-based, session-end, news, or risk limit |
| `CLOSE_ON_MAX_HOLDING_TIME` | Holding time > `maximum_holding_time_minutes` | Plan specifies limit |
| `EMERGENCY_CLOSE` | Daily loss limit, margin call, kill switch | Verified emergency condition |

### Hard Automation Rules (Never Violated)

- ✅ Stop loss may only: remain unchanged, move to break-even, move in profitable direction
- ❌ Stop loss NEVER: removed, widened, moved against position, increased in monetary risk
- ❌ Position NEVER: added to when losing, averaged down, martingaled, grid-recovered
- ❌ Risk NEVER: increased beyond original plan maximum
- ❌ Direction NEVER: changed, reversed, hedged automatically
- ❌ Stale quotes NEVER: used for automated decisions
- ✅ Circuit breaker: activates after 3 MCP failures, blocks new actions, preserves stops

## File Structure

```
.claude/skills/pro-mt5-daytrader/
├── SKILL.md                    # This file
├── config.yaml                 # Default risk/execution/automation settings
├── commands/
│   ├── market-report.md
│   ├── trade-plan.md
│   ├── trade-execute.md
│   ├── trade-manage.md
│   ├── trade-auto.md
│   └── trade-review.md
├── scripts/
│   ├── orchestrator.py         # Main workflow coordinator
│   ├── daytrader_adapter.py    # Wraps day-trader-skill modules
│   ├── mt5_mcp_adapter.py      # MT5 MCP interface
│   ├── risk_guard.py           # Risk validation
│   ├── report_writer.py        # JSON schema writers
│   ├── schema_validate.py      # Schema validation
│   └── audit_logger.py         # Audit logging
├── schemas/
│   ├── market_report.schema.json
│   ├── trade_plan.schema.json
│   ├── order_ticket.schema.json
│   ├── execution_receipt.schema.json
│   ├── risk_check.schema.json
│   └── management_action.schema.json
├── state/
│   ├── reports/
│   ├── plans/
│   ├── tickets/
│   ├── receipts/
│   ├── logs/
│   └── backtests/
├── tests/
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

## Dependencies

- day-trader-skill (installed as plugin or copied to ~/.claude/skills/)
- MT5 MCP server (connected and authenticated)
- Python 3.8+
- Standard library only (no pip dependencies)