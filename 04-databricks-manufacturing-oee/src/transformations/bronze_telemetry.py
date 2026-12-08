"""Bronze: incremental ingestion of raw machine telemetry with Auto Loader."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

from manufacturing_oee.transforms import TELEMETRY_SCHEMA

LANDING_PATH = spark.conf.get("telemetry_landing_path")  # noqa: F821  (spark is provided by the pipeline)


@dp.table(
    name="bronze_telemetry",
    comment="Raw telemetry events as received from the IoT gateway, with lineage columns.",
    cluster_by=["machine_id"],
    table_properties={"quality": "bronze"},
)
def bronze_telemetry():
    return (
        spark.readStream.format("cloudFiles")  # noqa: F821
        .option("cloudFiles.format", "json")
        .schema(TELEMETRY_SCHEMA + ", _rescued_data STRING")
        .load(LANDING_PATH)
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_ingested_at", F.current_timestamp())
    )
