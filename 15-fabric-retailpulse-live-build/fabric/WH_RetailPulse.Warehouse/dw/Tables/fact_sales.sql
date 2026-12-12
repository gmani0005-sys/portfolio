CREATE TABLE [dw].[fact_sales] (
    [order_id]     VARCHAR (30)    NULL,
    [date_key]     INT             NULL,
    [store_id]     VARCHAR (10)    NULL,
    [product_id]   VARCHAR (10)    NULL,
    [customer_sk]  BIGINT          NULL,
    [channel]      VARCHAR (10)    NULL,
    [currency]     VARCHAR (3)     NULL,
    [promo_code]   VARCHAR (20)    NULL,
    [quantity]     INT             NULL,
    [gross_amount] DECIMAL (18, 2) NULL,
    [fx_rate_used] DECIMAL (18, 6) NULL,
    [sales_inr]    DECIMAL (18, 2) NULL,
    [load_date]    DATE            NULL
);


GO