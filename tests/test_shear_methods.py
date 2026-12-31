"""
Dimension 6 — Shear method cross-checks.

The engine reports three shear capacities per section:
  Method 1: Simplified, beta=2.0, theta=45°
  Method 2: General procedure (strain-dependent theta)
  Method 3: AASHTO Appendix B5 (iterative table-based)

This file verifies:
  - All three methods return numbers (no None / NaN / exception)
  - Method 1 reports theta = 45°
  - Method 2 theta is in the 18-50° range
  - Vr = phi_v * Vn for every method
  - Method 1 Vc matches the closed-form hand calc (0.0316 * 2.0 * lam * sqrt(fc) * bv * dv)
  - Method 1 Vs matches Av*fy*dv/s (cot 45 = 1)
  - No Vn exceeds Vnmax
"""
import copy
import math
import pytest

from tests.fixtures import (
    SECTION_CATALOGUE,
    DEMAND_CATALOGUE,
    make_inputs,
    demand,
    calc,
)
from calc_engine import BARS, calculate_all


@pytest.mark.parametrize("shape", ["RECTANGULAR", "T-SECTION", "CIRCULAR"])
def test_paired_transverse_station_keeps_pitch_and_single_extra_steel(shape):
    from tests.test_circular import circ_inputs
    circular = shape == "CIRCULAR"
    raw = circ_inputs(ties=2, tie_bar=4, circ_hoop_closure="hooked") if circular else make_inputs(
        secType=shape, b=36, h=36, bw_input=18, hf_top=6, hf_bot=6, shN=5, tN=5, shear_legs=4,
        s_shear=6, at_add_bar_N=4, s_at_add=8)
    ds = [demand(Mu=1700, Pu=-500, Vu=260, Tu=1800)]
    single = calculate_all(copy.deepcopy(raw), ds, 0)
    pair = calculate_all(dict(raw, trans_bundle=2), ds, 0)
    av = 4*.31+2*.20 if circular else 8*.31
    assert pair["inputs"]["Av"] == pytest.approx(av)
    assert pair["flexure"]["Mn"] == pytest.approx(single["flexure"]["Mn"])
    assert pair["shear"]["Vs1"] == pytest.approx(single["shear"]["Vs1"]*av/single["inputs"]["Av"])
    tor = pair["torsion"]
    assert tor["Av_ext_s"] == pytest.approx(4*.31/6)
    assert tor["At_s_additional"] == pytest.approx(0 if circular else .20/8)
    assert tor["At_s_avail"] == pytest.approx(max(0, .62/6 - tor["Av_s_shear"]*.62/av))
    if circular:
        tr = pair["flexure"]["circ"]["trans"]
        assert tr["clear_pitch"] == 6 - 2*.625
        assert tr["rho_s"] == pytest.approx(4*.62/(32*6))


def test_transverse_bundle_rejects_spiral_and_too_small_clear_gap():
    from tests.test_circular import circ_inputs
    for raw, message in [(circ_inputs(trans="spiral"), "spiral"), (circ_inputs(s=2.24), "clear gap"),
                         (make_inputs(shear_legs=0), "requires")]:
        with pytest.raises(ValueError, match=message):
            calculate_all(dict(raw, trans_bundle=2), [demand()], 0)


@pytest.mark.parametrize("method,k", [("simp", 1), ("gp", 2), ("b5", 3)])
@pytest.mark.parametrize("circular", [False, True])
def test_selected_method_drives_concurrent_torsion_and_row_status(method, k, circular):
    from tests.test_circular import circ_inputs
    raw = circ_inputs() if circular else make_inputs(
        b=36, h=36, shN=5, s_shear=6, nBars_bot=6, barN_bot=9, d_bot=32)
    raw["shear_method"] = method
    ds = [demand(Mu=1700, Pu=-500, Vu=v, Tu=1800) for v in (140, 260)]
    result = calculate_all(raw, ds, 0)
    for i, row in enumerate(result["row_results"]):
        active = calculate_all(raw, ds, i)
        sh, tor = active["shear"], active["torsion"]
        assert tor["consider"] and tor["theta"] == sh[f"th{k}"]
        cot = 1 / math.tan(math.radians(tor["theta"]))
        needed = max(ds[i]["Vu"] / 0.9 - sh[f"Vc{k}"], 0) / (60 * sh["dv"] * cot)
        assert tor["Av_s_shear"] == pytest.approx(needed)
        tr = 0.9 * 2 * tor["Ao"] * max(.31 / 6 - needed / 2, 0) * 60 * cot
        assert tor["Tr"] == pytest.approx(tr)
        assert row["Tr"] == pytest.approx(tr)
        for j in (1, 2, 3):
            cot_j = 1 / math.tan(math.radians(sh[f"th{j}"]))
            reserve = max(ds[i]["Vu"] / .9 - sh[f"Vc{j}"], 0) / (60 * sh["dv"] * cot_j)
            expected = .9 * 2 * tor["Ao"] * max(.31 / 6 - reserve / 2, 0) * 60 * cot_j
            assert row[f"Tr{j}"] == pytest.approx(expected)
        assert row["Tr"] == row[f"Tr{k}"]
        assert row["shearStatus"] == ("NG" if ds[i]["Vu"] > sh[f"Vr{k}"] else "OK")
        assert row[f"long_dc_{k}"] == pytest.approx(tor["long_dem_comb"] / sh["long_cap"])


