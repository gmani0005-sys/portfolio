"""Credit-risk checks: transitions are conserved, ratios are bounded, stress stories exist."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("credit_build", ROOT / "scripts" / "build.py")
cb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cb)


@pytest.fixture(scope="module")
def sim():
    return cb.simulate(seed=5)


def stage3_share(port, filt):
    x = port[filt(port)].groupby(["month", "stage"]).exposure_cr.sum().unstack().fillna(0)
    return x["Stage 3"] / x.sum(axis=1)


def test_transitions_from_bucket_match_previous_month_accounts(sim):
    _, port, flows, _ = sim
    m0, m1 = sorted(port.month.unique())[-2:]
    prev_accounts = port[port.month == m0].groupby("bucket").accounts.sum()
    moved_from = flows[flows.month == m1].groupby("from_bucket").accounts.sum()
    assert (prev_accounts.reindex(moved_from.index) == moved_from).all()


def test_transitions_land_in_current_month_buckets(sim):
    _, port, flows, _ = sim
    m0, m1 = sorted(port.month.unique())[-2:]
    landed = flows[(flows.month == m1) & flows.to_bucket.isin(cb.BUCKETS[:5])].groupby("to_bucket").accounts.sum()
    now = port[port.month == m1].groupby("bucket").accounts.sum()
    new_loans = now["Current"] - landed["Current"]
    assert new_loans > 0 and (landed.drop("Current") == now.drop("Current").reindex(landed.drop("Current").index)).all()


def test_provisions_bounded_by_exposure(sim):
    _, port, _, _ = sim
    assert (port.provision_cr <= port.exposure_cr + 1e-9).all() and (port.provision_cr >= 0).all()


def test_unsecured_stress_story(sim):
    _, port, _, _ = sim
    s = stage3_share(port, lambda d: d["product"].isin(["Personal Loan", "Credit Card"]))
    assert s.loc["2026-11"] > s.loc["2026-03"] * 1.3


def test_secured_book_stays_low(sim):
    _, port, _, _ = sim
    s = stage3_share(port, lambda d: d["product"] == "Home Loan")
    assert s.max() < 0.015


def test_textiles_worst_sme_sector(sim):
    _, port, _, _ = sim
    last = port[(port.month == port.month.max()) & (port["product"] == "SME Loan")]
    g = last.groupby(["sector", "stage"]).exposure_cr.sum().unstack().fillna(0)
    npa = g["Stage 3"] / g.sum(axis=1)
    assert npa.idxmax() == "Textiles"
