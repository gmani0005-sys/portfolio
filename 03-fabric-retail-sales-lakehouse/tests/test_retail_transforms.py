"""Unit tests for the retail lakehouse transformations (run locally on PySpark)."""
import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "retail_generate_data", Path(__file__).resolve().parent.parent / "scripts" / "generate_data.py")
_gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gen)
generate = _gen.generate

from retail_lakehouse import transforms as t  # noqa: E402


@pytest.fixture(scope="module")
def raw(spark):
    # Bronze CSVs are read as strings, so the tests feed strings too.
    data = generate(n_orders=800, seed=7)
    return {
        name: spark.createDataFrame([{k: str(v) for k, v in r.items()} for r in rows])
        for name, rows in data.items()
    }


@pytest.fixture(scope="module")
def silver(raw):
    products = t.silver_products(raw["products"])
    orders = t.silver_orders(raw["orders"])
    valid, quarantine = t.split_valid_order_lines(raw["order_lines"], orders, products)
    return {"products": products, "orders": orders, "valid": valid, "quarantine": quarantine}


def test_bronze_adds_lineage_columns(raw):
    df = t.add_ingestion_metadata(raw["orders"], "pos_orders", "2025-01-01T00")
    assert {"_source", "_batch_id", "_ingested_at"} <= set(df.columns)
    assert df.count() == raw["orders"].count()


def test_categories_are_standardised(silver):
    cats = {r.category for r in silver["products"].select("category").distinct().collect()}
    assert cats == {"Electronics", "Home", "Apparel", "Beauty", "Grocery"}


def test_orders_are_deduplicated_to_latest_version(raw, silver):
    assert silver["orders"].count() == raw["orders"].select("order_id").distinct().count()
    assert silver["orders"].groupBy("order_id").count().where("count > 1").count() == 0


def test_dedup_keeps_latest_status(spark):
    rows = [
        {"order_id": "O1", "customer_id": "C1", "store_id": "S1", "order_ts": "2025-01-01 10:00:00",
         "status": "Completed", "updated_at": "2025-01-01 10:00:00"},
        {"order_id": "O1", "customer_id": "C1", "store_id": "S1", "order_ts": "2025-01-01 10:00:00",
         "status": "returned", "updated_at": "2025-01-05 09:00:00"},
    ]
    out = t.silver_orders(spark.createDataFrame(rows)).collect()
    assert len(out) == 1 and out[0].status == "Returned"


def test_no_rows_lost_between_valid_and_quarantine(raw, silver):
    assert silver["valid"].count() + silver["quarantine"].count() == raw["order_lines"].count()


def test_quarantine_reasons_are_known(silver):
    reasons = {r.dq_reason for r in silver["quarantine"].select("dq_reason").distinct().collect()}
    assert reasons <= {"non_positive_quantity", "unknown_product", "orphan_order_line",
                       "missing_customer", "invalid_discount"}
    assert silver["valid"].where("quantity <= 0").count() == 0


def test_fact_sales_amounts_reconcile(silver):
    fact = t.build_fact_sales(silver["valid"], silver["orders"], silver["products"])
    bad = fact.where("abs(gross_amount - discount_amount - net_amount) > 0.01").count()
    assert bad == 0
    assert fact.select("order_line_id").distinct().count() == fact.count()


def test_fact_excludes_cancelled_orders(silver):
    fact = t.build_fact_sales(silver["valid"], silver["orders"], silver["products"])
    cancelled = silver["orders"].where("status = 'Cancelled'").select("order_id")
    assert fact.join(cancelled, "order_id").count() == 0


def test_net_amount_calculation(spark):
    lines = spark.createDataFrame([{"order_line_id": "L1", "order_id": "O1", "product_id": "P1",
                                    "quantity": 2, "unit_price": Decimal("50.00"),
                                    "discount_pct": Decimal("0.1000")}])
    orders = spark.createDataFrame([{"order_id": "O1", "customer_id": "C1", "store_id": "S1",
                                     "order_ts": "2025-03-04 12:00:00", "status": "Completed"}])
    orders = orders.selectExpr("order_id", "customer_id", "store_id",
                               "to_timestamp(order_ts) AS order_ts", "status")
    products = spark.createDataFrame([{"product_id": "P1", "unit_cost": Decimal("30.00")}])
    row = t.build_fact_sales(lines, orders, products).collect()[0]
    assert row.date_key == 20250304
    assert row.net_amount == Decimal("90.00")
    assert row.discount_amount == Decimal("10.00")
    assert row.cost_amount == Decimal("60.00")


def test_dim_date_is_complete(spark):
    dim = t.build_dim_date(spark, "2025-01-01", "2025-12-31")
    assert dim.count() == 365
    assert dim.select("date_key").distinct().count() == 365


def test_daily_aggregate_matches_fact(silver):
    fact = t.build_fact_sales(silver["valid"], silver["orders"], silver["products"])
    agg = t.build_agg_daily_store_sales(fact)
    fact_total = fact.where("NOT is_returned").agg({"net_amount": "sum"}).first()[0]
    agg_total = agg.agg({"net_sales": "sum"}).first()[0]
    assert fact_total == agg_total
