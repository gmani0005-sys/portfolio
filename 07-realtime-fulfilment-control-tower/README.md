# Real-Time Order Fulfilment Control Tower

**Databricks · Microsoft Fabric Real-Time Intelligence · Power BI Direct Lake · Event Hubs · Unity Catalog · KQL · PySpark · Asset Bundles**

> Flags **98.6% of late deliveries before the promise time is missed**, a median **4.9 hours ahead**, while there is still time to expedite, re-route or warn the customer. These figures come from a replay of a 10-day, 7,000-order event stream.

![Replay results](screenshots/replay_results.png)

An omnichannel retailer ships from four warehouses with three carriers. Today it finds out about late deliveries the next morning, from a report. This platform watches every order event as it happens. It scores every open order against its promise every minute, sends the right team an alert, and gives leadership a live and historical view in Power BI. Databricks does the processing, Fabric does the real-time and BI serving, and everything is deployed and tested as code.

```mermaid
flowchart LR
    OMS[Order Management System] -->|order events JSON<br/>at-least-once| EH[(Azure Event Hubs<br/>oms.order-events)]

    subgraph DBX [Azure Databricks · warm path]
        EH -->|consumer group: databricks| B[bronze_order_events]
        B --> S[silver_order_events<br/>contract expectations<br/>watermark dedup]
        B --> RJ[silver_order_events_rejected]
        S -->|Auto CDC SCD1| OC[orders_current]
        S -->|Auto CDC SCD2| OH[order_status_history]
        S --> GF[gold_fulfilment_fact<br/>gold_fulfilment_hourly]
        OC --> GR[gold_order_risk]
        UC{{Unity Catalog<br/>grants · row filters}}
    end

    subgraph FAB [Microsoft Fabric · hot path + serving]
        EH -->|consumer group: fabric-rti| ES[Eventstream]
        ES --> EV[(Eventhouse<br/>update policies · OrdersLatest MV)]
        EV --> RK[OpenOrderRisk now<br/>every minute]
        RK --> ACT[Activator<br/>Teams / email alerts]
        RK --> RTD[Real-Time Dashboard]
        MIR[Mirrored Databricks catalog<br/>no data copy] --> SM[Direct Lake semantic model<br/>RLS · 20 measures]
    end

    GF & GR --> MIR
    SM --> PBI[Power BI<br/>exec + regional reports]
    YAML[[config/sla_rules.yaml<br/>contracts/order_event.v2.yaml]] -.same rules.-> S & GR & EV & RK
```

---

## The business problem

| Today | With the control tower |
|---|---|
| Late deliveries discovered the next day in a batch report | Flagged a median **4.9 h before** the promise is missed |
| A stuck order is invisible until a customer complains | **Silent stalls** detected by scoring against the clock (no event needed) |
| Ops, dispatch and care all read the same report | Alerts routed by type: warehouse stalls → ops channel, Express at-risk → dispatch, high-value breaches → customer care |
| Bad data from upstream breaks reports quietly | A **data contract** enforced at ingestion; violations quarantined with the rule names, valid data keeps flowing |

## Results (replay evaluation)

`python scripts/replay.py --days 10` re-scores every open order every 15 minutes using **only the events that had reached the broker by then**, then compares with what actually happened:

| Metric | Result |
|---|---|
| Late orders flagged before their promise (recall) | **98.6%** (145 of 147) |
| Lead time of the first warning | median **4.9 h**, 25th percentile 4.8 h |
| Precision of AT_RISK warnings | **90.2%** |
| Precision of all warnings (v3 rules) | **58.0%**, up from 41.7% with v1, at the same recall ([ADR 004](docs/adr/004-tuning-risk-rules-with-replay.md)) |
| Contract violations quarantined / duplicates removed | 140 / 411 of 46,013 events |

**How the rules were tuned:** v1 raised too many false stalls. Replay analysis traced most of them to **warehouse scans buffered on offline handhelds**: the order looked stuck but had already moved. Two changes in the rules YAML (a minimum stall time and a scan-lag allowance) raised precision from 41.7% to 58.0% without losing a single early catch.

### What operations saw at 23:00 on day 2 (sample data, during the Pune picking backlog)

```
warehouse   ON_TRACK  AT_RISK  STALLED  BREACHED
DC-CHENNAI       292        0        1         0
DC-DELHI         308        0        1         0
DC-KOLKATA       161        0        2         0
DC-PUNE          218        0        4         1     <- half the network's stalls, mostly stuck in PAID (picking)

BREACHED  ORD-0000102  DC-PUNE     OUT_FOR_DELIVERY  Promise time has passed
STALLED   ORD-0001264  DC-KOLKATA  PAID              No progress for 2334 min in PAID (plan 360)
STALLED   ORD-0001734  DC-PUNE     PAID              No progress for 620 min in PAID (plan 120)
```
Reproduce with `python scripts/control_tower_at.py "2026-11-24T23:00:00"`.

