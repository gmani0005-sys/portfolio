"""
Run the full bronze -> silver -> gold flow locally on the sample CSVs (no Fabric needed).

    python scripts/run_local.py
"""
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retail_lakehouse import transforms as t  # noqa: E402

spark = (SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
         .config("spark.sql.session.timeZone", "UTC").getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

read = lambda name: spark.read.option("header", True).csv(str(ROOT / "data/sample" / f"{name}.csv"))
raw = {n: read(n) for n in ["customers", "products", "stores", "orders", "order_lines"]}

products = t.silver_products(raw["products"])
orders = t.silver_orders(raw["orders"])
valid, quarantine = t.split_valid_order_lines(raw["order_lines"], orders, products)
fact = t.build_fact_sales(valid, orders, products)

print("\nRow counts")
print(f"  orders (raw -> deduplicated): {raw['orders'].count():,} -> {orders.count():,}")
print(f"  order lines (raw -> valid):   {raw['order_lines'].count():,} -> {valid.count():,}")
print(f"  fact_sales rows:              {fact.count():,}")
print("\nData-quality quarantine")
t.data_quality_summary(quarantine, raw["order_lines"].count()).show(truncate=False)
print("Headline KPIs")
sold = fact.where(~F.col("is_returned"))
fact.agg(
    F.round(F.sum(F.when(~F.col("is_returned"), F.col("net_amount"))), 0).alias("net_sales"),
    F.countDistinct("order_id").alias("orders"),
    F.round(F.sum(F.when(F.col("is_returned"), F.col("net_amount"))) / F.sum("net_amount") * 100, 1).alias("return_rate_pct"),
).show()
sold.agg(F.round((F.sum("net_amount") - F.sum("cost_amount")) / F.sum("net_amount") * 100, 1).alias("gross_margin_pct")).show()
