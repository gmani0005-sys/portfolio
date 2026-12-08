"""
Replay the sample event stream and measure early-warning performance against ground truth.

Every 15 minutes of simulated time, every open order is scored using only the events
that had actually arrived by then. Then, for orders that were really delivered late:
  * how many were flagged (STALLED or AT_RISK) BEFORE their promise time?
  * how far ahead of the promise was the first warning?
  * how many warnings were false alarms (order still arrived on time)?

    python scripts/replay.py
"""
import json
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from control_tower import risk, transforms as t  # noqa: E402


def run(spark, sample=ROOT / "data" / "sample", step_minutes=15, quiet=False):
    raw = spark.read.schema(t.EVENT_SCHEMA).json(str(sample / "order_events.jsonl"))
    events = t.parse_events(raw)
    valid, rejected = t.split_contract(events)
    clean = t.deduplicate(valid, watermark=None).localCheckpoint()
    truth = spark.read.json(str(sample / "ground_truth.jsonl")) \
        .withColumn("promised_ts", F.to_timestamp("promised_delivery_ts")) \
        .withColumn("delivered_ts", F.to_timestamp("delivered_ts"))

    lo, hi = clean.agg(F.min("enqueued_ts"), F.max("enqueued_ts")).first()
    grid = spark.sql(f"SELECT explode(sequence(timestamp'{lo:%Y-%m-%d %H:00:00}', timestamp'{hi:%Y-%m-%d %H:%M:%S}', "
                     f"interval {step_minutes} minutes)) AS as_of_ts")
    scored = risk.replay_risk(clean, grid, spark)
    warnings = (scored.where(F.col("risk_level").isin("STALLED", "AT_RISK"))
                .where(F.col("as_of_ts") < F.col("promised_delivery_ts"))
                .groupBy("order_id").agg(F.min("as_of_ts").alias("first_warning_ts"),
                                         F.first("risk_level").alias("first_level")))
    judged = truth.where(F.col("promised_ts") <= F.lit(hi)).where(~F.col("cancelled"))  # outcome visible in window
    j = judged.join(warnings, "order_id", "left")
    late = j.where("late")
    n_late = late.count()
    early = late.where("first_warning_ts IS NOT NULL")
    lead_h = early.select(((F.col("promised_ts").cast("long") - F.col("first_warning_ts").cast("long")) / 3600).alias("h"))
    flagged = j.where("first_warning_ts IS NOT NULL")
    stalls = j.where("incident = 'stall' AND late")
    stalled_orders = scored.where("risk_level = 'STALLED' AND as_of_ts < promised_delivery_ts").select("order_id").distinct()
    st_j = stalled_orders.join(truth.select("order_id", "incident", "late"), "order_id")
    n_st = st_j.count()
    stall_caught = stalls.join(scored.where("risk_level = 'STALLED'").select("order_id").distinct(), "order_id").count()

    by_level = (j.where("first_warning_ts IS NOT NULL").groupBy("first_level")
                .agg(F.count("*").alias("n"), F.sum(F.col("late").cast("int")).alias("late")).collect())
    res = {
        "events_received": raw.count(), "contract_rejects": rejected.count(),
        "duplicates_removed": valid.count() - clean.count(),
        "orders_judged": judged.count(), "late_orders": n_late,
        "late_flagged_before_promise": early.count(),
        "early_warning_recall_pct": round(100 * early.count() / n_late, 1) if n_late else None,
        "median_lead_time_h": round(lead_h.approxQuantile("h", [0.5], 0.001)[0], 1) if early.count() else None,
        "p25_lead_time_h": round(lead_h.approxQuantile("h", [0.25], 0.001)[0], 1) if early.count() else None,
        "flagged_orders": flagged.count(),
        "warning_precision_pct": round(100 * early.count() / flagged.count(), 1) if flagged.count() else None,
        "stalled_late_orders": stalls.count(), "stalls_caught": stall_caught,
        "precision_by_first_level_pct": {r["first_level"]: round(100 * r["late"] / r["n"], 1) for r in by_level},
        "stalled_orders": n_st,
        "stalled_with_real_disruption_pct": round(100 * st_j.where("incident IS NOT NULL").count() / n_st, 1) if n_st else None,
        "stalled_that_ended_late_pct": round(100 * st_j.where("late").count() / n_st, 1) if n_st else None,
        "late_by_incident": {r["incident"] or "none": r["count"] for r in late.groupBy("incident").count().collect()},
    }
    if not quiet:
        print(json.dumps(res, indent=2))
    return res, scored


if __name__ == "__main__":
    import argparse
    import importlib.util
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=0, help="simulate a fresh stream of N days instead of the sample")
    ap.add_argument("--orders-per-day", type=int, default=700)
    ap.add_argument("--step", type=int, default=15, help="minutes between scoring runs")
    a = ap.parse_args()
    sample = ROOT / "data" / "sample"
    if a.days:
        spec = importlib.util.spec_from_file_location("sim", ROOT / "scripts" / "simulate_events.py")
        sim = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sim)
        sample = Path(tempfile.mkdtemp())
        sim.write(sample, a.days, a.orders_per_day)
    spark = (SparkSession.builder.master("local[4]").config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "8").config("spark.sql.session.timeZone", "UTC").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    res, _ = run(spark, sample=sample, step_minutes=a.step)
    res["simulated_days"], res["scoring_interval_min"] = a.days or 3, a.step
    (ROOT / "docs" / "replay_results.json").write_text(json.dumps(res, indent=2) + "\n")
