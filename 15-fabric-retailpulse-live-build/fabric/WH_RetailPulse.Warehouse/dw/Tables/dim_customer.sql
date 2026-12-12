CREATE TABLE [dw].[dim_customer] (
    [customer_sk]  BIGINT                                                         NULL,
    [customer_id]  VARCHAR (10)                                                   NULL,
    [full_name]    VARCHAR (100) MASKED WITH (FUNCTION = 'partial(2, "xxxx", 0)') NULL,
    [region]       VARCHAR (20)                                                   NULL,
    [city]         VARCHAR (50)                                                   NULL,
    [loyalty_tier] VARCHAR (20)                                                   NULL,
    [valid_from]   DATE                                                           NULL,
    [valid_to]     DATE                                                           NULL,
    [is_current]   BIT                                                            NULL
);


GO