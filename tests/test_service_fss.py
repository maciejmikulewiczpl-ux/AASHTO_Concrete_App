"""Crack-control fss by strain compatibility under service axial + moment (user decision 2026-12-09).

Non-prestressed sections: fss comes from the moment-curvature fibre engine (mphi_engine.service_strain_state;
linear concrete in compression, no tension, all bars incl. compression steel), N = Ps and M = Ms solved
together. Before, Ps was superposed on the pure-bending cracked section (neutral axis fixed), which
under-predicted fss under compression. c_cr / Icr (pure bending) and Ieff are unchanged; prestressed sections
keep the superposition."""
import math

import pytest

from calc_engine import calculate_all
from tests.fixtures import demand, make_inputs
from tests.test_circular import circ_inputs

B, H, MS = 24.0, 36.0, 3000.0


def closed_form_fss(Ps, Ec, d, As, d_c=0.0, As_c=0.0, Es=29000.0):
    """Independent hand solution: rectangle b x h, tension steel As at d, compression steel As_c at d_c
    (displacing concrete), linear concrete, no tension; Ps (tension +) and MS about h/2."""
    def forces(c, k):
        C = 0.5 * Ec * k * c * B * c                       # concrete compression (k = curvature)
        ec_c = k * (c - d_c)
        Cs = (Es - Ec) * ec_c * As_c if d_c < c else Es * ec_c * As_c
        T = Es * k * (d - c) * As
        N = C + Cs - T                                     # compression +
        M = C * (H / 2 - c / 3) + Cs * (H / 2 - d_c) + T * (d - H / 2)
        return N, M

    def resid(c):
        N, M = forces(c, 1.0)                              # forces are linear in k
        return MS * N + Ps * M                             # N = -Ps and M = MS together

    lo, hi = 0.01, H
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if resid(lo) * resid(mid) <= 0 else (mid, hi)
    c = 0.5 * (lo + hi)
    k = MS / forces(c, 1.0)[1]
    return Es * k * (d - c), c


def _rect(Ps, **kw):
    raw = make_inputs(b=B, h=H, barN_bot=9, nBars_bot=6, crack_mode="actual", **kw)
    return raw, calculate_all(raw, [demand(Mu=1.5 * MS, Ms=MS, Ps=Ps)], 0)


@pytest.mark.parametrize("Ps", [0.0, 50.0, -100.0, -300.0])
def test_rect_fss_matches_closed_form(Ps):
    raw, res = _rect(Ps)
    fl = res["flexure"]
    fss, c = closed_form_fss(Ps, raw["Ec"], raw["d_bot"], 6.0)
    assert fl["fss"] == pytest.approx(fss, rel=2e-4)
    assert fl["c_serv"] == pytest.approx(c, rel=2e-4)
    if Ps:
        assert fl["c_serv"] != pytest.approx(fl["c_cr"])   # neutral axis moves with the axial load
    else:
        assert fl["c_serv"] == pytest.approx(fl["c_cr"], rel=2e-4)


def test_rect_fss_includes_compression_steel():
    raw, res = _rect(-100.0, barN_top=9, nBars_top=4)
    fss, _ = closed_form_fss(-100.0, raw["Ec"], raw["d_bot"], 6.0, raw["d_top"], 4.0)
    assert res["flexure"]["fss"] == pytest.approx(fss, rel=2e-4)


def test_compression_no_longer_underpredicts_and_ieff_unchanged():
    """Old superposition: Ps = -300 kip gave fss < 0 (no tension); exact is ~1.74 ksi. Ieff still uses the
    pure-bending cracked section with Ma = Ms + Ps·(h/2 − c_cr)."""
    raw, res = _rect(-300.0)
    fl = res["flexure"]
    assert fl["fss"] == pytest.approx(1.736, abs=0.01)
    assert fl["addlBM"] == pytest.approx(-300.0 * (H / 2 - fl["c_cr"]))
    # per-row crack check uses the same fss (Ps = -100: gross tension > 0.8 fr, so 5.6.7 applies)
    _, res = _rect(-100.0)
    assert res["row_results"][0]["crackSlim"] == pytest.approx(res["flexure"]["s_crack_actual"], rel=1e-9)


def test_circular_fss_strain_compatibility():
    def fl(Ps):
        return calculate_all(circ_inputs(D=36, bar1=9, n1=12, crack_mode="actual"),
                             [demand(Mu=4000, Ms=2500, Ps=Ps)], 0)["flexure"]
    f0, fc, ft = fl(0.0), fl(-200.0), fl(100.0)
    assert f0["c_serv"] == pytest.approx(f0["c_cr"], rel=1e-3)
    assert fc["c_serv"] > f0["c_serv"] > ft["c_serv"]
    assert fc["fss"] < f0["fss"] < ft["fss"]


def test_prestressed_keeps_superposition():
    res = calculate_all(make_inputs(nStrands=6, dp=30, fpe=160, sectionClass="CIP-PT", crack_mode="actual"),
                        [demand(Mu=3000, Ms=1500, Ps=-50)], 0)
    fl = res["flexure"]
    assert fl["c_serv"] == fl["c_cr"]
    M = 1500 + fl["addlBM"]
    assert math.isfinite(fl["fss"]) and fl["fss"] == pytest.approx(
        M * (fl["serv_ds"] - fl["c_cr"]) / fl["Icr"] * fl["n_mod"] + (-50) * fl["n_mod"] / (
            fl["nAs"] + fl["nAps"] + fl["c_cr"] * 36.0), rel=1e-6)
