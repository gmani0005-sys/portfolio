# RetailPulse study guide: Microsoft Fabric from zero, one small step at a time

This guide explains every step of the RetailPulse build in plain words: what was done, why, what it looks like in a real company, and what result proved it worked. It is written for someone who knows Power BI and is new to Fabric, so Fabric ideas are compared with Power BI ideas wherever that helps.

[← Back to the project README](../README.md) · [See the dashboard](https://gmani0005-sys.github.io/portfolio/15-fabric-retailpulse/)

## How to use it

| Part | Covers | Reading time |
| --- | --- | --- |
| [Part 1: Phases 0 to 4](01-phases-0-to-4.md) | Setup, lakehouses, the data generator, the ingestion pipeline, PySpark cleaning (Bronze to Silver), SCD Type 2, Gold views, the Warehouse star schema and reconciliation | About 2 hours |
| [Part 2: Phases 5 to 10](02-phases-5-to-10.md) | Real-time streaming with Eventstream, Eventhouse and Activator; orchestration; the Direct Lake model and report; governance; CI/CD; performance | About 2 hours |

Read one phase at a time. After each phase, close the page and explain it out loud in two minutes. If you can, you understand it. Part 1 ends with a 15-question self-test; Part 2 is followed by the [self-test below](#test-yourself-on-phases-5-to-10).

## The project in one minute

Pulse Mart is a made-up Indian retailer: 40 shops in five regions (North, South, East, West, Central), one online shop, 200 products in five categories and 3,000 loyalty customers. A notebook invents a week of messy daily files on purpose (duplicates, late rows, bad timestamps, missing customers, US-dollar orders, a new column mid-week), and the platform has to turn them into numbers finance can trust.

```mermaid
flowchart LR
    subgraph Cold["Batch path (daily, reconciled)"]
        A["Daily files + FX API"] --> B["Bronze<br/>exact copy"] --> C["Silver<br/>clean + quarantine"] --> D["Gold views"]
        C --> E["Warehouse star schema"]
    end
    subgraph Hot["Live path (seconds old)"]
        F["Online orders"] --> G["Eventstream"] --> H["Eventhouse (KQL)"] --> I["Real-Time Dashboard<br/>+ Activator alert"]
    end
    E --> J["Direct Lake model<br/>+ Power BI report"]
```

## Learning path, in baby steps

Each line is one idea. Tick it when you can explain it without notes.

1. **Capacity and workspaces.** Fabric needs capacity (compute you pay for, here a free F4 trial). Items live in workspaces; Dev is for building, Prod only receives tested work. (Part 1, Phase 0)
2. **Git from day one.** The Dev workspace syncs to GitHub, so every change has history and can be rolled back. (Phase 0)
3. **OneLake and lakehouses.** All data sits in one storage area as Delta tables. A lakehouse holds files and tables; three of them split raw, staged and curated data. (Phase 1)
4. **Make the data, and make it messy.** A seeded generator creates the same week of data every time, with planted problems to fix later. (Phase 1)
5. **Bronze is a safety net.** A metadata-driven pipeline copies each source as is, reading what to load from a control table and logging every run. (Phase 2)
6. **Clean in Silver.** PySpark types the columns with `try_` functions, removes exact duplicates, sends bad rows to a quarantine table with a reason, and converts USD to INR with the rate valid on the order date. (Phase 3)
7. **Keep history (SCD Type 2).** When a customer's loyalty tier changes, the old row is closed and a new row opens, so sales can be shown under the tier the customer had on the day. (Phase 3)
8. **Late data goes to the right day.** Orders are keyed by `order_id` and merged, so a late row lands on its real order date and a rerun never doubles anything. (Phase 3)
9. **Gold answers questions.** Materialized lake views keep daily store sales, sales by tier and data-quality summaries up to date. (Phase 4)
10. **The Warehouse is the official version.** A T-SQL procedure loads a star schema, and a reconciliation query proves the Warehouse matches Silver to the paisa. (Phase 4)
11. **Hot path and cold path.** Streaming answers "what is happening now"; the batch path answers "what exactly happened". Most companies run both. (Part 2, Phase 5)
12. **Eventstream, Eventhouse, KQL.** Events flow in through a custom endpoint, land in a KQL table, are enriched on arrival by an update policy and counted per minute by a materialized view. (Phase 5)
13. **Act on data.** A Real-Time Dashboard refreshes every 30 seconds and an Activator rule emails when payment failures pass 5%. (Phase 5)
14. **One pipeline runs the day.** A child pipeline processes one date and fails loudly if reconciliation differs; a master pipeline runs it every morning at 6:00 India time; a backfill pipeline loops over a date range. (Phase 6)
15. **Rerun safety, proven.** Rerunning 5 Dec left the Warehouse unchanged: same 34,639 rows and the same ₹645,171,569.81. (Phase 6)
16. **Direct Lake.** The semantic model reads Delta files straight from OneLake, about as fast as Import with no import refresh. (Phase 7)
17. **Least privilege and masking.** Customers' names are masked in the Warehouse, items have descriptions, and the model is endorsed so others can find it. (Phase 8)
18. **Promote with a pipeline.** Git commits, a variable library for settings that differ between Dev and Prod, and a deployment pipeline that copied 32 items to Prod. (Phase 9)
19. **Keep Delta tables fast.** `OPTIMIZE` with Z-order compacted the orders table from 7 files to 1; V-Order speeds up reads by Power BI. (Phase 10)

## What was built, and what was left out

Everything below ran in a real Fabric tenant on a 60-day F4 trial. A few steps in the guide could not be done on the trial or were left out of this public copy, and they are marked here so the guide and the repository agree.

| Phase | Built | Different from the guide, or not done |
| --- | --- | --- |
| 0 Setup | Dev and Prod workspaces, Git integration | `ENV_RetailPulse` never got its library (the trial could not download packages), so notebooks use the workspace's default Spark and the environment was not deployed to Prod |
| 1 to 4 Batch | Generator, `PL_Ingest_Bronze`, Silver notebooks, SCD Type 2, Gold views, Warehouse star, reconciliation | None |
| 5 Real time | `ES_Online_Orders`, `EH_RetailPulse` with update policy, materialized view and retention, `RTD_Online_Ops` dashboard, `ACT_Payment_Failures` alert | The producer sends events over the Event Hubs REST API instead of the SDK. The stream reaches OneLake through the Eventhouse's OneLake availability, not a separate Lakehouse destination |
| 6 Orchestration | `PL_Process_Day`, `PL_Master_Daily` (daily 6:00 AM India time), `PL_Backfill`, reject-rate check, proven rerun | Email activities need a personal sign-in and were not added |
| 7 Power BI | `SM_RetailPulse` (Direct Lake, 9 measures), `RPT_Sales_Performance` (3 pages, 14 visuals) | Row-level security roles are removed from this public copy. The report was created through the Fabric REST API because Power BI Desktop was not available |
| 8 Governance | Dynamic data masking, descriptions, Promoted endorsement | Test users, groups, grants and OneLake roles need extra directory users and were not created |
| 9 CI/CD | Git commits, `VL_RetailPulse` variable library, deployment pipeline Dev → Prod (32 items) | The feature-branch and pull-request exercise was not run |
| 10 Performance | `OPTIMIZE ZORDER`, V-Order on Gold tables | `VACUUM` not run; workspace monitoring cannot be created on the trial |

The live numbers behind the [dashboard](https://gmani0005-sys.github.io/portfolio/15-fabric-retailpulse/): 34,639 order lines in the Warehouse, ₹645,171,569.81 net sales for the week, and a 0.00 difference between Silver and the Warehouse.

## Test yourself on Phases 5 to 10

Answer out loud before you open each answer.

<details><summary>1. What is the difference between the hot path and the cold path, and why keep both?</summary>

The hot path (Eventstream and Eventhouse) shows what is happening in seconds, good enough for operations. The cold path (Bronze, Silver, Gold, Warehouse) is complete and reconciled but a day late. Operations need speed; finance needs exact numbers. Each path does one job well.

</details>

<details><summary>2. What does an update policy do in an Eventhouse?</summary>

It runs a KQL function on every batch of rows that lands in a source table and writes the result to another table, like a trigger. Here, `EnrichOrders()` turns `OrdersRaw` into `OrdersEnriched` as rows arrive.

</details>

<details><summary>3. Why does the producer use a SAS token, and why does it stop before one hour?</summary>

The custom endpoint speaks the Event Hubs protocol, which also accepts HTTPS with a SAS token signed from the endpoint's key. That avoids installing a library. The token is created once and is valid for one hour, so a longer run would start failing with 401.

</details>

<details><summary>4. Why does `PL_Process_Day` end with a reconciliation and a Fail activity?</summary>

A pipeline that finishes green with wrong numbers is worse than one that fails. The reconciliation compares Silver with the Warehouse for the run date; if they differ, the Fail activity turns the run red so someone looks before the report is trusted.

</details>

<details><summary>5. How did you prove the daily pipeline is safe to rerun?</summary>

Recorded the Warehouse row count and totals, reran 5 Dec end to end, and compared: 34,639 rows and ₹645,171,569.81 before and after, with a reconciliation difference of 0.00. MERGE by `order_id` and `replaceWhere` by date make a second run replace, not add.

</details>

<details><summary>6. Direct Lake, Import or DirectQuery: which did you use and why?</summary>

Direct Lake. It reads Delta files in OneLake into the Power BI engine on demand, so it is close to Import speed without copying data in a scheduled refresh. It falls back to DirectQuery in some cases, for example when the model uses views or when security is defined in the SQL layer.

</details>

<details><summary>7. What is a variable library for?</summary>

Settings that must differ between environments, such as the reject-rate threshold (5% in Dev, 2% in Prod). Pipelines read the value at run time, so the same item can be deployed to Prod without editing it.

</details>

<details><summary>8. What does `OPTIMIZE ... ZORDER BY (order_date, store_id)` do?</summary>

It rewrites many small Parquet files into fewer large ones and sorts rows so that a filter on date or store can skip whole files. In this build the orders table went from 7 files to 1.

</details>

<details><summary>9. Why was `VACUUM` not run?</summary>

`VACUUM` permanently deletes old file versions, which also removes the ability to time-travel back to them. On a learning build it is safer to leave history in place unless storage cost matters.

</details>

<details><summary>10. On an F4 trial, why do notebooks fail with HTTP 430?</summary>

F4 is small and fits about one Spark session at a time. A second session, or an old one still shutting down, hits the capacity limit. Run one notebook at a time and stop sessions when done.

</details>
