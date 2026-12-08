"""Unit tests for the workforce transformations used by the Databricks notebooks."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest
from pyspark.sql import functions as F

_spec = importlib.util.spec_from_file_location(
    "workforce_generate_data", Path(__file__).resolve().parent.parent / "scripts" / "generate_data.py")
_gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gen)
generate = _gen.generate

from workforce import transforms as t  # noqa: E402

COLS = ["employee_id", "full_name", "gender", "department", "job_level", "location", "hire_date",
        "employment_status", "termination_date", "termination_type", "termination_reason", "snapshot_date"]


@pytest.fixture(scope="module")
def snapshots(spark):
    snaps = generate(months=8, initial=150, seed=5)
    rows = [[str(r[c]) for c in COLS] for rows in snaps.values() for r in rows]
    raw = spark.createDataFrame(rows, schema=", ".join(f"{c} STRING" for c in COLS))
    return t.clean_snapshots(raw).cache()


@pytest.fixture(scope="module")
def dim(snapshots):
    return t.build_scd2(snapshots).cache()


def test_cleaning_removes_duplicates_and_blank_departments(snapshots):
    assert snapshots.groupBy("employee_id", "snapshot_date").count().where("count > 1").count() == 0
    assert snapshots.where("department IS NULL OR department = ''").count() == 0


def test_blank_department_inherits_last_known_value(spark):
    raw = spark.createDataFrame([
        ("E1", "A", "F", "Sales", "L1", "Pune", "2024-01-10", "Active", "", "", "", "2025-01-31"),
        ("E1", "A", "F", "",      "L1", "Pune", "2024-01-10", "Active", "", "", "", "2025-02-28"),
    ], schema=", ".join(f"{c} STRING" for c in COLS))
    out = t.build_scd2(t.clean_snapshots(raw)).collect()
    assert len(out) == 1 and out[0].department == "Sales"  # no spurious version


def test_one_open_version_per_employee(dim):
    assert dim.where("is_current").groupBy("employee_id").count().where("count > 1").count() == 0
    assert dim.select("employee_id").distinct().count() == dim.where("is_current").count()


def test_versions_do_not_overlap_or_leave_gaps(dim):
    from pyspark.sql import Window
    w = Window.partitionBy("employee_id").orderBy("valid_from")
    chk = dim.withColumn("next_from", F.lead("valid_from").over(w)).where("next_from IS NOT NULL")
    assert chk.where("date_add(valid_to, 1) <> next_from").count() == 0
    assert dim.where("valid_to < valid_from").count() == 0


def test_promotion_creates_new_version(spark):
    raw = spark.createDataFrame([
        ("E1", "A", "F", "Sales", "L1", "Pune", "2024-01-10", "Active", "", "", "", "2025-01-31"),
        ("E1", "A", "F", "Sales", "L2", "Pune", "2024-01-10", "Active", "", "", "", "2025-02-28"),
    ], schema=", ".join(f"{c} STRING" for c in COLS))
    out = sorted(t.build_scd2(t.clean_snapshots(raw)).collect(), key=lambda r: r.valid_from)
    assert [r.job_level for r in out] == ["L1", "L2"]
    assert out[0].valid_from == date(2024, 1, 10) and out[0].valid_to == date(2025, 2, 27)
    assert out[1].is_current and not out[0].is_current


def test_incremental_equals_full_rebuild(spark, snapshots, dim, tmp_path):
    """The monthly job (one snapshot at a time) must reproduce the full history exactly."""
    dates = sorted(r[0] for r in snapshots.select("snapshot_date").distinct().collect())
    running = spark.createDataFrame([], dim.schema)
    for i, d in enumerate(dates):
        # persist each month like the production job does (Delta in Databricks)
        t.scd2_incremental(running, snapshots.where(F.col("snapshot_date") == d)).write.parquet(str(tmp_path / f"v{i}"))
        running = spark.read.parquet(str(tmp_path / f"v{i}"))
    key = ["employee_version_key"]
    assert running.count() == dim.count()
    assert running.exceptAll(dim).count() == 0 and dim.exceptAll(running).count() == 0, \
        running.exceptAll(dim).orderBy(*key).limit(5).collect()


def test_headcount_flow_reconciles(spark, dim, snapshots):
    """headcount(m) = headcount(m-1) + hires(m) - exits(m)"""
    months = snapshots.select(F.col("snapshot_date").alias("month_end")).distinct()
    monthly = t.workforce_monthly(dim, months)
    tot = {r.month_end: r for r in monthly.groupBy("month_end").agg(
        F.sum("headcount").alias("hc"), F.sum("hires").alias("h"), F.sum("exits").alias("x")).collect()}
    ordered = sorted(tot)
    for prev, cur in zip(ordered, ordered[1:]):
        assert tot[cur].hc == tot[prev].hc + tot[cur].h - tot[cur].x, cur


def test_headcount_matches_active_rows_in_snapshot(dim, snapshots):
    last = snapshots.select(F.max("snapshot_date")).first()[0]
    active_in_export = snapshots.where((F.col("snapshot_date") == last) & (F.col("employment_status") == "Active")).count()
    monthly = t.workforce_monthly(dim, snapshots.select(F.col("snapshot_date").alias("month_end")).distinct())
    hc = monthly.where(F.col("month_end") == last).agg(F.sum("headcount")).first()[0]
    assert hc == active_in_export


def test_rolling_attrition_definition(spark):
    rows = [(date(2025, m, 28), "Sales", "Pune", "L1", 100, 0, 2, 2) for m in range(1, 13)]
    monthly = spark.createDataFrame(rows, "month_end DATE, department STRING, location STRING, job_level STRING, "
                                          "headcount INT, hires INT, exits INT, voluntary_exits INT")
    r = t.rolling_attrition(monthly).collect()
    assert len(r) == 1  # only months with a full 12-month window
    assert r[0].attrition_12m == pytest.approx(24 / 100)
