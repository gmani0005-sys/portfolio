"""Tests for the control-tower logic shared by the Databricks pipeline and the local replay."""
import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from pyspark.sql import functions as F

from control_tower import risk, transforms as t
from control_tower.rules import contract_rules, sla_rules, stage_plan

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("ct_simulate_events", ROOT / "scripts" / "simulate_events.py")
_sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sim)


@pytest.fixture(scope="module")
def sim():
    return _sim.simulate(days=2, orders_per_day=250, seed=3)


@pytest.fixture(scope="module")
def events(spark, sim):
    raw = spark.createDataFrame([json.dumps(e) for e in sim[0]], "string")
    parsed = t.parse_events(spark.read.schema(t.EVENT_SCHEMA).json(raw.rdd.map(lambda r: r[0])))
    return parsed.cache()


def make_event(order="ORD-0000001", seq=1, etype="CREATED", ts="2026-11-23T10:00:00Z", service="Express",
               promised="2026-11-24T10:00:00Z", enq=None, eid=None, **kw):
    e = {"event_id": eid or f"{order}-{seq}", "order_id": order, "sequence_no": seq, "event_type": etype,
         "event_ts": ts, "channel": "App", "service_level": service, "region": "South", "warehouse_id": "DC-CHENNAI",
         "carrier": None, "order_value": 100.0, "promised_delivery_ts": promised, "delivery_attempts": None,
         "schema_version": 1, "_enqueued_ts": enq or ts}
    e.update(kw)
    return e


def to_df(spark, rows):
    return t.parse_events(spark.createDataFrame(rows, t.EVENT_SCHEMA))


# ---------------- rules and contract ----------------

def test_stage_plan_matches_promise_buffers():
    rules = sla_rules()
    for service, hours in rules["promise_hours"].items():
        total = sum(r["expected_minutes"] for r in stage_plan() if r["service_level"] == service and r["stage"] == "CREATED") \
            + next(r["remaining_after_minutes"] for r in stage_plan() if r["service_level"] == service and r["stage"] == "CREATED")
        assert total < hours * 60, f"{service} plan leaves no buffer before the promise"


def test_contract_splits_valid_and_rejected(events):
    valid, rejected = t.split_contract(events)
    assert valid.count() + rejected.count() == events.count()
    assert rejected.count() > 0 and valid.where(t.valid_condition()).count() == valid.count()
    reasons = {r for row in rejected.select("failed_rules").collect() for r in row[0]}
    assert reasons <= set(contract_rules())


def test_v1_and_v2_events_both_valid(spark):
    v1 = make_event()
    v2 = make_event(seq=2, etype="PAID", schema_version=2, delivery_attempts=0)
    valid, rejected = t.split_contract(to_df(spark, [v1, v2]))
    assert valid.count() == 2 and rejected.count() == 0


# ---------------- dedup and state ----------------

def test_duplicates_removed(events):
    valid, _ = t.split_contract(events)
    d = t.deduplicate(valid, watermark=None)
    assert d.groupBy("event_id").count().where("count > 1").count() == 0
    assert d.count() < valid.count()


def test_late_arrival_does_not_rewind_state(spark):
    rows = [make_event(seq=1, etype="CREATED", ts="2026-11-23T10:00:00Z"),
            make_event(seq=3, etype="PACKED", ts="2026-11-23T12:00:00Z", enq="2026-11-23T12:00:05Z"),
            # PICKED (seq 2) uploaded late by an offline scanner, after PACKED
            make_event(seq=2, etype="PICKED", ts="2026-11-23T11:00:00Z", enq="2026-11-23T14:00:00Z")]
    state = t.current_state(to_df(spark, rows)).first()
    assert state.current_stage == "PACKED"


def test_streaming_dedup_with_watermark(spark, tmp_path):
    src = tmp_path / "stream"
    src.mkdir()
    e = make_event()
    (src / "batch1.json").write_text(json.dumps(e) + "\n" + json.dumps(e) + "\n")
    stream = t.parse_events(spark.readStream.schema(t.EVENT_SCHEMA).json(str(src)))
    out = t.deduplicate(stream)
    assert out.isStreaming
    q = out.writeStream.format("memory").queryName("ct_dedup").trigger(availableNow=True).start()
    q.awaitTermination()
    assert spark.table("ct_dedup").count() == 1


# ---------------- fulfilment fact ----------------

