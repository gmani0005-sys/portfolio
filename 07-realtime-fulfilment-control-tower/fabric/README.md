# Fabric layer

| Item | Purpose | Definition |
|---|---|---|
| Eventstream `es-oms-order-events` | Reads Event Hubs topic `oms.order-events` (consumer group `fabric-rti`) and writes raw JSON to the Eventhouse table `OrderEventsRaw` | Configure in the portal: source = Azure Event Hubs, destination = Eventhouse `ControlTower`, mapping `RawMapping` |
| Eventhouse `ControlTower` | Hot path: parse + validate on ingestion, latest state per order, risk scored every minute | [`eventhouse/`](eventhouse/), run in order 01 → 03 |
| Activator `act-fulfilment-alerts` | Teams/email alerts on stalled, at-risk and breached orders | [`activator/order_risk_alerts.md`](activator/order_risk_alerts.md) |
| Real-Time Dashboard | Live operations wall (30 s refresh) | [`realtime_dashboard/queries.kql`](realtime_dashboard/queries.kql) |
| Mirrored Azure Databricks catalog `mirror_supplychain` | Exposes Unity Catalog gold tables in OneLake **without copying data**; UC permissions stay authoritative | Create in the portal: New → Mirrored Azure Databricks catalog → `supplychain.control_tower` → tables `gold_fulfilment_fact`, `gold_fulfilment_hourly`, `gold_order_risk`, `gold_dim_date`, `gold_dim_warehouse` (service principal `sp-fabric-mirroring`) |
| Semantic model `FulfilmentControlTower` | Direct Lake on the mirrored tables, region RLS, 20 governed measures | [`../powerbi/FulfilmentControlTower.SemanticModel`](../powerbi/FulfilmentControlTower.SemanticModel/) |

`eventhouse/01_generated_rules.kql` is **generated** from `config/sla_rules.yaml` and the data contract (`python scripts/generate_kql.py`). CI fails if it is out of date, so the hot path (KQL) and the warm path (Databricks) always score orders with the same rules.
