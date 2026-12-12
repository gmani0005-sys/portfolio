CREATE VIEW ctl.watermark AS
SELECT source_name,
       MAX(run_date)  AS last_loaded_date,
       MAX(logged_at) AS updated_at
FROM ctl.pipeline_run_log
WHERE status = 'Succeeded'
GROUP BY source_name;

GO