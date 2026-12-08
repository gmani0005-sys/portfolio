# Designed Power BI Reports: four sectors, reviewed before use

**Power BI Desktop · PBIR · TMDL · DAX review · Model rebuild · ChartCraft Forge**

Four three-page Power BI reports generated with [ChartCraft](https://chartcraft.io) Forge, one per sector, each with a different layout and palette. I opened every report in Power BI Desktop, then **reviewed the generated semantic models the way I would before putting a report in front of a business**. The screenshots below are from Power BI Desktop, not from a mock-up.

The design is generated. The review and the fixes are mine, and they are the part that matters: every model had measures that would mislead once bound to real data.

| Sector | Report | Template · palette | Pages |
|---|---|---|---|
| Manufacturing | Plant OEE | Dial · Ivory Gold | Overview · Line Comparison · Line Detail |
| Finance | Revenue & Cash | Curve · Sapphire Copper (dark) | Overview · Business Unit Comparison · Business Unit Detail |
| Healthcare | Patient Flow | Glass · Teal Coral | Overview · Department Comparison · Department Detail |
| Retail | Store Sales | Ranking · Indigo Amber (dark) | Overview · Store Format Comparison · Store Format Detail |

## Manufacturing: Plant OEE
![Plant OEE overview](screenshots/plant_oee_1.jpg)

| Line comparison | Line detail |
|---|---|
| ![](screenshots/plant_oee_2.jpg) | ![](screenshots/plant_oee_3.jpg) |

## Finance: Revenue & Cash
![Revenue and Cash overview](screenshots/revenue_cash_1.jpg)

| Business unit comparison | Business unit detail |
|---|---|
| ![](screenshots/revenue_cash_2.jpg) | ![](screenshots/revenue_cash_3.jpg) |

## Healthcare: Patient Flow
![Patient Flow overview](screenshots/patient_flow_1.jpg)

| Department comparison | Department detail |
|---|---|
| ![](screenshots/patient_flow_2.jpg) | ![](screenshots/patient_flow_3.jpg) |

## Retail: Store Sales
![Store Sales overview](screenshots/store_sales_1.jpg)

| Store format comparison | Store format detail |
|---|---|
| ![](screenshots/store_sales_2.jpg) | ![](screenshots/store_sales_3.jpg) |

## Rebuilt: Plant OEE on my own model

I kept the generated design and replaced everything underneath it with [`rebuild/build_plant_oee_model.py`](rebuild/build_plant_oee_model.py):

- **My own data, 12 months × 4 lines.** Each line-month stores additive OEE components: planned minutes, run minutes, ideal rate, total units and good units. There are no pre-computed rates.
- **OEE built from those components:** good units ÷ (ideal rate × planned time) = Availability × Performance × Quality. It rolls up correctly by line, month or quarter.
- **Targets from a `Targets` table**, not the actual × 1.08. Count KPIs (downtime, stock alerts, overdue maintenance) scale with the number of line-months in view.
- **Real refresh stamp:** a `RefreshLog` table records the time of each refresh, replacing `NOW()`.
- **Other rates rebuilt from their parts:** schedule attainment, maintenance compliance, stock health and cycle time are now ratios of sums.

![Plant OEE rebuilt on my model](screenshots/plant_oee_rebuilt_1.jpg)

| Line comparison (rebuilt) | Line detail: Packaging (rebuilt) |
|---|---|
| ![](screenshots/plant_oee_rebuilt_2.jpg) | ![](screenshots/plant_oee_rebuilt_3.jpg) |

**Why it matters, on the same data:**

| | Generated formula: `AVERAGE(OeeRate)` | Rebuilt: from components |
|---|---|---|
| Plant OEE, full year | 73.9% | **71.2%** |
| Plant OEE, December | 73.6% | **69.9%** |

Packaging makes the most units (41% of output) and has the lowest OEE (65.0%, worse in Q4 as SKU changeovers rise). A simple average gives it the same weight as Finishing, the smallest line, so the plant looks 2.7 to 3.7 points better than it is. Against a 72% target, the generated formula says the plant is on target. The rebuilt model says it is below target.

The rebuilt `.pbip` stays on my machine for the same licence reason as the originals. The script, the data ([`rebuild/data/`](rebuild/data/)) and the measure definitions are committed. Run it against a copy of the generated project:

```bash
python rebuild/build_plant_oee_model.py "<copy>/Plant_OEE.SemanticModel/definition"
```

## Model review: what I would fix before binding real data

Each project ships with one flat `Data` table (sample data inside a `DATATABLE`) and about 95 measures. The layouts are strong. Several measures are not safe. Fixes are in [`dax/review_fixes.dax`](dax/review_fixes.dax).

| # | Finding | Where | Impact on the sample data | Fix |
|---|---|---|---|---|
| 1 | **OEE is an average of percentages** | Plant OEE | Headline shows **74.3%**; weighted by output it is **72.7%**. Packaging makes 5× the units of Finishing and has the lowest OEE, so the plant looks better than it is | Weight by units now; rebuild from additive parts (good units, ideal cycle time, planned minutes) with real data |
| 2 | **Targets are derived from the actual** (`[KPI] * 1.08`) | All four | A target that moves with the actual can never be missed; every "vs target" signal is noise | A `Targets` table owned by the business, one row per KPI, period and unit |
| 3 | **"Last refresh" is `NOW()`** | All four | The header always shows today, so a failed refresh goes unnoticed | Stamp the refresh time in Power Query and show it |
| 4 | **Averages of averages** for wait time and satisfaction | Patient Flow | Average wait **20.9 min** shown vs **19.0 min** weighted by patients | Weight by patients |
| 5 | **Bed occupancy averaged across rows** | Patient Flow | Can't be measured: the sample has no bed capacity | Occupied ÷ available bed-days, two new columns |
| 6 | **DSO = average of collection days** | Revenue & Cash | 47.8 days shown; DSO is a balance-to-flow ratio, not an average | Closing receivables ÷ credit sales × days in period |
| 7 | **Return rate and gross margin averaged as shares** | Store Sales | Small bias here, large when store sizes differ | Divide summed amounts (conversion rate and basket already do this correctly) |

## To use one of these on a real model
1. Replace the `Data` table with your fact table, or follow ChartCraft's binding step on its Pro plan.
2. Apply the fixes above, then add a date table and relationships. The generated model is a single flat table.
3. Check every card against a hand-calculated number before publishing. Rule of thumb: any `AVERAGE()` over a rate column is a bug until proven otherwise.

## What's in this folder
- `screenshots/`: all 12 pages, captured from Power BI Desktop
- `dax/review_fixes.dax`: the corrected measures, with the generated version and the reason for each change
- `rebuild/`: the script that rebuilds Plant OEE on my own data and measures, plus that data
- `screenshots/plant_oee_rebuilt_*`: the rebuilt report in Power BI Desktop
- The `.pbip` projects themselves are **not committed**. ChartCraft's terms license them for personal and client use, but not for redistribution as a template, theme or asset pack, so they stay on my machine.

> Generated with ChartCraft Forge (free plan) on its embedded sample data. Background images come from ChartCraft's Materials library (AI-generated). Icons: Tabler Icons, MIT licence.
