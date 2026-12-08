"""
Retail lakehouse transformations (bronze -> silver -> gold).

Every function takes and returns Spark DataFrames, with no I/O, so the same
code runs in Fabric notebooks (packaged as a wheel in the Fabric Environment)
and in local unit tests.
"""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

# --------------------------------------------------------------------------- #
# Bronze
# --------------------------------------------------------------------------- #


def add_ingestion_metadata(df: DataFrame, source_name: str, batch_id: str) -> DataFrame:
    """Stamp raw rows with lineage columns. Bronze keeps source values untouched."""
    return (
        df.withColumn("_source", F.lit(source_name))
        .withColumn("_batch_id", F.lit(batch_id))
        .withColumn("_ingested_at", F.current_timestamp())
    )


# --------------------------------------------------------------------------- #
# Silver
# --------------------------------------------------------------------------- #


def clean_text(col: str) -> F.Column:
    """Trim and Title-Case a free-text column (`'  home '` -> `'Home'`)."""
    return F.initcap(F.trim(F.col(col)))


def silver_products(products: DataFrame) -> DataFrame:
    return (
        products.select(
            F.trim("product_id").alias("product_id"),
            F.trim("product_name").alias("product_name"),
            clean_text("category").alias("category"),
            F.col("unit_cost").cast("decimal(10,2)").alias("unit_cost"),
            F.col("list_price").cast("decimal(10,2)").alias("list_price"),
        )
        .dropDuplicates(["product_id"])
    )


def silver_customers(customers: DataFrame) -> DataFrame:
    return (
        customers.select(
            F.trim("customer_id").alias("customer_id"),
            F.trim("customer_name").alias("customer_name"),
            clean_text("segment").alias("segment"),
            clean_text("city").alias("city"),
            clean_text("region").alias("region"),
            F.to_date("signup_date").alias("signup_date"),
        )
        .where(F.col("customer_id") != "")
        .dropDuplicates(["customer_id"])
    )


def silver_orders(orders: DataFrame) -> DataFrame:
    """Keep the latest version of each order (source re-sends status changes)."""
    latest = Window.partitionBy("order_id").orderBy(F.col("updated_at").desc())
    return (
        orders.withColumn("order_ts", F.to_timestamp("order_ts"))
        .withColumn("updated_at", F.to_timestamp("updated_at"))
        .withColumn("customer_id", F.nullif(F.trim("customer_id"), F.lit("")))
        .withColumn("status", clean_text("status"))
        .withColumn("_rn", F.row_number().over(latest))
        .where("_rn = 1")
        .drop("_rn")
    )


def split_valid_order_lines(
    lines: DataFrame, orders: DataFrame, products: DataFrame
) -> tuple[DataFrame, DataFrame]:
    """
    Validate order lines and return (valid, quarantine).

    Rows are never silently dropped: every rejected row lands in quarantine
    with the reason, so data owners can fix the source.
    """
    known_products = products.select("product_id").withColumn("_known_product", F.lit(True))
    order_info = orders.select("order_id", "customer_id").withColumn("_known_order", F.lit(True))

    checked = (
        lines.withColumn("quantity", F.col("quantity").cast("int"))
        .withColumn("unit_price", F.col("unit_price").cast("decimal(10,2)"))
        .withColumn("discount_pct", F.col("discount_pct").cast("decimal(5,4)"))
        .join(known_products, "product_id", "left")
        .join(order_info, "order_id", "left")
        .withColumn(
            "dq_reason",
            F.when(F.col("quantity") <= 0, "non_positive_quantity")
            .when(F.col("_known_product").isNull(), "unknown_product")
            .when(F.col("_known_order").isNull(), "orphan_order_line")
            .when(F.col("customer_id").isNull(), "missing_customer")
            .when(~F.col("discount_pct").between(0, 0.9), "invalid_discount"),
        )
        .drop("_known_product", "_known_order", "customer_id")
    )
    valid = checked.where(F.col("dq_reason").isNull()).drop("dq_reason")
    quarantine = checked.where(F.col("dq_reason").isNotNull()).withColumn(
        "_quarantined_at", F.current_timestamp()
    )
    return valid, quarantine


# --------------------------------------------------------------------------- #
# Gold (star schema for the Direct Lake semantic model)
# --------------------------------------------------------------------------- #


def build_dim_date(spark, start: str, end: str) -> DataFrame:
    """Calendar dimension with an integer surrogate key (yyyymmdd)."""
    return (
        spark.sql(f"SELECT explode(sequence(to_date('{start}'), to_date('{end}'))) AS date")
        .withColumn("date_key", F.date_format("date", "yyyyMMdd").cast("int"))
        .withColumn("year", F.year("date"))
        .withColumn("quarter", F.concat(F.lit("Q"), F.quarter("date")))
        .withColumn("month_number", F.month("date"))
        .withColumn("month_name", F.date_format("date", "MMM"))
        .withColumn("year_month", F.date_format("date", "yyyy-MM"))
        .withColumn("day_of_week", F.date_format("date", "EEE"))
        .withColumn("is_weekend", F.dayofweek("date").isin(1, 7))
    )


def build_fact_sales(valid_lines: DataFrame, orders: DataFrame, products: DataFrame) -> DataFrame:
    """Line-grain sales fact. Cancelled orders are excluded; returns are kept and flagged."""
    o = orders.where(F.col("status") != "Cancelled").select(
        "order_id", "customer_id", "store_id", "order_ts", "status"
    )
    p = products.select("product_id", "unit_cost")
    gross = F.col("quantity") * F.col("unit_price")
    net = gross * (F.lit(1) - F.col("discount_pct"))
    return (
        valid_lines.join(o, "order_id", "inner")
        .join(p, "product_id", "left")
        .select(
            "order_line_id",
            "order_id",
            F.date_format("order_ts", "yyyyMMdd").cast("int").alias("date_key"),
            "customer_id",
            "product_id",
            "store_id",
            (F.col("status") == "Returned").alias("is_returned"),
            "quantity",
            F.round(gross, 2).cast("decimal(12,2)").alias("gross_amount"),
            F.round(gross - net, 2).cast("decimal(12,2)").alias("discount_amount"),
            F.round(net, 2).cast("decimal(12,2)").alias("net_amount"),
            F.round(F.col("quantity") * F.col("unit_cost"), 2).cast("decimal(12,2)").alias("cost_amount"),
        )
    )


def build_agg_daily_store_sales(fact: DataFrame) -> DataFrame:
    """Pre-aggregated table for high-traffic dashboard tiles (keeps store + date grain)."""
    sold = fact.where(~F.col("is_returned"))
    return sold.groupBy("date_key", "store_id").agg(
        F.countDistinct("order_id").alias("orders"),
        F.sum("quantity").alias("units"),
        F.sum("net_amount").alias("net_sales"),
        F.sum(F.col("net_amount") - F.col("cost_amount")).alias("gross_margin"),
    )


def data_quality_summary(quarantine: DataFrame, total_rows: int) -> DataFrame:
    """One row per rejection reason with its share of all incoming lines."""
    return (
        quarantine.groupBy("dq_reason")
        .agg(F.count("*").alias("rows"))
        .withColumn("pct_of_input", F.round(F.col("rows") / F.lit(total_rows) * 100, 3))
        .orderBy(F.col("rows").desc())
    )
