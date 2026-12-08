# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Workforce facts
# MAGIC Rebuilds `hr.gold.fact_workforce_monthly` (month × department × location × level: headcount, hires, exits)
# MAGIC from the Type 2 dimension, using the version valid at each month-end (point-in-time).
# MAGIC Also publishes `hr.gold.agg_attrition_12m` for the leadership summary.

# COMMAND ----------

# The notebook runs from a Databricks Git folder; make the tested package importable
import os
import sys

sys.path.append(os.path.abspath("../../src"))

# COMMAND ----------

dbutils.widgets.text("catalog", "hr")
catalog = dbutils.widgets.get("catalog")

# COMMAND ----------

from pyspark.sql import functions as F

from workforce.transforms import rolling_attrition, workforce_monthly

dim = spark.read.table(f"{catalog}.gold.dim_employee")
# Reporting window: Jan 2025 up to the last closed month
month_ends = spark.sql("""
    SELECT last_day(m) AS month_end
    FROM (SELECT explode(sequence(DATE'2025-01-01',
                                  add_months(trunc(current_date(), 'MM'), -1),
                                  INTERVAL 1 MONTH)) AS m)
""")

# COMMAND ----------

monthly = workforce_monthly(dim, month_ends)
monthly.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(
    f"{catalog}.gold.fact_workforce_monthly", clusterBy=["month_key"])

rolling_attrition(monthly, by=["department"]).write.mode("overwrite").option("overwriteSchema", "true") \
    .saveAsTable(f"{catalog}.gold.agg_attrition_12m")

# COMMAND ----------

# Reconciliation check: headcount(m) = headcount(m-1) + hires(m) - exits(m)
from pyspark.sql import Window
t = monthly.groupBy("month_end").agg(F.sum("headcount").alias("hc"), F.sum("hires").alias("h"), F.sum("exits").alias("x"))
w = Window.orderBy("month_end")
broken = (t.withColumn("prev_hc", F.lag("hc").over(w))
           .where("prev_hc IS NOT NULL AND hc <> prev_hc + h - x").count())
assert broken == 0, f"headcount flow does not reconcile for {broken} months"
