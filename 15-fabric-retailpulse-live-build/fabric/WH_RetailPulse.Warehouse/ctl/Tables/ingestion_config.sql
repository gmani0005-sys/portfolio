CREATE TABLE [ctl].[ingestion_config] (
    [source_name]   VARCHAR (50)  NOT NULL,
    [source_folder] VARCHAR (200) NOT NULL,
    [source_file]   VARCHAR (200) NOT NULL,
    [load_type]     VARCHAR (20)  NOT NULL,
    [is_active]     BIT           NOT NULL
);


GO