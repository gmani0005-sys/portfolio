CREATE TABLE [ctl].[pipeline_run_log] (
    [run_id]        VARCHAR (64)   NULL,
    [pipeline_name] VARCHAR (100)  NULL,
    [source_name]   VARCHAR (50)   NULL,
    [run_date]      DATE           NULL,
    [status]        VARCHAR (20)   NULL,
    [files_written] INT            NULL,
    [bytes_written] BIGINT         NULL,
    [error_message] VARCHAR (4000) NULL,
    [logged_at]     DATETIME2 (6)  NULL
);


GO