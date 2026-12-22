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


@pytest.mark.parametrize("build", [make_inputs, circ_inputs], ids=["rect", "circular"])
def test_row_reports_fss_calc_and_fss_used(build):
    """2026-12-10 (Service subtab columns): each row carries crackFss (strain compatibility under Ms + Ps)
    and crackFssUsed (the fss behind s_max: 0.6 fy when simplified, crackFss when actual); None where 5.6.7
    does not apply. Additive keys - every other result unchanged (golden baseline re-checked)."""
    rows = [demand(Mu=0, Ms=3000, Ps=0), demand(Mu=0, Ms=0, Ps=0)]  # fss < 0.6 fy at Ms = 3000
    cap = calculate_all(build(crack_mode="simplified"), rows, 0)
    act = calculate_all(build(crack_mode="actual"), rows, 0)
    c0, a0 = cap["row_results"][0], act["row_results"][0]
    assert c0["crackApplies"] and c0["crackFss"] > 0
    assert c0["crackFssUsed"] == pytest.approx(0.6 * 60)
    assert a0["crackFss"] == pytest.approx(c0["crackFss"]) and a0["crackFssUsed"] == pytest.approx(a0["crackFss"])
    assert a0["crackSlim"] == pytest.approx(act["flexure"]["s_crack"])
    assert cap["row_results"][1]["crackFss"] is None and cap["row_results"][1]["crackFssUsed"] is None


def test_service_subtab_shows_fss_columns():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    for k in ("ck_fss_", "ck_fssu_", "ck_s_", "ck_smax_"):
        assert f'id="{k}${{n}}"' in html, k
    assert "put('ck_fss_'+n,cap.crackFss,'stress',2)" in html


def test_fss_above_0_6fy_is_warning_and_capped_uses_0_6fy():
    """fss > 0.6 fy (5.6.7 "not to exceed 0.60 fy") is a warning, not NG, in every mode - the status comes
    from s <= s_max (2026-12-10). 2026-12-11: 'capped' = min(calculated, 0.6 fy), so above 0.6 fy its
    s_max is the 0.6 fy one (= simplified), larger than the actual s_max; below 0.6 fy it equals actual."""
    dem = [demand(Mu=0, Ms=6000, Ps=0)]
    kw = dict(nBars_bot=6, gamma_e=1.0)
    cap = calculate_all(make_inputs(crack_mode="capped", **kw), dem, 0)
    act = calculate_all(make_inputs(crack_mode="actual", **kw), dem, 0)
    sim = calculate_all(make_inputs(crack_mode="simplified", **kw), dem, 0)
    r = cap["row_results"][0]
    assert r["crackFss"] > 0.6 * 60 and r["crackFssOver"] is True
    assert act["row_results"][0]["crackFssOver"] is True and sim["row_results"][0]["crackFssOver"] is True
    assert r["crackFssUsed"] == pytest.approx(36)
    assert r["crackSlim"] == pytest.approx(sim["row_results"][0]["crackSlim"])
    assert r["crackSlim"] > act["row_results"][0]["crackSlim"]
    assert r["crackS"] <= r["crackSlim"] and r["crackStatus"] == "OK"
    fl = cap["flexure"]
    assert fl["crack_ok"] is True and fl["fss_over_limit"] is True
    assert fl["s_crack"] == pytest.approx(sim["flexure"]["s_crack"])
    low = calculate_all(make_inputs(crack_mode="capped", **kw), [demand(Mu=0, Ms=4000, Ps=0)], 0)["row_results"][0]
    assert low["crackFss"] < 36 and low["crackFssUsed"] == pytest.approx(low["crackFss"])
    assert low["crackFssOver"] is False


def test_circular_fss_above_0_6fy_is_warning():
    rows = [demand(Mu=0, Ms=5000, Ps=0)]
    r = calculate_all(circ_inputs(crack_mode="capped"), rows, 0)["row_results"][0]
    s = calculate_all(circ_inputs(crack_mode="simplified"), rows, 0)["row_results"][0]
    assert r["crackFssOver"] is True and r["crackFssUsed"] == pytest.approx(0.6 * 60)
    assert r["crackSlim"] == pytest.approx(s["crackSlim"])
    assert r["crackStatus"] == ("OK" if r["crackS"] <= r["crackSlim"] else "NG")


@pytest.mark.parametrize("build, options, moment", [
    (make_inputs, dict(nBars_bot=6), 6000),
    (circ_inputs, dict(n1=20), 8000),
])
def test_strict_stress_overrides_passing_spacing(build, options, moment):
    rows = [demand(Mu=0, Ms=m, Ps=0) for m in (moment, 4000, 0)]
    res = calculate_all(build(crack_mode="strict", gamma_e=1.0, **options), rows, 0)
    high, low, idle = res["row_results"]
    assert high["crackS"] < high["crackSlim"] and high["crackFss"] > 36
    assert high["crackDC"] == pytest.approx(high["crackFss"] / 36)
    assert high["crackStatus"] == "NG" and not res["flexure"]["crack_ok"]
    assert res["flexure"]["crackDC"] == pytest.approx(high["crackDC"])
    assert low["crackFss"] < 36 and low["crackStatus"] == "OK"
    assert low["crackDC"] == pytest.approx(low["crackFss"] / 36)
    assert low["crackGoverning"] == "Stress" and not low["crackFssOver"]
    assert idle["crackDC"] is None


def test_strict_larger_spacing_ratio_governs_regardless_of_stress_failure():
    from calc_engine import strict_crack_dc
    assert strict_crack_dc("strict", 48, 48, 9, 6)["crackDC"] == 1.5
    assert strict_crack_dc("strict", 49, 48, 9, 6) == {"crackDC": 1.5, "crackGoverning": "Spacing"}
    assert strict_crack_dc("strict", 49, 48, 9, 0)["crackDC"] == "inf"


def test_crack_mode_selector_moved_to_inputs_tab():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert 'id="crackModeSlot"' in html and "slot.appendChild(sel.closest('.form-row'))" in html
    assert html.index('id="crackModeSlot"') < html.index('id="tab-section"')  # inside the Inputs tab
    assert "s &le; s<sub>crack</sub> and f<sub>ss</sub> &le; 0.6f<sub>y</sub>" not in html
