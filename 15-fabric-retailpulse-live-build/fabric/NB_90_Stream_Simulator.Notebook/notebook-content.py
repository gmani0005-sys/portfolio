# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

import json, random, time, uuid, hmac, hashlib, base64, urllib.parse
from datetime import datetime, timezone
import requests

# The Eventstream custom endpoint connection string is a secret: it is never stored in the repo.
# Keep it in Azure Key Vault and read it at run time with the notebook's own identity.
KEY_VAULT_URL = "https://<your-key-vault>.vault.azure.net/"
CONN_STR = notebookutils.credentials.getSecret(KEY_VAULT_URL, "es-online-orders-connection")
DURATION_SECONDS = 600     # 10 minutes; keep runs short on F4
CITIES = ["Delhi", "Chennai", "Mumbai", "Kolkata", "Bengaluru", "Pune", "Dubai", "Singapore"]

# --- parse the connection string ---
parts = dict(p.split("=", 1) for p in CONN_STR.strip(";").split(";"))
namespace_host = parts["Endpoint"].replace("sb://", "").strip("/")
key_name, key, entity = parts["SharedAccessKeyName"], parts["SharedAccessKey"], parts["EntityPath"]
url = f"https://{namespace_host}/{entity}/messages"

def sas_token(valid_seconds=3600):
    resource = urllib.parse.quote_plus(f"https://{namespace_host}/{entity}")
    expiry = str(int(time.time() + valid_seconds))
    signature = base64.b64encode(hmac.new(key.encode(), f"{resource}\n{expiry}".encode(),
                                          hashlib.sha256).digest()).decode()
    return (f"SharedAccessSignature sr={resource}&sig={urllib.parse.quote_plus(signature)}"
            f"&se={expiry}&skn={key_name}")

headers = {"Authorization": sas_token(), "Content-Type": "application/vnd.microsoft.servicebus.json"}

sent = 0
end = time.time() + DURATION_SECONDS
while time.time() < end:
    degraded = (int(time.time()) // 60) % 10 == 7   # failure spike every 10th minute
    batch = []
    for _ in range(random.randint(5, 20)):
        evt = {
            "event_id": str(uuid.uuid4()),
            "event_time": datetime.now(timezone.utc).isoformat(),
            "order_id": f"W{uuid.uuid4().hex[:10].upper()}",
            "customer_id": f"C{random.randint(1, 3000):05d}",
            "product_id": f"P{random.randint(1, 200):04d}",
            "quantity": random.randint(1, 3),
            "amount_inr": round(random.uniform(150, 25000), 2),
            "payment_method": random.choice(["UPI", "Card", "NetBanking", "COD"]),
            "payment_status": "FAILED" if random.random() < (0.25 if degraded else 0.02) else "CAPTURED",
            "device": random.choice(["android", "ios", "web"]),
            "city": random.choice(CITIES),
        }
        batch.append({"Body": json.dumps(evt)})
    r = requests.post(url, headers=headers, data=json.dumps(batch), timeout=30)
    if r.status_code != 201:
        print("send failed:", r.status_code, r.text[:200])
        break
    sent += len(batch)
    time.sleep(1)
print(f"sent {sent} events")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
