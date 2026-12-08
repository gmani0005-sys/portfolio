"""
Delivery-risk scoring for open orders, evaluated AS OF a point in time.

Why "as of now" and not per event: an order that silently stops moving emits
no events, so event-triggered logic never re-evaluates it. Scoring every open
order against the clock catches those silent stalls.

  projected_delivery = as_of
                     + max(planned minutes for the current stage - minutes already spent, 0)
                     + planned minutes for every remaining stage

  BREACHED  as_of > promise and not delivered
  STALLED   time in current stage > max(stall_factor x plan, stall_min_minutes)
            + scan-lag allowance for stages that wait on buffered warehouse scans
  AT_RISK   projected_delivery > promise
  ON_TRACK  otherwise
"""
from __future__ import annotations

from datetime import datetime, timezone

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from control_tower.rules import sla_rules, stage_plan
from control_tower.transforms import TERMINAL, current_state


def as_ts(as_of) -> F.Column:
    """Timestamp Column from a Column, ISO string or datetime. Naive datetimes are UTC (never machine-local)."""
    if isinstance(as_of, F.Column):
        return as_of
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None:
            as_of = as_of.replace(tzinfo=timezone.utc)
        return F.lit(as_of)
    return F.to_timestamp(F.lit(as_of))


def plan_df(spark: SparkSession) -> DataFrame:
    return spark.createDataFrame(stage_plan())


def score_open_orders(state: DataFrame, as_of, spark: SparkSession) -> DataFrame:
    """
    `state`: one row per order (from `current_state` or the Auto CDC table).
    `as_of`: timestamp literal or Column (current_timestamp() in production).
    """
    as_of_col = as_ts(as_of)
    stall = float(sla_rules()["stall_factor"])
    stall_floor = float(sla_rules().get("stall_min_minutes", 0))
    p = plan_df(spark).withColumnRenamed("stage", "current_stage")
    open_orders = state.where(~F.col("current_stage").isin(*TERMINAL))
    mins_in_stage = (as_of_col.cast("long") - F.col("stage_entered_ts").cast("long")) / 60.0
    remaining = F.greatest(F.col("expected_minutes") - F.col("minutes_in_stage"), F.lit(0.0)) + F.col("remaining_after_minutes")
    scored = (
        open_orders.join(p, ["service_level", "current_stage"], "left")
        .withColumn("as_of_ts", as_of_col)
        .withColumn("minutes_in_stage", F.round(mins_in_stage, 1))
        .withColumn("projected_delivery_ts", (as_of_col.cast("long") + (remaining * 60).cast("long")).cast("timestamp"))
        .withColumn("slack_minutes", F.round((F.col("promised_delivery_ts").cast("long") - F.col("projected_delivery_ts").cast("long")) / 60.0, 1))
        .withColumn("risk_level",
                    F.when(as_of_col > F.col("promised_delivery_ts"), "BREACHED")
                    .when(F.col("minutes_in_stage") > F.greatest(stall * F.col("expected_minutes"), F.lit(stall_floor))
                          + F.col("scan_lag_allowance_minutes"), "STALLED")
                    .when(F.col("projected_delivery_ts") > F.col("promised_delivery_ts"), "AT_RISK")
                    .otherwise("ON_TRACK"))
        .withColumn("risk_reason",
                    F.when(F.col("risk_level") == "BREACHED", F.lit("Promise time has passed"))
                    .when(F.col("risk_level") == "STALLED",
                          F.format_string("No progress for %.0f min in %s (plan %.0f)", "minutes_in_stage", "current_stage", "expected_minutes"))
                    .when(F.col("risk_level") == "AT_RISK",
                          F.format_string("Projected %.0f min after promise", -F.col("slack_minutes")))
                    .otherwise(F.lit(None)))
    )
    return scored.select("as_of_ts", "order_id", "service_level", "region", "warehouse_id", "carrier", "channel",
                         "order_value", "current_stage", "stage_entered_ts", "minutes_in_stage",
                         "promised_delivery_ts", "projected_delivery_ts", "slack_minutes", "risk_level", "risk_reason")


def visible_as_of(events: DataFrame, as_of) -> DataFrame:
    """What a real-time consumer has actually received by `as_of` (by broker enqueue time)."""
    return events.where(F.col("enqueued_ts") <= as_ts(as_of))


def snapshot_risk(events: DataFrame, as_of, spark: SparkSession) -> DataFrame:
    return score_open_orders(current_state(visible_as_of(events, as_of)), as_of, spark)


def replay_risk(events: DataFrame, as_of_grid: DataFrame, spark: SparkSession) -> DataFrame:
    """
    Score every open order at every time in `as_of_grid` (column `as_of_ts`) in one job,
    using only events that had reached the broker by then. Used to evaluate the
    early-warning performance of the rules on historical streams.
    """
    from pyspark.sql import Window

    visible = events.join(as_of_grid, F.col("enqueued_ts") <= F.col("as_of_ts"))
    w = Window.partitionBy("as_of_ts", "order_id").orderBy(F.desc("sequence_no"), F.desc("event_ts"))
    state = (visible.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")
             .withColumnRenamed("event_type", "current_stage").withColumnRenamed("event_ts", "stage_entered_ts"))
    return score_open_orders(state, F.col("as_of_ts"), spark)
