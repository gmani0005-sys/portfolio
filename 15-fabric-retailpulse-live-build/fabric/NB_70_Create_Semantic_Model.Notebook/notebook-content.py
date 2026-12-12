# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

# Build SM_RetailPulse: Direct Lake model on WH_RetailPulse star schema, via Fabric REST
import json, base64, time, uuid
import sempy.fabric as fabric
WS = "431566e6-9108-4966-8063-e7fd251007da"
WH = "fa0efb10-7784-4ff0-a889-b21056f71dac"
EP = "dhdg7dnmmequxifuq2pdn2zqzy-4ztbkqyisftetadd476skeah3i.datawarehouse.fabric.microsoft.com"
NAME = "SM_RetailPulse"
base = f"abfss://{WS}@onelake.dfs.fabric.microsoft.com/{WH}/Tables/dw/"
tables = ["fact_sales", "dim_date", "dim_store", "dim_product", "dim_customer"]
def dtype(t):
    if t.startswith("decimal"): return "decimal"
    return {"string":"string","int":"int64","bigint":"int64","smallint":"int64","tinyint":"int64","double":"double","float":"double","date":"dateTime","timestamp":"dateTime","timestamp_ntz":"dateTime","boolean":"boolean"}.get(t, "string")
schema = {t: spark.read.format("delta").load(base + t).dtypes for t in tables}
for t in tables: print(t, schema[t])
cols = {t: [c for c, _ in schema[t]] for t in tables}
keys = {"fact_sales": ["date_key","store_id","product_id","customer_sk","customer_id","sales_inr","quantity"], "dim_date": ["date_key"], "dim_store": ["store_id"], "dim_product": ["product_id"], "dim_customer": ["customer_sk"]}
measures = [
 ("Sales INR", "SUM ( fact_sales[sales_inr] )", ["sales_inr"]),
 ("Orders", "DISTINCTCOUNT ( fact_sales[order_id] )", ["order_id"]),
 ("Units", "SUM ( fact_sales[quantity] )", ["quantity"]),
 ("Avg Order Value", "DIVIDE ( [Sales INR], [Orders] )", ["sales_inr","order_id"]),
 ("Sales MTD", "TOTALMTD ( [Sales INR], dim_date[date] )", ["sales_inr"]),
 ("Sales 7D Avg", "AVERAGEX ( DATESINPERIOD ( dim_date[date], MAX ( dim_date[date] ), -7, DAY ), [Sales INR] )", ["sales_inr"]),
 ("Online Share %", "DIVIDE ( CALCULATE ( [Sales INR], fact_sales[channel] = \"Online\" ), [Sales INR] )", ["sales_inr","channel"]),
 ("USD Sales Share %", "DIVIDE ( CALCULATE ( [Sales INR], fact_sales[currency] = \"USD\" ), [Sales INR] )", ["sales_inr","currency"]),
 ("Unmatched Customer Sales", "CALCULATE ( [Sales INR], dim_customer[customer_sk] = -1 )", ["sales_inr"]),
]
def lt(): return str(uuid.uuid4())
mt = []
for n, e, need in measures:
    if all(c in cols["fact_sales"] for c in need):
        mt.append({"name": n, "expression": e, "displayFolder": "Measures", "lineageTag": lt(), "formatString": "0.0%" if "%" in n else "#,0.00" if n in ("Sales INR","Avg Order Value","Sales MTD","Sales 7D Avg","Unmatched Customer Sales") else "#,0"})
    else:
        print("SKIPPED measure (missing column):", n)
tbls = []
for t in tables:
    cl = []
    for c, ty in schema[t]:
        d = {"name": c, "dataType": dtype(ty), "sourceColumn": c, "lineageTag": lt(), "summarizeBy": "none", "isHidden": c in keys[t]}
        if t == "dim_date" and c == "date": d["isKey"] = True
        cl.append(d)
    tb = {"name": t, "lineageTag": lt(), "columns": cl, "partitions": [{"name": t, "mode": "directLake", "source": {"type": "entity", "entityName": t, "schemaName": "dw", "expressionSource": "DatabaseQuery"}}]}
    if t == "dim_date": tb["dataCategory"] = "Time"
    if t == "fact_sales": tb["measures"] = mt
    tbls.append(tb)
rels = [("date_key","dim_date","date_key"),("store_id","dim_store","store_id"),("product_id","dim_product","product_id"),("customer_sk","dim_customer","customer_sk")]
model = {"compatibilityLevel": 1604, "model": {"culture": "en-US", "defaultPowerBIDataSourceVersion": "powerBI_V3", "sourceQueryCulture": "en-US",
  "expressions": [{"name": "DatabaseQuery", "kind": "m", "lineageTag": lt(), "expression": f'let\n    database = Sql.Database("{EP}", "{WH}")\nin\n    database'}],
  "tables": tbls,
  "relationships": [{"name": lt(), "fromTable": "fact_sales", "fromColumn": f, "toTable": tt, "toColumn": tc} for f, tt, tc in rels]}}
b64 = lambda o: base64.b64encode(json.dumps(o).encode()).decode()
parts = [{"path": "model.bim", "payload": b64(model), "payloadType": "InlineBase64"}, {"path": "definition.pbism", "payload": b64({"version": "1.0"}), "payloadType": "InlineBase64"}]
c = fabric.FabricRestClient()
items = c.get(f"v1/workspaces/{WS}/semanticModels").json().get("value", [])
ex = [i for i in items if i["displayName"] == NAME]
if ex:
    r = c.post(f"v1/workspaces/{WS}/semanticModels/{ex[0]['id']}/updateDefinition", json={"definition": {"parts": parts}})
else:
    r = c.post(f"v1/workspaces/{WS}/semanticModels", json={"displayName": NAME, "description": "RetailPulse star schema, Direct Lake on WH_RetailPulse", "definition": {"parts": parts}})
print("status", r.status_code, r.text[:300])
if r.status_code == 202:
    loc = r.headers.get("Location")
    for _ in range(60):
        time.sleep(5)
        s = c.get(loc).json()
        if s.get("status") in ("Succeeded", "Failed"): print(s); break
time.sleep(10)
print(fabric.refresh_dataset(NAME, workspace=WS))
time.sleep(30)
print(fabric.evaluate_dax(NAME, 'EVALUATE ROW("Sales INR", [Sales INR], "Orders", [Orders], "Unmatched", [Unmatched Customer Sales])', workspace=WS))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Compact silver.sales_orders (OPTIMIZE + Z-ORDER) for faster date and store filters.
from delta.tables import DeltaTable
p = "abfss://431566e6-9108-4966-8063-e7fd251007da@onelake.dfs.fabric.microsoft.com/97237340-8483-4ead-a661-dc92a1dccc9d/Tables/silver/sales_orders"
dt = DeltaTable.forPath(spark, p)
cols = spark.read.format("delta").load(p).columns
print("columns", cols)
print("BEFORE", dt.detail().select("numFiles", "sizeInBytes").collect())
z = [c for c in ("order_date", "store_id") if c in cols]
r = dt.optimize().executeZOrderBy(*z) if z else dt.optimize().executeCompaction()
print("zorder on", z)
print("AFTER", dt.detail().select("numFiles", "sizeInBytes").collect())
print("history", [(h.version, h.operation) for h in dt.history(5).select("version", "operation").collect()])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
