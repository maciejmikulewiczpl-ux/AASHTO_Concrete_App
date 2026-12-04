"""PM1 (OPEN_VERIFICATION_ITEMS): row flexural capacity is signed in the demand direction.

Before 2026-12-03 get_mr_at_pu returned |Mr|, so under axial tension the lightly reinforced face's
branch, which crosses to the opposite moment sign, was reported as capacity (unconservative), and a
demand beyond the opposite branch (e.g. centroidal tension on an asymmetric section) passed.
Reference: user's Oasys AdSec model, 24 x 12 in, f'c 2.5 ksi, 4 #8 bottom only, #3 link, 1.125 in cover.
"""
import pytest

import calc_engine as ce
from tests.test_batch_runner import _direct
from tests.test_batch_sheet_io import row

ADSEC = dict(section_id="A1", sectionType="RECTANGULAR", fc=2.5, b_flange=12, h_total=24, cover=1.125,
             bot_bar=8, n_bars_bot=4, shear_bar=3, shear_s=6, Vu=10)


def _row(Pu, Mu, **extra):
    res, _ = _direct([row(**dict(ADSEC, Pu=Pu, Mu=Mu, **extra))], None, 0)
    return res["row_results"][0], res


def test_hogging_capacity_without_top_bars_matches_adsec():
    # Real capacity (bottom bars act in tension above a thin compression zone) is kept:
    # AdSec ~3 kip-ft at P = 0 and ~88 kip-ft at P = -100 kip (compression).
    rr0, _ = _row(0, -10)
    assert abs(rr0["Mr"]) / 12 == pytest.approx(3.6, abs=0.3)
    rrc, _ = _row(-100, -10)
    assert abs(rrc["Mr"]) / 12 == pytest.approx(88, rel=0.05)


def test_no_hogging_capacity_under_axial_tension():
    # AdSec: at P = +25 kip the hogging-side boundary is at M ~ -18 kip-ft (sagging sense) -> no capacity.
    rr, res = _row(25, -10)
    assert rr["Mr"] == 0 and rr["flexStatus"] == "NG"
    sag_dir = ce.pm_signed_at_pu(ce.build_pm_curve(_inputs(res), "bottom"), 25, -1)
    assert sag_dir / 12 == pytest.approx(-17.4, abs=1.0)  # curve itself still matches AdSec (~ -18)


def _inputs(res):
    from batch.inputs import inputs_from_form
    from batch.sheet_io import default_base_form, group_rows
    from tests.test_batch_runner import HDR
    secs, _ = group_rows([HDR, row(**ADSEC)], default_base_form({}), {"force": "kip", "length": "in"})
    return ce.derive_constants(inputs_from_form(secs[0].form, {"force": "kip", "length": "in"}))


def test_centroidal_tension_beyond_opposite_branch_is_ng():
    # Bottom bars only, P = +100 kip, M = 0: AdSec admissible M ~ -200 ... -80 kip-ft -> M = 0 outside.
    rr, _ = _row(100, 0)
    assert rr["pmOutside"] is True and rr["flexStatus"] == "NG" and rr["Mr"] > 0
    # A sagging moment inside the admissible band is fine
    rr_in, _ = _row(100, 150 * 12)
    assert rr_in["pmOutside"] is False and rr_in["flexStatus"] != "NG"


def test_hand_calc_max_centroidal_tension_asymmetric_steel():
    # 3 #5 top / 5 #7 bottom at equal cover: M = 0 needs F_top = F_bot, so max phi*Pn = 0.9 * 2 * As_top * fy.
    cells = dict(section_id="S", sectionType="RECTANGULAR", fc=5, b_flange=36, h_total=36, cover=2,
                 bot_bar=7, n_bars_bot=5, top_bar=5, n_bars_top=3, shear_bar=4, shear_s=6, Vu=0)
    limit = 0.9 * 2 * 3 * 0.31 * 60  # 100.4 kip
    for Pu, outside in ((0.8 * limit, False), (1.25 * limit, True)):
        res, _ = _direct([row(**dict(cells, Pu=Pu, Mu=0))], None, 0)
        assert res["row_results"][0]["pmOutside"] is outside, Pu


def test_symmetric_section_tension_not_flagged():
    cells = dict(section_id="S", sectionType="RECTANGULAR", fc=5, b_flange=36, h_total=36, cover=2,
                 bot_bar=7, n_bars_bot=4, top_bar=7, n_bars_top=4, shear_bar=4, shear_s=6, Vu=0)
    res, _ = _direct([row(**dict(cells, Pu=300, Mu=0))], None, 0)
    assert res["row_results"][0]["pmOutside"] is False


def test_legacy_abs_lookup_unchanged_for_symmetric_callers():
    pm = [{"Pr": -10.0, "Mr": -5.0}, {"Pr": 10.0, "Mr": 15.0}]
    assert ce.get_mr_at_pu(pm, 0.0) == pytest.approx(5.0)          # legacy |Mr| (column on shaft)
    assert ce.get_mr_at_pu(pm, 0.0, 1) == pytest.approx(5.0)
    assert ce.get_mr_at_pu(pm, -7.5, 1) == 0                       # Mr = -2.5: opposite sign -> 0
    assert ce.get_mr_at_pu(pm, -7.5, -1) == pytest.approx(2.5)


def test_batch_reports_opposite_side_as_ng_with_infinite_dc(tmp_path):
    from batch.runner import run_batch
    from tests.test_batch_runner import col, results, write_job
    inp, st, res = write_job(tmp_path, [row(**dict(ADSEC, Pu=100, Mu=0))])
    run_batch(inp, st, res)
    r = results(res)[0]
    assert r[col("calc.status")] == "NG" and r[col("calc.dc_M")] == "inf"
    assert "opposite side of the P-M diagram" in r[col("calc.message")]