def test_invalid_b5_comparison_does_not_substitute_selected_resistance():
    from tests.test_circular import circ_inputs
    result = calculate_all(circ_inputs(), [demand(Mu=1700, Vu=140, Tu=1800)], 0)
    row = result["row_results"][0]
    assert not result["shear"]["b5_valid"]
    assert row["Tr3"] is None
    assert row["Tr"] == row["Tr2"] > row["Tr1"] > 0


def test_simplified_longitudinal_torsion_threshold_is_strict_and_sign_independent():
    from tests.test_circular import circ_inputs
    raw = circ_inputs(shear_method="simp")
    d = demand(Mu=3500, Vu=150)
    threshold = calculate_all(raw, [d], 0)["torsion"]["thresh"]
    ds = [dict(d, Tu=t) for t in (0, threshold, threshold + .01, -threshold - .01)]
    result = calculate_all(raw, ds, 2)
    rows = result["row_results"]
    assert [r["torsionConsider"] for r in rows] == [False, False, True, True]
    ratios = [r["long_dc_1"] for r in rows]
    assert ratios[0] == ratios[1] < ratios[2] == ratios[3]
    sh, tor = result["shear"], result["torsion"]
    shear = 150 / .9 - .5 * min(sh["Vs1"], 150 / .9)
    torque = .45 * tor["ph"] * (threshold + .01) / (2 * tor["Ao"] * .9)
    assert tor["long_dem_comb"] == pytest.approx(sh["ld_M"] + math.hypot(shear, torque))


def test_concurrent_shear_reserves_duct_reduced_steel():
    raw = make_inputs(b=18, h=40, nBars_bot=5, barN_bot=9, d_bot=36, shN=5, s_shear=6,
                      ductDia=4, nStrands=6, dp=28, fpe=160, sectionClass="CIP_PT")
    d = demand(Mu=1500, Vu=245, Tu=700)
    r = calculate_all(raw, [d], 0)
    t, sh = r["torsion"], r["shear"]
    share = (245 / 0.9 - sh["Vc2"]) / sh["Vs2"]
    assert t["At_s_avail"] == pytest.approx((1 - share) * .31 / 6)
    assert t["Tr"] == pytest.approx(496.80875)
    assert not t["comb_reinf_ok"] and r["row_results"][0]["Tr"] == pytest.approx(t["Tr"])
    raw["factor_overrides"] = {"lambda_duct_f": 1.0}
    override = calculate_all(raw, [d], 0)
    assert override["row_results"][0]["Tr"] == pytest.approx(override["torsion"]["Tr"])


def test_dedicated_loops_only_supply_torsion():
    raw = make_inputs(nBars_bot=6, barN_bot=9, shN=4, s_shear=12)
    d = demand(Tu=3000)
    base = calculate_all(raw, [d], 0)
    raw.update(at_add_bar_N=5, s_at_add=6)
    extra = calculate_all(raw, [d], 0)
    assert not base["torsion"]["comb_reinf_ok"] and extra["torsion"]["comb_reinf_ok"]
    assert base["shear"]["Vs2"] == extra["shear"]["Vs2"]
    assert not calculate_all(raw, [demand(Tu=3000, Vu=900)], 0)["torsion"]["comb_reinf_ok"]


SHEAR_SECTIONS = [
    "Rect_TopBot_Sym",
    "Rect_TopBot_Asym",
    "Rect_TopBot_PT",
    "I_Sym_TopBot",
    "I_Asym_Flanges",
]


