"""Optional expected yield for flexure only (input 'fy_flex', batch Settings "Flexure: expected steel
yield", user decision 2026-12-09: fye = 68/60*fy). Mn, the P-M curve and Pn_max use fy_flex; the phi
strain limits, crack control and the Eq. 5.7.3.6.3-1 longitudinal check keep the specified fy.
Without fy_flex nothing changes (pinned by test_rect_i_unchanged)."""
import pytest

from batch.form import FORM_DEFAULTS
from batch.inputs import inputs_from_form
from calc_engine import calculate_all
from tests.fixtures import demand, make_inputs
from tests.test_circular import circ_inputs

DEM = [demand(Pu=-150, Mu=2500, Vu=80, Tu=40, Ms=1200)]


def _pm(fl):
    return [(round(p["Pn"], 6), round(p["Mn"], 6)) for p in fl["pm_curve"]]


@pytest.mark.parametrize("build", [make_inputs, circ_inputs], ids=["rect", "circular"])
def test_fy_flex_only_changes_flexural_strength(build):
    nom = calculate_all(build(fy=60), DEM, 0)
    exp = calculate_all(build(fy=60, fy_flex=68), DEM, 0)
    all68 = calculate_all(build(fy=68), DEM, 0)
    # flexural strength = the fy = 68 section
    assert exp["flexure"]["Mn"] == pytest.approx(all68["flexure"]["Mn"])
    assert _pm(exp["flexure"]) == _pm(all68["flexure"])
    assert exp["flexure"]["Mn"] > nom["flexure"]["Mn"]
    assert abs(exp["row_results"][0]["Mr"]) > abs(nom["row_results"][0]["Mr"])
    # everything else = the specified fy = 60
    for k in ("ecl", "etl", "fss_simp", "s_crack"):
        assert exp["flexure"][k] == pytest.approx(nom["flexure"][k]), k
    assert exp["shear"]["long_cap"] == pytest.approx(nom["shear"]["long_cap"])


def test_strength_rows_nominal_and_extreme_settings_defaults():
    """2026-12-10: expected yield moved to the Extreme Event setup. Strength inputs never carry fy_flex;
    'extreme' holds the setup (φ default 1.0; fye from fy: 60 -> 68, 80 -> 86, else 68/60·fy)."""
    from batch.inputs import extreme_inputs
    units = {"force": "kip", "length": "in"}
    inp = inputs_from_form(dict(FORM_DEFAULTS), units)
    assert inp["fy_flex"] is None
    assert inp["extreme"] == {"exp_s": True, "fye": 68.0, "phi_f": 1, "phi_c": 1, "phi_v": 1}
    for fy, fye in (("80", 86.0), ("75", 85.0)):
        assert inputs_from_form(dict(FORM_DEFAULTS, fy=fy), units)["extreme"]["fye"] == pytest.approx(fye)
    ovr = inputs_from_form(dict(FORM_DEFAULTS, ext_fye_ovr=True, ext_fye="70", ext_phi_f_ovr=True,
                                ext_phi_f="0.9", ext_exp_s=True), units)
    assert ovr["extreme"]["fye"] == 70 and ovr["extreme"]["phi_f"] == 0.9 and ovr["extreme"]["phi_v"] == 1
    x = extreme_inputs(dict(ovr, factor_overrides={"gamma3_f": 0.75}))
    assert x["fy_flex"] == 70
    assert x["factor_overrides"] == {"gamma3_f": 0.75, "phi_f_f": 0.9, "phi_c_f": 1, "phi_v_f": 1}
    off = inputs_from_form(dict(FORM_DEFAULTS, ext_exp_s=False), units)
    assert extreme_inputs(off)["fy_flex"] is None


def test_extreme_run_uses_phi_1_and_fye():
    """Extreme overlay through the unchanged engine: φv = 1.0 lifts Vr by 1/0.9 (Vn unchanged), and
    flexure uses fye = 68 with φ = 1.0."""
    from batch.inputs import extreme_inputs
    units = {"force": "kip", "length": "in"}
    inp = inputs_from_form(dict(FORM_DEFAULTS), units)
    dem = [demand(Pu=0, Mu=2500, Vu=60, Tu=0)]
    s = calculate_all(inp, dem, 0)["row_results"][0]
    x = calculate_all(extreme_inputs(inp), dem, 0)["row_results"][0]
    assert x["Vr2"] == pytest.approx(s["Vr2"] / 0.9, rel=1e-6)
    ref = calculate_all(dict(inp, fy_flex=68, factor_overrides={"phi_f_f": 1.0, "phi_c_f": 1.0}), dem, 0)
    assert abs(x["Mr"]) == pytest.approx(abs(ref["row_results"][0]["Mr"]))
    assert abs(x["Mr"]) > abs(s["Mr"])


def test_app_extreme_setup_wired_and_saved():
    """App Inputs tab, Extreme Event card: gatherInputs / buildInputsFromState emit 'extreme' (same rule as
    the batch); saved / restored with the section; the Strength 'flex_exp_s' checkbox is gone; the batch
    project file carries the setup so the app reproduces batch results."""
    from pathlib import Path
    from batch.project import state_from_form
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert 'id="flex_exp_s"' not in html
    for k in ("ext_exp_s", "ext_fye_ovr", "ext_fye", "ext_phi_f", "ext_phi_c", "ext_phi_v"):
        assert f'id="{k}"' in html, k
    assert "extreme: extremeSettings(fy, id=>document.getElementById(id), v=>toEngine(v,'stress'))" in html
    assert "ext_exp_s: document.getElementById('ext_exp_s').checked" in html
    assert "document.getElementById('ext_exp_s').checked = inp.ext_exp_s !== false" in html
    # 2026-12-10 fix: the ASTM grade sync (document-level change handler) must refresh the fye default
    # itself - a listener on the select ran before fy was updated and left fye = 68 for Grade 80.
    sync = html[html.index("function applyAstmFy(){"):html.index("function extremeFyeDefault(")]
    assert "applyExtremeDefaults();" in sync
    units = {"force": "kip", "length": "in"}
    st = state_from_form(dict(FORM_DEFAULTS, ext_phi_v_ovr=True, ext_phi_v="0.9"), [], units)["inputs"]
    assert st["ext_exp_s"] is True and st["ext_phi_v_ovr"] is True and st["ext_phi_v"] == "0.9"
    assert "flex_exp_s" not in st
