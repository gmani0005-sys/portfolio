"""Gold: machine x hour OEE with additive components for correct roll-ups."""
from pyspark import pipelines as dp

from manufacturing_oee.transforms import oee_hourly


@dp.materialized_view(
    name="gold_oee_hourly",
    comment="Hourly OEE per machine. Roll up with the additive columns (minutes, units), never by averaging OEE.",
    cluster_by=["production_date", "plant"],
    table_properties={"quality": "gold"},
)
@dp.expect("oee_between_0_and_1", "oee IS NULL OR oee BETWEEN 0 AND 1")
def gold_oee_hourly():
    return oee_hourly(spark.read.table("silver_telemetry"), spark.read.table("dim_machine"))  # noqa: F821
