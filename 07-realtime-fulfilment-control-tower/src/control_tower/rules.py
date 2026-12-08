"""
Load the SLA rules (config/sla_rules.yaml) and the order-event data contract.

Both files are packaged next to the pipeline code, so Databricks, the KQL
generator and the tests all read exactly the same definitions.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
_CANDIDATES = [_HERE.parent.parent, _HERE.parent]  # repo layout, or files shipped beside the package


def _find(rel: str) -> Path:
    for base in _CANDIDATES:
        if (base / rel).exists():
            return base / rel
    raise FileNotFoundError(rel)


@lru_cache
def sla_rules() -> dict:
    return yaml.safe_load(_find("config/sla_rules.yaml").read_text())


@lru_cache
def contract() -> dict:
    return yaml.safe_load(_find("contracts/order_event.v2.yaml").read_text())


def stage_plan() -> list[dict]:
    """
    One row per (service level, stage) with the planned minutes to leave the stage
    and the planned minutes for all LATER stages until delivery.
    """
    rules = sla_rules()
    stages = rules["stages"]
    rows = []
    for service, minutes in rules["expected_minutes"].items():
        for i, stage in enumerate(stages[:-1]):
            remaining_after = sum(minutes[s] for s in stages[i + 1:-1])
            rows.append({"service_level": service, "stage": stage, "stage_order": i + 1,
                         "expected_minutes": float(minutes[stage]),
                         "remaining_after_minutes": float(remaining_after),
                         "scan_lag_allowance_minutes": float(rules.get("scan_lag_allowance_minutes", {}).get(stage, 0))})
    return rows


def contract_rules() -> dict[str, str]:
    """
    Translate the data contract into SQL boolean rules (name -> condition).
    Used as Lakeflow expectations and by the tests, so the contract is enforced
    from the YAML rather than hand-copied into code.
    """
    out = {}
    for name, spec in contract()["fields"].items():
        checks = []
        if spec.get("required"):
            checks.append(f"{name} IS NOT NULL")
        if "enum" in spec:
            vals = ", ".join(f"'{v}'" if isinstance(v, str) else str(v) for v in spec["enum"])
            checks.append(f"{name} IN ({vals})")
        if "pattern" in spec:
            checks.append(f"{name} RLIKE '{spec['pattern']}'")
        if "min" in spec:
            checks.append(f"{name} >= {spec['min']}")
        if checks:
            cond = " AND ".join(checks)
            out[f"contract_{name}"] = cond if spec.get("required") else f"{name} IS NULL OR ({cond})"
    return out
