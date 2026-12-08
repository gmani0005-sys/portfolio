"""
Run the OEE pipeline logic locally on the sample data (batch mode, no Databricks needed).

    python scripts/run_local.py
"""
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from manufacturing_oee import transforms as t  # noqa: E402

spark = (SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
         .config("spark.sql.session.timeZone", "UTC").getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

raw = spark.read.schema(t.TELEMETRY_SCHEMA).json(str(ROOT / "data/sample/telemetry"))
machines = spark.read.option("header", True).csv(str(ROOT / "data/sample/machines.csv"))

parsed = t.parse_telemetry(raw)
clean = t.apply_drop_rules(parsed)
silver = t.deduplicate_events(clean, watermark=None)
gold = t.oee_hourly(silver, machines)

n_raw, n_clean, n_silver = raw.count(), clean.count(), silver.count()
print(f"\nraw events {n_raw:,} | dropped by rules {n_raw - n_clean:,} | duplicates removed {n_clean - n_silver:,} | silver {n_silver:,}")
for name, cond in t.DQ_DROP_RULES.items():
    print(f"  {name:30s} {parsed.where(f'NOT coalesce({cond}, false)').count():>4}")

# Correct roll-up: recompute ratios from additive components (never average hourly OEE)
rollup = lambda df: df.agg(
    F.round(F.sum("run_minutes") / F.sum("planned_minutes"), 3).alias("availability"),
    F.round(F.least(F.lit(1.0), F.sum("total_units") / F.sum("ideal_units")), 3).alias("performance"),
    F.round(F.sum("good_units") / F.sum("total_units"), 3).alias("quality"),
).withColumn("oee", F.round(F.col("availability") * F.col("performance") * F.col("quality"), 3))

print("\nOEE by plant"); rollup(gold.groupBy("plant")).orderBy("plant").show()
print("OEE by machine type"); rollup(gold.groupBy("machine_type")).orderBy("oee").show()
print("Overall"); rollup(gold).show()
naive = gold.agg(F.round(F.avg("oee"), 3)).first()[0]
print(f"Naive average of hourly OEE (wrong): {naive}")
print("\nAnomalies"); t.temperature_anomalies(silver).groupBy("machine_id", "severity").count().show()
