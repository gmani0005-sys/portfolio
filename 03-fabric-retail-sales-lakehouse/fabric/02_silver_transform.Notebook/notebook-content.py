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

# # 02 · Silver transform
# Cleans and conforms the latest bronze batch:
# - standardises text, casts types and **deduplicates order re-sends** (latest `updated_at` wins)
# - **upserts** orders into `silver_orders` with a Delta `MERGE`, so late status changes (e.g. returns) update in place
# - sends invalid order lines to `silver_order_lines_quarantine` **with a reason**, so no row is silently dropped

# PARAMETERS CELL ********************

batch_id = "manual"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from delta.tables import DeltaTable
from pyspark.sql import functions as F
from retail_lakehouse import transforms as t

def latest_batch(table):
    return spark.read.table(table).where(F.col("_batch_id") == batch_id)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

products  = t.silver_products(spark.read.table("bronze_products"))
customers = t.silver_customers(spark.read.table("bronze_customers"))
stores    = spark.read.table("bronze_stores").drop("_source", "_batch_id", "_ingested_at").dropDuplicates(["store_id"])

products.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("silver_products")
customers.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("silver_customers")
stores.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("silver_stores")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Incremental upsert of orders: insert new ones, update the ones whose status changed
incoming = t.silver_orders(latest_batch("bronze_orders").drop("_source", "_batch_id", "_ingested_at"))

if spark.catalog.tableExists("silver_orders"):
    (DeltaTable.forName(spark, "silver_orders").alias("tgt")
        .merge(incoming.alias("src"), "tgt.order_id = src.order_id")
        .whenMatchedUpdateAll(condition="src.updated_at > tgt.updated_at")
        .whenNotMatchedInsertAll()
        .execute())
else:
    incoming.write.format("delta").saveAsTable("silver_orders")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

lines = latest_batch("bronze_order_lines").drop("_source", "_batch_id", "_ingested_at")
valid, quarantine = t.split_valid_order_lines(lines, spark.read.table("silver_orders"), products)

valid.write.mode("append").saveAsTable("silver_order_lines")
quarantine.withColumn("_batch_id", F.lit(batch_id)).write.mode("append").saveAsTable("silver_order_lines_quarantine")

dq = t.data_quality_summary(quarantine, lines.count())
display(dq)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
