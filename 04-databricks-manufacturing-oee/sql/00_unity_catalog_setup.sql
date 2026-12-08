-- One-time Unity Catalog setup for the manufacturing OEE platform.
-- Run as a metastore / catalog admin.

CREATE CATALOG IF NOT EXISTS manufacturing COMMENT 'Manufacturing operations data';

CREATE SCHEMA IF NOT EXISTS manufacturing.raw    COMMENT 'Landing zone for IoT and MES files';
CREATE SCHEMA IF NOT EXISTS manufacturing.oee    COMMENT 'Pipeline-managed bronze/silver/gold tables (prod)';
CREATE SCHEMA IF NOT EXISTS manufacturing.oee_dev COMMENT 'Development target for the bundle';

CREATE VOLUME IF NOT EXISTS manufacturing.raw.landing COMMENT 'telemetry/ (JSON from IoT gateway), master/ (MES exports)';

-- Least-privilege access by group
GRANT USE CATALOG ON CATALOG manufacturing TO `data-platform-admins`;
GRANT ALL PRIVILEGES ON CATALOG manufacturing TO `data-platform-admins`;

GRANT USE CATALOG ON CATALOG manufacturing TO `iot-ingestion-sp`;
GRANT USE SCHEMA, READ VOLUME, WRITE VOLUME ON SCHEMA manufacturing.raw TO `iot-ingestion-sp`;

GRANT USE CATALOG ON CATALOG manufacturing TO `manufacturing-analysts`;
GRANT USE SCHEMA ON SCHEMA manufacturing.oee TO `manufacturing-analysts`;
-- Analysts query gold and the metric view only: no bronze/silver access
GRANT SELECT ON TABLE manufacturing.oee.gold_oee_hourly TO `manufacturing-analysts`;
GRANT SELECT ON TABLE manufacturing.oee.gold_temperature_anomalies TO `manufacturing-analysts`;
