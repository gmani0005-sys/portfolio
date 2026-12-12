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

def process_customers(run_date: str) -> dict:
    target = f"{SILVER}.customers"
    TRACKED = ["full_name", "email", "region", "city", "loyalty_tier"]

    spark.sql(f"""
      CREATE TABLE IF NOT EXISTS {target} (
        customer_sk BIGINT, customer_id STRING NOT NULL, full_name STRING, email STRING,
        region STRING, city STRING, loyalty_tier STRING, attr_hash STRING,
        valid_from DATE, valid_to DATE, is_current BOOLEAN, _updated_at TIMESTAMP) USING DELTA""")

    # Guard: SCD2 must be processed in date order. Re-running an old day is a no-op.
    last = spark.table(target).agg(F.max("valid_from")).first()[0]
    if last is not None and str(last) >= run_date:
        return {"run_date": run_date, "status": "skipped", "last_valid_from": str(last)}

    src = (spark.table(f"{BRONZE}.customers").filter(F.col("_ingest_date") == run_date)
           .dropDuplicates(["customer_id"])
           .select("customer_id", *TRACKED)
           .withColumn("attr_hash", row_hash(*TRACKED))
           .withColumn("eff_date", F.lit(run_date).cast("date")))

    current = (spark.table(target).filter("is_current = true")
               .select("customer_id", F.col("attr_hash").alias("tgt_hash")))

    # Changed customers need a NEW version inserted -> give that copy a null merge key
    changed = (src.join(current, "customer_id")
                  .filter("attr_hash <> tgt_hash").drop("tgt_hash")
                  .withColumn("merge_key", F.lit(None).cast("string")))
    n_changed = changed.count()   # count BEFORE the merge changes the target
    staged = src.withColumn("merge_key", F.col("customer_id")).unionByName(changed)

    (DeltaTable.forName(spark, target).alias("t")
       .merge(staged.alias("s"), "t.customer_id = s.merge_key AND t.is_current = true")
       .whenMatchedUpdate(                       # close the old version
           condition="t.attr_hash <> s.attr_hash",
           set={"valid_to": "date_sub(s.eff_date, 1)", "is_current": "false",
                "_updated_at": "current_timestamp()"})
       .whenNotMatchedInsert(values={            # brand-new customers AND new versions
           "customer_sk": "xxhash64(s.customer_id, s.eff_date)",
           "customer_id": "s.customer_id", "full_name": "s.full_name", "email": "s.email",
           "region": "s.region", "city": "s.city", "loyalty_tier": "s.loyalty_tier",
           "attr_hash": "s.attr_hash",
           # first-ever version starts at 1900-01-01 so late orders still find a match
           "valid_from": "CASE WHEN s.merge_key IS NULL THEN s.eff_date ELSE to_date('1900-01-01') END",
           "valid_to": "to_date('9999-12-31')", "is_current": "true",
           "_updated_at": "current_timestamp()"})
       .execute())

    t = spark.table(target)
    return {"run_date": run_date, "status": "merged", "changed": n_changed,
            "current_rows": t.filter("is_current").count(), "total_rows": t.count()}

result = process_customers(run_date)
print(result)
notebookutils.notebook.exit(json.dumps(result))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
