---
name: trade-auto
description: Control automation state for position management
argument-hint: enable|disable|status|emergency-stop
---

# /trade-auto

Control the global automation state for autonomous position management.

## Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `action` | Yes | Action to perform: `enable`, `disable`, `status`, `emergency-stop` |

## Actions

### `enable`
Enables global automation for autonomous position management.
- Sets `automation.enabled: true` in config
- Requires: emergency kill switch is NOT active
- Does NOT enable autonomous entries (those still require `CONFIRM LIVE MT5 ORDER`)

### `disable`
Disables global automation.
- Sets `automation.enabled: false` in config
- Stops all automated management loops
- Preserves existing protective stops on open positions

### `status`
Shows current automation status:
- Global enabled/disabled
- Emergency kill switch state
- Autonomous position management enabled
- Autonomous entries enabled
- Circuit breaker status
- Consecutive failure count
- Monitoring interval

### `emergency-stop`
Immediately halts all automation:
1. Sets `automation.enabled: false` and `automation.emergency_kill_switch: true`
2. Cancels all pending orders created by this skill (when broker state verifiable)
3. Stops all non-emergency modifications
4. **Preserves all existing protective stops**
5. Produces audit report showing what was stopped, cancelled, retained, or could not be verified

## Examples

```
/trade-auto enable
/trade-auto disable
/trade-auto status
/trade-auto emergency-stop
```

## Output (status)

```
Automation Status:
  Global Enabled: true
  Emergency Kill Switch: false
  Autonomous Position Management: true
  Autonomous Entries: false
  Circuit Breaker: inactive
  Consecutive Failures: 0
  Monitoring Interval: 30 seconds
  Max Failures Before Breaker: 3
```

## Notes

- **Automation is OFF by default** after installation
- **Enabling automation does NOT enable autonomous entries** — initial entries still require `CONFIRM LIVE MT5 ORDER`
- **Emergency stop never removes existing stops** — it only prevents new actions
- To recover from emergency stop: resolve the issue, then `/trade-auto enable`
- To recover from circuit breaker: check MT5 connection, then `/trade-auto enable` (resets failure counter)