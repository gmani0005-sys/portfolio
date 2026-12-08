"""
Hospital operations: synthetic encounter-level data (inpatient + emergency department),
written as a star schema, plus the aggregated metrics file for the web dashboard.

Built-in stories:
  * winter surge (Dec-Feb): occupancy > 92% at City Central, ED 4-hour performance drops
  * Orthopaedics length of stay well above benchmark at North Campus (delayed rehab discharges)
  * Cardiology readmissions high at Riverside
  * few discharges before noon -> beds free up late, ED boarding rises

    python scripts/build.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT.parent / "docs" / "09-hospital-operations"
DAYS = pd.date_range("2025-12-01", "2026-11-30", freq="D")
SIM_DAYS = pd.date_range("2025-10-15", "2026-11-30", freq="D")   # 6-week warm-up so the census starts full
SITES = {"City Central": 1.0, "North Campus": 0.7, "Riverside": 0.55}
# specialty: beds at City Central scale, daily admissions, mean LOS (days), benchmark LOS, readmit rate
SPECIALTIES = {
    "General Medicine": (120, 24, 5.2, 4.8, 0.13),
    "Cardiology":       (60, 10, 4.6, 4.2, 0.11),
    "Orthopaedics":     (50, 8, 4.4, 4.0, 0.06),
    "Oncology":         (40, 5, 6.5, 6.4, 0.10),
    "Paediatrics":      (35, 7, 2.6, 2.8, 0.05),
    "Critical Care":    (24, 3, 5.8, 5.5, 0.08),
}
TRIAGE = {"1 Resuscitation": (0.02, 0.0), "2 Emergent": (0.14, 0.3), "3 Urgent": (0.38, 1.0),
          "4 Less urgent": (0.32, 1.3), "5 Non-urgent": (0.14, 1.1)}


def season(day: pd.Timestamp) -> float:
    return 1 + 0.09 * np.cos((day.dayofyear - 15) / 365 * 2 * np.pi)   # peaks mid-January


def generate(seed: int = 9):
    rng = np.random.default_rng(seed)
    beds, enc = [], []
    for site, scale in SITES.items():
        for spec, (b, adm, los, bench, readm) in SPECIALTIES.items():
            # beds planned from demand: admissions/day x planned stay / 86% target occupancy
            eff_los = los * (1.35 if (spec == "Orthopaedics" and site == "North Campus") else 1.0)
            beds.append({"site": site, "specialty": spec, "staffed_beds": int(round(adm * scale * eff_los / 0.86))})
    beds = pd.DataFrame(beds)
    eid = 0
    for day in SIM_DAYS:
        wk = 0.82 if day.dayofweek >= 5 else 1.04
        for site, scale in SITES.items():
            for spec, (b, adm, los, bench, readm) in SPECIALTIES.items():
                n = rng.poisson(adm * scale * season(day) * wk)
                for _ in range(n):
                    eid += 1
                    mean_los = los * (1.35 if (spec == "Orthopaedics" and site == "North Campus") else 1.0) \
                        * (1.08 if season(day) > 1.1 else 1.0)
                    stay = max(1, int(round(rng.gamma(2.2, mean_los / 2.2))))
                    emergency = rng.random() < (0.85 if spec in ("General Medicine", "Critical Care", "Cardiology") else 0.45)
                    r = readm * (1.6 if (spec == "Cardiology" and site == "Riverside") else 1.0)
                    enc.append((f"E{eid:07d}", site, spec, day, day + pd.Timedelta(days=stay), stay,
                                "Emergency" if emergency else "Elective",
                                int(rng.choice([9, 10, 11, 12, 13, 14, 15, 16, 17, 18],
                                               p=[.03, .06, .07, .12, .16, .17, .15, .12, .08, .04])),
                                bool(rng.random() < r)))
    enc = pd.DataFrame(enc, columns=["encounter_id", "site", "specialty", "admit_date", "discharge_date", "los_days",
                                     "admission_type", "discharge_hour", "readmitted_30d"])
    # emergency department visits (aggregated generation for size)
    ed = []
    hours_w = np.array([2, 1.5, 1.2, 1, 1, 1.3, 2.2, 3.5, 4.6, 5.2, 5.4, 5.3, 5.1, 5, 4.9, 4.8, 4.9, 5.2, 5.4, 5.1, 4.5, 3.8, 3.0, 2.4])
    hours_w = hours_w / hours_w.sum()
    for day in DAYS:
        for site, scale in SITES.items():
            n = rng.poisson(230 * scale * season(day) * (1.08 if day.dayofweek == 0 else 1.0))
            occ_pressure = max(0.0, season(day) - 1.0) * (1.6 if site == "City Central" else 1.0)
            hrs = rng.choice(24, size=n, p=hours_w)
            tri = rng.choice(list(TRIAGE), size=n, p=[v[0] for v in TRIAGE.values()])
            for h in range(24):
                for t, (_, lag) in TRIAGE.items():
                    k = int(((hrs == h) & (tri == t)).sum())
                    if not k:
                        continue
                    # probability of being seen and admitted/discharged within 4 hours
                    p4 = np.clip(0.985 - 0.55 * occ_pressure - 0.075 * lag - (0.04 if 10 <= h <= 20 else 0), 0.45, 0.995)
                    within = rng.binomial(k, p4)
                    lwbs = rng.binomial(k - within, 0.10 + 0.05 * lag)
                    ed.append((day, site, h, t, k, within, lwbs))
    ed = pd.DataFrame(ed, columns=["date", "site", "arrival_hour", "triage_category", "visits", "within_4h", "left_without_being_seen"])
    return beds, enc, ed


def census(enc: pd.DataFrame) -> pd.DataFrame:
    """Midnight census: patients in a bed at the end of each day, by site and specialty."""
    deltas = pd.concat([
        enc.groupby(["site", "specialty", "admit_date"]).size().rename("d"),
        -enc.groupby(["site", "specialty", "discharge_date"]).size().rename("d").rename_axis(index={"discharge_date": "admit_date"}),
    ]).groupby(level=[0, 1, 2]).sum().reset_index().rename(columns={"admit_date": "date"})
    full = []
    for (s, sp), g in deltas.groupby(["site", "specialty"]):
        g = g.set_index("date")[["d"]].reindex(pd.date_range(SIM_DAYS[0], DAYS[-1] + pd.Timedelta(days=60)), fill_value=0)
        g["occupied"] = g["d"].cumsum()
        g["site"], g["specialty"] = s, sp
        full.append(g.loc[DAYS, ["site", "specialty", "occupied"]].rename_axis("date").reset_index())
    return pd.concat(full)


def aggregate(beds, enc, ed):
    enc = enc.copy()
    enc["month"] = enc["discharge_date"].dt.strftime("%Y-%m")
    disc = enc[(enc["discharge_date"] >= DAYS[0]) & (enc["discharge_date"] <= DAYS[-1])]
    cen = census(enc).merge(beds, on=["site", "specialty"])
    cen["month"] = cen["date"].dt.strftime("%Y-%m")
    occ_m = cen.groupby(["month", "site", "specialty"]).agg(bed_days_used=("occupied", "sum"),
                                                             bed_days_available=("staffed_beds", "sum")).reset_index()
    flow = disc.groupby(["month", "site", "specialty"]).agg(
        discharges=("encounter_id", "count"), los_days=("los_days", "sum"),
        before_noon=("discharge_hour", lambda h: int((h < 12).sum())),
        readmissions=("readmitted_30d", "sum"),
        emergency=("admission_type", lambda a: int((a == "Emergency").sum()))).reset_index()
    adm = enc[enc["admit_date"] >= DAYS[0]].assign(month=lambda d: d["admit_date"].dt.strftime("%Y-%m")).groupby(["month", "site", "specialty"]).size().rename("admissions").reset_index()
    monthly = occ_m.merge(flow, on=["month", "site", "specialty"], how="left").merge(adm, on=["month", "site", "specialty"], how="left").fillna(0)
    weekly = cen.assign(week=cen["date"].dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")) \
        .groupby(["week", "site", "specialty"]).agg(occupied=("occupied", "mean"), beds=("staffed_beds", "first")).reset_index()
    ed = ed.copy()
    ed["month"] = ed["date"].dt.strftime("%Y-%m")
    ed["weekday"] = ed["date"].dt.dayofweek
    ed_month = ed.groupby(["month", "site", "triage_category"])[["visits", "within_4h", "left_without_being_seen"]].sum().reset_index()
    ed_hour = ed.groupby(["site", "weekday", "arrival_hour"])["visits"].sum().reset_index()
    ed_hour["visits_per_day"] = ed_hour["visits"] / ed.groupby(["site", "weekday"])["date"].nunique().reindex(
        list(zip(ed_hour.site, ed_hour.weekday))).values
    bench = pd.DataFrame([{"specialty": k, "benchmark_los": v[3]} for k, v in SPECIALTIES.items()])
    return {"monthly": monthly, "weekly": weekly, "edMonth": ed_month, "edHour": ed_hour.drop(columns="visits"), "benchmarks": bench}


def build():
    beds, enc, ed = generate()
    (ROOT / "data").mkdir(exist_ok=True)
    beds.to_csv(ROOT / "data" / "dim_ward_capacity.csv", index=False)
    enc.to_csv(ROOT / "data" / "fact_inpatient_encounter.csv", index=False, date_format="%Y-%m-%d")
    ed.to_csv(ROOT / "data" / "fact_ed_visits_hourly.csv", index=False, date_format="%Y-%m-%d")
    agg = aggregate(beds, enc, ed)
    payload = {k: v.round(3).to_dict("records") for k, v in agg.items()}
    payload["asOf"] = DAYS[-1].strftime("%d %b %Y")
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "data.js").write_text("window.DATA = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n")
    return beds, enc, ed, agg


if __name__ == "__main__":
    beds, enc, ed, agg = build()
    m = agg["monthly"]
    print(f"encounters {len(enc):,} | ED visits {ed.visits.sum():,} | occupancy {m.bed_days_used.sum() / m.bed_days_available.sum():.1%}"
          f" | ED 4h {ed.within_4h.sum() / ed.visits.sum():.1%} | data.js {(SITE_DIR / 'data.js').stat().st_size / 1024:,.0f} KB")
