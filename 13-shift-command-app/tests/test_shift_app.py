"""Shift Command app: one set of measures, two platforms, same numbers.

- The generated TMDL and metric-view SQL match the measure catalogue.
- DAX queries only use measures and columns that exist in the semantic model.
- The Databricks queries, run in DuckDB through a metric-view emulator, return the reference results.
- The simulation conserves units, and OEE = A x P x Q.
- The app's JavaScript projection agrees with the Python reference.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
import metric_view_emulator as mve  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sim = _load("shift_command_simulate", "scripts/simulate.py")
gen = _load("shift_command_generate", "scripts/generate_models.py")
CATALOGUE = yaml.safe_load((ROOT / "semantic_model" / "measures.yaml").read_text())
MEASURES = {m["name"] for g in CATALOGUE.values() for m in g}
SNAP = json.loads((ROOT / "app" / "snapshot.json").read_text())
CUR = SNAP["shift"]["shift_id"]


@pytest.fixture(scope="module")
def tables():
    return sim.build_tables()


@pytest.fixture(scope="module")
def duck():
    return mve.connect(), mve.load_metric_views()


def test_generated_models_are_up_to_date(tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "PBI", tmp_path / "pbi")
    monkeypatch.setattr(gen, "DBX", tmp_path / "dbx.sql")
    gen.write_pbi()
    gen.write_dbx()
    assert (tmp_path / "dbx.sql").read_text() == (ROOT / "databricks" / "sql" / "20_metric_views.sql").read_text()
    for f in (tmp_path / "pbi").rglob("*.tmdl"):
        committed = ROOT / "semantic_model" / "ShiftCommand.SemanticModel" / f.relative_to(tmp_path / "pbi")
        assert f.read_text() == committed.read_text(), f"{committed} is stale: run scripts/generate_models.py"


def test_every_measure_exists_on_both_platforms():
    views = mve.load_metric_views()
    sql_keys = {m["name"] for v in views.values() for m in v["measures"]}
    for g in CATALOGUE.values():
        for m in g:
            tmdl = (ROOT / "semantic_model" / "ShiftCommand.SemanticModel" / "definition" / "tables").glob("*.tmdl")
            assert any(f"measure '{m['name']}'" in f.read_text() for f in tmdl)
            assert (m["key"] in sql_keys) == bool(m.get("sql"))


@pytest.mark.parametrize("q", sorted(p.stem for p in (ROOT / "app" / "queries" / "dax").glob("*.dax")))
def test_dax_queries_reference_real_measures_and_columns(q):
    dax = re.sub(r"//.*", "", (ROOT / "app" / "queries" / "dax" / f"{q}.dax").read_text())
    dax = re.sub(r'"[^"]*"', '""', dax)                                   # ignore string literals
    for table, col in re.findall(r"(\w+)\[(\w+)\]", dax):
        assert table in gen.TABLES, f"{q}: unknown table {table}"
        assert col in [c for c, _ in gen.TABLES[table]], f"{q}: unknown column {table}[{col}]"
    local = set(re.findall(r'"(\w+)",', (ROOT / "app" / "queries" / "dax" / f"{q}.dax").read_text()))
    for ref in re.findall(r"(?<![\w\]])\[([^\]]+)\]", dax):
        assert ref in MEASURES or ref in local, f"{q}: [{ref}] is neither a measure nor a column the query defines"


def test_both_query_sets_cover_the_same_queries():
    dax = {p.stem for p in (ROOT / "app" / "queries" / "dax").glob("*.dax")}
    sql = {p.stem for p in (ROOT / "app" / "queries" / "databricks").glob("*.sql")}
    js = re.search(r"QUERIES = \[(.*?)\]", (ROOT / "app" / "data-sources.js").read_text(), re.S).group(1)
    assert dax == sql == set(re.findall(r'"(\w+)"', js))


def _close(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 0.051 + 1e-3 * abs(b)          # snapshot keeps 4 decimals / 1 for cover
    return str(a) == str(b)


@pytest.mark.parametrize("as_of", [60, 200, 310, 480])
@pytest.mark.parametrize("q", ["shift_kpis", "hourly_output", "station_status", "downtime_reasons", "buffers", "shift_history"])
def test_databricks_queries_return_the_reference_results(duck, q, as_of):
    con, views = duck
    ts = sim.ts(pd.Timestamp(CUR[:8]), as_of).strftime("%Y-%m-%d %H:%M:%S")
    got = mve.run(q, CUR, ts, con, views)
    ref = SNAP["steps"][str(as_of)][q]
    ref = [ref] if isinstance(ref, dict) else ref
    assert len(got) == len(ref)
    key = {"hourly_output": "hour", "station_status": "station", "buffers": "buffer_id", "shift_history": "shift_id"}.get(q)
    if key:
        got = sorted(got, key=lambda r: r[key])
        ref = sorted(ref, key=lambda r: r[key])
    if q == "downtime_reasons":
        got = sorted(got, key=lambda r: (r["station"], r["reason"]))
        ref = sorted(ref, key=lambda r: (r["station"], r["reason"]))
    for g, r in zip(got, ref):
        for k, v in r.items():
            if k in ("date", "reason") and not v:
                continue
            assert _close(g[k] if k != "date" else str(g[k]), v), f"{q}@{as_of} {k}: {g[k]} != {v}"


def test_planned_stops_query(duck):
    con, views = duck
    got = mve.run("planned_stops", CUR, "2026-12-08 19:10:00", con, views)
    assert [(r["station"], r["start_minute"], r["end_minute"]) for r in got] == \
           [(r["station"], r["start_minute"], r["end_minute"]) for r in SNAP["planned_stops"]]


def test_units_are_conserved_through_every_buffer(tables):
    f, b = tables["fact_station_minute"], tables["fact_buffer_minute"]
    start = {bid: lvl for bid, *_, lvl in sim.BUFFERS}
    for bid, frm, to, cap, _ in sim.BUFFERS:
        for sid, g in b[b.buffer_id == bid].groupby("shift_id"):
            fs = f[f.shift_id == sid]
            inflow = fs[fs.station == frm].units_out.sum()
            outflow = (fs[fs.station == to].units_out + fs[fs.station == to].rework_units).sum()
            assert g.sort_values("minute").units.iloc[-1] == start[bid] + inflow - outflow
            assert g.units.between(0, cap).all()


def test_line_oee_is_a_times_p_times_q():
    for step in SNAP["steps"].values():
        k = step["shift_kpis"]
        if k["oee"] is not None:
            assert k["oee"] == pytest.approx(k["availability"] * k["performance"] * k["quality"], abs=2e-4)
            assert 0 < k["oee"] <= 1


def test_today_is_the_story_the_screen_tells():
    k = SNAP["steps"][str(SNAP["defaultAsOf"])]["shift_kpis"]
    hist = [h["good_units_by_now"] for h in SNAP["steps"][str(SNAP["defaultAsOf"])]["shift_history"]]
    assert k["good_units"] < k["plan_units_to_now"] and k["good_units"] < min(hist)       # behind plan, worst of 8
    assert k["first_pass_yield_last_60"] < 0.95                                             # test drift alert fires
    base, _ = sim.projection(k, SNAP["planned_stops"], SNAP["defaultAsOf"])
    brk, _ = sim.projection(k, SNAP["planned_stops"], SNAP["defaultAsOf"], changeover_start=sim.BREAK[0])
    actual = SNAP["steps"]["480"]["shift_kpis"]["good_units"]
    assert brk - base > 15                                                                  # the decision is worth it
    assert abs(base - actual) / actual < 0.05                                               # projection is honest


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_javascript_projection_matches_python():
    cases = [(a, s, m) for a in (120, 200, 310) for s, m in ((None, None), (360, 25), (400, 15), (330, 40))]
    script = f"""
      import {{ projectShift }} from {json.dumps((ROOT / 'app' / 'projection.js').as_uri())};
      import fs from 'fs';
      const snap = JSON.parse(fs.readFileSync({json.dumps(str(ROOT / 'app' / 'snapshot.json'))}));
      const out = {json.dumps(cases)}.map(([a, s, m]) => projectShift(snap.steps[String(a)].shift_kpis, snap.planned_stops, a,
                                                                       {{ changeoverStart: s, changeoverMinutes: m }}).units);
      console.log(JSON.stringify(out));
    """
    js = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    for (a, s, m), v in zip(cases, js):
        py, _ = sim.projection(SNAP["steps"][str(a)]["shift_kpis"], SNAP["planned_stops"], a, changeover_start=s, changeover_minutes=m)
        assert v == pytest.approx(py, abs=1e-6), (a, s, m)
