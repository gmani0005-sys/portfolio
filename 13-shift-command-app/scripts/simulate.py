"""Simulate Line 2 of a fictional plant minute by minute, write the semantic-model tables,
and compute the reference result of every app query at every replay point.

The reference results are what the DAX queries (Fabric) and the metric-view SQL (Databricks)
return against these tables. The public demo reads them from snapshot.json, so it runs on
GitHub Pages without a Fabric tenant. Tests check the numbers reconcile with the raw minutes.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SITE_DIR = REPO / "docs" / "13-shift-command-app"

PLANT, LINE = "Northgate Plant", "Line 2 · drive modules"
DATES = pd.date_range("2026-12-01", "2026-12-08", freq="D")       # 8 late shifts; the last is "today"
SHIFT_START_H, SHIFT_MIN = 14, 480                                  # late shift 14:00-22:00
BREAK = (360, 390)                                                  # 20:00-20:30, whole line stops (planned)
PLAN_PER_HOUR = 48

#            station      ideal/h  unplanned stops per minute
STATIONS = [("Cut",        62,     0.0030),
            ("Weld",       54,     0.0045),
            ("Assembly",   60,     0.0035),
            ("Test",       60,     0.0025),
            ("Pack",       66,     0.0015)]
BOTTLENECK = "Weld"
BUFFERS = [("B1", "Cut", "Weld", 40, 22), ("B2", "Weld", "Assembly", 30, 14),
           ("B3", "Assembly", "Test", 25, 10), ("B4", "Test", "Pack", 20, 8)]   # id, from, to, capacity, start level
REASONS = {"Cut": ["Material shortage", "Jam", "Blade change"],
           "Weld": ["Tool wear", "Wire feed fault", "Sensor fault"],
           "Assembly": ["Jam", "Missing parts", "Sensor fault"],
           "Test": ["Fixture fault", "Software hang"],
           "Pack": ["Labeller jam", "Carton shortage"]}
CHANGEOVER = ("Weld", "Weld tip change", 25)                        # planned once per shift at the bottleneck
TODAY_CHANGEOVER_AT = 330                                           # 19:30 on the current shift
REPLAY = list(range(30, SHIFT_MIN + 1, 10))                         # as-of points: 14:30 ... 22:00
DEFAULT_AS_OF = 310                                                 # 19:10


def ts(date, minute):
    return pd.Timestamp(date) + pd.Timedelta(hours=SHIFT_START_H, minutes=int(minute))


def simulate_shift(date, seed, today=False):
    rng = np.random.default_rng(seed)
    co_at = TODAY_CHANGEOVER_AT if today else int(rng.choice([60, 150, 240, 420]))
    stops = [{"station": s, "type": "Break", "reason": "Meal break", "start": BREAK[0], "end": BREAK[1]} for s, *_ in STATIONS]
    stops.append({"station": CHANGEOVER[0], "type": "Changeover", "reason": CHANGEOVER[1], "start": co_at, "end": co_at + CHANGEOVER[2]})

    # unplanned breakdowns, drawn per station
    down = {s: [] for s, *_ in STATIONS}
    for s, _, lam in STATIONS:
        m = 0
        while m < SHIFT_MIN:
            if rng.random() < lam:
                dur = int(np.clip(rng.lognormal(np.log(7), 0.6), 2, 40))
                down[s].append((m, m + dur, str(rng.choice(REASONS[s]))))
                m += dur
            m += 1
    test_fail = np.full(SHIFT_MIN, 0.03)
    if today:   # the story of the current shift
        down["Weld"] = [d for d in down["Weld"] if not (150 <= d[0] <= 260)] + [(160, 195, "Tool wear"), (232, 246, "Wire feed fault")]
        test_fail[210:] = 0.08                  # test bench drifting from 17:30
        down["Test"] = [d for d in down["Test"] if d[0] < 300]

    buf = {b[0]: b[4] for b in BUFFERS}
    acc = {s: 0.0 for s, *_ in STATIONS}
    rows, brows = [], []
    order = [s for s, *_ in STATIONS][::-1]     # downstream first: a unit moves one station per minute
    ideal = {s: i for s, i, _ in STATIONS}
    inbuf = {b[2]: b[0] for b in BUFFERS}
    outbuf = {b[1]: b[0] for b in BUFFERS}
    cap = {b[0]: b[3] for b in BUFFERS}
    for m in range(SHIFT_MIN):
        speed = rng.uniform(0.90, 0.98)
        for s in order:
            planned = next((p for p in stops if p["station"] == s and p["start"] <= m < p["end"]), None)
            brk = next((d for d in down[s] if d[0] <= m < d[1]), None)
            units = rework = 0
            if planned:
                state, reason = ("Planned stop" if planned["type"] == "Break" else "Changeover"), planned["reason"]
            elif brk:
                state, reason = "Down", brk[2]
            else:
                acc[s] = min(acc[s] + ideal[s] / 60 * speed, 2.0)
                avail = buf[inbuf[s]] if s in inbuf else 99
                space = cap[outbuf[s]] - buf[outbuf[s]] if s in outbuf else 99
                q = int(min(int(acc[s]), avail, space))
                acc[s] -= q
                if s in inbuf:
                    buf[inbuf[s]] -= q
                if s == "Test":
                    rework = int(rng.binomial(q, test_fail[m]))
                passed = q - rework
                if s in outbuf:
                    buf[outbuf[s]] += passed
                units = passed
                state = "Starved" if (avail == 0 and q == 0) else "Blocked" if (space == 0 and q == 0) else "Running"
                reason = ""
            rows.append((s, m, state, reason, units, rework, 0 if planned and planned["type"] == "Break" else 1))
        for b, *_ in BUFFERS:
            brows.append((b, m, buf[b]))
    f = pd.DataFrame(rows, columns=["station", "minute", "state", "reason", "units_out", "rework_units", "is_planned_time"])
    b = pd.DataFrame(brows, columns=["buffer_id", "minute", "units"])
    return f, b, stops


def build_tables():
    facts, bufs, stops, shifts = [], [], [], []
    for i, d in enumerate(DATES):
        today = i == len(DATES) - 1
        sid = f"{d:%Y%m%d}-L"
        f, b, st = simulate_shift(d, seed=100 + i, today=today)
        for df in (f, b):
            df.insert(0, "shift_id", sid)
            df.insert(2, "ts", [ts(d, m) for m in df.minute])
        facts.append(f)
        bufs.append(b)
        for p in st:
            stops.append({"shift_id": sid, **p, "start_ts": ts(d, p["start"]), "end_ts": ts(d, p["end"])})
        plan = PLAN_PER_HOUR * (SHIFT_MIN - (BREAK[1] - BREAK[0])) / 60
        shifts.append({"shift_id": sid, "date": d.date().isoformat(), "shift": "Late", "start_ts": ts(d, 0),
                       "end_ts": ts(d, SHIFT_MIN), "plan_units": round(plan), "is_current": int(today)})
    fact = pd.concat(facts, ignore_index=True)
    buf = pd.concat(bufs, ignore_index=True)
    dim_station = pd.DataFrame([{"station": s, "seq": k + 1, "ideal_per_hour": i, "is_bottleneck": int(s == BOTTLENECK)}
                                for k, (s, i, _) in enumerate(STATIONS)])
    dim_buffer = pd.DataFrame([{"buffer_id": b, "from_station": a, "to_station": c, "capacity": cap} for b, a, c, cap, _ in BUFFERS])
    # plan per minute: flat rate over planned production time (the break carries no plan)
    plan = fact[fact.station == "Pack"][["shift_id", "ts", "minute", "is_planned_time"]].copy()
    plan["plan_units"] = plan.is_planned_time * PLAN_PER_HOUR / 60
    dim_minute = plan[["shift_id", "ts", "minute"]].copy()
    dim_minute["clock"] = dim_minute.ts.dt.strftime("%H:%M")
    dim_minute["hour"] = dim_minute.ts.dt.strftime("%H:00")
    return {"fact_station_minute": fact, "fact_buffer_minute": buf, "fact_plan_minute": plan.drop(columns=["minute", "is_planned_time"]),
            "fact_planned_stop": pd.DataFrame(stops), "dim_shift": pd.DataFrame(shifts), "dim_station": dim_station,
            "dim_buffer": dim_buffer, "dim_minute": dim_minute}


# ---------------------------------------------------------------- reference query results
# Each function mirrors one file in queries/dax and queries/databricks.

def _upto(t, shift_id, as_of):
    f = t["fact_station_minute"]
    return f[(f.shift_id == shift_id) & (f.minute < as_of)]


def oee_parts(f, station_ideal):
    """A, P, Q for one station's minutes; planned time excludes breaks, changeovers count as availability loss."""
    planned = f.is_planned_time.sum()
    run = f[f.state.isin(["Running", "Starved", "Blocked"])].shape[0]
    units = f.units_out.sum() + f.rework_units.sum()
    a = run / planned if planned else None
    p = units / (station_ideal / 60 * run) if run else None
    return planned, run, units, a, p


