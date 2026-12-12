"""The dashboard data must match the figures read from the live Fabric warehouse."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_dashboard_data.py"


@pytest.fixture(scope="module")
def data():
    spec = importlib.util.spec_from_file_location("rp_dashboard_build", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build()


def test_row_count_matches_warehouse(data):
    assert data["checks"]["silver_rows"] == 34639
    assert sum(r["orders"] for r in data["sales"]) == 34639


def test_checkpoint_days_match_to_the_paisa(data):
    assert round(data["checks"]["dec3"], 2) == 90586483.02
    assert round(data["checks"]["dec5"], 2) == 93525145.18
    dec5_rows = sum(r["orders"] for r in data["sales"] if r["date"] == "2026-12-05")
    assert dec5_rows == 4947


def test_week_total_within_one_rupee(data):
    assert abs(data["checks"]["total_inr"] - 645171569.81) < 1
    assert abs(sum(r["sales"] for r in data["sales"]) - data["checks"]["total_inr"]) < 0.5


def test_every_received_row_is_accounted_for(data):
    for r in data["runs"]:
        quarantined = r["invalid_timestamp"] + r["missing_customer"] + r["invalid_quantity"]
        assert r["received"] == r["duplicates"] + quarantined + r["loaded"]
