# Leadership Capacity, Revenue & Pipeline Analytics

**Power BI · DAX · Power Query (M) · Data Modelling · Data Quality**

An executive dashboard for a medical affairs services organisation. It answers four leadership questions from six raw operational extracts (employees, projects, timecards, budget vs actuals, sales opportunities and engagement activities):

1. **Capacity:** which delivery pillars are stretched, and which have spare capacity?
2. **Revenue & pipeline:** are we on forecast, and how healthy is the pipeline?
3. **Strategic alignment:** does delivery effort follow investment priorities?
4. **Data confidence:** how far can leadership trust these numbers, and what should be fixed first?

![Executive Summary](screenshots/01_executive_summary.png)

---

## Key insights

| Area | Finding |
|---|---|
| Capacity | Billable share is **63.1% against a 70% target**. One pillar (EGPH) is at or above target while carrying about **2× the average project load**; two pillars are more than 10 points under target. |
| Revenue | H1 actuals are **2.9% below forecast** ($4.67M vs $4.81M), and the gap widened to **−7.7% in June**. |
| Pipeline | **$5.69M** expected pipeline across 52 open deals; **26% ($1.48M, 14 deals) is past its close date**. |
| Alignment | Effort broadly follows investment (index 0.86–1.31), but only **21% of activity tags match their project**, so the view is directional. |
| Data quality | **86% of time entries are fully reliable.** Fixing the billable flag at source could move utilisation by **~10.6 points**. |

**Recommended actions:** rebalance spare capacity towards the pressured pillar, fix the billable flag at source, and run a monthly data-hygiene check before the forecast call.

---

## What I built

**Power Query (ETL)**
- Cleaned six source tables with parameters and reusable steps
- Flagged defects instead of deleting rows, so every exclusion is auditable: 16 duplicate rows, 6 invalid IDs, 12 missing project codes, 5 invalid hours, 4 invalid engagement projects, 5 missing KOLs
- Recovered missing employee IDs by matching on email
- Standardised the inconsistent billable flag values

**Data model**
- Star schema with **15 relationships**, lookup dimensions and a dedicated **Date table**

**DAX: 78 measures** ([full catalogue](dax/measures.md))
- Capacity: hours-weighted utilisation vs target, projects per head, rule-based capacity signal
- Revenue & pipeline: variance %, stale pipeline, win rate, client concentration
- Alignment: effort-vs-investment index and tag match rate
- Data quality: one measure per defect type, plus an overall confidence %
- **Self-writing headlines** and subtitles that update on refresh, and **status-colour measures** that drive conditional formatting

**Report design**
- 5 pages: Executive Summary, Capacity, Revenue & Pipeline, Strategic Alignment, Data Confidence
- Custom executive theme ([`theme/Executive_Theme.json`](theme/Executive_Theme.json)), synced slicers, drill-through and page navigation
- Each page leads with one plain-English headline and states its limitations openly

---

## Dashboard pages

| Capacity | Revenue & Pipeline |
|---|---|
| ![Capacity](screenshots/02_capacity.png) | ![Revenue & Pipeline](screenshots/03_revenue_pipeline.png) |

| Strategic Alignment | Data Confidence |
|---|---|
| ![Strategic Alignment](screenshots/04_strategic_alignment.png) | ![Data Confidence](screenshots/05_data_confidence.png) |

---

## Repository contents

| Folder | Contents |
|---|---|
| [`report/`](report/) | Power BI report (`.pbix`) |
| [`docs/`](docs/) | PDF export of the dashboard and the walkthrough deck |
| [`dax/`](dax/) | All DAX measures, grouped by purpose |
| [`data/`](data/) | Anonymised source data (synthetic names and `example.com` emails) |
| [`theme/`](theme/) | Power BI theme file |

## How to open

1. Download [`report/Leadership_Capacity_Revenue_Analytics.pbix`](report/) and open it in **Power BI Desktop** (free).
2. To refresh, point the source in **Transform data → Data source settings** at `data/Source_Data_Anonymised.xlsx`.
3. No Power BI Desktop? See the [PDF export](docs/Leadership_Capacity_Revenue_Analytics.pdf).

> The data is anonymised sample data, and the analysis is for portfolio demonstration.
