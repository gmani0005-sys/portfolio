# Part 1: Phases 0 to 4, explained step by step

[← Study guide home](README.md) · [Part 2: Phases 5 to 10 →](02-phases-5-to-10.md)

## Start here: the big picture

### How to use this lesson

This lesson walks through everything you built from Phase 0 to Phase 4, in the same order and with the same step numbers as the build log. For every step it answers four questions: what did I do, why did I do it, what does this look like in a real company, and what result proved it worked.

You already know Power BI well. So wherever it helps, the lesson compares a Fabric idea to something you use in Power BI every day. Read one phase at a time. At the end of each phase, close the doc and try to explain the phase out loud in two minutes. If you can, you understand it.

### The business problem

Pulse Mart is a pretend retail company. It has 40 shops (8 in each of North, South, East, West and Central India) and one online shop called `ONLINE`. It sells 200 products in 5 categories to 3,000 customers. Every customer sits in a loyalty tier: Bronze, Silver, Gold or Platinum.

Leadership asked for five things:

| # | What leadership asked for | What the data team needs to build | When |
| --- | --- | --- | --- |
| 1 | Daily sales by store, region and category, in rupees | Clean orders, store and product lists, currency conversion | Phases 2 to 4 (done) |
| 2 | Sales by the loyalty tier the customer had on the day they bought | Customer history (SCD Type 2) and a point-in-time join | Phases 3 and 4 (done) |
| 3 | Online orders paid in US dollars converted with that day's rate | A daily exchange rate, with weekends handled | Phases 2 and 3 (done) |
| 4 | Live order monitoring with an alert when payments fail | Streaming data | Phase 5 (next) |
| 5 | One Power BI model where each region manager sees only their region | A semantic model with row-level security | Phase 7 |

In a real company, this table is the first thing you write. Every item you build later should trace back to one of these asks. If it doesn't, ask why you are building it.

### The data and its planted problems

There is no real company, so you built a notebook that invents the data every day. On purpose, the data is messy, because real data is messy. Here are the problems you planted, and where the project fixes each one:

| Problem | How much | Why it happens in real life | Where you fixed it |
| --- | --- | --- | --- |
| Missing customer id | About 1% | Guest checkouts, broken systems | Silver orders: quarantined |
| Negative quantity | About 0.5% | Returns typed wrongly | Silver orders: quarantined |
| Impossible time like `2026-13-45 99:99:99` | About 0.5% | Bad clocks, manual entry | Silver orders: quarantined |
| Exact duplicate rows | 100 a day | A system sends the same message twice | Silver orders: removed |
| Late rows | 50 a day | A shop uploads yesterday's sales today | Silver orders: MERGE puts them on the right day |
| New column `promo_code` | From 5 Dec | The source system gets upgraded | Bronze and Silver accept it |
| Customers change tier | 80 to 90 a day | Normal business | Silver customers: SCD Type 2 |
| 30% of online orders in USD | Every day | Overseas buyers | Silver orders: FX conversion |
| No exchange rate on weekends | 5 and 6 Dec | Markets are closed | Silver FX: Friday's rate is used |

### The architecture, in one sentence per layer
- **Sources** are the files a shop system drops every day (stores, products, customers, orders) plus an exchange-rate website. They live in `LH_Source`.
- **Bronze** (`LH_Bronze`) is an exact copy of what arrived. Nothing is fixed here, so you can always start again.
- **Silver** (`LH_Curated`, schema `silver`) is cleaned, typed and checked. Bad rows are kept aside with a reason.
- **Gold** (`LH_Curated`, schema `gold`) is shaped to answer business questions.
- **Warehouse** (`WH_RetailPulse`, schema `dw`) holds the official star schema that finance trusts, plus the control tables (schema `ctl`) that record every run.

The drawing below shows how data moves from left to right, and which tool moves it at each step.

```mermaid
flowchart TB
    SRC["LH_Source<br/>daily CSV and JSON files<br/>+ exchange-rate REST API"] -->|"PL_Ingest_Bronze<br/>(Copy, driven by ctl.ingestion_config)"| BRZ["LH_Bronze<br/>exact copy, strings only"]
    BRZ -->|"NB_10 to NB_22<br/>(PySpark notebooks)"| SLV["LH_Curated · silver<br/>clean, typed, deduplicated<br/>+ quarantine table"]
    SLV -->|"materialized lake views"| GLD["LH_Curated · gold<br/>daily store sales, sales by tier, data quality"]
    SLV -->|"dw.usp_load_star<br/>(T-SQL procedure)"| WH["WH_RetailPulse · dw<br/>star schema finance trusts"]
    WH -.-> PBI["Power BI (Phase 7)<br/>Direct Lake semantic model + report"]
    style WH fill:#dbeafe,stroke:#257de0
    style PBI stroke-dasharray: 5 5
```

Read it from top to bottom. The pipeline copies raw files into Bronze, notebooks clean them into Silver, and Silver feeds both the Gold views and the Warehouse star. The dashed box at the bottom is where your Power BI skills take over in Phase 7. The Warehouse box is highlighted because it is the layer finance signs off on.

## Words you need first

Read this once now, then come back to it whenever a word in a later phase feels unclear. The right column links each idea to something you already know from Power BI.

| Word | What it means in plain words | The Power BI idea closest to it |
| --- | --- | --- |
| **Tenant** | Your organisation's whole Microsoft account space. Admin settings live here. | The Power BI admin portal and its tenant settings |
| **Capacity** | The computer power you pay for (or get on trial). Every workspace must sit on one. Yours is a trial F4, which is small. | Premium or PPU capacity that a workspace is assigned to |
| **Workspace** | A folder of items with its own permissions. You have `RetailPulse-Dev` and `RetailPulse-Prod`. | A Power BI workspace, exactly the same idea |
| **OneLake** | One big storage area for the whole tenant. Every lakehouse and warehouse saves its data there. | No direct match. Think of it as one shared drive under every dataset |
| **Lakehouse** | Storage with two parts: **Files** for raw files of any type, and **Tables** for clean Delta tables. | A dataflow's storage plus a folder of CSVs, in one place |
| **SQL analytics endpoint** | A read-only SQL view of a lakehouse's tables, made for you automatically. It can lag a few seconds behind. | Connecting to a SQL source in Import or DirectQuery |
| **Warehouse** | A SQL database inside Fabric. You can write to it with T-SQL: insert, update, stored procedures. | Azure SQL or SQL Server that your reports connect to |
| **Delta** | The file format of every table. Parquet files plus a log, which gives you transactions, history and MERGE. | No match. It is what makes the tables safe to update |
| **Shortcut** | A link to data that lives somewhere else. No copy is made. | A linked or DirectQuery table instead of an imported one |
| **Data pipeline** | A drag-and-drop flow of activities that moves data and runs steps in order. | A scheduled refresh, but with many steps and logic |
| **Dataflow Gen2** | Power Query in Fabric. The same editor you know, but it saves the result into a lakehouse or warehouse. | Power Query in Power BI Desktop |
| **Notebook** | A page of code cells (Python or SQL) that runs on Spark. Good for big or complex data. | No match. It is where the heavy cleaning happens |
| **Spark session** | The running engine behind a notebook. On an F4 only one can run at a time. | No match |
| **Medallion** | Three layers: **Bronze** (raw copy), **Silver** (clean), **Gold** (ready for business questions). | Staging queries, cleaned queries, then the final model |
| **Idempotent** | Running the same job twice gives the same result, with no duplicates. | A full refresh: you never get double rows |
| **SCD Type 1** | When a value changes, overwrite it. No history kept. | A normal refresh of a dimension |
| **SCD Type 2** | When a value changes, close the old row and add a new one with dates. History is kept. | Keeping a dated history table so old sales stay with the old tier |
| **Materialized lake view (MLV)** | A saved SQL query whose result Fabric stores as a table and refreshes in the right order. | A calculated table, but stored and refreshed by Fabric |
| **Star schema** | One fact table of events (each order line) with dimension tables around it (store, product, customer, date). | The model view you build in every good Power BI report |
| **Git integration** | Each Fabric item is saved as files in GitHub, so you have history and can undo changes. | Saving a .pbip project in Git |
| **Watermark** | A note of how far each source has loaded, for example "orders loaded up to 7 Dec". | Incremental refresh's RangeStart and RangeEnd |

## Phase 0: Set up a place to work

**Goal of this phase:** get an account, computer power, separate Dev and Prod areas, version control, and one fixed set of libraries.

**Why it comes first:** nothing in Fabric runs without capacity, and every item you create later lives in a workspace. Setting up Git now means every later step is saved and can be undone. A builder sets up the site before laying bricks.

### Step 0.1: Get an account and a trial capacity

**What you did:** you started the free 60-day Fabric trial. Fabric refused a personal email address, so you created an Azure account and then made a work-style user inside its own tenant (an `@<yourtenant>.onmicrosoft.com` address). You signed in through the Azure portal first, set up MFA, and gave this user the **Fabric Administrator** role.

**Why:** Fabric only accepts work or school accounts. The admin role was needed later to switch on a tenant setting for GitHub.

**In a real company:** you never create your own tenant. IT gives you a work account, and a Fabric admin controls tenant settings. You would raise a ticket to get a setting changed.

**Result:** your trial came out as **FTL4**, which is an F4 capacity in Central India. It cannot be resized. This small size caused the HTTP 430 errors in Phase 3.

