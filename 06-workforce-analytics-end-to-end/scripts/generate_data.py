"""
Generate monthly HRIS snapshots: one CSV per month-end, as an HR system export
would deliver them. Employees are hired, promoted, transferred and leave over
time, so the history must be rebuilt as a Type 2 slowly changing dimension.

Defects included on purpose:
  * an employee exported twice in the same snapshot  -> deduplicated
  * blank department on a few rows                   -> defaulted to 'Unassigned'

Usage:
    python scripts/generate_data.py --out data/sample
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

DEPARTMENTS = {"Engineering": 0.35, "Sales": 0.2, "Operations": 0.2, "Customer Success": 0.12,
               "Finance": 0.07, "HR": 0.06}
LOCATIONS = ["Chennai", "Bengaluru", "Pune", "Hyderabad"]
LEVELS = ["L1", "L2", "L3", "L4", "L5"]
EXIT_REASONS_VOL = ["Better Opportunity", "Compensation", "Relocation", "Career Change", "Higher Studies"]
EXIT_REASONS_INV = ["Performance", "Restructuring"]
# monthly voluntary exit probability by department (Sales and CS churn more)
EXIT_P = {"Engineering": 0.010, "Sales": 0.022, "Operations": 0.012, "Customer Success": 0.020,
          "Finance": 0.007, "HR": 0.008}


def month_ends(start: date, months: int) -> list[date]:
    out, y, m = [], start.year, start.month
    for _ in range(months):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        out.append(nxt - timedelta(days=1))
        y, m = nxt.year, nxt.month
    return out


def generate(months: int = 23, initial: int = 600, seed: int = 99) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    next_id = 1
    active: dict[str, dict] = {}

    def new_employee(hire: date) -> dict:
        nonlocal next_id
        dept = rng.choices(list(DEPARTMENTS), list(DEPARTMENTS.values()))[0]
        e = {"employee_id": f"E{next_id:05d}", "full_name": f"Employee {next_id:05d}",
             "gender": rng.choice(["F", "M"]), "department": dept,
             "job_level": rng.choices(LEVELS, [0.35, 0.3, 0.2, 0.1, 0.05])[0],
             "location": rng.choice(LOCATIONS), "hire_date": hire.isoformat(),
             "employment_status": "Active", "termination_date": "", "termination_type": "", "termination_reason": ""}
        next_id += 1
        return e

    first = date(2025, 1, 1)
    for _ in range(initial):
        e = new_employee(first - timedelta(days=rng.randint(30, 3000)))
        active[e["employee_id"]] = e

    snapshots = {}
    for me in month_ends(first, months):
        exported = []
        for eid, e in list(active.items()):
            if e["employment_status"] == "Terminated":
                del active[eid]  # terminated employees appear in one snapshot, then drop out
                continue
            r = rng.random()
            if r < EXIT_P[e["department"]]:
                e.update(employment_status="Terminated", termination_type="Voluntary",
                         termination_date=(me - timedelta(days=rng.randint(0, 25))).isoformat(),
                         termination_reason=rng.choice(EXIT_REASONS_VOL))
            elif r < EXIT_P[e["department"]] + 0.002:
                e.update(employment_status="Terminated", termination_type="Involuntary",
                         termination_date=(me - timedelta(days=rng.randint(0, 25))).isoformat(),
                         termination_reason=rng.choice(EXIT_REASONS_INV))
            elif rng.random() < 0.015 and e["job_level"] != "L5":
                e["job_level"] = LEVELS[LEVELS.index(e["job_level"]) + 1]  # promotion
            elif rng.random() < 0.005:
                e["department"] = rng.choice([d for d in DEPARTMENTS if d != e["department"]])  # transfer
        # growth hiring, front-loaded in the first year
        for _ in range(rng.randint(8, 16) if me.year == 2025 else rng.randint(4, 10)):
            e = new_employee(me - timedelta(days=rng.randint(0, 25)))
            active[e["employee_id"]] = e
        for e in active.values():
            row = dict(e, snapshot_date=me.isoformat())
            if rng.random() < 0.002:
                row["department"] = ""  # missing department in export
            exported.append(row)
            if rng.random() < 0.001:
                exported.append(dict(row))  # duplicate export row
        snapshots[me.isoformat()] = exported
    return snapshots


def write(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    snaps = generate()
    for d, rows in snaps.items():
        with open(out / f"hris_snapshot_{d}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(snaps)} monthly snapshots, {sum(map(len, snaps.values())):,} rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "sample")
    write(p.parse_args().out)
