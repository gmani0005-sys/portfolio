"""
Stream processing logic for order lifecycle events.

Pure DataFrame -> DataFrame functions. The Lakeflow pipeline runs them on streams,
and the tests and the local replay run them in batch.
"""
from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from control_tower.rules import contract_rules, sla_rules

EVENT_SCHEMA = (
    "event_id STRING, order_id STRING, sequence_no INT, event_type STRING, event_ts STRING, "
    "channel STRING, service_level STRING, region STRING, warehouse_id STRING, carrier STRING, "
    "order_value DOUBLE, promised_delivery_ts STRING, delivery_attempts INT, schema_version INT, "
    "_enqueued_ts STRING"
)
TERMINAL = ("DELIVERED", "CANCELLED")


def parse_events(raw: DataFrame) -> DataFrame:
    """Cast timestamps and add processing metadata. Works on streams."""
    return (
        raw.withColumn("event_ts", F.to_timestamp("event_ts"))
        .withColumn("promised_delivery_ts", F.to_timestamp("promised_delivery_ts"))
        .withColumn("enqueued_ts", F.to_timestamp("_enqueued_ts"))
        .drop("_enqueued_ts")
        .withColumn("arrival_delay_s", F.col("enqueued_ts").cast("long") - F.col("event_ts").cast("long"))
    )


def valid_condition() -> str:
    return " AND ".join(f"({c})" for c in contract_rules().values())


def split_contract(events: DataFrame) -> tuple[DataFrame, DataFrame]:
    """(valid, rejected) by the data contract. Rejected rows carry the names of the rules they broke."""
    rules = contract_rules()
    failed = F.array_compact(F.array(*[
        F.when(~F.coalesce(F.expr(c), F.lit(False)), F.lit(n)) for n, c in rules.items()
    ]))
    tagged = events.withColumn("failed_rules", failed)
    return (tagged.where(F.size("failed_rules") == 0).drop("failed_rules"),
            tagged.where(F.size("failed_rules") > 0))


def deduplicate(events: DataFrame, watermark: str | None = "4 hours") -> DataFrame:
    """At-least-once delivery -> exactly-once events. The watermark bounds streaming state."""
    if watermark and events.isStreaming:
        return events.withWatermark("event_ts", watermark).dropDuplicatesWithinWatermark(["event_id"])
    return events.dropDuplicates(["event_id"])


def current_state(events: DataFrame) -> DataFrame:
    """
    Latest state per order by sequence_no (batch equivalent of the pipeline's Auto CDC SCD1).
    Ordering by the source sequence, not arrival time, makes late scanner uploads harmless.
    """
    w = Window.partitionBy("order_id").orderBy(F.desc("sequence_no"), F.desc("event_ts"))
    return (events.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")
            .withColumnRenamed("event_type", "current_stage")
            .withColumnRenamed("event_ts", "stage_entered_ts"))


def fulfilment_fact(events: DataFrame) -> DataFrame:
    """One row per order: stage timestamps, cycle times and delivery outcome."""
    stages = sla_rules()["stages"] + ["CANCELLED"]
    pivot = events.groupBy("order_id").pivot("event_type", stages).agg(F.min("event_ts"))
    for s in stages:
        if s not in pivot.columns:
            pivot = pivot.withColumn(s, F.lit(None).cast("timestamp"))
        pivot = pivot.withColumnRenamed(s, f"{s.lower()}_ts")
    attrs = current_state(events).select(
        "order_id", "channel", "service_level", "region", "warehouse_id", "order_value",
        "promised_delivery_ts", "current_stage")
    carrier = events.where(F.col("carrier").isNotNull()).groupBy("order_id").agg(F.first("carrier", ignorenulls=True).alias("carrier"))
    hours = lambda a, b: F.round((F.col(b).cast("long") - F.col(a).cast("long")) / 3600.0, 2)
    return (
        pivot.join(attrs, "order_id").join(carrier, "order_id", "left")
        .withColumn("order_date", F.to_date("created_ts"))
        .withColumn("is_delivered", F.col("delivered_ts").isNotNull())
        .withColumn("is_cancelled", F.col("cancelled_ts").isNotNull())
        .withColumn("is_on_time", F.when(F.col("is_delivered"), F.col("delivered_ts") <= F.col("promised_delivery_ts")))
        .withColumn("click_to_ship_h", hours("created_ts", "shipped_ts"))
        .withColumn("warehouse_h", hours("paid_ts", "shipped_ts"))
        .withColumn("transit_h", hours("shipped_ts", "delivered_ts"))
        .withColumn("click_to_deliver_h", hours("created_ts", "delivered_ts"))
        .withColumn("delivery_delay_h", F.when(F.col("is_delivered"), hours("promised_delivery_ts", "delivered_ts")))
    )


def hourly_kpis(fact: DataFrame) -> DataFrame:
    """Hour x warehouse x region x service level: flow KPIs for the operations view."""
    keys = ["warehouse_id", "region", "service_level"]
    created = fact.groupBy(F.date_trunc("hour", "created_ts").alias("hour"), *keys).agg(
        F.count("*").alias("orders_created"), F.round(F.sum("order_value"), 2).alias("order_value"))
    shipped = fact.where("shipped_ts IS NOT NULL").groupBy(F.date_trunc("hour", "shipped_ts").alias("hour"), *keys).agg(
        F.count("*").alias("orders_shipped"), F.round(F.avg("warehouse_h"), 2).alias("avg_warehouse_h"))
    delivered = fact.where("is_delivered").groupBy(F.date_trunc("hour", "delivered_ts").alias("hour"), *keys).agg(
        F.count("*").alias("orders_delivered"),
        F.sum(F.col("is_on_time").cast("int")).alias("orders_on_time"))
    out = created.join(shipped, ["hour", *keys], "full").join(delivered, ["hour", *keys], "full")
    return (out.fillna(0, ["orders_created", "orders_shipped", "orders_delivered", "orders_on_time", "order_value"])
            .withColumn("date", F.to_date("hour")))


def dim_warehouse(events: DataFrame) -> DataFrame:
    """Conformed warehouse dimension shared by the fulfilment facts and the risk queue."""
    return events.groupBy("warehouse_id").agg(F.first("region", ignorenulls=True).alias("region"))


def dim_date(fact: DataFrame) -> DataFrame:
    """Calendar covering every order and promise date, for Power BI time intelligence."""
    bounds = fact.agg(F.min("order_date").alias("lo"), F.max(F.to_date("promised_delivery_ts")).alias("hi"))
    return (
        bounds.select(F.explode(F.sequence("lo", "hi")).alias("date"))
        .withColumn("date_key", F.date_format("date", "yyyyMMdd").cast("int"))
        .withColumn("week_start", F.date_trunc("week", "date").cast("date"))
        .withColumn("month", F.date_format("date", "yyyy-MM"))
        .withColumn("day_name", F.date_format("date", "EEE"))
        .withColumn("day_of_week", F.dayofweek("date"))
    )
