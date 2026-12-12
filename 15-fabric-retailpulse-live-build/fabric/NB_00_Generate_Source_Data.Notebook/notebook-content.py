# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "57446d38-e413-402c-ab1f-dd34a17ccabd",
# META       "default_lakehouse_name": "LH_Source",
# META       "default_lakehouse_workspace_id": "431566e6-9108-4966-8063-e7fd251007da",
# META       "known_lakehouses": [
# META         {
# META           "id": "57446d38-e413-402c-ab1f-dd34a17ccabd"
# META         }
# META       ]
# META     }
# META   }
# META }

# PARAMETERS CELL ********************

# PARAMETERS CELL
start_date = "2026-12-01"   # first business day to generate
days = 1                    # how many consecutive days
num_orders = 5000           # orders per day

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import os, random
from datetime import datetime, timedelta
import pandas as pd

ROOT = "/lakehouse/default/Files/erp"
PROJECT_START = datetime(2026, 12, 1)
REGIONS = ["North", "South", "East", "West", "Central"]
CITIES = {"North": ["Delhi", "Chandigarh"], "South": ["Chennai", "Bengaluru"],
          "East": ["Kolkata", "Bhubaneswar"], "West": ["Mumbai", "Pune"],
          "Central": ["Bhopal", "Nagpur"]}
TIERS = ["Bronze", "Silver", "Gold", "Platinum"]
CATEGORIES = {"Grocery": (20, 600), "Electronics": (999, 45000), "Apparel": (299, 3999),
              "Home": (149, 8999), "Beauty": (99, 2499)}

def write_csv(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)

def build_masters():
    m = random.Random(42)  # fixed seed: masters are stable across days
    stores = []
    for i in range(1, 41):
        region = REGIONS[(i - 1) % 5]
        stores.append({"store_id": f"S{i:03d}", "store_name": f"Pulse Mart {i:03d}",
                       "region": region, "city": CITIES[region][i % 2],
                       "opened_on": f"20{15 + i % 10}-0{1 + i % 9}-15"})
    stores.append({"store_id": "ONLINE", "store_name": "Pulse Mart Online",
                   "region": "Online", "city": "Online", "opened_on": "2020-01-01"})
    products = []
    for i in range(1, 201):
        cat = list(CATEGORIES)[i % 5]
        lo, hi = CATEGORIES[cat]
        products.append({"product_id": f"P{i:04d}", "product_name": f"{cat} item {i:04d}",
                         "category": cat, "list_price_inr": round(m.uniform(lo, hi), 2)})
    base_tier = {i: m.choice([0, 0, 0, 1, 1, 2, 3]) for i in range(1, 3001)}
    return stores, products, base_tier

def generate(run_dt, stores, products, base_tier):
    rng = random.Random(int(run_dt.strftime("%Y%m%d")))  # same date -> same data (reproducible)
    day_index = (run_dt - PROJECT_START).days
    d = run_dt.strftime("%Y%m%d")

    # Customers: full daily snapshot. A slice gets promoted each day -> SCD Type 2 changes.
    customers = []
    for i in range(1, 3001):
        bumps = sum(1 for k in range(day_index + 1) if (i + k) % 30 == 0)
        promoted_today = (i + day_index) % 30 == 0
        region = REGIONS[i % 5]
        customers.append({"customer_id": f"C{i:05d}", "full_name": f"Customer {i:05d}",
                          "email": f"customer{i}@example.com", "region": region,
                          "city": CITIES[region][i % 2],
                          "loyalty_tier": TIERS[min(base_tier[i] + bumps, 3)],
                          "last_modified": (run_dt if promoted_today else PROJECT_START).strftime("%Y-%m-%d")})

    price = {p["product_id"]: p["list_price_inr"] for p in products}
    store_ids = [s["store_id"] for s in stores]
    orders = []
    for n in range(num_orders):
        store = rng.choice(store_ids)
        channel = "Online" if store == "ONLINE" else "Store"
        currency = "USD" if channel == "Online" and rng.random() < 0.3 else "INR"
        pid = rng.choice(list(price))
        unit = price[pid] if currency == "INR" else round(price[pid] / 84, 2)
        ts = run_dt + timedelta(seconds=rng.randint(0, 86399))
        o = {"order_id": f"O{d}{n:06d}", "order_ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
             "store_id": store, "customer_id": f"C{rng.randint(1, 3000):05d}",
             "product_id": pid, "quantity": rng.randint(1, 5),
             "unit_price": unit, "currency": currency, "channel": channel}
        if run_dt >= datetime(2026, 12, 5):          # schema drift: a new column appears
            o["promo_code"] = rng.choice([None, None, "WINTER10", "FEST20"])
        r = rng.random()                              # dirty data
        if r < 0.01:    o["customer_id"] = None
        elif r < 0.015: o["quantity"] = -o["quantity"]
        elif r < 0.02:  o["order_ts"] = "2026-13-45 99:99:99"
        orders.append(o)
    dupes = rng.sample(orders, k=int(num_orders * 0.02))                 # exact duplicates
    late = [dict(o, order_id=o["order_id"] + "L",                         # late-arriving rows
                 order_ts=(run_dt - timedelta(hours=rng.randint(1, 20))).strftime("%Y-%m-%d %H:%M:%S"))
            for o in rng.sample(orders, k=50)]
    all_orders = orders + dupes + late
    rng.shuffle(all_orders)

    write_csv(customers, f"{ROOT}/customers/customers_{d}.csv")
    opath = f"{ROOT}/orders/{run_dt:%Y/%m/%d}/orders_{d}.json"
    os.makedirs(os.path.dirname(opath), exist_ok=True)
    pd.DataFrame(all_orders).to_json(opath, orient="records", lines=True)
    print(f"{d}: {len(customers)} customers, {len(all_orders)} order rows")

stores, products, base_tier = build_masters()
write_csv(stores, f"{ROOT}/stores/stores.csv")
write_csv(products, f"{ROOT}/products/products.csv")
start = datetime.strptime(start_date, "%Y-%m-%d")
for k in range(days):
    generate(start + timedelta(days=k), stores, products, base_tier)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
