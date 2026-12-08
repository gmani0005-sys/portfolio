"""
Local stand-in for the finance DW: loads the sample CSVs into DuckDB and creates
the FP&A reporting views by transpiling the production T-SQL (sql/fpa/02_variance_views.sql).
Used by the tests and by scripts/run_local.py.
"""
import re
from pathlib import Path

import duckdb
import sqlglot

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample"


def view_select(name):
    text = (ROOT / "sql/fpa/02_variance_views.sql").read_text()
    body = text.split(f"CREATE OR ALTER VIEW {name} AS", 1)[1]
    body = re.split(r"^\s*GO\s*$", body, flags=re.M)[0].strip().rstrip(";")
    return sqlglot.transpile(body, read="tsql", write="duckdb")[0]


def build_db() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("CREATE SCHEMA fpa")
    con.execute(f"CREATE TABLE fpa.dim_account AS SELECT * FROM read_csv_auto('{SAMPLE}/dim_account.csv', all_varchar=true)")
    con.execute(f"CREATE TABLE fpa.dim_cost_centre AS SELECT * FROM read_csv_auto('{SAMPLE}/dim_cost_centre.csv', all_varchar=true)")
    # Mirrors usp_load_fpa_model: unmapped cost centres are quarantined, not posted
    con.execute(f"""
        CREATE TABLE fpa.fact_gl_actual AS
        SELECT journal_line_id, CAST(posting_date AS DATE) AS posting_date,
               CAST(date_trunc('month', CAST(posting_date AS DATE)) AS DATE) AS period_start,
               account_code, cost_centre_code, CAST(amount AS DECIMAL(18,2)) AS amount
        FROM read_csv_auto('{SAMPLE}/gl_journal_lines.csv', all_varchar=true)
        WHERE cost_centre_code IN (SELECT cost_centre_code FROM fpa.dim_cost_centre)""")
    con.execute(f"""
        CREATE TABLE fpa.fact_budget AS
        SELECT budget_version, CAST(period_start AS DATE) AS period_start, account_code, cost_centre_code,
               CAST(budget_amount AS DECIMAL(18,2)) AS budget_amount
        FROM read_csv_auto('{SAMPLE}/budget.csv', all_varchar=true)""")
    con.execute(f"CREATE VIEW fpa.vw_budget_variance AS {view_select('fpa.vw_budget_variance')}")
    con.execute(f"CREATE VIEW fpa.vw_full_year_outlook AS {view_select('fpa.vw_full_year_outlook')}")
    return con