def q_shift_kpis(t, shift_id, as_of):
    f = _upto(t, shift_id, as_of)
    pm = t["fact_plan_minute"]
    plan_now = pm[(pm.shift_id == shift_id) & (pm.ts < ts(pd.Timestamp(shift_id[:8]), as_of))].plan_units.sum()
    good = int(f[f.station == "Pack"].units_out.sum())
    tested = f[f.station == "Test"]
    rework = int(tested.rework_units.sum())
    q = 1 - rework / (tested.units_out.sum() + rework) if len(tested) and (tested.units_out.sum() + rework) else 1.0
    w = f[f.station == BOTTLENECK]
    ideal = dict(zip(t["dim_station"].station, t["dim_station"].ideal_per_hour))
    planned, run, units, a, p = oee_parts(w, ideal[BOTTLENECK])
    last60 = f[(f.minute >= as_of - 60)]
    rate60 = last60[last60.station == "Pack"].units_out.sum() * 60 / max(min(60, as_of), 1)
    wr = w[w.minute >= as_of - 60]
    wrun = wr.state.isin(["Running", "Starved", "Blocked"]).sum()
    weld_rate_running = (wr.units_out.sum() / wrun * 60) if wrun else 0
    plan_full = int(t["dim_shift"].set_index("shift_id").plan_units[shift_id])
    return {"good_units": good, "plan_units_to_now": round(float(plan_now), 1), "plan_units_shift": plan_full,
            "rework_units": rework, "availability": a, "performance": p, "quality": q,
            "oee": (a * p * q) if a is not None and p is not None else None,
            "good_units_per_hour_last_60": round(float(rate60), 1),
            "bottleneck_units_per_run_hour_last_60": round(float(weld_rate_running), 1),
            "first_pass_yield_last_60": _fpy(last60)}


