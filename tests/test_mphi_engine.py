"""Moment-curvature secant stiffness (mphi_engine) — pinned against closed-form / existing engines."""
import math
import sys
import types

import pytest

try:  # pywebview is a GUI dependency; the Api class itself does not need it here
    import webview  # noqa: F401
except ImportError:
    sys.modules["webview"] = types.ModuleType("webview")

import mphi_engine as me
from calc_engine import BARS, calculate_all
from tests.fixtures import demand, make_inputs
from tests.test_circular import circ_inputs


def test_first_crossing_near_circular_cracking_is_grid_independent():
    inp = circ_inputs(Ec=3986.5484596626015)
    for n in (140, 160, 320, 640):
        r = me.moment_curvature_section(inp, Ms=2460, n_kappa=n)
        assert r["service"]["phi"] == pytest.approx(6.973998e-6, rel=1e-5)
        assert r["service"]["Ieff"] == pytest.approx(88482.27, rel=1e-5)


@pytest.mark.parametrize("ps", [50, -3000])
def test_circular_service_axial_branch(ps):
    r = me.moment_curvature_section(circ_inputs(), Ms=2000, Ps=ps)
    assert r["available"] and r["service"]["Ieff"] > 0


def test_unattainable_service_moment_not_reported_as_equilibrium():
    r = calculate_all(circ_inputs(), [demand(Ms=13000)], 0)
    assert "No circular service equilibrium" in r["row_results"][0]["serviceError"]
    assert r["row_results"][0]["crackStatus"] == "NG"
    assert r["flexure"]["curv"] is None


def _engine_icr(inp, Ms):
    return calculate_all(inp, [demand(Mu=abs(Ms) * 1.5, Ms=Ms)], 0)["flexure"]["Icr"]


@pytest.mark.parametrize("name,inp", [
    ("rect", make_inputs(nBars_bot=6, barN_bot=9)),
    ("I_na_in_web", make_inputs(secType="T-SECTION", b=30, bw_input=10, hf_top=4, hf_bot=6, h=48,
                                nBars_bot=6, barN_bot=10)),
    ("circ", circ_inputs()),
])
def test_linear_no_tension_secant_equals_engine_icr(name, inp):
    Ms = 3000.0
    r = me.moment_curvature_section(inp, Ms=Ms, linear=True, tension=False, n_strips=600)
    Icr = _engine_icr(inp, Ms)
    assert r["service"]["Ieff"] == pytest.approx(Icr, rel=0.005), name


def test_uncracked_secant_equals_transformed_section():
    inp = make_inputs(nBars_bot=4, barN_bot=8)
    r = me.moment_curvature_section(inp, Ms=500.0, linear=True, tension=True, n_strips=600)
    b, h, Ec, Es = inp["b"], inp["h"], inp["Ec"], inp["Es"]
    n = Es / Ec
    As, d = 4 * BARS[8]["a"], inp["d_bot"]
    A = b * h + (n - 1) * As
    yc = (b * h * h / 2 + (n - 1) * As * d) / A
    It = b * h ** 3 / 12 + b * h * (yc - h / 2) ** 2 + (n - 1) * As * (d - yc) ** 2
    assert r["service"]["Ieff"] == pytest.approx(It, rel=0.005)
    fr = 0.24 * math.sqrt(inp["fc"])
    assert r["cracking"]["M"] == pytest.approx(fr * It / (h - yc), rel=0.02)


def test_service_between_icr_and_ig_after_cracking():
    inp = make_inputs(nBars_bot=6, barN_bot=9)
    Icr = _engine_icr(inp, 6000.0)
    r = me.moment_curvature_section(inp, Ms=6000.0)
    assert r["cracking"]["M"] < 6000.0
    assert 0.9 * Icr < r["service"]["Ieff"] < r["Ig"]


def test_hogging_mirrors_sagging():
    sag = make_inputs(nBars_bot=6, barN_bot=9, nBars_top=3, barN_top=6)
    h, cover, ds = sag["h"], sag["cover"], BARS[4]["d"]
    hog = make_inputs(nBars_bot=3, barN_bot=6, nBars_top=6, barN_top=9,
                      d_bot=h - sag["d_top"], d_top=h - sag["d_bot"])
    assert hog["d_bot"] == pytest.approx(h - cover - ds - BARS[6]["d"] / 2)
    a = me.moment_curvature_section(sag, Ms=4000.0)
    b = me.moment_curvature_section(hog, Ms=-4000.0)
    assert b["direction"] == "hogging"
    for key in ("service", "first_yield"):
        assert b[key]["EI"] == pytest.approx(a[key]["EI"], rel=1e-6)
    assert b["ultimate"]["M"] == pytest.approx(a["ultimate"]["M"], rel=1e-6)


