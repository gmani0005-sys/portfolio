"""Gold: conformed dimensions for the Direct Lake semantic model."""
from pyspark import pipelines as dp

from control_tower.transforms import dim_date, dim_warehouse


@dp.materialized_view(name="gold_dim_warehouse", comment="Warehouse to region mapping.")
@dp.expect_or_fail("warehouse_has_region", "region IS NOT NULL")
def gold_dim_warehouse():
    return dim_warehouse(spark.read.table("silver_order_events"))  # noqa: F821


@dp.materialized_view(name="gold_dim_date", comment="Calendar over the order and promise date range.")
def gold_dim_date():
    return dim_date(spark.read.table("gold_fulfilment_fact"))  # noqa: F821
