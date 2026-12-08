"""Silver: contract-validated, deduplicated order events (exactly-once view of an at-least-once feed)."""
from pyspark import pipelines as dp

from control_tower.rules import contract_rules
from control_tower.transforms import deduplicate, parse_events


@dp.table(
    name="silver_order_events",
    comment="Events that satisfy the order_event v2 contract, duplicates removed within a 4-hour watermark.",
    cluster_by=["order_id"],
    table_properties={"quality": "silver", "delta.enableRowTracking": "true"},
)
@dp.expect_all_or_drop(contract_rules())   # generated from contracts/order_event.v2.yaml
@dp.expect("arrival_within_slo", "arrival_delay_s <= 60")  # tracks the producer's latency SLO; warn only
def silver_order_events():
    events = parse_events(spark.readStream.table("bronze_order_events").drop("payload", "partition", "offset"))  # noqa: F821
    return deduplicate(events, watermark="4 hours")
