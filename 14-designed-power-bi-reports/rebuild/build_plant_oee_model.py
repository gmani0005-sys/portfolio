"""Rebuild the Plant OEE report's semantic model on my own data and measure definitions.

The generated report keeps its pages and visuals; this script replaces what sits under them:
  * Data: 12 months x 4 lines of ADDITIVE OEE components (planned/run minutes, ideal, total and good units)
    from a simple plant simulation, instead of a pre-computed OeeRate per row
  * OEE = good units / (ideal rate x planned time) = Availability x Performance x Quality, correct at any grain
  * Targets: a Targets table the business owns, instead of actual x 1.08
  * Header: the refresh time stamped at refresh (calculated table), instead of NOW() at render

Usage: python build_plant_oee_model.py <path to Plant_OEE.SemanticModel/definition>
Writes data/plant_oee_line_month.csv and data/targets.csv next to this script as well.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WORKDAYS = [21, 20, 22, 21, 22, 21, 22, 21, 21, 22, 20, 19]
SHIFT_MIN, BREAK_MIN, SHIFTS = 480, 30, 2
#          line         ideal/h  availability  performance  first-pass yield  plan % of ideal
LINES = {"Machining": (9.0,  0.82, 0.90, 0.975, 0.78),
         "Assembly":  (14.0, 0.86, 0.91, 0.968, 0.80),
         "Finishing": (4.5,  0.88, 0.92, 0.985, 0.82),
         "Packaging": (22.0, 0.80, 0.86, 0.962, 0.76)}
TARGETS = [("OEE", 0.72), ("Defect Rate", 0.03), ("Production Yield", 0.97), ("Equipment Downtime", 60),
           ("Critical Stock Items", 1), ("Overdue Maintenance", 0.5), ("Schedule Attainment", 0.95),
           ("Maintenance Compliance", 0.95), ("Stock Health", 0.90), ("Cycle Time", 1.0)]


def simulate(seed=14):
    rng = np.random.default_rng(seed)
    rows = []
    for m, (mon, days) in enumerate(zip(MONTHS, WORKDAYS), start=1):
        for line, (ideal, a0, p0, q0, plan_pct) in LINES.items():
            a, p, q = a0, p0, q0
            if line == "Machining" and m >= 7:      # planned-maintenance programme from July lifts availability
                a += 0.05
            if line == "Packaging" and m >= 10:     # Q4 peak: more SKU changeovers on the packing line
                a -= 0.04 + 0.01 * (m - 10)
            a = float(np.clip(a + rng.normal(0, 0.015), 0.6, 0.97))
            p = float(np.clip(p + rng.normal(0, 0.012), 0.7, 0.99))
            q = float(np.clip(q + rng.normal(0, 0.004), 0.9, 0.995))
            planned = days * SHIFTS * (SHIFT_MIN - BREAK_MIN)
            run = round(planned * a)
            total = round(ideal / 60 * run * p)
            good = round(total * q)
            pm_due = int(rng.integers(8, 13))
            pm_done = pm_due - int(rng.binomial(pm_due, 0.07 if not (line == "Machining" and m >= 7) else 0.02))
            skus = 40
            rows.append({"Period": mon, "PeriodIndex": m, "Range": ["Jan-Mar", "Apr-Jun", "Jul-Sep", "Oct-Dec"][(m - 1) // 3],
                         "RangeIndex": (m - 1) // 3 + 1, "Line": line, "PlannedMinutes": planned, "RunMinutes": run,
                         "IdealPerHour": ideal, "Units": total, "GoodUnits": good, "DefectUnits": total - good,
                         "PlannedUnits": round(ideal / 60 * planned * plan_pct), "WorkOrders": int(round(total / 20)),
                         "DowntimeHours": round((planned - run) / 60, 1),
                         "StockAlerts": int(rng.poisson(0.8 if line != "Packaging" else 1.4)),
                         "OverdueJobs": pm_due - pm_done, "PmDue": pm_due, "PmDone": pm_done,
                         "SkusTracked": skus, "SkusInRange": skus - int(rng.poisson(3))})
    return pd.DataFrame(rows)


TYPES = {"Period": "string", "PeriodIndex": "int64", "Range": "string", "RangeIndex": "int64", "Line": "string"}
DAX_T = {"string": "STRING", "int64": "INTEGER", "double": "DOUBLE"}

MEASURES = {
    "Header Meta": '"Jan to Dec 2026 · Data refreshed " & FORMAT(MAX(RefreshLog[RefreshedAt]), "d mmm yyyy")',
    # OEE from additive components: good units / ideal units in planned time
    "OEE": "DIVIDE(SUM('Data'[GoodUnits]), SUMX('Data', 'Data'[IdealPerHour] / 60 * 'Data'[PlannedMinutes]))",
    "Availability": "DIVIDE(SUM('Data'[RunMinutes]), SUM('Data'[PlannedMinutes]))",
    "Performance": "DIVIDE(SUM('Data'[Units]), SUMX('Data', 'Data'[IdealPerHour] / 60 * 'Data'[RunMinutes]))",
    "Quality": "DIVIDE(SUM('Data'[GoodUnits]), SUM('Data'[Units]))",
    "Schedule Attainment": "DIVIDE(SUM('Data'[Units]), SUM('Data'[PlannedUnits]))",
    "Maintenance Compliance": "DIVIDE(SUM('Data'[PmDone]), SUM('Data'[PmDue]))",
    "Stock Health": "DIVIDE(SUM('Data'[SkusInRange]), SUM('Data'[SkusTracked]))",
    "Cycle Time": "DIVIDE(SUM('Data'[RunMinutes]), SUM('Data'[Units]))",
}
RATE_TARGETS = ["OEE", "Defect Rate", "Production Yield", "Schedule Attainment", "Maintenance Compliance", "Stock Health"]
COUNT_TARGETS = ["Equipment Downtime", "Critical Stock Items", "Overdue Maintenance"]   # per line per month


def target_expr(kpi):
    if kpi in RATE_TARGETS:
        return f'LOOKUPVALUE(Targets[Target], Targets[KPI], "{kpi}")'
    if kpi in COUNT_TARGETS:
        return (f"SUMX(SUMMARIZE('Data', 'Data'[Period], 'Data'[Line]), "
                f'LOOKUPVALUE(Targets[Target], Targets[KPI], "{kpi}"))')
    # Cycle Time: target is "at ideal rate"; minutes per unit weighted by output
    return "DIVIDE(SUMX('Data', 60 / 'Data'[IdealPerHour] * 'Data'[Units]), SUM('Data'[Units]))"


def rewrite(defdir: Path, df: pd.DataFrame):
    t = (defdir / "tables" / "Data.tmdl").read_text(encoding="utf-8")
    head, rest = t.split("\n\tcolumn ", 1)
    measures_part = rest[rest.index("\n\tmeasure "):rest.index("\n\tpartition ")]
    cols = []
    for c in df.columns:
        typ = TYPES.get(c, "double" if df[c].dtype.kind == "f" else "int64")
        extra = "\t\tsortByColumn: PeriodIndex\n" if c == "Period" else ""
        extra += "\t\tsortByColumn: RangeIndex\n" if c == "Range" else ""
        cols.append(f"\tcolumn {c}\n\t\tdataType: {typ}\n\t\tsummarizeBy: none\n\t\tisNameInferred\n"
                    f"\t\tsourceColumn: [{c}]\n{extra}")
    # measures: replace definitions by name, keep everything else the generator wrote
    for name, expr in MEASURES.items():
        q = f"'{name}'" if " " in name else name
        if re.search(rf"\n\tmeasure {re.escape(q)} = ", measures_part):
            measures_part = re.sub(rf"(\n\tmeasure {re.escape(q)} = )[^\n]*", lambda m: m.group(1) + expr, measures_part)
        else:
            fmt = "0.0%" if name in ("Availability", "Performance", "Quality") else "0.00"
            measures_part += f"\n\tmeasure {q} = {expr}\n\t\tformatString: {fmt}\n"
    for kpi, _ in TARGETS:
        q = f"'{kpi} Target'"
        measures_part = re.sub(rf"(\n\tmeasure {re.escape(q)} = )[^\n]*", lambda m: m.group(1) + target_expr(kpi), measures_part)
        g = f"'{kpi} Gap'"
        measures_part = re.sub(rf"(\n\tmeasure {re.escape(g)} = )[^\n]*", lambda m: m.group(1) + f"[{kpi}] - [{kpi} Target]",
                               measures_part)
    header = ", ".join(f'"{c}", {DAX_T[TYPES.get(c, "double" if df[c].dtype.kind == "f" else "int64")]}' for c in df.columns)

    def lit(v):
        return f'"{v}"' if isinstance(v, str) else (f"{v:g}" if isinstance(v, float) else str(int(v)))
    body = ",\n".join("\t\t\t\t        {" + ", ".join(lit(v) for v in r) + "}" for r in df.itertuples(index=False))
    part = ("\n\tpartition Data = calculated\n\t\tmode: import\n\t\tsource =\n\t\t\t\tDATATABLE(\n"
            f"\t\t\t\t    {header},\n\t\t\t\t    {{\n{body}\n\t\t\t\t    }}\n\t\t\t\t)\n")
    (defdir / "tables" / "Data.tmdl").write_text(head + "\n" + "\n".join(cols) + measures_part + "\n" + part, encoding="utf-8")

    tg = ",\n".join(f'\t\t\t\t        {{"{k}", {v}}}' for k, v in TARGETS)
    (defdir / "tables" / "Targets.tmdl").write_text(
        "table Targets\n\n\tcolumn KPI\n\t\tdataType: string\n\t\tsummarizeBy: none\n\t\tisNameInferred\n\t\tsourceColumn: [KPI]\n\n"
        "\tcolumn Target\n\t\tdataType: double\n\t\tsummarizeBy: none\n\t\tisNameInferred\n\t\tsourceColumn: [Target]\n\n"
        "\tpartition Targets = calculated\n\t\tmode: import\n\t\tsource =\n\t\t\t\tDATATABLE(\n"
        f'\t\t\t\t    "KPI", STRING, "Target", DOUBLE,\n\t\t\t\t    {{\n{tg}\n\t\t\t\t    }}\n\t\t\t\t)\n', encoding="utf-8")
    (defdir / "tables" / "RefreshLog.tmdl").write_text(
        "table RefreshLog\n\n\tcolumn RefreshedAt\n\t\tdataType: dateTime\n\t\tsummarizeBy: none\n\t\tisNameInferred\n"
        "\t\tsourceColumn: [RefreshedAt]\n\n\tpartition RefreshLog = calculated\n\t\tmode: import\n\t\tsource = ROW(\"RefreshedAt\", UTCNOW())\n",
        encoding="utf-8")
    mt = (defdir / "model.tmdl").read_text(encoding="utf-8")
    for tname in ("Targets", "RefreshLog"):
        if f"ref table {tname}" not in mt:
            mt = mt.rstrip("\n") + f"\nref table {tname}\n"
    (defdir / "model.tmdl").write_text(mt, encoding="utf-8")


if __name__ == "__main__":
    df = simulate()
    (HERE / "data").mkdir(exist_ok=True)
    df.to_csv(HERE / "data" / "plant_oee_line_month.csv", index=False)
    pd.DataFrame(TARGETS, columns=["KPI", "Target"]).to_csv(HERE / "data" / "targets.csv", index=False)
    if len(sys.argv) > 1:
        rewrite(Path(sys.argv[1]), df)
    oee = df.GoodUnits.sum() / (df.IdealPerHour / 60 * df.PlannedMinutes).sum()
    row = df.GoodUnits / (df.IdealPerHour / 60 * df.PlannedMinutes)
    print(f"OEE from components {oee:.3f} | simple average of row OEEs {row.mean():.3f}")
    print(df.assign(oee=row).groupby("Line").apply(lambda g: g.GoodUnits.sum() / (g.IdealPerHour / 60 * g.PlannedMinutes).sum()).round(3).to_dict())
    print(df.assign(oee=row).groupby("PeriodIndex").oee.mean().round(3).tolist())
