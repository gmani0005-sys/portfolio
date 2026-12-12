# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

# MAGIC %%configure -f
# MAGIC {
# MAGIC     "defaultLakehouse": {
# MAGIC         "name": "LH_Curated"
# MAGIC     }
# MAGIC }


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE OR REPLACE TABLE gold.dim_date AS
# MAGIC SELECT CAST(date_format(d, 'yyyyMMdd') AS INT) AS date_key,
# MAGIC        d AS date, year(d) AS year, quarter(d) AS quarter, month(d) AS month,
# MAGIC        date_format(d, 'MMM') AS month_name, date_format(d, 'EEE') AS day_name,
# MAGIC        dayofweek(d) IN (1, 7) AS is_weekend
# MAGIC FROM (SELECT explode(sequence(to_date('2024-01-01'), to_date('2027-12-31'), interval 1 day)) AS d)

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC SELECT COUNT(*) AS days, MIN(date), MAX(date) FROM gold.dim_date

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS gold.mlv_daily_store_sales
# MAGIC (
# MAGIC   CONSTRAINT non_negative_sales CHECK (net_sales_inr >= 0) ON MISMATCH DROP
# MAGIC )
# MAGIC COMMENT 'Daily sales by store and category, INR'
# MAGIC AS
# MAGIC SELECT o.order_date, o.store_id, s.store_name, s.region, p.category,
# MAGIC        COUNT(DISTINCT o.order_id) AS orders,
# MAGIC        SUM(o.quantity)            AS units,
# MAGIC        SUM(o.gross_amount_inr)    AS net_sales_inr
# MAGIC FROM silver.sales_orders o
# MAGIC LEFT JOIN silver.stores   s ON o.store_id = s.store_id
# MAGIC LEFT JOIN silver.products p ON o.product_id = p.product_id
# MAGIC GROUP BY o.order_date, o.store_id, s.store_name, s.region, p.category

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC SELECT region, ROUND(SUM(net_sales_inr), 0) AS sales_inr
# MAGIC FROM gold.mlv_daily_store_sales
# MAGIC GROUP BY region ORDER BY sales_inr DESC

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS gold.mlv_sales_by_tier
# MAGIC COMMENT 'Sales by the loyalty tier the customer held ON the order date'
# MAGIC AS
# MAGIC SELECT o.order_date, c.loyalty_tier,
# MAGIC        COUNT(DISTINCT o.customer_id) AS customers,
# MAGIC        SUM(o.gross_amount_inr)       AS net_sales_inr
# MAGIC FROM silver.sales_orders o
# MAGIC JOIN silver.customers c
# MAGIC   ON o.customer_id = c.customer_id
# MAGIC  AND o.order_date BETWEEN c.valid_from AND c.valid_to
# MAGIC GROUP BY o.order_date, c.loyalty_tier

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS gold.mlv_data_quality_daily
# MAGIC AS
# MAGIC SELECT _ingest_date AS load_date, dq_issues, COUNT(*) AS rejected_rows
# MAGIC FROM silver.sales_orders_quarantine
# MAGIC GROUP BY _ingest_date, dq_issues

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC WITH pit AS (
# MAGIC   SELECT loyalty_tier, SUM(net_sales_inr) AS sales_point_in_time
# MAGIC   FROM gold.mlv_sales_by_tier GROUP BY loyalty_tier),
# MAGIC naive AS (
# MAGIC   SELECT c.loyalty_tier, SUM(o.gross_amount_inr) AS sales_current_tier
# MAGIC   FROM silver.sales_orders o
# MAGIC   JOIN silver.customers c ON o.customer_id = c.customer_id AND c.is_current
# MAGIC   GROUP BY c.loyalty_tier)
# MAGIC SELECT pit.loyalty_tier,
# MAGIC        ROUND(sales_point_in_time, 0) AS point_in_time,
# MAGIC        ROUND(sales_current_tier, 0)  AS using_current_tier,
# MAGIC        ROUND(sales_current_tier - sales_point_in_time, 0) AS difference
# MAGIC FROM pit JOIN naive USING (loyalty_tier)
# MAGIC ORDER BY loyalty_tier

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }
