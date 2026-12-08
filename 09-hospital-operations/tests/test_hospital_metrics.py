"""Hospital metric checks: census conserves patients, rates are bounded, the built-in stories exist."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("hospital_build", ROOT / "scripts" / "build.py")
hb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hb)


@pytest.fixture(scope="module")
def built():
    beds, enc, ed = hb.generate(seed=4)
    return beds, enc, ed, hb.aggregate(beds, enc, ed)


def test_census_equals_patients_in_bed(built):
    _, enc, _, _ = built
    cen = hb.census(enc)
    day = hb.DAYS[100]
    in_bed = ((enc.admit_date <= day) & (enc.discharge_date > day)).sum()
    assert cen[cen.date == day].occupied.sum() == in_bed


def test_rates_are_bounded(built):
    *_, agg = built
    m = agg["monthly"]
    assert ((m.before_noon <= m.discharges) & (m.readmissions <= m.discharges)).all()
    e = agg["edMonth"]
    assert ((e.within_4h <= e.visits) & (e.left_without_being_seen <= e.visits - e.within_4h)).all()


def test_occupancy_is_realistic(built):
    *_, agg = built
    m = agg["monthly"].groupby("month")[["bed_days_used", "bed_days_available"]].sum()
    occ = m.bed_days_used / m.bed_days_available
    assert occ.between(0.65, 1.0).all()
    assert occ.loc[["2025-12", "2026-01", "2026-02"]].mean() > occ.loc[["2026-06", "2026-07", "2026-08"]].mean()


def test_orthopaedics_north_campus_los_story(built):
    *_, agg = built
    m = agg["monthly"]
    o = m[m.specialty == "Orthopaedics"].groupby("site")[["los_days", "discharges"]].sum()
    alos = o.los_days / o.discharges
    assert alos["North Campus"] > alos.drop("North Campus").max() + 0.8


def test_lower_acuity_waits_longer(built):
    *_, agg = built
    e = agg["edMonth"].groupby("triage_category")[["within_4h", "visits"]].sum()
    p = e.within_4h / e.visits
    assert p["1 Resuscitation"] > p["4 Less urgent"]
