"""Generate both semantic layers from semantic_model/measures.yaml.

  semantic_model/ShiftCommand.SemanticModel/   Power BI semantic model (TMDL, Direct Lake on a Fabric lakehouse)
  databricks/sql/20_metric_view.sql             Unity Catalog metric views

Run after editing a measure. CI fails if the generated files are out of date.
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CAT = yaml.safe_load((ROOT / "semantic_model" / "measures.yaml").read_text())
PBI = ROOT / "semantic_model" / "ShiftCommand.SemanticModel"
DBX = ROOT / "databricks" / "sql" / "20_metric_views.sql"

# table -> [(column, type, summarizeBy)]
TABLES = {
    "dim_shift": [("shift_id", "string"), ("date", "dateTime"), ("shift", "string"), ("start_ts", "dateTime"),
                  ("end_ts", "dateTime"), ("plan_units", "int64"), ("is_current", "int64")],
    "dim_minute": [("shift_id", "string"), ("ts", "dateTime"), ("minute", "int64"), ("clock", "string"), ("hour", "string")],
    "dim_station": [("station", "string"), ("seq", "int64"), ("ideal_per_hour", "int64"), ("is_bottleneck", "int64")],
    "dim_buffer": [("buffer_id", "string"), ("from_station", "string"), ("to_station", "string"), ("capacity", "int64")],
    "fact_station_minute": [("shift_id", "string"), ("station", "string"), ("ts", "dateTime"), ("minute", "int64"),
                            ("state", "string"), ("reason", "string"), ("units_out", "int64"), ("rework_units", "int64"),
                            ("is_planned_time", "int64")],
    "fact_buffer_minute": [("shift_id", "string"), ("buffer_id", "string"), ("ts", "dateTime"), ("minute", "int64"),
                           ("units", "int64")],
    "fact_plan_minute": [("shift_id", "string"), ("ts", "dateTime"), ("plan_units", "double")],
    "fact_planned_stop": [("shift_id", "string"), ("station", "string"), ("type", "string"), ("reason", "string"),
                          ("start", "int64"), ("end", "int64"), ("start_ts", "dateTime"), ("end_ts", "dateTime")],
}
MEASURE_HOME = {"station_measures": "fact_station_minute", "plan_measures": "fact_plan_minute",
                "buffer_measures": "fact_buffer_minute"}
RELATIONSHIPS = [
    ("station_minute_to_minute", "fact_station_minute.ts", "dim_minute.ts"),
    ("buffer_minute_to_minute", "fact_buffer_minute.ts", "dim_minute.ts"),
    ("plan_minute_to_minute", "fact_plan_minute.ts", "dim_minute.ts"),
    ("station_minute_to_station", "fact_station_minute.station", "dim_station.station"),
    ("buffer_minute_to_buffer", "fact_buffer_minute.buffer_id", "dim_buffer.buffer_id"),
    ("minute_to_shift", "dim_minute.shift_id", "dim_shift.shift_id"),
    ("planned_stop_to_shift", "fact_planned_stop.shift_id", "dim_shift.shift_id"),
]
T = "\t"


def tmdl_table(name: str) -> str:
    lines = [f"table {name}", ""]
    for group, home in MEASURE_HOME.items():
        if home != name:
            continue
        for m in CAT[group]:
            expr = m["dax"].strip()
            if "\n" in expr:
                body = "\n".join(T * 3 + ln for ln in expr.splitlines())
                lines.append(f"{T}measure '{m['name']}' =\n{body}")
            else:
                lines.append(f"{T}measure '{m['name']}' = {expr}")
            lines += [f"{T*2}formatString: {m['format']}", f"{T*2}description: {m['description']}", ""]
    for col, typ in TABLES[name]:
        summ = "none" if typ in ("string", "dateTime") or col in ("minute", "seq", "is_current", "is_bottleneck",
                                                                    "ideal_per_hour", "capacity", "start", "end") else "sum"
        lines += [f"{T}column {col}", f"{T*2}dataType: {typ}", f"{T*2}summarizeBy: {summ}", f"{T*2}sourceColumn: {col}", ""]
    lines += [f"{T}partition {name} = entity", f"{T*2}mode: directLake", f"{T*2}source",
              f"{T*3}entityName: {name}", f"{T*3}schemaName: dbo", f"{T*3}expressionSource: DatabaseQuery", ""]
    return "\n".join(lines)


def write_pbi():
    d = PBI / "definition"
    (d / "tables").mkdir(parents=True, exist_ok=True)
    (PBI / "definition.pbism").write_text('{\n  "version": "4.0",\n  "settings": {}\n}\n')
    (d / "database.tmdl").write_text("database ShiftCommand\n\tcompatibilityLevel: 1604\n")
    model = ["model Model", "\tculture: en-IN", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-IN", ""] + [f"ref table {t}" for t in TABLES]
    (d / "model.tmdl").write_text("\n".join(model) + "\n")
    (d / "expressions.tmdl").write_text(
        "expression DatabaseQuery =\n\t\t\tlet\n\t\t\t    database = Sql.Database(\"<shift-command-lakehouse>.datawarehouse.fabric.microsoft.com\", "
        "\"<shift-command-lakehouse-id>\")\n\t\t\tin\n\t\t\t    database\n")
    rel = []
    for name, a, b in RELATIONSHIPS:
        rel += [f"relationship {name}", f"\tfromColumn: {a}", f"\ttoColumn: {b}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rel))
    for t in TABLES:
        (d / "tables" / f"{t}.tmdl").write_text(tmdl_table(t))


def metric_view(name, source, comment, dims, measures):
    out = [f"CREATE OR REPLACE VIEW shift_command.{name}", "WITH METRICS", "LANGUAGE YAML", "AS $$",
           "  version: 1.1", f"  comment: \"{comment}\"", "  source: |"]
    out += ["    " + ln for ln in source.strip().splitlines()]
    out.append("  dimensions:")
    for n, e in dims:
        out += [f"    - name: {n}", f"      expr: {e}"]
    out.append("  measures:")
    for m in measures:
        if not m.get("sql"):
            continue
        out += [f"    - name: {m['key']}", f"      expr: \"{' '.join(m['sql'].split())}\"",
                f"      comment: \"{m['description']}\""]
    out.append("$$;")
    return "\n".join(out)


def write_dbx():
    DBX.parent.mkdir(parents=True, exist_ok=True)
    station_src = """
