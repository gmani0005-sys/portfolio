"""Gold: temperature readings far outside each machine's normal running range."""
from pyspark import pipelines as dp

from manufacturing_oee.transforms import temperature_anomalies


@dp.materialized_view(
    name="gold_temperature_anomalies",
    comment="Running readings with robust |z| >= 3 against the machine's own median baseline. Feeds the maintenance alert.",
    table_properties={"quality": "gold"},
)
def gold_temperature_anomalies():
    return temperature_anomalies(spark.read.table("silver_telemetry"))  # noqa: F821
