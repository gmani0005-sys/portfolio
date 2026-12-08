"""Silver: typed, deduplicated, quality-checked telemetry."""
from pyspark import pipelines as dp

from manufacturing_oee.transforms import (
    DQ_DROP_RULES,
    DQ_WARN_RULES,
    deduplicate_events,
    parse_telemetry,
)


@dp.table(
    name="silver_telemetry",
    comment="One row per machine per minute. Gateway retries removed within a 15-minute watermark; invalid readings dropped.",
    cluster_by=["machine_id", "event_hour"],
    table_properties={"quality": "silver", "delta.enableRowTracking": "true"},
)
@dp.expect_all_or_drop(DQ_DROP_RULES)
@dp.expect_all(DQ_WARN_RULES)
def silver_telemetry():
    events = parse_telemetry(spark.readStream.table("bronze_telemetry"))  # noqa: F821
    return deduplicate_events(events, watermark="15 minutes")
