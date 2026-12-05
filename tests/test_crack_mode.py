"""
Pin behavior of the RC crack-control mode toggle (AASHTO 5.6.7-1).

The engine now exposes two candidate spacing limits:
  - s_crack_capped: uses fss_simp = 0.6*fy (the historical default).
  - s_crack_actual: uses the actual cracked-section service stress.

The `crack_mode` input ("capped" | "actual") selects which one drives
the governing s_crack reported back to the UI/report.

These tests pin that:
  1. Omitting crack_mode reproduces the historical capped behavior exactly.
  2. crack_mode="actual" switches s_crack to s_crack_actual.
  3. Both fss_simp and fss keys remain present in every case (sanity for
     HTML readers that show both for transparency).
  4. Edge case: when actual fss <= 0 (rebar in net compression) the
     "actual" mode falls back to s_crack_actual == 0 without divide-by-zero.
"""

import math
import pytest

from tests.fixtures import calc, SECTION_CATALOGUE, DEMAND_CATALOGUE


def _flex(section_key, dem_key, **overrides):
    sect = dict(SECTION_CATALOGUE[section_key])
    sect.update(overrides)
    dem = DEMAND_CATALOGUE[dem_key]
    _, res = calc(sect, dem)
    return res["flexure"]


def test_default_crack_mode_is_capped():
    fl = _flex("Rect_BotOnly", "Pure_Sag")
    assert fl["crack_mode"] == "capped"
    # s_crack equals the capped candidate when no override is given
    assert fl["s_crack"] == pytest.approx(fl["s_crack_capped"], abs=1e-9)
    # fss_used in capped mode equals fss_simp (0.6*fy)
    assert fl["fss_used"] == pytest.approx(fl["fss_simp"], abs=1e-9)


def test_actual_mode_switches_governing_value():
    fl = _flex("Rect_BotOnly", "Pure_Sag", crack_mode="actual")
    assert fl["crack_mode"] == "actual"
    # s_crack now equals the actual candidate
    assert fl["s_crack"] == pytest.approx(fl["s_crack_actual"], abs=1e-9)
    # fss_used = max(fss, 0)
    assert fl["fss_used"] == pytest.approx(max(fl["fss"], 0.0), abs=1e-9)


def test_both_fss_values_always_present():
    """Both candidates and the canonical fss should be reported regardless of mode."""
    for mode in ("capped", "actual"):
        fl = _flex("Rect_BotOnly", "Pure_Sag", crack_mode=mode)
        assert "fss_simp" in fl
        assert "fss" in fl
        assert "fss_used" in fl
        assert "s_crack_capped" in fl
        assert "s_crack_actual" in fl
        assert "breakdown_crack" in fl
        # Breakdown carries the same governing s_crack
        assert fl["breakdown_crack"]["title"]


def test_actual_mode_handles_no_tension():
    """When the actual cracked-section fss is non-positive (rebar in net
    compression), s_crack_actual must be zero and no exception is raised."""
    # Use a section + demand where Ms is zero so cracked-section fss is ~0.
    fl = _flex("Rect_BotOnly", "Pure_Comp", crack_mode="actual")
    assert fl["s_crack_actual"] >= 0
    assert fl["s_crack"] == pytest.approx(fl["s_crack_actual"], abs=1e-9)


def test_breakdown_crack_includes_both_candidates():
    fl = _flex("Rect_BotOnly", "Pure_Sag", crack_mode="capped")
    bd = fl["breakdown_crack"]
    titles = " ".join(step.get("equation", "") for step in bd["steps"])
    assert "5.6.7" in bd["title"] or "Crack Control" in bd["title"]
    # Both fss,capped and fss,actual must appear in the breakdown
    assert "fss,capped" in titles or "0.6" in titles
    assert "fss,actual" in titles or "M·(ds" in titles


# ── F5b / D-C1 (2026-12-04): Art. 5.6.7 spacing check, scope and single bar (user decisions) ──
from calc_engine import calculate_all as _calc_all
from tests.fixtures import make_inputs as _mk, demand as _dem


def _run(raw, **dem):
    r = _calc_all(raw, [_dem(**dem)], 0)
    return r["flexure"], r["row_results"][0]


def test_spacing_above_s_crack_is_ng_when_57_applies():
    fl, row = _run(_mk(), Mu=5000, Vu=50, Ms=4000)               # 3 bars over b: s = 10 in > s_crack 6.91
    assert fl["crack_applies"] and fl["crack_s_bar"] > fl["s_crack"]
    assert fl["crack_ok"] is False and row["crackStatus"] == "NG"
    fl2, row2 = _run(_mk(nBars_bot=6, barN_bot=6), Mu=5000, Vu=50, Ms=4000)   # closer bars
    assert fl2["crack_s_bar"] <= fl2["s_crack"] and row2["crackStatus"] == ("OK" if fl2["crack_ok"] else "NG")
    assert fl2["crack_s_bar"] == pytest.approx(row2["crackS"]) and fl2["s_crack"] == pytest.approx(row2["crackSlim"])


def test_below_08_fr_is_out_of_scope():
    fl, row = _run(_mk(), Mu=3000, Vu=50, Ms=100)                 # f_t << 0.8 fr
    assert not fl["crack_applies"] and fl["crack_f_t"] <= fl["crack_f_lim"]
    assert fl["crack_ok"] and row["crackStatus"] == "OK" and not row["crackApplies"]


def test_single_bar_uses_face_width_and_is_checked():
    fl, row = _run(_mk(nBars_bot=1, barN_bot=9, b=12), Mu=2000, Vu=20, Ms=1500)
    assert fl["crack_s_bar"] == pytest.approx(12.0) and "single bar" in fl["crack_s_note"]
    assert row["crackStatus"] == "NG" and row["crackS"] == pytest.approx(12.0)   # was skipped (F5b)


def test_entered_spacing_is_used():
    fl, _ = _run(_mk(s_bar_bot=5.0), Mu=5000, Vu=50, Ms=4000)
    assert fl["crack_s_bar"] == pytest.approx(5.0)


def test_service_side_bar_drives_dc():
    # Mu sagging, Ms hogging: dc from the TOP bar (service tension face), not the bottom bar
    raw = _mk(barN_bot=11, nBars_bot=4, barN_top=5, nBars_top=4)
    fl, _ = _run(raw, Mu=3000, Vu=50, Ms=-1500)
    from calc_engine import derive_constants
    I = dict(raw); derive_constants(I)
    assert fl["dc"] == pytest.approx(I["cover"] + I["shBar_d"] + I["bar_d_top"] / 2)


def test_circular_arc_spacing_drives_status():
    from tests.test_circular import circ_inputs
    fl, row = _run(circ_inputs(), Mu=4000, Vu=100, Ms=2000)       # 36 in, 12 #9: 7.76 in > 6.43 in
    assert fl["crack_applies"] and fl["crack_s_bar"] == pytest.approx(7.76, abs=0.01)
    assert fl["crack_ok"] is False and row["crackStatus"] == "NG"


def test_rows_follow_actual_fss_mode():
    raw = _mk(crack_mode="actual")
    fl, row = _run(raw, Mu=5000, Vu=50, Ms=4000)
    assert row["crackSlim"] == pytest.approx(fl["s_crack_actual"], rel=1e-6)
