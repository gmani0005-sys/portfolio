# Part 2: Phases 5 to 10, step by step

[← Part 1: Phases 0 to 4](01-phases-0-to-4.md) · [Study guide home](README.md)

## Before you start

Part 1 ended with a reconciled star schema for one week of data. This part adds the live (hot) path, orchestration, the Power BI layer, governance, CI/CD and tuning. Step numbers continue from Part 1; the matching step of the original 10-phase plan is shown in brackets, such as (plan 5.4).

When the stream was first connected (Steps 71 to 76), the Eventhouse table took its columns from Fabric's sample bike data, which is why Step 77 rebuilds it. Steps 71 to 76 were: create the Eventhouse `EH_RetailPulse`, create the Eventstream `ES_Online_Orders` with a custom endpoint source, build the producer notebook, and connect the Eventhouse to the stream.

### Rules for the F4 trial
- **One Spark session at a time.** Before you run a notebook, open **Monitor** and check nothing is In progress. Click **Stop session** when you finish. An HTTP 430 error means the capacity is full.
- **Real-time items use capacity while they run.** An Eventhouse has no pause button; it is billed for the time it is active. Run the producer for 3 minutes when testing, not 15. At the end of each sitting, stop the producer and deactivate the Eventstream destinations in Live view. Keep the Eventhouse's minimum consumption set to none.
- **The connection string is a password.** Paste it only into the notebook, never into a message, ticket or screenshot. Put the placeholder back before you **Save** or commit.
- **Trial content is deleted when the trial ends.** Commit to Git and take your evidence screenshots as you go, not at the end.

## Step 73 (done, for reference): the REST order producer (plan 5.3)

`NB_90_Stream_Simulator` pretends to be the shop's website: it sends 5 to 20 online orders every second, and in every 10th minute it makes 25% of payments fail, so the alert in Step 85 has something to catch. You already ran it once. Keep this version; every later step that says run the producer means this notebook.

**Do:**
- Check **Monitor** shows no notebook In progress.
- Open `NB_90_Stream_Simulator`. It needs no lakehouse and no extra library.
- Make sure the cell holds this code. Paste your connection string between the quotes of `CONN_STR` only when you are about to run it.
- Set `DURATION_SECONDS = 180` for tests. Run the cell.
- When it prints `sent ... events`, put the placeholder back, **Save** and **Stop session**.

```
import json, random, time, uuid, hmac, hashlib, base64, urllib.parse
from datetime import datetime, timezone
import requests

CONN_STR = "<paste connection string-primary key here>"
DURATION_SECONDS = 180     # 3 minutes for tests; keep under 3600
CITIES = ["Delhi", "Chennai", "Mumbai", "Kolkata", "Bengaluru", "Pune", "Dubai", "Singapore"]

# --- read the parts of the connection string ---
parts = dict(p.split("=", 1) for p in CONN_STR.strip(";").split(";"))
host = parts["Endpoint"].replace("sb://", "").strip("/")
key_name, key, entity = parts["SharedAccessKeyName"], parts["SharedAccessKey"], parts["EntityPath"]
url = f"https://{host}/{entity}/messages"

def sas_token(valid_seconds=3600):
    resource = urllib.parse.quote_plus(f"https://{host}/{entity}")
    expiry = str(int(time.time() + valid_seconds))
    signature = base64.b64encode(hmac.new(key.encode(), f"{resource}\n{expiry}".encode(),
                                          hashlib.sha256).digest()).decode()
    return (f"SharedAccessSignature sr={resource}&sig={urllib.parse.quote_plus(signature)}"
            f"&se={expiry}&skn={key_name}")

headers = {"Authorization": sas_token(), "Content-Type": "application/vnd.microsoft.servicebus.json"}

sent, end = 0, time.time() + DURATION_SECONDS
while time.time() < end:
    degraded = (int(time.time()) // 60) % 10 == 7   # failure spike every 10th minute
    batch = []
    for _ in range(random.randint(5, 20)):
        evt = {
            "event_id": str(uuid.uuid4()),
            "event_time": datetime.now(timezone.utc).isoformat(),
            "order_id": f"W{uuid.uuid4().hex[:10].upper()}",
            "customer_id": f"C{random.randint(1, 3000):05d}",
            "product_id": f"P{random.randint(1, 200):04d}",
            "quantity": random.randint(1, 3),
            "amount_inr": round(random.uniform(150, 25000), 2),
            "payment_method": random.choice(["UPI", "Card", "NetBanking", "COD"]),
            "payment_status": "FAILED" if random.random() < (0.25 if degraded else 0.02) else "CAPTURED",
            "device": random.choice(["android", "ios", "web"]),
            "city": random.choice(CITIES),
        }
        batch.append({"Body": json.dumps(evt)})
    r = requests.post(url, headers=headers, data=json.dumps(batch), timeout=30)
    if r.status_code != 201:
        print("send failed:", r.status_code, r.text[:200])
        break
    sent += len(batch)
    time.sleep(1)
print(f"sent {sent} events")
```

**Why it works without `azure-eventhub`:** the custom endpoint speaks the Event Hubs protocol, which also accepts plain HTTPS. The code turns the key in your connection string into a **SAS token**, a signed pass valid for one hour, and POSTs each batch to the `/messages` address. A reply of **201** means the batch was accepted. `requests` is already built into Fabric, so nothing has to be installed.

**Why the duration stays under 3,600 seconds:** the token is made once and expires after an hour. A longer run would start failing with 401.

**Senior note:** in a real project the connection string never sits in a notebook. It lives in **Azure Key Vault** and the code reads it with `notebookutils.credentials.getSecret(...)`. In interviews you can say: when the SDK could not be installed, I sent events over the Event Hubs REST API with a SAS token.

**Checkpoint:** no `send failed` line, and the final line shows several thousand events for a 10-minute run (about 1,000 to 2,000 for 3 minutes).

## Step 77: Rebuild `OrdersRaw` with the order columns

The Get data wizard guessed the table's columns from the events it saw, and some of them were left-over bike events from the sample source you removed. So `OrdersRaw` has columns such as `BikepointID` and `No_Bikes`, and your order fields have nowhere to land. Here you define the table yourself, which is how production teams do it: the schema is decided on purpose, never guessed.

**Do:** open the `EH_RetailPulse` KQL database → the queryset (**Query with code** or **Explore your data**). Paste each command, put the cursor inside it, and click **Run** before pasting the next.
- Drop the wrong table. This also removes its mapping.

```
.drop table OrdersRaw ifexists
```

- Create the table with the 11 order columns.

