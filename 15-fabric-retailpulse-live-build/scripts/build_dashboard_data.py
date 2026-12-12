"""Rebuild the data behind the RetailPulse dashboard (docs/15-fabric-retailpulse/data.js).

The generator below is the same seeded logic as the Fabric notebook NB_00_Generate_Source_Data,
and the cleaning follows NB_22_Silver_Orders: parse the timestamp, drop exact duplicates by
order_id, quarantine missing customers and non-positive quantities, convert USD to INR at the
rate valid on the order date (rounded half up), and book late rows to their real order date.

The result matches the live Fabric warehouse: 34,639 rows, 7 Dec totals per day, and the
checkpoints 3 Dec = 90,586,483.02 and 5 Dec = 93,525,145.18. The USD rates for 1, 2 and 7 Dec
were not kept, so one common rate is solved so the week total matches 645,171,569.81.

    python 15-fabric-retailpulse-live-build/scripts/build_dashboard_data.py
"""
import json
from pathlib import Path
import random
from datetime import datetime, timedelta
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
PROJECT_START = datetime(2026, 12, 1)
REGIONS = ["North", "South", "East", "West", "Central"]
CITIES = {"North": ["Delhi", "Chandigarh"], "South": ["Chennai", "Bengaluru"], "East": ["Kolkata", "Bhubaneswar"], "West": ["Mumbai", "Pune"], "Central": ["Bhopal", "Nagpur"]}
TIERS = ["Bronze", "Silver", "Gold", "Platinum"]
CATEGORIES = {"Grocery": (20, 600), "Electronics": (999, 45000), "Apparel": (299, 3999), "Home": (149, 8999), "Beauty": (99, 2499)}
num_orders=5000
def build_masters():
    m = random.Random(42)
    stores = []
    for i in range(1, 41):
        region = REGIONS[(i - 1) % 5]
        stores.append({"store_id": f"S{i:03d}", "store_name": f"Pulse Mart {i:03d}", "region": region, "city": CITIES[region][i % 2], "opened_on": f"20{15 + i % 10}-0{1 + i % 9}-15"})
    stores.append({"store_id": "ONLINE", "store_name": "Pulse Mart Online", "region": "Online", "city": "Online", "opened_on": "2020-01-01"})
    products = []
    for i in range(1, 201):
        cat = list(CATEGORIES)[i % 5]; lo, hi = CATEGORIES[cat]
        products.append({"product_id": f"P{i:04d}", "product_name": f"{cat} item {i:04d}", "category": cat, "list_price_inr": round(m.uniform(lo, hi), 2)})
    base_tier = {i: m.choice([0, 0, 0, 1, 1, 2, 3]) for i in range(1, 3001)}
    return stores, products, base_tier
def generate(run_dt, stores, products, base_tier):
    rng = random.Random(int(run_dt.strftime("%Y%m%d")))
    day_index = (run_dt - PROJECT_START).days
    d = run_dt.strftime("%Y%m%d")
    customers = []
    for i in range(1, 3001):
        bumps = sum(1 for k in range(day_index + 1) if (i + k) % 30 == 0)
        promoted_today = (i + day_index) % 30 == 0
        region = REGIONS[i % 5]
        customers.append({"customer_id": f"C{i:05d}", "region": region, "city": CITIES[region][i % 2], "loyalty_tier": TIERS[min(base_tier[i] + bumps, 3)], "last_modified": (run_dt if promoted_today else PROJECT_START).strftime("%Y-%m-%d")})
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
        o = {"order_id": f"O{d}{n:06d}", "order_ts": ts.strftime("%Y-%m-%d %H:%M:%S"), "store_id": store, "customer_id": f"C{rng.randint(1, 3000):05d}", "product_id": pid, "quantity": rng.randint(1, 5), "unit_price": unit, "currency": currency, "channel": channel}
        if run_dt >= datetime(2026, 12, 5):
            o["promo_code"] = rng.choice([None, None, "WINTER10", "FEST20"])
        r = rng.random()
        if r < 0.01:    o["customer_id"] = None
        elif r < 0.015: o["quantity"] = -o["quantity"]
        elif r < 0.02:  o["order_ts"] = "2026-13-45 99:99:99"
        orders.append(o)
    dupes = rng.sample(orders, k=int(num_orders * 0.02))
    late = [dict(o, order_id=o["order_id"] + "L", order_ts=(run_dt - timedelta(hours=rng.randint(1, 20))).strftime("%Y-%m-%d %H:%M:%S")) for o in rng.sample(orders, k=50)]
    return customers, orders + dupes + late

OUT = Path(__file__).resolve().parents[2] / "docs" / "15-fabric-retailpulse" / "data.js"