## Key design decisions

| Decision | Why | ADR |
|---|---|---|
| Databricks processes, Fabric serves | Spark streaming + Unity Catalog for governed processing; KQL, Activator and Power BI for consumption, with no copy jobs | [001](docs/adr/001-databricks-processing-fabric-serving.md) |
| Separate hot path (Eventhouse, < 60 s) and warm path (Delta, minutes) | Alert latency and analytical completeness have different costs, so each path is optimised separately | [002](docs/adr/002-hot-and-warm-paths-single-rule-source.md) |
| **One YAML file for the rules**, KQL generated from it | Both engines score with identical thresholds; CI fails on drift | [002](docs/adr/002-hot-and-warm-paths-single-rule-source.md) |
| Direct Lake on a mirrored Unity Catalog | Fresh BI without import refreshes or duplicated data; UC stays the governance authority | [003](docs/adr/003-direct-lake-on-mirrored-unity-catalog.md) |
| Rules tuned by replaying history | Evidence over intuition: precision and recall measured before go-live | [004](docs/adr/004-tuning-risk-rules-with-replay.md) |
| Score against the clock, not only on events | Silent failures emit no events | [005](docs/adr/005-score-against-the-clock.md) |

## Reliability engineering

| Real-world problem | Handling |
|---|---|
| At-least-once delivery (duplicates) | `dropDuplicatesWithinWatermark` on `event_id` (4 h watermark bounds state); `arg_max` by sequence in KQL |
| Late, out-of-order scans (offline handhelds) | State ordered by the producer's `sequence_no`, never arrival time: a late PICKED never rewinds a PACKED order |
| Schema evolution | Contract v2 is backward compatible; v1 and v2 producers both validate (tested) |
| Bad records | Contract rules generated from YAML → Lakeflow expectations + KQL update policy; rejects stored with failed rule names |
| Secrets | Event Hubs connection string from a Databricks secret scope; Fabric mirroring through a dedicated service principal with `EXTERNAL USE SCHEMA` |
| Operations | [SLOs and on-call runbook](docs/slo_and_runbook.md): latency, freshness, invalid rate; step-by-step incident playbooks |

## Repository layout

```
config/sla_rules.yaml               stage plans, promise hours, stall thresholds (single source of truth)
contracts/order_event.v2.yaml       producer data contract (fields, enums, patterns, SLOs)
src/control_tower/                  rules, stream transforms and risk scoring: tested PySpark
src/transformations/                Lakeflow Declarative Pipeline (bronze → silver → Auto CDC → gold)
databricks.yml, resources/          Asset Bundle: serverless pipeline, dev/prod, continuous in prod
sql/00_unity_catalog.sql            catalog, row-filter function, secured views, least-privilege grants
fabric/eventhouse/                  KQL: generated rules, tables, update policies, MV, risk functions
fabric/activator/                   alert rules and routing
fabric/realtime_dashboard/          live operations wall (6 KQL tiles)
powerbi/…SemanticModel/             Direct Lake model in TMDL: 5 tables, 5 region roles, 20 measures
docs/adr/                           architecture decision records
docs/slo_and_runbook.md             SLOs and incident playbooks
scripts/                            event simulator, replay evaluation, KQL generator, point-in-time view
tests/                              24 tests: transforms, streaming, risk rules, cross-platform consistency
```

## Run locally (no cloud needed)

```bash
pip install -r ../requirements-dev.txt                        # PySpark 4, Java 17+
python scripts/simulate_events.py                             # sample stream with incidents
python scripts/control_tower_at.py "2026-11-24T23:00:00"      # control tower at any moment
python scripts/replay.py --days 10                            # early-warning evaluation (~5 min)
python scripts/generate_kql.py                                # regenerate KQL after a rules change
pytest tests -v
```

## Deploy

1. **Unity Catalog:** run `sql/00_unity_catalog.sql`. Create secret scope `eventhub` with key `oms-order-events-listen`.
2. **Databricks:** `databricks bundle deploy -t prod` (continuous serverless pipeline).
3. **Fabric:**
   - Create Eventhouse `ControlTower` and run `fabric/eventhouse/01…03` in order.
   - Create the Eventstream (Event Hubs → Eventhouse, consumer group `fabric-rti`) and the Activator rules.
   - Mirror `supplychain.control_tower`, then deploy the semantic model via Git integration.

## Scope and next steps

**Verified locally (CI):** all transformation and risk logic, Structured Streaming deduplication, the replay evaluation, and the consistency between YAML, KQL, the pipeline and the semantic model.

**Requires a workspace:** the Event Hubs connection, KQL execution and the Fabric items.

Next:
- A parity test that runs the KQL risk function and the PySpark version on the same events.
- An ML ETA model to replace the planned stage durations, compared against the rules with the same replay harness.
- Per-carrier transit plans.

> All data is synthetic, generated by `scripts/simulate_events.py`.