```
.create table OrdersRaw (
    event_id: string, event_time: datetime, order_id: string, customer_id: string,
    product_id: string, quantity: int, amount_inr: real, payment_method: string,
    payment_status: string, device: string, city: string)
```

- Create the JSON mapping with the same name the connection already uses.

```
.create table OrdersRaw ingestion json mapping 'OrdersRaw_mapping' '[{"column":"event_id","Properties":{"Path":"$.event_id"}},{"column":"event_time","Properties":{"Path":"$.event_time"}},{"column":"order_id","Properties":{"Path":"$.order_id"}},{"column":"customer_id","Properties":{"Path":"$.customer_id"}},{"column":"product_id","Properties":{"Path":"$.product_id"}},{"column":"quantity","Properties":{"Path":"$.quantity"}},{"column":"amount_inr","Properties":{"Path":"$.amount_inr"}},{"column":"payment_method","Properties":{"Path":"$.payment_method"}},{"column":"payment_status","Properties":{"Path":"$.payment_status"}},{"column":"device","Properties":{"Path":"$.device"}},{"column":"city","Properties":{"Path":"$.city"}}]'
```

- Check the result.

```
OrdersRaw
| getschema
| project ColumnName, ColumnType
```

**Why:**
- Commands that start with a dot (`.drop`, `.create`, `.alter`) are **management commands**: they change the database. Queries without a dot only read.
- The **mapping** tells the Eventhouse which JSON field (`$.amount_inr`) goes into which column. Keeping the name `OrdersRaw_mapping` means the connection the wizard made keeps working without being rebuilt.
- Typed columns (`datetime`, `int`, `real`) let KQL do time windows and sums later without converting text every time.

**Checkpoint:** `getschema` lists 11 columns, from `event_id` to `city`, with `event_time` = datetime, `quantity` = int and `amount_inr` = real.

## Step 78: Send fresh orders and check they land

The connection only picks up events sent **after** the table exists, so the table starts empty.

**Do:**
- Run the producer for 3 minutes (Step 73).
- While it runs, in the queryset, run this every 30 seconds. The first rows can take 10 to 60 seconds.

```
OrdersRaw
| count
```

- When the producer finishes, look at real rows:

```
OrdersRaw
| take 10
```

- Put the placeholder back in the notebook, **Save** and **Stop session**.

**Why:** this proves the full path works end to end: notebook → Eventstream → Eventhouse, with every field in its own typed column.

**Checkpoint:** the count ends between about 1,000 and 2,000, and `take 10` shows `order_id`, `amount_inr` and `payment_status` filled in.

**If the count stays at 0:** the old connection may have broken when the table was dropped. Open the KQL database → **Get data** → **Eventstream** → **Existing table** `OrdersRaw` → workspace `RetailPulse-Dev`, Eventstream `ES_Online_Orders` → on the mapping screen choose the existing mapping `OrdersRaw_mapping` → **Finish**. Then run the producer again.

## Phase 5, continued: finish the hot path

By the end of Phase 5 live orders are copied to the Lakehouse too, enriched inside the Eventhouse within seconds, shown on a dashboard that refreshes every 30 seconds, and watched by an alert that emails you when payment failures spike.

### Step 79: Send the stream to the Lakehouse as well (plan 5.4)

**Do:**
- Open `ES_Online_Orders` → **Edit**.
- Ribbon → **Transform events** (or **Add operation**) → **Manage fields**. Connect it after the stream node. In its panel, remove `device` → **Save**.
- Ribbon → **Add destination** → **Lakehouse**. Connect it after the Manage fields node and fill in:
  - **Destination name:** `to_lakehouse`
  - **Workspace:** `RetailPulse-Dev`
  - **Lakehouse:** `LH_Bronze`
  - **Delta table:** new table `online_orders_stream`
  - **Input data format:** **Json**
  - **Advanced:** leave **Minimum rows** and **Maximum duration** as they are

- **Save** → **Publish**. Leave the Eventhouse destination as it is.
- Run the producer for 3 minutes.

**Why:** one stream, two readers. The Eventhouse answers "what happened in the last 5 minutes"; the Lakehouse copy feeds the batch world, so tomorrow's Silver run can check online orders against the live numbers. Manage fields shows you can trim data before it lands.

**F4 note:** the Lakehouse destination runs all the time and writes many small files. Deactivate it in Live view when you are not testing. After a test, select the destination → **Details** → **Optimize table in notebook** to merge the small files.

**Senior note:** the lighter alternative is **OneLake availability** on the Eventhouse table: it exposes the table as Delta in OneLake with no second destination. The trade-off is one fewer pipe versus full control over the Lakehouse copy. Also, a Lakehouse destination fixes its schema from the first event, so it is a poor fit for streams whose columns change.

**Checkpoint:** after about 2 minutes, `LH_Bronze` → **Tables** shows `online_orders_stream`, with no `device` column.

### Step 80: Enrich every new row with an update policy (plan 5.5)

**Do:** in the `EH_RetailPulse` queryset, run each command on its own.
- Create the enriched table.

```
.create-merge table OrdersEnriched (
    event_id:string, event_time:datetime, order_id:string, customer_id:string,
    product_id:string, quantity:int, amount_inr:real, payment_method:string,
    payment_status:string, city:string, is_failed:bool, ingested_at:datetime)
```

- Create the function that shapes raw rows into enriched rows.

```
.create-or-alter function with (docstring = "Type and enrich raw online orders") EnrichOrders() {
    OrdersRaw
    | project event_id = tostring(event_id),
              event_time = todatetime(event_time),
              order_id = tostring(order_id), customer_id = tostring(customer_id),
              product_id = tostring(product_id), quantity = toint(quantity),
              amount_inr = toreal(amount_inr), payment_method = tostring(payment_method),
              payment_status = tostring(payment_status), city = tostring(city),
              is_failed = tostring(payment_status) == "FAILED",
              ingested_at = now()
}
```

- Attach the function to the table as an update policy.

```
.alter table OrdersEnriched policy update
@'[{"IsEnabled": true, "Source": "OrdersRaw", "Query": "EnrichOrders()", "IsTransactional": false}]'
```

**Why:**
- An **update policy** works like a trigger: every time a batch lands in `OrdersRaw`, Fabric runs `EnrichOrders()` on just that batch and writes the result to `OrdersEnriched`. There is no schedule to manage.
- Raw plus enriched is Bronze plus Silver at streaming speed. If the function has a bug, the raw rows are untouched and you fix and replay.
- `is_failed` turns a text status into a true/false flag, so failure counts become a simple `countif(is_failed)`.

