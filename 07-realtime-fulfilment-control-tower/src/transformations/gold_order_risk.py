"""
Gold: delivery-risk queue for all open orders, scored against the clock at each refresh.

This is the analytical copy (history, Power BI). Sub-minute alerting runs in the
Fabric Eventhouse hot path from the same SLA rules (see fabric/eventhouse/).
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

from control_tower.risk import score_open_orders


@dp.materialized_view(
    name="gold_order_risk",
    comment="Open orders with risk level, projected delivery, slack and a human-readable reason.",
    table_properties={"quality": "gold"},
)
def gold_order_risk():
    return score_open_orders(spark.read.table("orders_current"), F.current_timestamp(), spark)  # noqa: F821
