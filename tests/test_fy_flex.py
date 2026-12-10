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


def test_batch_setting_sets_fye_68_over_60():
    units = {"force": "kip", "length": "in"}
    assert inputs_from_form(dict(FORM_DEFAULTS), units)["fy_flex"] is None
    inp = inputs_from_form(dict(FORM_DEFAULTS, fy="60", flex_exp_s=True), units)
    assert inp["fy"] == 60 and inp["fy_flex"] == pytest.approx(68.0)


def test_app_checkbox_wired_and_saved():
    """App Materials tab: checkbox -> gatherInputs fy_flex (same rule as batch), saved / restored with the
    section; the batch project file carries it so the app reproduces batch results."""
    from pathlib import Path
    from batch.project import state_from_form
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert 'id="flex_exp_s"' in html
    assert "fy_flex: document.getElementById('flex_exp_s').checked ? (68/60)*fy : null" in html
    assert "flex_exp_s: document.getElementById('flex_exp_s').checked" in html
    assert "document.getElementById('flex_exp_s').checked = !!inp.flex_exp_s" in html
    assert "fy_flex: inp.flex_exp_s ? (68/60)*fy : null" in html  # buildInputsFromState (Project Summary)
    units = {"force": "kip", "length": "in"}
    assert state_from_form(dict(FORM_DEFAULTS, flex_exp_s=True), [], units)["inputs"]["flex_exp_s"] is True
    assert state_from_form(dict(FORM_DEFAULTS), [], units)["inputs"]["flex_exp_s"] is False
