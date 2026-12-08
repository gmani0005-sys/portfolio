"""
Current state per order (SCD Type 1) and full status history (SCD Type 2) with Auto CDC.

sequence_by uses the producer's sequence_no, so a PICKED scan that arrives after
PACKED (offline handheld) never rewinds the order's state.
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.temporary_view(name="order_state_changes")
def order_state_changes():
    return (
        spark.readStream.table("silver_order_events")  # noqa: F821
        .withColumnRenamed("event_type", "current_stage")
        .withColumnRenamed("event_ts", "stage_entered_ts")
    )


dp.create_streaming_table(
    name="orders_current",
    comment="One row per order with its latest lifecycle stage. Feeds risk scoring.",
    cluster_by=["order_id"],
)
dp.create_auto_cdc_flow(
    target="orders_current",
    source="order_state_changes",
    keys=["order_id"],
    sequence_by=F.struct("sequence_no", "stage_entered_ts"),
    stored_as_scd_type=1,
)

dp.create_streaming_table(
    name="order_status_history",
    comment="SCD Type 2 history of order stages (__START_AT / __END_AT) for cycle-time analysis.",
    cluster_by=["order_id"],
)
dp.create_auto_cdc_flow(
    target="order_status_history",
    source="order_state_changes",
    keys=["order_id"],
    sequence_by=F.struct("sequence_no", "stage_entered_ts"),
    stored_as_scd_type=2,
    track_history_column_list=["current_stage"],
)
