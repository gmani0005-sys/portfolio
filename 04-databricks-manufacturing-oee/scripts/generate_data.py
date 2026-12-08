"""
Generate synthetic machine telemetry (JSON lines) and a machine master (CSV).

One event per machine per minute with state, counters and sensor readings.
The feed contains the defects real IoT gateways produce:
  * duplicate events (gateway retries)       -> deduplicated within a watermark
  * sensor glitches (temperature 999.0)      -> dropped by an expectation
  * events with no machine_id                -> dropped by an expectation
  * gradual overheating on one machine       -> caught by anomaly detection

Usage:
    python scripts/generate_data.py --days 3 --out data/sample
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

PLANTS = {"Chennai": ["Line-A", "Line-B"], "Pune": ["Line-C"]}
TYPES = {"CNC": 12.0, "Press": 20.0, "Packer": 30.0}  # ideal units per minute


def machines(seed: int = 1) -> list[dict]:
    rng = random.Random(seed)
    out, n = [], 1
    for plant, lines in PLANTS.items():
        for line in lines:
            for mtype, rate in TYPES.items():
                out.append({
                    "machine_id": f"M{n:03d}", "plant": plant, "line": line,
                    "machine_type": mtype, "ideal_rate_per_min": rate,
                    "commissioned_on": f"20{rng.randint(15, 23)}-0{rng.randint(1, 9)}-01",
                })
                n += 1
    return out


def telemetry(machine_rows: list[dict], days: int = 3, seed: int = 7,
              start: datetime = datetime(2026, 11, 1)) -> list[dict]:
    rng = random.Random(seed)
    events = []
    hot_machine = machine_rows[4]["machine_id"]
    total_minutes = days * 24 * 60
    for m in machine_rows:
        rate = m["ideal_rate_per_min"]
        down_until = -1
        for minute in range(total_minutes):
            ts = start + timedelta(minutes=minute)
            hour = ts.hour
            if hour in (6, 14, 22) and ts.minute < 30:
                state = "PLANNED_STOP"  # shift changeover / cleaning
            elif minute < down_until:
                state = "DOWN"
            elif rng.random() < 0.002:
                down_until = minute + rng.randint(10, 60)  # breakdown
                state = "DOWN"
            elif rng.random() < 0.04:
                state = "IDLE"  # starved / blocked
            else:
                state = "RUNNING"

            produced = int(rate * rng.uniform(0.75, 1.0)) if state == "RUNNING" else 0
            rejects = sum(rng.random() < 0.02 for _ in range(produced))
            base_temp = {"CNC": 55, "Press": 48, "Packer": 38}[m["machine_type"]]
            temp = base_temp + rng.gauss(0, 1.5) + (8 if state == "RUNNING" else 0)
            if m["machine_id"] == hot_machine and minute > total_minutes * 0.8:
                temp += 25 * math.sin(min(1.0, (minute - total_minutes * 0.8) / 200) * math.pi / 2)

            ev = {
                "machine_id": m["machine_id"],
                "event_ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "state": state,
                "good_count": produced - rejects,
                "reject_count": rejects,
                "temperature_c": round(temp, 2),
                "vibration_mm_s": round(abs(rng.gauss(2.0 if state == "RUNNING" else 0.3, 0.4)), 3),
            }
            if rng.random() < 0.001:
                ev["temperature_c"] = 999.0  # sensor glitch
            if rng.random() < 0.0005:
                ev["machine_id"] = None  # gateway lost the tag
            events.append(ev)
            if rng.random() < 0.003:
                events.append(dict(ev))  # gateway retry -> exact duplicate
    rng.shuffle(events)  # IoT data arrives out of order
    return events


def write(out: Path, days: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    mrows = machines()
    with open(out / "machines.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(mrows[0]))
        w.writeheader()
        w.writerows(mrows)
    events = telemetry(mrows, days=days)
    tdir = out / "telemetry"
    tdir.mkdir(exist_ok=True)
    chunk = 20_000
    for i in range(0, len(events), chunk):
        with open(tdir / f"telemetry_{i // chunk:03d}.json", "w") as fh:
            fh.writelines(json.dumps(e) + "\n" for e in events[i:i + chunk])
    print(f"machines {len(mrows)} | telemetry events {len(events):,} in {math.ceil(len(events) / chunk)} files")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "sample")
    a = p.parse_args()
    write(a.out, a.days)
