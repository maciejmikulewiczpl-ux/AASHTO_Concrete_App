"""φc / φf overrides (factor_overrides phi_c_f / phi_f_f) drive the whole
flexural φ–εt line: P–M curve, per-row Mr, Pr cap at Pn,max and the
single-section flexure φ. Use case: Extreme Event φ = 1.0 (Art. 1.3.2.1 as
quoted in 5.12.5.3.4b) or 0.9 for seismic columns (5.11.4.1.2).
With no override the code path is unchanged (pinned by test_rect_i_unchanged)."""
import pytest

from calc_engine import calculate_all
from tests.fixtures import make_inputs, demand
from tests.test_circular import circ_inputs

DEM = [demand(Pu=-200, Mu=2000, Vu=50)]


def _run(raw):
    r = calculate_all(raw, DEM, 0)
    return r["flexure"], r["row_results"][0]


def test_extreme_event_phi_one_everywhere():
    fl0, row0 = _run(make_inputs())
    fl, row = _run(make_inputs(factor_overrides={"phi_c_f": 1.0, "phi_f_f": 1.0}))
    assert {p["phi"] for p in fl["pm_curve"]} == {1.0}
    assert all(p["Pr"] == p["Pn"] and p["Mr"] == p["Mn"] for p in fl["pm_curve"])
    assert fl["phi_f"] == 1.0 and fl["Mr"] == pytest.approx(fl["Mn"])
    assert (fl["phi_cc"], fl["phi_tc"], fl["phi_k"]) == (1.0, 1.0, 0.0)
    assert abs(row["Mr"]) > abs(row0["Mr"])


def test_phi_f_override_sets_tension_bound_and_keeps_linear_transition():
    fl, _ = _run(make_inputs(factor_overrides={"phi_f_f": 0.85}))
    I = fl["pm_curve"]
    ecl, etl = 0.002, 0.005
    for p in I:
        if p["stat"] == "TC":
            assert p["phi"] == pytest.approx(0.85)
        elif p["stat"] == "CC":
            assert p["phi"] == pytest.approx(0.75)
        else:
            assert p["phi"] == pytest.approx(0.75 + 0.10 * (p["eps_t"] - ecl) / (etl - ecl))
    assert any(p["stat"] == "TR" for p in I)


def test_phi_c_override_sets_pr_cap():
    fl, _ = _run(make_inputs(factor_overrides={"phi_c_f": 0.9}))
    pm = fl["pm_curve"]
    Pn_max = min(p["Pn"] for p in pm)
    assert min(p["Pr"] for p in pm) == pytest.approx(0.9 * Pn_max)
    assert fl["phi_tc"] == 0.9 and fl["phi_cc"] == 0.9


def test_circular_seismic_column_phi_point_nine():
    r = calculate_all(circ_inputs(factor_overrides={"phi_c_f": 0.9, "phi_f_f": 0.9}), DEM, 0)
    pm = r["flexure"]["pm_curve"]
    assert {round(p["phi"], 12) for p in pm} == {0.9}
    assert r["flexure"]["phi_f"] == 0.9
