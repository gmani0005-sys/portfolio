"""Databricks App: serves the Shift Command screen and runs its queries on the metric views.

Queries run as the signed-in user (on-behalf-of-user authorisation), so Unity Catalog grants
and row filters apply exactly as they do in SQL and dashboards. Only the seven named query
files can run; parameters are bound, never formatted into the SQL.
"""
import os
from datetime import datetime
from pathlib import Path

from databricks import sql
from databricks.sdk.core import Config
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).parent
STATIC = HERE / "static"                       # the app/ folder, copied in by scripts/package_databricks_app.py
QUERIES = {p.stem: p.read_text() for p in (STATIC / "queries" / "databricks").glob("*.sql")}
CATALOG = os.environ.get("SHIFT_COMMAND_CATALOG", "manufacturing")
cfg = Config()
app = FastAPI(title="Shift Command")


@app.get("/api/query/{name}")
def run_query(name: str, shift_id: str, as_of: str, request: Request):
    if name not in QUERIES:
        raise HTTPException(404, f"unknown query {name}")
    try:
        as_of_ts = datetime.fromisoformat(as_of)
    except ValueError:
        raise HTTPException(400, "as_of must be an ISO timestamp")
    token = request.headers.get("x-forwarded-access-token")      # the user's token, injected by Databricks Apps
    with sql.connect(server_hostname=cfg.host, http_path=f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}",
                     access_token=token, catalog=CATALOG) as conn, conn.cursor() as cur:
        cur.execute(QUERIES[name], {"shift_id": shift_id, "as_of": as_of_ts})
        cols = [c[0] for c in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    rows = [{k: (v.isoformat() if hasattr(v, "isoformat") else float(v) if v.__class__.__name__ == "Decimal" else v)
             for k, v in r.items()} for r in rows]
    return rows[0] if name == "shift_kpis" else rows


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
