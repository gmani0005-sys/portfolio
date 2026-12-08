# Metadata-Driven Finance Ingestion & FP&A on Azure Data Factory

**Azure Data Factory · Self-hosted IR · ADLS Gen2 · Azure SQL · Key Vault · Managed Identity · T-SQL · CI validation**

An enterprise ingestion framework that moves an on-premises ERP general ledger and the FP&A budget into a finance data warehouse, then produces **budget vs actual variance** and a **full-year outlook** for the CFO's monthly pack.

The pipelines are **metadata-driven**. One generic pipeline loads any table listed in a control table, so onboarding a new source is a SQL `INSERT`, not a new pipeline.

```mermaid
flowchart LR
    ERP[(On-prem ERP<br/>SQL Server)] -->|Self-hosted IR| C1
    FPA[Budget CSV from FP and A] --> ADLSIN[ADLS inbound/budget]
    subgraph ADF [Azure Data Factory]
        M[PL_Master_Finance_Daily] -->|Lookup| CT[(control.ingestion_config)]
        M -->|ForEach x4 parallel| G[PL_Ingest_Table<br/>generic, watermark]
        G --> C1[Copy -> ADLS raw<br/>Parquet, load_date=]
        C1 --> C2[Copy -> DW staging]
        C2 --> WM[usp_update_watermark]
        M --> BUD[PL_Load_Budget_File<br/>GetMetadata · IfCondition]
        M --> SP[usp_load_fpa_model]
    end
    ADLSIN --> BUD
    SP --> DW[(fpa star schema)]
    DW --> V[vw_budget_variance<br/>vw_full_year_outlook]
    V --> PBI[Power BI CFO pack]
    KV[Key Vault] -.secrets.-> ERP
    T((Daily 06:00 IST)) --> M
```

---

## What this project demonstrates

| Capability | Where |
|---|---|
| **Metadata-driven** ingestion: Lookup → ForEach → generic child pipeline | [`PL_Master_Finance_Daily`](adf/pipeline/PL_Master_Finance_Daily.json) · [`PL_Ingest_Table`](adf/pipeline/PL_Ingest_Table.json) |
| **Incremental loads** with a high-watermark that only advances after a successful load | [`usp_update_watermark`](sql/control/01_control_framework.sql) |
| Raw zone in ADLS (Parquet, partitioned by `load_date`) before the warehouse | `Copy source to raw lake` activity |
| **Security:** Key Vault secrets, managed identity, read-only ERP account through a self-hosted IR | [`adf/linkedService/`](adf/linkedService/) |
| **Audit logging** of every run (rows read and copied, failures) plus a single failure path | [`audit.usp_log_pipeline_run`](sql/control/01_control_framework.sql) |
| File-arrival validation for the budget (GetMetadata + IfCondition + Fail) | [`PL_Load_Budget_File`](adf/pipeline/PL_Load_Budget_File.json) |
| Transactional `MERGE` load with **quarantine** for unmapped master data | [`usp_load_fpa_model`](sql/fpa/01_fpa_model.sql) |
| Fiscal-year (April–March) variance with account-aware favourability | [`vw_budget_variance`](sql/fpa/02_variance_views.sql) |
| **CI for ADF:** 19 automated checks on the factory and the SQL | [`tests/`](tests/) |

## How the framework works

1. **`PL_Master_Finance_Daily`** runs at 06:00 IST. It calls `control.usp_get_ingestion_list`, which returns the active tables in load order with their last watermark.
2. **ForEach** (4 in parallel) calls **`PL_Ingest_Table`** once per table with that row's metadata:
   - **Set run stamp:** captures one timestamp, so both copies write and read the same lake file.
   - **Get new watermark:** `MAX(modified_at)` at the source (incremental tables only).
   - **Copy to the raw lake:** `WHERE modified_at > last AND <= new`, written as Parquet to `raw/erp/<table>/load_date=yyyyMMdd/`.
   - **Copy to staging:** truncate, then load.
   - **Advance watermark:** only after the load succeeds, so a failed run simply re-reads the same window next time.
   - **Log success**, or **Log failure** followed by **Fail** (one handler on *Failed or Skipped* catches a failure at any step).
