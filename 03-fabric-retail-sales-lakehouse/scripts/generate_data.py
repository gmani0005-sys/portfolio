"""
Generate synthetic retail source extracts (CSV) for the Fabric lakehouse.

The data deliberately contains the defects a real POS / e-commerce feed has,
so the silver layer has something to prove:
  * order re-sends (same order_id, later updated_at)  -> deduplication
  * negative / zero quantities                        -> quarantine
  * order lines for unknown products                  -> quarantine
  * orders with a missing customer                    -> quarantine
  * inconsistent text casing / whitespace             -> standardisation

Usage:
    python scripts/generate_data.py --orders 5000 --out data/sample
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

CATEGORIES = {
    "Electronics": ["Headphones", "Smartwatch", "Charger", "Speaker", "Keyboard"],
    "Home": ["Lamp", "Cushion", "Kettle", "Rug", "Frame"],
    "Apparel": ["T-Shirt", "Jacket", "Sneakers", "Cap", "Backpack"],
    "Beauty": ["Serum", "Perfume", "Lotion", "Shampoo", "Lipstick"],
    "Grocery": ["Coffee", "Tea", "Olive Oil", "Chocolate", "Granola"],
}
REGIONS = {"North": ["Delhi", "Chandigarh"], "South": ["Chennai", "Bengaluru"],
           "West": ["Mumbai", "Pune"], "East": ["Kolkata", "Bhubaneswar"]}
CHANNELS = ["Store", "Online", "Marketplace"]
SEGMENTS = ["Consumer", "Corporate", "Small Business"]


def generate(n_orders: int = 5000, seed: int = 42) -> dict[str, list[dict]]:
    rng = random.Random(seed)

    products = []
    pid = 1
    for cat, names in CATEGORIES.items():
        for name in names:
            for tier, mult in (("Basic", 1.0), ("Pro", 1.8)):
                base = rng.uniform(5, 120) * mult
                products.append({
                    "product_id": f"P{pid:04d}",
                    "product_name": f"{name} {tier}",
                    "category": cat if rng.random() > 0.05 else f"  {cat.lower()} ",  # dirty casing
                    "unit_cost": round(base * rng.uniform(0.45, 0.7), 2),
                    "list_price": round(base, 2),
                })
                pid += 1

    stores = []
    sid = 1
    for region, cities in REGIONS.items():
        for city in cities:
            for ch in CHANNELS[:2]:
                stores.append({"store_id": f"S{sid:03d}", "store_name": f"{city} {ch}",
                               "city": city, "region": region, "channel": ch})
                sid += 1
    stores.append({"store_id": "S900", "store_name": "Marketplace Hub", "city": "Online",
                   "region": "National", "channel": "Marketplace"})

    customers = []
    for i in range(1, max(200, n_orders // 5) + 1):
        region = rng.choice(list(REGIONS))
        customers.append({
            "customer_id": f"C{i:05d}",
            "customer_name": f"Customer {i:05d}",
            "segment": rng.choice(SEGMENTS),
            "city": rng.choice(REGIONS[region]),
            "region": region,
            "signup_date": (datetime(2023, 1, 1) + timedelta(days=rng.randint(0, 900))).date().isoformat(),
        })

    orders, lines = [], []
    start = datetime(2025, 1, 1)
    line_no = 0
    for i in range(1, n_orders + 1):
        ts = start + timedelta(minutes=rng.randint(0, 60 * 24 * 365))
        cust = rng.choice(customers)["customer_id"] if rng.random() > 0.01 else ""
        order = {
            "order_id": f"O{i:07d}",
            "customer_id": cust,
            "store_id": rng.choice(stores)["store_id"],
            "order_ts": ts.isoformat(sep=" ", timespec="seconds"),
            "status": rng.choices(["Completed", "Returned", "Cancelled"], [0.9, 0.06, 0.04])[0],
            "updated_at": ts.isoformat(sep=" ", timespec="seconds"),
        }
        orders.append(order)
        if rng.random() < 0.03:  # re-sent record with a later status change
            resend = dict(order, status="Returned",
                          updated_at=(ts + timedelta(days=rng.randint(1, 20))).isoformat(sep=" ", timespec="seconds"))
            orders.append(resend)
        for _ in range(rng.choices([1, 2, 3, 4], [0.5, 0.3, 0.15, 0.05])[0]):
            line_no += 1
            prod = rng.choice(products)
            qty = rng.choices([1, 2, 3, 5], [0.6, 0.25, 0.1, 0.05])[0]
            if rng.random() < 0.005:
                qty = rng.choice([0, -1])
            lines.append({
                "order_line_id": f"L{line_no:08d}",
                "order_id": order["order_id"],
                "product_id": prod["product_id"] if rng.random() > 0.003 else "P9999",
                "quantity": qty,
                "unit_price": prod["list_price"],
                "discount_pct": rng.choices([0, 0.05, 0.1, 0.2], [0.7, 0.15, 0.1, 0.05])[0],
            })

    return {"products": products, "stores": stores, "customers": customers,
            "orders": orders, "order_lines": lines}


def write_csv(tables: dict[str, list[dict]], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{name:12s} {len(rows):>7,} rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "sample")
    args = parser.parse_args()
    write_csv(generate(args.orders, args.seed), args.out)
