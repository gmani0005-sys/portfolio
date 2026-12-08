"""
Workforce analytics transformations.

* `clean_snapshots`: dedupe exports, carry forward missing department
* `build_scd2`: full rebuild of the employee Type 2 dimension from snapshot history
* `scd2_incremental`: apply ONE new snapshot to the current dimension (the monthly job)
* `workforce_monthly`: month x department x location x level facts (headcount, hires, exits)
* `rolling_attrition`: trailing-12-month attrition rate, the standard HR definition

The incremental path must give exactly the same result as a full rebuild.
That property is unit-tested.
"""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

TRACKED = ["department", "job_level", "location", "employment_status"]  # SCD Type 2
TYPE1 = ["full_name", "gender", "hire_date", "termination_date", "termination_type", "termination_reason"]
OPEN_END = "9999-12-31"


def _hash(cols: list[str]) -> F.Column:
    return F.sha2(F.concat_ws("||", *[F.coalesce(F.col(c).cast("string"), F.lit("<null>")) for c in cols]), 256)


def clean_snapshots(raw: DataFrame) -> DataFrame:
    """Type the export, drop duplicate rows, and fill a blank department with the last known value."""
    by_emp = Window.partitionBy("employee_id").orderBy("snapshot_date").rowsBetween(Window.unboundedPreceding, 0)
    df = (
        raw.select(
            F.trim("employee_id").alias("employee_id"), "full_name", "gender",
            F.nullif(F.trim("department"), F.lit("")).alias("department"),
            "job_level", "location",
            F.to_date("hire_date").alias("hire_date"),
            F.initcap("employment_status").alias("employment_status"),
            F.to_date(F.nullif(F.col("termination_date"), F.lit(""))).alias("termination_date"),
            F.nullif(F.col("termination_type"), F.lit("")).alias("termination_type"),
            F.nullif(F.col("termination_reason"), F.lit("")).alias("termination_reason"),
            F.to_date("snapshot_date").alias("snapshot_date"),
        )
        .dropDuplicates(["employee_id", "snapshot_date"])
    )
    return df.withColumn(
        "department",
        F.coalesce(F.last("department", ignorenulls=True).over(by_emp), F.lit("Unassigned")),
    )


def build_scd2(snapshots: DataFrame) -> DataFrame:
    """
    Rebuild the full Type 2 history. A new version starts whenever a tracked
    attribute changes. The first version starts at the hire date. Type 1
    attributes (name, termination details) always show the latest value.
    """
    w = Window.partitionBy("employee_id").orderBy("snapshot_date")
    changes = (
        snapshots.withColumn("_hash", _hash(TRACKED))
        .withColumn("_prev", F.lag("_hash").over(w))
        .where(F.col("_prev").isNull() | (F.col("_hash") != F.col("_prev")))
        .withColumn("_is_first", F.col("_prev").isNull())
    )
    versions = (
        changes.withColumn("valid_from", F.when(F.col("_is_first"), F.col("hire_date")).otherwise(F.col("snapshot_date")))
        .withColumn("_next_from", F.lead("snapshot_date").over(w))
        .withColumn("valid_to", F.coalesce(F.date_sub("_next_from", 1), F.lit(OPEN_END).cast("date")))
        .withColumn("is_current", F.col("_next_from").isNull())
    )
    latest = (
        snapshots.withColumn("_rn", F.row_number().over(Window.partitionBy("employee_id").orderBy(F.desc("snapshot_date"))))
        .where("_rn = 1").select("employee_id", *TYPE1)
    )
    return _finalise(versions.select("employee_id", *TRACKED, "valid_from", "valid_to", "is_current").join(latest, "employee_id"))