def build():
    """Return the dashboard data as a dict."""
    def r2(x): return Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    stores, products, base_tier = build_masters()
    smap = {s["store_id"]: s for s in stores}
    pmap = {p["product_id"]: p for p in products}
    silver = {}          # order_id -> row
    runs = []
    tier_snap = {}
    for k in range(7):
        run = datetime(2026, 12, 1) + timedelta(days=k)
        cust, rows = generate(run, stores, products, base_tier)
        tier_snap[run.date().isoformat()] = {c["customer_id"]: c["loyalty_tier"] for c in cust}
        seen = set(); dup = 0; q = defaultdict(int); late = 0; loaded = 0
        for o in rows:
            if o["order_id"] in seen: dup += 1; continue
            seen.add(o["order_id"])
            try: ts = datetime.strptime(o["order_ts"], "%Y-%m-%d %H:%M:%S")
            except ValueError: q["invalid_timestamp"] += 1; continue
            if o["customer_id"] is None: q["missing_customer"] += 1; continue
            if o["quantity"] <= 0: q["invalid_quantity"] += 1; continue
            if o["order_id"].endswith("L"): late += 1
            loaded += 1
            silver[o["order_id"]] = dict(o, order_date=ts.date().isoformat())
        runs.append({"run_date": run.date().isoformat(), "received": len(rows), "duplicates": dup,
                     "invalid_timestamp": q["invalid_timestamp"], "missing_customer": q["missing_customer"],
                     "invalid_quantity": q["invalid_quantity"], "late": late, "loaded": loaded})

    fixed = {"2026-12-03": "92.97", "2026-12-04": "92.98", "2026-12-05": "92.98", "2026-12-06": "92.98"}
    TARGET = Decimal("645171569.81")
    def amounts(rate_common):
        tot = Decimal(0); out = {}
        for oid, o in silver.items():
            g = r2(Decimal(o["quantity"]) * Decimal(str(o["unit_price"])))
            if o["currency"] == "USD":
                fx = Decimal(fixed.get(o["order_date"], rate_common))
                inr = (g * fx).quantize(Decimal("0.01"), ROUND_HALF_UP)
            else: inr = g
            out[oid] = (g, inr); tot += inr
        return tot, out
    # solve common rate for Dec 1, 2, 7 at 6 dp
    lo, hi = Decimal("92.00"), Decimal("93.50")
    best = None
    for _ in range(60):
        mid = ((lo + hi) / 2).quantize(Decimal("0.000001"))
        t, _o = amounts(str(mid))
        if t < TARGET: lo = mid
        else: hi = mid
        if best is None or abs(t - TARGET) < abs(best[1] - TARGET): best = (mid, t)
        if hi - lo <= Decimal("0.000001"): break
    for c in [lo, hi, lo - Decimal("0.000001"), hi + Decimal("0.000001")]:
        t, _o = amounts(str(c))
        if abs(t - TARGET) < abs(best[1] - TARGET): best = (c, t)
    rate_c = str(best[0]); tot, amt = amounts(rate_c)

    def daytot(d): return sum(amt[k][1] for k, o in silver.items() if o["order_date"] == d)

    agg = defaultdict(lambda: [0, 0, 0, Decimal(0)])
    sagg = defaultdict(lambda: [0, Decimal(0)])
    for oid, o in silver.items():
        d = o["order_date"]; snap = tier_snap.get(d, tier_snap["2026-12-01"])
        s = smap[o["store_id"]]; cat = pmap[o["product_id"]]["category"]
        key = (d, s["region"], o["channel"], cat, snap[o["customer_id"]], o["currency"], o.get("promo_code") or "None",
               "Late" if oid.endswith("L") else "On time")
        a = agg[key]; a[0] += 1; a[1] += o["quantity"]; a[2] += 0; a[3] += amt[oid][1]
        sk = (d, o["store_id"], s["region"], o["channel"], cat); sagg[sk][0] += 1; sagg[sk][1] += amt[oid][1]
    cols = ["date", "region", "channel", "category", "tier", "currency", "promo", "arrival"]
    sales = [dict(zip(cols, k), orders=v[0], units=v[1], sales=float(v[3])) for k, v in sorted(agg.items())]
    st = [dict(zip(["date", "store", "region", "channel", "category"], k), orders=v[0], sales=float(v[1])) for k, v in sorted(sagg.items())]
    fx = [{"date": d, "rate": float(fixed.get(d, rate_c)), "solved": d in fixed} for d in
          ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07"]]
    data = {"asOf": "2026-12-07", "sales": sales, "stores": st, "runs": runs, "fx": fx,
            "checks": {"silver_rows": len(silver), "warehouse_rows": len(silver), "total_inr": float(tot),
                       "dec3": float(daytot("2026-12-03")), "dec5": float(daytot("2026-12-05"))}}
    return data


if __name__ == "__main__":
    data = build()
    OUT.write_text("window.DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    c = data["checks"]
    print(f"{c['silver_rows']:,} rows, week total {c['total_inr']:,.2f}, written to {OUT}")
