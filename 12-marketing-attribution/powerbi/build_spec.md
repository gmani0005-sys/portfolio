# Power BI build spec: Marketing Performance & Attribution

Recreate the [live dashboard](https://gmani0005-sys.github.io/portfolio/12-marketing-attribution/) in Power BI Desktop.

## 1. Load and model
1. Load `data/fact_marketing_weekly.csv` and `data/fact_attribution_monthly.csv`.
2. Create `dim_date` (weekly, with a `month` column in `yyyy-MM` format; mark as date table), `dim_market`, `dim_channel` (with a sort order: Paid Search, Paid Social, Display, Affiliate, Email, Organic Search) and `dim_model` (the five model names).
3. **Relationships:** `fact_marketing_weekly[week]` → `dim_date[week]`; `fact_attribution_monthly[month]` → `dim_date[month]` (many-to-many, single direction from dim_date); both facts `market` → `dim_market`, `channel` → `dim_channel`.
4. Leave `dim_model` **disconnected**. The measures read it with `SELECTEDVALUE`, so the model slicer changes credit without filtering the spend fact.
5. Paste [`measures.dax`](measures.dax) and apply the [shared theme](../../shared/powerbi/portfolio_theme.json). Give each channel a fixed colour in the theme so colour follows the channel on every page.

## 2. Pages
**Slicers:** Market, Campaign type (applies to the spend fact only: attribution has no campaign grain), Attribution model (single select, default Position-based). **Headline card:** `[Headline]`.

### Performance
| Visual | Fields | Notes |
|---|---|---|
| 6 cards | Spend L13W, Revenue L13W, ROAS L13W, CAC, Orders, Session Conversion % | Subtitle: change vs prior 13 weeks; CAC is lower-is-better |
| Stacked column | week × Spend, legend channel | Exclude Organic Search (no spend) |
| Line | week × ROAS | Separate visual: never a second axis on the spend chart |
| Column | channel × Attributed ROAS | Sort descending; data labels on; filter Spend > 0 |

### Funnel & Efficiency
| Visual | Fields | Notes |
|---|---|---|
| Funnel | Impressions, Clicks, Sessions, Add To Cart, Orders | Paid channels only (Impressions > 0) |
| Matrix | rows channel; values CTR %, Click To Session %, Session To Cart %, Cart To Order % | Background colour scale per column (sequential blue) |
| Scatter | Paid Search: x Spend, y Revenue, details week, legend "Before/After budget change" (calculated column on week ≥ 2026-06-01) | Shows diminishing returns |

### Attribution & Budget
| Visual | Fields | Notes |
|---|---|---|
| Clustered column | channel × revenue share for Last click, the selected model, First click | Use a field parameter or three measures |
| Clustered bar | channel × Last Click ROAS, Attributed ROAS | |
| Table | channel, Spend, spend share, Last Click Revenue Share, Attributed Revenue Share, Last Click ROAS, Attributed ROAS, Budget Signal | Sort by Credit Shift pts descending. Add the caveat: signals are hypotheses for incrementality tests |