| Account | Use it for |
| --- | --- |
| Personal email address | Azure portal only: creating users and giving roles |
| Work-style user `admin@<yourtenant>.onmicrosoft.com` | Fabric: everything in the project |

### Step 0.2: Create the Dev and Prod workspaces

**What you did:** you created `RetailPulse-Dev` and `RetailPulse-Prod`, both on the trial capacity. The diamond icon next to the name shows a workspace is on a capacity.

**Why:** a workspace is the unit of security and deployment. You build and break things in Dev. Prod only receives tested work. The naming pattern `<project>-<stage>` makes this clear to everyone.

**In a real company:** there are often three workspaces (Dev, Test, Prod). Developers can edit Dev, and only a release process writes to Prod. It is the same as having a Power BI dev workspace and a published app for users.

### Step 0.3: Connect Dev to GitHub

**What you did:**
- Created the repo `fabric-retailpulse` on GitHub and added a README.
- Created a fine-grained token: this one repo only, Contents read and write, 90 days.
- In `RetailPulse-Dev` → Workspace settings → Git integration, connected to branch `main`, folder `fabric`. Prod is not connected.

**Why:** Git gives you history (what changed and when), the ability to roll back, and code review. Prod is left out on purpose because it will only get changes through a deployment pipeline in Phase 9.

**Why each token choice:** one repo, one permission, 90 days is called **least privilege**. If the token leaks, the damage is small and it expires.

**In a real company:** most teams use Azure DevOps or GitHub. Every change goes through a pull request that someone else reviews.

#### The tenant problem you hit along the way (lettered steps A to E)

The GitHub tile was greyed out. Here is what happened, in order:
- **A.** The tile was grey because the tenant setting for GitHub sync was off.
- **B.** You looked for Tenant settings and could not find them. Your first trial was inside another organisation's tenant. You were only a capacity admin there, and that tenant's mailbox no longer existed.
- **C.** You moved to your own tenant, created the work-style user, made it Fabric Administrator, and turned on **Users can sync workspace items with GitHub repositories**.
- **D.** You recreated both workspaces in the new tenant.
- **E.** The branch list was empty because the repo had no commits yet. Adding a README fixed it.

**Lesson:** always check which tenant you are in before you build anything. Tenant features are controlled centrally.

### Step 0.4: Create the Environment `ENV_RetailPulse`

**What you did:** created an Environment item with runtime 2.0 (Spark 4.1, Delta 4.2), added the library `azure-eventhub` from PyPI, published it, and set it as the workspace default. Then you made your first commit.

**Why:** an Environment is one place for libraries and Spark settings. Every notebook uses the same versions, so code that works today still works tomorrow. `azure-eventhub` is needed for streaming in Phase 5.

**In a real company:** a platform team owns the approved environment. Developers don't install libraries notebook by notebook, because that leads to "it works on my machine" problems.

**One thing to remember from this choice:** Spark 4 has **ANSI mode** on. A normal `cast` of a bad value (like the text `abc` into a number) fails the whole job. `try_cast` returns null instead. That is why every Silver notebook uses `try_` functions.

### Phase 0 in two sentences

You have your own tenant, a small trial capacity, Dev and Prod workspaces, Dev connected to GitHub, and one shared environment. Everything you build from now on is saved in Git and runs with the same libraries.

## Phase 1: Storage layers and the source data

**Goal of this phase:** create the lakehouses that hold each layer, and build a fake source system that drops realistic, messy files every day.

**Why it comes now:** every later phase reads from or writes to these lakehouses. And you can't test a pipeline without data. Because you control the source, you can replay any day and check the pipeline gives the same answer.

### Step 1.1: Create three lakehouses

**What you did:** created `LH_Source`, `LH_Bronze` and `LH_Curated`, with **schemas turned on**. Each lakehouse also made its own SQL analytics endpoint, so 6 items appeared. Then you committed the environment and the lakehouses together.

| Lakehouse | Schemas | Its job |
| --- | --- | --- |
| `LH_Source` | none needed | Pretends to be the company's ERP export area. Never changed by the pipeline |
| `LH_Bronze` | `dbo`, `bronze` | Raw copied files (Files) and raw tables (Tables) |
| `LH_Curated` | `dbo`, `silver`, `gold` | Clean and business-ready tables |

**Why three, not one:** separate permissions and separate lifetimes. Analysts can be allowed to read `LH_Curated` but never see raw emails in `LH_Bronze`. Silver and Gold share one lakehouse because materialized lake views work best inside one lakehouse.

**Why schemas:** a schema is a folder for tables, like `silver.stores` or `gold.dim_date`. Names then tell you the layer at a glance.

**In a real company:** the source would be a real system (SAP, a POS system, a CRM) owned by another team. You would only get read access to its export files.

#### A closer look at `LH_Curated`

`LH_Curated` is where your clean, business-ready tables live. Everything after Bronze reads from it. It holds two layers, each in its own schema:

| Schema | What it holds | Filled by |
| --- | --- | --- |
| `silver` | Clean, typed and checked tables: `stores`, `products`, `fx_rates`, `customers` (with SCD2 history), `sales_orders`, and `sales_orders_quarantine` for bad rows | `DF_Store_Master` (Step 2.4) and notebooks `NB_20`, `NB_21`, `NB_22` (Phase 3) |
| `gold` | Tables shaped for business questions: `dim_date` and the three materialized lake views | `NB_30_Gold_Build` (Phase 4) |
- **Why it's separate from `LH_Bronze`:** you can give access to each one separately. Analysts can read the clean data in Curated without ever seeing the raw files and personal emails in Bronze.
- **Why Silver and Gold share it:** the Gold views are built from Silver tables, and materialized lake views work best when everything is in one lakehouse.
- **Who reads it:** the Warehouse procedure `usp_load_star` reads Silver directly with names like `LH_Curated.silver.sales_orders`, so no copy is needed. Later, Power BI will read from Gold or from the Warehouse.
- **In Power BI terms:** it is like the set of cleaned and final queries you load into a model, kept apart from the raw staging queries.

### Step 1.2: Build the data generator `NB_00_Generate_Source_Data`

**What you did:** created a notebook attached to `LH_Source` as its default lakehouse. You attached it through **+ Data items → From OneLake catalog**. The notebook has two cells.

**Cell 1, the parameter cell** (marked with **... → Toggle parameter cell**):

```
start_date = "2026-12-01"
days = 1
num_orders = 5000
```

- `start_date`: the first day to generate.
- `days`: how many days in a row to generate.
- `num_orders`: real orders per day, before duplicates and late rows are added.

Marking it as a parameter cell means a pipeline can pass in different values later. Fabric inserts the pipeline's values right **after** this cell. So this cell must be first. Any code above it would never see the new values. You hit this when the cells were in the wrong order and got a `NameError`.

**Cell 2, the generator** does this, in plain words:
- Uses a fixed random seed (42) to build the same 40 stores plus `ONLINE`, 200 products in 5 categories, and 3,000 customers every time.
- Uses a seed made from the date to build that day's orders. Same date gives identical files, every time.
- Promotes some customers to a higher tier each day (customer i moves up when `(i + day) % 30 == 0`).
- Prices 30% of online orders in USD, and adds a `promo_code` column from 5 December.
- Plants the dirty data from the table at the top: missing customers, negative quantities, bad timestamps, 100 duplicates and 50 late rows a day.
- Writes the files into `LH_Source/Files/erp/`.

**Result:** `20261201: 3000 customers, 5150 order rows`. The 5,150 is 5,000 orders + 100 duplicates + 50 late rows.

**The files it writes every day:**

| File in `LH_Source/Files/erp/` | Format | Rows |
| --- | --- | --- |
| `stores/stores.csv` | CSV | 41 |
| `products/products.csv` | CSV | 200 |
| `customers/customers_YYYYMMDD.csv` | CSV, full list every day | 3,000 |
| `orders/YYYY/MM/DD/orders_YYYYMMDD.json` | JSON, one order per line | 5,150 |

**A problem you hit:** the notebook Explorer showed only folders, not files. The files were there; the view was out of date. When the screen and the code disagree, check with code:

```
import os
for root, dirs, files in os.walk("/lakehouse/default/Files/erp"):
    for f in files:
        p = os.path.join(root, f)
        print(f"{os.path.getsize(p):>10,} bytes  {p}")
```

- Line 1 loads Python's file tools.
- Line 2 walks through every folder under `erp`. `/lakehouse/default/` means "the notebook's default lakehouse", here `LH_Source`.
- Line 3 goes through each file in the current folder.
- Line 4 builds the file's full path.
- Line 5 prints the file size with commas, then the path.

**In a real company:** you rarely generate data. But teams often build a small, repeatable test dataset like this, so they can test pipeline changes without touching real customer data.

### Step 1.3: Try a shortcut, then delete it

**What you did:** made a shortcut in `LH_Bronze` that points to `LH_Source/Files/erp/stores`, using **passthrough identity** (each reader uses their own permissions). You first made it in `LH_Curated` by mistake and redid it. Then you deleted both.

**Why delete it:** Bronze must be a fixed record of what arrived. A source system can overwrite its own files tomorrow, and a shortcut would then show the new version. A copy keeps the old one. Deleting a shortcut never deletes the source data.

**The rule:** use a shortcut for trusted, clean data another team owns. Copy raw data you must be able to audit.

