CREATE TABLE [dw].[dim_date] (
    [date_key]   INT         NULL,
    [date]       DATE        NULL,
    [year]       INT         NULL,
    [quarter]    INT         NULL,
    [month]      INT         NULL,
    [month_name] VARCHAR (3) NULL,
    [day_name]   VARCHAR (3) NULL,
    [is_weekend] BIT         NULL
);


GO