**Checkpoint:** the update policy only sees new rows. After the next producer run, `OrdersEnriched | count` grows along with `OrdersRaw`.

### Step 81: Keep per-minute totals with a materialized view (plan 5.5)

**Do:**

```
.create materialized-view with (backfill = true) OrdersPerMinute on table OrdersEnriched
{
    OrdersEnriched
    | summarize orders = count(), failed = countif(is_failed), revenue_inr = sum(amount_inr)
      by window = bin(event_time, 1m), payment_method
}
```

**Why:** a **materialized view** is an aggregate that Fabric keeps up to date as rows arrive. Dashboards then read a few thousand per-minute rows instead of millions of orders.

**Checkpoint:** `OrdersPerMinute | take 10` returns one row per minute per payment method.

### Step 82: Set how long each table keeps data (plan 5.5)

**Do:**

```
.alter-merge table OrdersRaw policy retention softdelete = 7d
```

```
.alter-merge table OrdersEnriched policy retention softdelete = 90d
```

**Why:** raw events are only needed for a replay, so 7 days is enough; enriched rows feed reports, so they stay 90 days. Storage cost follows value. Interviewers like this point.

### Step 83: Ask the live data questions (plan 5.5)

**Do:**
- Run the producer for **12 minutes** (`DURATION_SECONDS = 720`). The failure spike happens only in minutes ending in 7 (10:07, 10:17...), so the run must cover one.
- While it runs, try both queries.

```
// Failure rate in 5-minute windows, last hour
OrdersEnriched
| where event_time > ago(1h)
| summarize orders = count(), failed = countif(is_failed) by window = bin(event_time, 5m)
| extend failure_rate_pct = round(100.0 * failed / orders, 2)
| order by window desc
```

```
// Orders per minute by payment method, from the materialized view
OrdersPerMinute
| where window > ago(30m)
| summarize orders = sum(orders) by window, payment_method
| render timechart
```

**Why:** KQL reads top to bottom like a pipe: table → filter → group → calculate → sort. `bin(event_time, 5m)` puts each event into a 5-minute bucket. Learn `summarize ... by bin()`, `make-series`, `series_decompose_anomalies()` and `join kind=leftouter`; they cover most real-time interview questions.

**Checkpoint:** one 5-minute window shows a `failure_rate_pct` well above 5; the others sit near 2.

### Step 84: Build the Real-Time Dashboard (plan 5.6)

**Do:**
- `RetailPulse-Dev` → **+ New item** → **Real-Time Dashboard** → `RTD_Online_Ops`.
- **New data source** → **Eventhouse / KQL Database** → `EH_RetailPulse`.
- Add four tiles with **+ Add tile**. Paste the query, **Run**, choose the visual, **Apply changes**.

| Tile | Visual |
| --- | --- |
| Orders per minute | Line chart |
| Failure rate, last 5 min | Stat |
| Revenue by payment method | Bar chart |
| Top cities | Table |

Orders per minute:

```
OrdersPerMinute
| where window between (_startTime .. _endTime)
| summarize orders = sum(orders) by window
| order by window asc
```

Failure rate, last 5 min (keep the fixed `ago(5m)`; the alert in Step 85 reads this tile):

```
OrdersEnriched
| where event_time > ago(5m)
| summarize orders = count(), failed = countif(is_failed)
| extend failure_rate_pct = round(100.0 * failed / orders, 2)
| project failure_rate_pct
```

Revenue by payment method:

```
OrdersPerMinute
| where window between (_startTime .. _endTime)
| summarize revenue_inr = sum(revenue_inr) by payment_method
```

Top cities:

```
OrdersEnriched
| where event_time between (_startTime .. _endTime)
| summarize orders = count() by city
| top 8 by orders
```

- Set the dashboard's **Time range** parameter to **Last 1 hour**.
- **Manage** → **Auto refresh** → on, **30 seconds**. **Save**.

**Why:** an operations team needs a wall screen that is seconds old, not a Power BI report refreshed every hour. A Real-Time Dashboard runs KQL each time it refreshes. `_startTime` and `_endTime` are the dashboard's built-in time range parameter, so one dropdown changes three tiles.

**Checkpoint:** with the producer running, the line moves every 30 seconds.

### Step 85: Get an email when payment failures spike (plan 5.7)

**Do:**
- On the **Failure rate, last 5 min** tile, click **Set alert** (or **…** → **Set alert**).
- **Details:** name `High payment failures`.
- **Monitor:** every **5 minutes**.
- **Condition:** **On each event when** `failure_rate_pct` **is greater than** `5`.
- **Action:** **Send email**, to your own address.
- **Save location:** create a new Activator item `ACT_Payment_Failures` → **Create**.
- Run the producer for 12 minutes again.

**Why:** a dashboard only helps when someone is looking. **Activator** turns a number into an action: an email, a Teams message, or even running a pipeline to open an incident ticket.

**Senior note:** good alerts matter more than the tool. One failure out of two orders at midnight is 50%, which should not wake anyone. In a real design, alert only when there are enough orders (for example `orders > 20`) and the problem lasts, not on a single blip. The phrase to use in interviews is alert fatigue. Alerts cannot be set on table or time-chart tiles, which is why this tile is a Stat.

**Checkpoint:** an email arrives during the degraded minutes, and `ACT_Payment_Failures` shows the rule's activation history.

### Step 86: Close Phase 5 cleanly

**Do:**
- Put the producer's placeholder back → **Save** → **Stop session**.
- In `ES_Online_Orders` Live view, deactivate `to_lakehouse` (and the Eventhouse destination if you stop for the day).
- In `ACT_Payment_Failures`, **Stop** the rule so it does not keep querying.
- Workspace → **Source control** → select the changes → commit `Phase 5: real-time path`.
- Take screenshots for your portfolio: the Eventstream canvas, the dashboard and the alert email.

**Checkpoint:** Source control shows 0 changes, and **Monitor** shows nothing running.

## Phase 6: Run the whole batch path from one pipeline

By the end of Phase 6 one scheduled pipeline runs a full day, from ingestion to the star schema, in the right order. It checks its own numbers, emails you on failure, and can safely re-run any range of dates.

**Words to know:** a **parent pipeline** decides which day to run; a **child pipeline** knows how to process one day, and both the schedule and backfills reuse it. Arrows between activities mean on success (green), on failure (red), on completion (blue) or on skip (grey). The rule throughout: **fail loudly**. A pipeline that hides a failure is worse than one that stops.

**F4 change from the plan:** the plan runs some notebooks side by side. Your trial allows one Spark session at a time, so every notebook step below runs one after another. It is slower, but it will not fail with HTTP 430.

