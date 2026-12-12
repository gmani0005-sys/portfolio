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

def process_orders(run_date: str) -> dict:
    target = f"{SILVER}.sales_orders"
    quarantine = f"{SILVER}.sales_orders_quarantine"

    spark.sql(f"""
      CREATE TABLE IF NOT EXISTS {target} (
        order_id STRING NOT NULL, order_ts TIMESTAMP, order_date DATE, store_id STRING,
        customer_id STRING, product_id STRING, quantity INT, unit_price DECIMAL(18,2),
        currency STRING, channel STRING, promo_code STRING, gross_amount DECIMAL(18,2),
        fx_rate_used DECIMAL(18,6), gross_amount_inr DECIMAL(18,2), row_hash STRING,
        _ingest_date DATE, _updated_at TIMESTAMP) USING DELTA""")

    raw = spark.table(f"{BRONZE}.orders").filter(F.col("_ingest_date") == run_date)
    if "promo_code" not in raw.columns:
        raw = raw.withColumn("promo_code", F.lit(None).cast("string"))

    # 1. Type everything safely (bad values become null instead of failing the job)
    typed = raw.select(
        "order_id", "store_id", "customer_id", "product_id", "currency", "channel", "promo_code",
        F.expr("try_to_timestamp(order_ts, 'yyyy-MM-dd HH:mm:ss')").alias("order_ts"),
        F.expr("try_cast(quantity AS INT)").alias("quantity"),
        F.expr("try_cast(unit_price AS DECIMAL(18,2))").alias("unit_price"),
        "_ingest_date", "_loaded_at")

    # 2. Data-quality rules -> one readable reason per failed row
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

    # 3. Deduplicate: keep one row per order_id (latest load wins)
    w = Window.partitionBy("order_id").orderBy(F.col("_loaded_at").desc())
    deduped = good.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")

    # 4. Convert USD to INR with the latest rate on or before the order date (as-of join)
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
                .withColumn("row_hash", row_hash("order_ts", "store_id", "customer_id", "product_id",
                                                  "quantity", "unit_price", "currency", "promo_code"))
                .withColumn("_updated_at", F.current_timestamp())
                .drop("rn", "rate_date", "usd_inr_rate", "_loaded_at"))

    # 5. Upsert: insert new orders, update only those that really changed
    (DeltaTable.forName(spark, target).alias("t")
       .merge(enriched.alias("s"), "t.order_id = s.order_id")
       .whenMatchedUpdateAll(condition="t.row_hash <> s.row_hash")
       .whenNotMatchedInsertAll()
       .execute())

    return {"run_date": run_date, "good": deduped.count(), "quarantined": bad.count(),
            "silver_total": spark.table(target).count()}

result = process_orders(run_date)
print(result)
notebookutils.notebook.exit(json.dumps(result))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