**In a real company:** shortcuts are used a lot to share Gold tables between teams without copies, for example finance reading sales' Gold tables.

### Phase 1 in two sentences

You have three lakehouses, one per job, and a source system you control that produces the same messy files every time for a given date. Now the pipeline has something to copy.

## Phase 2: Copy every source into Bronze

**Goal of this phase:** copy every source file into Bronze exactly as it arrived, with one reusable pipeline driven by a settings table, and record every run.

**Why it comes now:** you now have sources (Phase 1) and somewhere to put them. Copying comes before cleaning because Bronze is your safety net: if a cleaning bug appears in Phase 3, you can rebuild everything from the untouched Bronze copy.

The step numbers change here. The phase starts as 2.1 and 2.2, and then, when the build switched to one small step at a time, the steps were numbered 1, 2, 3 and so on. That running number continues all the way to Step 70 in Phase 4. This lesson uses the same numbers.

### Step 2.1: Create the Warehouse and the control tables

**What you did:** created the Warehouse `WH_RetailPulse`, a schema `ctl`, and three control objects. You ran each block in **New SQL query** inside the Warehouse.

**Why a Warehouse for this:** control tables need inserts and stored procedures. A lakehouse SQL endpoint is read-only, so it can't do that.

| Object | The question it answers |
| --- | --- |
| `ctl.ingestion_config` (table) | What should be loaded? |
| `ctl.pipeline_run_log` (table) | What happened on every run? |
| `ctl.watermark` (view) | How far has each source loaded? |

```
CREATE SCHEMA ctl;
```

This makes a folder called `ctl` for control objects, so they stay apart from business tables.

```
CREATE TABLE ctl.ingestion_config (
    source_name   VARCHAR(50)  NOT NULL,
    source_folder VARCHAR(200) NOT NULL,
    source_file   VARCHAR(200) NOT NULL,
    load_type     VARCHAR(20)  NOT NULL,  -- daily | full
    is_active     BIT          NOT NULL
);
INSERT INTO ctl.ingestion_config VALUES
('orders',    'erp/orders/{yyyy}/{MM}/{dd}', 'orders_{yyyyMMdd}.json',   'daily', 1),
('customers', 'erp/customers',               'customers_{yyyyMMdd}.csv', 'daily', 1),
('products',  'erp/products',                'products.csv',             'full',  1);
```

- `source_name`: a short name for each source.
- `source_folder` and `source_file`: where to find the file. `{yyyy}`, `{MM}`, `{dd}` are placeholders the pipeline swaps for the real date.
- `load_type`: `daily` means a new file each day; `full` means the same full list every time.
- `is_active`: 1 means load it. Set it to 0 to switch a source off without deleting anything.
- The `INSERT` adds one row per source. Stores are not here because a Dataflow loads them (Step 2.4).

**Why a settings table:** to add a new source, you add a row. You don't touch the pipeline. This is called a **metadata-driven** pipeline and is how most real companies load dozens of sources.

```
CREATE TABLE ctl.pipeline_run_log (
    run_id VARCHAR(64), pipeline_name VARCHAR(100), source_name VARCHAR(50),
    run_date DATE, status VARCHAR(20), files_written INT, bytes_written BIGINT,
    error_message VARCHAR(4000), logged_at DATETIME2(6)
);
```

One row per source per run: which run, which source, which day, did it work, how much was copied, and the error if it failed.

Your **first** logging procedure inserted a log row and also **updated** a `ctl.watermark` table. That broke in Step 25 (see below). This is the **final** version, which only inserts:

```
CREATE OR ALTER PROCEDURE ctl.usp_log_run
    @run_id VARCHAR(64), @pipeline_name VARCHAR(100), @source_name VARCHAR(50),
    @run_date DATE, @status VARCHAR(20), @files_written INT,
    @bytes_written BIGINT, @error_message VARCHAR(4000)
AS
BEGIN
    INSERT INTO ctl.pipeline_run_log
    VALUES (@run_id, @pipeline_name, @source_name, @run_date, @status,
            @files_written, @bytes_written, @error_message, SYSUTCDATETIME());
END;
```

- `CREATE OR ALTER PROCEDURE`: create it, or replace it if it already exists.
- The `@` lines are the 8 inputs the pipeline sends in.
- The `INSERT` writes them as one new row. `SYSUTCDATETIME()` stamps the time in UTC.

And the watermark, worked out from the log instead of stored:

```
CREATE VIEW ctl.watermark AS
SELECT source_name,
       MAX(run_date)  AS last_loaded_date,
       MAX(logged_at) AS updated_at
FROM ctl.pipeline_run_log
WHERE status = 'Succeeded'
GROUP BY source_name;
```

- For each source, take the latest `run_date` that succeeded. That is how far the source has loaded.
- Because it is a view, a new source like `fx` appears on its own as soon as it is logged.

**Fabric Warehouse rules you learned here:** use `VARCHAR`, not `NVARCHAR`; names are case-sensitive; `CREATE PROCEDURE` and `CREATE VIEW` must run alone in their batch.

### Step 2.2: Build the pipeline `PL_Ingest_Bronze` (Steps 1 to 26)

The pipeline reads the settings table, loops over each source, copies its file into Bronze and logs the result.

**Steps 1 to 8: parameter and Lookup.**
- **Step 1:** add a pipeline parameter `run_date`, type String, default `2026-12-01`. Every expression uses it, so one pipeline can load any day.
- **Steps 2 to 5:** add a **Lookup** activity, rename it `LKP_Config`, connect it to `WH_RetailPulse` (through **Browse all**), and give it this query, with **First row only** unticked:

```
SELECT * FROM ctl.ingestion_config WHERE is_active = 1
```

- **Steps 6 to 8:** name the pipeline, save, run, and look at the Lookup output. **Result: count 3**, one row per active source.

**Why untick First row only:** you want all rows, so the loop can go through each one.

**Steps 9 to 11: the loop.**
- **Step 9:** add a **ForEach** called `FE_Sources`.
- **Step 10:** connect it with the **green** arrow (on success). Red means on failure, blue means on completion, grey means on skip.
- **Step 11:** set Items to:

```
@activity('LKP_Config').output.value
```

This means "the list of rows the Lookup returned". Sequential is unticked and batch count is 3, so the three sources copy at the same time.

**Steps 12 to 20: the Copy activity inside the loop.**
- **Steps 12 and 13:** open the ForEach and add a **Copy data** activity `CP_Source_To_Bronze`.
- **Steps 14 and 15:** source is `LH_Source`, root **Files**, path type **File path**, format **Binary**.
- **Steps 16 and 17:** the source folder and file names, built from the row and the date:

```
@replace(replace(replace(item().source_folder,
  '{yyyy}', formatDateTime(pipeline().parameters.run_date, 'yyyy')),
  '{MM}',   formatDateTime(pipeline().parameters.run_date, 'MM')),
  '{dd}',   formatDateTime(pipeline().parameters.run_date, 'dd'))
```

- `item()` is the current row of the loop, so `item().source_folder` is `erp/orders/{yyyy}/{MM}/{dd}` for orders.
- `formatDateTime(..., 'yyyy')` takes the year out of `run_date`.
- Each `replace` swaps one placeholder. **Result for orders on 1 Dec:** `erp/orders/2026/12/01`.

```
@replace(item().source_file, '{yyyyMMdd}', formatDateTime(pipeline().parameters.run_date, 'yyyyMMdd'))
```

**Result:** `orders_20261201.json`.
- **Steps 18 and 19:** destination is `LH_Bronze`, Files, Binary, with this folder and an empty file name (so the original name is kept):

```
@concat('raw/', item().source_name, '/ingest_date=', pipeline().parameters.run_date)
```

**Result:** `raw/orders/ingest_date=2026-12-01`.
- **Step 20:** save and test. **Result:** 3 files in `raw/`.

**Why Binary:** Bronze is a byte-for-byte copy. Reading and fixing the data happens in Spark later, where bad rows can be handled one by one.

**Why `ingest_date=` folders:** each day lands in its own folder. Spark can read the folder name as a column, and you can replay a single day.

**Steps 21 to 24: logging.**
- **Steps 21 to 23:** add a **Stored procedure** activity `SP_Log_Success` on the copy's green arrow. Pick `ctl.usp_log_run`, click **Import** to load its 8 parameters, and fill them:

| Parameter | Value | Meaning |
| --- | --- | --- |
| `run_id` | `@pipeline().RunId` | The unique id of this run |
| `pipeline_name` | `@pipeline().Pipeline` | The pipeline's own name |
| `source_name` | `@item().source_name` | Which source this loop turn copied |
| `run_date` | `@pipeline().parameters.run_date` | Which day |
| `status` | `Succeeded` | Typed text |
| `files_written` | `@activity('CP_Source_To_Bronze').output.filesWritten` | How many files the copy wrote |
| `bytes_written` | `@activity('CP_Source_To_Bronze').output.dataWritten` | How many bytes |
| `error_message` | null | Nothing went wrong |
- **Step 24:** copy it to make `SP_Log_Failure` on the **red** arrow, with status `Failed`, 0, 0 and `@activity('CP_Source_To_Bronze').error.message`.

**Why your own log:** the Monitoring hub forgets old runs after a while. Your table keeps history you can query, chart and alert on.