### Step 87: Create `NB_31_Refresh_Gold` (plan 6.1)

**Do:** + New item → Notebook → `NB_31_Refresh_Gold`. Give it the same `%%configure -f` first cell your other notebooks use, pointing at `LH_Curated`. In cell 2, set the language to **Spark SQL** and paste:

```
REFRESH MATERIALIZED LAKE VIEW gold.mlv_daily_store_sales;
REFRESH MATERIALIZED LAKE VIEW gold.mlv_sales_by_tier;
REFRESH MATERIALIZED LAKE VIEW gold.mlv_data_quality_daily;
```

Run it once by hand, then **Stop session**.

**Why:** the pipeline, not a timer, decides when Gold refreshes. Gold then never refreshes on half-written Silver.

### Step 88: Build the child pipeline `PL_Process_Day` (plan 6.1)

**Do:** + New item → Data pipeline → `PL_Process_Day`. Click the empty canvas → **Parameters** → add `run_date` (String). Add these activities and join them with green (on success) arrows in this order:

| # | Activity name (type) | Settings |
| --- | --- | --- |
| 1 | `EX_Ingest` (Invoke pipeline) | `PL_Ingest_Bronze`, pass `run_date`, **Wait on completion** on |
| 2 | `FE_Bronze` (ForEach) | Items `@createArray('orders','customers','products','fx')`, **Sequential** ticked |
| 2a | `NB_Bronze` (Notebook, inside 2) | `NB_10_Bronze_Load`; base parameters `source_name` = `@item()`, `run_date` = `@pipeline().parameters.run_date` |
| 3 | `NB_Reference` (Notebook) | `NB_20_Silver_Reference`, `run_date` |
| 4 | `NB_Customers` (Notebook) | `NB_21_Silver_Customers_SCD2`, `run_date` |
| 5 | `NB_Orders` (Notebook) | `NB_22_Silver_Orders`, `run_date` |
| 6 | `NB_Gold` (Notebook) | `NB_31_Refresh_Gold` |
| 7 | `W_Sync` (Wait) | 60 seconds |
| 8 | `SP_Load_Star` (Stored procedure) | Warehouse `WH_RetailPulse`, `dw.usp_load_star`, parameter `@run_date` |

On every Notebook activity, **General** tab → **Retry** = 1, **Retry interval** = 60 seconds.

**Why:**
- Each step needs the one before it: Silver orders need customers and products; Gold needs Silver; the star schema needs Gold.
- **Retry once** clears most Spark start-up failures, which are common on a small capacity.
- `W_Sync` gives the `LH_Curated` SQL analytics endpoint time to see new Spark data. You hit this lag in Phase 4: the Warehouse cannot read new rows until the endpoint's metadata catches up.

**Senior note:** on a paid capacity, products and customers would run in parallel to shorten the batch window. You can also turn on **High concurrency for pipelines** (Workspace settings → Data Engineering/Science) so notebooks share one session. That only works when the notebooks share the same default lakehouse and environment, which yours do not. The other option is one driver notebook calling `notebookutils.notebook.runMultiple()`. Be ready to argue canvas versus code.

**Checkpoint:** generate source files for `2026-12-08` with `NB_00_Generate_Source_Data` (`start_date = 2026-12-08`, `days = 1`), then run `PL_Process_Day` with `run_date = 2026-12-08`. Every activity turns green.

### Step 89: Stop the pipeline when the numbers disagree (plan 6.1)

**Do:**
- After `SP_Load_Star`, add a **Script** activity `SC_Reconcile` → connection `WH_RetailPulse` → type **Query**:

```
SELECT CAST(ABS((SELECT SUM(sales_inr) FROM dw.fact_sales)
              - (SELECT SUM(gross_amount_inr) FROM LH_Curated.silver.sales_orders)) AS DECIMAL(18,2)) AS diff;
```

- After it, an **If condition** `IF_Mismatch` with this expression:

```
@greater(float(activity('SC_Reconcile').output.resultSets[0].rows[0].diff), 1)
```

- In its **True** branch, add a **Fail** activity. Error code `RECON_001`, message:

```
@concat('Reconciliation failed for ', pipeline().parameters.run_date, ': diff = ', string(activity('SC_Reconcile').output.resultSets[0].rows[0].diff))
```

**Why:** reconciliation is a control, not decoration. It proves Silver and the Warehouse agree before anyone sees a report. Allowing a difference of up to 1 rupee absorbs rounding.

**Checkpoint:** a normal run ends green. To test the failure, temporarily change `> 1` to `> -1`, run, see the red Fail with your message, then change it back.

### Step 90: Warn when too many orders are rejected (plan 6.2)

**Do:** after `NB_Orders`, add an **If condition** `IF_High_Rejects` (on success):

```
@greater(mul(int(json(activity('NB_Orders').output.result.exitValue).quarantined), 100), mul(int(json(activity('NB_Orders').output.result.exitValue).good), 5))
```

In its **True** branch add an **Office 365 Outlook** activity (sign in with your account) that sends: `More than 5% of orders were quarantined on @{pipeline().parameters.run_date}`. Do **not** add a Fail here.

First open `NB_22_Silver_Orders` and check the keys in its `notebookutils.notebook.exit(...)` JSON. If they are not `good` and `quarantined`, change the expression to match.

**Why:** the pipeline now reacts to the data, not just to success or failure. A high reject rate is a warning for the business; a reconciliation gap is a stop. Choosing warn or stop is a senior judgement call.

### Step 91: The master pipeline and its daily schedule (plan 6.3)

**Do:** create `PL_Master_Daily` with a parameter `run_date` (String, empty default) and a variable `v_run_date`.
- **Set variable** `SV_Run_Date`, value:

```
@if(empty(pipeline().parameters.run_date), formatDateTime(addDays(convertFromUtc(utcNow(), 'India Standard Time'), -1), 'yyyy-MM-dd'), pipeline().parameters.run_date)
```

- **Notebook** `NB_Generate` → `NB_00_Generate_Source_Data`, `start_date` = `@variables('v_run_date')`, `days` = 1. This pretends the source system dropped its daily files; a real project would not have it.
- **Invoke pipeline** `EX_Process_Day` → `PL_Process_Day`, `run_date` = `@variables('v_run_date')`, **Wait on completion** on.
- On the **red** arrow from `EX_Process_Day`: an **Office 365 Outlook** activity emailing you `@{pipeline().Pipeline} failed for @{variables('v_run_date')}. Run id @{pipeline().RunId}`, then a **Fail** activity after it.
- **Home** → **Schedule** → on, **Daily**, **06:00**, time zone **(UTC+05:30) Chennai, Kolkata, Mumbai, New Delhi** → **Apply**.

