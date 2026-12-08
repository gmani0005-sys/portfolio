"""Unit tests for the OEE transformations (same functions the Lakeflow pipeline imports)."""
import importlib.util
from datetime import datetime
from pathlib import Path

import pytest
from pyspark.sql import functions as F

_spec = importlib.util.spec_from_file_location(
    "oee_generate_data", Path(__file__).resolve().parent.parent / "scripts" / "generate_data.py")
_gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gen)
machines = _gen.machines
telemetry = _gen.telemetry

from manufacturing_oee import transforms as t  # noqa: E402


@pytest.fixture(scope="module")
def data(spark):
    m = machines()
    ev = telemetry(m, days=1, seed=11)
    raw = spark.createDataFrame(ev, schema=t.TELEMETRY_SCHEMA)
    return {"machines": spark.createDataFrame(m), "raw": raw}


@pytest.fixture(scope="module")
def silver(data):
    return t.deduplicate_events(t.apply_drop_rules(t.parse_telemetry(data["raw"])), watermark=None).cache()


def test_drop_rules_remove_glitches_and_untagged_events(silver):
    assert silver.where("machine_id IS NULL").count() == 0
    assert silver.where("temperature_c > 200").count() == 0


def test_dedup_leaves_one_event_per_machine_minute(silver):
    assert silver.groupBy("machine_id", "event_ts").count().where("count > 1").count() == 0


def test_warn_rules_hold_on_clean_data(silver):
    for name, cond in t.DQ_WARN_RULES.items():
        assert silver.where(f"NOT ({cond})").count() == 0, name


def test_oee_components_are_valid_ratios(silver, data):
    oee = t.oee_hourly(silver, data["machines"])
    for c in ["availability", "performance", "quality", "oee"]:
        assert oee.where(f"{c} < 0 OR {c} > 1").count() == 0, c
    bad = oee.where("abs(oee - availability * performance * quality) > 1e-9").count()
    assert bad == 0


def test_oee_grain_is_machine_hour(silver, data):
    oee = t.oee_hourly(silver, data["machines"])
    assert oee.groupBy("machine_id", "event_hour").count().where("count > 1").count() == 0
    assert oee.select("machine_id").distinct().count() == 9


def test_planned_stop_is_excluded_from_availability(spark):
    rows = [("M001", "2026-11-01T06:00:00Z", "PLANNED_STOP", 0, 0, 50.0, 0.1),
            ("M001", "2026-11-01T06:01:00Z", "RUNNING", 9, 1, 60.0, 2.0),
            ("M001", "2026-11-01T06:02:00Z", "DOWN", 0, 0, 52.0, 0.2)]
    ev = t.parse_telemetry(spark.createDataFrame(rows, schema=t.TELEMETRY_SCHEMA))
    m = spark.createDataFrame([{"machine_id": "M001", "plant": "Chennai", "line": "Line-A",
                                "machine_type": "CNC", "ideal_rate_per_min": 10.0}])
    r = t.oee_hourly(ev, m).first()
    assert r.planned_minutes == 2 and r.run_minutes == 1
    assert r.availability == pytest.approx(0.5)
    assert r.performance == pytest.approx(1.0)   # 10 units / (10 per min x 1 min)
    assert r.quality == pytest.approx(0.9)
    assert r.oee == pytest.approx(0.45)
    assert r.shift == "A"


def test_night_shift_belongs_to_previous_production_date(spark):
    rows = [("M001", "2026-11-02T03:00:00Z", "RUNNING", 10, 0, 60.0, 2.0)]
    ev = t.parse_telemetry(spark.createDataFrame(rows, schema=t.TELEMETRY_SCHEMA))
    m = spark.createDataFrame([{"machine_id": "M001", "plant": "Pune", "line": "Line-C",
                                "machine_type": "CNC", "ideal_rate_per_min": 10.0}])
    r = t.oee_hourly(ev, m).first()
    assert r.shift == "C" and str(r.production_date) == "2026-11-01"


def test_overheating_machine_is_flagged(spark):
    m = machines()
    ev = telemetry(m, days=2, seed=3)
    df = t.apply_drop_rules(t.parse_telemetry(spark.createDataFrame(ev, schema=t.TELEMETRY_SCHEMA)))
    anomalies = t.temperature_anomalies(df)
    by_machine = {r.machine_id: r["count"] for r in anomalies.groupBy("machine_id").count().collect()}
    hot = m[4]["machine_id"]
    assert hot in by_machine
    assert by_machine[hot] == max(by_machine.values())


def test_streaming_dedup_uses_watermark(spark, tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    (src / "a.json").write_text('{"machine_id":"M001","event_ts":"2026-11-01T00:00:00Z","state":"RUNNING",'
                                '"good_count":1,"reject_count":0,"temperature_c":50.0,"vibration_mm_s":1.0}\n' * 2)
    stream = spark.readStream.schema(t.TELEMETRY_SCHEMA).json(str(src))
    out = t.deduplicate_events(t.parse_telemetry(stream), watermark="15 minutes")
    assert out.isStreaming
    q = out.writeStream.format("memory").queryName("dedup_test").trigger(availableNow=True).start()
    q.awaitTermination()
    assert spark.table("dedup_test").count() == 1
