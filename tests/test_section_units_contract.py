"""
Pin the section-state display-unit contract (index.html, JS layer).

Bug 2026-10-13: with display units = ft/ksf, "New section" loaded the kip/in/ksi
defaults (f'c = 5, s = 4, strand area 0.217, ...) into ft/ksf fields unconverted,
and the ASTM fy sync wrote 60 into a ksf field → engine saw f'c = 0.035 ksi,
fy = 0.42 ksi (circular D = 9.84 ft: Vr = 78 kip instead of ~1600 kip).

Contract:
  1. Section states record the display units their values are stored in.
  2. loadSectionState converts a state stored in other units via applyUnits().
  3. applyAstmFy writes fy through fromEngine (display units).
"""
import os
import re

INDEX_HTML = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "index.html"))


def _src():
    with open(INDEX_HTML, encoding="utf-8") as f:
        return f.read()


def _func(src, name):
    m = re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S)
    assert m, f"{name} not found in index.html"
    return m.group(0)


def test_default_section_state_is_tagged_kip_in():
    body = _func(_src(), "getDefaultSectionState")
    assert re.search(r"units:\s*\{force:'kip',\s*length:'in'\}", body)


def test_saved_section_state_records_display_units():
    body = _func(_src(), "saveCurrentSectionState")
    assert "state.units = {...displayUnits}" in body


def test_load_section_state_converts_units():
    body = _func(_src(), "loadSectionState")
    assert "state.units" in body
    assert "displayUnits = curUnits" in body
    assert "applyUnits(stateUnits)" in body


def test_astm_fy_written_in_display_units():
    body = _func(_src(), "applyAstmFy")
    assert "fromEngine(spec.fy, 'stress')" in body
    assert "el.value = spec.fy;" not in body


# --- BT3 (2026-12-04): PT path and saved-state demand rows in non-kip/in display units ---

def _input_field_kinds(src):
    m = re.search(r"const INPUT_FIELD_KINDS = \{(.*?)\n\};", src, re.S)
    assert m
    body = re.sub(r"//[^\n]*", "", m.group(1))
    return dict(re.findall(r"(\w+)\s*:\s*'(\w+)'", body))


def test_humidity_is_not_a_unit_switched_field():
    # pt_H is relative humidity (%): mapped as 'length' it became 70/12 = 5.83 "ft" and was
    # sent to the loss calculation as H = 5.83.
    assert "pt_H" not in _input_field_kinds(_src())


def test_pt_path_reads_unit_switched_fields_in_engine_units():
    src = _src()
    kinds = _input_field_kinds(src)
    for fn in ("runPtCalc", "syncApsToTab", "_secDepthUI", "addPtParabola",
               "drawPtTendonProfile", "renderShear", "renderTorsion"):
        body = _func(src, fn)
        raw = [i for i in re.findall(r"(?<![\w.])V\('(\w+)'\)", body) if i in kinds]
        assert not raw, f"{fn} reads unit-switched fields raw (use VE): {raw}"


def test_pt_profile_push_converts_x_and_written_values():
    body = _func(_src(), "pushPtToRow")
    assert "toEngine(parseFloat(xInp.value),'length')/12" in body   # display length -> profile ft
    for call in ("FD(dpV,'length')", "FD(fpeV,'stress')", "FD(vpV,'force')"):
        assert call in body
    assert "dpEl.value=F(" not in body and "fpeEl.value=F(" not in body and "vpEl.value=F(" not in body
    assert "toEngine(parseFloat(xInp.value),'length')/12" in _func(_src(), "renderPtResultsTable")


def test_saved_state_demand_rows_converted_to_engine_units():
    src = _src()
    helper = _func(src, "_stateDemandRowsToEngine")
    assert "state.units" in helper and "toEngine(" in helper
    for fn in ("computeDCsForState", "computeDCsCirc", "refreshProjectSummary"):
        body = _func(src, fn)
        assert "_stateDemandRowsToEngine(state)" in body, fn
        assert "Pu:+d.Pu||0" not in body, fn


def test_service_demand_headers_follow_display_units():
    body = _func(_src(), "rebuildDemandThead")
    assert "x<br><small>ft</small>" not in body
    assert "M<sub>s</sub><br><small>k-in</small>" not in body