**Why:** the date is worked out once, in the master, and passed down, so every step processes the same day even if the run crosses midnight. Leaving `run_date` empty means "yesterday in IST"; filling it lets you rerun any day with the same pipeline.

**Senior note:** without the final Fail, the failure branch succeeds and the master shows green. Monitoring, deployment checks and your manager would all think everything is fine.

**F4 note:** the 06:00 run uses capacity every day. Turn the schedule off on days you are not working on the project.

### Step 92: A backfill pipeline (plan 6.4)

**Do:** create `PL_Backfill` with parameters `start_date` and `end_date` (String). Add a **ForEach** with **Sequential** ticked and Items:

```
@range(0, add(div(sub(ticks(pipeline().parameters.end_date), ticks(pipeline().parameters.start_date)), 864000000000), 1))
```

Inside it, an **Invoke pipeline** of `PL_Process_Day` with `run_date`:

```
@formatDateTime(addDays(pipeline().parameters.start_date, item()), 'yyyy-MM-dd')
```

**Why:** ticks are 100-nanosecond units, and 864,000,000,000 ticks is one day, so the range becomes 0, 1, 2 … days. **Sequential** is required: SCD2 customers must be processed in date order, which is what the date guard in `NB_21` protects.

**Checkpoint:** generate files for `2026-12-09` to `2026-12-11`, then run `PL_Backfill` for that range. Three child runs finish one after another, and `ctl.watermark` ends at `2026-12-11`.

### Step 93: Prove a rerun changes nothing (plan 6.5)

**Do:** in the Warehouse run `SELECT SUM(sales_inr) FROM dw.fact_sales;` and note the result. Run `PL_Process_Day` for `2026-12-05` again. Run the sum again.

**Why:** **idempotency** means running the same day twice gives the same result. It is the single most important property of a production pipeline, and you can now show it.

**Checkpoint:** the total is identical, the SCD2 history is unchanged (the guard skipped it), and `ctl.pipeline_run_log` shows the extra run. Commit: `Phase 6: orchestration`.

## Phase 7: Direct Lake semantic model, report and row-level security

By the end of Phase 7 a Direct Lake semantic model sits on your Warehouse star schema, with tested DAX measures, regional security and a refresh that the pipeline controls. Power BI is your home ground, so these steps focus on what is different in Fabric.

**Words to know:**
- **Direct Lake** reads the Delta files in OneLake straight into the Power BI engine when a visual needs them. It is about as fast as Import, with no import refresh copying data.
- **Framing** is a Direct Lake "refresh": it only points the model at the newest Delta version. Nothing is copied, so it takes seconds.
- **Two flavours:** Direct Lake on the **SQL endpoint** (built from a Warehouse) can fall back to slower DirectQuery when it meets a SQL view or SQL-level security. Direct Lake on **OneLake** reads Delta tables directly and never falls back. Interviewers ask about this.

### Step 94: Create the semantic model (plan 7.1)

**Do:**
- Open `WH_RetailPulse` → ribbon **New semantic model** → name `SM_RetailPulse` → tick `dw.fact_sales`, `dw.dim_date`, `dw.dim_store`, `dw.dim_product`, `dw.dim_customer` → **Confirm**.
- Open the model → **Open data model** (edit mode). Create these relationships, all many-to-one, single direction:

| From (many) | To (one) |
| --- | --- |
| `fact_sales[date_key]` | `dim_date[date_key]` |
| `fact_sales[store_id]` | `dim_store[store_id]` |
| `fact_sales[product_id]` | `dim_product[product_id]` |
| `fact_sales[customer_sk]` | `dim_customer[customer_sk]` |
- Mark `dim_date` as the date table (column `date`). Hide the key columns and the numeric fact columns that measures will replace.

**Why:** a clean star with single-direction relationships gives predictable filters and the fastest DAX. Hiding raw columns pushes report builders to the governed measures.

**Senior note:** customers join on `customer_sk`, not `customer_id`. That is what makes the loyalty-tier slicer show the tier the customer had when they bought. Joining on `customer_id` would make the relationship many-to-many and lose the history you built with SCD2.

### Step 95: Add the core measures (plan 7.2)

**Do:** create a table `_Measures` (Enter data, one empty column, then hide the column) and add:

```
Sales INR = SUM ( fact_sales[sales_inr] )

Orders = DISTINCTCOUNT ( fact_sales[order_id] )

Units = SUM ( fact_sales[quantity] )

Avg Order Value = DIVIDE ( [Sales INR], [Orders] )

Sales MTD = TOTALMTD ( [Sales INR], dim_date[date] )

Sales 7D Avg =
AVERAGEX (
    DATESINPERIOD ( dim_date[date], MAX ( dim_date[date] ), -7, DAY ),
    [Sales INR]
)

Online Share % =
DIVIDE ( CALCULATE ( [Sales INR], fact_sales[channel] = "Online" ), [Sales INR] )

USD Sales Share % =
DIVIDE ( CALCULATE ( [Sales INR], fact_sales[currency] = "USD" ), [Sales INR] )

Unmatched Customer Sales =
CALCULATE ( [Sales INR], dim_customer[customer_sk] = -1 )
```

**Why:** `Unmatched Customer Sales` is a data-quality check inside the business model. If it is ever above zero, the report tells you before a user does.

### Step 96: Row-level security by region (plan 7.3)

> **In this repository:** the public copy of `SM_RetailPulse` ships without its row-level security roles. This step is kept so you can learn how they are added.

**Do:**
- In the model, **Manage roles** → new role `Regional Manager` → table `dim_store` → DAX filter:

```
[region_manager_email] = USERPRINCIPALNAME ()
```

- Add a second role `All Regions` with no filter, for leadership.
- Test: **View as** → role `Regional Manager` + **Other user** `south.manager@pulsemart.test`. Only South stores and their sales appear.

**Why:** one model serves every region. Security travels with the data, not with copies of reports.

**Senior notes:**
- Define RLS in the model. SQL security in the Warehouse would push Direct Lake on the SQL endpoint into DirectQuery and lose its speed.
- Map roles to Entra **groups**, never to individual people. Joiners and leavers are then handled by IT, not by you editing the model. You set this up in Phase 8.

### Step 97: Build the report (plan 7.4)

**Do:** from the model, **Create new report** → save as `RPT_Sales_Performance` with three pages:

