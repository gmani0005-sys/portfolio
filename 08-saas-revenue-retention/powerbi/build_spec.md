# Power BI build spec: SaaS Revenue & Retention

Recreate the [live dashboard](https://gmani0005-sys.github.io/portfolio/08-saas-revenue-retention/) in Power BI Desktop in about an hour.

## 1. Load and model
1. **Get data → Text/CSV:** `data/dim_customer.csv`, `data/fact_mrr_monthly.csv`.
2. **Power Query, fact:** add `month_start = Date.FromText([month] & "-01")` and change the type to Date.
3. **Power Query, dim:** change `start_month` to Date the same way.
4. **New table** `dim_month = CALENDAR(DATE(2024,12,1), DATE(2026,11,1))`, then filter it to `DAY([Date]) = 1`, rename the column to `month_start` and **mark it as the date table**.
5. **Calculated column on fact:** `months_since_start = DATEDIFF(RELATED(dim_customer[start_month]), fact_mrr_monthly[month_start], MONTH)`.
6. **Relationships (single direction):** `fact_mrr_monthly[customer_id] → dim_customer[customer_id]` and `fact_mrr_monthly[month_start] → dim_month[month_start]`.
7. Paste [`measures.dax`](measures.dax) into a `_Measures` table. Apply the [shared theme](../../shared/powerbi/portfolio_theme.json).

## 2. Pages

**Slicers on every page (synced):** `dim_customer[segment]` and `dim_customer[region]` as dropdowns, top-left. The headline card uses `[Headline]`.

### Page 1: Revenue Overview
| Visual | Fields | Notes |
|---|---|---|
| 6 × Card (new card visual) | ARR, Net New ARR, NRR TTM, GRR TTM, Logo Churn Rate 3M, Paying Customers | Reference label: the same measure with `DATEADD -12 MONTH`; sparkline on `dim_month[month_start]` |
| Stacked area | X `month_start`, Y `[MRR]*12`, legend `segment` | Legend order SMB, Mid-Market, Enterprise |
| Waterfall | Category: a disconnected table `Bridge Step` (New, Expansion, Contraction, Churn) + measure `SWITCH` | Show start and end totals; increase = blue, decrease = red |
| Stacked column | X `month_start`, values New MRR, Expansion MRR, −Contraction MRR, −Churned MRR | Negative series below the axis |

### Page 2: Retention & Churn
| Visual | Fields | Notes |
|---|---|---|
| Matrix heatmap | Rows `start_month`, columns `months_since_start` (0–12), value `Cohort Net Retention %` | Conditional formatting background: gradient `#cce3fd` → `#0e3d7e`, min 85%, max 120% |
| Clustered column | Axis `segment`, values NRR TTM, GRR TTM | Constant line at 100% (analytics pane) |
| Line | X `month_start`, Y `Logo Churn Rate 3M`, legend `segment` | Add an annotation at Jul 2026: "SMB price +12%" |
| Bar | Axis `churn_reason`, value churned ARR (last 6 months, relative date filter) | Sort descending |

### Page 3: Accounts & Mix
| Visual | Fields | Notes |
|---|---|---|
| Table | customer_name, segment, region, ARR, health_score, active_users_pct, open_tickets, expected loss = ARR × risk | Top N = 15 by expected loss; conditional icons for risk (High / Elevated / Watch) |
| Bar | Axis `plan`, value ARR | Tooltip page with ARR YoY % |
| Column ×2 | ARR by region · ARR YoY % by region | Two visuals, never a dual axis |

## 3. Polish checklist
- [ ] Number formats: `$#,0.0,,M` for ARR, `0.0%` for rates
- [ ] Every visual has a title that states the insight, not just the metric
- [ ] Tooltips show the formatted value; "Show as table" enabled for accessibility
- [ ] Mobile layout for page 1 (KPIs + ARR trend)
