# Breakout Strategy with Trailing SL - Documentation

## Overview

This is a Pine Script v6 strategy based on the LuxAlgo Breakout indicator, modified to include advanced risk management, position sizing, and filtering capabilities. The strategy identifies breakouts from higher timeframe (HTF) consolidation ranges and executes trades with sophisticated stop loss management including break-even moves, pyramiding, and trailing stops.

---

## Table of Contents

1. [Strategy Logic](#strategy-logic)
2. [Input Parameters](#input-parameters)
3. [Entry Conditions](#entry-conditions)
4. [Exit Management](#exit-management)
5. [Risk Management](#risk-management)
6. [Filtering Systems](#filtering-systems)
7. [Visual Elements](#visual-elements)
8. [Alerts](#alerts)
9. [Code Structure](#code-structure)

---

## Strategy Logic

### Core Concept
The strategy tracks higher timeframe (HTF) high/low levels and enters trades when price breaks out of these levels on the current timeframe.

### Breakout Detection
- **Bullish Breakout**: Close crosses above the HTF high level
- **Bearish Breakout**: Close crosses below the HTF low level

### HTF Calculation Methods
1. **HTF Mode**: Uses a specific higher timeframe (e.g., Daily, Weekly)
2. **Mult Mode**: Uses a multiple of the current timeframe

---

## Input Parameters

### Set Higher TimeFrame
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `opt` | string | "HTF" | Choose between HTF or Mult mode |
| `res` | timeframe | "D" | Higher timeframe when using HTF mode |
| `mlt` | int | 3 | Multiplier when using Mult mode |

### Set Win / Loss Level (Visual Only)
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `iTP` | string | "W : L" | TP/SL calculation method |
| `w` | int | 2 | Win ratio multiplier |
| `l` | int | 1 | Loss ratio multiplier |
| `percW` | float | 5% | Win percentage |
| `percL` | float | 2% | Loss percentage |

### Loss Settings
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `loss` | string | "RCM" | Base for SL: RCM, ATR, or Last Swing |
| `RcmAtrM` | int | 3 | Multiplier for ATR/RCM |
| `len` | int | 10 | Swing length for pivot detection |

### Strategy Settings
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `quickMode` | bool | false | Disable all filters (match indicator signals) |
| `signalInterval` | int | 0 | Minutes between signals (0 = no limit) |
| `use50PercentSL` | bool | true | Use 50% SL for large candles |
| `allowMultiplePositions` | bool | true | Allow new signals while in position |

### SL/TP Settings
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `swingLookback` | int | 10 | Candles to look back for swing high/low |
| `beRatio` | float | 0.5 | Move to BE at this profit ratio |
| `trailRatio` | float | 0.5 | Start trailing at this profit ratio |
| `riskRewardRatio` | float | 2.0 | Risk:Reward ratio for TP |

### Stop Loss Rules
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useMaxSLPoints` | bool | true | Cap stop loss distance |
| `maxSLPoints` | float | 100 | Maximum SL points allowed |
| `reducedSLPoints` | float | 50 | Reduced SL when max exceeded |

### Risk Management
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useDailyLossLimit` | bool | true | Enable daily loss limit |
| `dailyLossLimit` | float | 1000 | Max daily loss in dollars |

### Position Sizing
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useTimBasedSize` | bool | true | Use time-based position sizing |
| `nightContracts` | int | 5 | Contracts during 16:00-07:00 |
| `dayContracts` | int | 2 | Contracts during 07:00-16:00 |

### Pyramiding
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `usePyramiding` | bool | true | Enable pyramiding |
| `pyramidAddSize` | int | 1 | Contracts to add per level |
| `pyramidStartRatio` | float | 1.5 | Start pyramiding at this R multiple |
| `pyramidInterval` | float | 0.5 | Add every X R multiple |

### Backtest Period
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useBacktestRange` | bool | false | Limit backtest to date range |
| `backtestStartDate` | time | Jan 1, 2024 | Start date |
| `backtestEndDate` | time | Dec 31, 2024 | End date |

### Trading Hours
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useSessionFilter` | bool | false | Enable session filtering |

#### Session 1
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useSession1` | bool | true | Enable session 1 |
| `session1StartHour` | int | 2 | Start hour |
| `session1StartMin` | int | 0 | Start minute |
| `session1EndHour` | int | 5 | End hour |
| `session1EndMin` | int | 0 | End minute |

#### Session 2
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useSession2` | bool | true | Enable session 2 |
| `session2StartHour` | int | 8 | Start hour |
| `session2StartMin` | int | 30 | Start minute |
| `session2EndHour` | int | 11 | End hour |
| `session2EndMin` | int | 0 | End minute |

#### Session 3
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useSession3` | bool | true | Enable session 3 |
| `session3StartHour` | int | 13 | Start hour |
| `session3StartMin` | int | 0 | Start minute |
| `session3EndHour` | int | 17 | End hour |
| `session3EndMin` | int | 0 | End minute |

### Trading Days
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `useDayFilter` | bool | false | Enable day filtering |
| `tradeMonday` | bool | true | Trade on Monday |
| `tradeTuesday` | bool | true | Trade on Tuesday |
| `tradeWednesday` | bool | true | Trade on Wednesday |
| `tradeThursday` | bool | true | Trade on Thursday |
| `tradeFriday` | bool | true | Trade on Friday |
| `tradeSaturday` | bool | false | Trade on Saturday |
| `tradeSunday` | bool | false | Trade on Sunday |

---

## Entry Conditions

### Long Entry
```
canEnterLong = breakTop AND (quickMode OR (canTradeWithLimit AND inBacktestPeriod AND inTradingHours AND isTradingDay))
```

### Short Entry
```
canEnterShort = breakBtm AND (quickMode OR (canTradeWithLimit AND inBacktestPeriod AND inTradingHours AND isTradingDay))
```

### Entry Flow
1. Detect breakout (price crosses HTF high/low)
2. Check all filters (unless Quick Mode enabled)
3. Close opposite position if exists
4. Calculate stop loss from swing high/low
5. Apply max SL rules if enabled
6. Calculate take profit using R:R ratio
7. Enter position with time-based sizing

---

## Exit Management

### Stop Loss Calculation
1. **Initial SL**: Based on swing low (longs) or swing high (shorts) over `swingLookback` period
2. **Max SL Rule**: If SL > `maxSLPoints`, reduce to `reducedSLPoints`

### SL Progression (3 Stages)

#### Stage 1: Break Even
- **Trigger**: Profit reaches `beRatio` × initial risk (default 0.5R)
- **Action**: Move SL to entry price
- **Debug Label**: Purple "→ BE"

#### Stage 2: Pyramiding
- **Trigger**: Profit reaches `pyramidStartRatio` (default 1.5R)
- **Action**: Add `pyramidAddSize` contracts every `pyramidInterval` (default 0.5R)
- **SL Adjustment**: Move to 0.5R below/above current price after adding

#### Stage 3: Trailing
- **Trigger**: Profit reaches `trailRatio` (default 0.5R)
- **Action**: Trail SL using swing lows (longs) or swing highs (shorts)
- **Debug Label**: Orange "→ TRAIL"

### Exit Reasons (Debug Labels)
| Color | Reason | Description |
|-------|--------|-------------|
| Green | TP HIT | Take profit reached |
| Blue | BE STOP | Stopped at break even |
| Orange | TRAIL STOP | Trailing stop hit |
| Red | INIT SL | Original stop loss hit |

---

## Risk Management

### Daily Loss Limit
- Tracks equity at start of each day
- Stops trading when `currentDayPnL <= -dailyLossLimit`
- Resets at start of new trading day
- Visual: Red background when limit reached

### Position Sizing
- **Night (16:00-07:00)**: Uses `nightContracts`
- **Day (07:00-16:00)**: Uses `dayContracts`
- Visual: Blue background for night, green for day

### Max Stop Loss
- If calculated SL > `maxSLPoints` (default 100)
- Reduce to `reducedSLPoints` (default 50)
- Prevents oversized risk on volatile moves

---

## Filtering Systems

### Filter Hierarchy
All filters are bypassed when `quickMode = true`

1. **Daily Loss Limit** (`canTradeWithLimit`)
2. **Backtest Period** (`inBacktestPeriod`)
3. **Trading Hours** (`inTradingHours`)
4. **Trading Days** (`isTradingDay`)

### Session Logic
```pinescript
inTradingHours = quickMode ? true : (useSessionFilter ? (inSession1 or inSession2 or inSession3) : true)
```

### Day Logic
```pinescript
isTradingDay = not useDayFilter or (currentDayOfWeek matches enabled days)
```

---

## Visual Elements

### Plot Shapes
- **Green Triangle Up**: Long entry
- **Red Triangle Down**: Short entry
- **Gray X**: Position closed

### Plot Lines
- **Red Line**: Current stop loss level (while in position)

### Background Colors
| Color | Meaning |
|-------|---------|
| Red (85% transparent) | Daily loss limit reached |
| Blue (97% transparent) | Night session (time-based sizing) |
| Green (97% transparent) | Day session (time-based sizing) |
| Teal (95% transparent) | Session 1 active |
| Purple (95% transparent) | Session 2 active |
| Orange (95% transparent) | Session 3 active |
| Silver (93% transparent) | HTF timeframe change |

### Labels (on last bar)
1. **Daily P&L**: Shows current day profit/loss
2. **Contracts**: Shows current position size with 🌙/☀️
3. **Pyramid Level**: Shows current pyramid level and R ratio
4. **Active Session**: Shows which session is currently active

### Debug Labels
- **Entry Label** (Blue): Shows entry direction, initial SL, risk
- **BE Label** (Purple): Shows when moved to break even
- **Trail Label** (Orange): Shows when trailing started
- **Exit Label** (Color-coded): Shows exit reason and price

---

## Alerts

### Available Alerts
```pinescript
alertcondition(brOutBl, 'Bullish Breakout', 'Bullish Breakout')
alertcondition(brOutBr, 'Bearish Breakout', 'Bearish Breakout')
```

---

## Code Structure

### Main Sections
1. **Settings** (Lines 1-35): Visual settings from original indicator
2. **Strategy Settings** (Lines 36-130): All strategy-specific inputs
3. **Calculations** (Lines 131-145): Core calculations (ATR, RCM, pivots)
4. **UDT** (Lines 146-155): User-defined type for breakout tracking
5. **Methods/Functions** (Lines 156-200): Helper functions
6. **Strategy Variables** (Lines 201-240): State tracking variables
7. **Execution** (Lines 241-320): HTF level tracking and breakout detection
8. **Strategy Execution** (Lines 321-450): Entry/exit logic
9. **SL Management** (Lines 451-520): BE, pyramiding, trailing logic
10. **Debug Labels** (Lines 521-600): Exit reason tracking
11. **Plot Trade Markers** (Lines 601-680): Visual elements
12. **Alerts** (Lines 681-685): Alert conditions

### Key Variables
```pinescript
// Position state
var float currentStopLoss = na
var bool inPosition = false
var float entryPrice = na
var float initialRisk = na
var bool movedToBE = false
var bool trailingActive = false

// Pyramiding
var int pyramidLevels = 0
var float lastPyramidRatio = 0.0

// Daily tracking
var float dailyStartEquity = strategy.initial_capital
var bool dailyLimitReached = false
```

---

## Usage Examples

### Basic Setup (Match Indicator)
```
Quick Mode: ON
```
All filters disabled, trades on every breakout signal.

### Conservative Day Trading
```
Quick Mode: OFF
Use Trading Hours Filter: ON
  - Session 1: 02:00-05:00 (OFF)
  - Session 2: 08:30-11:00 (ON)
  - Session 3: 13:00-17:00 (ON)
Use Trading Days Filter: ON
  - Monday-Thursday: ON
  - Friday-Sunday: OFF
Daily Loss Limit: $500
```

### Aggressive with Pyramiding
```
Quick Mode: OFF
Use Pyramiding: ON
  - Add Contracts: 2
  - Start at: 1.0R
  - Add every: 0.5R
Risk:Reward Ratio: 3.0
Night Contracts: 10
Day Contracts: 5
```

---

## Troubleshooting

### Trade Exited Unexpectedly
Check debug labels for exit reason:
- **BE STOP**: Price retraced to entry after moving to BE
- **TRAIL STOP**: Trailing stop was hit
- **TP HIT**: Take profit was reached

### No Trades Executing
Check filters in order:
1. Is Quick Mode off and filters enabled?
2. Is current time within trading hours?
3. Is current day enabled for trading?
4. Is daily loss limit reached?
5. Is backtest period active?

### Stop Loss Too Wide/Narrow
Adjust:
- `swingLookback`: Higher = wider SL
- `maxSLPoints` / `reducedSLPoints`: Cap maximum SL

---

## Version History

- **v1.0**: Initial conversion from indicator to strategy
- **v2.0**: Added 3-session trading hours with individual controls
- **v2.1**: Added trading days filter with tick boxes
- **v2.2**: Added debug labels for exit reason tracking

---

## License

This work is licensed under Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)
https://creativecommons.org/licenses/by-nc-sa/4.0/

© LuxAlgo - Modified to Strategy