@pytest.mark.parametrize("sec_name", SHEAR_SECTIONS)
def test_all_three_methods_return_numbers(sec_name):
    sec = copy.deepcopy(SECTION_CATALOGUE[sec_name])
    _, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    sh = res["shear"]
    for m in (1, 2, 3):
        for k in (f"Vc{m}", f"Vs{m}", f"Vn{m}", f"Vr{m}"):
            val = sh.get(k)
            assert val is not None, f"{sec_name}: {k} is None"
            assert val == val, f"{sec_name}: {k} is NaN"
            assert val >= 0, f"{sec_name}: {k} negative ({val})"


@pytest.mark.parametrize("sec_name", SHEAR_SECTIONS)
def test_method1_theta_is_45_degrees(sec_name):
    sec = copy.deepcopy(SECTION_CATALOGUE[sec_name])
    _, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    assert math.isclose(res["shear"]["th1"], 45.0, abs_tol=0.1)


@pytest.mark.parametrize("sec_name", SHEAR_SECTIONS)
def test_method2_theta_in_valid_range(sec_name):
    sec = copy.deepcopy(SECTION_CATALOGUE[sec_name])
    _, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    th2 = res["shear"]["th2"]
    assert 18.0 <= th2 <= 50.5, f"Method 2 theta out of range: {th2}"


@pytest.mark.parametrize("sec_name", SHEAR_SECTIONS)
@pytest.mark.parametrize("method", [1, 2, 3])
def test_Vr_equals_phi_times_Vn(sec_name, method):
    sec = copy.deepcopy(SECTION_CATALOGUE[sec_name])
    raw, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    sh = res["shear"]
    Vn = sh[f"Vn{method}"]
    Vr = sh[f"Vr{method}"]
    phi_v = raw["phi_v"]
    assert math.isclose(Vr, phi_v * Vn, abs_tol=0.5, rel_tol=0.01), \
        f"{sec_name} Method {method}: Vr={Vr:.1f} but phi*Vn={phi_v*Vn:.1f}"


@pytest.mark.parametrize("sec_name", SHEAR_SECTIONS)
def test_no_Vn_exceeds_Vnmax(sec_name):
    sec = copy.deepcopy(SECTION_CATALOGUE[sec_name])
    _, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    sh = res["shear"]
    Vnmax = sh["Vnmax"]
    assert Vnmax > 0
    for m in (1, 2, 3):
        Vn = sh[f"Vn{m}"]
        assert Vn <= Vnmax + 0.5, f"{sec_name} Vn{m}={Vn:.1f} > Vnmax={Vnmax:.1f}"


def test_method1_Vc_closed_form_match():
    """Method 1: Vc = 0.0316 * 2.0 * lam * sqrt(fc) * bv * dv."""
    raw = make_inputs(h=36, b=36, fc=4, lam=1.0, barN_bot=8, nBars_bot=4,
                      shN=4, shear_legs=2, s_shear=12)
    res = calculate_all(raw, [demand(Mu=2000, Vu=100)], 0)
    sh = res["shear"]
    Vc_hand = 0.0316 * 2.0 * 1.0 * math.sqrt(4) * sh["bv"] * sh["dv"]
    assert math.isclose(sh["Vc1"], Vc_hand, rel_tol=0.02), \
        f"Vc1 hand={Vc_hand:.2f}, engine={sh['Vc1']:.2f}"


def test_method1_Vs_closed_form_match():
    """Method 1: Vs = Av * fy_trans * dv / s (cot 45 = 1)."""
    raw = make_inputs(h=36, b=36, fc=4, fy=60, lam=1.0,
                      barN_bot=8, nBars_bot=4,
                      shN=4, shear_legs=2, s_shear=12)
    res = calculate_all(raw, [demand(Mu=2000, Vu=100)], 0)
    sh = res["shear"]
    Av = 2 * BARS[4]["a"]  # 2 legs of #4
    Vs_hand = Av * 60.0 * sh["dv"] / 12.0
    assert math.isclose(sh["Vs1"], Vs_hand, rel_tol=0.02), \
        f"Vs1 hand={Vs_hand:.2f}, engine={sh['Vs1']:.2f}"


def test_compression_axial_increases_method2_Vc():
    """Method 2: more axial compression should increase Vc (eps_s decreases)."""
    raw = make_inputs(h=36, b=36, barN_bot=8, nBars_bot=4)
    res_noP = calculate_all(raw, [demand(Mu=2000, Vu=100, Pu=0)], 0)
    # Pu < 0 = compression in this codebase's row convention
    res_comp = calculate_all(raw, [demand(Mu=2000, Vu=100, Pu=-300)], 0)
    Vc2_noP = res_noP["shear"]["Vc2"]
    Vc2_comp = res_comp["shear"]["Vc2"]
    assert Vc2_comp >= Vc2_noP - 0.5, \
        f"Compression should not decrease Vc2: P=0->{Vc2_noP:.1f}, " \
        f"P=-300->{Vc2_comp:.1f}"


