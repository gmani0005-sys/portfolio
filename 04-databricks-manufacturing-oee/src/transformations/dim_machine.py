"""Machine master data (plant, line, type, ideal rate)."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

MACHINES_PATH = spark.conf.get("machines_path")  # noqa: F821


@dp.materialized_view(name="dim_machine", comment="Machine master from the MES export.")
@dp.expect_or_fail("positive_ideal_rate", "ideal_rate_per_min > 0")
def dim_machine():
    return (
        spark.read.option("header", True).csv(MACHINES_PATH)  # noqa: F821
        .withColumn("ideal_rate_per_min", F.col("ideal_rate_per_min").cast("double"))
        .withColumn("commissioned_on", F.to_date("commissioned_on"))
        .dropDuplicates(["machine_id"])
    )
