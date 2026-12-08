"""SaaS metric checks: the MRR bridge reconciles, retention ratios are sane, cohorts start at 100%."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen = _load("saas_generate", "generate_data.py")
bld = _load("saas_build", "build_dashboard_data.py")


@pytest.fixture(scope="module")
def data():
    dim, fact = gen.generate(seed=3)
    return dim, fact, bld.movements(dim, fact)


def test_mrr_bridge_reconciles(data):
    _, _, mv = data
    calc = mv.start_mrr + mv.new + mv.expansion + mv.reactivation - mv.contraction - mv.churn
    assert (calc - mv.end_mrr).abs().max() < 0.01


def test_logo_bridge_reconciles(data):
    _, _, mv = data
    assert ((mv.logos_start + mv.logos_new - mv.logos_churned) == mv.logos_end).all()


def test_month_end_equals_next_month_start(data):
    _, _, mv = data
    by = mv.groupby("month")[["start_mrr", "end_mrr"]].sum()
    assert (by["end_mrr"].shift(1).dropna() - by["start_mrr"].iloc[1:]).abs().max() < 0.01


def test_retention_ratios(data):
    dim, fact, _ = data
    ttm = bld.ttm_retention(dim, fact)
    g = ttm.groupby("month")[["base_mrr", "current_mrr", "capped_mrr"]].sum()
    grr, nrr = g.capped_mrr / g.base_mrr, g.current_mrr / g.base_mrr
    assert (grr <= 1.0 + 1e-9).all() and (nrr >= grr).all() and (grr > 0.5).all()


def test_cohorts_start_at_100pct(data):
    dim, fact, _ = data
    co = bld.cohorts(dim, fact)
    first = co[co.age == 0].groupby("start_month")[["mrr", "cohort_mrr"]].sum()
    assert (first["mrr"] - first["cohort_mrr"]).abs().max() < 0.01


def test_price_change_story_is_in_the_data(data):
    _, _, mv = data
    smb = mv[mv.segment == "SMB"].groupby("month")[["logos_churned", "logos_start"]].sum()
    rate = smb.logos_churned / smb.logos_start
    assert rate.loc["2026-07":"2026-10"].mean() > rate.loc["2026-01":"2026-06"].mean()