| Page | Visuals | Question it answers |
| --- | --- | --- |
| Executive overview | Cards for Sales INR, Orders, Avg Order Value, Online Share %; Sales 7D Avg line; sales by region bar | Are we on track this month? |
| Store performance | Matrix region → store with Sales, Units, AOV; category slicer | Which stores and categories lead or lag? |
| Customer tiers | Sales by `dim_customer[loyalty_tier]` over `dim_date[date]`; Unmatched Customer Sales card | Does moving customers up a tier grow their spend? |

**Checkpoint:** filter to 3 December and confirm the Sales INR card equals `SELECT SUM(sales_inr) FROM dw.fact_sales WHERE date_key = 20261203;` in the Warehouse.

### Step 98: Let the pipeline decide when the model refreshes (plan 7.5)

**Do:**
- Semantic model **Settings** → **Refresh** → turn off **Keep your Direct Lake data up to date**.
- In `PL_Process_Day`, after `IF_Mismatch` (on success), add a **Semantic model refresh** activity → workspace `RetailPulse-Dev` → model `SM_RetailPulse`.

**Why:** with automatic framing, the model could pick up a new Delta version halfway through your load. Refreshing from the pipeline means users only ever see numbers that passed reconciliation.

**Senior note:** to spot DirectQuery fallback, open the report with **Performance analyzer** on and look for DirectQuery queries. Fallback usually means a SQL view, SQL security, or a table bigger than the capacity allows.

**Checkpoint:** after a pipeline run, the model's refresh history shows a refresh of a few seconds started by the pipeline. Commit: `Phase 7: semantic model and report`.

## Phase 8: Governance and security

By the end of Phase 8 each kind of user sees exactly what they should, customer names are masked, items are described and endorsed, and you can trace any report number back to its source file.

### Step 99: Create test users and groups (plan 8.1)

**Do:** in the Microsoft Entra admin center for your own tenant, create two users, `analyst@` and `south.manager@` on your `onmicrosoft.com` domain, and three security groups:

| Group | Members | Purpose |
| --- | --- | --- |
| `grp-retailpulse-engineers` | you | build and run everything in Dev |
| `grp-retailpulse-analysts` | `analyst@` | query Silver and Gold, build reports |
| `grp-retailpulse-south` | `south.manager@` | read the report, South region only |

Then edit `DF_Store_Master` so the South region's manager email is the real `south.manager@` address, publish it, and rerun `PL_Master_Daily` for one day.

**Why:** you cannot prove security works while signed in as an admin. Testing as real low-privilege users is what auditors expect, and the RLS rule from Step 96 now matches a real sign-in.

### Step 100: Give each group the smallest workspace role it needs (plan 8.2)

**Do:** workspace → **Manage access**:

| Workspace | Engineers | Analysts | Regional managers |
| --- | --- | --- | --- |
| `RetailPulse-Dev` | Member | Contributor | none |
| `RetailPulse-Prod` | Contributor (Admin for one lead) | Viewer | none; they get the report through an app or sharing |

**Why:** **Admin** manages access, **Member** can also share, **Contributor** can create and edit, **Viewer** can only read. Regional managers get no workspace role; RLS filters what they see in the shared report.

**Senior note:** a Viewer still sees every item in the workspace. To let analysts read Gold but not Bronze, you need item permissions and OneLake security (Step 102), or a separate workspace. This is a classic design question.

### Step 101: Warehouse permissions and masking (plan 8.3)

**Do:** in `WH_RetailPulse`, run:

```
-- Analysts can read the star schema, never the control tables
GRANT SELECT ON SCHEMA::dw TO [grp-retailpulse-analysts];
DENY  SELECT ON SCHEMA::ctl TO [grp-retailpulse-analysts];

-- Mask customer names for anyone without UNMASK
ALTER TABLE dw.dim_customer
ALTER COLUMN full_name ADD MASKED WITH (FUNCTION = 'partial(2, "xxxx", 0)');
```

Share the Warehouse with the analysts group (**Share** → **Read data using SQL**). Sign in as `analyst@` in a private browser window and test.

**Why:** T-SQL `GRANT` and `DENY` give schema-, table- and column-level control that workspace roles cannot. **Masking** hides personal data from casual queries without changing what is stored.

**Senior note:** masking is a convenience, not encryption; a determined user can guess values with filters. For real protection, add column-level security or keep personal data out of Gold, as you already did with email.

**Checkpoint:** as `analyst@`, `SELECT TOP 5 full_name FROM dw.dim_customer;` returns masked names, and `SELECT * FROM ctl.pipeline_run_log;` is denied.

### Step 102: OneLake security on the Bronze lakehouse (plan 8.4)

**Do:** open `LH_Bronze` → **Manage OneLake security** (data access roles). Create a role `Bronze_Engineers_Only` that gives `grp-retailpulse-engineers` read access to all tables and files. Make sure the default reader role does not include the analysts.

**Why:** OneLake security travels with the data. The same rule applies whether someone reads with Spark, the SQL endpoint or a shortcut from another workspace. Raw files hold customer emails, so only engineers should read them.

### Step 103: Descriptions, endorsement and lineage (plan 8.5)

**Do:**
- Give every item a one-line description (**Settings** → **About**). For example, `SM_RetailPulse`: Certified sales model. Grain: order line. Refreshed daily 06:00 IST after reconciliation.
- **Endorse** `SM_RetailPulse` as **Promoted**. (Certified needs an admin-approved certifier in a real tenant.)
- If your tenant has sensitivity labels, apply **Confidential** to `LH_Bronze` and the model.
- Workspace → **Lineage view**. Follow `RPT_Sales_Performance` back through the model, Warehouse, `LH_Curated`, notebooks, `LH_Bronze` and `LH_Source`.
- On `LH_Curated`, open **Impact analysis**: it lists everything that breaks if you change it.

**Why:** in a large company people find data through the OneLake catalog. Descriptions and endorsement tell them which dataset to trust; lineage and impact analysis tell you what a change will break before you make it.

**Checkpoint:** as `south.manager@` you open the shared report and see only South. As `analyst@` you can query `dw` but not `ctl`, and names are masked. Commit: `Phase 8: governance`.

## Phase 9: CI/CD and environment promotion

By the end of Phase 9 a change goes from your own feature workspace, through a pull request on GitHub, into Dev, and then into Prod with one click, and Prod uses its own settings.

### Step 104: Commit everything and branch out (plan 9.1)

