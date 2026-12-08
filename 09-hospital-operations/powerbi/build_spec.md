# Power BI build spec: Hospital Operations

Recreate the [live dashboard](https://gmani0005-sys.github.io/portfolio/09-hospital-operations/) in Power BI Desktop.

## 1. Load and model
1. Load `data/fact_inpatient_encounter.csv`, `data/fact_ed_visits_hourly.csv`, `data/dim_ward_capacity.csv`.
2. **Power Query: bed census.** Duplicate the encounter query, add `List.Dates([admit_date], [los_days], #duration(1,0,0,0))`, expand it to rows, then group by date, site and specialty with a count → `fact_bed_census[occupied]`.
3. Create `dim_date` (mark as date table), `dim_site`, `dim_specialty`, and `dim_benchmark` (Enter data: specialty, benchmark_los from `scripts/build.py`).
4. **Relationships:**
   - encounter `discharge_date` → `dim_date` (active) and `admit_date` → `dim_date` (inactive, used by `USERELATIONSHIP`)
   - census and ED `date` → `dim_date`
   - site and specialty keys → dims; `dim_benchmark` → `dim_specialty`
5. Paste [`measures.dax`](measures.dax) and apply the [shared theme](../../shared/powerbi/portfolio_theme.json).

## 2. Pages
**Slicers (synced):** Site, Specialty. **Headline card:** `[Headline]`.

### Capacity & Flow
| Visual | Fields | Notes |
|---|---|---|
| 6 cards | Bed Occupancy %, ALOS, Admissions per Day, Discharged Before Noon %, Readmission Rate 30d, ED 4-Hour % | Conditional colour on occupancy via `Bed Occupancy Status` |
| Line | X week, Y Bed Occupancy %, legend site | Constant lines at 85% (dashed) and 92% (shaded band via an error band or area) |
| Matrix heatmap | Rows specialty, columns month, value Bed Occupancy % | Background gradient `#cce3fd` → `#0e3d7e`, min 70%, max 100% |
| Clustered column | X month, Admissions per Day, Discharges per Day | |

### Emergency Department
| Visual | Fields | Notes |
|---|---|---|
| 4 cards | ED Attendances per Day, ED 4-Hour %, LWBS %, Patients Over 4 Hours | |
| Matrix heatmap | Rows weekday, columns arrival_hour, value attendances per day | Use the sequential blue gradient |
| Line | X month, Y ED 4-Hour %, legend site | Constant line at 95% |
| Bar | triage_category × ED 4-Hour % | Sorted by category |
| Line | X month, Y LWBS %, legend site | |

### Length of Stay & Quality
| Visual | Fields | Notes |
|---|---|---|
| Bar (diverging) | specialty × ALOS vs Benchmark (days) | Conditional colour: positive `#ec4647`, negative `#257de0`; tooltip with Excess Bed Days |
| Clustered column | specialty × Readmission Rate 30d, legend site | |
| Table scorecard | site, specialty, occupancy, ALOS, benchmark, readmissions, before noon | Icon sets for status (on track / watch / act) |
