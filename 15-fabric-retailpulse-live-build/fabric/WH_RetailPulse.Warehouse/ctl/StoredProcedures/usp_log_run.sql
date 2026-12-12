CREATE   PROCEDURE ctl.usp_log_run
    @run_id VARCHAR(64), @pipeline_name VARCHAR(100), @source_name VARCHAR(50),
    @run_date DATE, @status VARCHAR(20), @files_written INT,
    @bytes_written BIGINT, @error_message VARCHAR(4000)
AS
BEGIN
    INSERT INTO ctl.pipeline_run_log
    VALUES (@run_id, @pipeline_name, @source_name, @run_date, @status,
            @files_written, @bytes_written, @error_message, SYSUTCDATETIME());
END;

GO