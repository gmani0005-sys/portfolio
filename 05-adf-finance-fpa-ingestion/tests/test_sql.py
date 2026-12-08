"""
SQL checks: every T-SQL batch parses, and the FP&A reporting views are executed
for real (transpiled to DuckDB) against the sample data to verify the numbers.
"""
import re
from pathlib import Path

import sys

import pytest
import sqlglot

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from local_dw import build_db  # noqa: E402

SQL_FILES = sorted((ROOT / "sql").rglob("*.sql"))


def batches(path):
    return [b.strip() for b in re.split(r"^\s*GO\s*$", path.read_text(), flags=re.M) if b.strip()]


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_tsql_batches_parse(path):
    for batch in batches(path):
        # procedures are validated statement by statement between BEGIN/END
        sqlglot.parse(batch, read="tsql")


@pytest.fixture(scope="module")
def db():
    return build_db()


def test_variance_view_reconciles_to_sources(db):
    actual_view, budget_view = db.execute(
        "SELECT SUM(actual_amount), SUM(budget_amount) FROM fpa.vw_budget_variance").fetchone()
    actual_src = db.execute("SELECT SUM(amount) FROM fpa.fact_gl_actual").fetchone()[0]
    budget_src = db.execute("SELECT SUM(budget_amount) FROM fpa.fact_budget").fetchone()[0]
    assert actual_view == actual_src and budget_view == budget_src


def test_fiscal_calendar(db):
    rows = dict(db.execute("SELECT DISTINCT period_start, fiscal_month FROM fpa.vw_budget_variance").fetchall())
    by_month = {d.month: m for d, m in rows.items()}
    assert by_month[4] == 1 and by_month[12] == 9 and by_month[3] == 12
    assert {r[0] for r in db.execute("SELECT DISTINCT fiscal_year FROM fpa.vw_budget_variance").fetchall()} == {2027}


def test_favourability_depends_on_account_type(db):
    wrong = db.execute("""
        SELECT COUNT(*) FROM fpa.vw_budget_variance
        WHERE is_closed = 1 AND (
            (account_group = 'Revenue' AND (actual_amount >= budget_amount) <> (is_favourable = 1)) OR
            (account_group <> 'Revenue' AND (actual_amount <= budget_amount) <> (is_favourable = 1)))
    """).fetchone()[0]
    assert wrong == 0
    assert db.execute("SELECT COUNT(*) FROM fpa.vw_budget_variance WHERE is_closed = 0 AND is_favourable IS NOT NULL").fetchone()[0] == 0


def test_outlook_is_ytd_actual_plus_remaining_budget(db):
    bad = db.execute("""
        SELECT COUNT(*) FROM fpa.vw_full_year_outlook
        WHERE abs(full_year_forecast - (ytd_actual + (full_year_budget - ytd_budget))) > 0.01
    """).fetchone()[0]
    assert bad == 0
    closed = db.execute("SELECT COUNT(DISTINCT period_start) FROM fpa.vw_budget_variance WHERE is_closed = 1").fetchone()[0]
    assert closed == 8
