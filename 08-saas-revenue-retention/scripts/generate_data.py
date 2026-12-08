"""
Synthetic B2B SaaS subscription data: customers and monthly recurring revenue (MRR).

Built-in stories the dashboard should surface:
  * a July 2026 SMB price increase -> SMB churn rises for the following months
  * Enterprise expansion is strong (seat growth), APAC grows fastest
  * churn reasons differ by segment (price for SMB, features for Enterprise)

Outputs a star schema in data/: dim_customer.csv, fact_mrr_monthly.csv

    python scripts/generate_data.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "data"
MONTHS = pd.period_range("2024-12", "2026-11", freq="M")
SEGMENTS = {  # new logos / month, base MRR (lognormal mean), monthly churn, expansion prob, contraction prob
    "SMB":         dict(new=55, mrr=np.log(450),   churn=0.022, exp=0.05, con=0.025),
    "Mid-Market":  dict(new=18, mrr=np.log(2600),  churn=0.011, exp=0.07, con=0.020),
    "Enterprise":  dict(new=4,  mrr=np.log(14000), churn=0.004, exp=0.09, con=0.015),
}
REGIONS = {"North America": 0.40, "EMEA": 0.28, "APAC": 0.17, "India": 0.15}
PLAN = {"SMB": ["Starter", "Growth"], "Mid-Market": ["Growth", "Scale"], "Enterprise": ["Scale", "Enterprise"]}
CHANNELS = ["Inbound", "Outbound", "Partner"]
REASONS = {
    "SMB": (["Price", "Business closed", "Poor onboarding", "Competitor", "Missing features"], [0.34, 0.22, 0.18, 0.16, 0.10]),
    "Mid-Market": (["Competitor", "Missing features", "Price", "Poor onboarding", "Business closed"], [0.30, 0.26, 0.18, 0.16, 0.10]),
    "Enterprise": (["Missing features", "Competitor", "Consolidation", "Price", "Poor onboarding"], [0.36, 0.26, 0.20, 0.10, 0.08]),
}


def generate(seed: int = 8):
    rng = np.random.default_rng(seed)
    customers, rows = [], []
    active: dict[str, dict] = {}
    cid = 0
    price_change = pd.Period("2026-07", "M")
    # existing customer base on day one (signed 2022-2024), so growth rates look like a real business
    for seg_name, seg in SEGMENTS.items():
        for _ in range(int(seg["new"] * 14)):
            cid += 1
            region = rng.choice(list(REGIONS), p=list(REGIONS.values()))
            start = pd.Period("2022-01", "M") + int(rng.integers(0, 35))
            c = {"customer_id": f"C{cid:05d}", "customer_name": f"Account {cid:05d}", "segment": seg_name,
                 "region": region, "plan": rng.choice(PLAN[seg_name], p=[0.6, 0.4]),
                 "acquisition_channel": rng.choice(CHANNELS, p=[0.5, 0.3, 0.2] if seg_name != "Enterprise" else [0.2, 0.6, 0.2]),
                 "start_month": str(start), "churn_month": None, "churn_reason": None,
                 "mrr": float(rng.lognormal(seg["mrr"], 0.45)) * (1 + 0.01 * (MONTHS[0] - start).n)}
            customers.append(c)
            active[c["customer_id"]] = c
    for mi, month in enumerate(MONTHS):
        # 1) existing customers: churn / expand / contract
        for c_id, c in list(active.items()):
            seg = SEGMENTS[c["segment"]]
            churn_p = seg["churn"]
            if c["segment"] == "SMB" and month >= price_change:
                churn_p *= 1.9 if month <= price_change + 3 else 1.4       # price-increase shock, then easing
            if c["region"] == "APAC":
                churn_p *= 0.8
            r = rng.random()
            if r < churn_p:
                c["churn_month"] = str(month)
                reasons, w = REASONS[c["segment"]]
                c["churn_reason"] = "Price" if (c["segment"] == "SMB" and month >= price_change and rng.random() < 0.45) \
                    else rng.choice(reasons, p=w)
                del active[c_id]
                continue
            exp_p = seg["exp"] * (1.35 if c["region"] == "APAC" else 1.0)
            if r < churn_p + exp_p:
                c["mrr"] *= 1 + rng.uniform(0.08, 0.35)
            elif r < churn_p + exp_p + seg["con"]:
                c["mrr"] *= 1 - rng.uniform(0.05, 0.30)
            if c["segment"] == "SMB" and month == price_change:
                c["mrr"] *= 1.12                                               # the price increase itself
            rows.append((c_id, str(month), round(c["mrr"], 2)))
        if mi == 0:
            continue  # day one: the existing base only
        # 2) new logos (growing over time, APAC accelerating)
        for seg_name, seg in SEGMENTS.items():
            n = rng.poisson(seg["new"] * (1 + 0.012 * mi))
            for _ in range(n):
                cid += 1
                region = rng.choice(list(REGIONS), p=list(REGIONS.values()))
                c = {"customer_id": f"C{cid:05d}", "customer_name": f"Account {cid:05d}", "segment": seg_name,
                     "region": region, "plan": rng.choice(PLAN[seg_name], p=[0.6, 0.4]),
                     "acquisition_channel": rng.choice(CHANNELS, p=[0.5, 0.3, 0.2] if seg_name != "Enterprise" else [0.2, 0.6, 0.2]),
                     "start_month": str(month), "churn_month": None, "churn_reason": None,
                     "mrr": float(rng.lognormal(seg["mrr"], 0.45))}
                customers.append(c)
                active[c["customer_id"]] = c
                rows.append((c["customer_id"], str(month), round(c["mrr"], 2)))
    # health signals for currently active customers (usage + support), used for the at-risk list
    for c in customers:
        if c["churn_month"] is None:
            base = 72 - (12 if c["segment"] == "SMB" else 0) + rng.normal(0, 14)
            c["health_score"] = int(np.clip(base, 5, 99))
            c["active_users_pct"] = round(float(np.clip(c["health_score"] / 100 + rng.normal(0, 0.08), 0.05, 1.0)), 2)
            c["open_tickets"] = int(rng.poisson(1 + (100 - c["health_score"]) / 25))
        else:
            c["health_score"] = c["active_users_pct"] = c["open_tickets"] = None
    dim = pd.DataFrame(customers).drop(columns=["mrr"])
    fact = pd.DataFrame(rows, columns=["customer_id", "month", "mrr"])
    return dim, fact


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    dim, fact = generate()
    dim.to_csv(OUT / "dim_customer.csv", index=False)
    fact.to_csv(OUT / "fact_mrr_monthly.csv", index=False)
    print(f"customers {len(dim):,} | MRR rows {len(fact):,} | active now {dim.churn_month.isna().sum():,}")