@pytest.mark.parametrize("axial", [0.0, 500.0])
def test_circular_expected_matches_seismic_port(axial):
    from seismic_port.moment_curvature import moment_curvature
    from seismic_port.section import CircularSection
    inp = circ_inputs(D=36, cover=2.0, bar1=9, n1=12, trans="hoop", shN=5, s=6)
    sec = CircularSection(D=36, fc=4, cover=2.0, n_bars=12, long_bar_no=9, spiral_bar_no=5,
                          spiral_spacing=6, hoops=True)
    ref = moment_curvature(sec, axial)
    r = me.moment_curvature_section(inp, Ms=1000.0, Ps=-axial, materials="expected")
    assert r["first_yield"]["M"] == pytest.approx(ref.M_yield_first, rel=0.02)
    assert r["first_yield"]["phi"] == pytest.approx(ref.phi_yield_first, rel=0.03)
    assert r["idealised"]["Mp"] == pytest.approx(ref.Mp, rel=0.03)
    assert r["idealised"]["EI"] == pytest.approx(ref.EI_eff, rel=0.04)


def test_compression_raises_cracking_moment():
    inp = make_inputs(nBars_bot=6, barN_bot=9)
    r0 = me.moment_curvature_section(inp, Ms=1000.0)
    r1 = me.moment_curvature_section(inp, Ms=1000.0, Ps=-300.0)
    # compression adds P*(Ig/Ag)/yt = P*h/6 for a rectangle
    assert r1["cracking"]["M"] == pytest.approx(r0["cracking"]["M"] + 300.0 * inp["h"] / 6, rel=0.05)


def test_prestressed_not_available():
    inp = make_inputs(nStrands=10, strand_area=0.153, dp=30, fpe=160)
    r = me.moment_curvature_section(inp, Ms=1000.0)
    assert r["available"] is False and "prestressed" in r["reason"]


def test_ms_beyond_capacity_reported():
    r = me.moment_curvature_section(make_inputs(), Ms=1e6)
    assert "service" not in r and "capacity" in r["service_error"]
    assert r["first_yield"]["EI"] > 0


def test_curve_json_ready_and_bounded():
    import json
    r = me.moment_curvature_section(circ_inputs(), Ms=2000.0, materials="expected")
    assert len(r["curve"]["phi"]) <= me.CURVE_POINTS
    assert r["curve"]["phi"][0] == 0.0 and r["curve"]["phi"] == sorted(r["curve"]["phi"])
    json.dumps(r)


def test_api_moment_curvature_uses_active_row():
    import json
    import api
    inp = make_inputs(nBars_bot=6, barN_bot=9)
    rows = [demand(Ms=500.0), demand(Ms=-3000.0, Ps=-100.0)]
    raw = api.Api().moment_curvature(json.dumps({"inputs": inp, "demandRows": rows, "activeRow": 1,
                                                 "options": {"materials": "nominal"}}))
    r = json.loads(raw)
    assert r["available"] and r["direction"] == "hogging" and r["Ms"] == -3000.0 and r["Ps"] == -100.0
    bad = json.loads(api.Api().moment_curvature(json.dumps({"inputs": inp, "demandRows": rows,
                                                            "options": {"materials": "x"}})))
    assert "error" in bad


# CSiBridge v27.1 Section Designer, Caltrans round section (user benchmark 2026-10-25): D = 8 ft, 2 in clear
# cover, 40 bundles of 2 #14, #8 hoops at 5 ft (as entered), f'ce = 1.3 x 4 = 5.2 ksi, A615 Gr60 at fy = 60 ksi.
# Values in kip-ft and 1/ft: (P tension +, phi_yield_first, M_yield_first, phi_y_idealised, Mp, Mmax).
CSI_ROUND_8FT = [
    (0.0, 3.9759e-4, 22590.322, 5.7920e-4, 32909.0, 34589.16),
    (-1000.0, 4.1423e-4, 25424.533, 5.7051e-4, 35016.0, 36324.481),
    (-4000.0, 4.5689e-4, 31415.852, 5.8841e-4, 40459.0, 41023.192),
]


