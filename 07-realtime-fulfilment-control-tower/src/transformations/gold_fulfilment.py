"""Gold: order-grain fulfilment fact and hourly flow KPIs (served to Power BI via Fabric Direct Lake)."""
from pyspark import pipelines as dp

from control_tower.transforms import fulfilment_fact, hourly_kpis


@dp.materialized_view(
    name="gold_fulfilment_fact",
    comment="One row per order: stage timestamps, cycle times, on-time outcome.",
    cluster_by=["order_date", "warehouse_id"],
    table_properties={"quality": "gold"},
)
@dp.expect("delivered_after_created", "delivered_ts IS NULL OR delivered_ts >= created_ts")
def gold_fulfilment_fact():
    return fulfilment_fact(spark.read.table("silver_order_events"))  # noqa: F821


@dp.materialized_view(
    name="gold_fulfilment_hourly",
    comment="Hour x warehouse x region x service level: created, shipped, delivered, on-time.",
    cluster_by=["hour"],
    table_properties={"quality": "gold"},
)
def gold_fulfilment_hourly():
    return hourly_kpis(spark.read.table("gold_fulfilment_fact"))  # noqa: F821
