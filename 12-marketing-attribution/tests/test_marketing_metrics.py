"""Attribution checks: credit conserves conversions, last click matches the funnel, ROAS bounds, saturation story."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("marketing_build", ROOT / "scripts" / "build.py")
mb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mb)


@pytest.fixture(scope="module")
def data():
    f = mb.funnel(seed=3)
    # one market keeps the journey simulation fast
    f1 = f[f.market == "Singapore"]
    cr, avg = mb.journeys(f1, seed=4)
    return f, f1, cr, avg


@pytest.mark.parametrize("model", mb.MODELS)
@pytest.mark.parametrize("path", [["Paid Search"], ["Display", "Email"], ["Paid Social", "Display", "Affiliate", "Paid Search"]])
def test_credit_weights_sum_to_one(model, path):
    assert sum(mb.credit(path, model).values()) == pytest.approx(1.0)


def test_every_model_credits_the_same_total(data):
    _, _, cr, _ = data
    tot = cr.groupby("model")[["conversions", "revenue"]].sum()
    assert (tot.conversions.max() - tot.conversions.min()) < 1e-6 * tot.conversions.max()
    assert (tot.revenue.max() - tot.revenue.min()) < 1e-6 * tot.revenue.max()


def test_last_click_matches_funnel_by_channel(data):
    _, f1, cr, _ = data
    lc = cr[cr.model == "Last click"].groupby("channel").revenue.sum()
    fn = f1.groupby("channel").revenue.sum()
    rel = (lc.reindex(fn.index) - fn).abs() / fn
    assert rel.max() < 0.01          # only rounding of fractional orders differs


def test_roas_bounds(data):
    f, _, _, _ = data
    paid = f[f.spend > 0]
    blended = paid.revenue.sum() / paid.spend.sum()
    assert 2.5 < blended < 6.0
    assert f[f.channel == "Organic Search"].spend.sum() == 0


def test_upper_funnel_gains_credit_beyond_last_click(data):
    _, _, cr, avg = data
    share = cr.pivot_table(index="channel", columns="model", values="revenue", aggfunc="sum")
    share = share / share.sum()
    assert share.loc["Display", "Position-based"] > share.loc["Display", "Last click"]
    assert share.loc["Paid Search", "Position-based"] < share.loc["Paid Search", "Last click"]
    assert 2.0 < avg < 3.5


def test_paid_search_saturates_after_budget_increase(data):
    f, _, _, _ = data
    ps = f[(f.channel == "Paid Search") & (~f.week.dt.month.isin([10, 11]))]
    after = ps.week >= pd.Timestamp("2026-06-01")
    roas_before = ps[~after].revenue.sum() / ps[~after].spend.sum()
    roas_after = ps[after].revenue.sum() / ps[after].spend.sum()
    assert roas_after < roas_before * 0.95