SELECT f.shift_id, f.ts, f.minute, f.station, f.state, f.reason, f.units_out, f.rework_units, f.is_planned_time,
       s.seq, s.ideal_per_hour, s.is_bottleneck
FROM shift_command.fact_station_minute f
JOIN shift_command.dim_station s ON s.station = f.station"""
    dims = [("shift_id", "shift_id"), ("ts", "ts"), ("minute", "minute"), ("hour", "date_format(ts, 'HH:00')"),
            ("station", "station"), ("seq", "seq"), ("is_bottleneck", "is_bottleneck"), ("state", "state"),
            ("reason", "reason")]
    plan_src = "SELECT shift_id, ts, plan_units FROM shift_command.fact_plan_minute"
    sql = ["-- GENERATED by scripts/generate_models.py from semantic_model/measures.yaml. Do not edit by hand.",
           "-- The same measures as the Power BI semantic model, as Unity Catalog metric views.", "",
           "USE CATALOG IDENTIFIER(:catalog);", "",
           metric_view("line_metrics", station_src, "Line 2 station-minute metrics: output, OEE, stops", dims,
                       CAT["station_measures"]), "",
           metric_view("plan_metrics", plan_src, "Line 2 shift plan by minute",
                       [("shift_id", "shift_id"), ("ts", "ts"), ("hour", "date_format(ts, 'HH:00')")], CAT["plan_measures"]), ""]
    DBX.write_text("\n".join(sql))


if __name__ == "__main__":
    write_pbi()
    write_dbx()
    print("wrote", PBI.relative_to(ROOT), "and", DBX.relative_to(ROOT))