def _fpy(f):
    t_ = f[f.station == "Test"]
    tot = t_.units_out.sum() + t_.rework_units.sum()
    return float(t_.units_out.sum() / tot) if tot else None


def q_hourly_output(t, shift_id, as_of):
    f = _upto(t, shift_id, as_of)
    pm = t["fact_plan_minute"]
    pm = pm[pm.shift_id == shift_id].assign(hour=lambda x: x.ts.dt.strftime("%H:00"))
    out = []
    for h, g in pm.groupby("hour"):
        mins = g.ts.dt.hour * 60 + g.ts.dt.minute - SHIFT_START_H * 60
        good = f[(f.station == "Pack") & (f.ts.dt.strftime("%H:00") == h)].units_out.sum()
        rw = f[(f.station == "Test") & (f.ts.dt.strftime("%H:00") == h)].rework_units.sum()
        started = mins.min() < as_of
        out.append({"hour": h, "plan_units": round(float(g.plan_units.sum()), 1),
                    "good_units": int(good) if started else None, "rework_units": int(rw) if started else None})
    return out


def q_station_status(t, shift_id, as_of):
    f = _upto(t, shift_id, as_of)
    ideal = dict(zip(t["dim_station"].station, t["dim_station"].ideal_per_hour))
    out = []
    for s, *_ in STATIONS:
        g = f[f.station == s].sort_values("minute")
        last = g.iloc[-1]
        changed = g[g.state != last.state]
        since = int(as_of - (changed.minute.max() + 1)) if len(changed) else int(as_of)
        planned, run, units, a, p = oee_parts(g, ideal[s])
        down_min = int((g.state == "Down").sum())
        r60 = g[g.minute >= as_of - 60]
        out.append({"station": s, "state": last.state, "reason": last.reason, "minutes_in_state": since,
                    "units_out": int(g.units_out.sum()), "units_last_60": int(r60.units_out.sum()),
                    "down_minutes": down_min, "availability": a, "performance": p,
                    "is_bottleneck": int(s == BOTTLENECK)})
    return out