**Do:**
- In `RetailPulse-Dev`, open **Source control** and commit everything still listed under Changes, with the message `Phases 5-8 complete`.
- In **Source control**, choose **Branch out to another workspace**. Name the branch `feature/aov-measure` and the new workspace `RetailPulse-Dev-Feature`, on the same F4 capacity.
- In the new workspace, add one measure to `SM_RetailPulse`: `AOV ``LY = CALCULATE ( [Avg Order Value], SAMEPERIODLASTYEAR ( dim_date[date] ) )`. It shows last year's average order value beside this year's. Commit it.
- On GitHub (`fabric-retailpulse`), open a **pull request** from `feature/aov-measure` into `main`. Look at the diff: the model is stored as TMDL text, so you see exactly the measure you added. Merge it.
- Back in `RetailPulse-Dev` → **Source control** → **Updates** → **Update all**.
- Delete `RetailPulse-Dev-Feature` when you are done, so it does not hold items on your capacity.

**Why:** this is how a team works without overwriting each other. Each person builds in their own workspace on their own branch, and a reviewer reads the change before it reaches the shared Dev workspace.

**Watch out:** the branched-out workspace starts with **empty** lakehouses and warehouse. Git stores item definitions, not data. That is normal; test there with a small backfill only if you need data.

### Step 105: Move settings into a variable library (plan 9.2)

**Do:**
- In `RetailPulse-Dev`, **+ New item** → **Variable library** → name it `VL_RetailPulse`.
- Add two variables: `alert_email` (String, your own email) and `reject_threshold_pct` (Integer, 2).
- Add a second **value set** named `Prod` with a different `alert_email` (any test inbox of yours) and the same threshold. Save.
- Open `PL_Process_Day` → click an empty part of the canvas → the **Library variables** tab → **+ New** → pick `VL_RetailPulse` and `reject_threshold_pct`.
- In `IF_High_Rejects`, replace the hard-coded 2 with **Add dynamic content** → **Functions** → **…** → **Library variables** → `reject_threshold_pct`. Do the same for the email address in the Outlook activity with `alert_email`.
- Save, run once, commit.

**Why:** a hard-coded email or threshold means editing items by hand after every deployment, which people forget. With a variable library, Dev and Prod use the same pipeline and each stage just picks its own value set.

### Step 106: Deployment pipeline Dev → Prod (plan 9.3)

**Do:**
- **Workspaces** → **Deployment pipelines** → **+ New pipeline** → `DP_RetailPulse`, with two stages, **Development** and **Production**.
- Assign `RetailPulse-Dev` to Development and `RetailPulse-Prod` to Production.
- Compare the stages, then **Deploy** all items to Production.
- In `RetailPulse-Prod`, open `VL_RetailPulse` and set **Prod** as the active value set.
- Check that items in Prod point to Prod's own lakehouses and warehouse. Where a notebook's `%%configure` cell still names a Dev lakehouse, change it to the Prod one (or use deployment rules if your item type offers them).
- In Prod, run `PL_Backfill` for 7 days, then turn on the `PL_Master_Daily` schedule there and **turn it off in Dev**.

**Why:** Dev is where you change things; Prod is what people trust. Deploying from a pipeline means Prod only ever gets tested items, and the compare view shows what is different before you press Deploy.

**F4 tip:** only one schedule should run at a time on your capacity. With Prod scheduled, run Dev by hand only when you test.

**Senior note:** for code-first teams, the open-source `fabric-cicd` Python library deploys from Git in Azure DevOps or GitHub Actions instead of deployment pipelines. Know both exist; this guide uses the built-in one.

**Checkpoint:** the AOV measure exists in Prod, Prod's pipeline emails the Prod address, and Prod's numbers reconcile for 7 days. Commit: `Phase 9: CI/CD`.

## Phase 10: Scale, monitoring and performance

By the end of Phase 10 you can say how long each part of the pipeline takes, what it costs in capacity, and what you changed to make it faster. This is the phase that turns a project into an interview story.

### Step 107: Make the data bigger (plan 10.1)

**Do:** in `NB_00_Generate_Source`, raise the order count and regenerate. The plan says 200,000 orders; **on your F4 trial start with 50,000**, run `PL_Backfill` for 30 days, and go higher only if the runs finish comfortably.

Write down, for a baseline: each notebook's duration, the total `PL_Master_Daily` time, and the report's slowest visual (Step 108 shows where to find these).

**Why:** problems like small files, slow joins and a heavy model only show at volume. You need a "before" number to prove an "after" improvement.

**Watch out:** F4 is small. If a run fails with **HTTP 430**, the capacity is busy: wait for other sessions to stop and run again, one notebook at a time.

### Step 108: Look at where the time goes (plan 10.2)

**Do:**
- **Monitor** (left rail) shows every pipeline, notebook and refresh run. Open the slowest notebook run → **Spark application** → the **Spark UI** to see which stage took longest.
- Install the **Microsoft Fabric Capacity Metrics** app and open it for your trial capacity. Look at which items used the most capacity units (CU), and whether you hit throttling.
- In `WH_RetailPulse`, see the slowest queries:

```
SELECT TOP 10
    start_time,
    total_elapsed_time_ms,
    row_count,
    command
FROM queryinsights.exec_requests_history
ORDER BY total_elapsed_time_ms DESC;
```

- Optional: turn on **workspace monitoring** (workspace settings → Monitoring) to collect logs into a KQL database you can query.

**Why:** never guess what is slow. These four tools tell you which item, which step and which query uses the time and the capacity.

### Step 109: Tune the Delta tables (plan 10.3)

**Do:** in a notebook attached to `LH_Curated`, check a big table, compact it and clean old files:

```
%%sql
DESCRIBE DETAIL silver.sales_orders;      -- look at numFiles and sizeInBytes
DESCRIBE HISTORY silver.sales_orders;     -- every write, merge and optimize

OPTIMIZE silver.sales_orders ZORDER BY (order_date, store_id);
VACUUM silver.sales_orders RETAIN 168 HOURS;

ALTER TABLE gold.dim_date SET TBLPROPERTIES ('delta.parquet.vorder.enabled' = 'true');
```

Run `DESCRIBE DETAIL` again and compare `numFiles`. Then, in your Spark environment, turn on the **native execution engine** (`ENV_RetailPulse` → **Acceleration**), publish, and rerun one notebook to compare its time with the baseline.

**Why:**
- **OPTIMIZE** joins many small files into fewer big ones, so reads open fewer files.
- **ZORDER** keeps rows with similar dates and stores together, so filters skip more data.
- **VACUUM** deletes files older than the retention window. Keep 7 days (168 hours) so time travel still works for a week.
- **V-Order** is a Fabric write layout that makes Direct Lake and the SQL endpoint read faster.
- The **native execution engine** runs Spark SQL in faster native code with no change to your notebooks.

**Checkpoint:** `numFiles` went down, and you have before and after times for at least one notebook.

