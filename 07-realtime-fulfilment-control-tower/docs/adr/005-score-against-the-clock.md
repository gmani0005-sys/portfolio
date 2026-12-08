# ADR 005: Score open orders against the clock, not only when events arrive

**Status:** Accepted

## Context
The most expensive failures are **silent**: an order whose pick task was never released, or a parcel nobody scanned. These orders emit **no events**, so logic that only re-evaluates an order when it receives an event never notices them.

## Decision
Risk is a function of `(latest state, now)`:
- The hot path evaluates `OpenOrderRisk(now())` every minute for every open order.
- The warm path's `gold_order_risk` uses `current_timestamp()` at each refresh.
- `STALLED` fires when time-in-stage exceeds the stage plan × 2.5, never sooner than 180 minutes, plus the scan-lag allowance.

## Consequences
- Silent stalls surface while they can still be fixed. In the replay, 145 of 147 late orders were flagged before their promise time, stall-caused delays included.
- Scoring cost grows with the number of **open** orders, not with event volume. That is a small, bounded set (a few thousand), so a per-minute evaluation is cheap.