def test_fulfilment_fact_one_row_per_order(events):
    valid, _ = t.split_contract(events)
    fact = t.fulfilment_fact(t.deduplicate(valid, None))
    assert fact.select("order_id").distinct().count() == fact.count()
    assert fact.where("is_delivered AND delivered_ts < created_ts").count() == 0
    assert fact.where("is_on_time IS NOT NULL AND NOT is_delivered").count() == 0


def test_hourly_kpis_reconcile_with_fact(events):
    valid, _ = t.split_contract(events)
    fact = t.fulfilment_fact(t.deduplicate(valid, None))
    k = t.hourly_kpis(fact)
    assert k.agg(F.sum("orders_delivered")).first()[0] == fact.where("is_delivered").count()
    assert k.agg(F.sum("orders_created")).first()[0] == fact.where("created_ts IS NOT NULL").count()


# ---------------- risk scoring ----------------

def score(spark, rows, as_of):
    return risk.snapshot_risk(to_df(spark, rows), as_of, spark).collect()


def test_on_track_order(spark):
    r = score(spark, [make_event(seq=1, etype="CREATED"), make_event(seq=2, etype="PAID", ts="2026-11-23T10:05:00Z")],
              datetime(2026, 11, 23, 10, 30))
    assert r[0].risk_level == "ON_TRACK" and r[0].slack_minutes > 0


def test_silent_stall_detected_without_new_events(spark):
    # Express PAID: max(2.5 x 120, 180) + 180 scan-lag allowance = 480 min with no event
    rows = [make_event(seq=1, etype="CREATED"), make_event(seq=2, etype="PAID", ts="2026-11-23T10:05:00Z")]
    assert score(spark, rows, datetime(2026, 11, 23, 17, 0))[0].risk_level != "STALLED"   # 415 min
    r = score(spark, rows, datetime(2026, 11, 23, 18, 10))[0]                            # 485 min
    assert r.risk_level == "STALLED" and "No progress" in r.risk_reason


def test_stall_floor_applies_to_short_stages(spark):
    # CREATED plan is 10 min, but no stall is raised before the 180-minute floor
    rows = [make_event(seq=1, etype="CREATED", service="Standard", promised="2026-11-26T10:00:00Z")]
    assert score(spark, rows, datetime(2026, 11, 23, 12, 50))[0].risk_level == "ON_TRACK"   # 170 min
    assert score(spark, rows, datetime(2026, 11, 23, 13, 10))[0].risk_level == "STALLED"    # 190 min


def test_at_risk_when_projection_exceeds_promise(spark):
    # Express order shipped late: 20h after creation, 480+180 min still planned -> projected after the 24h promise
    rows = [make_event(seq=i + 1, etype=s, ts=(datetime(2026, 11, 23, 10) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            for i, (s, h) in enumerate([("CREATED", 0), ("PAID", 0.1), ("PICKED", 2), ("PACKED", 3), ("SHIPPED", 20)])]
    r = score(spark, rows, datetime(2026, 11, 24, 6, 30))[0]
    assert r.risk_level == "AT_RISK" and r.slack_minutes < 0


def test_breached_and_terminal_orders(spark):
    open_rows = [make_event(seq=1, etype="CREATED")]
    assert score(spark, open_rows, datetime(2026, 11, 24, 11))[0].risk_level == "BREACHED"
    done = open_rows + [make_event(seq=2, etype="DELIVERED", ts="2026-11-23T20:00:00Z")]
    assert score(spark, done, datetime(2026, 11, 24, 11)) == []


def test_risk_only_sees_events_already_received(spark):
    rows = [make_event(seq=1, etype="CREATED"),
            make_event(seq=2, etype="DELIVERED", ts="2026-11-23T20:00:00Z", enq="2026-11-24T12:00:00Z")]
    # at 11:00 next day the delivery scan has not reached the broker yet -> order looks breached
    assert score(spark, rows, datetime(2026, 11, 24, 11))[0].risk_level == "BREACHED"


def test_dimensions_cover_facts(events):
    valid, _ = t.split_contract(events)
    clean = t.deduplicate(valid, None)
    fact = t.fulfilment_fact(clean)
    wh = t.dim_warehouse(clean)
    assert wh.select("warehouse_id").distinct().count() == wh.count()
    assert fact.join(wh, "warehouse_id", "left_anti").count() == 0
    dd = t.dim_date(fact)
    assert fact.join(dd.withColumnRenamed("date", "order_date"), "order_date", "left_anti").count() == 0
    assert "date" in t.hourly_kpis(fact).columns
