"""
Manufacturing OEE transformations.

Shared by the Lakeflow declarative pipeline (`src/transformations/`) and the
unit tests. Functions are pure DataFrame -> DataFrame, so they work on both
streaming and batch DataFrames where the operation allows it.

OEE = Availability x Performance x Quality
  Availability = run time / planned production time
  Performance  = total units / (ideal rate x run time)
  Quality      = good units / total units
"""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

TELEMETRY_SCHEMA = (
    "machine_id STRING, event_ts STRING, state STRING, good_count INT, "
    "reject_count INT, temperature_c DOUBLE, vibration_mm_s DOUBLE"
)

# Data-quality rules, applied as Lakeflow expectations in the pipeline and
# reused by the tests, so both run exactly the same SQL.
DQ_DROP_RULES = {
    "machine_id_present": "machine_id IS NOT NULL",
    "valid_event_time": "event_ts IS NOT NULL",
    "known_state": "state IN ('RUNNING', 'IDLE', 'DOWN', 'PLANNED_STOP')",
    "temperature_in_sensor_range": "temperature_c BETWEEN -20 AND 200",
}
DQ_WARN_RULES = {
    "non_negative_counts": "good_count >= 0 AND reject_count >= 0",
    "no_output_when_stopped": "state = 'RUNNING' OR (good_count + reject_count) = 0",
}

ANOMALY_Z_THRESHOLD = 3.0


def parse_telemetry(raw: DataFrame) -> DataFrame:
    """Type and enrich raw telemetry events (works on streaming DataFrames)."""
    return (
        raw.withColumn("event_ts", F.to_timestamp("event_ts"))
        .withColumn("state", F.upper(F.trim("state")))
        .withColumn("good_count", F.coalesce(F.col("good_count").cast("int"), F.lit(0)))
        .withColumn("reject_count", F.coalesce(F.col("reject_count").cast("int"), F.lit(0)))
        .withColumn("event_hour", F.date_trunc("hour", "event_ts"))
    )


def apply_drop_rules(df: DataFrame) -> DataFrame:
    """Batch equivalent of the pipeline's @dp.expect_all_or_drop (used in tests and backfills)."""
    condition = " AND ".join(f"({c})" for c in DQ_DROP_RULES.values())
    return df.where(condition)


def deduplicate_events(df: DataFrame, watermark: str | None = "15 minutes") -> DataFrame:
    """
    Remove gateway retries. On a stream, state is bounded by the watermark;
    in batch (watermark=None) it is a plain distinct on the business key.
    """
    keys = ["machine_id", "event_ts"]
    if watermark and df.isStreaming:
        return df.withWatermark("event_ts", watermark).dropDuplicatesWithinWatermark(keys)
    return df.dropDuplicates(keys)


def oee_hourly(events: DataFrame, machines: DataFrame) -> DataFrame:
    """
    Machine x hour OEE. Keeps additive components (minutes, units, ideal units)
    next to the ratios, so any roll-up (line, plant, shift, day) can recompute
    OEE correctly instead of averaging percentages.
    """
    m = machines.select("machine_id", "plant", "line", "machine_type",
                        F.col("ideal_rate_per_min").cast("double").alias("ideal_rate_per_min"))
    hourly = events.groupBy("machine_id", "event_hour").agg(
        F.sum(F.when(F.col("state") != "PLANNED_STOP", 1).otherwise(0)).alias("planned_minutes"),
        F.sum(F.when(F.col("state") == "RUNNING", 1).otherwise(0)).alias("run_minutes"),
        F.sum(F.when(F.col("state") == "DOWN", 1).otherwise(0)).alias("down_minutes"),
        F.sum("good_count").alias("good_units"),
        F.sum(F.col("good_count") + F.col("reject_count")).alias("total_units"),
        F.max("temperature_c").alias("max_temperature_c"),
    )
    out = (
        hourly.join(m, "machine_id", "inner")
        .withColumn("ideal_units", F.col("ideal_rate_per_min") * F.col("run_minutes"))
        .withColumn("availability", F.col("run_minutes") / F.nullif(F.col("planned_minutes"), F.lit(0)))
        .withColumn("performance", F.least(F.lit(1.0), F.col("total_units") / F.nullif(F.col("ideal_units"), F.lit(0))))
        .withColumn("quality", F.col("good_units") / F.nullif(F.col("total_units"), F.lit(0)))
        .withColumn("oee", F.col("availability") * F.col("performance") * F.col("quality"))
        .withColumn("shift", F.when(F.hour("event_hour").between(6, 13), "A")
                    .when(F.hour("event_hour").between(14, 21), "B").otherwise("C"))
        .withColumn("production_date", F.to_date(F.expr("event_hour - INTERVAL 6 HOURS")))
    )
    cols = ["production_date", "event_hour", "shift", "plant", "line", "machine_type", "machine_id",
            "planned_minutes", "run_minutes", "down_minutes", "good_units", "total_units",
            "ideal_units", "availability", "performance", "quality", "oee", "max_temperature_c"]
    return out.select(*cols)


def temperature_anomalies(events: DataFrame, z_threshold: float = ANOMALY_Z_THRESHOLD) -> DataFrame:
    """
    Flag running readings far from each machine's own baseline.

    Uses a robust z-score (median and MAD instead of mean and stddev): a machine
    that overheats for hours would otherwise inflate its own stddev and hide
    the very drift we want to catch. Each machine is compared only with itself,
    so a hot-running CNC is not judged against a cool packer.
    """
    running = events.where(F.col("state") == "RUNNING")
    median = running.groupBy("machine_id").agg(
        F.percentile_approx("temperature_c", 0.5, 10000).alias("baseline_median_c"))
    with_dev = running.join(median, "machine_id").withColumn(
        "abs_dev", F.abs(F.col("temperature_c") - F.col("baseline_median_c")))
    mad = with_dev.groupBy("machine_id").agg(F.percentile_approx("abs_dev", 0.5, 10000).alias("mad"))
    return (
        with_dev.join(mad, "machine_id")
        # 1.4826 x MAD estimates the stddev for normally distributed readings
        .withColumn("z_score", (F.col("temperature_c") - F.col("baseline_median_c")) / (F.lit(1.4826) * F.col("mad")))
        .where(F.abs(F.col("z_score")) >= z_threshold)
        .select("machine_id", "event_ts", "temperature_c",
                F.round("baseline_median_c", 2).alias("baseline_median_c"),
                F.round("z_score", 2).alias("z_score"),
                F.when(F.abs(F.col("z_score")) >= 6, "CRITICAL").otherwise("WARNING").alias("severity"))
    )
