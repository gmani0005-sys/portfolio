"""
Compute SaaS metrics from the star schema and write the dashboard data file.

Metric definitions (also in powerbi/measures.dax):
  MRR bridge   start + new + expansion + reactivation - contraction - churn = end
  NRR (TTM)    MRR today from customers active 12 months ago / their MRR then
  GRR (TTM)    same, but each customer capped at their MRR 12 months ago (no expansion credit)
  Logo churn   customers lost in the month / customers at the start of the month

    python scripts/build_dashboard_data.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT.parent / "docs" / "08-saas-revenue-retention"
DIMS = ["segment", "region"]


def load():
    dim = pd.read_csv(ROOT / "data" / "dim_customer.csv")
    fact = pd.read_csv(ROOT / "data" / "fact_mrr_monthly.csv")
    return dim, fact


def movements(dim: pd.DataFrame, fact: pd.DataFrame) -> pd.DataFrame:
    """Customer x month MRR movement classification, aggregated to month x segment x region x plan."""
    months = sorted(fact["month"].unique())
    wide = fact.pivot(index="customer_id", columns="month", values="mrr").reindex(columns=months).fillna(0.0)
    rows = []
    attrs = dim.set_index("customer_id")[["segment", "region", "plan"]]
    ever_active = (wide > 0).cummax(axis=1)
    for i, m in enumerate(months):
        cur = wide[m]
        prev = wide[months[i - 1]] if i else pd.Series(0.0, index=wide.index)
        was_before = ever_active[months[i - 1]] if i else pd.Series(False, index=wide.index)
        df = pd.DataFrame({"prev": prev, "cur": cur, "was_before": was_before}).join(attrs)
        df["new"] = ((df.prev == 0) & (df.cur > 0) & ~df.was_before) * df.cur
        df["reactivation"] = ((df.prev == 0) & (df.cur > 0) & df.was_before) * df.cur
        both = (df.prev > 0) & (df.cur > 0)
        df["expansion"] = (both & (df.cur > df.prev)) * (df.cur - df.prev)
        df["contraction"] = (both & (df.cur < df.prev)) * (df.prev - df.cur)
        df["churn"] = ((df.prev > 0) & (df.cur == 0)) * df.prev
        df["logos_start"] = (df.prev > 0).astype(int)
        df["logos_new"] = ((df.prev == 0) & (df.cur > 0)).astype(int)
        df["logos_churned"] = ((df.prev > 0) & (df.cur == 0)).astype(int)
        df["logos_end"] = (df.cur > 0).astype(int)
        g = df.groupby(["segment", "region", "plan"]).agg(
            start_mrr=("prev", "sum"), new=("new", "sum"), expansion=("expansion", "sum"),
            reactivation=("reactivation", "sum"), contraction=("contraction", "sum"), churn=("churn", "sum"),
            end_mrr=("cur", "sum"), logos_start=("logos_start", "sum"), logos_new=("logos_new", "sum"),
            logos_churned=("logos_churned", "sum"), logos_end=("logos_end", "sum")).reset_index()
        g["month"] = m
        rows.append(g)
    out = pd.concat(rows, ignore_index=True)
    return out[out[["start_mrr", "end_mrr", "new", "churn"]].sum(axis=1) > 0]


def ttm_retention(dim, fact):
    """Per month x segment x region: base MRR 12 months earlier and what those customers pay now."""
    months = sorted(fact["month"].unique())
    wide = fact.pivot(index="customer_id", columns="month", values="mrr").reindex(columns=months).fillna(0.0)
    attrs = dim.set_index("customer_id")[DIMS]
    rows = []
    for i in range(12, len(months)):
        then, now = wide[months[i - 12]], wide[months[i]]
        base = then > 0
        df = pd.DataFrame({"base_mrr": then[base], "current_mrr": now[base],
                           "capped_mrr": now[base].clip(upper=then[base])}).join(attrs)
        g = df.groupby(DIMS)[["base_mrr", "current_mrr", "capped_mrr"]].sum().reset_index()
        g["month"] = months[i]
        rows.append(g)
    return pd.concat(rows, ignore_index=True)


def cohorts(dim, fact):
    """Cohort (start month) x age: share of the cohort's starting MRR still billed."""
    f = fact.merge(dim[["customer_id", "start_month", *DIMS]], on="customer_id")
    f["age"] = (pd.PeriodIndex(f["month"], freq="M") - pd.PeriodIndex(f["start_month"], freq="M")).map(lambda x: x.n)
    start = f[f["age"] == 0].groupby(["start_month", *DIMS])["mrr"].sum().rename("cohort_mrr")
    logos0 = f[f["age"] == 0].groupby(["start_month", *DIMS])["customer_id"].nunique().rename("cohort_logos")
    g = f.groupby(["start_month", *DIMS, "age"]).agg(mrr=("mrr", "sum"), logos=("customer_id", "nunique")).reset_index()
    g = g.join(start, on=["start_month", *DIMS]).join(logos0, on=["start_month", *DIMS])
    return g[g["start_month"] >= "2025-01"]


def churn_reasons(dim, fact):
    last = fact.groupby("customer_id")["mrr"].last()
    ch = dim[dim["churn_month"].notna()].join(last.rename("lost_mrr"), on="customer_id")
    return (ch.groupby(["churn_month", *DIMS, "churn_reason"])
            .agg(customers=("customer_id", "count"), lost_mrr=("lost_mrr", "sum")).reset_index()
            .rename(columns={"churn_month": "month"}))


def at_risk(dim, fact, n=60):
    latest = fact[fact["month"] == fact["month"].max()][["customer_id", "mrr"]]
    a = dim[dim["churn_month"].isna()].merge(latest, on="customer_id")
    a["risk_score"] = (100 - a["health_score"]) * 0.6 + a["open_tickets"] * 6 + (1 - a["active_users_pct"]) * 30
    a["arr_at_risk"] = a["mrr"] * 12
    # prioritise by expected loss, not raw score: a shaky $300K account outranks a shaky $3K one
    a["expected_arr_loss"] = a["arr_at_risk"] * (a["risk_score"].clip(0, 100) / 100)
    top = a[a["risk_score"] >= 35].sort_values("expected_arr_loss", ascending=False).head(n)
    return top[["customer_id", "customer_name", "segment", "region", "plan", "mrr", "arr_at_risk",
                "health_score", "active_users_pct", "open_tickets", "risk_score", "expected_arr_loss"]]


def build():
    dim, fact = load()
    mv = movements(dim, fact)
    data = {
        "asOf": max(fact["month"]),
        "movements": mv.round(2).to_dict("records"),
        "ttm": ttm_retention(dim, fact).round(2).to_dict("records"),
        "cohorts": cohorts(dim, fact).round(2).to_dict("records"),
        "churnReasons": churn_reasons(dim, fact).round(2).to_dict("records"),
        "atRisk": at_risk(dim, fact).round(2).to_dict("records"),
    }
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "data.js").write_text("window.DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    return data, mv


if __name__ == "__main__":
    data, mv = build()
    last = mv[mv.month == mv.month.max()]
    print(f"ARR {last.end_mrr.sum() * 12:,.0f} | rows: " + ", ".join(f"{k}={len(v)}" for k, v in data.items() if isinstance(v, list)))
    print(f"data.js {(SITE / 'data.js').stat().st_size / 1024:,.0f} KB")
