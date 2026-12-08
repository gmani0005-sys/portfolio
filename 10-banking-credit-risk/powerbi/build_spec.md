# Power BI build spec: Credit Risk Portfolio

Recreate the [live dashboard](https://gmani0005-sys.github.io/portfolio/10-banking-credit-risk/) in Power BI Desktop.

## 1. Load and model
1. Load `data/fact_portfolio_monthly.csv`, `data/fact_bucket_transitions.csv`, `data/fact_vintage.csv`. `data/dim_loan.csv` is the loan-level origination file, optional for drill-through.
2. Add `month_start = Date.FromText([month] & "-01")` to each fact. Create `dim_month` (date table).
3. **Enter data** `dim_bucket`: Current (1, Stage 1), 1-30 (2, Stage 1), 31-60 (3, Stage 2), 61-90 (4, Stage 2), 90+ (5, Stage 3). Sort `bucket` by `bucket_order`.
4. **Relationships:**
   - portfolio `bucket` → `dim_bucket`
   - all facts `month_start` → `dim_month`
   - product and region → dims
   - transitions: `from_bucket` → `dim_bucket` (active) and `to_bucket` → a second copy, `dim_bucket_to`
5. Paste [`measures.dax`](measures.dax) and apply the [shared theme](../../shared/powerbi/portfolio_theme.json).

## 2. Pages
**Slicers:** Product, Region. **Headline card:** `[Headline]`.

### Portfolio Quality
| Visual | Fields | Notes |
|---|---|---|
| 6 cards | Gross Loan Book, Gross NPA %, Net NPA %, Provision Coverage %, Stage 2 Share %, ECL Provisions | Reference labels vs 6/12 months ago |
| Stacked column | X month, Y Gross Loan Book, legend product | Product colours in theme order |
| Line | X month, Y Gross NPA %, legend product | X-axis constant line at Apr 2026 ("Unsecured stress") |
| 100% stacked bar | Y product, X exposure, legend stage | Ordinal blues `#84b9f3` / `#2370cd` / `#0e3d7e` |

### Delinquency Migration
| Visual | Fields | Notes |
|---|---|---|
| Matrix heatmap | Rows from_bucket, columns to_bucket, value Roll Rate % | Latest month filter; sequential gradient 0–100% |
| Line ×2 | Roll Rate Current to 30 (3M); Roll Rate 61-90 to NPA (3M), legend product | |
| Table | product, region, exposure, DPD 30+ %, 6M ago, change | Top 10 by DPD 30+ Change; icons from Watchlist Status |

### Vintages & Concentration
| Visual | Fields | Notes |
|---|---|---|
| Line | X mob_quarter_end, Y Cumulative 90+ %, legend vintage | Sequential blue per vintage, older = lighter |
| Bar | sector × Gross Loan Book (product = SME Loan) | Conditional colour red when Gross NPA % > 3% |
| Clustered column | region × DPD 30+ %, Gross NPA % | |
