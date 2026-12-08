# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse_name": "lh_retail",
# META       "default_lakehouse_workspace_id": ""
# META     },
# META     "environment": {
# META       "environmentId": "",
# META       "workspaceId": ""
# META     }
# META   }
# META }

# MARKDOWN ********************

# # 03 · Gold star schema
# Builds the Direct Lake star schema that the `Retail Sales` semantic model reads:
#
# | Table | Grain |
# |---|---|
# | `dim_date`, `dim_customer`, `dim_product`, `dim_store` | one row per member |
# | `fact_sales` | one row per order line |
# | `agg_daily_store_sales` | date × store (for high-traffic tiles) |
#
# Gold tables are rebuilt in full and V-Ordered, which keeps Direct Lake reads fast.

# CELL ********************

from pyspark.sql import functions as F
from retail_lakehouse import transforms as t

spark.conf.set("spark.sql.parquet.vorder.default", "true")  # V-Order for Direct Lake

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

orders   = spark.read.table("silver_orders")
products = spark.read.table("silver_products")
fact     = t.build_fact_sales(spark.read.table("silver_order_lines"), orders, products)

bounds = orders.agg(F.min("order_ts").alias("lo"), F.max("order_ts").alias("hi")).first()
dim_date = t.build_dim_date(spark, f"{bounds.lo.year}-01-01", f"{bounds.hi.year}-12-31")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

tables = {
    "dim_date": dim_date,
    "dim_customer": spark.read.table("silver_customers"),
    "dim_product": products,
    "dim_store": spark.read.table("silver_stores"),
    "fact_sales": fact,
    "agg_daily_store_sales": t.build_agg_daily_store_sales(fact),
}
for name, df in tables.items():
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    print(f"{name:24s} {spark.read.table(name).count():>10,} rows")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Keep file layout healthy for Direct Lake
for name in tables:
    spark.sql(f"OPTIMIZE {name} VORDER")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
