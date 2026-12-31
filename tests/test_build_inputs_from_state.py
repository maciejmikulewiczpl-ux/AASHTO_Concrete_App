"""buildInputsFromState(state) (Project Summary D/C, optimiser) must build the same engine inputs as
gatherInputs() does for the same section on screen, in every display-unit system.

The state is the one the page saves after a Calculate (batch.project.state_from_form mirrors
saveCurrentSectionState; pinned in tests/test_batch_project.py). Both functions run in the app's own
JavaScript through tests/batch_parity_harness.js.
"""
import re
from pathlib import Path

import pytest

from batch.project import state_from_form
from tests.batch_parity import CASES, assert_same, full_form, needs_node, run_harness

ROOT = Path(__file__).resolve().parents[1]


@needs_node
@pytest.mark.parametrize("name,overrides,units", CASES, ids=[c[0] for c in CASES])
def test_build_inputs_from_state_matches_gatherInputs(name, overrides, units):
    form = full_form(overrides)
    state = state_from_form(form, [], units)
    out = run_harness([{"form": form, "units": units, "state": state}])[0]
    assert_same(out["gather"], out["fromState"], name)


@needs_node
def test_state_saved_in_other_units_converts_with_state_units():
    # A section saved in kip/ft, rebuilt while the page shows kip/in: same engine inputs.
    name, overrides, units = next(c for c in CASES if c[0] == "units_kip_ft")
    form = full_form(overrides)
    state = state_from_form(form, [], units)
    out = run_harness([{"form": form, "units": units, "state": state},
                       {"form": form, "units": {"force": "kip", "length": "in"}, "state": state}])
    assert_same(out[0]["gather"], out[1]["fromState"], name)


@needs_node
def test_biaxial_summary_uses_saved_station_units_and_separates_unrated_cases():
    form = full_form({})
    state = state_from_form(form, [], {"force": "lbf", "length": "in"})
    state["inputs"].update(sectionClass="CIP_PT", nStrands=3, Ept=28500000, fc=4000, fpu=270000)
    state["ptDesign"] = dict(
        parabolas=[dict(xL=0, xM=50, xR=100, yL=12, yM=24, yR=12)],
        lossParams=dict(fpj=202500, jack_end="left", mu=.2, kappa=.0002, delta_set=0,
                        N_tendons=1, Msw=0, H=70, fci=4))
    state["barLayout"] = [dict(size=8, x=0, d=3)]
    state["biaxialTendons"] = [dict(n=3, x=0, d=24, fpe=155)]
    state["biaxialLimits"] = dict(phi_w="0.8", exposure="severe")
    modes = ["strength", "extreme", "strength", "service", "service_I_full", "service_III", "strength"]
    state["biaxialCases"] = [dict(mode=m, station=0, p=-200, m2=300, m3=800) for m in modes]
    results = [dict(dc=.7), dict(dc=.8), dict(dc=1.00001), dict(crack_applies=True),
               dict(fibres=[{}], ratio=.9), dict(fibres=[{}], ratio=1.2), dict(error="outside")]
    out = run_harness([dict(form=form, state=state, results=results, units={"force": "kip", "length": "in"})])[0]
    payload = out["biaxial"]
    assert payload["losses"]["fpj"] == 202.5 and payload["losses"]["Ep"] == 28500
    assert payload["strength"]["pt_flags"]["phi_w"] == .8
    assert payload["strength"]["pt_flags"]["srv3_tens_case"] == "severe"
    assert payload["rows"] == state["biaxialCases"]
    summary = out["summary"]
    assert {k: v["i"] for k, v in summary["maxima"].items()} == {"strength": 2, "extreme": 1, "pt": 5}
    assert summary["failures"] == 2
    assert summary["unrated"] == [6] and summary["reviews"] == [3]


@needs_node
def test_biaxial_sizing_respects_limits_and_never_accepts_unrated_rows():
    settings = dict(min=4, max=11, clear=1.5, ag=.75, floor=1.5, target=.9)
    rows = [dict(mode=m) for m in ("strength", "extreme", "service", "service_III")]
    checks = [dict(dc=.9), dict(dc=.8), dict(crack_applies=True, tensile=36, steel_limit=36),
              dict(fibres=[{}], ratio=1)]

    def trial(size=8, **changes):
        results = [{**r, **changes.get(row["mode"], {})} for r, row in zip(checks, rows)]
        bars = [dict(size=size, x=x, d=3) for x in (-1.25, 1.25)]
        area = {7: 1.2, 8: 1.58, 9: 2}[size]
        return dict(form=full_form({}), trial=dict(settings=settings, rows=rows, bars=bars,
                                                    area=area, results=results))

    good, small, tight, fail, invalid = run_harness([
        trial(), trial(7), trial(9),
        trial(extreme=dict(dc=.900001), service=dict(tensile=36.01), service_III=dict(ratio=1.001)),
        trial(extreme=dict(error="Station outside profile"))])
    assert not good["constraint"] and not good["screen"]["issues"]
    assert good["screen"]["reviews"] == [2]
    assert "minimum As" in small["constraint"]
    assert "clear" in tight["constraint"]
    assert len(fail["screen"]["issues"]) == 3
    assert "unrated" in invalid["screen"]["issues"][0]


@needs_node
def test_face_trials_keep_interior_and_redistribute_between_existing_ends():
    interior = dict(x=1, d=18, size=5)
    bars = [interior] + [dict(x=x, d=d, size=8) for d in (33, 3) for x in (8, -10, 2)]
    settings = dict(min=7, max=8, clear=1.5, ag=.75, floor=4, top=[2, 3], bottom=[4, 12])
    trials = run_harness([dict(form=full_form({}), faces=dict(bars=bars, settings=settings))])[0]["faces"]
    areas = [t["area"] for t in trials]
    assert min(areas) >= 4 and areas == sorted(areas)
    assert max(len(t["bars"]) for t in trials) == 12
    for trial in trials:
        assert [b for b in trial["bars"] if 3 < b["d"] < 33] == [interior]
    assert any(t["bars"] == [dict(x=x, d=3, size=7) for x in (-10, 8)] + [interior]
               + [dict(x=x, d=33, size=8) for x in (-10, -4, 2, 8)] for t in trials)


def test_section_class_fallback_is_ui_default():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    i = html.index("function buildInputsFromState(")
    body = html[i:html.index("\n}\n", i)]
    assert "'CIP_PT'" not in body
    ui_default = re.search(r'<select id="sectionClass"[^>]*>([\s\S]*?)</select>', html).group(1)
    sel = re.search(r'<option value="(\w+)"[^>]*selected', ui_default).group(1)
    assert f"inp.sectionClass||'{sel}'" in body
