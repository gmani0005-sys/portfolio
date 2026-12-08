# Shift Command: an operational app on a governed semantic model

**[▶ Open the live app](https://gmani0005-sys.github.io/portfolio/13-shift-command-app/)** · Fabric Apps · Power BI semantic model (TMDL, DAX) · Databricks Apps · Unity Catalog metric views · JavaScript · Python

People on the shop floor rarely open a Power BI report. A shift lead needs a screen that answers three questions in the moment: *Are we on plan? What is holding the line back right now? What happens if I change the plan?* This project builds that screen as an **app on top of the semantic model**, so it uses exactly the same measures as the monthly OEE report. It runs on two platforms:

- **Microsoft Fabric App**: DAX queries against a Power BI semantic model through the Execute Queries API
- **Databricks App**: SQL against Unity Catalog metric views

Both platforms are generated from **one measure catalogue**, and tests prove they return the same numbers.

![Shift Command at 19:10](screenshots/01_shift_1910.png)

## What the screen tells the shift lead at 19:10

| On screen | What it means |
|---|---|
| **238 good units vs 248 planned by now**, the lowest of the last 8 late shifts at this time | A 35-minute Weld breakdown at 16:40 (tool wear), then a wire-feed fault, cost output that cannot be recovered |
| **Projected 325 against a plan of 360** | The projection uses the bottleneck's pace over the last hour, after rework (46 good units an hour) |
| **Weld is the bottleneck**: the buffer before it is full (40/40), and only 5 minutes of work wait after it | Pushing Cut harder won't help; every minute Weld stops is lost output |
| **Test first-pass yield fell to 89% in the last hour** (target 95%) | A rule turns this into an action: check the test bench calibration |
| **What-if:** moving the 25-minute weld tip change from 19:30 into the 20:00 meal break | Projected output rises to **344 (+19 units)**, because Weld is stopped during the break anyway |

You can replay the shift from 14:30 to 22:00. The projection made at 19:10 (325) came within about 2% of the actual end of the shift (332).

| Decision panel | Queries behind each card | End of shift |
|---|---|---|
| ![](screenshots/03_decision_break.png) | ![](screenshots/02_queries.png) | ![](screenshots/04_end_of_shift.png) |

## Architecture

```mermaid
flowchart LR
    CAT[[semantic_model/measures.yaml<br/>one measure catalogue]] -->|generate_models.py| TMDL[Power BI semantic model<br/>TMDL · Direct Lake]
    CAT -->|generate_models.py| MV[Unity Catalog metric views<br/>line_metrics · plan_metrics]
    TMDL --> RPT[Power BI report<br/>monthly OEE review]
    TMDL -->|Execute Queries API · DAX| FA[Fabric App]
    MV -->|SQL warehouse · on behalf of user| DA[Databricks App]
    FA & DA --> UI[Shift Command screen<br/>app/ · same code]
    SNAP[(snapshot.json<br/>reference query results)] -.->|public demo| UI
```

The screen calls `source.query(name, params)` for **seven named queries** and never sees the platform. Each query exists twice, with identical output columns: [`app/queries/dax/`](app/queries/dax/) and [`app/queries/databricks/`](app/queries/databricks/). The **{ } query** button on each card shows both versions.

| Source | How the app reaches it | Use |
|---|---|---|
| `?source=fabric&workspace=…&dataset=…` | `POST /v1.0/myorg/groups/{ws}/datasets/{id}/executeQueries` with the signed-in user's token | Fabric App |
| `?source=databricks` | `GET /api/query/{name}`: [`databricks/app/app.py`](databricks/app/app.py) runs the named SQL file with bound parameters as the user | Databricks App |
| default | [`app/snapshot.json`](app/snapshot.json): reference results of the same queries at 10-minute replay points | GitHub Pages demo |

## Design decisions

- **The semantic model stays the source of truth.** The app defines no metrics of its own. It defines a projection and alert rules on top of model measures, and those are kept in [`projection.js`](app/projection.js), separate from the measures.
- **One catalogue, two platforms.** [`measures.yaml`](semantic_model/measures.yaml) holds each measure's DAX and SQL. CI fails if the generated TMDL or metric-view SQL is stale, or if a DAX query references a measure or column that doesn't exist.
- **OEE built from additive parts.** Line OEE = bottleneck availability × bottleneck performance × first-pass yield. Each part is a ratio of sums, so it rolls up correctly at any grain.
- **Starved and blocked minutes count as available time.** Cut and Pack show low *performance* because Weld paces them. That's a flow problem, not a machine problem, and the screen makes it visible.
- **Live queries run as the user.** The Fabric App needs the same Build and Read permission as the report. The Databricks App uses on-behalf-of-user authorisation, so Unity Catalog grants apply. Only the seven named queries can run, with bound parameters.
- **The projection is honest about its assumptions.** It assumes the last hour's bottleneck pace holds and no new breakdowns occur. The screen says this next to the number.

## Tests (39, in CI)

| Check | How |
|---|---|
| Databricks queries return the reference numbers | [`metric_view_emulator.py`](tests/metric_view_emulator.py) expands `MEASURE()` and the metric-view source, transpiles Databricks SQL to DuckDB with sqlglot, and runs every query at 4 replay points |
| DAX queries are valid against the model | Every `table[column]` and `[Measure]` in the DAX files exists in the TMDL |
| Generated models are current | Regenerate in a temp folder and compare with the committed files |
| Simulation conserves units | Each buffer's closing level = opening + inflow − outflow, within capacity |
| App logic = reference logic | Runs `projection.js` in Node and compares with the Python projection for 12 scenarios |
| The story holds | Behind plan, test yield alert fires, moving the changeover gains more than 15 units, projection within 5% of actual |

## Deploy

**Fabric App (Power BI semantic model)**
1. Load `data/*.csv` into a Fabric Lakehouse as Delta tables with the same names.
2. Deploy [`ShiftCommand.SemanticModel`](semantic_model/ShiftCommand.SemanticModel/) through Fabric Git integration or Tabular Editor. Point `DatabaseQuery` at the lakehouse SQL endpoint.
3. Ask an admin to enable *Semantic Model Execute Queries REST API* in tenant settings. Users need Build and Read permission on the model.
4. Create a Fabric App (Power BI Desktop for Apps or the data-app template) and add the `app/` files. The template generates a React app. This app keeps the same contract in plain JavaScript: point its token function at `window.fabricGetToken` and open it with `?source=fabric&workspace=<id>&dataset=<id>`.

**Databricks App (Unity Catalog metric views)**
```bash
python scripts/package_databricks_app.py            # copies app/ into databricks/app/static
cd databricks
databricks bundle deploy -t dev --var warehouse_id=<id>
databricks bundle run shift_command_setup -t dev    # tables + metric views
databricks bundle run shift_command -t dev          # start the app
```

## Rebuild locally
```bash
python scripts/generate_models.py    # measures.yaml -> TMDL + metric views
python scripts/simulate.py           # simulate the line -> data/, snapshot.json, docs/ demo
python scripts/screenshot_app.py     # headless screenshots
pytest tests -v
cd app && npm install && npm start   # run the app at http://localhost:5173
```

## Folder map
```
semantic_model/measures.yaml               one measure catalogue (DAX + SQL)
semantic_model/ShiftCommand.SemanticModel  Power BI semantic model, TMDL (generated)
databricks/sql/20_metric_views.sql         Unity Catalog metric views (generated)
databricks/app/                            Databricks App backend (FastAPI)
databricks/databricks.yml                  Declarative Automation Bundle
app/                                       the screen: HTML, CSS, JS, queries, snapshot
scripts/simulate.py                        minute-level line simulation + reference query results
tests/                                     39 tests, including the metric-view emulator
```

> Fictional plant and data, generated by `scripts/simulate.py`. Fabric Apps is in preview: this project follows the documented pattern (a web app querying a semantic model with DAX through the Execute Queries API). It has not been deployed to a Fabric tenant.