@pytest.mark.parametrize("P,phi_fy,M_fy,phi_yi,Mp,Mmax", CSI_ROUND_8FT)
def test_circular_expected_matches_csibridge_section_designer(P, phi_fy, M_fy, phi_yi, Mp, Mmax):
    inp = circ_inputs(D=96, cover=2.0, bar1=14, n1=40, bundle1=2, trans="hoop", shN=8, s=60, fc=4.0, fy=60)
    r = me.moment_curvature_section(inp, Ms=1000.0, Ps=P, model="confined",
                                    expected_concrete=True, expected_steel=False)
    assert r["first_yield"]["phi"] * 12 == pytest.approx(phi_fy, rel=0.02)
    assert r["first_yield"]["M"] / 12 == pytest.approx(M_fy, rel=0.03)
    assert r["idealised"]["phi_y"] * 12 == pytest.approx(phi_yi, rel=0.02)
    assert r["idealised"]["Mp"] / 12 == pytest.approx(Mp, rel=0.02)
    assert max(r["curve"]["M"]) / 12 == pytest.approx(Mmax, rel=0.02)


# CSiBridge v27.1 Caltrans round section, user benchmark 2 (2026-11-25): D = 78 in, 2 in cover, 28 #14,
# #8 hoops @ 6 in, f'co = 4 ksi, GR60 EXP (fye 68, fue 95), P = -500 kip, kip-in. CSiBridge prints
# eps_cu = 0.0144 (its rule unknown); the app uses the Mander (1988a) energy balance with the hoop steel
# curve. Remaining differences are code-backed: cover kept (SGS Fig. 8.4.4-1), SDC steel curve to 0.09.
def test_csibridge_benchmark2_mander_energy_balance():
    inp = circ_inputs(D=78, cover=2.0, bar1=14, n1=28, trans="hoop", shN=8, s=6, fc=4.0, fy=60)
    r = me.moment_curvature_section(inp, Ms=1000.0, Ps=-500.0, model="confined", expected_steel=True)
    assert r["info"]["fcc"] == pytest.approx(5.4175, rel=1e-3)
    assert r["info"]["eps_cu"] == pytest.approx(0.0144, rel=0.05)
    assert r["idealised"]["Mp"] == pytest.approx(161531, rel=0.04)
    assert max(r["curve"]["M"]) == pytest.approx(177290.6, rel=0.04)


def test_paired_hoops_increase_confined_strength_and_energy_at_fixed_pitch():
    raw = circ_inputs(shN=5, s=6, circ_hoop_closure="hooked")
    def info(n):
        return me.moment_curvature_section(dict(raw, trans_bundle=n), Ms=1000, Ps=-500, model="confined")["info"]
    single, pair = info(1), info(2)
    assert pair["fcc"] > single["fcc"]
    assert pair["eps_cu"] > single["eps_cu"]


def test_eps_cu_grows_with_hoops_and_floors_at_spalling_strain():
    def eps_cu(s, D=78):
        inp = circ_inputs(D=D, cover=2.0, bar1=14, n1=28, trans="hoop", shN=8, s=s, fc=4.0, fy=60)
        return me.moment_curvature_section(inp, Ms=1000.0, model="confined")["info"]["eps_cu"]
    assert eps_cu(3) > eps_cu(6) > eps_cu(12)
    b1 = circ_inputs(D=96, cover=2.0, bar1=14, n1=40, bundle1=2, trans="hoop", shN=8, s=60, fc=4.0, fy=60)
    r1 = me.moment_curvature_section(b1, Ms=1000.0, model="confined", expected_concrete=True)
    assert r1["info"]["eps_cu"] == me.EPS_SPALL  # benchmark 1 (hoops at 5 ft): energy balance gives ~0.0038


def test_defaults_nominal_and_independent_expected_switches():
    inp = circ_inputs()
    d = me.moment_curvature_section(inp, Ms=2000.0)
    assert d["model"] == "service" and not d["expected_concrete"] and not d["expected_steel"]
    assert d["info"]["fc_used"] == inp["fc"] and d["info"]["fy_used"] == inp["fy"]
    c = me.moment_curvature_section(inp, Ms=2000.0, model="confined")
    assert c["info"]["fc_used"] == inp["fc"] and c["info"]["fy_used"] == inp["fy"]
    ec = me.moment_curvature_section(inp, Ms=2000.0, model="confined", expected_concrete=True)
    assert ec["info"]["fc_used"] == pytest.approx(1.3 * inp["fc"]) and ec["info"]["fy_used"] == inp["fy"]
    es = me.moment_curvature_section(inp, Ms=2000.0, model="confined", expected_steel=True)
    assert es["info"]["fc_used"] == inp["fc"] and es["info"]["fy_used"] == pytest.approx(68.0)
    assert es["first_yield"]["M"] > c["first_yield"]["M"]
    sv = me.moment_curvature_section(inp, Ms=2000.0, expected_concrete=True)
    assert sv["Ec_used"] == pytest.approx(inp["Ec"] * 1.3 ** 0.5)
    with pytest.raises(ValueError):
        me.moment_curvature_section(inp, Ms=2000.0, model="x")


