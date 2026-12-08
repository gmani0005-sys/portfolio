# Manufacturing OEE & Predictive Maintenance on Databricks

**Databricks · Lakeflow Declarative Pipelines · Auto Loader · Unity Catalog · Metric Views · Asset Bundles · PySpark**

A streaming lakehouse that turns minute-level machine telemetry from two plants into **Overall Equipment Effectiveness (OEE)** and an **early overheating warning**. Everything is deployed as code with a Declarative Automation Bundle (DAB) and governed in Unity Catalog.

```mermaid
flowchart LR
    GW[IoT gateway<br/>JSON every minute] --> VOL[(UC Volume<br/>raw.landing)]
    MES[MES export<br/>machines.csv] --> VOL
    subgraph Lakeflow Declarative Pipeline · serverless
        VOL -->|Auto Loader| B[bronze_telemetry<br/>streaming table]
        B --> S[silver_telemetry<br/>expectations · watermark dedup]
        B --> Q[silver_telemetry_quarantine<br/>failed rule names]
        VOL --> D[dim_machine]
        S & D --> G1[gold_oee_hourly]
        S --> G2[gold_temperature_anomalies]
    end
    G1 --> MV[[oee_metrics<br/>UC metric view]]
    G1 --> SEC[v_oee_hourly_secured<br/>plant-level security]
    MV --> BI[Dashboards · Genie · SQL]
    G2 --> ALERT[Maintenance alert]
```

---

## What this project demonstrates

| Capability | Where |
|---|---|
| Incremental ingestion with **Auto Loader** (schema enforced, `_rescued_data`, file lineage) | [`bronze_telemetry.py`](src/transformations/bronze_telemetry.py) |
| **Expectations** that drop, warn or fail, defined once and reused in tests | [`silver_telemetry.py`](src/transformations/silver_telemetry.py) · [`transforms.py`](src/manufacturing_oee/transforms.py) |
| Streaming **deduplication within a watermark** (bounded state for out-of-order IoT data) | [`deduplicate_events`](src/manufacturing_oee/transforms.py) |
| Quarantine table recording *which* rules each rejected event broke | [`silver_telemetry_quarantine.py`](src/transformations/silver_telemetry_quarantine.py) |
| OEE modelled with **additive components**, so it rolls up correctly | [`oee_hourly`](src/manufacturing_oee/transforms.py) |
| **Robust anomaly detection** (median/MAD z-score per machine) | [`temperature_anomalies`](src/manufacturing_oee/transforms.py) |
| **Unity Catalog** governance: least-privilege grants, plant-level row security | [`sql/00_…`](sql/00_unity_catalog_setup.sql) · [`sql/10_…`](sql/10_plant_security.sql) |
| Governed KPIs as a **UC Metric View** for dashboards and Genie | [`sql/20_metric_view_oee.sql`](sql/20_metric_view_oee.sql) |
| **Asset Bundle** with dev/prod targets, a serverless pipeline and a scheduled job | [`databricks.yml`](databricks.yml) · [`resources/`](resources/) |
| 12 tests in CI, including a real Structured Streaming run | [`tests/`](tests/) |

## OEE, and why it's modelled this way

> **OEE = Availability × Performance × Quality**
> Availability = run time ÷ planned time · Performance = actual units ÷ (ideal rate × run time) · Quality = good units ÷ total units

Averaging percentages is the most common OEE reporting mistake. A 30-minute changeover hour would count the same as a full production hour. So `gold_oee_hourly` stores the **additive building blocks** (planned and run minutes, good, total and ideal units) next to the ratios. The metric view rebuilds each ratio from sums with `MEASURE()`, so OEE is correct at any grain: machine, line, plant, shift, week. Planned stops (shift changeovers) are excluded from availability, and the night shift (22:00–06:00) is assigned to the production date it started on.

## Results on the sample data

From `python scripts/run_local.py` (2 days, 9 machines, 26,002 events):

| Stage | Result |
|---|---|
| Sensor glitches dropped (temperature 999 °C) | 22 |
| Untagged events dropped (no `machine_id`) | 13 |
| Gateway retries removed | 81 |
| Silver events | **25,886** |

| Plant | Availability | Performance | Quality | **OEE** |
|---|---|---|---|---|
| Chennai | 87.7% | 85.1% | 98.0% | **73.1%** |
| Pune | 89.1% | 85.1% | 98.0% | **74.3%** |
| **Overall** | 88.1% | 85.1% | 98.0% | **73.5%** |

**Anomaly detection:** machine **M005** starts overheating in the last 20% of the period. Its readings are flagged as CRITICAL (426 readings), with **no false positives** on the other 8 machines. A plain mean/stddev baseline missed this drift entirely, because the overheating inflated the machine's own stddev. Switching to a median/MAD baseline fixed it, and a unit test now guards against a regression.

## Pipeline datasets

| Dataset | Type | Purpose |
|---|---|---|
| `bronze_telemetry` | Streaming table | Raw JSON via Auto Loader, schema enforced, `_source_file`, `_ingested_at` |
| `silver_telemetry` | Streaming table | Typed, deduplicated within a 15-minute watermark. Drop rules: machine present, valid time, known state, temperature in sensor range. Warn rules: non-negative counts, no output when stopped. |
| `silver_telemetry_quarantine` | Materialized view | Rejected events plus `failed_rules` array |
| `dim_machine` | Materialized view | MES master. Fails the update if an ideal rate is ≤ 0. |
| `gold_oee_hourly` | Materialized view | Machine × hour OEE with additive components, liquid-clustered by date and plant |
| `gold_temperature_anomalies` | Materialized view | Robust z ≥ 3 vs the machine's own median, with severity |

## Deploy

```bash
databricks bundle validate --strict -t dev --var warehouse_id=<id>
databricks bundle deploy -t dev --var warehouse_id=<id>
databricks bundle run oee_daily -t dev       # pipeline refresh -> metric view
```

Run `sql/00_unity_catalog_setup.sql` once beforehand. Then upload `data/sample/telemetry/*.json` to `/Volumes/manufacturing/raw/landing/telemetry/` and `machines.csv` to `.../landing/master/`.

## Run it locally

```bash
pip install -r ../requirements-dev.txt
python scripts/generate_data.py --days 2     # regenerate sample data
python scripts/run_local.py                  # DQ counts, OEE roll-ups, anomalies
pytest tests -v                              # 12 tests
```

> All data is synthetic, generated by `scripts/generate_data.py`.
