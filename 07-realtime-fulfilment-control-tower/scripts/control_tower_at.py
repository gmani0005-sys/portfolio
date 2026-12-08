"""
What did the control tower show at a given moment? Scores the sample stream as of that time.

    python scripts/control_tower_at.py "2026-11-24T18:00:00"
"""
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from control_tower import risk, transforms as t  # noqa: E402

as_of = sys.argv[1] if len(sys.argv) > 1 else "2026-11-24T18:00:00"
spark = (SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false")
         .config("spark.sql.shuffle.partitions", "4").config("spark.sql.session.timeZone", "UTC").getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

events = t.parse_events(spark.read.schema(t.EVENT_SCHEMA).json(str(ROOT / "data/sample/order_events.jsonl")))
valid, _ = t.split_contract(events)
scored = risk.snapshot_risk(t.deduplicate(valid, None), as_of, spark).cache()

print(f"\nControl tower as of {as_of} UTC")
(scored.groupBy("warehouse_id").pivot("risk_level", ["ON_TRACK", "AT_RISK", "STALLED", "BREACHED"]).count()
 .fillna(0).orderBy("warehouse_id").show())
print("Action queue (top 6)")
(scored.where("risk_level <> 'ON_TRACK'")
 .withColumn("prio", F.when(F.col("risk_level") == "BREACHED", 1).when(F.col("risk_level") == "STALLED", 2).otherwise(3))
 .orderBy("prio", "slack_minutes", F.desc("order_value"))
 .select("risk_level", "order_id", "warehouse_id", "current_stage", "minutes_in_stage", "slack_minutes", "risk_reason")
 .show(6, truncate=False))
