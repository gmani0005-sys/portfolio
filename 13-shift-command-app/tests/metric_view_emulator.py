"""Run the Databricks app queries locally in DuckDB.

A Unity Catalog metric view is a source query + dimensions + measures. This emulator expands
`FROM shift_command.<metric view>` into that source query and `MEASURE(x)` into the measure's
SQL expression, transpiles Databricks SQL to DuckDB with sqlglot, and runs it on the CSVs.
It lets CI prove the Databricks queries return the same numbers as the reference results,
without a workspace.
"""
from __future__ import annotations

import re
from pathlib import Path

import duckdb
import sqlglot
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_metric_views(path: Path = ROOT / "databricks" / "sql" / "20_metric_views.sql") -> dict:
    text = path.read_text()
    views = {}
    for name, body in re.findall(r"CREATE OR REPLACE VIEW shift_command\.(\w+)\s+WITH METRICS\s+LANGUAGE YAML\s+AS \$\$(.*?)\$\$", text, re.S):
        views[name] = yaml.safe_load(body)
    return views


def connect(data_dir: Path = ROOT / "data") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for csv in data_dir.glob("*.csv"):
        con.execute(f"CREATE VIEW {csv.stem} AS SELECT * FROM read_csv_auto('{csv.as_posix()}', timestampformat='%Y-%m-%dT%H:%M:%S')")
    return con


def expand(sql: str, views: dict, params: dict) -> str:
    for name, v in views.items():
        dims = ", ".join(f"{d['expr']} AS {d['name']}" for d in v["dimensions"] if d["expr"] != d["name"])
        src = f"(SELECT *{', ' + dims if dims else ''} FROM ({v['source']}))"
        sql = re.sub(rf"FROM shift_command\.{name}\b", f"FROM {src}", sql)
        for m in v["measures"]:
            sql = re.sub(rf"MEASURE\({m['name']}\)", f"({m['expr']})", sql)
    if "MEASURE(" in sql:
        raise ValueError("unknown measure in query: " + re.search(r"MEASURE\((\w+)\)", sql).group(1))
    sql = sql.replace("shift_command.", "")
    sql = re.sub(r"^\s*--.*$", "", sql, flags=re.M)
    for k, val in params.items():
        sql = sql.replace(f":{k}", val)
    return sqlglot.transpile(sql, read="databricks", write="duckdb")[0]


def run(name: str, shift_id: str, as_of: str, con=None, views=None) -> list[dict]:
    con = con or connect()
    views = views or load_metric_views()
    sql = (ROOT / "app" / "queries" / "databricks" / f"{name}.sql").read_text()
    q = expand(sql, views, {"shift_id": f"'{shift_id}'", "as_of": f"TIMESTAMP '{as_of}'"})
    cur = con.execute(q)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
