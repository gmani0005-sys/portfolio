-- Schema, grants and tables for the Shift Command app. In production these tables are the gold
-- layer of the line's MES / IoT pipeline (see project 04); here they load from the sample CSVs.
USE CATALOG IDENTIFIER(:catalog);
CREATE SCHEMA IF NOT EXISTS shift_command COMMENT 'Line 2 shift data for the Shift Command app';
CREATE VOLUME IF NOT EXISTS shift_command.landing;

CREATE OR REPLACE TABLE shift_command.fact_station_minute AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/fact_station_minute.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.fact_buffer_minute AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/fact_buffer_minute.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.fact_plan_minute AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/fact_plan_minute.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.fact_planned_stop AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/fact_planned_stop.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.dim_shift AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/dim_shift.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.dim_station AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/dim_station.csv', format => 'csv', header => true, inferSchema => true);
CREATE OR REPLACE TABLE shift_command.dim_buffer AS
SELECT * FROM read_files('/Volumes/' || :catalog || '/shift_command/landing/dim_buffer.csv', format => 'csv', header => true, inferSchema => true);

-- Shift leads read the metric views; only the pipeline writes.
GRANT USE SCHEMA, SELECT ON SCHEMA shift_command TO `line-2-shift-leads`;