def test_api_options_default_nominal():
    import json
    import api
    rows = [demand(Ms=2000.0)]
    r = json.loads(api.Api().moment_curvature(json.dumps({"inputs": circ_inputs(), "demandRows": rows,
                                                          "options": {"model": "confined"}})))
    assert r["model"] == "confined" and r["expected_concrete"] is False and r["expected_steel"] is False
    r = json.loads(api.Api().moment_curvature(json.dumps({"inputs": circ_inputs(), "demandRows": rows,
                                                          "options": {"model": "confined", "expected_steel": True}})))
    assert r["expected_steel"] is True and r["info"]["fy_used"] == pytest.approx(68.0)


# ── AASHTO Seismic (SGS) preset, ductility, moment-stiffness curve, axial override (2026-11-21) ──

def test_seismic_presets_use_code_materials():
    """MP2 (2026-12-04): SGS 3rd Ed. Table 8.4.2-1 / Eq. 8.4.4-1 and Caltrans SDC 2.1 Table 3.3.3-1 /
    Table 3.3.6-1, read from the documents."""
    p = me.seismic_steel_props
    assert p("sgs", "A706_60", 9, 60)[0] == dict(fye=68.0, fue=95.0, eps_sh=0.0125, eps_su=0.120, eps_su_r=0.090)
    assert p("sgs", "A706_60", 11, 60)[0]["eps_su_r"] == 0.060
    assert p("sgs", "A615_60", 9, 60)[0]["eps_su_r"] == 0.060 and p("sgs", "A615_60", 14, 60)[0]["eps_su_r"] == 0.040
    assert p("sgs", "A615_60", 14, 60)[0]["eps_sh"] == 0.0075
    assert p("sdc", "A706_80", 9, 80)[0] == dict(fye=85.0, fue=112.0, eps_sh=0.0074, eps_su=0.095, eps_su_r=0.07)
    assert p("sdc", "A706_80", 11, 80)[0]["eps_su_r"] == 0.060
    assert "requires ASTM A706" in p("sdc", "A615_60", 9, 60)[1] and p("sdc", "A615_60", 9, 60)[0]["eps_su_r"] == 0.090
    assert "Grade 60 only" in p("sgs", "A706_80", 9, 80)[1]
    low = circ_inputs(fc=3.0, astm_spec="A706_60")
    s = me.moment_curvature_section(low, Ms=2000.0, Ps=-500.0, model="sgs")
    d = me.moment_curvature_section(low, Ms=2000.0, Ps=-500.0, model="sdc")
    assert s["info"]["fc_used"] == pytest.approx(3.9) and d["info"]["fc_used"] == pytest.approx(5.0)  # 5 ksi floor
    assert d["Ec_used"] == pytest.approx(33 * 145 ** 1.5 * (5000 ** 0.5) / 1000)                      # Eq. 3.3.6-1
    assert s["model"] == "sgs" and d["model"] == "sdc" and s["preset"] == "sgs"
    assert s["expected_concrete"] and s["expected_steel"]
    # A615 under SGS: lower reduced ultimate strains -> smaller ultimate curvature than A706
    a615 = me.moment_curvature_section(circ_inputs(), Ms=2000.0, Ps=-500.0, model="sgs")
    a706 = me.moment_curvature_section(circ_inputs(astm_spec="A706_60"), Ms=2000.0, Ps=-500.0, model="sgs")
    assert a615["ultimate"]["phi"] < a706["ultimate"]["phi"]


@pytest.mark.parametrize("model,reference", [("service", .0001278027207), ("sgs", .0004848394518)])
def test_circular_crushing_at_physical_boundary(model, reference):
    # Independent AdSec concrete integration and external steel, 84 in circular benchmark.
    raw = circ_inputs(D=84, n1=45, bar1=11, shN=7, s=6, fc=4, Es=29000,
                      circ_hoop_closure="hooked", astm_spec="A615_60")
    r = me.moment_curvature_section(raw, model=model, Ms=13035.44577, Ps=-2001.631)
    assert r["ultimate"]["failure"] == "concrete crushing"
    assert r["ultimate"]["phi"] == pytest.approx(reference, rel=.002)