**Step 25: run and check the log. A real problem appeared.** One `SP_Log_Success` failed with **error 24556**, an update conflict on the watermark table. Three loop turns updated the same table at the same second. Fabric Warehouse checks conflicts per **table**, not per row, so one of them lost. You fixed it by dropping the watermark table, making it the view above, and making `usp_log_run` insert-only. Inserts never conflict. Note that the failed call's log row was still saved, because each statement in a procedure commits on its own unless you wrap them in a transaction.

**Step 26:** commit.

**In a real company:** this exact pattern (config table, Lookup, ForEach, Copy, log) is the most common ingestion design in Azure Data Factory and Fabric. Interviewers ask about it often.

### Step 2.3: Fetch the exchange rate from the internet (Steps 27 to 35)
- **Step 27:** add a Copy activity `CP_FX_Rate` on the main canvas with **no arrows**, so it runs at the same time as the loop.
- **Step 28:** create an HTTP connection `conn_frankfurter_fx`, base URL `https://api.frankfurter.dev`, Anonymous. The settings fields only appear after the connection is picked.
- **Step 29:** relative URL, format Binary, method GET:

```
@concat('/v1/', pipeline().parameters.run_date, '?from=USD&to=INR')
```

**Result:** `/v1/2026-12-01?from=USD&to=INR`, which asks "how many rupees was 1 US dollar worth on 1 December?"
- **Step 30:** destination folder `@concat('raw/fx/ingest_date=', pipeline().parameters.run_date)`, file name `fx.json`.
- **Step 31:** run. It failed with **BadRequest** because instruction text had been pasted into the folder box along with the expression. Pasting only the expression fixed it. **Result:** `fx.json` showed **1 USD = 92.5 INR** on 1 December.
- **Steps 32 and 33:** add `SP_Log_FX_Success` and `SP_Log_FX_Failure`, with `source_name` typed as `fx`. The failure log gave **"not an ancestor"** because its red arrow had not been drawn and the copied values were blank. An activity can only read activities connected **before** it by an arrow. Drawing the red arrow fixed it.
- **Step 34:** run and check. **Result:** the watermark view showed **4 rows**, including `fx`, without you adding anything.
- **Step 35:** commit `Phase 2: FX REST ingestion with logging`.

**Why an API source:** real projects nearly always mix files with web APIs. This teaches you HTTP connections, relative URLs and JSON files.

### Step 2.4: Load the store list with Dataflow Gen2 (Steps 36 to 42)
- **Step 36:** new **Dataflow Gen2** `DF_Store_Master` → Get data → Lakehouse → `LH_Source/Files/erp/stores/stores.csv`.
- **Step 37:** click the `[Table]` link in the Content column, use the first row as headers, set types (`opened_on` as Date). **Result: 41 rows.**
- **Step 38:** add a custom column:

```
region_manager_email = Text.Lower([region]) & ".manager@pulsemart.test"
```

This turns region `North` into `north.manager@pulsemart.test`. It will drive row-level security in Phase 7, so each region manager sees only their region.
- **Step 39:** create the `silver` and `gold` schemas in `LH_Curated` by hand (Tables → ... → New schema), because a Dataflow can't create schemas.
- **Step 40:** destination `LH_Curated` → `silver.stores`, update method **Replace**, automatic settings off.
- **Step 41:** publish and refresh. **Result: 41 rows, 6 columns.**
- **Step 42:** commit.

**Why a Dataflow here and not a notebook:** the store list is small, rarely changes and is owned by the business. An analyst like you could maintain it in Power Query without learning Spark. Picking the tool that fits the size and owner of the data is a senior skill.

**Why Replace:** it is a full list every time, so overwriting is right. That is SCD Type 1.

### Step 2.5: Backfill 2 to 7 December (Steps 43 to 45)
- **Step 43:** ran the generator with `start_date = 2026-12-02` and `days = 6`, then set them back.
- **Step 44:** started six pipeline runs at once, one per day. This is safe because each run writes its own folders and the log is insert-only. At first you saw only 1 December; refreshing the Explorer fixed it. The FX file for Saturday 5 December contained `"date":"2026-12-04"` and rate **92.98**: the API returns Friday's rate at weekends.
- **Step 45:** the watermark showed all four sources at **2026-12-07**. Commit `Phase 2: backfill 2-7 Dec`.

**In a real company:** a backfill means loading past days after building a new pipeline. Being able to run days in parallel safely is a sign of good design.

### Phase 2 in two sentences

One pipeline, driven by a settings table, copies every source for any day into dated Bronze folders, and logs each run in a table that can't conflict. The exchange rate comes from a web API, and the store list comes through Power Query.

## Phase 3: Clean the data from Bronze to Silver with PySpark

**Goal of this phase:** turn raw files into clean, typed, checked tables. Keep bad rows aside with a reason, keep customer history, and convert dollars to rupees.

**Why it comes now:** Bronze now holds 7 days of raw files. Nobody can report on raw text with duplicates and impossible dates. This is the hardest phase, and the one interviewers ask about most.

