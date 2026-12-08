# Workforce Analytics: ADF → Databricks → Power BI

**Azure Data Factory · Azure Databricks · Delta Lake · Unity Catalog · PySpark · SCD Type 2 · Power BI / DAX**

An end-to-end people-analytics platform. Each month the HRIS vendor publishes a snapshot of every employee. ADF collects it, Databricks rebuilds the employee history as a **Type 2 slowly changing dimension** and builds headcount, hiring and attrition facts, and ADF then refreshes the Power BI model that HR leadership uses.

```mermaid
flowchart LR
    HRIS[(HRIS vendor<br/>SFTP monthly export)] -->|Copy · Key Vault creds| L[ADLS / UC Volume<br/>hr.raw.landing]
    subgraph ADF [ADF · PL_HR_Monthly · day 2, 07:00 IST]
        L --> N1[Databricks notebook 01<br/>SCD2 MERGE]
        N1 --> N2[Databricks notebook 02<br/>facts + attrition]
        N2 --> R[Web activity<br/>Power BI refresh · MSI]
    end
    N1 --> D[(hr.gold.dim_employee<br/>SCD2 · name masked)]
    N2 --> F[(hr.gold.fact_workforce_monthly)]
    N2 --> A[(hr.gold.agg_attrition_12m)]
    D & F --> PBI[Power BI<br/>Workforce model · 16 measures]
```

---

## What this project demonstrates

| Capability | Where |
|---|---|
| **SCD Type 2** from periodic full snapshots: hash-based change detection, Delta `MERGE` | [`transforms.py`](src/workforce/transforms.py) · [notebook 01](databricks/notebooks/01_employee_scd2.py) |
| **Incremental load = full rebuild**, proven by a unit test over 8 monthly loads | [`test_incremental_equals_full_rebuild`](tests/test_workforce_transforms.py) |
| **Point-in-time** headcount: the version valid at each month-end | [`workforce_monthly`](src/workforce/transforms.py) |
| Standard HR **trailing-12-month attrition**, blank until a full window exists | Python and [DAX](powerbi/measures.dax) |
| Data-quality fixes: duplicate exports removed, blank department carried forward (no spurious versions) | [`clean_snapshots`](src/workforce/transforms.py) |
| Built-in **reconciliation**: headcount(m) = headcount(m−1) + hires − exits | [notebook 02](databricks/notebooks/02_workforce_facts.py) + test |
| ADF orchestration across services: SFTP → Databricks job cluster (policy, MSI) → Power BI REST refresh | [`adf/`](adf/) |
| **Sensitive-data governance:** Unity Catalog column mask on names, aggregate-only access for analysts | [`unity_catalog_setup.sql`](databricks/unity_catalog_setup.sql) |
| Semi-additive DAX (headcount takes the last month, it isn't summed over time) | [`measures.dax`](powerbi/measures.dax) |

## How the SCD2 works

Tracked (Type 2) attributes are **department, job level, location and employment status**. Name and termination details are Type 1 and always show the latest value.

1. Each snapshot row is hashed over the tracked attributes.
2. **Changed** employees: the open version is closed (`valid_to` = day before the snapshot) and a new version opens.
3. **New** joiners: the first version starts on their **hire date**, not the snapshot date.
4. Notebook 01 computes the changes with the tested function, then applies only the changed rows through a Delta `MERGE` on `employee_version_key`.
5. A post-load check fails the ADF activity if any employee has more than one open version.

A blank department in one month's export would normally open a fake "transfer" version and close it again the following month. The cleaning step carries the last known department forward instead, and a unit test covers this case.

## Results on the sample data

From `python scripts/run_local.py`, which applies 23 monthly snapshots (Jan 2025 – Nov 2026) one at a time, like the production job:

| Metric | Value |
|---|---|
| Export rows → cleaned | 14,341 → 14,327 (14 duplicates removed, 30 blank departments filled) |
| Employees / SCD2 versions | 824 / 1,281 (**457** promotions, transfers and exits tracked) |
| Headcount | 602 (Jan 2025) → 605 (Nov 2026) |
| **Trailing-12M attrition** | **16.9%** (voluntary 15.4%): 104 exits ÷ 615 average headcount |

| Department | Attrition 12M | Voluntary | Avg headcount |
|---|---|---|---|
| Sales | **27.5%** | 24.2% | 91 |
| Customer Success | 23.5% | 23.5% | 77 |
| Operations | 22.8% | 21.1% | 114 |
| Finance | 11.3% | 11.3% | 53 |
| Engineering | 11.2% | 9.5% | 233 |
| HR | 6.3% | 6.3% | 48 |

## Power BI model

`fact_workforce_monthly` (month × department × location × level) with a month-grain date table, plus `dim_employee` for tenure and composition.

| Group | Measures |
|---|---|
| Core | Headcount *(semi-additive, last month)*, Hires, Exits, Voluntary Exits, Net Headcount Change |
| Attrition | Exits 12M, Avg Headcount 12M, Attrition Rate 12M, Voluntary Attrition Rate 12M, Voluntary Share of Exits |
| Growth | Headcount PY, Headcount YoY %, Hire to Exit Ratio |
| Composition | Avg Tenure (Years), Female Representation % *(point-in-time from SCD2)* |
| Storytelling | Attrition Headline *(self-writing summary sentence)* |

## Engineering note

The local run applies 23 months in a loop. Checkpointing alone wasn't enough: Spark carried the previous plan's size estimates into each checkpoint, and they compounded until the planner ran out of memory around month 11. Persisting the dimension after each month, which is what the production notebook does with Delta, resets them. The test suite uses the same pattern.

## Repository layout

```
adf/                         SFTP + ADLS + Databricks (MSI) linked services, pipeline, monthly trigger
databricks/notebooks/        01 SCD2 MERGE · 02 facts and attrition (Databricks source format)
databricks/unity_catalog_setup.sql   catalog, schemas, column mask, grants
src/workforce/transforms.py  all logic, imported by the notebooks from the Git folder
powerbi/measures.dax         DAX measures
scripts/                     synthetic HRIS snapshots, local end-to-end run
tests/                       13 tests: SCD2 behaviour, incremental = full, reconciliation, ADF/notebook/DAX checks
```

## Run it locally

```bash
pip install -r ../requirements-dev.txt
python scripts/run_local.py      # 23 monthly loads -> attrition by department
pytest tests -v
```

> All data is synthetic, generated by `scripts/generate_data.py`.
