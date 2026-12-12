# Manikandan Gunasekaran: Data & Analytics Portfolio

[![Live gallery](https://img.shields.io/badge/▶_Live_gallery-open-257de0?style=for-the-badge)](https://gmani0005-sys.github.io/portfolio/)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-manikandan--guna-0a66c2?style=for-the-badge)](https://www.linkedin.com/in/manikandan-guna)
[![CI](https://github.com/gmani0005-sys/portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/gmani0005-sys/portfolio/actions/workflows/ci.yml)

**Senior Data Analyst / Analytics Engineer · Chennai · Power BI · DAX · SQL · Python · Microsoft Fabric · Databricks · Azure Data Factory**

I have 10+ years of enterprise BI experience: semantic models, KPI frameworks, data governance and end-to-end pipelines. I currently work as a freelance analytics consultant for a global industrial technology company and lead a team of three analysts. This repository shows both halves of the job: **executive reporting**, and the **data platforms** that feed it, built as code and covered by 172 automated tests.

### Start here (2 minutes)

| | What it shows | Open |
|---|---|---|
| **Real-Time Fulfilment Control Tower** | Streaming on Databricks + Fabric RTI: 98.6% of late deliveries flagged a median 4.9 h before the promise | [Project](07-realtime-fulfilment-control-tower/) |
| **Shift Command app** | An app on a governed semantic model: Fabric Apps (DAX) and Databricks Apps (metric views) from one measure catalogue | [Live app](https://gmani0005-sys.github.io/portfolio/13-shift-command-app/) · [Project](13-shift-command-app/) |
| **Five live executive dashboards** | SaaS, hospital, credit risk, supply chain, marketing: each with a KPI framework and a Power BI kit | [Live gallery](https://gmani0005-sys.github.io/portfolio/) |

[![Shift Command](13-shift-command-app/screenshots/01_shift_1910.png)](https://gmani0005-sys.github.io/portfolio/13-shift-command-app/)

## All projects

| # | Project | Platform | Highlights |
|---|---|---|---|
| 1 | [Leadership Capacity, Revenue & Pipeline Analytics](01-leadership-capacity-revenue-analytics/) | Power BI | 5-page executive dashboard, 78 DAX measures |
| 2 | [Virtual Meeting Engagement Analytics](02-virtual-meeting-engagement-analytics/) | Power BI · Python | Engagement KPIs for ~30K users, classification model |
| 3 | [Retail Sales Lakehouse](03-fabric-retail-sales-lakehouse/) | **Microsoft Fabric** | Medallion lakehouse, Delta MERGE, Direct Lake model (TMDL) |
| 4 | [Manufacturing OEE & Predictive Maintenance](04-databricks-manufacturing-oee/) | **Databricks** | Lakeflow pipeline, Unity Catalog, metric view, Asset Bundle |
| 5 | [Finance Ingestion & FP&A](05-adf-finance-fpa-ingestion/) | **Azure Data Factory** | Metadata-driven ingestion, watermarks, budget vs actual |
| 6 | [Workforce Analytics End-to-End](06-workforce-analytics-end-to-end/) | **ADF → Databricks → Power BI** | SCD Type 2, point-in-time headcount, 12-month attrition |
| 7 ⭐ | [Real-Time Fulfilment Control Tower](07-realtime-fulfilment-control-tower/) | **Databricks + Fabric RTI + Power BI** | Streaming, hot/warm paths, live risk alerts, ADRs, SLOs |
| 8 | [SaaS Revenue & Retention](08-saas-revenue-retention/) | [Live dashboard](https://gmani0005-sys.github.io/portfolio/08-saas-revenue-retention/) · Power BI kit | ARR bridge, NRR/GRR, cohorts, churn-risk ranking |
| 9 | [Hospital Operations](09-hospital-operations/) | [Live dashboard](https://gmani0005-sys.github.io/portfolio/09-hospital-operations/) · Power BI kit | Bed occupancy, ED 4-hour, length of stay, readmissions |
| 10 | [Credit Risk Portfolio](10-banking-credit-risk/) | [Live dashboard](https://gmani0005-sys.github.io/portfolio/10-banking-credit-risk/) · Power BI kit | GNPA, Ind AS 109 stages, roll rates, vintages |
| 11 | [Inventory & Supplier Performance](11-supply-chain-inventory/) | [Live dashboard](https://gmani0005-sys.github.io/portfolio/11-supply-chain-inventory/) · Power BI kit | Fill rate, ABC-XYZ, excess stock, supplier OTIF |
| 12 | [Marketing Performance & Attribution](12-marketing-attribution/) | [Live dashboard](https://gmani0005-sys.github.io/portfolio/12-marketing-attribution/) · Power BI kit | ROAS, funnel, five switchable attribution models |
| 13 | [Shift Command app](13-shift-command-app/) | [Live app](https://gmani0005-sys.github.io/portfolio/13-shift-command-app/) · **Fabric Apps + Databricks Apps** | Operational app on the semantic model, one measure catalogue for DAX and metric views |
| 14 | [Designed Power BI reports, reviewed](14-designed-power-bi-reports/) | [Showcase](https://gmani0005-sys.github.io/portfolio/14-designed-power-bi-reports/) · **Power BI Desktop** | Four sector reports (PBIR/TMDL); DAX review; Plant OEE rebuilt on my own model |
| 15 | [RetailPulse: batch + real-time on Fabric, built live](15-fabric-retailpulse-live-build/) | **Microsoft Fabric** (live tenant) | Medallion + Warehouse + Eventhouse/Activator, Direct Lake, Dev → Prod deployment pipeline, ₹0.00 reconciliation |

---

## ⭐ Flagship: [Real-Time Order Fulfilment Control Tower](07-realtime-fulfilment-control-tower/)

[![Replay results](07-realtime-fulfilment-control-tower/screenshots/replay_results.png)](07-realtime-fulfilment-control-tower/)

**Databricks + Microsoft Fabric Real-Time Intelligence + Power BI Direct Lake**

Order events stream from Event Hubs into a Databricks Lakeflow pipeline (contract enforcement, watermark deduplication, Auto CDC SCD1/SCD2) and into a Fabric Eventhouse, where every open order is scored against its delivery promise **every minute**. Activator routes alerts to operations, dispatch and customer care. Power BI reads Unity Catalog gold tables through a mirrored catalog with Direct Lake, so there is no data copy.

- **98.6%** of late deliveries flagged before the promise is missed, a median **4.9 h ahead** (replay of a 7,000-order stream)
- Rules tuned by replay: precision raised from **41.7% to 58.0%** at the same recall, after tracing false alerts to buffered warehouse scans
- **One YAML file of risk rules** generates the KQL, so the hot path and the warm path cannot drift (enforced in CI)
- 5 architecture decision records, SLOs and an on-call runbook, a data contract, region security in Unity Catalog and Power BI

---

## Apps on the semantic model: [Shift Command ▶](https://gmani0005-sys.github.io/portfolio/13-shift-command-app/)

A screen for the person running a production shift, built as an **app on top of the semantic model** instead of another report. It runs as a **Fabric App** (DAX through the Execute Queries API) or a **Databricks App** (SQL on Unity Catalog metric views). Both are generated from one measure catalogue, so the shift screen and the monthly OEE report cannot disagree. It shows whether the shift is on plan, what the bottleneck is doing, and what moving a changeover would do to end-of-shift output. **39 tests** include a metric-view emulator that runs the Databricks queries in DuckDB and checks them against the reference results.

`Fabric Apps` `Power BI semantic model (TMDL)` `DAX queries` `Databricks Apps` `UC metric views` `What-if` `JavaScript`

---

## Analytics Dashboards: [open the live gallery ▶](https://gmani0005-sys.github.io/portfolio/)

Five interactive executive dashboards that run in the browser, no Power BI licence needed. Each has a KPI framework with stated definitions, a headline that rewrites itself as you filter, a table view behind every chart, and a **Power BI kit** (CSV data, `measures.dax`, a page-by-page build spec and a [shared report theme](shared/powerbi/)). The data comes from Python simulations, and tests check that the numbers reconcile.

| | |
|---|---|
| [![SaaS](08-saas-revenue-retention/screenshots/01_overview.png)](https://gmani0005-sys.github.io/portfolio/08-saas-revenue-retention/) **[SaaS Revenue & Retention](08-saas-revenue-retention/)**: $77.4M ARR, 106% NRR. A price rise lifted SMB churn from 2.2% to 3.4% a month. | [![Hospital](09-hospital-operations/screenshots/01_capacity.png)](https://gmani0005-sys.github.io/portfolio/09-hospital-operations/) **[Hospital Operations](09-hospital-operations/)**: ED 4-hour at 85.7% vs 95%; orthopaedic over-stays use about 17 beds a day. |
| [![Credit risk](10-banking-credit-risk/screenshots/01_portfolio.png)](https://gmani0005-sys.github.io/portfolio/10-banking-credit-risk/) **[Credit Risk Portfolio](10-banking-credit-risk/)**: ₹6,856 Cr book; unsecured GNPA up from 1.99% to 3.00% in six months. | [![Inventory](11-supply-chain-inventory/screenshots/01_health.png)](https://gmani0005-sys.github.io/portfolio/11-supply-chain-inventory/) **[Inventory & Supplier Performance](11-supply-chain-inventory/)**: 97.7% fill rate, ₹90 L of excess stock, one supplier at 43% OTIF. |
| [![Marketing](12-marketing-attribution/screenshots/01_performance.png)](https://gmani0005-sys.github.io/portfolio/12-marketing-attribution/) **[Marketing Performance & Attribution](12-marketing-attribution/)**: ₹23.2 Cr spend at 4.0× ROAS; last click over-credits Paid Search (5.5× vs 3.5×). | |

`KPI frameworks` `DAX measure libraries` `Executive storytelling` `Accessible colour palette` `Synthetic data with tests`

---

## Data Engineering

Every engineering project (3–7) includes synthetic data, a script that runs it end to end on a laptop, and unit tests. Together with the dashboard and app projects (8–13) and RetailPulse (15), **176 tests** run on every push through [GitHub Actions](.github/workflows/ci.yml).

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

### 15. [RetailPulse: Batch + Real-Time Retail Analytics, built in a live Fabric tenant](15-fabric-retailpulse-live-build/)
Built and run end to end in Microsoft Fabric, then exported with Git integration (32 items). Daily store sales go through a **metadata-driven** Bronze → Silver → Gold lakehouse (quarantine with reasons, **SCD Type 2**, `MERGE` for late rows, materialized lake views) into a **Warehouse** star schema. Online orders stream through **Eventstream → Eventhouse** with a KQL update policy, a live dashboard and an **Activator** alert on payment failures. A scheduled pipeline reconciles Silver against the warehouse on every run (**0.00 difference**, idempotent reruns over 34,639 rows), a **Direct Lake** model matches the warehouse to the rupee, and a **deployment pipeline** with a variable library promotes Dev to Prod.

[Interactive dashboard ▶](https://gmani0005-sys.github.io/portfolio/15-fabric-retailpulse/) · [Knowledge transfer document](15-fabric-retailpulse-live-build/KNOWLEDGE-TRANSFER.md)

`Fabric Lakehouse` `Warehouse T-SQL` `Eventstream` `Eventhouse KQL` `Activator` `Data Factory` `Direct Lake` `TMDL` `Git integration` `Deployment pipelines`

---

## Earlier Power BI work

### 1. [Leadership Capacity, Revenue & Pipeline Analytics](01-leadership-capacity-revenue-analytics/)
[![Executive Summary](01-leadership-capacity-revenue-analytics/screenshots/01_executive_summary.png)](01-leadership-capacity-revenue-analytics/)

A five-page executive dashboard built from six raw operational extracts. It shows which teams are stretched, whether revenue is on forecast, how healthy the pipeline is, and how far the data can be trusted.

`Power Query` `Star schema (15 relationships)` `78 DAX measures` `Dynamic headlines` `Data-quality scoring`

### 2. [Virtual Meeting Engagement Analytics](02-virtual-meeting-engagement-analytics/)
[![Engagement Overview](02-virtual-meeting-engagement-analytics/screenshots/01_engagement_overview.png)](02-virtual-meeting-engagement-analytics/)

Meeting-engagement KPIs (camera turn-on rate, engagement ratio, meeting-volume bands) for ~30,000 users, plus a Python model that predicts high-engagement users with 70% accuracy.

`Power BI` `KPI design` `Python` `scikit-learn` `Logistic regression`

---

## Designed Power BI reports, reviewed and rebuilt: [showcase ▶](https://gmani0005-sys.github.io/portfolio/14-designed-power-bi-reports/)

[![Plant OEE rebuilt](14-designed-power-bi-reports/screenshots/plant_oee_rebuilt_1.jpg)](14-designed-power-bi-reports/)

Four generated three-page Power BI reports for manufacturing, finance, healthcare and retail, opened in Power BI Desktop. I reviewed their semantic models, then **rebuilt Plant OEE on my own model**: additive OEE components, a business-owned targets table and a real refresh stamp. On the same data, the generated formula reported 73.9% OEE (on target). Built from components, it is **71.2%, below target**, because the biggest line (Packaging) is also the worst. [The review and the corrected DAX →](14-designed-power-bi-reports/)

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
| Engineering practice | Pure, testable transformation code, 176 tests in CI, infrastructure as code (DABs) |
| Architecture | Hot/warm streaming paths, ADRs, SLOs and runbooks, data contracts, replay-based evaluation |
| Storytelling | One-line headline per page, decisions on the summary page, limitations stated openly |

## Run the tests

```bash
pip install -r requirements-dev.txt    # needs Java 17+ for PySpark
pytest -v
```

## Contact

[LinkedIn](https://www.linkedin.com/in/manikandan-guna) · [Live gallery](https://gmani0005-sys.github.io/portfolio/) · Chennai, India · Open to Senior Data Analyst / Analytics Engineer roles (remote)

> Projects 3–15 use synthetic or sample data generated by scripts or tools in each project. No client data is used.

---

© 2026 Manikandan Gunasekaran. All rights reserved. This portfolio is shared for viewing and evaluation only; copying or presenting any part of it as your own work is not permitted. See [LICENSE](LICENSE).
