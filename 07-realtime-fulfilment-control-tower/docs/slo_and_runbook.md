# SLOs and on-call runbook

## Service level objectives

| SLO | Target | Measured by |
|---|---|---|
| Alert latency (event at source → Activator evaluation) | p95 < 90 s | `PipelineHealth(15m)` p95 broker-to-query + 60 s Activator cycle |
| Hot-path ingestion latency (broker → queryable) | p95 < 60 s | `PipelineHealth(15m).p95_broker_to_query_s` |
| Warm-path freshness (`orders_current`) | < 5 min behind the broker | Lakeflow event log: streaming backlog |
| Contract invalid rate | < 0.5% of events | `PipelineHealth` / `silver_order_events_rejected` |
| Gold availability for Power BI | 99.5% business hours | Mirroring status + Direct Lake fallback alerts |

## Runbook

### 1. Alerts stop, or the live dashboard goes stale
1. Run `PipelineHealth(15m)`. If `events = 0`, check the Eventstream status and the Event Hubs consumer group `fabric-rti` lag in the Azure portal.
2. Databricks still healthy (bronze row count rising)? Then the source is fine and the issue is Fabric-side: restart the Eventstream destination.
3. Both stopped? This is a producer outage. Page the OMS on-call, quoting the last `enqueued_ts`.

### 2. Invalid-rate SLO breached
1. `RejectedOrderEvents | where ingested_ts > ago(1h) | mv-expand failed_rules | summarize count() by tostring(failed_rules)`.
2. A single rule dominating usually means a producer deployment changed a field. Share the sample payloads with the OMS team and reference the contract (`contracts/order_event.v2.yaml`).
3. Valid data keeps flowing: rejects are isolated, never blocking.

### 3. Warehouse surge alert (> 25 stalled orders in one DC)
1. Open the action queue filtered to the warehouse. If the stalls cluster in `PAID`, it's a picking backlog. In `PICKED`/`PACKED`, check scanner connectivity (buffered uploads look like stalls).
2. If scanners are offline, expect a burst of late events when they reconnect. No data loss: sequence-based state handles late arrivals.

### 4. Warm-path pipeline failure
1. Lakeflow notifies on-call by email. Read `error.exceptions[0].message` in the event log.
2. Expectation failures on `dim` tables fail fast by design. Fix the master data and re-run.
3. **Never** run a full refresh of streaming tables without approval: it reprocesses from the earliest retained offset.

### 5. Changing a risk threshold
1. Edit `config/sla_rules.yaml`, run `python scripts/generate_kql.py`, then run `python scripts/replay.py --days 10` and compare precision and recall with ADR 004.
2. Open a pull request. CI verifies the KQL and Python agree. Deploy the bundle and run the KQL scripts.
