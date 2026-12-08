/*  Metadata-driven ingestion control framework (Azure SQL Database).
    ADF reads control.ingestion_config to decide WHAT to load and HOW,
    so onboarding a new source table is an INSERT, not a new pipeline.     */

CREATE SCHEMA control;
GO
CREATE SCHEMA audit;
GO

CREATE TABLE control.ingestion_config (
    config_id          INT IDENTITY(1,1) PRIMARY KEY,
    source_system      VARCHAR(50)   NOT NULL,          -- e.g. ERP
    source_schema      VARCHAR(128)  NOT NULL,
    source_table       VARCHAR(128)  NOT NULL,
    load_type          VARCHAR(12)   NOT NULL CHECK (load_type IN ('FULL', 'INCREMENTAL')),
    watermark_column   VARCHAR(128)  NULL,              -- required for INCREMENTAL
    target_table       VARCHAR(256)  NOT NULL,          -- staging table in the finance DW
    lake_folder        VARCHAR(256)  NOT NULL,          -- raw zone path in ADLS
    load_order         INT           NOT NULL DEFAULT 100,
    is_active          BIT           NOT NULL DEFAULT 1,
    CONSTRAINT uq_ingestion_source UNIQUE (source_system, source_schema, source_table),
    CONSTRAINT ck_incremental_has_watermark CHECK (load_type = 'FULL' OR watermark_column IS NOT NULL)
);

CREATE TABLE control.watermark (
    config_id        INT          NOT NULL PRIMARY KEY REFERENCES control.ingestion_config (config_id),
    watermark_value  DATETIME2(0) NOT NULL DEFAULT '1900-01-01',
    updated_at       DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE audit.pipeline_run_log (
    log_id          BIGINT IDENTITY(1,1) PRIMARY KEY,
    pipeline_name   VARCHAR(200)  NOT NULL,
    run_id          VARCHAR(64)   NOT NULL,
    config_id       INT           NULL,
    status          VARCHAR(20)   NOT NULL,             -- Succeeded / Failed
    rows_read       BIGINT        NULL,
    rows_copied     BIGINT        NULL,
    error_message   NVARCHAR(4000) NULL,
    logged_at       DATETIME2(0)  NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

/* Active tables in dependency order. Called by ADF's Lookup activity. */
CREATE OR ALTER PROCEDURE control.usp_get_ingestion_list
    @source_system VARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT c.config_id, c.source_schema, c.source_table, c.load_type, c.watermark_column,
           c.target_table, c.lake_folder,
           CONVERT(VARCHAR(19), COALESCE(w.watermark_value, '1900-01-01'), 120) AS last_watermark
    FROM control.ingestion_config AS c
    LEFT JOIN control.watermark AS w ON w.config_id = c.config_id
    WHERE c.is_active = 1 AND c.source_system = @source_system
    ORDER BY c.load_order, c.config_id;
END;
GO

/* Advance the watermark only after a successful copy (idempotent re-runs). */
CREATE OR ALTER PROCEDURE control.usp_update_watermark
    @config_id INT,
    @new_watermark DATETIME2(0)
AS
BEGIN
    SET NOCOUNT ON;
    MERGE control.watermark AS tgt
    USING (SELECT @config_id AS config_id, @new_watermark AS watermark_value) AS src
        ON tgt.config_id = src.config_id
    WHEN MATCHED AND src.watermark_value > tgt.watermark_value THEN
        UPDATE SET watermark_value = src.watermark_value, updated_at = SYSUTCDATETIME()
    WHEN NOT MATCHED THEN
        INSERT (config_id, watermark_value) VALUES (src.config_id, src.watermark_value);
END;
GO

CREATE OR ALTER PROCEDURE audit.usp_log_pipeline_run
    @pipeline_name VARCHAR(200),
    @run_id VARCHAR(64),
    @config_id INT = NULL,
    @status VARCHAR(20),
    @rows_read BIGINT = NULL,
    @rows_copied BIGINT = NULL,
    @error_message NVARCHAR(4000) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO audit.pipeline_run_log (pipeline_name, run_id, config_id, status, rows_read, rows_copied, error_message)
    VALUES (@pipeline_name, @run_id, @config_id, @status, @rows_read, @rows_copied, LEFT(@error_message, 4000));
END;
GO
