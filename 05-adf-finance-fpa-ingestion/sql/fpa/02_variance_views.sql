/*  Budget vs actual reporting views (read by Power BI).
    Fiscal year runs April-March; FY2027 = Apr 2026 - Mar 2027.
    Favourability depends on account type: revenue above budget is good,
    cost above budget is bad.                                                 */

CREATE OR ALTER VIEW fpa.vw_budget_variance AS
WITH actual AS (
    SELECT period_start, account_code, cost_centre_code, SUM(amount) AS actual_amount
    FROM fpa.fact_gl_actual
    GROUP BY period_start, account_code, cost_centre_code
),
budget AS (
    SELECT period_start, account_code, cost_centre_code, SUM(budget_amount) AS budget_amount
    FROM fpa.fact_budget
    WHERE budget_version = 'FY27-B1'
    GROUP BY period_start, account_code, cost_centre_code
),
closed AS (
    SELECT MAX(period_start) AS last_closed_period FROM fpa.fact_gl_actual
),
joined AS (
    SELECT
        COALESCE(a.period_start, b.period_start)         AS period_start,
        COALESCE(a.account_code, b.account_code)         AS account_code,
        COALESCE(a.cost_centre_code, b.cost_centre_code) AS cost_centre_code,
        COALESCE(a.actual_amount, 0)                     AS actual_amount,
        COALESCE(b.budget_amount, 0)                     AS budget_amount
    FROM actual AS a
    FULL OUTER JOIN budget AS b
        ON  a.period_start = b.period_start
        AND a.account_code = b.account_code
        AND a.cost_centre_code = b.cost_centre_code
)
SELECT
    j.period_start,
    CASE WHEN MONTH(j.period_start) >= 4 THEN YEAR(j.period_start) + 1 ELSE YEAR(j.period_start) END AS fiscal_year,
    (MONTH(j.period_start) + 8) % 12 + 1                                                               AS fiscal_month,
    j.account_code, acc.account_name, acc.account_group,
    j.cost_centre_code, cc.cost_centre_name, cc.[function],
    CASE WHEN j.period_start <= cl.last_closed_period THEN 1 ELSE 0 END AS is_closed,
    j.actual_amount,
    j.budget_amount,
    j.actual_amount - j.budget_amount                                     AS variance_amount,
    (j.actual_amount - j.budget_amount) / NULLIF(j.budget_amount, 0)      AS variance_pct,
    CASE
        WHEN j.period_start > cl.last_closed_period THEN NULL
        WHEN acc.account_group = 'Revenue' THEN CASE WHEN j.actual_amount >= j.budget_amount THEN 1 ELSE 0 END
        ELSE CASE WHEN j.actual_amount <= j.budget_amount THEN 1 ELSE 0 END
    END AS is_favourable
FROM joined AS j
CROSS JOIN closed AS cl
JOIN fpa.dim_account     AS acc ON acc.account_code = j.account_code
JOIN fpa.dim_cost_centre AS cc  ON cc.cost_centre_code = j.cost_centre_code;
GO

/*  Full-year outlook per account and cost centre:
    forecast = YTD actuals (closed months) + budget for the remaining months.  */
CREATE OR ALTER VIEW fpa.vw_full_year_outlook AS
SELECT
    fiscal_year, account_code, account_name, account_group, cost_centre_code, cost_centre_name,
    SUM(CASE WHEN is_closed = 1 THEN actual_amount ELSE 0 END)                       AS ytd_actual,
    SUM(CASE WHEN is_closed = 1 THEN budget_amount ELSE 0 END)                       AS ytd_budget,
    SUM(budget_amount)                                                               AS full_year_budget,
    SUM(CASE WHEN is_closed = 1 THEN actual_amount ELSE budget_amount END)           AS full_year_forecast,
    SUM(CASE WHEN is_closed = 1 THEN actual_amount ELSE budget_amount END)
        - SUM(budget_amount)                                                         AS forecast_vs_budget
FROM fpa.vw_budget_variance
GROUP BY fiscal_year, account_code, account_name, account_group, cost_centre_code, cost_centre_name;
GO