def test_seismic_preset_first_yield_is_first_bar_yield():
    """SGS 8.5 / SDC 5.3.6.3: elastic line through 'the first reinforcing bar yield' (the generic confined
    model also stops at concrete 0.002, which governs under high axial load)."""
    inp = circ_inputs(astm_spec="A706_60")
    c = me.moment_curvature_section(inp, Ms=2000.0, Ps=-2000.0, model="confined",
                                    expected_concrete=True, expected_steel=True)
    s = me.moment_curvature_section(inp, Ms=2000.0, Ps=-2000.0, model="sgs")
    assert s["first_yield"]["phi"] > 1.3 * c["first_yield"]["phi"]


@pytest.mark.parametrize("model", ["sgs", "sdc"])
@pytest.mark.parametrize("inp", [circ_inputs(), make_inputs(nBars_bot=6, barN_bot=9, nBars_top=4, barN_top=6)])
def test_ultimate_ductility_and_equal_area(inp, model):
    r = me.moment_curvature_section(inp, Ms=1000.0, Ps=-200.0, model=model)
    iy, u, fy = r["idealised"], r["ultimate"], r["first_yield"]
    assert u["failure"] in ("concrete crushing", "steel strain limit")
    assert r["curve"]["phi"][-1] == pytest.approx(u["phi"])  # curve ends at ultimate curvature
    assert iy["phi_u"] == pytest.approx(u["phi"])
    assert iy["mu_phi"] == pytest.approx(u["phi"] / iy["phi_y"]) and iy["mu_phi"] > 1.0
    assert iy["Mp"] / iy["phi_y"] == pytest.approx(fy["M"] / fy["phi"])  # elastic line through first bar yield
    # equal areas BEYOND first yield (SGS 8.5 / SDC 5.3.6.3)
    pts = [(fy["phi"], fy["M"])] + [(p, m) for p, m in zip(r["curve"]["phi"], r["curve"]["M"]) if p > fy["phi"]]
    area = sum(0.5 * (pts[i][1] + pts[i + 1][1]) * (pts[i + 1][0] - pts[i][0]) for i in range(len(pts) - 1))
    k = fy["M"] / fy["phi"]
    bil = 0.5 * k * (iy["phi_y"] ** 2 - fy["phi"] ** 2) + iy["Mp"] * (u["phi"] - iy["phi_y"])
    assert bil == pytest.approx(area, rel=0.02)


def test_stiffness_curve_is_secant_of_mphi_curve():
    inp = make_inputs(nBars_bot=6, barN_bot=9)
    r = me.moment_curvature_section(inp, Ms=3000.0)
    sc, cv = r["stiffness_curve"], r["curve"]
    pts = [(k, m) for k, m in zip(cv["phi"], cv["M"]) if k > 0 and m > 0]
    assert len(sc["M"]) == len(pts) and len(sc["EI"]) == len(pts)
    for (k, m), Mi, EI, Ie in zip(pts, sc["M"], sc["EI"], sc["Ieff"]):
        assert Mi == m and EI == pytest.approx(m / k) and Ie == pytest.approx(EI / r["Ec_used"])
    # uncracked start near the gross stiffness, ends well below it (cracked / yielded)
    assert sc["Ieff"][0] > 0.9 * r["Ig"] and sc["Ieff"][-1] < 0.5 * r["Ig"]
    # the reported service secant lies on the same moment-stiffness relation
    import bisect
    j = bisect.bisect_left(sc["M"][:sc["M"].index(max(sc["M"]))], r["service"]["M"])
    assert min(sc["EI"][j - 1], sc["EI"][j]) * 0.97 <= r["service"]["EI"] <= max(sc["EI"][j - 1], sc["EI"][j]) * 1.03
    import json
    json.dumps(r)


def test_api_axial_override():
    import json
    import api
    rows = [demand(Ms=2000.0, Ps=-100.0)]
    base = {"inputs": circ_inputs(), "demandRows": rows}
    r = json.loads(api.Api().moment_curvature(json.dumps(dict(base, options={"model": "sgs", "P_override": -800.0}))))
    assert r["Ps"] == -800.0 and r["Ps_source"] == "override" and r["model"] == "sgs"
    r = json.loads(api.Api().moment_curvature(json.dumps(dict(base, options={"model": "sgs", "P_override": ""}))))
    assert r["Ps"] == -100.0 and r["Ps_source"] == "active row"


def test_mphi_card_lives_in_its_own_tab():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert '<button class="tab-btn" data-tab="mphi">' in html
    assert '<div class="tab-panel" id="tab-mphi"' in html
    move = "document.getElementById('tab-mphi').appendChild(document.getElementById('mphiCard'))"
    # the relocation script must run after both the card and the tab panel exist
    assert html.index('id="mphiCard"') < html.index('id="tab-mphi"') < html.index(move)
