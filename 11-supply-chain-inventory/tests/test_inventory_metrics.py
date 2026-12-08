"""Inventory checks: stock flow balances, service bounds, ABC split, supplier story."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("inventory_build", ROOT / "scripts" / "build.py")
ib = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ib)


@pytest.fixture(scope="module")
def sim():
    S, W, P = ib.simulate(seed=2)
    return S, W, P, ib.aggregate(S, W, P)


def test_stock_flow_balances(sim):
    _, W, _, _ = sim
    w = W.sort_values(["warehouse", "sku", "week"]).copy()
    w["prev"] = w.groupby(["warehouse", "sku"])["on_hand_units"].shift(1)
    w = w.dropna(subset=["prev"])
    # closing = opening + received - shipped
    assert (w.prev + w.received_units - w.served_units - w.on_hand_units).abs().max() < 1e-6


def test_service_bounds(sim):
    _, W, _, _ = sim
    assert (W.served_units <= W.demand_units + 1e-9).all() and (W.on_hand_units >= -1e-9).all()


def test_abc_split_follows_value(sim):
    S, W, _, _ = sim
    seg = ib.segment(S, W)
    val = W.groupby("sku").cogs_value.sum()
    share = val.groupby(seg.set_index("sku").abc).sum() / val.sum()
    assert share["A"] > 0.7 and share["C"] < 0.1


def test_unreliable_supplier_story(sim):
    *_, (S, weekly, snap, sup) = sim
    s = sup.groupby("supplier")[["otif", "receipts"]].sum()
    otif = s.otif / s.receipts
    assert otif.idxmin() == "Apex Components" and otif.drop("Apex Components").min() > otif["Apex Components"] + 0.2


def test_excess_concentrated_in_overbought_categories(sim):
    *_, (S, weekly, snap, sup) = sim
    ex = snap[snap.status == "Excess"].category.value_counts()
    assert ex.get("Apparel", 0) + ex.get("Home", 0) >= 0.8 * ex.sum()
