"""Bronze: order events from Azure Event Hubs (Kafka protocol), raw payload kept for replay."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

from control_tower.transforms import EVENT_SCHEMA

# Connection details come from pipeline configuration (secrets resolved by the platform)
BOOTSTRAP = spark.conf.get("eventhub_bootstrap")          # noqa: F821  <namespace>.servicebus.windows.net:9093
TOPIC = spark.conf.get("eventhub_topic")                  # noqa: F821  oms.order-events
CONNECTION = spark.conf.get("eventhub_connection_string")  # noqa: F821  {{secrets/eventhub/oms-listen}}

PAYLOAD_SCHEMA = EVENT_SCHEMA.replace(", _enqueued_ts STRING", "")


@dp.table(
    name="bronze_order_events",
    comment="Every event exactly as received from Event Hubs, with broker metadata. Never modified.",
    cluster_by=["event_date"],
    table_properties={"quality": "bronze", "delta.enableChangeDataFeed": "true"},
)
def bronze_order_events():
    raw = (
        spark.readStream.format("kafka")  # noqa: F821
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", TOPIC)
        .option("kafka.security.protocol", "SASL_SSL")
        .option("kafka.sasl.mechanism", "PLAIN")
        .option("kafka.sasl.jaas.config",
                'kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required '
                f'username="$ConnectionString" password="{CONNECTION}";')
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")
        .load()
    )
    parsed = raw.select(
        F.col("value").cast("string").alias("payload"),
        F.from_json(F.col("value").cast("string"), PAYLOAD_SCHEMA).alias("e"),
        F.col("timestamp").alias("broker_ts"),
        "partition", "offset",
    )
    return (
        parsed.select(
            "e.*",
            # same column name and format as the replay data, so silver logic is identical
            F.date_format("broker_ts", "yyyy-MM-dd'T'HH:mm:ss'Z'").alias("_enqueued_ts"),
            "payload", "partition", "offset",
        )
        .withColumn("event_date", F.to_date(F.to_timestamp("event_ts")))
        .withColumn("_ingested_at", F.current_timestamp())
    )
