# ADR 004: Tune the risk rules by replaying history, not by intuition

**Status:** Accepted

## Context
An alert nobody trusts gets muted. Before go-live we needed evidence of how early the rules catch late deliveries and how many alerts are false.

## Method
`scripts/replay.py` re-scores every open order every 15 minutes, using **only events that had reached the broker by then** (late scanner uploads included). It then compares the results with what actually happened. Run on a simulated 10-day stream: 7,000 orders, 46,013 events, 147 late deliveries with a known outcome.

## Results by rule version

| Version | Change | Early-warning recall | Median lead time | Precision (all warnings) | STALLED precision |
|---|---|---|---|---|---|
| v1 | stall = 2.5 × plan | 98.6% | 4.9 h | 41.7% | 16.2% |
| v2 | + 180-min minimum stall time | 98.6% | 4.9 h | 47.1% | 19.7% |
| **v3** | + 180-min scan-lag allowance for stages waiting on warehouse scans | **98.6%** | **4.9 h** | **58.0%** | **27.3%** |

Root cause found during tuning: most false stalls were orders whose next **warehouse scan was still buffered on a handheld**. The order looked stuck but had in fact moved. The allowance removed those without losing a single early catch.

## Decision
Ship v3. Route STALLED warnings to operations channels (48.7% of them coincide with a real disruption, such as a picking backlog or a genuine stall, even when the delivery buffer later absorbs it). Route AT_RISK warnings (90.2% precise) to dispatch and customer care. Re-run the replay whenever the rules change. Raw outputs are in `docs/replay_results*.json`.
