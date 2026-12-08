/*  FP&A model in the finance DW (Azure SQL). Staging tables are loaded by ADF;
    usp_load_fpa_model conforms them into the star schema.                   */

CREATE SCHEMA stg;
GO
CREATE SCHEMA fpa;
GO

-- Staging: truncated and reloaded by ADF on every run
CREATE TABLE stg.dim_account      (account_code VARCHAR(10), account_name VARCHAR(100), account_group VARCHAR(20));
CREATE TABLE stg.dim_cost_centre  (cost_centre_code VARCHAR(10), cost_centre_name VARCHAR(100), [function] VARCHAR(50));
CREATE TABLE stg.gl_journal_lines (journal_line_id VARCHAR(20), posting_date DATE, account_code VARCHAR(10),
                                   cost_centre_code VARCHAR(10), amount DECIMAL(18,2), currency CHAR(3), modified_at DATETIME2(0));
CREATE TABLE stg.budget           (period_start DATE, account_code VARCHAR(10), cost_centre_code VARCHAR(10),
                                   budget_amount DECIMAL(18,2), budget_version VARCHAR(20));
GO

CREATE TABLE fpa.dim_account (
    account_code   VARCHAR(10)  PRIMARY KEY,
    account_name   VARCHAR(100) NOT NULL,
    account_group  VARCHAR(20)  NOT NULL CHECK (account_group IN ('Revenue', 'COGS', 'Opex'))
);

CREATE TABLE fpa.dim_cost_centre (
    cost_centre_code  VARCHAR(10)  PRIMARY KEY,
    cost_centre_name  VARCHAR(100) NOT NULL,
    [function]        VARCHAR(50)  NOT NULL
);

CREATE TABLE fpa.fact_gl_actual (
    journal_line_id   VARCHAR(20)   PRIMARY KEY,
    posting_date      DATE          NOT NULL,
    period_start      DATE          NOT NULL,
    account_code      VARCHAR(10)   NOT NULL REFERENCES fpa.dim_account (account_code),
    cost_centre_code  VARCHAR(10)   NOT NULL REFERENCES fpa.dim_cost_centre (cost_centre_code),
    amount            DECIMAL(18,2) NOT NULL,
    modified_at       DATETIME2(0)  NOT NULL
);

CREATE TABLE fpa.fact_budget (
    budget_version    VARCHAR(20)   NOT NULL,
    period_start      DATE          NOT NULL,
    account_code      VARCHAR(10)   NOT NULL REFERENCES fpa.dim_account (account_code),
    cost_centre_code  VARCHAR(10)   NOT NULL REFERENCES fpa.dim_cost_centre (cost_centre_code),
    budget_amount     DECIMAL(18,2) NOT NULL,
    CONSTRAINT pk_fact_budget PRIMARY KEY (budget_version, period_start, account_code, cost_centre_code)
);

CREATE TABLE fpa.gl_quarantine (
    journal_line_id   VARCHAR(20),
    posting_date      DATE,
    account_code      VARCHAR(10),
    cost_centre_code  VARCHAR(10),
    amount            DECIMAL(18,2),
    dq_reason         VARCHAR(50),
    quarantined_at    DATETIME2(0) DEFAULT SYSUTCDATETIME()
);
GO

/* Upsert GL lines from staging. Lines with unknown master data go to quarantine
   instead of failing the load or silently posting to the wrong cost centre.     */
CREATE OR ALTER PROCEDURE fpa.usp_load_fpa_model
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRANSACTION;

    MERGE fpa.dim_account AS t
    USING stg.dim_account AS s ON t.account_code = s.account_code
    WHEN MATCHED THEN UPDATE SET account_name = s.account_name, account_group = s.account_group
    WHEN NOT MATCHED THEN INSERT (account_code, account_name, account_group)
                          VALUES (s.account_code, s.account_name, s.account_group);

    MERGE fpa.dim_cost_centre AS t
    USING stg.dim_cost_centre AS s ON t.cost_centre_code = s.cost_centre_code
    WHEN MATCHED THEN UPDATE SET cost_centre_name = s.cost_centre_name, [function] = s.[function]
    WHEN NOT MATCHED THEN INSERT (cost_centre_code, cost_centre_name, [function])
                          VALUES (s.cost_centre_code, s.cost_centre_name, s.[function]);

    INSERT INTO fpa.gl_quarantine (journal_line_id, posting_date, account_code, cost_centre_code, amount, dq_reason)
    SELECT s.journal_line_id, s.posting_date, s.account_code, s.cost_centre_code, s.amount,
           CASE WHEN a.account_code IS NULL THEN 'unknown_account' ELSE 'unknown_cost_centre' END
    FROM stg.gl_journal_lines AS s
    LEFT JOIN fpa.dim_account     AS a ON a.account_code = s.account_code
    LEFT JOIN fpa.dim_cost_centre AS c ON c.cost_centre_code = s.cost_centre_code
    WHERE a.account_code IS NULL OR c.cost_centre_code IS NULL;

    MERGE fpa.fact_gl_actual AS t
    USING (
        SELECT s.journal_line_id, s.posting_date,
               DATEFROMPARTS(YEAR(s.posting_date), MONTH(s.posting_date), 1) AS period_start,
               s.account_code, s.cost_centre_code, s.amount, s.modified_at
        FROM stg.gl_journal_lines AS s
        JOIN fpa.dim_account     AS a ON a.account_code = s.account_code
        JOIN fpa.dim_cost_centre AS c ON c.cost_centre_code = s.cost_centre_code
    ) AS s ON t.journal_line_id = s.journal_line_id
    WHEN MATCHED AND s.modified_at > t.modified_at THEN
        UPDATE SET posting_date = s.posting_date, period_start = s.period_start, account_code = s.account_code,
                   cost_centre_code = s.cost_centre_code, amount = s.amount, modified_at = s.modified_at
    WHEN NOT MATCHED THEN
        INSERT (journal_line_id, posting_date, period_start, account_code, cost_centre_code, amount, modified_at)
        VALUES (s.journal_line_id, s.posting_date, s.period_start, s.account_code, s.cost_centre_code, s.amount, s.modified_at);

    -- Budget: replace each version that arrives in staging
    DELETE b FROM fpa.fact_budget AS b
    WHERE b.budget_version IN (SELECT DISTINCT budget_version FROM stg.budget);

    INSERT INTO fpa.fact_budget (budget_version, period_start, account_code, cost_centre_code, budget_amount)
    SELECT s.budget_version, s.period_start, s.account_code, s.cost_centre_code, SUM(s.budget_amount)
    FROM stg.budget AS s
    JOIN fpa.dim_account     AS a ON a.account_code = s.account_code
    JOIN fpa.dim_cost_centre AS c ON c.cost_centre_code = s.cost_centre_code
    GROUP BY s.budget_version, s.period_start, s.account_code, s.cost_centre_code;

    COMMIT TRANSACTION;
END;
GO
