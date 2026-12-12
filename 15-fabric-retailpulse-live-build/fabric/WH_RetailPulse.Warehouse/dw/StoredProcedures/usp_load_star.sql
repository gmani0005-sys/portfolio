CREATE   PROCEDURE dw.usp_load_star @run_date DATE
AS
BEGIN
  BEGIN TRY
    BEGIN TRANSACTION;

    DELETE FROM dw.dim_store;
    INSERT INTO dw.dim_store
    SELECT store_id, store_name, region, city, region_manager_email
    FROM LH_Curated.silver.stores;

    DELETE FROM dw.dim_product;
    INSERT INTO dw.dim_product
    SELECT product_id, product_name, category, list_price_inr
    FROM LH_Curated.silver.products;

    DELETE FROM dw.dim_customer;
    INSERT INTO dw.dim_customer
    SELECT customer_sk, customer_id, full_name, region, city, loyalty_tier,
           valid_from, valid_to, is_current
    FROM LH_Curated.silver.customers;
    INSERT INTO dw.dim_customer
    VALUES (-1, 'UNKNOWN', 'Unknown customer', 'Unknown', 'Unknown', 'Unknown',
            '1900-01-01', '9999-12-31', 1);

    DELETE FROM dw.dim_date;
    INSERT INTO dw.dim_date
    SELECT date_key, [date], [year], [quarter], [month], month_name, day_name, is_weekend
    FROM LH_Curated.gold.dim_date;

    DELETE FROM dw.fact_sales
    WHERE order_id IN (SELECT order_id FROM LH_Curated.silver.sales_orders
                       WHERE _ingest_date = @run_date);

    INSERT INTO dw.fact_sales
    SELECT o.order_id,
           CAST(CONVERT(CHAR(8), o.order_date, 112) AS INT),
           o.store_id, o.product_id,
           COALESCE(c.customer_sk, -1),
           o.channel, o.currency, o.promo_code, o.quantity,
           o.gross_amount, o.fx_rate_used, o.gross_amount_inr, @run_date
    FROM LH_Curated.silver.sales_orders o
    LEFT JOIN LH_Curated.silver.customers c
           ON c.customer_id = o.customer_id
          AND o.order_date BETWEEN c.valid_from AND c.valid_to
    WHERE o._ingest_date = @run_date;

    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;   -- re-raise so the caller (and later the pipeline) sees the failure
  END CATCH
END;

GO