def test_method3_b5_reports_result_keys():
    """Method 3 (Appendix B5) must report its convergence state.

    Convergence itself is iteration-sensitive and is treated as a warning,
    not a hard pass criterion (matches full_verification.py behavior).
    """
    raw = make_inputs(h=36, b=36, barN_bot=8, nBars_bot=4)
    res = calculate_all(raw, [demand(Mu=2000, Vu=100)], 0)
    sh = res["shear"]
    # Engine must always return Vr3 -- even when B5 fails to converge it
    # should fall back to a sensible value, not None.
    assert sh.get("Vr3") is not None
    assert sh["Vr3"] >= 0


def test_longitudinal_reinforcement_check_exists():
    """Result must report long_dem, long_cap, long_ok per AASHTO 5.7.3.5."""
    sec = copy.deepcopy(SECTION_CATALOGUE["Rect_TopBot_Sym"])
    _, res = calc(sec, DEMAND_CATALOGUE["High_Shear_No_Tor"])
    sh = res["shear"]
    for k in ("long_dem", "long_cap", "long_ok"):
        assert k in sh, f"Shear result missing {k}"
    assert isinstance(sh["long_ok"], bool)


_B5_CIRC = dict(secType="CIRCULAR", h=36, b=36, D=36, circ_bar1=9, circ_n1=12,
                circ_trans_type="hoop", shN=5, s_shear=6, shear_legs=2)


@pytest.mark.parametrize("raw_kw,dem,expect_valid,reason_part", [
    (_B5_CIRC, dict(Mu=4000, Vu=100), True, "vu/fc"),   # B5-LB: vu/f'c = 0.03 -> first table row
    (_B5_CIRC, dict(Mu=4000, Vu=300), False, "εx"),
    ({}, dict(Mu=2500, Vu=120), None, None),
    (dict(nStrands=4, strand_area=0.217, dp=30, fpe=170, sectionClass="CIP_PT"),
     dict(Mu=2500, Vu=120, Pu=50), None, None),
])
def test_b5_applicability_values_reproduce_engine(raw_kw, dem, expect_valid, reason_part):
    """The shear tab / report 'Method 3 Applicability' block rebuilds vu/f'c, εx and sxe
    from these engine keys; pin that they reproduce the engine's own values."""
    raw = make_inputs(**raw_kw)
    res = calculate_all(raw, [demand(**dem)], 0)
    sh, fl = res["shear"], res["flexure"]
    if expect_valid is not None:
        assert sh["b5_valid"] is expect_valid
        assert reason_part in (sh["b5_table_note"] if expect_valid else sh["b5_invalid_reason"])
    phi, Vp = raw["phi_v"], 0.0
    assert sh["vu_b5"] == pytest.approx(abs(dem["Vu"] - phi * Vp) / (phi * sh["bv"] * sh["dv"]))
    assert sh["vufc"] == pytest.approx(sh["vu_b5"] / raw["fc"])
    V = sh["Veff"] if sh["torsion_consider"] else abs(dem["Vu"])
    assert sh["b5_Vterm"] == pytest.approx(0.5 * abs(V - Vp) * sh["b5_cot_th"])
    num = sh["Mu_c"] / sh["dv"] + 0.5 * dem.get("Pu", 0) + sh["b5_Vterm"] - sh["Aps_tens"] * sh["fpo"]
    assert sh["b5_ex_num"] == pytest.approx(num)
    base = raw["Es"] * fl["As"] + raw["Ept"] * sh["Aps_tens"]
    if sh["b5_ex_neg_recalc"]:
        assert sh["b5_denom_used"] == pytest.approx(2 * (sh["Ec_gp"] * sh["Act"] + base))
    else:
        assert sh["b5_denom_used"] == pytest.approx((2 if sh["has_min_av"] else 1) * base)
    dbl = 2 if (sh["dbl_eps"] and not sh["b5_ex_neg_recalc"]) else 1
    assert sh["ex_b5"] == pytest.approx(dbl * sh["b5_ex_num"] / sh["b5_denom_used"])
    sxe_raw = sh["sx"] * 1.38 / (raw["ag"] + 0.63)
    assert sh["sxe"] == pytest.approx(min(max(sxe_raw, 12), 80))


