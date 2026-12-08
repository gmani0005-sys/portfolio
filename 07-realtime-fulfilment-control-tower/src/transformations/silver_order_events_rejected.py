"""Rejected events with the contract rules they broke: evidence for the producer team."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

from control_tower.transforms import parse_events, split_contract


@dp.table(
    name="silver_order_events_rejected",
    comment="Events that violate the data contract, with failed rule names and the raw payload.",
    table_properties={"quality": "silver"},
)
def silver_order_events_rejected():
    bronze = spark.readStream.table("bronze_order_events")  # noqa: F821
    _, rejected = split_contract(parse_events(bronze.drop("partition", "offset")))
    return rejected.withColumn("_rejected_at", F.current_timestamp())
