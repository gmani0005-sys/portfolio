"""
Order Management System event simulator.

Emits order lifecycle events as the OMS would publish them to Event Hubs,
with the realities a streaming platform must handle:

  * at-least-once delivery      -> ~1% duplicate events
  * out-of-order / late arrival -> warehouse scanners buffer offline (up to 3h)
  * schema evolution            -> some producers already send v2 (delivery_attempts)
  * bad records                 -> ~0.3% violate the contract
  * operational incidents       -> a picking backlog at DC-PUNE on day 2,
                                   a carrier delay in the East, and silent stalls
                                   (orders that stop emitting events)

Each event carries `_enqueued_ts` (when it reached the broker), which is what a
real-time consumer actually sees. Ground truth (actual delivery time) is written
separately so the risk model can be evaluated honestly.

Usage:
    python scripts/simulate_events.py --days 3 --orders-per-day 700 --out data/sample
"""

from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RULES = yaml.safe_load((ROOT / "config" / "sla_rules.yaml").read_text())
STAGES = RULES["stages"]

WAREHOUSE = {"North": "DC-DELHI", "South": "DC-CHENNAI", "West": "DC-PUNE", "East": "DC-KOLKATA"}
CARRIERS = ["SwiftShip", "RoadRunner", "MetroCargo"]
START = datetime(2026, 11, 23, 0, 0, 0)


def fmt(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def simulate(days: int = 3, orders_per_day: int = 700, seed: int = 17):
    rng = random.Random(seed)
    end = START + timedelta(days=days)
    events, truth = [], []
    n_orders = days * orders_per_day

    for i in range(1, n_orders + 1):
        # demand peaks in the evening (IST): weight hours
        day = rng.randrange(days)
        hour = rng.choices(range(24), weights=[1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6, 6, 6, 6, 7, 8, 9, 10, 10, 9, 6, 3, 2])[0]
        created = START + timedelta(days=day, hours=hour, minutes=rng.randrange(60), seconds=rng.randrange(60))
        region = rng.choices(list(WAREHOUSE), weights=[0.3, 0.3, 0.25, 0.15])[0]
        service = rng.choices(["Express", "Standard"], weights=[0.35, 0.65])[0]
        carrier = rng.choices(CARRIERS, weights=[0.45, 0.30, 0.25])[0]
        promised = created + timedelta(hours=RULES["promise_hours"][service])
        base = {
            "order_id": f"ORD-{i:07d}",
            "channel": rng.choices(["Web", "App", "Marketplace"], weights=[0.35, 0.45, 0.20])[0],
            "service_level": service, "region": region, "warehouse_id": WAREHOUSE[region],
            "order_value": round(rng.lognormvariate(7.3, 0.7), 2),
            "promised_delivery_ts": fmt(promised),
        }

        # walk the lifecycle with realistic stage durations
        t = created
        stalled = rng.random() < 0.02                       # order silently stops for many hours
        stall_stage = rng.choice(STAGES[1:5]) if stalled else None
        cancelled = rng.random() < 0.02
        timeline, incident = [], ("stall" if stalled else None)
        for stage in STAGES:
            timeline.append((stage, t))
            if stage == "DELIVERED":
                break
            if cancelled and stage == "PAID":
                timeline.append(("CANCELLED", t + timedelta(minutes=rng.randint(5, 90))))
                break
            exp = RULES["expected_minutes"][service][stage]
            mult = rng.lognormvariate(-0.25, 0.35)            # median ~0.78x plan
            # incident 1: picking backlog at DC-PUNE, day 2 between 12:00 and 20:00
            if (stage == "PAID" and WAREHOUSE[region] == "DC-PUNE"
                    and START + timedelta(days=1, hours=12) <= t <= START + timedelta(days=1, hours=20)):
                mult *= rng.uniform(3.0, 5.0)
                incident = "pune_backlog"
            # incident 2: RoadRunner line-haul delays into the East
            if stage == "SHIPPED" and carrier == "RoadRunner" and region == "East":
                mult *= rng.uniform(1.6, 2.4)
                incident = incident or "eastern_carrier"
            if stage == stall_stage:
                mult *= rng.uniform(5, 9)
            t = t + timedelta(minutes=exp * mult)

        delivered_ts = next((ts for st, ts in timeline if st == "DELIVERED"), None)
        truth.append({
            "order_id": base["order_id"], "service_level": service, "region": region, "carrier": carrier,
            "created_ts": fmt(created), "promised_delivery_ts": fmt(promised),
            "delivered_ts": fmt(delivered_ts) if delivered_ts else None,
            "cancelled": cancelled, "late": bool(delivered_ts and delivered_ts > promised),
            "incident": incident,
        })

        for seq, (stage, ts) in enumerate(timeline, start=1):
            if ts > end:
                break                                        # simulation window ends: order still open
            # late arrival: scanner offline buffering, worse in the warehouse stages
            lag = timedelta(seconds=rng.randint(1, 45))
            if stage in ("PICKED", "PACKED") and rng.random() < 0.05:
                lag = timedelta(minutes=rng.randint(10, 180))
            v2 = rng.random() < 0.3
            ev = dict(base, event_id=str(uuid.UUID(int=rng.getrandbits(128))), sequence_no=seq,
                      event_type=stage, event_ts=fmt(ts),
                      carrier=carrier if stage in ("SHIPPED", "OUT_FOR_DELIVERY", "DELIVERED") else None,
                      schema_version=2 if v2 else 1, _enqueued_ts=fmt(ts + lag))
            if v2:
                ev["delivery_attempts"] = 1 if stage == "DELIVERED" else 0
            if rng.random() < 0.003:                         # contract violation
                ev[rng.choice(["order_id", "event_type"])] = rng.choice([None, "UNKNOWN"])
            events.append(ev)
            if rng.random() < 0.01:                          # at-least-once: retry duplicate
                events.append(dict(ev, _enqueued_ts=fmt(ts + lag + timedelta(seconds=rng.randint(1, 30)))))

    events.sort(key=lambda e: e["_enqueued_ts"])             # broker order = arrival order
    return events, truth


def write(out: Path, days: int, orders_per_day: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    events, truth = simulate(days, orders_per_day)
    with open(out / "order_events.jsonl", "w") as fh:
        fh.writelines(json.dumps(e) + "\n" for e in events)
    with open(out / "ground_truth.jsonl", "w") as fh:
        fh.writelines(json.dumps(t) + "\n" for t in truth)
    late = sum(t["late"] for t in truth)
    print(f"{len(truth):,} orders | {len(events):,} events | {late} delivered late")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--orders-per-day", type=int, default=700)
    p.add_argument("--out", type=Path, default=ROOT / "data" / "sample")
    a = p.parse_args()
    write(a.out, a.days, a.orders_per_day)
