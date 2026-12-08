# Activator rules: `act-fulfilment-alerts`

Activator (Fabric Real-Time Intelligence) watches the Eventhouse and notifies people when an order needs action. It doesn't wait for a nightly report.

**Source:** KQL query on the `ControlTower` Eventhouse, evaluated every **1 minute**:

```kql
OpenOrderRiskNow()
| where risk_level in ("STALLED", "BREACHED") or (risk_level == "AT_RISK" and service_level == "Express")
| project order_id, warehouse_id, region, risk_level, risk_reason, order_value, slack_minutes, current_stage
```

**Object:** `order_id` (each order is tracked separately, so an alert fires once per state change, not every minute).

| Rule | Condition | Action | Recipient |
|---|---|---|---|
| Stalled in warehouse | `risk_level` becomes `STALLED` and `current_stage` in (PAID, PICKED, PACKED) | Teams message with order, stage, minutes stuck | `#ops-<warehouse_id>` channel |
| Express at risk | `risk_level` becomes `AT_RISK` and `service_level = Express` | Teams message + Power Automate flow that offers an expedited carrier | Regional dispatch lead |
| High-value breach | `risk_level` becomes `BREACHED` and `order_value > 25,000` | Email + Teams | Customer care lead (proactive customer contact) |
| Warehouse surge | count of `STALLED` per `warehouse_id` > 25 for 15 min | Teams message | Warehouse manager + ops on-call |

**Why alert only on state changes:** one message per order transition keeps the alert volume small enough for people to act on. The replay showed AT_RISK warnings are 90% precise. STALLED warnings flag real disruptions about half the time, so they go to operations channels, not to customers.
