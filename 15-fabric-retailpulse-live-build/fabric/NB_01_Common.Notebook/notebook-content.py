# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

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


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

BRONZE_FORMATS = {"orders": "json", "fx": "json", "customers": "csv", "products": "csv"}

def load_bronze(source_name: str, run_date: str) -> int:
    """Load one source for one day from Files/raw into LH_Bronze.bronze.<source>. Idempotent."""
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

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
