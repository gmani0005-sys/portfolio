# ADR 002: Separate hot and warm paths, one source of rules

**Status:** Accepted

## Context
Operations want alerts within a minute. Analysts want complete, deduplicated, historised data. A single pipeline serving both either over-pays for latency on analytics or under-delivers latency on alerts.

## Decision
| | Hot path (Fabric Eventhouse) | Warm path (Databricks) |
|---|---|---|
| Latency target | < 60 s event to alert | minutes (continuous pipeline) |
| State | `OrdersLatest` materialized view (`arg_max` by sequence) | Auto CDC SCD1 `orders_current` + SCD2 history |
| Retention | 90 days typed, 7 days raw | indefinite (Delta, time travel) |
| Consumers | Activator, real-time dashboard | Power BI (Direct Lake), SQL, data science |

The risk rules (stage plans, stall thresholds, scan-lag allowances) live in **`config/sla_rules.yaml`**:
- Python reads the file directly.
- `scripts/generate_kql.py` renders it into KQL functions (`SlaPlan`, `RiskParams`).
- The data contract renders into `ContractViolations` the same way.
- CI checks the committed KQL equals the generated KQL and that both engines hold identical numbers.

## Consequences
Changing a threshold is a one-line YAML change, reviewed in a pull request and deployed to both engines. The scoring formula itself is still written twice (PySpark and KQL), short and side by side. A parity test running both engines on the same data is the next step (see the README).
