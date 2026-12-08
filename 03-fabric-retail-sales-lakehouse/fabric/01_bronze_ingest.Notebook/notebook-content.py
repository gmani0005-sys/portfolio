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

# # 01 · Bronze ingest
# Loads the day's CSV extracts from `Files/landing/<entity>/` into append-only Delta tables.
# Values stay exactly as received. Each row gets lineage columns (`_source`, `_batch_id`, `_ingested_at`).
#
# Called by the Data Factory pipeline `pl_retail_daily_load` with `batch_id` and `landing_root`.

# PARAMETERS CELL ********************

batch_id = "manual"
landing_root = "Files/landing"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from retail_lakehouse.transforms import add_ingestion_metadata

ENTITIES = ["customers", "products", "stores", "orders", "order_lines"]

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

results = {}
for entity in ENTITIES:
    raw = (
        spark.read.option("header", True)
        .option("mode", "PERMISSIVE")
        .csv(f"{landing_root}/{entity}/")
    )
    bronze = add_ingestion_metadata(raw, source_name=entity, batch_id=batch_id)
    (bronze.write.format("delta")
        .mode("append")
        .option("mergeSchema", "true")
        .saveAsTable(f"bronze_{entity}"))
    results[entity] = bronze.count()

results

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Return row counts to the pipeline for logging
import json
mssparkutils.notebook.exit(json.dumps(results))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
