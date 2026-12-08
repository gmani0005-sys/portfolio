-- Unity Catalog objects for workforce analytics. HR data is sensitive:
-- analysts get aggregated gold tables only; names are masked for everyone outside HR.

CREATE CATALOG IF NOT EXISTS hr;
CREATE SCHEMA IF NOT EXISTS hr.raw;
CREATE SCHEMA IF NOT EXISTS hr.bronze;
CREATE SCHEMA IF NOT EXISTS hr.gold;
CREATE VOLUME IF NOT EXISTS hr.raw.landing;

CREATE OR REPLACE FUNCTION hr.gold.mask_name(full_name STRING)
RETURNS STRING
RETURN CASE WHEN is_account_group_member('hr-business-partners') THEN full_name ELSE '***' END;

-- Run after notebook 01 has created the table
ALTER TABLE hr.gold.dim_employee ALTER COLUMN full_name SET MASK hr.gold.mask_name;

GRANT USE CATALOG ON CATALOG hr TO `people-analytics`;
GRANT USE SCHEMA ON SCHEMA hr.gold TO `people-analytics`;
GRANT SELECT ON TABLE hr.gold.fact_workforce_monthly TO `people-analytics`;
GRANT SELECT ON TABLE hr.gold.agg_attrition_12m TO `people-analytics`;
GRANT SELECT ON TABLE hr.gold.dim_employee TO `hr-business-partners`;
