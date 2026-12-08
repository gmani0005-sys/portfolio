"""
Run the workforce pipeline locally on the sample snapshots (no Databricks needed):
monthly snapshots -> SCD2 employee dimension (incremental, month by month) -> facts -> attrition.

    python scripts/run_local.py
"""
import sys
import tempfile
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from workforce import transforms as t  # noqa: E402

spark = (SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
         .config("spark.sql.session.timeZone", "UTC").getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

raw = spark.read.option("header", True).csv(str(ROOT / "data/sample/hris_snapshot_*.csv"))
snaps = t.clean_snapshots(raw).localCheckpoint()  # truncate lineage before the monthly loop
blank_depts = raw.where("department IS NULL OR department = ''").count()
print(f"\nexport rows {raw.count():,} -> cleaned {snaps.count():,} "
      f"(duplicates removed: {raw.count() - snaps.count()}, blank departments filled: {blank_depts})")

# Simulate the monthly production job: apply snapshots one at a time and persist
# the dimension after each month, as the notebook does with Delta. Persisting also
# resets Spark's plan statistics, which otherwise compound across iterations.
work = Path(tempfile.mkdtemp(prefix="dim_employee_"))
dim = None
for i, d in enumerate(sorted(r[0] for r in snaps.select("snapshot_date").distinct().collect())):
    month = snaps.where(F.col("snapshot_date") == d)
    nxt = t.build_scd2(month) if dim is None else t.scd2_incremental(dim, month)
    nxt.write.mode("overwrite").parquet(str(work / f"v{i}"))
    dim = spark.read.parquet(str(work / f"v{i}"))
print(f"dim_employee: {dim.select('employee_id').distinct().count():,} employees, {dim.count():,} versions "
      f"({dim.count() - dim.select('employee_id').distinct().count():,} history changes)")

monthly = t.workforce_monthly(dim, snaps.select(F.col("snapshot_date").alias("month_end")).distinct())
tot = monthly.groupBy("month_end").agg(F.sum("headcount").alias("headcount"), F.sum("hires").alias("hires"),
                                       F.sum("exits").alias("exits")).orderBy("month_end")
first, last = tot.first(), tot.orderBy(F.desc("month_end")).first()
print(f"headcount {first.month_end}: {first.headcount}  ->  {last.month_end}: {last.headcount}")

latest = t.rolling_attrition(monthly).orderBy(F.desc("month_end")).first()
print(f"\nTrailing-12M attrition at {latest.month_end}: {latest.attrition_12m:.1%} "
      f"(voluntary {latest.voluntary_attrition_12m:.1%}, {latest.exits_12m} exits / avg headcount {latest.avg_headcount_12m:.0f})")
print("\nBy department (latest month)")
(t.rolling_attrition(monthly, by=["department"]).where(F.col("month_end") == latest.month_end)
   .select("department", F.round(F.col("attrition_12m") * 100, 1).alias("attrition_12m_pct"),
           F.round(F.col("voluntary_attrition_12m") * 100, 1).alias("voluntary_pct"),
           F.round("avg_headcount_12m", 0).alias("avg_headcount"))
   .orderBy(F.desc("attrition_12m_pct")).show(truncate=False))
