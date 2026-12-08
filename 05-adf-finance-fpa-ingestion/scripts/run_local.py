"""
Run the FP&A reporting views locally: the T-SQL views are transpiled to DuckDB
and executed against the sample data (no Azure needed).

    python scripts/run_local.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from local_dw import build_db  # noqa: E402

con = build_db()

print("\nYTD (Apr-Nov) by account group, INR lakh")
print(con.execute("""
    SELECT account_group,
           ROUND(SUM(ytd_actual)/1e5, 1) AS ytd_actual,
           ROUND(SUM(ytd_budget)/1e5, 1) AS ytd_budget,
           ROUND((SUM(ytd_actual) - SUM(ytd_budget)) / SUM(ytd_budget) * 100, 1) AS var_pct,
           ROUND(SUM(full_year_forecast)/1e5, 1) AS fy_forecast,
           ROUND(SUM(full_year_budget)/1e5, 1) AS fy_budget
    FROM fpa.vw_full_year_outlook GROUP BY account_group ORDER BY account_group DESC""").df().to_string(index=False))

print("\nLargest unfavourable YTD variances")
print(con.execute("""
    SELECT account_name, cost_centre_name,
           ROUND(SUM(variance_amount)/1e5, 1) AS variance_lakh,
           ROUND(SUM(variance_amount) / SUM(budget_amount) * 100, 1) AS variance_pct
    FROM fpa.vw_budget_variance WHERE is_closed = 1
    GROUP BY account_name, cost_centre_name, account_group
    HAVING (account_group = 'Revenue' AND SUM(variance_amount) < 0)
        OR (account_group <> 'Revenue' AND SUM(variance_amount) > 0)
    ORDER BY ABS(SUM(variance_amount)) DESC LIMIT 5""").df().to_string(index=False))

q = con.execute("SELECT COUNT(*) FROM read_csv_auto(?, all_varchar=true) WHERE cost_centre_code = 'CC999'",
                [str(ROOT / "data/sample/gl_journal_lines.csv")]).fetchone()[0]
print(f"\nGL lines quarantined (unmapped cost centre): {q}")
