"""
Supply chain inventory: weekly replenishment simulation for SKU x warehouse,
with supplier lead-time variability, plus ABC-XYZ segmentation and supplier OTIF.

Built-in stories:
  * supplier "Apex Components" is unreliable (late, short) -> Electronics A-items stock out
  * slow-moving Apparel and Home items were over-bought -> excess stock and low turns
  * festive season (Oct-Nov) demand peak tests the safety stock

    python scripts/build.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT.parent / "docs" / "11-supply-chain-inventory"
WEEKS = pd.date_range("2025-12-01", periods=52, freq="W-MON")
WARMUP = 12
WAREHOUSES = {"Mumbai DC": 1.0, "Delhi DC": 0.85, "Bengaluru DC": 0.7}
CATEGORIES = {  # skus, weekly demand (lognormal median), unit cost (Rs), demand CV, overstock factor
    "Electronics":   (70, 40, 2400, 0.35, 1.0),
    "Home":          (80, 30, 650, 0.45, 3.0),
    "Grocery":       (100, 160, 90, 0.20, 1.0),
    "Personal Care": (80, 90, 180, 0.25, 1.0),
    "Apparel":       (70, 25, 900, 0.60, 3.5),
}
SUPPLIERS = {  # name: (categories, promised lead time weeks, probability late, probability short-shipped)
    "Apex Components":   (["Electronics"], 3, 0.38, 0.35),
    "Nova Electronics":  (["Electronics"], 2, 0.04, 0.02),
    "HomeCraft":         (["Home"], 3, 0.08, 0.05),
    "UrbanNest":         (["Home"], 3, 0.05, 0.03),
    "FreshFields":       (["Grocery"], 1, 0.03, 0.02),
    "AgroPrime":         (["Grocery"], 1, 0.12, 0.08),
    "GlowLabs":          (["Personal Care"], 2, 0.04, 0.03),
    "PureCare":          (["Personal Care"], 2, 0.10, 0.06),
    "ThreadWorks":       (["Apparel"], 4, 0.14, 0.06),
    "StyleSource":       (["Apparel"], 4, 0.05, 0.03),
}


def season(w: pd.Timestamp) -> float:
    return 1.0 + (0.35 if w.month in (10, 11) else 0.0) + (0.1 if w.month == 12 else 0.0)


def simulate(seed: int = 11):
    rng = np.random.default_rng(seed)
    skus = []
    for cat, (n, dem, cost, cv, over) in CATEGORIES.items():
        sups = [s for s, v in SUPPLIERS.items() if cat in v[0]]
        for i in range(n):
            skus.append({"sku": f"{cat[:3].upper()}-{i + 1:03d}", "category": cat,
                         "supplier": sups[i % len(sups)] if not (cat == "Electronics" and i < 20) else "Apex Components",
                         "unit_cost": round(float(rng.lognormal(np.log(cost), 0.4)), 2),
                         "base_demand": float(rng.lognormal(np.log(dem), 0.9)), "cv": cv * rng.uniform(0.6, 1.5),
                         "over": over if rng.random() < 0.45 else 1.0})
    S = pd.DataFrame(skus)
    rows, pos = [], []
    for wh, scale in WAREHOUSES.items():
        for _, s in S.iterrows():
            promised, p_late, p_short = SUPPLIERS[s.supplier][1:]
            mu = s.base_demand * scale
            ss = 1.28 * s.cv * mu * np.sqrt(promised + 1)              # planned for 90% cycle service on the PROMISED lead time
            rop = mu * (promised + 1) + ss                               # reorder point
            order_qty = max(mu * 4 * s.over, 1)                          # ~4 weeks of demand (more if over-bought)
            decline = 0.55 if s.over > 1 else 1.0                        # over-bought lines: demand fades over the year
            on_hand, pipeline = rop + order_qty / 2, []                  # pipeline: (arrival, qty, due, ordered_at, ordered_qty)
            for t in range(-WARMUP, len(WEEKS)):
                wk = WEEKS[max(t, 0)] - pd.Timedelta(weeks=-min(t, 0))
                trend = 1 - (1 - decline) * max(t, 0) / len(WEEKS)
                demand = max(0.0, rng.normal(mu * season(wk) * trend, s.cv * mu * trend))
                arrived = [p for p in pipeline if p[0] <= t]
                pipeline = [p for p in pipeline if p[0] > t]
                received = sum(p[1] for p in arrived)
                on_hand += received
                served = min(on_hand, demand)
                on_hand -= served
                position = on_hand + sum(p[1] for p in pipeline)
                if position <= rop:
                    late = rng.random() < p_late
                    lt = promised + (int(rng.integers(1, 4)) if late else 0)
                    qty = order_qty * (rng.uniform(0.55, 0.9) if rng.random() < p_short else 1.0)
                    pipeline.append((t + lt, qty, t + promised, t, order_qty))
                if t >= 0:
                    rows.append((wk, wh, s.sku, demand, served, on_hand, on_hand * s.unit_cost, served * s.unit_cost,
                                 (demand - served) * s.unit_cost, received))
                    for p in arrived:
                        pos.append((wk, wh, s.sku, s.supplier, s.category, p[0] <= p[2], p[1] >= 0.98 * p[4], p[0] - p[3], p[2] - p[3]))
    W = pd.DataFrame(rows, columns=["week", "warehouse", "sku", "demand_units", "served_units", "on_hand_units",
                                    "inventory_value", "cogs_value", "lost_sales_value", "received_units"])
    P = pd.DataFrame(pos, columns=["received_week", "warehouse", "sku", "supplier", "category", "on_time", "in_full",
                                   "lead_time_weeks", "promised_weeks"])
    return S, W, P


def segment(S, W):
    """ABC by annual consumption value (80/15/5), XYZ by weekly demand CV (<0.2, <0.4, else)."""
    val = W.groupby("sku")["cogs_value"].sum().sort_values(ascending=False)
    share = val.cumsum() / val.sum()
    abc = pd.Series(np.where(share <= 0.80, "A", np.where(share <= 0.95, "B", "C")), index=val.index)
    cv = W.groupby(["sku", "week"])["demand_units"].sum().groupby("sku").agg(lambda x: x.std() / x.mean())
    xyz = pd.cut(cv, [-1, 0.2, 0.4, 99], labels=["X", "Y", "Z"]).astype(str)
    return S.assign(abc=S.sku.map(abc), xyz=S.sku.map(xyz))


def aggregate(S, W, P):
    S = segment(S, W)
    W = W.merge(S[["sku", "category", "abc", "xyz", "supplier"]], on="sku")
    W["week_s"] = W["week"].dt.strftime("%Y-%m-%d")
    W["stockout"] = (W["served_units"] < W["demand_units"] - 1e-9).astype(int)
    weekly = W.groupby(["week_s", "warehouse", "category"]).agg(
        inventory_value=("inventory_value", "sum"), cogs_value=("cogs_value", "sum"), lost_sales_value=("lost_sales_value", "sum"),
        demand_units=("demand_units", "sum"), served_units=("served_units", "sum"),
        stockout_sku_weeks=("stockout", "sum"), sku_weeks=("sku", "size")).reset_index().rename(columns={"week_s": "week"})
    last8 = W[W["week"] >= W["week"].max() - pd.Timedelta(weeks=7)]
    snap = W[W["week"] == W["week"].max()][["warehouse", "sku", "category", "abc", "xyz", "supplier", "on_hand_units", "inventory_value"]]
    avgd = last8.groupby(["warehouse", "sku"])["demand_units"].mean().rename("avg_weekly_demand")
    snap = snap.join(avgd, on=["warehouse", "sku"])
    snap["weeks_of_cover"] = snap["on_hand_units"] / snap["avg_weekly_demand"].clip(lower=0.1)
    snap["status"] = np.where(snap["weeks_of_cover"] < 1, "Stockout risk", np.where(snap["weeks_of_cover"] > 12, "Excess", "Healthy"))
    snap["excess_value"] = np.where(snap["status"] == "Excess",
                                    (snap["on_hand_units"] - 12 * snap["avg_weekly_demand"]).clip(lower=0) * snap["inventory_value"] / snap["on_hand_units"].clip(lower=1e-9), 0)
    snap["lost_sales_8w"] = snap.join(last8.groupby(["warehouse", "sku"])["lost_sales_value"].sum().rename("l"), on=["warehouse", "sku"])["l"]
    P = P.copy()
    P["month"] = P["received_week"].dt.strftime("%Y-%m")
    sup = P.groupby(["month", "warehouse", "category", "supplier"]).agg(
        receipts=("sku", "size"), on_time=("on_time", "sum"), in_full=("in_full", "sum"),
        otif=("on_time", lambda s: int((s & P.loc[s.index, "in_full"]).sum())),
        lead_time_sum=("lead_time_weeks", "sum"), promised_sum=("promised_weeks", "sum"),
        lead_time_sq=("lead_time_weeks", lambda s: float((s ** 2).sum()))).reset_index()
    return S, weekly, snap, sup


def compact(df):
    return {"cols": list(df.columns), "rows": df.astype(object).where(df.notna(), None).values.tolist()}


def build():
    S, W, P = simulate()
    S, weekly, snap, sup = aggregate(S, W, P)
    d = ROOT / "data"
    d.mkdir(exist_ok=True)
    S.drop(columns=["base_demand", "cv", "over"]).to_csv(d / "dim_sku.csv", index=False)
    W.round({c: 2 for c in W.select_dtypes("number").columns}).to_csv(d / "fact_inventory_weekly.csv", index=False, date_format="%Y-%m-%d")
    P.to_csv(d / "fact_supplier_receipts.csv", index=False, date_format="%Y-%m-%d")
    payload = {"asOf": WEEKS[-1].strftime("%d %b %Y"), "weekly": compact(weekly.round(1)),
               "snapshot": compact(snap.round(2)), "suppliers": compact(sup.round(2))}
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "data.js").write_text("window.DATA = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n")
    return S, W, P, weekly, snap, sup


if __name__ == "__main__":
    S, W, P, weekly, snap, sup = build()
    fill = weekly.served_units.sum() / weekly.demand_units.sum()
    print(f"SKU-locations {len(snap):,} | inventory Rs {snap.inventory_value.sum() / 1e7:,.2f} Cr | fill rate {fill:.1%} | "
          f"status {snap.status.value_counts().to_dict()} | data.js {(SITE_DIR / 'data.js').stat().st_size / 1024:,.0f} KB")
    s = sup.groupby("supplier")[["otif", "receipts"]].sum()
    print((s.otif / s.receipts).round(2).sort_values().to_dict())