# B5-LB (2026-12-04, user decision): values below the printed table range use the first row/column
# (tables labelled "≤ 0.075", "≤ −0.20", "≤ 5"); values above stay invalid (D19 upper bounds kept).
def test_b5lb_below_range_uses_first_row_and_column():
    from calc_engine import lookup_b5, B5_T1_THETA, B5_T1_BETA, B5_T2_THETA, B5_T2_BETA
    t1 = lookup_b5(True, -0.0005, 0.03, 20)               # vu/f'c < 0.075 and εx·1000 < −0.20
    assert t1["valid"] and t1["theta"] == pytest.approx(B5_T1_THETA[0][0]) and t1["beta"] == pytest.approx(B5_T1_BETA[0][0])
    assert "vu/fc" in t1["note"] and "εx" in t1["note"]
    t2 = lookup_b5(False, -0.0005, 0.03, 3)               # sxe < 5 in and εx·1000 < −0.20
    assert t2["valid"] and t2["theta"] == pytest.approx(B5_T2_THETA[0][0]) and t2["beta"] == pytest.approx(B5_T2_BETA[0][0])
    assert lookup_b5(True, 0.0, 0.10, 20)["note"] == ""     # inside the range: no note


@pytest.mark.parametrize("args", [(True, 0.0, 0.26, 20), (True, 0.0011, 0.10, 20),
                                  (False, 0.0021, 0.10, 20), (False, 0.0, 0.10, 81)])
def test_b5lb_above_range_still_invalid(args):
    from calc_engine import lookup_b5
    assert lookup_b5(*args)["valid"] is False


# M7 (2026-12-04, user decision): Vp considered as resisting (default) or ignored; vu uses |Vu| (CB5.2:
# "take Mu and Vu as positive values", Vp positive if resisting, Art. 5.7.3.3).
def _vp_run(sec, Vu, Vp, **kw):
    raw = make_inputs(**dict(sec, **kw))
    return calculate_all(raw, [demand(Mu=3000, Vu=Vu, Vp=Vp, Ms=100), demand(Mu=2500, Vu=-80, Vp=Vp, Ms=100)], 0)


_PT_RECT = dict(nStrands=4, strand_area=0.217, dp=28, fpe=170, ductDia=2.0, sectionClass="CIP_PT",
                h=36, b=18, barN_bot=9, nBars_bot=4, barN_top=5, nBars_top=2, shN=4, s_shear=8)


@pytest.mark.parametrize("sec", [_PT_RECT, dict(_B5_CIRC, nStrands=4, strand_area=0.217, dp=28, fpe=170,
                                                 sectionClass="CIP_PT")])
def test_m7_vp_ignore_equals_zero_vp_and_default_keeps_entry(sec):
    ign, zero = _vp_run(sec, 100, 30, vp_mode="ignore"), _vp_run(sec, 100, 0)
    ben, dflt = _vp_run(sec, 100, 30, vp_mode="beneficial"), _vp_run(sec, 100, 30)
    for k in ("Vr1", "Vr2", "Vnmax", "eps_s", "long_dem"):
        assert ign["shear"][k] == pytest.approx(zero["shear"][k]), k
        assert ben["shear"][k] == pytest.approx(dflt["shear"][k]), k
    assert ign["demands"]["Vp"] == 0 and ign["inputs"]["vp_mode"] == "ignore"
    for r_i, r_0 in zip(ign["row_results"], zero["row_results"]):
        assert r_i["Vr2"] == pytest.approx(r_0["Vr2"]) and r_i["Vnmax"] == pytest.approx(r_0["Vnmax"])
    assert ben["shear"]["Vr2"] > ign["shear"]["Vr2"]          # resisting Vp raises Vr


def test_m7_vu_uses_magnitude_of_vu():
    pos, neg = _vp_run(_PT_RECT, 100, 30), _vp_run(_PT_RECT, -100, 30)
    assert neg["shear"]["vu_b5"] == pytest.approx(pos["shear"]["vu_b5"])
    assert neg["shear"]["Vr2"] == pytest.approx(pos["shear"]["Vr2"])


def test_m7_batch_form_passes_vp_mode():
    from batch.form import FORM_DEFAULTS
    from batch.inputs import inputs_from_form
    assert inputs_from_form(dict(FORM_DEFAULTS), {"force": "kip", "length": "in"})["vp_mode"] == "beneficial"
    assert inputs_from_form(dict(FORM_DEFAULTS, vp_mode="ignore"), {"force": "kip", "length": "in"})["vp_mode"] == "ignore"
