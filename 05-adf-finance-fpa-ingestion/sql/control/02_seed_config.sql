/* Onboard the ERP finance tables. Adding a source = adding a row here. */
INSERT INTO control.ingestion_config
    (source_system, source_schema, source_table, load_type, watermark_column, target_table, lake_folder, load_order)
VALUES
    ('ERP', 'fin', 'chart_of_accounts', 'FULL',        NULL,          'stg.dim_account',       'raw/erp/chart_of_accounts', 10),
    ('ERP', 'fin', 'cost_centres',      'FULL',        NULL,          'stg.dim_cost_centre',   'raw/erp/cost_centres',      10),
    ('ERP', 'fin', 'gl_journal_lines',  'INCREMENTAL', 'modified_at', 'stg.gl_journal_lines',  'raw/erp/gl_journal_lines',  20);
