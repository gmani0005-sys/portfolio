"""
Marketing performance and multi-touch attribution for a D2C e-commerce brand.

1. Weekly funnel per market x channel x campaign type: spend -> impressions -> clicks
   -> sessions -> add-to-cart -> purchases (paid channels have diminishing returns).
2. Customer journeys behind every purchase: the last touch is the channel the
   platforms report (last click); earlier touches come from awareness channels.
3. Revenue credited to channels under five attribution models.

Built-in stories:
  * last click over-credits Paid Search and Email; Paid Social and Display start most journeys
  * Paid Search budget was raised 40% in H2 2026, but returns flattened (saturation)

    python scripts/build.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT.parent / "docs" / "12-marketing-attribution"
WEEKS = pd.date_range("2025-12-01", periods=52, freq="W-MON")
MARKETS = {"India": (1.0, 2400), "UAE": (0.45, 5200), "Singapore": (0.35, 4800)}   # scale, AOV (Rs)
# channel: weekly spend (Rs lakh, India), CPM (Rs), CTR, session/click, add-to-cart, checkout, saturation exponent
CHANNELS = {
    "Paid Search":  (9.0, 380, 0.045, 0.92, 0.11, 0.42, 0.55),
    "Paid Social":  (7.0, 140, 0.012, 0.85, 0.07, 0.30, 0.80),
    "Display":      (3.5, 60, 0.004, 0.80, 0.05, 0.28, 0.85),
    "Affiliate":    (2.0, 200, 0.020, 0.90, 0.09, 0.40, 0.90),
    "Email":        (1.6, 0, 0, 0, 0.12, 0.45, 1.0),
    "Organic Search": (0, 0, 0, 0, 0.10, 0.40, 1.0),
}
CAMPAIGN_TYPES = {"Prospecting": 0.55, "Retargeting": 0.30, "Brand": 0.15}
ALL_CH = list(CHANNELS)
AWARENESS = {"Paid Social": 0.34, "Display": 0.22, "Organic Search": 0.20, "Affiliate": 0.10, "Paid Search": 0.10, "Email": 0.04}
MODELS = ["Last click", "First click", "Linear", "Time decay", "Position-based"]


def funnel(seed: int = 12) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i, w in enumerate(WEEKS):
        festive = 1.35 if w.month in (10, 11) else 1.0
        for mk, (scale, aov) in MARKETS.items():
            for ch, (spend0, cpm, ctr, s_c, atc, chk, sat) in CHANNELS.items():
                for ct, share in CAMPAIGN_TYPES.items():
                    if ch in ("Email", "Organic Search") and ct != "Brand":
                        continue
                    boost = 1.4 if (ch == "Paid Search" and w >= pd.Timestamp("2026-06-01")) else 1.0
                    spend = spend0 * 1e5 * scale * share * boost * festive * rng.uniform(0.9, 1.1)
                    if ch in ("Email", "Organic Search"):
                        sessions = (16000 if ch == "Organic Search" else 6000) * scale * festive * rng.uniform(0.9, 1.1)
                        impressions = clicks = 0.0
                    else:
                        impressions = spend / cpm * 1000
                        # diminishing returns: effective clicks grow with spend^sat (normalised to the base budget)
                        base = spend0 * 1e5 * scale * share
                        clicks = impressions * ctr * (spend / base) ** (sat - 1)
                        sessions = clicks * s_c
                    rt = 1.5 if ct == "Retargeting" else 1.0
                    carts = sessions * atc * rt * rng.uniform(0.92, 1.08)
                    purchases = carts * chk * 0.3 * rng.uniform(0.92, 1.08)   # calibrated to a ~4-5x blended ROAS
                    rows.append((w, mk, ch, ct, spend, impressions, clicks, sessions, carts, purchases, purchases * aov * rng.uniform(0.95, 1.05)))
    f = pd.DataFrame(rows, columns=["week", "market", "channel", "campaign_type", "spend", "impressions", "clicks",
                                    "sessions", "add_to_cart", "purchases", "revenue"])
    f["new_customers"] = f["purchases"] * np.where(f["campaign_type"] == "Retargeting", 0.35, 0.68)
    return f


def credit(path: list[str], model: str) -> dict[str, float]:
    n = len(path)
    if model == "Last click":
        w = [0.0] * (n - 1) + [1.0]
    elif model == "First click":
        w = [1.0] + [0.0] * (n - 1)
    elif model == "Linear":
        w = [1 / n] * n
    elif model == "Time decay":                      # half-life of one touch: later touches weigh more
        raw = [2 ** (i - (n - 1)) for i in range(n)]
        w = [x / sum(raw) for x in raw]
    else:                                             # Position-based: 40% first, 40% last, 20% spread over the middle
        if n == 1:
            w = [1.0]
        elif n == 2:
            w = [0.5, 0.5]
        else:
            w = [0.4] + [0.2 / (n - 2)] * (n - 2) + [0.4]
    out: dict[str, float] = {}
    for ch, x in zip(path, w):
        out[ch] = out.get(ch, 0.0) + x
    return out


def journeys(f: pd.DataFrame, seed: int = 13) -> pd.DataFrame:
    """Simulate journeys for every purchase; aggregate revenue credit by month x market x channel x model."""
    rng = np.random.default_rng(seed)
    aw_ch, aw_p = list(AWARENESS), list(AWARENESS.values())
    f = f.assign(month=f["week"].dt.strftime("%Y-%m"))
    g = f.groupby(["month", "market", "channel"])[["purchases", "revenue"]].sum().reset_index()
    out, lengths = [], []
    for r in g.itertuples():
        n = int(round(r.purchases))
        if n == 0:
            continue
        aov = r.revenue / r.purchases
        acc = {m: {} for m in MODELS}
        for _ in range(n):
            k = int(rng.choice([1, 2, 3, 4, 5, 6], p=[0.24, 0.26, 0.21, 0.14, 0.09, 0.06]))
            earlier = list(rng.choice(aw_ch, size=k - 1, p=aw_p)) if k > 1 else []
            path = earlier + [r.channel]
            lengths.append(k)
            for m in MODELS:
                for ch, c in credit(path, m).items():
                    acc[m][ch] = acc[m].get(ch, 0.0) + c
        for m in MODELS:
            for ch, c in acc[m].items():
                out.append((r.month, r.market, ch, m, c, c * aov))
    cr = pd.DataFrame(out, columns=["month", "market", "channel", "model", "conversions", "revenue"])
    cr = cr.groupby(["month", "market", "channel", "model"], as_index=False).sum()
    return cr, float(np.mean(lengths))


def compact(df):
    return {"cols": list(df.columns), "rows": df.astype(object).where(df.notna(), None).values.tolist()}


def build():
    f = funnel()
    cr, avg_len = journeys(f)
    d = ROOT / "data"
    d.mkdir(exist_ok=True)
    f.round({c: 2 for c in f.select_dtypes("number").columns}).to_csv(d / "fact_marketing_weekly.csv", index=False, date_format="%Y-%m-%d")
    cr.round(2).to_csv(d / "fact_attribution_monthly.csv", index=False)
    fw = f.assign(week=f["week"].dt.strftime("%Y-%m-%d"))
    payload = {"asOf": WEEKS[-1].strftime("%d %b %Y"), "avgJourneyLength": round(avg_len, 2),
               "funnel": compact(fw.round(1)), "credit": compact(cr.round(1)), "models": MODELS}
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "data.js").write_text("window.DATA = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n")
    return f, cr


if __name__ == "__main__":
    f, cr = build()
    print(f"spend Rs {f.spend.sum() / 1e7:,.1f} Cr | revenue Rs {f.revenue.sum() / 1e7:,.1f} Cr | ROAS {f.revenue.sum() / f.spend.sum():.2f} | "
          f"purchases {f.purchases.sum():,.0f} | data.js {(SITE_DIR / 'data.js').stat().st_size / 1024:,.0f} KB")
    t = cr.pivot_table(index="channel", columns="model", values="revenue", aggfunc="sum")
    print((t / t.sum()).round(3)[["Last click", "First click", "Position-based"]])
    sp = f.groupby("channel").spend.sum()
    print("ROAS last click", (t["Last click"] / sp).round(2).to_dict())
    print("ROAS position  ", (t["Position-based"] / sp).round(2).to_dict())
