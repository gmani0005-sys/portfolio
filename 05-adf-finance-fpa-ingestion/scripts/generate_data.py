"""
Generate synthetic finance data: chart of accounts, cost centres, GL journal
lines (actuals) and the annual budget, for an Indian fiscal year (April-March).

Actuals run April-November (8 closed months). The budget covers all 12 months.
A few journal lines carry an unmapped cost centre, which the load procedure
must quarantine rather than post.

Usage:
    python scripts/generate_data.py --out data/sample
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ACCOUNTS = [
    ("4000", "Product Revenue", "Revenue"), ("4100", "Services Revenue", "Revenue"),
    ("5000", "Cost of Goods Sold", "COGS"), ("5100", "Freight & Logistics", "COGS"),
    ("6000", "Salaries & Wages", "Opex"), ("6100", "Contractors", "Opex"),
    ("6200", "Travel", "Opex"), ("6300", "Software & Cloud", "Opex"),
    ("6400", "Marketing", "Opex"), ("6500", "Facilities", "Opex"),
]
COST_CENTRES = [
    ("CC100", "Sales - North", "Sales"), ("CC110", "Sales - South", "Sales"),
    ("CC200", "Operations", "Operations"), ("CC300", "Engineering", "Technology"),
    ("CC400", "Finance & Admin", "G&A"), ("CC500", "Marketing", "Marketing"),
]
# Monthly budget in INR lakh by (account group, cost centre)
BASE = {
    "4000": {"CC100": 180, "CC110": 150}, "4100": {"CC100": 40, "CC110": 35},
    "5000": {"CC200": 160}, "5100": {"CC200": 22},
    "6000": {"CC100": 30, "CC110": 26, "CC200": 40, "CC300": 55, "CC400": 18, "CC500": 12},
    "6100": {"CC300": 15, "CC200": 6}, "6200": {"CC100": 6, "CC110": 5, "CC300": 2},
    "6300": {"CC300": 14, "CC400": 3}, "6400": {"CC500": 20}, "6500": {"CC400": 9},
}
FY_START = date(2026, 4, 1)
CLOSED_MONTHS = 8  # April .. November


def month_start(i: int) -> date:
    m = FY_START.month - 1 + i
    return date(FY_START.year + m // 12, m % 12 + 1, 1)


def generate(seed: int = 2026) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    accounts = [{"account_code": a, "account_name": n, "account_group": g} for a, n, g in ACCOUNTS]
    ccs = [{"cost_centre_code": c, "cost_centre_name": n, "function": f} for c, n, f in COST_CENTRES]
    seasonality = [0.85, 0.9, 0.95, 1.0, 1.0, 1.05, 1.1, 1.15, 1.0, 1.0, 1.05, 1.2]

    budget, gl = [], []
    line = 0
    for i in range(12):
        period = month_start(i)
        for acct, by_cc in BASE.items():
            for cc, lakh in by_cc.items():
                amount = round(lakh * 100_000 * seasonality[i], 2)
                budget.append({"period_start": period.isoformat(), "account_code": acct,
                               "cost_centre_code": cc, "budget_amount": amount, "budget_version": "FY27-B1"})
                if i >= CLOSED_MONTHS:
                    continue
                # actuals drift from budget: revenue slightly behind, contractors and travel overspend
                drift = {"4000": 0.93, "4100": 1.04, "5000": 0.96, "6100": 1.35, "6200": 1.22, "6400": 0.8}.get(acct, 1.0)
                actual_total = amount * drift * rng.uniform(0.94, 1.06)
                n_lines = rng.randint(3, 8)
                weights = [rng.random() for _ in range(n_lines)]
                for w in weights:
                    line += 1
                    posted = period + timedelta(days=rng.randint(0, 27))
                    gl.append({
                        "journal_line_id": f"JL{line:07d}",
                        "posting_date": posted.isoformat(),
                        "account_code": acct,
                        "cost_centre_code": cc if rng.random() > 0.004 else "CC999",  # unmapped
                        "amount": round(actual_total * w / sum(weights), 2),
                        "currency": "INR",
                        "modified_at": f"{posted.isoformat()} {rng.randint(8, 19):02d}:{rng.randint(0, 59):02d}:00",
                    })
    return {"dim_account": accounts, "dim_cost_centre": ccs, "gl_journal_lines": gl, "budget": budget}


def write(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in generate().items():
        with open(out / f"{name}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{name:18s} {len(rows):>6,} rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "sample")
    write(p.parse_args().out)
