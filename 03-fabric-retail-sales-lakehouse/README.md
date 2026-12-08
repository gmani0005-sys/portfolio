# Retail Sales Lakehouse on Microsoft Fabric

**Microsoft Fabric · Lakehouse · PySpark · Delta Lake · Data Factory · Direct Lake · TMDL · DAX**

An end-to-end retail analytics platform on Fabric. Daily POS and e-commerce extracts land in OneLake, move through a **bronze → silver → gold medallion architecture**, and are served to Power BI through a **Direct Lake semantic model**, with no import refresh and no data duplication.

```mermaid
flowchart LR
    SRC[(ADLS Gen2<br/>daily CSV extracts)] -->|Copy activity<br/>ForEach entity| LAND[Files/landing]
    subgraph Fabric Workspace
        LAND --> B[01 Bronze ingest<br/>append + lineage]
        B --> S[02 Silver transform<br/>clean · dedupe · MERGE]
        S --> Q[(quarantine<br/>with reason)]
        S --> G[03 Gold star schema<br/>V-Order]
        G --> SM[RetailSales<br/>Direct Lake model]
    end
    SM --> PBI[Power BI reports]
    PL{{pl_retail_daily_load<br/>Data Factory pipeline}} -.orchestrates.-> B & S & G & SM
```

---

## What this project demonstrates

| Capability | Where |
|---|---|
| Medallion lakehouse design on OneLake (Delta) | [`fabric/*.Notebook`](fabric/) |
| Orchestration with retries, parameters and a single failure path | [`pl_retail_daily_load.DataPipeline`](fabric/pl_retail_daily_load.DataPipeline/pipeline-content.json) |
| Incremental upsert of late-arriving changes with Delta `MERGE` | [`02_silver_transform`](fabric/02_silver_transform.Notebook/notebook-content.py) |
| Data quality: quarantine with reasons instead of silent drops | [`transforms.py`](src/retail_lakehouse/transforms.py) |
| Star schema + Direct Lake semantic model in TMDL, 16 DAX measures | [`RetailSales.SemanticModel`](fabric/RetailSales.SemanticModel/definition/) |
| Testable code: notebook logic in a Python package, 15 unit tests in CI | [`src/`](src/) · [`tests/`](tests/) |
| Fabric Git integration layout (items deploy straight into a workspace) | [`fabric/`](fabric/) |

## Pipeline flow

1. **Copy** (ForEach, 5 in parallel): pulls each entity's CSV extract from ADLS Gen2 into a date-partitioned landing folder, `Files/landing/yyyy/MM/dd`.
2. **Bronze ingest:** loads the raw files into append-only Delta tables, unchanged, stamped with `_source`, `_batch_id` and `_ingested_at` for lineage.
3. **Silver transform:**
   - Standardises text and casts types.
   - **Deduplicates order re-sends**: the source re-sends an order when its status changes, and the latest `updated_at` wins.
   - **Upserts** orders into `silver_orders` with Delta `MERGE`, so a late return updates the original order.
   - Validates order lines and sends failures to `silver_order_lines_quarantine` with a `dq_reason`.
4. **Gold star schema:** `dim_date`, `dim_customer`, `dim_product`, `dim_store`, a line-grain `fact_sales` and a pre-aggregated `agg_daily_store_sales`, all written V-Ordered for Direct Lake.
5. **Semantic model refresh:** a transactional reframe of the Direct Lake model.
6. **Failure handling:** each notebook retries once. A single `Fail` activity, depending on the last step with *Failed or Skipped*, catches a failure anywhere upstream and reports the run ID.

## Data quality results (sample run)

From `python scripts/run_local.py` on the included sample data:

| Check | Result |
|---|---|
| Order re-sends removed | 3,091 → **3,000** orders |
| Lines quarantined: missing customer | 51 (0.98%) |
| Lines quarantined: zero/negative quantity | 29 (0.56%) |
| Lines quarantined: unknown product | 15 (0.29%) |
| Valid → fact rows (cancelled orders excluded) | 5,115 → **4,928** |
| Net sales / gross margin / return rate | ₹652.7K / **41.5%** / 9.6% |

Every incoming line is accounted for: valid + quarantined = input. A unit test enforces this.

## Semantic model

Star schema with four single-direction relationships. It uses `discourageImplicitMeasures`, so report authors can only use governed measures, organised in display folders:

| Folder | Measures |
|---|---|
| Sales | Net Sales, Returns Value, Return Rate %, Orders, Units Sold, Average Order Value |
| Profitability | Gross Margin, Gross Margin %, Discount % |
| Time Intelligence | Net Sales PY, Net Sales YoY %, Net Sales YTD, Net Sales Rolling 3M |
| Customers | Active Customers, Repeat Customer % |
| Ranking | Product Sales Rank |

## Repository layout

```
fabric/                              Fabric Git-integration items
├── 01_bronze_ingest.Notebook/
├── 02_silver_transform.Notebook/
├── 03_gold_star_schema.Notebook/
├── pl_retail_daily_load.DataPipeline/
└── RetailSales.SemanticModel/       TMDL: tables, relationships, measures
src/retail_lakehouse/transforms.py   all transformation logic (pure PySpark)
tests/                               unit tests + static checks on the Fabric items
scripts/generate_data.py             synthetic data with realistic defects
scripts/run_local.py                 full medallion run on a laptop
data/sample/                         5 CSV extracts (~5K order lines)
```

## Run it locally

```bash
pip install -r ../requirements-dev.txt     # PySpark 4, pytest
python scripts/run_local.py                # bronze -> gold on the sample data
pytest tests -v                            # 15 tests
```

## Deploy to Fabric

1. Create a workspace with a lakehouse named `lh_retail`. Connect the workspace to this repo's `fabric/` folder with **Git integration**.
2. Build the wheel (`python -m build`) and add it to a Fabric **Environment** attached to the notebooks.
3. Replace the `<…-id>` placeholders in the pipeline with your connection and item IDs. Set the SQL endpoint in `expressions.tmdl`.
4. Run `pl_retail_daily_load`, or schedule it daily.

> All data is synthetic, generated by `scripts/generate_data.py`.
