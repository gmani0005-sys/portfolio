# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Employee dimension (SCD Type 2)
# MAGIC Applies one monthly HRIS snapshot to `hr.gold.dim_employee` with a Delta `MERGE`:
# MAGIC * changed department / level / location / status → close the open version, open a new one
# MAGIC * new joiners → first version from their hire date
# MAGIC * name and termination details → Type 1 (always latest)
# MAGIC
# MAGIC The change detection is `workforce.transforms.scd2_incremental`. It is unit-tested to give exactly the same history as a full rebuild.
# MAGIC Called by ADF (`PL_HR_Monthly`) with `snapshot_path` and `snapshot_date`.

# COMMAND ----------

# The notebook runs from a Databricks Git folder; make the tested package importable
import os
import sys

sys.path.append(os.path.abspath("../../src"))

# COMMAND ----------

dbutils.widgets.text("catalog", "hr")
dbutils.widgets.text("snapshot_path", "/Volumes/hr/raw/landing/hris/hris_snapshot_2026-11-30.csv")
dbutils.widgets.text("snapshot_date", "2026-11-30")

catalog = dbutils.widgets.get("catalog")
snapshot_path = dbutils.widgets.get("snapshot_path")
snapshot_date = dbutils.widgets.get("snapshot_date")

# COMMAND ----------

from delta.tables import DeltaTable
from pyspark.sql import functions as F

from workforce.transforms import build_scd2, clean_snapshots, scd2_incremental

DIM = f"{catalog}.gold.dim_employee"

# COMMAND ----------

# MAGIC %md ## Bronze: keep the raw export (append-only, with lineage)

# COMMAND ----------

raw = (
    spark.read.option("header", True).csv(snapshot_path)
    .withColumn("_source_file", F.col("_metadata.file_path"))
    .withColumn("_ingested_at", F.current_timestamp())
)
(raw.write.mode("append").option("mergeSchema", "true")
    .saveAsTable(f"{catalog}.bronze.hris_snapshots"))

snapshot = clean_snapshots(raw.drop("_source_file", "_ingested_at"))
assert snapshot.select(F.max("snapshot_date")).first()[0].isoformat() == snapshot_date, "snapshot_date mismatch"

# COMMAND ----------

# MAGIC %md ## Silver → Gold: merge the snapshot into the Type 2 dimension

# COMMAND ----------

if not spark.catalog.tableExists(DIM):
    build_scd2(snapshot).write.saveAsTable(DIM, clusterBy=["employee_id"])
else:
    current = spark.read.table(DIM)
    updated = scd2_incremental(current, snapshot)
    # Only rows that are new or whose closing/Type-1 values changed need to be written
    changes = updated.exceptAll(current)
    (DeltaTable.forName(spark, DIM).alias("t")
        .merge(changes.alias("s"), "t.employee_version_key = s.employee_version_key")
        .whenMatchedUpdate(set={c: f"s.{c}" for c in [
            "valid_to", "is_current", "full_name", "termination_date", "termination_type", "termination_reason"]})
        .whenNotMatchedInsertAll()
        .execute())

# COMMAND ----------

# Post-load checks: fail the ADF activity rather than publish a broken dimension
dim = spark.read.table(DIM)
dupes = dim.where("is_current").groupBy("employee_id").count().where("count > 1").count()
assert dupes == 0, f"{dupes} employees have more than one open version"
dbutils.notebook.exit(str(dim.where("is_current AND employment_status = 'Active'").count()))
