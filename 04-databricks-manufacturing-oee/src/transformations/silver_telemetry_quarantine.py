"""Quarantine: every event rejected by a drop rule, with the rule(s) it broke."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F

from manufacturing_oee.transforms import DQ_DROP_RULES, parse_telemetry


@dp.materialized_view(
    name="silver_telemetry_quarantine",
    comment="Events dropped from silver, kept for root-cause analysis with the failed rule names.",
    table_properties={"quality": "silver"},
)
def silver_telemetry_quarantine():
    events = parse_telemetry(spark.read.table("bronze_telemetry"))  # noqa: F821
    failed = F.array_compact(F.array(*[
        F.when(~F.coalesce(F.expr(cond), F.lit(False)), F.lit(name)) for name, cond in DQ_DROP_RULES.items()
    ]))
    return events.withColumn("failed_rules", failed).where(F.size("failed_rules") > 0)