def q_downtime_reasons(t, shift_id, as_of):
    f = _upto(t, shift_id, as_of)
    d = f[f.state.isin(["Down", "Changeover"])]
    g = d.groupby(["station", "reason", "state"]).size().reset_index(name="minutes")
    g = g.sort_values("minutes", ascending=False)
    return [{"station": r.station, "reason": r.reason, "kind": "Planned" if r.state == "Changeover" else "Unplanned",
             "minutes": int(r.minutes)} for r in g.itertuples()]


def q_buffers(t, shift_id, as_of):
    b = t["fact_buffer_minute"]
    b = b[(b.shift_id == shift_id) & (b.minute == as_of - 1)]
    f = _upto(t, shift_id, as_of)
    out = []
    for r in t["dim_buffer"].itertuples():
        units = int(b[b.buffer_id == r.buffer_id].units.iloc[0])
        # cover = how long the downstream station can keep running from this buffer alone
        ds = f[(f.station == r.to_station) & (f.minute >= as_of - 60) & f.state.isin(["Running", "Starved", "Blocked"])]
        rate = ds.units_out.sum() + ds.rework_units.sum()
        per_min = rate / len(ds) if len(ds) else 0
        out.append({"buffer_id": r.buffer_id, "from_station": r.from_station, "to_station": r.to_station,
                    "units": units, "capacity": int(r.capacity),
                    "minutes_of_cover": round(units / per_min, 1) if per_min else None})
    return out


def q_planned_stops(t, shift_id):
    p = t["fact_planned_stop"]
    p = p[p.shift_id == shift_id]
    p = p.drop_duplicates(subset=["type", "start", "end"])      # the break is one line-wide stop
    return [{"station": "Whole line" if r.type == "Break" else r.station, "type": r.type, "reason": r.reason,
             "start_minute": int(r.start), "end_minute": int(r.end),
             "start": f"{SHIFT_START_H + r.start // 60:02d}:{r.start % 60:02d}",
             "end": f"{SHIFT_START_H + r.end // 60:02d}:{r.end % 60:02d}"} for r in p.sort_values("start").itertuples()]


def q_shift_history(t, current, as_of):
    f = t["fact_station_minute"]
    p = f[(f.station == "Pack") & (f.shift_id != current)]
    return [{"shift_id": s, "date": s[:4] + "-" + s[4:6] + "-" + s[6:8],
             "good_units_by_now": int(g[g.minute < as_of].units_out.sum()), "good_units_shift": int(g.units_out.sum())}
            for s, g in p.groupby("shift_id")]