### Step 110: Know which compute to use (plan 10.4)

| Job | Best choice in Fabric | Why |
| --- | --- | --- |
| Big transformations, merges, Python | Notebook (Spark) | scales out, full Delta control |
| Star schema loads, T-SQL logic | Warehouse | T-SQL, transactions, `GRANT`/`DENY` |
| Simple copies from a source | Copy activity / copy job | no code, cheapest to run |
| Small, low-code cleanup | Dataflow Gen2 | easy for analysts, but uses more CU |
| Streaming and fresh-in-seconds queries | Eventhouse + KQL | made for time-series events |
| Reports | Direct Lake semantic model | no import copy, fast at scale |

**Why:** interviewers often ask "why a notebook and not a dataflow here?". This table is your answer for RetailPulse.

### Step 111: Habits that keep a trial cheap (plan 10.5)

**Do:** before you close for the day:
- Stop every notebook session (**Stop session**) and anything left running in **Monitor**.
- Turn off schedules you do not need (Dev's `PL_Master_Daily`).
- Deactivate the Eventstream destinations and stop the Activator rule when you are not testing streaming.
- Remember Eventhouse has no pause button: it is billed while active and goes idle when nothing queries or ingests. Keep its **minimum consumption** at none.

**Why:** a trial is free but has a fixed size; on a paid capacity the same habits save real money. When the trial ends, its content is deleted, so keep everything committed to Git.

**Checkpoint:** you have a short before/after table (data size, run times, files, CU) ready for your portfolio. Commit: `Phase 10: performance`.

## Finish line: interview prep and next steps

What was actually built, and what was left out, is listed in the [study guide home](README.md#what-was-built-and-what-was-left-out).

### Interview questions this project prepares you for

| Question | Where you proved it |
| --- | --- |
| How do you make a pipeline idempotent? | replaceWhere, MERGE with hash, watermark only moves forward (Phases 2, 3, Step 93) |
| Explain SCD Type 2 in Delta. | Staged-union MERGE, deterministic `customer_sk` (Phase 3) |
| How do you handle late-arriving data? | Key on `order_id`, Gold by `order_date` |
| How do you handle schema drift? | Strings + mergeSchema in Bronze, explicit DDL in Silver (Phase 3) |
| What happens to bad records? | Named DQ rules, quarantine table, reject-rate warning (Step 90) |
| Lakehouse or Warehouse? | Spark-first vs T-SQL-first, transactions, who consumes it (Phase 4, Step 110) |
| Direct Lake vs Import vs DirectQuery? Fallback? | SQL endpoint vs OneLake flavours, causes of fallback (Phase 7) |
| How do you secure data for different personas? | Workspace roles, T-SQL grants, masking, OneLake security, RLS (Phase 8) |
| How do you promote changes to production? | Branch out, PR, deployment pipeline, variable library, fabric-cicd (Phase 9) |
| How did you size the capacity? | Capacity Metrics, smoothing, throttling, HTTP 430 on F4 (Phase 10) |
| A Delta table is getting slower. What do you check? | File count, OPTIMIZE, Z-order, V-Order (Step 109) |
| Batch or streaming for this requirement? | Hot path in Eventhouse, cold path in the medallion layers (Phase 5) |

### Stretch goals, once the checklist is done
- Replace the customer CSV with **database mirroring** from an Azure SQL Database, and compare it with your file-based SCD2.
- Write a **Spark Structured Streaming** notebook that reads the stream and MERGEs online orders into Silver every minute.
- Add **unit tests** for the `NB_01_Common` functions using small DataFrames.
- Build a **data agent** over the Warehouse so business users can ask questions in plain language (needs a paid capacity, not the trial).

## Troubleshooting: problems you already hit, and ones to expect

| What you saw | What it means | What to do |
| --- | --- | --- |
| `ModuleNotFoundError: azure.eventhub`, and installing it timed out or failed (PyPI and conda-forge) | Your Spark session could not download the library | Use the REST producer in Step 73. It needs only `requests`, which is already installed. |
| Eventstream destination shows a warning, missing configuration, in both Edit and Live mode | The Eventhouse destination did not save its table and mapping | Delete that destination. Connect from the KQL database instead: **Get data** → **Eventstream** → pick the stream → table `OrdersRaw`, mapping `OrdersRaw_mapping`. |
| `OrdersRaw` has bike columns (`BikepointID`, `Street`, `No_Bikes`) | The table took its schema from the Bicycles sample data | Rebuild the table and mapping with the commands in Step 77, then send fresh orders (Step 78). |
| `OrdersRaw \| count` returns 0 right after connecting | Only events that arrive after the connection are ingested | Run the producer again for 3 minutes, then count. |
| Producer prints 401 | The SAS token is wrong or older than one hour | Copy **Connection string-primary key** again and rerun the cell; the token is rebuilt each run. |
| Producer prints 404 | The entity name or host is wrong | Paste the whole connection string; it must contain `EntityPath=`. |
| Notebook fails with **HTTP 430** | Your F4 capacity is already busy with another Spark session | Stop other sessions (**Monitor** → running items), then rerun. Run notebooks one at a time. |
| A new column in the stream never reaches `online_orders_stream` | The Lakehouse destination fixes its schema from the first records | Remove the destination, drop the Delta table, and add the destination again. |
| A new Spark table is missing in the Warehouse or the SQL endpoint | The SQL endpoint has not refreshed its metadata yet | Open the lakehouse SQL endpoint and refresh, or wait about a minute (that is why `PL_Process_Day` has the `W_Sync` wait). |
| Report visuals slow or showing DirectQuery | The Direct Lake model fell back | Check that the model uses tables, not views, and that RLS is defined in the model (Phase 7). |
| Activator option is greyed out on a tile | Activator alerts cannot be set on Table, map and some other visual types | Use a line, bar or Stat visual for the alert tile (Step 85). |

### Sources

Fabric screens and limits in this guide were checked against Microsoft Learn on 12 Dec 2026. Fabric changes every month; when a menu differs from this guide, check the current page.
- Add a Lakehouse destination to an eventstream: https://learn.microsoft.com/fabric/real-time-intelligence/event-streams/add-destination-lakehouse
- Create Activator alerts from a Real-Time Dashboard: https://learn.microsoft.com/fabric/real-time-intelligence/data-activator/activator-get-data-real-time-dashboard
- Variable libraries in pipelines: https://learn.microsoft.com/fabric/data-factory/variable-library-integration-with-data-pipelines
- Eventhouse and KQL database consumption: https://learn.microsoft.com/fabric/real-time-intelligence/kql-database-consumption