def scd2_incremental(current_dim: DataFrame, snapshot: DataFrame) -> DataFrame:
    """
    Apply one month's (cleaned) snapshot to the dimension:
      * changed employees: close the open version, open a new one
      * new employees: insert their first version starting at the hire date
      * unchanged or absent employees: untouched
    In Databricks this is the same logic expressed as a Delta MERGE (see notebook 01).
    """
    snap_date = snapshot.select(F.max("snapshot_date")).first()[0]
    if current_dim.isEmpty():
        return build_scd2(snapshot)
    open_v = current_dim.where("is_current").select("employee_id", *TRACKED).withColumn("_old_hash", _hash(TRACKED))
    # A blank department in this month's export inherits the open version's department
    snap = (
        snapshot.join(open_v.select("employee_id", F.col("department").alias("_cur_dept")), "employee_id", "left")
        .withColumn("department", F.when(F.col("department") == "Unassigned", F.coalesce("_cur_dept", "department"))
                    .otherwise(F.col("department")))
        .drop("_cur_dept")
        .withColumn("_new_hash", _hash(TRACKED))
    )
    cmp = snap.join(open_v.select("employee_id", "_old_hash"), "employee_id", "left")
    changed_ids = cmp.where(F.col("_old_hash").isNotNull() & (F.col("_old_hash") != F.col("_new_hash"))).select("employee_id")
    new_rows = cmp.where(F.col("_old_hash").isNull())

    closed = (
        current_dim.join(changed_ids.withColumn("_chg", F.lit(True)), "employee_id", "left")
        .withColumn("valid_to", F.when(F.col("_chg") & F.col("is_current"), F.date_sub(F.lit(snap_date), 1)).otherwise(F.col("valid_to")))
        .withColumn("is_current", F.when(F.col("_chg") & F.col("is_current"), F.lit(False)).otherwise(F.col("is_current")))
        .drop("_chg")
    )
    opened = (
        cmp.join(changed_ids, "employee_id").withColumn("valid_from", F.lit(snap_date))
        .unionByName(new_rows.withColumn("valid_from", F.col("hire_date")))
        .withColumn("valid_to", F.lit(OPEN_END).cast("date"))
        .withColumn("is_current", F.lit(True))
        .select("employee_id", *TRACKED, "valid_from", "valid_to", "is_current", *TYPE1)
    )
    # Type 1 attributes: everyone present in this snapshot takes its latest values
    type1 = snap.select("employee_id", F.lit(True).alias("_in_snap"), *[F.col(c).alias(f"_t1_{c}") for c in TYPE1])
    closed = closed.join(type1, "employee_id", "left")
    for c in TYPE1:
        closed = closed.withColumn(c, F.when(F.col("_in_snap"), F.col(f"_t1_{c}")).otherwise(F.col(c))).drop(f"_t1_{c}")
    closed = closed.drop("_in_snap")
    cols = ["employee_id", *TRACKED, "valid_from", "valid_to", "is_current", *TYPE1]
    return _finalise(closed.select(*cols).unionByName(opened.select(*cols)))


def _finalise(dim: DataFrame) -> DataFrame:
    return dim.withColumn(
        "employee_version_key",
        F.concat_ws("-", "employee_id", F.date_format("valid_from", "yyyyMMdd")),
    ).select("employee_version_key", "employee_id", "full_name", "gender", *TRACKED, "hire_date",
             "termination_date", "termination_type", "termination_reason", "valid_from", "valid_to", "is_current")


def workforce_monthly(dim: DataFrame, month_ends: DataFrame) -> DataFrame:
    """
    Month x department x location x job level: month-end headcount, hires and exits.
    Headcount uses the version valid on the month-end date (point-in-time), so a
    transfer moves the person between departments from that month on.
    """
    me = month_ends.select(F.col("month_end").cast("date").alias("month_end"))
    keys = ["month_end", "department", "location", "job_level"]

    headcount = (
        dim.join(me, (F.col("valid_from") <= F.col("month_end")) & (F.col("valid_to") >= F.col("month_end")))
        .where(F.col("employment_status") == "Active")
        .groupBy(*keys).agg(F.countDistinct("employee_id").alias("headcount"))
    )
    first_v = dim.withColumn("_rn", F.row_number().over(Window.partitionBy("employee_id").orderBy("valid_from"))).where("_rn = 1")
    hires = (
        first_v.withColumn("month_end", F.last_day("hire_date")).join(me, "month_end")
        .groupBy(*keys).agg(F.count("*").alias("hires"))
    )
    exits = (
        dim.where((F.col("employment_status") == "Terminated") & F.col("termination_date").isNotNull())
        .dropDuplicates(["employee_id"])
        .withColumn("month_end", F.last_day("termination_date")).join(me, "month_end")
        .groupBy(*keys).agg(
            F.count("*").alias("exits"),
            F.sum(F.when(F.col("termination_type") == "Voluntary", 1).otherwise(0)).alias("voluntary_exits"),
        )
    )
    return (
        headcount.join(hires, keys, "full").join(exits, keys, "full")
        .fillna(0, ["headcount", "hires", "exits", "voluntary_exits"])
        .withColumn("month_key", F.date_format("month_end", "yyyyMM").cast("int"))
    )


def rolling_attrition(monthly: DataFrame, by: list[str] | None = None) -> DataFrame:
    """
    Trailing-12-month attrition = exits in the last 12 months / average month-end
    headcount over those 12 months. Only months with a full 12-month window are returned.
    """
    by = by or []
    m = monthly.groupBy("month_end", *by).agg(F.sum("headcount").alias("headcount"), F.sum("exits").alias("exits"),
                                               F.sum("voluntary_exits").alias("voluntary_exits"))
    w = Window.partitionBy(*by).orderBy("month_end").rowsBetween(-11, 0)
    return (
        m.withColumn("_months", F.count("*").over(w))
        .withColumn("exits_12m", F.sum("exits").over(w))
        .withColumn("avg_headcount_12m", F.avg("headcount").over(w))
        .withColumn("attrition_12m", F.col("exits_12m") / F.col("avg_headcount_12m"))
        .withColumn("voluntary_attrition_12m", F.sum("voluntary_exits").over(w) / F.col("avg_headcount_12m"))
        .where("_months = 12").drop("_months")
    )