**Three ideas used in every notebook in this phase:**
- **Idempotent writes.** Running a day twice gives the same result. You use `replaceWhere` (replace one day's rows) and `MERGE` (update or insert by key).
- **Functions, not loose code.** The logic sits in a function like `process_orders(run_date)`. You can call it for one day or loop it for seven, in one Spark session.
- **`%%configure` first.** The first cell sets the notebook's default lakehouse by name, so the same notebook works in Dev and Prod.

### Step 46: Shared helpers in `NB_01_Common`

**What you did:** created a notebook with no lakehouse that only defines helpers. Other notebooks load it with `%run NB_01_Common`. Here is the final version (the `load_bronze` part was added in Step 49):

```
import json
from pyspark.sql import functions as F, Window
from delta.tables import DeltaTable

BRONZE = "LH_Bronze.bronze"
SILVER = "LH_Curated.silver"
GOLD   = "LH_Curated.gold"

def table_exists(name: str) -> bool:
    try:
        spark.table(name).limit(0)
        return True
    except Exception:
        return False

def overwrite_slice(df, table: str, col: str, value: str):
    """Idempotent write: replace only the rows for one load date."""
    w = df.write.format("delta").option("mergeSchema", "true")
    if table_exists(table):
        w.mode("overwrite").option("replaceWhere", f"{col} = '{value}'").saveAsTable(table)
    else:
        w.mode("overwrite").saveAsTable(table)

def row_hash(*cols):
    return F.sha2(F.concat_ws("||", *[F.coalesce(F.col(c).cast("string"), F.lit("~")) for c in cols]), 256)
```

- **Imports:** `F` holds Spark's column functions, `Window` is for ranking rows, `DeltaTable` is for MERGE.
- **`BRONZE`, `SILVER`, `GOLD`:** short names for the three table locations, so you never type them wrong.
- **`table_exists`:** tries to read zero rows from a table. If that works, the table exists. On the very first run nothing exists yet, so the code needs to know.
- **`overwrite_slice`:** the idempotent write. If the table exists, it replaces only the rows where `col = value` (for example `_ingest_date = '2026-12-01'`) and leaves every other day alone. If not, it creates the table. `mergeSchema` lets a new column like `promo_code` be added without an error.
- **`row_hash`:** makes one fingerprint from several columns. If any value changes, the fingerprint changes. `coalesce(..., '~')` puts a `~` in place of nulls, so `('A', null, 'B')` and `('A', 'B', null)` don't give the same fingerprint.

**Why one shared notebook:** the same helper is used everywhere. Fix a bug once and every notebook gets the fix.

### Steps 47 to 52: Load Bronze tables with `NB_10_Bronze_Load`

**Step 47** created the notebook. Its final shape is four cells:

| Cell | Contents |
| --- | --- |
| 1 | `%%configure -f` with `defaultLakehouse` = `LH_Bronze` |
| 2 | Parameter cell: `source_name = "orders"`, `run_date = "2026-12-01"` |
| 3 | `%run NB_01_Common` (alone in its cell) |
| 4 | Calls the loader and returns a result |

Cell 1 looks like this:

```
%%configure -f
{
    "defaultLakehouse": {
        "name": "LH_Bronze"
    }
}
```

- `%%configure` sets options **before** Spark starts. `-f` forces a fresh session.
- `defaultLakehouse` by **name** means "use `LH_Bronze` in whichever workspace this notebook runs in". That is how one notebook works in both Dev and Prod.

**Two problems you hit on the way to this shape:**
- **HTTP 430, "spark overall capacity compute limit".** Your F4 only fits about one Spark session. Old sessions were still holding the cores. You found the capacity was 4 units and couldn't be resized. The fix was habits: one notebook at a time, **Stop session** when done, cancel anything in progress in **Monitor**, wait a minute, and on a rerun start from **cell 2** so `%%configure -f` doesn't ask for a second session.
- **"No default context found".** Names like `LH_Bronze.bronze` leave out the workspace, so Fabric needs a default lakehouse. The new Explorer had no "Set as default" option, so the `%%configure` cell was added to set it in code.

**Step 49** moved the loader into `NB_01_Common` as a function:

```
BRONZE_FORMATS = {"orders": "json", "fx": "json", "customers": "csv", "products": "csv"}

def load_bronze(source_name: str, run_date: str) -> int:
    spark.sql("CREATE SCHEMA IF NOT EXISTS LH_Bronze.bronze")
    fmt = BRONZE_FORMATS[source_name]
    path = f"Files/raw/{source_name}/ingest_date={run_date}"

    reader = spark.read.format(fmt)
    if fmt == "json":
        reader = reader.option("primitivesAsString", "true")
    else:
        reader = reader.option("header", "true")
    if source_name == "fx":
        reader = reader.option("multiLine", "true")

    df = (reader.load(path)
          .withColumn("_source_file", F.col("_metadata.file_path"))
          .withColumn("_ingest_date", F.lit(run_date).cast("date"))
          .withColumn("_loaded_at", F.current_timestamp()))

    overwrite_slice(df, f"{BRONZE}.{source_name}", "_ingest_date", run_date)
    return spark.table(f"{BRONZE}.{source_name}").filter(F.col("_ingest_date") == run_date).count()
```

- **`BRONZE_FORMATS`:** which file type each source is.
- **`CREATE SCHEMA IF NOT EXISTS`:** makes the `bronze` schema the first time.
- **`path`:** the dated folder the pipeline wrote in Phase 2.
- **`primitivesAsString`:** read every JSON value as text. CSV columns are text by default. So a bad value like `2026-13-45` can never fail the Bronze load. You keep the evidence and deal with it in Silver.
- **`multiLine`:** the FX file is one JSON object spread over several lines, so it needs this.
- **The three `_` columns are lineage:** which file the row came from, which load date, and when it was loaded. When finance asks where a number came from, you can point to the exact file.
- **`overwrite_slice`:** replaces only this day, so reruns are safe.
- **`return ... .count()`:** returns how many rows that day now has.

**Step 50** reduced cell 4 to three lines:

```
rows = load_bronze(source_name, run_date)
print(f"{source_name} {run_date}: {rows} rows in bronze")
notebookutils.notebook.exit(json.dumps({"source": source_name, "rows": rows}))
```

The last line ends the notebook and hands a small JSON result back to whoever called it. A pipeline will read it in Phase 6.

**Results:** `orders 2026-12-01: 5150 rows in bronze`. **Step 48** ran it again and still got **5,150**, not 10,300. That proves the load is idempotent. Every Bronze column shows as text (ABC), as designed.

**Step 51** loaded 4 sources × 7 days in one session with a temporary loop cell, then deleted the cell. **Result: `28 loads done`.** Each day: orders 5,150, customers 3,000, products 200, fx 1. **Step 52:** stop session and commit.

**Why one session for 28 loads:** on an F4, 28 separate notebook runs would each need about 30 seconds to start and would collide. One session reuses the same Spark cores.

### Steps 53 to 55: Products and exchange rates with `NB_20_Silver_Reference`

**Step 53** created the notebook (default lakehouse `LH_Curated`) with this logic:

```
def process_reference(run_date: str) -> dict:
    products = (spark.table(f"{BRONZE}.products").filter(F.col("_ingest_date") == run_date)
                .select("product_id", "product_name", "category",
                        F.expr("try_cast(list_price_inr AS DECIMAL(18,2))").alias("list_price_inr"))
                .dropDuplicates(["product_id"])
                .withColumn("_updated_at", F.current_timestamp()))
    (products.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
             .saveAsTable(f"{SILVER}.products"))

    spark.sql(f"""
      CREATE TABLE IF NOT EXISTS {SILVER}.fx_rates (
        rate_date DATE, api_date DATE, from_ccy STRING, to_ccy STRING,
        usd_inr_rate DECIMAL(18,6), _updated_at TIMESTAMP) USING DELTA""")

    fx = (spark.table(f"{BRONZE}.fx").filter(F.col("_ingest_date") == run_date)
          .select(F.col("_ingest_date").alias("rate_date"),
                  F.to_date("date").alias("api_date"),
                  F.col("base").alias("from_ccy"),
                  F.lit("INR").alias("to_ccy"),
                  F.expr("try_cast(rates.INR AS DECIMAL(18,6))").alias("usd_inr_rate"),
                  F.current_timestamp().alias("_updated_at")))

    (DeltaTable.forName(spark, f"{SILVER}.fx_rates").alias("t")
       .merge(fx.alias("s"), "t.rate_date = s.rate_date")
       .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())

    return {"run_date": run_date, "products": products.count(), "fx_rows": fx.count()}
```

- **Products part:** read that day's products from Bronze, turn the price text into a number with `try_cast` (a bad price becomes null instead of failing the job on Spark 4), keep one row per product, and **overwrite** the whole table. That is **SCD Type 1**: latest wins, no history.
- **FX table:** created once, with two dates. `rate_date` is the day you asked for. `api_date` is the day the API actually gave a rate for.
- **FX rows:** pick the right fields from the JSON. `rates.INR` reaches inside the nested `rates` object.
- **MERGE on `rate_date`:** if that date exists, update it; if not, insert it. A rerun replaces the row instead of adding a second one. This is an **upsert**.

**Result:** `{'run_date': '2026-12-01', 'products': 200, 'fx_rows': 1}`.

**Step 54** looped the other six days. **Result: 7 rows in `fx_rates`.** 5 and 6 December (Saturday and Sunday) show `api_date = 2026-12-04` and Friday's rate **92.98**. Every calendar day has a rate, and you can see where each came from. That is the audit trail finance needs. **Step 55:** clean up and commit.

### Steps 56 to 58: Customers with history (SCD Type 2) in `NB_21_Silver_Customers_SCD2`

**The business reason:** when customer C00029 moves from Silver to Gold, last month's sales must still count under Silver. So you keep every version of the customer, each with dates:

| customer_id | loyalty_tier | valid_from | valid_to | is_current |
| --- | --- | --- | --- | --- |
| C00029 | Silver | 1900-01-01 | 2026-12-01 | false |
| C00029 | Gold | 2026-12-02 | 9999-12-31 | true |

**Step 56** built the function. Read it in four parts.

**Part 1: the table and the guard.**

```
def process_customers(run_date: str) -> dict:
    target = f"{SILVER}.customers"
    TRACKED = ["full_name", "email", "region", "city", "loyalty_tier"]

    spark.sql(f"""
      CREATE TABLE IF NOT EXISTS {target} (
        customer_sk BIGINT, customer_id STRING NOT NULL, full_name STRING, email STRING,
        region STRING, city STRING, loyalty_tier STRING, attr_hash STRING,
        valid_from DATE, valid_to DATE, is_current BOOLEAN, _updated_at TIMESTAMP) USING DELTA""")

    last = spark.table(target).agg(F.max("valid_from")).first()[0]
    if last is not None and str(last) >= run_date:
        return {"run_date": run_date, "status": "skipped", "last_valid_from": str(last)}
```

- `TRACKED` lists the columns whose change creates a new version.
- The table has `customer_sk` (a unique key per **version**), `attr_hash` (fingerprint of the tracked columns), and the three history columns.
- **The guard:** if history already reaches this date or later, skip. SCD2 must be processed in date order. Running an old day again would corrupt history, so it is made a no-op.

**Part 2: find who changed.**

```
    src = (spark.table(f"{BRONZE}.customers").filter(F.col("_ingest_date") == run_date)
           .dropDuplicates(["customer_id"])
           .select("customer_id", *TRACKED)
           .withColumn("attr_hash", row_hash(*TRACKED))
           .withColumn("eff_date", F.lit(run_date).cast("date")))

    current = (spark.table(target).filter("is_current = true")
               .select("customer_id", F.col("attr_hash").alias("tgt_hash")))

    changed = (src.join(current, "customer_id")
                  .filter("attr_hash <> tgt_hash").drop("tgt_hash")
                  .withColumn("merge_key", F.lit(None).cast("string")))
    n_changed = changed.count()
    staged = src.withColumn("merge_key", F.col("customer_id")).unionByName(changed)
```

- `src`: today's customer list with a fingerprint and the date it takes effect.
- `current`: the fingerprint of each customer's current version.
- `changed`: customers whose fingerprint is different today. They get an empty `merge_key`.
- `n_changed` is counted **before** the MERGE, because the MERGE changes the table.
- `staged`: every customer once with `merge_key = customer_id`, **plus** a second copy of each changed customer with an empty key.

**Part 3: the single MERGE that closes and inserts.**

```
    (DeltaTable.forName(spark, target).alias("t")
       .merge(staged.alias("s"), "t.customer_id = s.merge_key AND t.is_current = true")
       .whenMatchedUpdate(
           condition="t.attr_hash <> s.attr_hash",
           set={"valid_to": "date_sub(s.eff_date, 1)", "is_current": "false",
                "_updated_at": "current_timestamp()"})
       .whenNotMatchedInsert(values={
           "customer_sk": "xxhash64(s.customer_id, s.eff_date)",
           "customer_id": "s.customer_id", "full_name": "s.full_name", "email": "s.email",
           "region": "s.region", "city": "s.city", "loyalty_tier": "s.loyalty_tier",
           "attr_hash": "s.attr_hash",
           "valid_from": "CASE WHEN s.merge_key IS NULL THEN s.eff_date ELSE to_date('1900-01-01') END",
           "valid_to": "to_date('9999-12-31')", "is_current": "true",
           "_updated_at": "current_timestamp()"})
       .execute())
```

- **The trick:** a changed customer appears twice. The copy **with** a key matches the current row, and because the fingerprint differs, that row is **closed**: `valid_to` becomes the day before, `is_current` becomes false. The copy **without** a key can never match, so it is **inserted** as the new current version.
- Brand-new customers also don't match, so they are inserted too.
- **`customer_sk = xxhash64(customer_id, eff_date)`:** a key made from the id and date. A rerun gives the same key, unlike an auto-number. Fact tables built on it stay stable.
- **`valid_from` of `1900-01-01` for first versions:** so a late order dated before 1 December still finds a customer version to join to.
- `9999-12-31` means "still valid".

All of this happens in one transaction.

**Part 4:** return the counts. **Result on day 1:** `{'status': 'merged', 'changed': 0, 'current_rows': 3000, 'total_rows': 3000}`.

**Step 57** looped 2 to 7 December, reran 3 December, and showed one customer's history. **Results:**
- Changed per day: **82, 79, 87, 85, 86, 83**. So 3,000 + 502 = **3,502 total rows**, while current rows stayed at **3,000**.
- Rerunning 3 December said **skipped**. The guard protected your history.
- Customer **C00057** was Gold from 1900-01-01 to 2026-12-03, then **Platinum from 2026-12-04**. That matches the generator's rule: 57 + 3 = 60, and 60 % 30 = 0 on day 3. Checking a result against the source logic, not just "it ran", is a habit worth keeping.

**Step 58:** clean up and commit.

**In a real company:** SCD2 is used for customers, employees, products with price history, and anything where "what was true at the time" matters. If history is ever corrupted, you restore the table to an earlier version (`RESTORE TABLE ... TO VERSION AS OF n`) and replay the days in order.

### Steps 59 to 61: Orders, the full cleaning pipeline, in `NB_22_Silver_Orders`

This notebook handles every problem you planted. **Step 59** built `process_orders(run_date)`. Read it in five parts.

**Part 1: type everything safely.**

```
    typed = raw.select(
        "order_id", "store_id", "customer_id", "product_id", "currency", "channel", "promo_code",
        F.expr("try_to_timestamp(order_ts, 'yyyy-MM-dd HH:mm:ss')").alias("order_ts"),
        F.expr("try_cast(quantity AS INT)").alias("quantity"),
        F.expr("try_cast(unit_price AS DECIMAL(18,2))").alias("unit_price"),
        "_ingest_date", "_loaded_at")
```

Text becomes real dates and numbers. A bad value like `2026-13-45 99:99:99` becomes null instead of crashing the job. Before this, if a day has no `promo_code` column (1 to 4 December), the code adds it as empty, so every day has the same shape.

**Part 2: data-quality rules and quarantine.**

```
    issues = F.concat_ws(", ",
        F.when(F.col("order_id").isNull(), F.lit("missing_order_id")),
        F.when(F.col("customer_id").isNull(), F.lit("missing_customer")),
        F.when(F.col("order_ts").isNull(), F.lit("invalid_timestamp")),
        F.when(F.col("quantity").isNull() | (F.col("quantity") <= 0), F.lit("invalid_quantity")),
        F.when(F.col("unit_price").isNull() | (F.col("unit_price") < 0), F.lit("invalid_price")))
    checked = typed.withColumn("dq_issues", issues)
    bad = checked.filter(F.col("dq_issues") != "")
    good = checked.filter(F.col("dq_issues") == "").drop("dq_issues")
    overwrite_slice(bad, quarantine, "_ingest_date", run_date)
```

- Each `F.when` checks one rule and gives a readable reason if it fails. `concat_ws` joins all failed reasons with commas.
- Rows with any reason go to `silver.sales_orders_quarantine`. Nothing is silently dropped, so someone can investigate and fix the source.

**Part 3: remove duplicates.**

```
    w = Window.partitionBy("order_id").orderBy(F.col("_loaded_at").desc())
    deduped = good.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")
```

Group rows by `order_id`, number them newest first, keep number 1. This is the same idea as `ROW_NUMBER() OVER (PARTITION BY ...)` in SQL.

**Part 4: convert dollars to rupees with an as-of join.**

```
    fx = spark.table(f"{SILVER}.fx_rates").select("rate_date", "usd_inr_rate")
    earliest_rate = fx.orderBy("rate_date").first()["usd_inr_rate"]
    wfx = Window.partitionBy("order_id").orderBy(F.col("rate_date").desc_nulls_last())
    enriched = (deduped.withColumn("order_date", F.to_date("order_ts"))
                .join(fx, F.col("rate_date") <= F.col("order_date"), "left")
                .withColumn("rn", F.row_number().over(wfx)).filter("rn = 1")
                .withColumn("fx_rate_used", F.when(F.col("currency") == "INR", F.lit(1))
                            .otherwise(F.coalesce("usd_inr_rate", F.lit(earliest_rate))))
                .withColumn("gross_amount", (F.col("quantity") * F.col("unit_price")).cast("decimal(18,2)"))
                .withColumn("gross_amount_inr", (F.col("gross_amount") * F.col("fx_rate_used")).cast("decimal(18,2)"))
                ...)
```

- Join each order to every rate **on or before** its date, then keep the latest one. That is an **as-of join**: "the most recent rate as of this day".
- Rupee orders use rate 1. Dollar orders use the matched rate. A late order from before 1 December has no earlier rate, so it uses the earliest one you have.
- Then work out the amount in the original currency and in rupees. A `row_hash` of the order's fields is added for Part 5.

**Part 5: upsert.**

```
    (DeltaTable.forName(spark, target).alias("t")
       .merge(enriched.alias("s"), "t.order_id = s.order_id")
       .whenMatchedUpdateAll(condition="t.row_hash <> s.row_hash")
       .whenNotMatchedInsertAll()
       .execute())
```

New orders are inserted. An existing order is updated only if its fingerprint changed. A late row simply lands with its true `order_date`, so it counts on the day it actually happened.

**Results:**
- **Step 59, 1 December:** **4,957 good, 93 quarantined.** Together that is all 5,050 unique order ids (5,000 + 50 late), and the 100 duplicates were removed.
- **Step 60, all days:** good orders per day **4,957, 4,943, 4,957, 4,947, 4,949, 4,940, 4,946**, which add up to **34,639**. Rerunning 3 December left the total at **34,639**. Quarantine reasons were `missing_customer`, `invalid_quantity` and `invalid_timestamp`, about 2% a day. About 50 orders each day had an `order_date` one day before their load date: the late rows.
- **Step 61:** clean up and commit `Phase 3: Silver orders with DQ, quarantine, dedupe, FX`.

**In a real company:** this notebook is a normal Silver job. The pattern of rules, quarantine, dedupe, enrich and MERGE is what data engineers build every week.

### Phase 3 in two sentences

Every source now has a clean Silver table that is safe to rerun: products overwritten, rates upserted, customers with full history, and orders cleaned, de-duplicated and converted to rupees. Bad rows are kept with a reason instead of disappearing.

## Phase 4: Gold views and the Warehouse star schema

**Goal of this phase:** shape the clean data for business questions in two ways: Gold views in the lakehouse, and a certified star schema in the Warehouse. Then prove the star matches Silver to the last rupee.

**Why it comes now:** Silver is clean but still shaped like the source system. Leaders don't ask "show me the orders table", they ask "sales by region last week". Gold is where the data takes the shape of those questions. This is also where your Power BI work will plug in.

### Step 62: The date table in `NB_30_Gold_Build`

**What you did:** created `NB_30_Gold_Build` with `%%configure` set to `LH_Curated`, and a Spark SQL cell (`%%sql` on the first line):

```
%%sql
CREATE OR REPLACE TABLE gold.dim_date AS
SELECT CAST(date_format(d, 'yyyyMMdd') AS INT) AS date_key,
       d AS date, year(d) AS year, quarter(d) AS quarter, month(d) AS month,
       date_format(d, 'MMM') AS month_name, date_format(d, 'EEE') AS day_name,
       dayofweek(d) IN (1, 7) AS is_weekend
FROM (SELECT explode(sequence(to_date('2024-01-01'), to_date('2027-12-31'), interval 1 day)) AS d)
```

- The last line makes a list of every day from 2024 to 2027 (`sequence`) and turns it into one row per day (`explode`).
- `date_key` turns `2026-12-01` into the number `20261201`, the standard key for joining facts to dates.
- The other columns are the ones you use in Power BI slicers: year, quarter, month name, day name, weekend flag. In Spark, `dayofweek` gives 1 for Sunday and 7 for Saturday.

**Result: 1,461 days**, from 2024-01-01 to 2027-12-31 (2024 was a leap year, so not 1,460).

**Why build it here:** Power BI time intelligence (MTD, YTD, same period last year) needs a full calendar with no gaps. Orders don't happen every day, so you can't build the calendar from orders. You know this from marking a date table in Power BI.

### Step 63: Your first materialized lake view

**What it is:** a materialized lake view (MLV) is a SQL query whose result Fabric saves as a table. Fabric knows which Silver tables it depends on, refreshes them in the right order, and can apply data-quality rules.

```
%%sql
CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS gold.mlv_daily_store_sales
(
  CONSTRAINT non_negative_sales CHECK (net_sales_inr >= 0) ON MISMATCH DROP
)
COMMENT 'Daily sales by store and category, INR'
AS
SELECT o.order_date, o.store_id, s.store_name, s.region, p.category,
       COUNT(DISTINCT o.order_id) AS orders,
       SUM(o.quantity)            AS units,
       SUM(o.gross_amount_inr)    AS net_sales_inr
FROM silver.sales_orders o
LEFT JOIN silver.stores   s ON o.store_id = s.store_id
LEFT JOIN silver.products p ON o.product_id = p.product_id
GROUP BY o.order_date, o.store_id, s.store_name, s.region, p.category
```

- **`CONSTRAINT ... ON MISMATCH DROP`:** a quality rule. Rows with negative sales are left out. `ON MISMATCH FAIL` would stop the refresh instead. Use DROP when a late number is worse than an incomplete one, and FAIL when a wrong number is worse than a late one.
- **`LEFT JOIN`:** an order whose store or product is missing from the lists still counts in sales, instead of quietly disappearing.
- **`GROUP BY`:** one row per day, store and category, with orders, units and rupees.

**Result:** 6 regions. Each physical region (8 stores) came to about ₹124 to 127 million, and Online, a single "store", to about ₹17.9 million. When totals match how the source was designed, it's a quick sign nothing was lost or doubled.

### Step 64: Two more views, and why the point-in-time join matters

```
%%sql
CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS gold.mlv_sales_by_tier
COMMENT 'Sales by the loyalty tier the customer held ON the order date'
AS
SELECT o.order_date, c.loyalty_tier,
       COUNT(DISTINCT o.customer_id) AS customers,
       SUM(o.gross_amount_inr)       AS net_sales_inr
FROM silver.sales_orders o
JOIN silver.customers c
  ON o.customer_id = c.customer_id
 AND o.order_date BETWEEN c.valid_from AND c.valid_to
GROUP BY o.order_date, c.loyalty_tier
```

The key line is `o.order_date BETWEEN c.valid_from AND c.valid_to`. It joins each order to the customer **version that was true on the order date**. This is called a **point-in-time join**, and it is the whole reason SCD2 exists.

The third view, `gold.mlv_data_quality_daily`, counts quarantined rows per load date and reason. It lets you chart data quality over time.

Then you compared the point-in-time answer with a naive one that joins on `is_current` (today's tier). **Results:**

| Tier | Naive minus point-in-time |
| --- | --- |
| Bronze | −₹24,576,813 |
| Gold | +₹11,012,992 |
| Platinum | +₹9,219,310 |
| Silver | +₹4,344,511 |

The differences add up to **zero**: no money was lost or created, it was just put in the wrong tier. The naive version understates Bronze by about ₹24.6 million (about 10%) and overstates Gold and Platinum by about ₹20 million. Both versions total about ₹645 million.

**In a real company:** if marketing asks "did promoting customers make them spend more?", only the point-in-time version gives a true answer. This comparison is a strong portfolio screenshot because it shows you understand why SCD2 exists, not just how to build it.

### Step 65: See the lineage and commit

You opened `LH_Curated` → **Manage materialized lake views** and saw the lineage graph: the Silver tables flowing into the three views. No schedule was set yet. In Phase 6 the pipeline will refresh the views **after** Silver finishes, so Gold never refreshes from half-loaded data. Then you committed `Phase 4: dim_date and Gold materialized lake views`.

### Step 66: Create the star schema tables in the Warehouse

**What a star schema is:** one fact table of events with numbers (each order line, its quantity and amount) surrounded by dimension tables describing who, what, where and when. You build this shape in every good Power BI model.

**Why a Warehouse star when Gold views exist:** the views answer specific questions. The Warehouse star is the **certified, general-purpose model** that finance signs off on, loaded with T-SQL in one transaction. Many companies have SQL-first teams who own this layer.

You opened `WH_RetailPulse` → **New SQL query** (not New item), ran `CREATE SCHEMA dw;` on its own, then created five tables:

```
CREATE TABLE dw.dim_store (
    store_id VARCHAR(10), store_name VARCHAR(100), region VARCHAR(20),
    city VARCHAR(50), region_manager_email VARCHAR(100));

CREATE TABLE dw.dim_product (
    product_id VARCHAR(10), product_name VARCHAR(100), category VARCHAR(30),
    list_price_inr DECIMAL(18,2));

CREATE TABLE dw.dim_customer (
    customer_sk BIGINT, customer_id VARCHAR(10), full_name VARCHAR(100),
    region VARCHAR(20), city VARCHAR(50), loyalty_tier VARCHAR(20),
    valid_from DATE, valid_to DATE, is_current BIT);

CREATE TABLE dw.dim_date (
    date_key INT, [date] DATE, [year] INT, [quarter] INT, [month] INT,
    month_name VARCHAR(3), day_name VARCHAR(3), is_weekend BIT);

CREATE TABLE dw.fact_sales (
    order_id VARCHAR(30), date_key INT, store_id VARCHAR(10), product_id VARCHAR(10),
    customer_sk BIGINT, channel VARCHAR(10), currency VARCHAR(3), promo_code VARCHAR(20),
    quantity INT, gross_amount DECIMAL(18,2), fx_rate_used DECIMAL(18,6),
    sales_inr DECIMAL(18,2), load_date DATE);
```

- **`dim_customer` has no `email`.** The reporting layer only carries what reports need. Keeping personal data out is called **data minimisation**, and it is one less security risk.
- **`[date]`, `[year]`, `[month]` are in brackets** because they are reserved words in T-SQL.
- **`fact_sales` links customers by `customer_sk`**, not `customer_id`. That is what ties each order to the customer version valid on the order date.

**Result:** 5 tables under Schemas → dw → Tables.

### Step 67: The load procedure `dw.usp_load_star`

This is the final version, after the fixes in Step 68:

```
CREATE OR ALTER PROCEDURE dw.usp_load_star @run_date DATE
AS
BEGIN
  BEGIN TRY
    BEGIN TRANSACTION;

    DELETE FROM dw.dim_store;
    INSERT INTO dw.dim_store
    SELECT store_id, store_name, region, city, region_manager_email FROM LH_Curated.silver.stores;

    DELETE FROM dw.dim_product;
    INSERT INTO dw.dim_product
    SELECT product_id, product_name, category, list_price_inr FROM LH_Curated.silver.products;

    DELETE FROM dw.dim_customer;
    INSERT INTO dw.dim_customer
    SELECT customer_sk, customer_id, full_name, region, city, loyalty_tier,
           valid_from, valid_to, is_current
    FROM LH_Curated.silver.customers;
    INSERT INTO dw.dim_customer
    VALUES (-1, 'UNKNOWN', 'Unknown customer', 'Unknown', 'Unknown', 'Unknown',
            '1900-01-01', '9999-12-31', 1);

    DELETE FROM dw.dim_date;
    INSERT INTO dw.dim_date
    SELECT date_key, [date], [year], [quarter], [month], month_name, day_name, is_weekend
    FROM LH_Curated.gold.dim_date;

    DELETE FROM dw.fact_sales
    WHERE order_id IN (SELECT order_id FROM LH_Curated.silver.sales_orders
                       WHERE _ingest_date = @run_date);
    INSERT INTO dw.fact_sales
    SELECT o.order_id, CAST(CONVERT(CHAR(8), o.order_date, 112) AS INT),
           o.store_id, o.product_id, COALESCE(c.customer_sk, -1),
           o.channel, o.currency, o.promo_code, o.quantity,
           o.gross_amount, o.fx_rate_used, o.gross_amount_inr, @run_date
    FROM LH_Curated.silver.sales_orders o
    LEFT JOIN LH_Curated.silver.customers c
           ON c.customer_id = o.customer_id
          AND o.order_date BETWEEN c.valid_from AND c.valid_to
    WHERE o._ingest_date = @run_date;

    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH
END;
```

Read it top to bottom:
- **`@run_date`:** the one input, the day to load.
- **`BEGIN TRY` / `BEGIN TRANSACTION`:** everything that follows succeeds together or not at all. Power BI never sees a half-loaded star.
- **The four dimensions:** delete everything and insert fresh from Silver (and Gold for dates). They are small, so a full reload is simplest.
- **`LH_Curated.silver.stores`:** a **cross-database query**. The Warehouse reads the lakehouse table directly. No copy is needed.
- **Unknown member `-1`:** an extra customer row meaning "we don't know". An order with no matching customer still counts in totals, under Unknown.
- **Fact delete:** remove any fact rows for orders that Silver touched on this load date. Silver's MERGE stamps new, changed and late orders with that date, so this catches all of them.
- **Fact insert:** `CONVERT(CHAR(8), date, 112)` gives `20261201`, matching `date_key`. The `LEFT JOIN` with `BETWEEN` is the same point-in-time join as Step 64. `COALESCE(..., -1)` sends unmatched orders to Unknown.
- **`COMMIT`:** make it all visible at once.
- **`BEGIN CATCH`:** if anything fails, undo it all (`ROLLBACK`) and re-raise the error (`THROW`) so the caller knows it failed.

### Step 68: Load 7 days, and the two problems it showed

You ran `EXEC dw.usp_load_star '2026-12-01';` and so on to `'2026-12-07'`, one at a time in date order (parallel calls would conflict on the dimension tables). Two errors appeared first:
- **`Invalid object name 'LH_Curated.gold.dim_date'`.** The lakehouse's SQL endpoint had not yet noticed the new table Spark made. **Fix A:** refresh the endpoint's metadata, then check with `SELECT TOP 3 * FROM LH_Curated.gold.dim_date`.
- **"Transaction count after EXECUTE..."** The first version had no error handling, so a failure left a transaction open. **Fix B:** add the `TRY/CATCH` with `ROLLBACK` and `THROW` shown above.

**Results after the fixes:** `dim_store` 41, `dim_product` 200, `dim_customer` 3,502 + 1 unknown, `dim_date` 1,461. Fact rows per day: **4,957, 4,943, 4,957, 4,947, 4,949, 4,940, 4,946**.

### Step 69: Reconcile the Warehouse against Silver

```
SELECT (SELECT COUNT(*)        FROM dw.fact_sales)                        AS dw_rows,
       (SELECT COUNT(*)        FROM LH_Curated.silver.sales_orders)       AS silver_rows,
       (SELECT SUM(sales_inr)  FROM dw.fact_sales)                        AS dw_total,
       (SELECT SUM(gross_amount_inr) FROM LH_Curated.silver.sales_orders) AS silver_total,
       (SELECT COUNT(*) FROM dw.fact_sales WHERE customer_sk = -1)        AS unknown_customers;
```

Five small queries side by side: row counts in both places, rupee totals in both places, and how many orders fell to Unknown.

**Result:**

| dw_rows | silver_rows | dw_total | silver_total | unknown_customers |
| --- | --- | --- | --- | --- |
| 34,639 | 34,639 | 645,171,569.81 | 645,171,569.81 | 0 |

**Why this matters:** this is a **control**. It proves the Warehouse matches Silver before anyone builds a report. In Phase 6 the pipeline will run it automatically and fail if the numbers differ.

**In a real company:** reconciliation queries like this are how data teams earn finance's trust. When a CFO asks "how do you know the dashboard is right?", this is the answer.

### Step 70: Commit

Committed `Phase 4: Warehouse star schema with transactional load`. Next is Phase 5, real-time data with an Eventhouse. An Eventhouse uses capacity all the time, so you'll pause it after each session.

### Phase 4 in two sentences

Gold views answer specific questions with built-in quality rules, and the point-in-time join shows sales under the tier customers really had. The Warehouse star is loaded in one safe transaction and matches Silver exactly: 34,639 rows and ₹645,171,569.81.

## The real problems you hit, and what each one teaches

Every problem below really happened in your build. In an interview, a story like "this broke, here is how I found the cause, here is the fix" is worth more than any definition. Practise telling each one in three sentences.

| # | Step | What you saw | The real cause | The fix | The lesson |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.3 | GitHub tile greyed out | Tenant setting for GitHub sync was off | Turned on the setting as Fabric Administrator | Tenant features are controlled centrally by an admin |
| 2 | 0.3 | No Tenant settings in Admin portal | Your trial sat in someone else's tenant  | Moved to your own tenant and a work-style user | Check which tenant you are in before you build |
| 3 | 0.3 | "This username may be incorrect" | Brand-new user not ready yet | Waited, signed in via the Azure portal first | New accounts take minutes to spread |
| 4 | 0.3 | Empty branch list | Repo had no commits | Added a README | Fabric can't connect to an empty repo |
| 5 | 1.2 | `NameError` on Run all | Code cell sat above the parameter cell | Moved the parameter cell to the top | Parameters must come first |
| 6 | 1.2, 44 | Files missing in Explorer | Explorer view was out of date | Refresh, or list files with `os.walk` | When the screen and the code disagree, trust the code |
| 7 | 25 | `SP_Log_Success` failed, error 24556 | Three parallel `UPDATE`s on one table; conflicts are checked per table | Insert-only log plus a watermark view | Design control tables for running at the same time |
| 8 | 31 | FX copy failed, BadRequest | Instruction text pasted into the expression box | Pasted only the expression | Copy code with the copy button, nothing more |
| 9 | 33 | "not an ancestor" in the FX failure log | Red arrow not drawn | Drew the on-failure arrow | An activity can only read activities before it |
| 10 | 47 to 51 | HTTP 430, capacity limit | F4 fits about one Spark session; old sessions still running | One notebook at a time, Stop session, rerun from cell 2 | Capacity is a real limit; sharing sessions is the answer |
| 11 | 47 | "No default context found" | Notebook had no default lakehouse | `%%configure` cell with `defaultLakehouse` by name | Short table names resolve against the default lakehouse |
| 12 | 68 | `Invalid object name 'LH_Curated.gold.dim_date'` | SQL endpoint hadn't synced the new Spark table | Refreshed the endpoint's metadata | Spark and SQL see new tables at slightly different times |
| 13 | 68 | "Transaction count after EXECUTE..." | Procedure had no error handling | `TRY/CATCH` with `ROLLBACK` and `THROW` | Never leave a transaction open; never hide an error |

### Habits to keep on your F4 capacity
- Run one notebook session at a time. Click **Stop session** when you finish.
- If you get HTTP 430, check **Monitor** for anything still running, cancel it, wait a minute, and try again.
- First run of a notebook: **Run all**. Rerun while the session is alive: run from **cell 2** down, so `%%configure -f` doesn't ask for a second session.
- Close notebook tabs you're not using. An open tab can quietly restart its session.

### The five ideas that tie everything together

If you remember only five things from Phases 0 to 4, make it these:
- **Keep the raw copy.** Bronze is never changed, so any bug can be fixed by rebuilding from it.
- **Every job must be safe to rerun.** `replaceWhere`, MERGE and the SCD2 guard all exist so a second run gives the same result.
- **Never lose a row silently.** Bad rows go to quarantine with a reason; unknown customers go to member `-1`.
- **History matters for the business.** SCD2 plus a point-in-time join puts sales under the tier the customer really had.
- **Prove it, don't assume it.** Row counts, the C00057 check, and the final reconciliation are how you know the numbers are right.

## Test yourself

Answer each question out loud before you open the answer. If you can answer 12 of the 15, you are ready for Phase 5.
<details><summary>1. Why do you have Dev and Prod workspaces, and why is only Dev connected to Git?</summary>

A workspace is the unit of security and deployment, so breaking something in Dev can't harm Prod. Dev is where you change things, so it is saved in Git. Prod only receives tested changes through a deployment pipeline in Phase 9.

</details>

<details><summary>2. Why must the parameter cell be the first cell in a notebook?</summary>

A pipeline injects its values right after the parameter cell. Any code above it runs with the old values or fails with a `NameError`.

</details>

<details><summary>3. Why did you delete the shortcut instead of using it for Bronze?</summary>

Bronze must be a fixed record of what arrived. A shortcut shows whatever the source holds now, and the source can overwrite its files. A copy keeps the original.

</details>

<details><summary>4. What is a metadata-driven pipeline, and where is the metadata in your project?</summary>

A pipeline that reads what to load from a table instead of having it built in. Yours reads `ctl.ingestion_config`. Adding a source means adding a row, not editing the pipeline.

</details>

<details><summary>5. What caused error 24556, and why does a view fix it?</summary>

Three loop turns updated the same watermark table at once, and Fabric Warehouse checks conflicts per table. Inserts never conflict, so the log became insert-only and the watermark became a view that works out `MAX(run_date)` from the log.

</details>

<details><summary>6. Why copy files as Binary into `ingest_date=` folders?</summary>

Binary keeps the file byte for byte, so Bronze is an exact copy. The dated folder keeps each day apart, so one day can be replayed alone and Spark can read the date as a column.

</details>

<details><summary>7. Why did 5 and 6 December use a rate dated 4 December?</summary>

Markets close at weekends, so the API returns Friday's rate. You store both `rate_date` (what you asked for) and `api_date` (what the API gave) so finance can see exactly which rate was used.

</details>

<details><summary>8. Why was the store list loaded with a Dataflow and not a notebook?</summary>

It is small, rarely changes and is owned by the business. An analyst can maintain it in Power Query. Notebooks are for big or complex data.

</details>

<details><summary>9. Why does every Bronze column land as text?</summary>

So a bad value like `2026-13-45` can never fail the load. You keep the evidence in Bronze and handle it in Silver with `try_` functions and quarantine.

</details>

<details><summary>10. How do you prove a load is idempotent?</summary>

Run the same day twice and check the count doesn't change. Bronze orders stayed at 5,150, Silver orders stayed at 34,639 after rerunning 3 December, and the customers rerun was skipped.

</details>

<details><summary>11. In the SCD2 MERGE, why does a changed customer appear twice in the staged data?</summary>

The copy with `merge_key = customer_id` matches the current row and closes it. The copy with an empty key can never match, so it is inserted as the new current version. One MERGE does both, in one transaction.

</details>

<details><summary>12. Why do first versions of a customer start on 1900-01-01?</summary>

So a late order dated before the first load still finds a customer version in the point-in-time join, instead of dropping out.

</details>

<details><summary>13. What would go wrong if you reported sales by tier using `is_current`?</summary>

Promoted customers' old sales would move to their new tier. In your data Bronze was understated by about ₹24.6 million and Gold and Platinum overstated by about ₹20 million, though the total stayed the same.

</details>

<details><summary>14. Why does `usp_load_star` use one transaction with TRY/CATCH?</summary>

So Power BI never sees a half-loaded star. If anything fails, `ROLLBACK` undoes it all and `THROW` passes the error on so the caller knows.

</details>

<details><summary>15. What did the reconciliation prove, and what were the numbers?</summary>

That the Warehouse fact table matches Silver exactly: 34,639 rows in both, ₹645,171,569.81 in both, and 0 orders under the unknown customer.

</details>
