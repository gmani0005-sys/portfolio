# RetailPulse: Batch + Real-Time Retail Analytics on Microsoft Fabric

**Microsoft Fabric · OneLake · Lakehouse · PySpark · Delta · Data Factory · Warehouse (T-SQL) · Eventstream · Eventhouse (KQL) · Activator · Direct Lake · Power BI · Git integration · Deployment pipelines**

RetailPulse is a retail analytics platform that I built and ran end to end in a **live Microsoft Fabric tenant**, not only as code. Store sales arrive as a daily batch, and online orders arrive as a live stream. Both end up in one governed model that a sales leader can trust.

Every item in [`fabric/`](fabric/) is exported by **Fabric Git integration** from the working Dev workspace: 32 items, promoted to a Prod workspace through a **deployment pipeline**.

**[Open the interactive dashboard ▶](https://gmani0005-sys.github.io/portfolio/15-fabric-retailpulse/)** · **[Read the knowledge transfer document](KNOWLEDGE-TRANSFER.md)**: every item, data flow, schedule, operating steps, checks and troubleshooting, written to hand the platform to another engineer.

---

## The business problem

A retailer with stores in five Indian regions and an online channel wants three things:

1. **One trusted daily sales number**, in INR, even though some online orders are paid in USD and the source files are messy.
2. **A live view of online orders**, so the operations team sees payment failures within minutes, not the next morning.
3. **A model that report builders cannot misuse**: governed measures and masked personal data.

The source data has defects that real retail feeds have (generated on purpose by `NB_00_Generate_Source_Data`):

| Defect in the source | How the platform handles it |
|---|---|
| Missing customer id (~1%) | Silver quality rule, row quarantined with a reason |
| Negative quantity (~0.5%) | Silver quality rule, quarantined |
| Impossible timestamp such as `2026-13-45` (~0.5%) | `try_to_timestamp`, quarantined instead of failing the load |
| Exact duplicate orders (2%) | Window-based de-duplication |
| Late rows dated the previous day (50 a day) | Delta `MERGE` on `order_id` |
| New `promo_code` column from 5 Dec | Schema evolution without breaking older days |
| Customers promoted to a higher tier (~100 a day) | Slowly changing dimension Type 2 |

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        GEN[NB_00 source generator<br/>POS CSV per day]
        FX[FX rate REST API]
        SM_SRC[Store master<br/>Dataflow Gen2]
        WEB[Web app orders<br/>NB_90 stream simulator]
    end

    subgraph Batch["Batch path (daily, 6 AM IST)"]
        CTL[(WH ctl schema<br/>ingestion_config · run log)]
        BR[LH_Bronze<br/>raw, append only]
        SV[LH_Curated silver<br/>clean · dedupe · MERGE · SCD2]
        Q[(quarantine<br/>with reason)]
        GD[LH_Curated gold<br/>materialized lake views]
        WH[(WH_RetailPulse dw<br/>star schema)]
    end

    subgraph RealTime["Real-time path"]
        ES[ES_Online_Orders<br/>Eventstream]
        EH[(EH_RetailPulse<br/>OrdersRaw → OrdersEnriched)]
        RTD[RTD_Online_Ops<br/>live dashboard]
        ACT[ACT_Payment_Failures<br/>Activator alert]
    end

    GEN --> BR
    FX --> BR
    CTL -. drives .-> BR
    SM_SRC --> SV
    BR --> SV --> GD
    SV --> Q
    GD --> WH
    WH --> SEM[SM_RetailPulse<br/>Direct Lake model]
    SEM --> RPT[RPT_Sales_Performance<br/>Power BI report]

    WEB --> ES --> EH
    EH --> RTD
    EH --> ACT
    EH -. OneLake availability .-> OL[(OneLake Delta tables)]
```

The batch path is orchestrated by three pipelines:

```mermaid
flowchart LR
    M[PL_Master_Daily<br/>scheduled 06:00 IST] --> P[PL_Process_Day<br/>run_date]
    B[PL_Backfill<br/>start → end date] -->|ForEach day| P
    P --> I[PL_Ingest_Bronze<br/>metadata-driven copy + FX]
    I --> NB[Bronze → Silver reference → Customers SCD2 → Orders]
    NB --> RJ{Rejects above<br/>threshold?}
    NB --> G[Gold MLV refresh]
    G --> S[usp_load_star]
    S --> R{Reconcile<br/>Silver = Warehouse?}
    R -->|no| F[Fail the run]
```

## What each phase builds

| Phase | What I built | Fabric items |
|---|---|---|
| 1 Foundations | Three lakehouses (source, bronze, curated), a warehouse with control tables | `LH_Source`, `LH_Bronze`, `LH_Curated`, `WH_RetailPulse` |
| 2 Ingestion | Metadata-driven Bronze ingestion: one Copy activity in a ForEach, driven by `ctl.ingestion_config`, with an insert-only run log and a watermark view. FX rates from a REST API. Store master through Dataflow Gen2 | `PL_Ingest_Bronze`, `DF_Store_Master`, `NB_00` |
| 3 Silver | Reusable Bronze loader, reference data (SCD1 products, FX), customers as **SCD Type 2**, orders with quality rules, quarantine, de-duplication and `MERGE` for late rows | `NB_01`, `NB_10`, `NB_20`, `NB_21`, `NB_22` |
| 4 Gold | `dim_date` and three **materialized lake views**: daily store sales, sales by customer tier, daily data quality | `NB_30`, `NB_31` |
| 5 Real-time | Eventstream custom endpoint → Eventhouse. KQL update policy types and enriches raw events, a materialized view counts orders per minute, retention is 7 days raw and 90 days enriched. Live dashboard and an Activator rule that emails when payment failures pass 5% | `ES_Online_Orders`, `EH_RetailPulse`, `RTD_Online_Ops`, `ACT_Payment_Failures`, `NB_90` |
| 6 Orchestration | One parameterised daily pipeline, a scheduled master, and a backfill over a date range. Reject-rate check and a reconciliation step that fails the run if Silver and the warehouse disagree | `PL_Process_Day`, `PL_Master_Daily`, `PL_Backfill` |
| 7 Serving | Warehouse star schema loaded by a stored procedure. **Direct Lake** semantic model with 9 governed measures and hidden keys. Three-page report | `usp_load_star`, `SM_RetailPulse`, `RPT_Sales_Performance` |
| 8 Governance | Dynamic data masking on customer names, item descriptions, model endorsed as Promoted | `dim_customer.sql`, `SM_RetailPulse` |
| 9 CI/CD | Git integration for every item, a **variable library** with Dev and Prod values, a Dev → Prod **deployment pipeline** (32 items) | `VL_RetailPulse`, this folder |
| 10 Performance | `OPTIMIZE` with Z-ORDER on `silver.sales_orders` (7 files → 1), V-Order on the Gold tables | `NB_70` |

## Results from the live run

| Check | Result |
|---|---|
| Rows in `dw.fact_sales` after an 8-day backfill | **34,639** |
| Total sales | **₹645,171,569.81** |
| Reconciliation, Silver vs warehouse | **0.00 difference** on every run |
| Re-running a day (5 Dec) | Identical totals before and after: the pipeline is **idempotent** |
| Semantic model vs warehouse, 3 Dec | **₹90,586,483.02** in both (DAX = T-SQL) |
| Stream test, 10 minutes | 1,205 events in `OrdersRaw`, 1,205 in `OrdersEnriched`: the update policy loses nothing |
| `silver.sales_orders` compaction | 7 files, 3.35 MB → 1 file, 3.15 MB |
| Promotion to Prod | 32 items through the deployment pipeline; the reject threshold switches from 5% (Dev) to 2% (Prod) through the variable library |

## Design choices worth a look

- **Quarantine, don't drop.** Every rejected order is kept in `silver.sales_orders_quarantine` with one readable reason, and a Gold view tracks the reject rate per day. The pipeline warns when it passes the threshold in `VL_RetailPulse`.
- **Idempotent by construction.** Each notebook overwrites its own `run_date` slice and late rows are merged on `order_id`, so a rerun or a backfill never double-counts.
- **Reconciliation is part of the pipeline.** `PL_Process_Day` compares Silver with the warehouse after every load and fails the run on any difference, so a wrong number never reaches the report.
- **One measure layer.** The report uses only the model's governed measures (`Sales INR`, `Orders`, `Avg Order Value`, `Sales MTD`, `Sales 7D Avg`, `Online Share %`, `USD Sales Share %`, `Unmatched Customer Sales`), and the model was checked against the warehouse with DAX.
- **Unmatched customers are visible, not hidden.** Sales whose customer is missing go to a `-1` member and get their own measure, so the gap is reported instead of silently lost.
- **Hot and warm paths.** The stream lands in Eventhouse for second-level queries and alerting. OneLake availability exposes the same tables as Delta in OneLake without a second copy.
- **Built for a small capacity.** It ran on an F4 trial, which allows one Spark session at a time, so pipeline notebooks run in sequence with retries.

## Repository layout

```
fabric/                                  Fabric Git-integration export (Dev workspace)
├── LH_Source / LH_Bronze / LH_Curated   lakehouses
├── WH_RetailPulse.Warehouse/            SQL project: ctl + dw schemas, procedures, masking
├── NB_00 … NB_31                        generator, common helpers, Bronze, Silver, Gold
├── NB_70_Create_Semantic_Model          builds the Direct Lake model through the Fabric REST API
├── NB_90_Stream_Simulator               sends online orders to the Eventstream endpoint
├── PL_Ingest_Bronze / PL_Process_Day / PL_Master_Daily / PL_Backfill
├── DF_Store_Master.Dataflow/            Dataflow Gen2 (Power Query M)
├── ES_Online_Orders.Eventstream/        Eventstream topology
├── EH_RetailPulse.Eventhouse/           KQL schema: tables, mapping, update policy, MV, retention
├── RTD_Online_Ops.KQLDashboard/         real-time dashboard
├── ACT_Payment_Failures.Reflex/         Activator rule
├── SM_RetailPulse.SemanticModel/        TMDL: 5 tables, 4 relationships, 9 measures
├── RPT_Sales_Performance.Report/        3 pages, 14 visuals
└── VL_RetailPulse.VariableLibrary/      Dev / Prod values
KNOWLEDGE-TRANSFER.md                    hand-over document: items, data flow, schedules, operations, checks
scripts/build_dashboard_data.py          rebuilds the Pages dashboard data from the seeded generator
tests/                                   static checks on the exported items and the dashboard data
```

## Explore or deploy it

1. Browse [`fabric/`](fabric/): every notebook is plain Python, every pipeline is JSON, and the model is TMDL.
2. To deploy, create a Fabric workspace, connect it to a fork with **Git integration**, and update from Git. Then:
   - store the Eventstream connection string in Azure Key Vault and set `KEY_VAULT_URL` in `NB_90_Stream_Simulator`;
   - set the Activator recipient (shown as `ops-alerts@example.com`);
   - run `NB_00`, then `PL_Backfill` for a date range, and `NB_70` to build the model.
3. Run the checks: `pytest 15-fabric-retailpulse-live-build/tests -v` from the repository root. They check the exported items and that the dashboard data matches the live warehouse.

> The published copy differs from the live workspace in two ways. The Eventstream connection string is read from Key Vault instead of being stored in the notebook, and the semantic model is published without row-level security roles.

> All data is synthetic, generated by `NB_00_Generate_Source_Data`. No client data is used.
