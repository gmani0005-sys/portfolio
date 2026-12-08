# Manikandan Gunasekaran: Data & Analytics Portfolio

[![CI](https://github.com/gmani0005-sys/portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/gmani0005-sys/portfolio/actions/workflows/ci.yml)

**Senior Data Analyst / Analytics Engineer | Power BI · DAX · SQL · Python · Microsoft Fabric · Databricks · Azure Data Factory · Real-Time Analytics**

I have 10+ years of enterprise BI experience: semantic modelling, KPI frameworks, data governance and end-to-end pipeline delivery. This repository covers both halves of that work: **executive dashboards**, and the **data platforms** that feed them, built as code with automated tests.

## ⭐ Flagship: [Real-Time Order Fulfilment Control Tower](07-realtime-fulfilment-control-tower/)

**Databricks + Microsoft Fabric Real-Time Intelligence + Power BI Direct Lake**

Order events stream from Event Hubs into a Databricks Lakeflow pipeline (contract enforcement, watermark deduplication, Auto CDC SCD1/SCD2) and into a Fabric Eventhouse, where every open order is scored against its delivery promise **every minute**. Activator routes alerts to operations, dispatch and customer care. Power BI reads Unity Catalog gold tables through a mirrored catalog with Direct Lake, so there is no data copy.

- **98.6%** of late deliveries flagged before the promise is missed, a median **4.9 h ahead** (replay of a 7,000-order stream)
- Rules tuned by replay: precision raised from **41.7% to 58.0%** at the same recall, after tracing false alerts to buffered warehouse scans
- **One YAML file of risk rules** generates the KQL, so the hot path and the warm path cannot drift (enforced in CI)
- 5 architecture decision records, SLOs and an on-call runbook, a data contract, region security in Unity Catalog and Power BI

| # | Project | Platform | Highlights |
|---|---|---|---|
| 1 | [Leadership Capacity, Revenue & Pipeline Analytics](01-leadership-capacity-revenue-analytics/) | Power BI | 5-page executive dashboard, 78 DAX measures |
| 2 | [Virtual Meeting Engagement Analytics](02-virtual-meeting-engagement-analytics/) | Power BI · Python | Engagement KPIs for ~30K users, classification model |
| 3 | [Retail Sales Lakehouse](03-fabric-retail-sales-lakehouse/) | **Microsoft Fabric** | Medallion lakehouse, Delta MERGE, Direct Lake model (TMDL) |
| 4 | [Manufacturing OEE & Predictive Maintenance](04-databricks-manufacturing-oee/) | **Databricks** | Lakeflow pipeline, Unity Catalog, metric view, Asset Bundle |
| 5 | [Finance Ingestion & FP&A](05-adf-finance-fpa-ingestion/) | **Azure Data Factory** | Metadata-driven ingestion, watermarks, budget vs actual |
| 6 | [Workforce Analytics End-to-End](06-workforce-analytics-end-to-end/) | **ADF → Databricks → Power BI** | SCD Type 2, point-in-time headcount, 12-month attrition |
| 7 ⭐ | [Real-Time Fulfilment Control Tower](07-realtime-fulfilment-control-tower/) | **Databricks + Fabric RTI + Power BI** | Streaming, hot/warm paths, live risk alerts, ADRs, SLOs |

---

## Business Intelligence

### 1. [Leadership Capacity, Revenue & Pipeline Analytics](01-leadership-capacity-revenue-analytics/)
[![Executive Summary](01-leadership-capacity-revenue-analytics/screenshots/01_executive_summary.png)](01-leadership-capacity-revenue-analytics/)

A five-page executive dashboard built from six raw operational extracts. It shows which teams are stretched, whether revenue is on forecast, how healthy the pipeline is, and how far the data can be trusted.

`Power Query` `Star schema (15 relationships)` `78 DAX measures` `Dynamic headlines` `Data-quality scoring`

### 2. [Virtual Meeting Engagement Analytics](02-virtual-meeting-engagement-analytics/)
[![Engagement Overview](02-virtual-meeting-engagement-analytics/screenshots/01_engagement_overview.png)](02-virtual-meeting-engagement-analytics/)

Meeting-engagement KPIs (camera turn-on rate, engagement ratio, meeting-volume bands) for ~30,000 users, plus a Python model that predicts high-engagement users with 70% accuracy.

`Power BI` `KPI design` `Python` `scikit-learn` `Logistic regression`

---

## Data Engineering

Every engineering project (3–7) includes synthetic data, a script that runs it end to end on a laptop, and unit tests. **83 tests** run on every push through [GitHub Actions](.github/workflows/ci.yml).

### 3. [Retail Sales Lakehouse on Microsoft Fabric](03-fabric-retail-sales-lakehouse/)
Daily POS extracts move bronze → silver → gold in OneLake and are served through a **Direct Lake** semantic model. Order re-sends are deduplicated and late returns are upserted with **Delta MERGE**. Invalid lines are quarantined with a reason, and every row is accounted for. Items are in Fabric Git-integration format.

`Fabric Lakehouse` `Data Factory pipeline` `PySpark` `Delta Lake` `TMDL` `16 DAX measures` `V-Order`

### 4. [Manufacturing OEE & Predictive Maintenance on Databricks](04-databricks-manufacturing-oee/)
Minute-level IoT telemetry is turned into OEE (Availability × Performance × Quality) through a serverless **Lakeflow Declarative Pipeline** with Auto Loader, expectations and watermark deduplication. OEE is modelled from additive components so it rolls up correctly, and published as a **Unity Catalog metric view**. A robust median/MAD detector catches a machine overheating with no false positives. Deployed with a **Declarative Automation Bundle**.

`Lakeflow` `Auto Loader` `Unity Catalog` `Metric Views` `Row-level security` `DABs`

### 5. [Metadata-Driven Finance Ingestion on Azure Data Factory](05-adf-finance-fpa-ingestion/)
An on-prem ERP GL and the FP&A budget load into an Azure SQL finance DW through **one generic pipeline driven by a control table**. Incremental loads use high-watermarks, credentials come from Key Vault with managed identity, and every run is audit-logged. The output is fiscal-year budget vs actual and a full-year outlook. CI validates every ADF reference and parameter, and **executes the T-SQL views** against sample data.

`ADF` `Self-hosted IR` `Lookup / ForEach / Execute Pipeline` `Watermarks` `Key Vault` `T-SQL MERGE`

### 6. [Workforce Analytics: ADF → Databricks → Power BI](06-workforce-analytics-end-to-end/)
Monthly HRIS snapshots become a **Type 2 employee dimension** through a Delta MERGE, with a unit test proving the incremental load equals a full rebuild. The facts give point-in-time headcount, hires, exits and trailing-12-month attrition, with names masked in Unity Catalog. ADF orchestrates SFTP → Databricks → Power BI refresh.

`SCD Type 2` `Delta MERGE` `Point-in-time` `Semi-additive DAX` `Column masking` `ADF + Databricks`

---

## Skills shown

| Area | Evidence |
|---|---|
| Data modelling | Star schemas, SCD Type 2, semi-additive measures, additive components for ratio KPIs |
| Data engineering | Medallion architecture, incremental loads (MERGE, watermarks, Auto Loader), streaming dedup |
| Orchestration | Fabric Data Factory, ADF metadata-driven pipelines, Databricks jobs, failure handling |
| Governance & security | Unity Catalog grants, row filters, column masks, Key Vault, managed identity |
| Data quality | Quarantine with reasons, expectations, reconciliation checks built into pipelines |
| DAX & Power BI | Time intelligence, rolling windows, dynamic headlines, Direct Lake, TMDL |
| Engineering practice | Pure, testable transformation code, 83 tests in CI, infrastructure as code (DABs) |
| Architecture | Hot/warm streaming paths, ADRs, SLOs and runbooks, data contracts, replay-based evaluation |
| Storytelling | One-line headline per page, decisions on the summary page, limitations stated openly |

## Run the tests

```bash
pip install -r requirements-dev.txt    # needs Java 17+ for PySpark
pytest -v
```

## Contact

[LinkedIn](https://www.linkedin.com/in/) · Chennai, India · Open to Senior Data Analyst / Analytics Engineer roles (remote)

> Projects 3–7 use synthetic data generated by the scripts in each project. No client data is used.
