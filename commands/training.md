---
name: training
description: Control autonomous training system for MT5 demo trading
argument-hint: "start|stop|pause|resume|status|report|review|reset-circuit-breaker|emergency-stop [options]"
---

# /training

Control the autonomous training system for MT5 demo trading.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `action` | Yes | Action to perform: `start`, `stop`, `pause`, `resume`, `status`, `report`, `review`, `reset-circuit-breaker`, `emergency-stop` |

## Options

### `/training start`

Start the autonomous training worker.

| Option | Required | Description |
|--------|----------|-------------|
| `--symbols` | No | Comma-separated symbols to trade (default: EURUSD) |
| `--interval` | No | Scan interval in seconds (default: 60) |
| `--session` | No | Trading session filter (asia, london, new_york, overlap) |
| `--strategy` | No | Strategy mode (active, conservative, aggressive) |

### `/training stop`

Stop the training worker gracefully.

### `/training pause`

Pause the training worker.

### `/training resume`

Resume the paused training worker.

### `/training status`

Show current training worker status.

### `/training report`

Generate performance report.

| Option | Required | Description |
|--------|----------|-------------|
| `--period` | No | Report period: `today`, `7d`, `30d`, `all` (default: today) |
| `--symbol` | No | Filter by symbol |

### `/training review`

Review recent trades and mistakes.

| Option | Required | Description |
|--------|----------|-------------|
| `--last` | No | Number of recent trades to review (default: 50) |
| `--symbol` | No | Filter by symbol |

### `/training reset-circuit-breaker`

Reset the circuit breaker after manual verification.

### `/training emergency-stop`

Emergency stop - immediately halt all automation.

## Examples

```
/training start
/training start --symbols EURUSD,GBPUSD,USDJPY --interval 60 --session london
/training start --symbols EURUSD --strategy conservative
/training stop
/training pause
/training resume
/training status
/training report --period 7d
/training report --period 30d --symbol EURUSD
/training review --last 50
/training review --last 20 --symbol EURUSD
/training reset-circuit-breaker
/training emergency-stop
```

## Safety Notes

- Training mode **only works with verified MT5 demo accounts**
- Live accounts are **permanently blocked** from training mode
- No live trades are executed in training mode
- All orders execute on demo account only
- Circuit breaker activates after 3 consecutive failures
- Emergency stop preserves existing protective stops
- Training ignores `CONFIRM LIVE MT5 ORDER` phrases

## Persistence

The training daemon uses OS-appropriate persistence:
- **Linux**: systemd user service
- **macOS**: launchd agent
- **Windows**: Task Scheduler task
- **Fallback**: Supervised Python daemon

The daemon survives:
1. Claude Code becoming idle
2. Terminal disconnecting
3. Temporary MT5/MCP disconnections
4. Worker restarts
5. Computer restarts (if service installed)

## Training Configuration

Key training settings in `config.yaml`:

```yaml
training:
  enabled: false
  demo_only: true
  autonomous_entries: true
  autonomous_management: true
  default_symbols: [EURUSD]
  scan_interval_seconds: 60
  position_monitor_interval_seconds: 15
  strategy_review_after_closed_trades: 20
  minimum_trades_for_challenger: 100
  minimum_out_of_sample_trades: 30
  max_challengers_per_review: 5
  require_time_machine: true
  require_verified_demo_account: true
  prevent_duplicate_workers: true
  persist_across_restart: true

training_risk:
  risk_per_trade_percent: 0.25
  absolute_max_risk_per_trade_percent: 0.50
  max_daily_loss_percent: 1.50
  max_weekly_loss_percent: 3.00
  max_total_open_risk_percent: 1.00
  max_simultaneous_positions: 3
  max_positions_per_symbol: 1
  min_reward_risk: 1.50
  max_consecutive_losses: 5
  daily_trade_limit: 10
  cooldown_after_loss_minutes: 15
  cooldown_after_consecutive_losses_minutes: 60
```

## Training Risk Limits

| Limit | Default | Description |
|-------|---------|-------------|
| Risk per trade | 0.25% | Maximum risk per trade |
| Absolute max risk | 0.50% | Hard cap, never exceeded |
| Daily loss | 1.50% | Maximum daily loss |
| Weekly loss | 3.00% | Maximum weekly loss |
| Total open risk | 1.00% | Maximum total open risk |
| Max positions | 3 | Maximum simultaneous positions |
| Max per symbol | 1 | Maximum positions per symbol |
| Min R:R | 1.50 | Minimum reward:risk ratio |
| Max consecutive losses | 5 | Before cooldown |
| Daily trade limit | 10 | Maximum trades per day |
| Cooldown after loss | 15 min | After any loss |
| Cooldown after consecutive losses | 60 min | After consecutive losses |

## Demo Account Verification

Before starting, the system verifies:

1. Account ID and server
2. Broker name
3. Account trade mode = "demo"
3. Account currency
4. Balance and equity
5. Trading permissions
6. Symbol availability

If verification fails:
- `TRAINING_DEMO_ACCOUNT_NOT_VERIFIED` - Account type unknown or not demo
- `TRAINING_LIVE_ACCOUNT_BLOCKED` - Account is live/real/contest

**This verification cannot be disabled by configuration.**