3. **`PL_Load_Budget_File`** checks that Finance has dropped the budget CSV. If the file is missing, the pipeline fails with a clear message instead of silently loading nothing.
4. **`fpa.usp_load_fpa_model`** runs in one transaction. It upserts the dimensions, quarantines GL lines with unknown accounts or cost centres, `MERGE`s the GL facts (newer `modified_at` wins) and replaces the arriving budget version.

**Adding a new ERP table** takes one row in `control.ingestion_config`. No pipeline changes are needed.

## Results on the sample data

From `python scripts/run_local.py` (FY2027, 8 closed months, figures in INR lakh):

| Account group | YTD actual | YTD budget | Variance | FY forecast | FY budget |
|---|---|---|---|---|---|
| Revenue | 3,047.1 | 3,240.0 | **−6.0%** | 4,768.3 | 4,961.3 |
| COGS | 1,393.2 | 1,456.0 | −4.3% | 2,166.7 | 2,229.5 |
| Opex | 2,135.2 | 2,088.0 | **+2.3%** | 3,244.4 | 3,197.3 |

**Largest unfavourable variances (YTD):**
- Product Revenue, Sales North: −₹148.6L (−10.3%)
- Contractors, Engineering: +₹44.1L (+36.8%)
- Contractors, Operations: +₹18.2L (+37.9%)
- Travel, Sales North: +₹12.0L (+25.0%)

5 GL lines with an unmapped cost centre were quarantined, not posted.

Forecast = YTD actuals for the closed months + budget for the remaining months. Favourability flips by account type: revenue above budget is favourable, cost above budget is unfavourable.

## CI checks (`pytest tests -v`)

| Check | Why it matters |
|---|---|
| Every linked service, dataset and pipeline reference resolves | Catches broken references before ADF publish |
| Dataset and child-pipeline parameters passed = parameters declared | The most common runtime failure in parameterised factories |
| Every `pipeline().parameters`, `variables()` and `activity()` used is declared | Typos in expressions only fail at runtime otherwise |
| `dependsOn` stays inside its scope (incl. ForEach / IfCondition) | ADF rejects cross-scope dependencies |
| Stored-procedure parameters match the T-SQL signatures | Keeps the factory and the database in sync |
| ForEach `@item()` fields are columns the control procedure returns | Metadata contract between SQL and ADF |
| No passwords or account keys in the factory; secrets come from Key Vault | Security review |
| Every T-SQL batch passes a syntax parse | Catches syntax errors early |
| Variance and outlook views **executed** in DuckDB (transpiled from T-SQL) against sample data: totals reconcile, fiscal calendar, favourability, forecast formula | Tests the reporting logic itself |

## Repository layout

```
adf/                    ADF Git-integration format (publish from the collaboration branch)
├── linkedService/      Key Vault, ERP (SHIR), ADLS (MI), Finance DW (MI)
├── dataset/            parameterised datasets (one per store/format)
├── pipeline/           master orchestrator, generic ingest, budget file load
└── trigger/            daily schedule, IST
sql/control/            control table, watermark, audit log, procedures, seed config
sql/fpa/                staging, star schema, load procedure, variance views
scripts/                synthetic data, local DuckDB "warehouse", run_local.py
tests/                  ADF definition checks + SQL tests
```

## Deploy

1. Run `sql/control/*.sql` and `sql/fpa/*.sql` against the Azure SQL database. Grant the factory's managed identity `db_datareader`, `db_datawriter` and `EXECUTE`.
2. Connect the factory to this repo (Git integration, root folder `adf/`) and set the Key Vault URL and server names.
3. Register the self-hosted IR `SHIR-OnPrem-Finance` on a server that can reach the ERP.
4. Publish, then start `TR_Daily_0600_IST`.

> All data is synthetic, generated by `scripts/generate_data.py`.
