"""
Retail and SME loan book: a monthly account-level Markov simulation of delinquency,
aggregated to the portfolio facts a credit-risk dashboard needs.

Buckets: Current, 1-30, 31-60, 61-90, 90+ (NPA), Written off; plus Closed (repaid / prepaid).
Ind AS 109 stages: Stage 1 = Current & 1-30 DPD, Stage 2 = 31-90 DPD, Stage 3 = 90+ DPD.

Built-in stories:
  * unsecured stress: Personal Loan and Credit Card roll rates rise from April 2026
  * SME textiles: sector-specific stress from January 2026
  * secured books (Home, Auto) stay stable

    python scripts/build.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT.parent / "docs" / "10-banking-credit-risk"
ORIG = pd.period_range("2023-01", "2026-11", freq="M")
REPORT = pd.period_range("2024-12", "2026-11", freq="M")
BUCKETS = ["Current", "1-30", "31-60", "61-90", "90+", "Written off", "Closed"]
# product: new loans / month, ticket (Rs lakh, lognormal median), tenure (months), monthly roll Current->1-30,
#          prepay/close rate, LGD (stage 3 provision)
PRODUCTS = {
    "Home Loan":     (260, 32.0, 240, 0.006, 0.008, 0.25),
    "Auto Loan":     (320, 7.5, 60, 0.012, 0.012, 0.45),
    "Personal Loan": (620, 3.2, 48, 0.020, 0.015, 0.70),
    "SME Loan":      (130, 38.0, 60, 0.015, 0.010, 0.55),
    "Credit Card":   (700, 1.1, 0, 0.024, 0.006, 0.75),
}
REGIONS = ["North", "South", "West", "East"]
SECTORS = ["Textiles", "Food Processing", "Auto Components", "Pharma", "Trading", "Construction", "IT Services"]
STAGE = {"Current": "Stage 1", "1-30": "Stage 1", "31-60": "Stage 2", "61-90": "Stage 2", "90+": "Stage 3"}
PROV_RATE = {"Stage 1": 0.004, "Stage 2": 0.05}


def simulate(seed: int = 10):
    rng = np.random.default_rng(seed)
    loans = []
    for m in ORIG:
        for p, (n, ticket, tenure, *_rest) in PRODUCTS.items():
            k = rng.poisson(n * (1 + 0.006 * (m - ORIG[0]).n))
            loans.append(pd.DataFrame({
                "product": p, "orig": m.ordinal, "amount": rng.lognormal(np.log(ticket), 0.5, k) / 100,  # Rs crore
                "tenure": tenure, "region": rng.choice(REGIONS, k, p=[0.3, 0.3, 0.25, 0.15]),
                "sector": rng.choice(SECTORS, k) if p == "SME Loan" else None,
            }))
    L = pd.concat(loans, ignore_index=True)
    L["loan_id"] = [f"L{i:07d}" for i in range(len(L))]
    n = len(L)
    state = np.full(n, -1)          # -1 = not yet originated
    months90 = np.zeros(n)
    ever90 = np.zeros(n, dtype=bool)
    prod = L["product"].to_numpy()
    base_roll = L["product"].map({p: v[3] for p, v in PRODUCTS.items()}).to_numpy()
    close_p = L["product"].map({p: v[4] for p, v in PRODUCTS.items()}).to_numpy()
    unsecured = np.isin(prod, ["Personal Loan", "Credit Card"])
    textiles = (L["sector"] == "Textiles").to_numpy()
    snaps, flows, vint = [], [], []
    for m in ORIG:
        mo = m.ordinal
        prev = state.copy()
        state[(L["orig"].to_numpy() == mo)] = 0
        active = prev >= 0
        r = rng.random(n)
        stress = np.ones(n)
        if m >= pd.Period("2026-04", "M"):
            stress[unsecured] = 1.0 + 0.12 * min(8, (m - pd.Period("2026-04", "M")).n + 1)   # deteriorating month by month
        if m >= pd.Period("2026-01", "M"):
            stress[textiles] = 2.4
        new = prev.copy()
        # Current -> 1-30 / Closed
        c = active & (prev == 0)
        new[c & (r < base_roll * stress)] = 1
        new[c & (r >= 1 - close_p)] = 6
        # delinquent buckets: cure or roll forward
        for b, (cure, fwd) in {1: (0.55, 0.30), 2: (0.30, 0.45), 3: (0.15, 0.60)}.items():
            s = active & (prev == b)
            f = np.minimum(fwd * np.sqrt(stress), 0.9)
            new[s & (r < cure)] = 0
            new[s & (r >= cure) & (r < cure + f)] = b + 1
        # 90+: small cure, write-off after time in NPA
        s = active & (prev == 4)
        months90[s] += 1
        new[s & (r < 0.03)] = 0
        new[s & (r > 0.97 - 0.02 * np.minimum(months90, 12))] = 5
        # amortising loans mature
        mob = mo - L["orig"].to_numpy()
        matured = (L["tenure"].to_numpy() > 0) & (mob >= L["tenure"].to_numpy()) & active & (prev == 0)
        new[matured] = 6
        new[~active] = state[~active]
        ever90 |= new == 4
        # balance: amortising linear, cards ~ utilisation of the limit
        tenure = L["tenure"].to_numpy()
        bal = np.where(tenure > 0, L["amount"].to_numpy() * np.clip(1 - mob / np.maximum(tenure, 1), 0, 1),
                       L["amount"].to_numpy() * (0.45 + 0.35 * (new >= 1)))
        if m in REPORT:
            live = (new >= 0) & (new <= 4)
            df = pd.DataFrame({"product": prod[live], "region": L["region"].to_numpy()[live],
                               "sector": L["sector"].to_numpy()[live], "bucket": np.array(BUCKETS)[new[live]],
                               "exposure": bal[live]})
            df["stage"] = df["bucket"].map(STAGE)
            g = df.groupby(["product", "region", "sector", "bucket", "stage"], dropna=False).agg(
                accounts=("exposure", "size"), exposure_cr=("exposure", "sum")).reset_index()
            g["month"] = str(m)
            snaps.append(g)
            moved = active & (prev <= 4)
            fd = pd.DataFrame({"product": prod[moved], "region": L["region"].to_numpy()[moved],
                               "from_bucket": np.array(BUCKETS)[prev[moved]], "to_bucket": np.array(BUCKETS)[new[moved]]})
            fl = fd.groupby(["product", "region", "from_bucket", "to_bucket"]).size().rename("accounts").reset_index()
            fl["month"] = str(m)
            flows.append(fl)
        state = new
        # vintage: cumulative share of each origination quarter ever 90+ by months on book
        if m.month % 3 == 2 or m == ORIG[-1]:
            q = pd.PeriodIndex.from_ordinals(L["orig"].to_numpy(), freq="M").asfreq("Q").astype(str)
            vd = pd.DataFrame({"product": prod, "vintage": q, "ever90": ever90, "mob": mob, "orig": L["orig"].to_numpy()})
            vd = vd[(vd.orig <= mo)]
            vg = vd.groupby(["product", "vintage"]).agg(accounts=("ever90", "size"), ever90=("ever90", "sum"),
                                                        mob=("mob", "min")).reset_index()
            vg["mob_quarter_end"] = vd.groupby(["product", "vintage"])["mob"].max().values
            vg["month"] = str(m)
            vint.append(vg)
    port = pd.concat(snaps, ignore_index=True)
    lgd = {p: v[5] for p, v in PRODUCTS.items()}
    port["provision_cr"] = np.where(port["stage"] == "Stage 3", port["exposure_cr"] * port["product"].map(lgd),
                                    port["exposure_cr"] * port["stage"].map(PROV_RATE))
    flows = pd.concat(flows, ignore_index=True)
    vint = pd.concat(vint, ignore_index=True)
    vint["vintage_qtr_index"] = vint["vintage"]
    return L, port, flows, vint


def compact(df: pd.DataFrame) -> dict:
    """Column/row arrays: about a third of the size of a list of dicts."""
    return {"cols": list(df.columns), "rows": df.astype(object).where(df.notna(), None).values.tolist()}


def roll_rates(flows: pd.DataFrame) -> pd.DataFrame:
    """Month x product x region numerators/denominators for the three early-warning roll rates."""
    def rate(frm, to, name):
        base = flows[flows.from_bucket == frm].groupby(["month", "product", "region"])["accounts"].sum().rename(f"{name}_base")
        hit = flows[(flows.from_bucket == frm) & (flows.to_bucket == to)].groupby(["month", "product", "region"])["accounts"].sum().rename(f"{name}_hit")
        return pd.concat([base, hit], axis=1)
    out = pd.concat([rate("Current", "1-30", "c_to_30"), rate("1-30", "31-60", "d30_to_60"), rate("61-90", "90+", "d90_to_npa")], axis=1)
    return out.fillna(0).astype(int).reset_index()


def build():
    L, port, flows, vint = simulate()
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    L.assign(origination_month=pd.PeriodIndex.from_ordinals(L["orig"], freq="M").astype(str)) \
     .drop(columns=["orig"]).rename(columns={"amount": "sanctioned_cr", "tenure": "tenure_months"}) \
     .to_csv(data / "dim_loan.csv", index=False)
    port.to_csv(data / "fact_portfolio_monthly.csv", index=False)
    flows.to_csv(data / "fact_bucket_transitions.csv", index=False)
    v = vint[["month", "product", "vintage", "accounts", "ever90", "mob_quarter_end"]]
    v.to_csv(data / "fact_vintage.csv", index=False)
    # dashboard: vintage curves = one point per (vintage, quarter-end months on book)
    payload = {
        "asOf": str(REPORT[-1]),
        "portfolio": compact(port.drop(columns=["stage"]).fillna({"sector": ""}).round(3)),
        "flows": compact(flows[flows["month"] >= str(REPORT[-6])]),
        "rollRates": compact(roll_rates(flows)),
        "vintage": compact(v[v["vintage"] >= "2024Q1"]),
        "lgd": {p: val[5] for p, val in PRODUCTS.items()},
    }
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "data.js").write_text("window.DATA = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n")
    return L, port, flows, vint


if __name__ == "__main__":
    L, port, flows, vint = build()
    last = port[port.month == port.month.max()]
    gnpa = last[last.stage == "Stage 3"].exposure_cr.sum() / last.exposure_cr.sum()
    print(f"loans {len(L):,} | book Rs {last.exposure_cr.sum():,.0f} Cr | GNPA {gnpa:.2%} | "
          f"data.js {(SITE_DIR / 'data.js').stat().st_size / 1024:,.0f} KB")
    for p in PRODUCTS:
        x = port[port["product"] == p].groupby(["month", "stage"]).exposure_cr.sum().unstack()
        print(p, [round(v * 100, 1) for v in (x["Stage 3"] / x.sum(axis=1)).iloc[[0, 12, 17, 23]]])