def projection(kpis, stops, as_of, changeover_start=None, changeover_minutes=None, end=SHIFT_MIN):
    """End-of-shift good units. Mirrors projectShift() in app/app.js.

    The bottleneck sets the line rate. Every remaining minute the bottleneck is stopped is lost output
    (buffers only delay it), so the projection = good now + rate x remaining bottleneck minutes.
    """
    rate = kpis["bottleneck_units_per_run_hour_last_60"] / 60 * (kpis["first_pass_yield_last_60"] or 1)
    stopped = set()
    for s in stops:
        if s["type"] == "Changeover":
            start = s["start_minute"] if changeover_start is None else changeover_start
            dur = (s["end_minute"] - s["start_minute"]) if changeover_minutes is None else changeover_minutes
            if s["start_minute"] < as_of and changeover_start is None:      # already started or done: keep as is
                start, dur = s["start_minute"], s["end_minute"] - s["start_minute"]
            stopped |= set(range(start, start + dur))
        else:
            stopped |= set(range(s["start_minute"], s["end_minute"]))
    remaining = [m for m in range(as_of, end) if m not in stopped]
    return kpis["good_units"] + rate * len(remaining), len(remaining)


def build():
    t = build_tables()
    d = ROOT / "data"
    d.mkdir(exist_ok=True)
    for name, df in t.items():
        df.to_csv(d / f"{name}.csv", index=False, date_format="%Y-%m-%dT%H:%M:%S")
    cur = t["dim_shift"].query("is_current == 1").shift_id.iloc[0]
    steps = {}
    for a in REPLAY:
        steps[str(a)] = {"shift_kpis": q_shift_kpis(t, cur, a), "hourly_output": q_hourly_output(t, cur, a),
                         "station_status": q_station_status(t, cur, a), "downtime_reasons": q_downtime_reasons(t, cur, a),
                         "buffers": q_buffers(t, cur, a), "shift_history": q_shift_history(t, cur, a)}
    snap = {"plant": PLANT, "line": LINE, "shift": {"shift_id": cur, "date": cur[:4] + "-" + cur[4:6] + "-" + cur[6:8],
            "name": "Late shift", "start": "14:00", "end": "22:00", "start_hour": SHIFT_START_H, "minutes": SHIFT_MIN},
            "bottleneck": BOTTLENECK, "replay": REPLAY, "defaultAsOf": DEFAULT_AS_OF,
            "planned_stops": q_planned_stops(t, cur), "steps": steps}

    def clean(o):
        if isinstance(o, float):
            return round(o, 4)
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return round(float(o), 4)
        return o
    snap = clean(snap)
    app = ROOT / "app"
    (app / "snapshot.json").write_text(json.dumps(snap, separators=(",", ":")))
    publish(app)
    k = snap["steps"][str(DEFAULT_AS_OF)]["shift_kpis"]
    proj_now, _ = projection(k, snap["planned_stops"], DEFAULT_AS_OF)
    proj_brk, _ = projection(k, snap["planned_stops"], DEFAULT_AS_OF, changeover_start=BREAK[0])
    full = snap["steps"][str(SHIFT_MIN)]["shift_kpis"]["good_units"]
    hist = [h["good_units_shift"] for h in snap["steps"][str(SHIFT_MIN)]["shift_history"]]
    print(f"as of 19:10: good {k['good_units']} vs plan-to-now {k['plan_units_to_now']} | OEE {k['oee']:.3f} "
          f"(A {k['availability']:.3f} P {k['performance']:.3f} Q {k['quality']:.3f})")
    print(f"projection {proj_now:.0f} | changeover in break {proj_brk:.0f} | actual end {full} | plan {k['plan_units_shift']} "
          f"| history {hist}")


def publish(app: Path):
    """Copy the app into the GitHub Pages site; the demo reuses the shared ECharts build."""
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    shutil.copytree(app, SITE_DIR, ignore=shutil.ignore_patterns("vendor", "node_modules", "package*.json", "README.md"))
    idx = SITE_DIR / "index.html"
    idx.write_text(idx.read_text(encoding="utf-8").replace('src="vendor/echarts.min.js"', 'src="../assets/echarts.min.js"'),
                   encoding="utf-8")


if __name__ == "__main__":
    build()
