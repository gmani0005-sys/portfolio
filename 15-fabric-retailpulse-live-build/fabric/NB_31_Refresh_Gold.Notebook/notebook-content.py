# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "97237340-8483-4ead-a661-dc92a1dccc9d",
# META       "default_lakehouse_name": "LH_Curated",
# META       "default_lakehouse_workspace_id": "431566e6-9108-4966-8063-e7fd251007da",
# META       "known_lakehouses": [
# META         {
# META           "id": "97237340-8483-4ead-a661-dc92a1dccc9d"
# META         }
# META       ]
# META     }
# META   }
# META }

# CELL ********************

# MAGIC %%configure -f
# MAGIC {"defaultLakehouse": {"name": "LH_Curated"}}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Refresh the Gold materialized lake views after Silver is loaded (run by PL_Process_Day)
views = ["gold.mlv_daily_store_sales", "gold.mlv_sales_by_tier", "gold.mlv_data_quality_daily"]
for v in views:
    spark.sql("REFRESH MATERIALIZED LAKE VIEW " + v)
    print("refreshed", views)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
