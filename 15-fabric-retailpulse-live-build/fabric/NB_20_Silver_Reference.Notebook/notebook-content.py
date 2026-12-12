# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

# MAGIC %%configure -f
# MAGIC {
# MAGIC     "defaultLakehouse": {
# MAGIC         "name": "LH_Curated"
# MAGIC     }
# MAGIC }


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

run_date = "2026-12-01"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

%run NB_01_Common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

def process_reference(run_date: str) -> dict:
    # Products: full snapshot -> SCD Type 1 (latest wins, no history)
    products = (spark.table(f"{BRONZE}.products").filter(F.col("_ingest_date") == run_date)
                .select("product_id", "product_name", "category",
                        F.expr("try_cast(list_price_inr AS DECIMAL(18,2))").alias("list_price_inr"))
                .dropDuplicates(["product_id"])
                .withColumn("_updated_at", F.current_timestamp()))
    (products.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
             .saveAsTable(f"{SILVER}.products"))

    # FX: one row per requested date; keep the API's own date as well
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

result = process_reference(run_date)
print(result)
notebookutils.notebook.exit(json.dumps(result))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
