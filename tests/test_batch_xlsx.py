"""batch.xlsx_io: plain .xlsx template -> run -> Results sheet + project file (the app's Run Excel batch)."""
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from batch import columns as C
from batch import runner as runner_mod
from batch import xlsx_io
from batch.inputs import inputs_from_form
from batch.runner import run_batch
from batch.sheet_io import read_tsv
from tests.test_batch_runner import write_job
from tests.test_batch_sheet_io import CIRC, KIP_IN, RECT, row
import mphi_engine

ROWS = [RECT, CIRC, dict(section_id="B1", Mu=-2000, Vu=40, Ps=-20, Ms=-900),
        dict(section_id="C1", Pu=-900, Mu=5000, Vu=30)]
CIRC_IDS = {"C1"}
# Results order: all Rect & I rows, then the circular checks (frame ends, CSI paste order).
RUN_ORDER = [ROWS[0], ROWS[2], ROWS[1], ROWS[3]]
RH = [c.header for c in xlsx_io.XLSX_RESULT_COLUMNS]
ALL_RH = [c.header for c in C.RESULT_COLUMNS]
DEMANDS = set(C.DEMAND_KEYS)
CSI_HEAD = [["TABLE:  Element Forces - Frames"],
            ["Frame", "Station", "OutputCase", "CaseType", "StepType", "P", "V2", "V3", "T", "M2", "M3"],
            ["Text", "in", "Text", "Text", "Text", "Kip", "Kip", "Kip", "Kip-in", "Kip-in", "Kip-in"]]


def _csi_for(rows):
    """CSI paste reproducing the circular demand rows (kip-in): frame 7, I-end row then J-end row."""
    circ = [r for r in rows if r["section_id"] in CIRC_IDS]
    out = []
    for st, r in zip((0, 120), circ):
        out.append([7, st, "S1", "Combination", None, r.get("Pu", 0), r.get("Vu", 0), 0, r.get("Tu", 0),
                    0, r.get("Mu", 0)])
    return out


def _fill(path, rows, settings=None, blank_gap=False, csi=None, fmap=None):
    """Rect rows -> 'Rect & I'; the first row of each circular ID -> 'Circular' (no demands); circular
    demands -> a CSI paste for frame 7 mapped to C1 (or csi / fmap as given)."""
    wb = load_workbook(path)
    by_key = {c.key: c.header for c in C.INPUT_COLUMNS}
    nxt = {}
    defined = set()
    for i, cells in enumerate(rows):
        circ = cells["section_id"] in CIRC_IDS
        if circ and cells["section_id"] in defined:
            continue
        sheet = xlsx_io.SHEET_CIRC if circ else xlsx_io.SHEET_RI
        ws = wb[sheet]
        col = {ws.cell(C.INPUT_HEADER_ROW, c).value: c for c in range(1, ws.max_column + 1)}
        r = nxt.get(sheet, C.INPUT_FIRST_DATA_ROW)
        if blank_gap and sheet == xlsx_io.SHEET_RI and r == C.INPUT_FIRST_DATA_ROW + 1:
            r += 1
        for k, v in cells.items():
            if circ and (k == "sectionType" or k in DEMANDS):
                continue
            ws.cell(r, col[by_key[k]], v)
        if circ:
            defined.add(cells["section_id"])
        nxt[sheet] = r + 1
    csi = _csi_for(rows) if csi is None else csi
    if fmap is None:
        fmap = [("7", "C1", "Bent 1")] if defined else []
    for i, line in enumerate(CSI_HEAD + csi if csi else []):
        for j, v in enumerate(line):
            wb[xlsx_io.SHEET_FORCES].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, v)
    for i, line in enumerate(fmap):
        for j, v in enumerate(line):
            wb[xlsx_io.SHEET_MAP].cell(C.INPUT_FIRST_DATA_ROW + i, j + 1, v)
    ws_s = wb["Settings"]
    lab = {c.key: c.header for c in C.SETTINGS_ROWS}
    for k, v in (settings or {}).items():
        rr = next(x for x in range(1, ws_s.max_row + 1) if ws_s.cell(x, 1).value == lab[k])
        ws_s.cell(rr, 2, v)
    wb.save(path)


def _results(path):
    ws = load_workbook(path)["Results"]
    hdr = [ws.cell(C.RESULTS_HEADER_ROW, c).value for c in range(1, len(RH) + 1)]
    assert hdr == RH
    out = {}
    for r in range(C.RESULTS_FIRST_DATA_ROW, ws.max_row + 1):
        vals = [ws.cell(r, c).value for c in range(1, len(RH) + 1)]
        if any(v is not None for v in vals) and vals[RH.index("Status")] is not None:
            out[r] = dict(zip(RH, vals))
    return out


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    d = tmp_path_factory.mktemp("xl")
    wb = str(d / "Bridge job.xlsx")
    xlsx_io.build_template(wb)
    _fill(wb, ROWS)
    return d, wb, xlsx_io.run_workbook(wb)


def test_transverse_pairs_in_workbook_and_protected_desktop_project(tmp_path):
    p = str(tmp_path / "pairs.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT, dict(CIRC, trans_bundle=2)], {"project_path": "named.aashto.json"})
    original = tmp_path / "named.aashto.json"
    original.write_text("original")
    result = xlsx_io.run_workbook(p, biaxial=True)
    assert not result["errors"] and original.read_text() == "original"
    sections = json.loads((tmp_path / "named.biaxial.json").read_text(encoding="utf-8"))["sections"]
    assert sections["C1"]["inputs"]["trans_bundle"] == 2
    assert sections["B1"]["inputs"]["trans_bundle"] == 1


def test_circular_dv_setting_and_project(tmp_path):
    p = str(tmp_path / "depth.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT, CIRC], {"circ_dv_method": "moment", "ri_dv_method": "resultants"})
    xlsx_io.run_workbook(p)
    rect, result = _results(p).values()
    assert rect["dv method"] == "resultants"
    assert rect["dv"] == rect["dv resultants"] > 0
    assert result["dv method"] == "moment"
    assert result["dv"] == result["dv moment"] == pytest.approx(37.751337)
    assert result["dv resultants"] == result["dv geometric"] == pytest.approx(34.56)
    proj = json.loads((tmp_path / "depth.aashto.json").read_text(encoding="utf-8"))
    assert proj["sections"]["C1"]["inputs"]["circ_dv_method"] == "moment"
    assert proj["sections"]["B1"]["inputs"]["ri_dv_method"] == "resultants"


def test_template_sheets_and_headers(tmp_path):
    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    wb = load_workbook(p)
    assert wb.sheetnames == ["Instructions", "Rect & I", "Circular", "Frame Map", "CSI Forces Strength",
                             "CSI Forces Extreme", "CSI Forces Service", "Settings", "Results", "_Lists"]
    assert wb["_Lists"].sheet_state == "hidden"
    for sheet in (xlsx_io.SHEET_RI, xlsx_io.SHEET_CIRC):
        ws = wb[sheet]
        cols = xlsx_io.sheet_columns(sheet)
        calc = list(xlsx_io.CIRC_CALC) if sheet == xlsx_io.SHEET_CIRC else []
        expected = [c.header for c in cols] + calc
        if sheet == xlsx_io.SHEET_CIRC:
            expected.insert(1, "Section status")
        assert [ws.cell(C.INPUT_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)] == expected
    circ = {c.key for c in xlsx_io.sheet_columns(xlsx_io.SHEET_CIRC)}
    ri = {c.key for c in xlsx_io.sheet_columns(xlsx_io.SHEET_RI)}
    assert "circ_D" in circ and "b_flange" not in circ and "sectionType" not in circ
    assert not circ & DEMANDS and DEMANDS <= ri  # circular demands come from the CSI paste
    assert [wb["Frame Map"].cell(C.INPUT_HEADER_ROW, c).value for c in range(1, 5)] == [
        "Frame", "Section ID", "Bent", "Rows checked"]
    assert "b_flange" in ri and "circ_D" not in ri and "sectionType" in ri
    type_dv = [dv for dv in wb[xlsx_io.SHEET_RI].data_validations.dataValidation if "B4" in str(dv.sqref)]
    assert type_dv, "section-type dropdown missing"
    labels = [wb["Settings"].cell(r, 1).value for r in range(C.SETTINGS_FIRST_ROW, wb["Settings"].max_row + 1)]
    assert "Engine exe" not in labels and "Results force unit" in labels and "Shear capacity for D/C" in labels
    hr = C.INPUT_HEADER_ROW
    ri = wb[xlsx_io.SHEET_RI]
    units_row = {ri.cell(hr, c).value: ri.cell(hr + 1, c).value for c in range(1, ri.max_column + 1)}
    assert units_row["Cover"] == "in" and units_row["Mu"] == "kip-in" and units_row["f'c"] == "ksi"


def _settings_dropdowns(wb):
    """{setting label: allowed values} from the Settings sheet's list validations (named lists resolved)."""
    ws = wb["Settings"]
    out = {}
    for dv in ws.data_validations.dataValidation:
        f = dv.formula1
        if f.startswith('"'):
            vals = f.strip('"').split(",")
        else:
            assert f in wb.defined_names, f"dropdown {f} must be a defined name (survives the run's re-save)"
            sheet, rng = next(wb.defined_names[f].destinations)
            vals = [c[0].value for c in wb[sheet][rng.replace("$", "")]]
        for cell_rng in str(dv.sqref).split():
            out[ws[cell_rng].offset(0, -1).value] = vals
    return out


def test_settings_dropdowns_on_every_choice_and_restored_by_run(tmp_path):
    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    want = {s.header: [str(c) for c in s.choices] if s.choices else ["TRUE", "FALSE"]
            for s in C.SETTINGS_ROWS if s.choices or s.kind == "bool"}
    got = _settings_dropdowns(load_workbook(p))
    assert got == want
    assert got["Code edition"] == ["CA", "FED"] and got["Shear capacity for D/C"] == ["gp", "simp", "b5"]
    # A workbook whose list dropdowns were lost (Excel x14 extension dropped on re-save) gets them back on a run
    wb = load_workbook(p)
    for s in xlsx_io.DROPDOWN_SHEETS:
        wb[s].data_validations.dataValidation = []
    wb.save(p)
    _fill(p, ROWS[:1])
    xlsx_io.run_workbook(p)
    wb = load_workbook(p)
    assert _settings_dropdowns(wb) == want
    ri = wb[xlsx_io.SHEET_RI].data_validations.dataValidation
    assert any("B4" in str(dv.sqref) for dv in ri), "section-type dropdown not restored"


def test_blank_template_reads_as_no_rows(tmp_path):
    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    rows, settings, labels = xlsx_io.read_workbook(p)
    assert rows == [[c.header for c in C.INPUT_COLUMNS]] and labels == {}
    assert settings[0][:2] == ["Setting", "Value"]


def test_summary_and_project(ran):
    d, wb, s = ran
    assert (s["sections"], s["rows"], s["errors"]) == (2, 4, 0)
    assert s["project"] == str(d / "Bridge job.aashto.json")
    proj = json.loads((d / "Bridge job.aashto.json").read_text(encoding="utf-8"))
    assert set(proj["sections"]) == {"B1", "C1"} and len(proj["sections"]["B1"]["demandRows"]) == 2


def test_results_match_tsv_route(ran, tmp_path):
    _, wb, _ = ran
    inp, st, res = write_job(tmp_path, [row(**r) for r in RUN_ORDER])
    run_batch(inp, st, res)
    tsv = read_tsv(res)[2:]
    xl = _results(wb)
    assert len(xl) == len(tsv)
    hidden = {c.header for c in xlsx_io.XLSX_RESULT_COLUMNS
              if c.source in runner_mod._HIDDEN[runner_mod.STRENGTH]}
    by_src = {c.source: c.header for c in C.RESULT_COLUMNS}
    for (_, got), want_all in zip(sorted(xl.items()), tsv):
        want = dict(zip(ALL_RH, want_all))
        for col in xlsx_io.XLSX_RESULT_COLUMNS:
            h = col.header
            if col.source.startswith("meta.") or h == "Input row":
                continue
            if col.source == "calc.long_dc":
                if got["Limit state"] == xlsx_io.RI_LIMIT_STATE:
                    assert got[h] is None  # Excel enforcement is specific to circular CSI columns
                else:
                    assert got[h] == pytest.approx(max(0, float(want[by_src[col.source]])))
                continue
            if got["Limit state"] == runner_mod.STRENGTH and h in hidden:
                assert got[h] is None, h  # circular CSI rows: strength only, the TSV route runs both
                continue
            g, w = got[h], want[by_src[col.source]]
            if w == "":
                assert g is None, h
            elif isinstance(g, float):
                assert g == pytest.approx(float(w), rel=1e-9), h
            else:
                assert str(g) == w, h


def test_rerun_replaces_results(ran):
    _, wb, _ = ran
    first = _results(wb)
    xlsx_io.run_workbook(wb)
    assert _results(wb) == first


def test_results_sheet_has_reduced_columns(ran):
    _, wb, _ = ran
    assert RH == ["Section ID", "Bent", "Frame", "Location", "Load case", "Limit state", "Input row", "Status",
                  "Message",
                  "Pu", "Mu", "φ at Pu", "Mn at Pu", "Mr", "D/C flexure", "D/C limit flexure",
                  "Vu", "Vc", "Vs", "Vr (selected)", "D/C shear",
                  "dv method", "dv", "dv geometric", "dv moment", "dv resultants",
                  "Tu", "Tr", "D/C torsion", "D/C longitudinal steel", "Check mode",
                  "Ps", "Ms", "Crack check applies", "fss calc.", "fss for s,max", "fss > 0.6·fy",
                  "s bars", "s,max (crack)", "D/C crack", "Crack status",
                  "Ieff (M-φ, at Ms)", "Ieff/Ig (M-φ, at Ms)",
                  "Ieff (M-φ, at Mu)", "Ieff/Ig (M-φ, at Mu)"]
    ws = load_workbook(wb)["Results"]
    assert ws.cell(C.RESULTS_HEADER_ROW, len(RH) + 1).value is None
    assert ws.cell(C.RESULTS_HEADER_ROW + 1, RH.index("Ieff (M-φ, at Ms)") + 1).value == "in⁴"
    vals = [r["Ieff (M-φ, at Ms)"] for r in _results(wb).values()]
    # RUN_ORDER row 2 carries a service moment Ms; the secant Ieff is taken at Ms
    assert isinstance(vals[1], float) and vals[1] > 0


def test_results_rows_are_hand_checkable(ran):
    """Each Results row shows what its D/C is made of: Mr = φ·Mn at Pu, D/C = |Mu|/Mr, |Vu|/Vr, |Tu|/Tr."""
    _, wb, _ = ran
    res = list(_results(wb).values())
    for r, want in zip(res, RUN_ORDER):
        assert r["Pu"] == pytest.approx(want.get("Pu", 0)) and r["Mu"] == pytest.approx(want["Mu"])
        assert r["Vu"] == pytest.approx(want.get("Vu", 0)) and r["Tu"] == pytest.approx(want.get("Tu", 0))
        assert 0.65 <= r["φ at Pu"] <= 0.9
        assert r["φ at Pu"] * r["Mn at Pu"] == pytest.approx(r["Mr"], rel=1e-9)
        if r["Mr"]:
            assert r["D/C flexure"] == pytest.approx(abs(r["Mu"]) / r["Mr"], rel=1e-9)
        assert r["D/C shear"] == pytest.approx(abs(r["Vu"]) / r["Vr (selected)"], rel=1e-9)
        if r["Tu"]:
            assert r["D/C torsion"] == pytest.approx(abs(r["Tu"]) / r["Tr"], rel=1e-9)
    # Circular row under compression (Pu = -900): Mr is taken at Pu, not the pure-bending φ·Mn
    c1 = res[3]
    pure = inputs_from_form(sheet_io_section("C1").form, KIP_IN)
    import calc_engine
    fl0 = calc_engine.calculate_all(pure, [dict(Pu=0, Mu=5000, Vu=30, Tu=0, Ps=0, Ms=0, Vp=0, x=None, dp=None,
                                                fpe=None, load_case="service_I_full")], 0)["flexure"]
    assert c1["Mr"] != pytest.approx(fl0["phi_f"] * fl0["Mn"], rel=1e-3)


def test_ieff_at_mu_matches_direct_mphi_call(ran):
    _, wb, _ = ran
    res = list(_results(wb).values())
    got = [r["Ieff (M-φ, at Mu)"] for r in res]
    assert all(isinstance(got[i], float) and got[i] > 0 for i in (0, 2, 3))
    # B1 row 2: Mu = -2000 is beyond the hogging capacity (no top bars) -> blank, reason in Message
    assert got[1] is None and "Ieff at Mu" in res[1]["Message"] and "exceeds" in res[1]["Message"]
    form_c1 = sheet_io_section("C1")
    want = mphi_engine.moment_curvature_section(
        inputs_from_form(form_c1.form, KIP_IN), Ms=5000.0, Ps=-900.0, model="service")["service"]["Ieff"]
    assert got[3] == pytest.approx(want, rel=1e-9)  # C1 second row: Mu = 5000, Pu = -900
    ig = mphi_engine.moment_curvature_section(
        inputs_from_form(form_c1.form, KIP_IN), Ms=5000.0, Ps=-900.0, model="service")["Ig"]
    ratios = [r["Ieff/Ig (M-φ, at Mu)"] for r in res]
    assert ratios[3] == pytest.approx(got[3] / ig, rel=1e-9)
    assert ratios[1] is None  # no Ieff at Mu -> no ratio


def sheet_io_section(sid):
    from batch.sheet_io import default_base_form, group_rows
    rows = [[c.header for c in C.INPUT_COLUMNS]] + [row(**r) for r in RUN_ORDER]
    secs, _ = group_rows(rows, default_base_form({}, KIP_IN), KIP_IN)
    return next(s for s in secs if s.id == sid)


def test_input_row_labels_name_sheet_and_row(ran):
    _, wb, _ = ran
    res = list(_results(wb).values())
    assert [r["Input row"] for r in res] == ["Rect & I row 4", "Rect & I row 5", "Circular row 4", "Circular row 4"]
    assert [(r["Bent"], r["Frame"], r["Location"], r["Load case"]) for r in res[2:]] == [
        ("Bent 1", "7", "I-end (0 in)", "S1"), ("Bent 1", "7", "J-end (120 in)", "S1")]
    assert res[0]["Frame"] is None


def test_blank_row_skipped_and_settings_units(tmp_path):
    p = str(tmp_path / "u.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS, {"unit_length": "ft"}, blank_gap=True)
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 0
    xl = _results(p)
    assert sorted(xl) == [4, 5, 6, 7]
    assert xl[5]["Input row"] == "Rect & I row 6"  # row 5 left blank in the input sheet
    ws = load_workbook(p)["Results"]
    mr = RH.index("Mr") + 1
    assert ws.cell(C.RESULTS_HEADER_ROW + 1, mr).value == "kip-ft"


def test_older_workbook_upgraded_and_ft_does_not_scale_inputs(tmp_path, ran):
    """Older layout: 'Length unit' label, units rows as formulas. Setting ft must not turn a 2 in cover into
    2 ft: same Mr as the kip / in run (shown in kip-ft), labels and units rows upgraded, note written."""
    p = str(tmp_path / "old.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS, {"unit_length": "ft"})
    wb = load_workbook(p)
    ws = wb["Settings"]
    for r in range(1, ws.max_row + 1):
        if ws.cell(r, 1).value == "Results length unit":
            ws.cell(r, 1).value = "Length unit"
        if ws.cell(r, 1).value == "Results force unit":
            ws.cell(r, 1).value = "Force unit"
    ri = wb[xlsx_io.SHEET_RI]
    for c in range(1, ri.max_column + 1):
        if ri.cell(C.INPUT_HEADER_ROW + 1, c).value:
            ri.cell(C.INPUT_HEADER_ROW + 1, c).value = "=UnitLength"
    wb.save(p)
    xlsx_io.run_workbook(p)
    got, base = _results(p), _results(ran[1])
    for (_, g), (_, b) in zip(sorted(got.items()), sorted(base.items())):
        assert g["Mr"] == pytest.approx(b["Mr"] / 12, rel=1e-9) and g["D/C flexure"] == pytest.approx(b["D/C flexure"])
    wb = load_workbook(p)
    labels = [wb["Settings"].cell(r, 1).value for r in range(1, wb["Settings"].max_row + 1)]
    assert "Results length unit" in labels and "Length unit" not in labels
    ri = wb[xlsx_io.SHEET_RI]
    units_row = {ri.cell(C.INPUT_HEADER_ROW, c).value: ri.cell(C.INPUT_HEADER_ROW + 1, c).value
                 for c in range(1, ri.max_column + 1)}
    assert units_row["Cover"] == "in" and units_row["Mu"] == "kip-in"
    notes = [r[0].value for r in wb["Results"].iter_rows(min_col=1, max_col=1)]
    assert any(isinstance(n, str) and "Length unit = ft" in n for n in notes)


def test_validation_error_row(tmp_path):
    p = str(tmp_path / "e.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [dict(RECT, fc="abc")])
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 1
    r = _results(p)[C.RESULTS_FIRST_DATA_ROW]
    assert r["Status"] == "ERROR" and "not a number" in r["Message"]
    assert "Rect & I row 4" in r["Message"]


def test_error_summary_for_app_popup(tmp_path):
    """2026-12-10: the run summary lists the most common ERROR messages with row counts (the app's pop-up
    shows them), so a missing input that fails every row is named instead of only counted."""
    p = str(tmp_path / "es.xlsx")
    xlsx_io.build_template(p)
    csi = [[7, st, "S1", "Combination", None, -500, 10, 0, 0, 0, 3000] for st in (0, 120)]
    csi += [[7, 0, "S2", "Combination", None, -400, 10, 0, 0, 0, 2000]]
    _fill(p, [dict(RECT, fc="abc"), dict(CIRC, shear_s=None)], csi=csi)  # as the hoop spacing left blank
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 4
    (m0, n0), (m1, n1) = s["error_summary"]
    assert (n0, n1) == (3, 1) and "Circular row 4" in m0 and "required for CIRCULAR" in m0
    assert "Rect & I row 4" in m1 and "not a number" in m1
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert "Most common errors:" in html and "s.error_summary.map" in html
    ok = str(tmp_path / "ok.xlsx")
    xlsx_io.build_template(ok)
    _fill(ok, [RECT])
    assert xlsx_io.run_workbook(ok)["error_summary"] == []


def test_circular_sheet_error_names_circular_row(tmp_path):
    p = str(tmp_path / "c.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT, dict(CIRC, circ_D=None)])
    s = xlsx_io.run_workbook(p)
    assert s["errors"] == 1
    r = _results(p)[C.RESULTS_FIRST_DATA_ROW + 1]
    assert r["Input row"] == "Circular row 4" and "Circular row 4" in r["Message"] and "D" in r["Message"]


def test_relative_project_path_is_next_to_workbook(tmp_path, monkeypatch):
    p = str(tmp_path / "r.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [RECT], {"project_path": "named.aashto.json"})
    monkeypatch.chdir(tmp_path.parent)
    s = xlsx_io.run_workbook(p)
    assert s["project"] == str(tmp_path / "named.aashto.json")


def test_locked_workbook_reported(tmp_path, monkeypatch):
    p = str(tmp_path / "l.xlsx")
    xlsx_io.build_template(p)
    real_open = open

    def fake_open(path, mode="r", *a, **k):
        if path == p and "+" in mode:
            raise PermissionError(13, "locked")
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    with pytest.raises(xlsx_io.WorkbookLocked, match="close it"):
        xlsx_io.run_workbook(p)


def test_csi_frame_ends_envelope_and_notes(tmp_path):
    """Only the lowest / highest station is checked; a Max/Min envelope gives a P-min and a P-max check with
    the largest |M2|, |M3|, |V2|, |V3| (resultants); unmapped / missing frames are listed below the results."""
    p = str(tmp_path / "csi.xlsx")
    xlsx_io.build_template(p)
    csi = [[7, 0, "S1", "Combination", None, -500, 20, 10, 0, 3600, 4800],
           [7, 60, "S1", "Combination", None, -480, 99, 99, 0, 99999, 99999],   # mid-station: not checked
           [7, 120, "S1", "Combination", None, -460, 0, 0, 0, 0, 1000],
           [7, 0, "ENV", "Combination", "Max", -300, 30, 5, 0, 6000, 1200],
           [7, 0, "ENV", "Combination", "Min", -700, -40, -9, 0, -5000, -1600],
           [8, 0, "S1", "Combination", None, -500, 0, 0, 0, 0, 0]]
    _fill(p, [CIRC], csi=csi, fmap=[("7", "C1", "Bent 2"), ("9", "C1", "")])
    s = xlsx_io.run_workbook(p)
    assert (s["rows"], s["errors"]) == (4, 0)
    res = list(_results(p).values())
    assert [(r["Location"], r["Load case"]) for r in res] == [
        ("I-end (0 in)", "S1"), ("I-end (0 in)", "ENV (envelope, P min)"),
        ("I-end (0 in)", "ENV (envelope, P max)"), ("J-end (120 in)", "S1")]
    proj = json.loads((tmp_path / "csi.aashto.json").read_text(encoding="utf-8"))
    dem = proj["sections"]["C1"]["demandRows"]
    got = [(float(d["Pu"]), float(d["Mu"]), float(d["Vu"])) for d in dem]
    assert got == [pytest.approx((-500, 6000, 22.360679775)), pytest.approx((-700, 6209.669878, 41.0)),
                   pytest.approx((-300, 6209.669878, 41.0)), pytest.approx((-460, 1000, 0))]
    assert any("frame 9 has no rows" in n for n in s["notes"])
    assert any("not in 'Frame Map'" in n and "8" in n for n in s["notes"])
    wb = load_workbook(p)
    assert [wb["Frame Map"].cell(r, 4).value for r in (4, 5)] == [4, 0]
    col_a = [c.value for c in wb["Results"]["A"]]
    assert "Notes" in col_a


def test_dc_summary_sheet(ran):
    """One row per bent (Bent label, else Section ID); each check's worst D/C, its case and
    a link to that Results row."""
    _, wb, _ = ran
    book = load_workbook(wb)
    assert book.sheetnames.index("DC Summary") == book.sheetnames.index("Results") + 1
    ws = book["DC Summary"]
    heads = [ws.cell(C.RESULTS_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)]
    rows = [dict(zip(heads, [ws.cell(r, c).value for c in range(1, len(heads) + 1)]))
            for r in range(C.RESULTS_FIRST_DATA_ROW, ws.max_row + 1)]
    assert [r["Bent"] for r in rows] == ["B1", "Bent 1"]
    res = _results(wb)
    assert "Location" not in heads and "Frame" not in heads
    for i, (name, state, col) in enumerate(xlsx_io.SUMMARY_CHECKS):
        k = heads.index("D/C") + len(xlsx_io.SUMMARY_PER_CHECK) * i
        for s, ids in zip(rows, (("B1",), ("C1",))):
            cand = {r: v for r, v in res.items() if v["Section ID"] in ids and v[col] is not None
                    and (v["Limit state"] == state or
                         (state != "Extreme" and v["Limit state"] == "Strength + Service"))}
            got = [ws.cell(C.RESULTS_FIRST_DATA_ROW + rows.index(s), k + j).value for j in range(1, 5)]
            if not cand:
                assert got == [None] * 4
                continue
            worst = max(cand, key=lambda r: cand[r][col])
            assert got[0] == pytest.approx(cand[worst][col]) and got[3] == worst, name
            assert got[1] == 1.0  # no Frame Map limit
            assert got[2] == (cand[worst]["Load case"] or cand[worst]["Input row"])
    bent1 = rows[1]
    assert bent1["Section ID"] == "C1" and bent1["Frames"] == "7" and bent1["Checks"] == 2
    link = next(c for c in ws[C.RESULTS_FIRST_DATA_ROW + 1] if c.hyperlink)
    assert link.hyperlink.location == f"Results!A{link.value}" or link.hyperlink.target == f"#Results!A{link.value}"


def test_longitudinal_steel_governs_unless_report_only(tmp_path):
    p = str(tmp_path / "longitudinal.xlsx")
    xlsx_io.build_template(p)
    section = dict(CIRC, circ_D=36, circ_bar1=9, circ_n1=12, shear_s=6)
    _fill(p, [section], csi=[[7, 0, "S1", "Combination", None, 0, 250, 0, 0, 0, 3500]])
    wb = load_workbook(p)
    ext = [[7, 0, "EQ", "Combination", None, 0, 0, 0, 3700, 0, 5100]]
    for i, line in enumerate(CSI_HEAD + ext, xlsx_io.FORCES_FIRST_ROW):
        for j, v in enumerate(line, 1):
            wb[xlsx_io.SHEET_FORCES_EXT].cell(i, j, v)
    wb.save(p)
    for strength, extreme in [(True, True), (False, True), (True, False), (False, False)]:
        if not (strength and extreme):
            wb = load_workbook(p)
            settings = {r[0].value: r[1] for r in wb["Settings"].rows}
            settings["Enforce longitudinal steel (Strength)"].value = strength
            settings["Enforce longitudinal steel (Extreme)"].value = extreme
            wb.save(p)
        xlsx_io.run_workbook(p)
        rows = list(_results(p).values())
        ws = load_workbook(p)["DC Summary"]
        enabled = {}
        for result, enforce, eq in zip(rows, (strength, extreme), ("5.7.3.5-1", "5.7.3.6.3-1")):
            dc = result["D/C longitudinal steel"]
            assert dc > 1
            assert result["Status"] == ("NG" if enforce else "OK")
            assert result["Check mode"] == ("Enforced" if enforce else "Report only")
            label = "Longitudinal steel - " + result["Limit state"]
            col = next(c.column for c in ws[1] if str(c.value).startswith(label))
            assert ws.cell(4, col).value == dc
            assert ws.cell(4, col + 2).value == result["Load case"]
            if enforce:
                assert eq in result["Message"]
                enabled[label] = dc
        assert ws["F4"].value == ("NG" if enabled else "OK")
        if enabled:
            assert ws["H4"].value == max(enabled, key=enabled.get)
            assert ws["G4"].value == max(enabled.values())
        else:
            assert ws["G4"].value < 1


def test_governing_cases_reuse_full_and_apply_current_settings(tmp_path):
    p = str(tmp_path / "iteration.xlsx")
    xlsx_io.build_template(p)
    forces = [[7, 0, "S1", "Combination", None, -500, v, 0, 0, 0, m]
              for v, m in [(5, 100), (10, 8000), (80, 2000), (5, 300)]]
    _fill(p, [CIRC], {"ieff_at_mu": False}, csi=forces)
    assert xlsx_io.run_workbook(p)["rows"] == 4
    wb = load_workbook(p)
    settings = {r[0].value: r[1] for r in wb["Settings"].rows}
    settings["Analysis Type"].value = "Governing Cases Only"
    settings["Ieff at Mu"].value = True
    wb["Circular"]["I4"] = 18
    wb.save(p)
    for _ in range(2):
        result = xlsx_io.run_workbook(p)
        rows = list(_results(p).values())
        assert len(rows) == result["rows"] < 4
        assert {8000, 2000} <= {r["Mu"] for r in rows}
        assert all(r["Ieff (M-φ, at Mu)"] for r in rows)
        assert "Governing Cases Only" in load_workbook(p)["DC Summary"]["A1"].value
    wb = load_workbook(p)
    wb[xlsx_io.SHEET_FORCES].cell(xlsx_io.FORCES_FIRST_ROW + 3, 11).value = 9000
    wb.save(p)
    with pytest.raises(ValueError, match="Run Full"):
        xlsx_io.run_workbook(p)


def test_governing_cases_require_full(tmp_path):
    p = str(tmp_path / "missing.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [CIRC], {"analysis_type": "Governing Cases Only"})
    with pytest.raises(ValueError, match="Run Full"):
        xlsx_io.run_workbook(p)


def test_ieff_at_mu_switch_off(tmp_path, ran):
    """Settings 'Ieff at Mu' = FALSE leaves the at-Mu columns blank; every other result is unchanged."""
    p = str(tmp_path / "off.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS, {"ieff_at_mu": False})
    assert xlsx_io.run_workbook(p)["errors"] == 0
    off, on = list(_results(p).values()), list(_results(ran[1]).values())
    at_mu = ("Ieff (M-φ, at Mu)", "Ieff/Ig (M-φ, at Mu)")
    assert all(r[h] is None for r in off for h in at_mu)
    assert any(r[at_mu[0]] is not None for r in on)
    for a, b in zip(off, on):
        assert {h: v for h, v in a.items() if h not in at_mu + ("Message",)} == \
               {h: v for h, v in b.items() if h not in at_mu + ("Message",)}


def test_ieff_at_ms_switch_off(tmp_path, ran):
    """2026-12-10: Settings 'Ieff at Ms' = FALSE skips the M-φ curve at each row's Ms / Ps (most of a service
    row's run time): the at-Ms columns go blank on rows with service demands, while crack control (fss calc.,
    fss for s,max, s,max, D/C crack, status) and every strength result stay identical; Ieff at Mu still runs."""
    p = str(tmp_path / "offms.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS, {"ieff_at_ms": False})
    assert xlsx_io.run_workbook(p)["errors"] == 0
    off, on = list(_results(p).values()), list(_results(ran[1]).values())
    at_ms = ("Ieff (M-φ, at Ms)", "Ieff/Ig (M-φ, at Ms)")
    b1_off = next(r for r in off if r["Section ID"] == "B1" and r["Ms"])  # Rect & I row with Ps / Ms
    b1_on = next(r for r in on if r["Section ID"] == "B1" and r["Ms"])
    assert all(b1_off[h] is None for h in at_ms) and b1_on[at_ms[0]] is not None
    assert b1_off["Ieff (M-φ, at Mu)"] == pytest.approx(b1_on["Ieff (M-φ, at Mu)"])
    same = ("fss calc.", "fss for s,max", "s bars", "s,max (crack)", "D/C crack", "Crack status", "Status",
            "Mr", "D/C flexure", "Vr (selected)", "D/C shear", "D/C torsion")
    for a, b in zip(off, on):
        assert {h: a[h] for h in same} == {h: b[h] for h in same}


def test_old_circular_layout_rejected(tmp_path):
    p = str(tmp_path / "old.xlsx")
    xlsx_io.build_template(p)
    wb = load_workbook(p)
    ws = wb[xlsx_io.SHEET_CIRC]
    ws.cell(C.INPUT_HEADER_ROW, ws.max_column + 1, "Pu")
    wb.save(p)
    with pytest.raises(ValueError, match="old layout"):
        xlsx_io.run_workbook(p)


def _add_external_link(path):
    """Mimic Excel (OneDrive file): one external-link part with TWO relationships, and the
    externalBook pointing at the second one (rId2)."""
    import re
    import zipfile
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    link = (f'<externalLink xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{rel_ns}">'
            '<externalBook r:id="rId2"><sheetNames><sheetName val="Forces"/></sheetNames></externalBook>'
            '</externalLink>')
    link_rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 f'<Relationship Id="rId1" Type="{rel_ns}/externalLinkPath" '
                 'Target="https://example.sharepoint.com/Forces.xlsx" TargetMode="External"/>'
                 f'<Relationship Id="rId2" Type="{rel_ns}/externalLinkPath" '
                 'Target="Forces.xlsx" TargetMode="External"/></Relationships>')
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["xl/externalLinks/externalLink1.xml"] = link.encode()
    parts["xl/externalLinks/_rels/externalLink1.xml.rels"] = link_rels.encode()
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
        b"</Types>", b'<Override PartName="/xl/externalLinks/externalLink1.xml" ContentType="application/'
                     b'vnd.openxmlformats-officedocument.spreadsheetml.externalLink+xml"/></Types>')
    parts["xl/_rels/workbook.xml.rels"] = parts["xl/_rels/workbook.xml.rels"].replace(
        b"</Relationships>", f'<Relationship Id="rIdX1" Type="{rel_ns}/externalLink" '
                             f'Target="/xl/externalLinks/externalLink1.xml"/></Relationships>'.encode())
    parts["xl/workbook.xml"] = re.sub(rb"(</sheets>)", rb'\1<externalReferences><externalReference '
                                      rb'r:id="rIdX1"/></externalReferences>', parts["xl/workbook.xml"])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in parts.items():
            z.writestr(n, d)


def test_external_link_relationship_survives_run(tmp_path):
    """Regression 2026-12-09: a workbook with formulas linking to another workbook could not be opened
    in Excel after the run (externalBook r:id pointed at a relationship openpyxl had dropped)."""
    import re
    import zipfile
    p = str(tmp_path / "linked.xlsx")
    xlsx_io.build_template(p)
    _fill(p, ROWS)
    _add_external_link(p)
    assert len(load_workbook(p)._external_links) == 1
    xlsx_io.run_workbook(p)
    with zipfile.ZipFile(p) as z:
        book_id = re.search(rb'<externalBook r:id="([^"]+)"', z.read("xl/externalLinks/externalLink1.xml"))
        rels = z.read("xl/externalLinks/_rels/externalLink1.xml.rels")
    targets = dict((i, t) for t, i in re.findall(rb'Target="([^"]+)"[^>]*Id="([^"]+)"', rels)) | \
        dict(re.findall(rb'Id="([^"]+)"[^>]*Target="([^"]+)"', rels))
    assert targets.get(book_id.group(1)) == b"Forces.xlsx"


def test_extreme_settings_rows_and_legacy_flexure_row(tmp_path, ran):
    """2026-12-10: Settings 'Extreme Event' group (expected yield default TRUE, φ overrides); an older workbook
    without these rows gets them appended by the run. The old 'Flexure: expected steel yield' row no longer
    changes the Strength rows (they use fy); TRUE gives a note."""
    p = str(tmp_path / "fye.xlsx")
    xlsx_io.build_template(p)
    wb = load_workbook(p)
    ws = wb["Settings"]
    label = "Extreme: expected steel yield (flexure)"
    r = next(x for x in range(1, ws.max_row + 1) if ws.cell(x, 1).value == label)
    ws.cell(r, 1).value, ws.cell(r, 2).value = C.LEGACY_FLEX_EXP_LABEL, True  # older workbook row
    wb.save(p)
    _fill(p, ROWS)
    s = xlsx_io.run_workbook(p)
    assert any("no longer used" in n for n in s["notes"])
    ws = load_workbook(p)["Settings"]
    added = [x for x in range(1, ws.max_row + 1) if ws.cell(x, 1).value == label]
    assert len(added) == 1 and ws.cell(added[0], 2).value is True
    notes = {ws.cell(x, 1).value: ws.cell(x, 4).value or "" for x in range(1, ws.max_row + 1)}
    assert "5.12.5.3.4b" in notes["Extreme: override φf (tension-controlled)"]
    assert "Not used since 2026-12-10" in notes[C.LEGACY_FLEX_EXP_LABEL]
    got, nom = list(_results(p).values()), list(_results(ran[1]).values())
    assert [abs(a["Mr"]) for a in got] == [abs(b["Mr"]) for b in nom]  # Strength rows stay nominal


def test_circular_sheet_band_and_calculated_columns(tmp_path, monkeypatch):
    """2026-12-09: Cover on 'Circular' sits in the Circular band (was a stray 'Rect / I geometry' label);
    calculated ρ (As/Ag) and s clear columns at the right end (s clear shaded red below the engine's
    minimum), ignored by the reader; older workbooks get them on the next run. The formula values were
    cross-checked against circ_engine with an Excel formula engine (radial / tangential, ring 2 on / off)."""
    from openpyxl.utils import get_column_letter

    def check(path, orient_cols=True):
        ws = load_workbook(path)[xlsx_io.SHEET_CIRC]
        band = [ws.cell(C.INPUT_HEADER_ROW - 1, c).value for c in range(1, ws.max_column + 1)]
        heads = [ws.cell(C.INPUT_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)]
        assert "Rect / I geometry" not in band
        assert heads[-5:] == list(xlsx_io.CIRC_CALC) and heads[6] == "D"
        assert heads[:2] == ["Section ID", "Section status"]
        status = ws["B4"].value
        total = get_column_letter(len(heads) - 2)
        assert f"{total}4<=1%" in status and f"{total}4>4%" in status
        assert 'Spacing R1' in status and 'Spacing R2' in status and "CircAggSize" in status
        rho1 = ws.cell(C.INPUT_FIRST_DATA_ROW, len(heads) - 4).value
        assert rho1.startswith("=IFERROR(") and "{2,3,4,5,6,7,8,9,10,11,14,18},{0.05,0.11,0.2,0.31" in rho1
        assert "/(PI()*G4^2/4)" in rho1
        s1 = ws.cell(C.INPUT_FIRST_DATA_ROW, len(heads) - 1).value
        assert "SIN(PI()/" in s1 and "SQRT(3)" in s1
        assert ('="radial"' in s1) is orient_cols  # no orientation columns (older sheet) = tangential
        rules = [str(cf.sqref) for cf in ws.conditional_formatting]
        for k in (2, 1):
            L = get_column_letter(len(heads) - k + 1)
            assert any(r.startswith(f"{L}{C.INPUT_FIRST_DATA_ROW}:") for r in rules)
        return heads

    p = str(tmp_path / "new.xlsx")
    xlsx_io.build_template(p)
    check(p)
    _fill(p, ROWS)
    summary = xlsx_io.run_workbook(p)
    assert not any("Section ID is blank" in n for n in summary["notes"])
    assert summary["errors"] == 0

    old = str(tmp_path / "old.xlsx")
    orig = xlsx_io.sheet_columns
    with monkeypatch.context() as m:  # template as written before 2026-12-09
        m.setattr(xlsx_io, "_add_circ_calc", lambda ws, ag="0.75": False)
        m.setattr(xlsx_io, "sheet_columns", lambda sheet: [
            c._replace(group="Rect / I geometry") if c.key == "cover" else c for c in orig(sheet)
            if c.key not in ("circ_orient1", "circ_orient2")])
        xlsx_io.build_template(old)
    ws = load_workbook(old)[xlsx_io.SHEET_CIRC]
    assert ws.cell(C.INPUT_HEADER_ROW - 1, 5).value == "Rect / I geometry"
    assert xlsx_io.CIRC_RHO[0] not in [ws.cell(C.INPUT_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)]
    _fill(old, ROWS)
    assert xlsx_io.run_workbook(old)["errors"] == 0
    check(old, orient_cols=False)


def test_conditional_formats_are_excel_legal(tmp_path):
    """2026-12-10: Excel refuses a workbook ('We found a problem with some content') whose conditional-
    format formulas hold array constants or other-sheet references; the s clear rule used both. The bar
    table and ag now go through defined names, and a run replaces a rule written the old way."""
    from openpyxl.formatting.rule import FormulaRule

    def bad_rules(path):
        wb = load_workbook(path)
        return [f for ws in wb for cf in ws.conditional_formatting for r in cf.rules
                for f in (r.formula or []) if "{" in f or "!" in f]

    p = str(tmp_path / "t.xlsx")
    xlsx_io.build_template(p)
    assert bad_rules(p) == []
    wb = load_workbook(p)
    assert {"CircBarSizes", "CircBarDiams", "CircAggSize"} <= set(wb.defined_names)
    ws = wb[xlsx_io.SHEET_CIRC]
    sqref = next(str(cf.sqref) for cf in ws.conditional_formatting
                 if any("CircAggSize" in f for r in cf.rules for f in r.formula))
    ws.conditional_formatting.add(sqref, FormulaRule(formula=['AND(1,LOOKUP(1,{1,2},{3,4})>Settings!$B$11)']))
    wb.save(p)
    assert bad_rules(p)
    _fill(p, ROWS)
    assert xlsx_io.run_workbook(p)["errors"] == 0
    assert bad_rules(p) == []
    rules = [r for cf in load_workbook(p)[xlsx_io.SHEET_CIRC].conditional_formatting for r in cf.rules]
    assert sum("CircAggSize" in r.formula[0] for r in rules) == 2


def test_strict_crack_dc_in_workbook(tmp_path):
    p = str(tmp_path / "strict.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [CIRC], settings={"crack_mode": "strict", "ieff_at_ms": False})
    wb = load_workbook(p)
    svc = [[7, station, "SVC1", "Combination", None, 0, 0, 0, 0, 0, moment]
           for station, moment in [(0, 12000), (120, 7000)]]
    for i, line in enumerate(CSI_HEAD + svc):
        for j, value in enumerate(line):
            wb[xlsx_io.SHEET_FORCES_SVC].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, value)
    wb.save(p)
    assert xlsx_io.run_workbook(p)["errors"] == 0
    high, low = [r for r in _results(p).values() if r["Limit state"] == "Service"]
    assert high["Crack status"] == "Spacing" and high["Status"] == "NG"
    assert high["D/C crack"] == pytest.approx(high["s bars"] / high["s,max (crack)"])
    assert "Warning" not in high["Message"]
    assert low["Crack status"] == "Stress" and low["Status"] == "OK"
    assert low["D/C crack"] == pytest.approx(low["fss calc."] / 36)


def test_spiral_torsion_threshold_and_zero_capacity_in_excel(tmp_path):
    p = str(tmp_path / "spiral.xlsx")
    xlsx_io.build_template(p)
    control = dict(CIRC, circ_D=36, circ_bar1=9, circ_n1=12, shear_s=6, circ_trans_type="spiral")
    _fill(p, [control], csi=[[7, x, "T", "Combination", None, 0, 0, 0, tu, 0, 0]
                            for x, tu in [(0, 100), (120, 800)]])
    xlsx_io.run_workbook(p)
    low, high = _results(p).values()
    assert low["Tr"] == high["Tr"] == 0
    assert low["D/C torsion"] is None and low["Status"] == "OK"
    assert high["D/C torsion"] == "inf" and high["Status"] == "NG"


def test_circular_torsion_and_impossible_ring_in_results(tmp_path):
    p = str(tmp_path / "circular.xlsx")
    xlsx_io.build_template(p)
    control = dict(CIRC, circ_D=36, circ_bar1=9, circ_n1=12, shear_s=6, fy_trans=80)
    bad = dict(control, circ_ring2=True, circ_n2=12, circ_bar2=9, circ_Dr2=40)
    _fill(p, [control], csi=[[7, 0, "T", "Combination", None, 0, 0, 0, 4400, 0, 0]])
    xlsx_io.run_workbook(p)
    result = next(iter(_results(p).values()))
    assert result["Status"] == "NG"
    assert result["Tr"] == pytest.approx(4325.835, abs=.001)
    _fill(p, [bad], csi=[[7, 0, "M", "Combination", None, 0, 0, 0, 0, 0, 10000]])
    xlsx_io.run_workbook(p)
    result = next(iter(_results(p).values()))
    assert result["Status"] == "ERROR" and "ring 2" in result["Message"]


def test_strength_and_service_force_sheets(tmp_path):
    """2026-12-10 (user request): 'CSI Forces Strength' rows run flexure / shear / torsion only,
    'CSI Forces Service' rows crack control only (Ps = P, Ms = hypot(M2, M3)); Results 'Limit state' tells
    them apart and blanks the other limit state's columns; the DC Summary has a crack-control block."""
    p = str(tmp_path / "svc.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [CIRC])
    wb = load_workbook(p)
    svc = [[7, 0, "SVC1", "Combination", None, 0, 0, 0, 0, 7200, 9600],          # Ms = 12000: cracked, NG
           [7, 120, "SVC1", "Combination", None, -400, 0, 0, 0, 0, 2500]]       # 5.6.7 does not apply
    for i, line in enumerate(CSI_HEAD + svc):
        for j, v in enumerate(line):
            wb[xlsx_io.SHEET_FORCES_SVC].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, v)
    wb.save(p)
    s = xlsx_io.run_workbook(p)
    assert (s["rows"], s["errors"]) == (3, 0)
    rows = list(_results(p).items())
    st, sv1, sv2 = (v for _, v in rows)
    assert [v["Limit state"] for v in (st, sv1, sv2)] == ["Strength", "Service", "Service"]
    strength_only = ("Pu", "Mu", "Mr", "D/C flexure", "Vu", "D/C shear", "Tu", "D/C torsion",
                     "D/C longitudinal steel", "Check mode",
                     "Ieff (M-φ, at Mu)")
    service_only = ("Ps", "Ms", "fss calc.", "fss for s,max", "s bars", "s,max (crack)", "Crack status",
                    "Crack check applies", "Ieff (M-φ, at Ms)")
    assert st["D/C flexure"] is not None and all(st[k] is None for k in service_only)
    for v in (sv1, sv2):
        assert all(v[k] is None for k in strength_only)
    assert (sv1["Ps"], sv1["Ms"]) == (0, pytest.approx(12000)) and sv2["Ps"] == -400
    assert sv1["Crack check applies"] == "TRUE" and sv1["Status"] == "NG"
    assert sv1["D/C crack"] == pytest.approx(sv1["s bars"] / sv1["s,max (crack)"]) and sv1["D/C crack"] > 1
    assert sv1["Message"] == ("Not satisfied: crack control; "
                              "Warning: fss > 0.6·fy (5.6.7 limit; not counted as NG)")  # 2026-12-10
    # fss columns as the app's Service subtab: above 0.6 fy the capped mode uses the calculated fss (CC1)
    assert sv1["fss calc."] > 36 and sv1["fss for s,max"] == pytest.approx(sv1["fss calc."])
    assert sv1["fss > 0.6·fy"] == "TRUE"
    assert sv2["Crack check applies"] == "FALSE" and sv2["D/C crack"] is None and sv2["Status"] == "OK"
    assert sv2["s,max (crack)"] is None  # 2026-12-11: no s,max where 5.6.7 does not apply
    book = load_workbook(p)
    assert book["Frame Map"].cell(C.INPUT_FIRST_DATA_ROW, 4).value == 3
    ws = book["DC Summary"]
    heads = [ws.cell(C.RESULTS_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)]
    k = heads.index("D/C") + len(xlsx_io.SUMMARY_PER_CHECK) * [n for n, _, _ in xlsx_io.SUMMARY_CHECKS].index("Crack control")
    got = [ws.cell(C.RESULTS_FIRST_DATA_ROW, k + j).value for j in range(1, 5)]
    assert heads[k] == "D/C" and got[0] == pytest.approx(sv1["D/C crack"])
    assert got[2] == "SVC1" and got[3] == rows[1][0]
    dem = json.loads((tmp_path / "svc.aashto.json").read_text(encoding="utf-8"))["sections"]["C1"]["demandRows"]
    assert [(float(d["Mu"]), float(d["Ms"])) for d in dem] == [(8000, 0), (0, 12000), (0, 2500)]


@pytest.mark.parametrize("old_name", xlsx_io.LEGACY_FORCES)
def test_legacy_csi_forces_sheet_renamed(tmp_path, old_name):
    """A workbook with an older strength sheet ('CSI Forces' before 2026-12-10, 'CSI Forces Strength-Extreme'
    on 2026-12-10) still runs (its rows are strength checks); the run renames it and adds empty Extreme and
    Service sheets after it."""
    p = str(tmp_path / "old.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [CIRC])
    wb = load_workbook(p)
    del wb[xlsx_io.SHEET_FORCES_SVC]
    del wb[xlsx_io.SHEET_FORCES_EXT]
    wb[xlsx_io.SHEET_FORCES].title = old_name
    wb[old_name].cell(1, 1, "Paste the CSiBridge 'Element Forces - Frames' table here")
    wb.save(p)
    s = xlsx_io.run_workbook(p)
    assert (s["rows"], s["errors"]) == (1, 0)
    assert [v["Limit state"] for v in _results(p).values()] == ["Strength"]
    names = load_workbook(p).sheetnames
    assert old_name not in names
    i = names.index(xlsx_io.SHEET_FORCES)
    assert names[i + 1:i + 3] == [xlsx_io.SHEET_FORCES_EXT, xlsx_io.SHEET_FORCES_SVC]
    assert load_workbook(p)[xlsx_io.SHEET_FORCES].cell(1, 1).value.startswith("Strength combinations")


def test_run_rewrites_instructions(tmp_path):
    """The Instructions sheet is app-owned: a run replaces stale text (e.g. the pre-2026-12-10 'Crack status is
    also NG when fss > 0.6·fy') with the current instructions."""
    p = str(tmp_path / "ins.xlsx")
    xlsx_io.build_template(p)
    wb = load_workbook(p)
    wb["Instructions"].cell(3, 1, "  is FALSE ... Crack status is also NG when")
    wb["Instructions"].cell(200, 1, "stale line")
    wb.save(p)
    _fill(p, [CIRC])
    xlsx_io.run_workbook(p)
    col = [c.value for c in load_workbook(p)["Instructions"]["A"]]
    assert [v for v in col if v is not None] == [x for x in xlsx_io.INSTRUCTIONS if x]
    assert any("fss calc." in str(v) for v in col)


def test_extreme_force_sheet(tmp_path):
    """2026-12-10 (user request): 'CSI Forces Extreme' rows get the Strength checks with the Settings
    'Extreme Event' setup (φ = 1.0, fye for flexure by default); the project file carries them as the page's
    Extreme demands (PuE..TuE) and the setup."""
    p = str(tmp_path / "ext.xlsx")
    xlsx_io.build_template(p)
    ext = [[7, 0, "EQ1", "Combination", None, -500, 30, 40, 0, 0, 8000]]
    _fill(p, [CIRC], csi=ext)  # the same forces on the Strength sheet, for comparison
    wb = load_workbook(p)
    for i, line in enumerate(CSI_HEAD + ext):
        for j, v in enumerate(line):
            wb[xlsx_io.SHEET_FORCES_EXT].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, v)
    wb.save(p)
    s = xlsx_io.run_workbook(p)
    assert (s["rows"], s["errors"]) == (2, 0)
    assert any(n.startswith("Extreme Event rows: φf = 1.0") for n in s["notes"])
    st, ex = _results(p).values()
    assert (st["Limit state"], ex["Limit state"]) == ("Strength", "Extreme")
    assert (st["Pu"], st["Mu"]) == (ex["Pu"], ex["Mu"]) == (-500, 8000)
    assert ex["Vu"] == pytest.approx(50) and ex["Ps"] is None and ex["D/C crack"] is None
    assert ex["Mr"] > st["Mr"] and ex["Vr (selected)"] == pytest.approx(st["Vr (selected)"] / 0.9, rel=1e-6)
    proj = json.loads((tmp_path / "ext.aashto.json").read_text(encoding="utf-8"))["sections"]["C1"]
    d0, d1 = proj["demandRows"]
    assert d0["PuE"] is None and (d1["Pu"], d1["Mu"], d1["PuE"], d1["MuE"]) == (0, 0, -500, 8000)
    assert proj["inputs"]["ext_exp_s"] is True


def test_run_progress_reports_rows_and_limit_states(tmp_path):
    """2026-12-11 (user request): run_workbook(progress) reports the reading / writing phases and, per demand
    row, {done, total, section, limit} (the app's progress bar shows % and Strength / Extreme / Service)."""
    p = str(tmp_path / "prog.xlsx")
    xlsx_io.build_template(p)
    st = [[7, 0, "S1", "Combination", None, -500, 30, 0, 0, 0, 8000]]
    _fill(p, [RECT, CIRC], csi=st)
    wb = load_workbook(p)
    for sheet, line in ((xlsx_io.SHEET_FORCES_EXT, [7, 0, "EQ1", "Combination", None, -500, 30, 0, 0, 0, 9000]),
                        (xlsx_io.SHEET_FORCES_SVC, [7, 0, "SV1", "Combination", None, 0, 0, 0, 0, 0, 3000])):
        for i, ln in enumerate(CSI_HEAD + [line]):
            for j, v in enumerate(ln):
                wb[sheet].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, v)
    wb.save(p)
    got = []
    s = xlsx_io.run_workbook(p, got.append)
    assert (s["rows"], s["errors"]) == (4, 0)
    assert got[0] == {"phase": "Reading workbook"} and got[-1] == {"phase": "Writing Results sheet"}
    rows = [g for g in got if "phase" not in g]
    assert all(g["total"] == 4 for g in rows)
    assert [g["done"] for g in rows] == [0, 1, 2, 3, 4]
    assert [g["limit"] for g in rows[:-1]] == ["Strength + Service", "Strength", "Extreme", "Service"]
    assert {g["section"] for g in rows[:-1]} == {RECT["section_id"], "C1"}


@pytest.mark.parametrize("legacy", [False, True])
def test_frame_map_labels_per_limit_state_and_flexure_limit(tmp_path, legacy):
    """Separate limits control status, summary and chart; older shared limits still apply to both."""
    import zipfile
    p = str(tmp_path / "lim.xlsx")
    xlsx_io.build_template(p)
    st = [[7, 0, "S1", "Combination", None, -500, 30, 0, 0, 0, 8000]]
    _fill(p, [CIRC], csi=st, fmap=[("7", "C1", "A8", None, "E7", "S7", "1%")])
    wb = load_workbook(p)
    fm = wb[xlsx_io.SHEET_MAP]
    if legacy:
        fm["G2"] = "D/C limit flexure"
        fm["H2"] = None
    else:
        fm["H4"] = 1.0
    for sheet, line in ((xlsx_io.SHEET_FORCES_EXT, [["E7", 0, "EQ1", "Combination", None, -500, 30, 0, 0, 0, 8000],
                                                    [7, 0, "EQ1", "Combination", None, -500, 30, 0, 0, 0, 8000]]),
                        (xlsx_io.SHEET_FORCES_SVC, [["S7", 0, "SV1", "Combination", None, 0, 0, 0, 0, 0, 2000]])):
        for i, ln in enumerate(CSI_HEAD + line):
            for j, v in enumerate(ln):
                wb[sheet].cell(xlsx_io.FORCES_FIRST_ROW + i, j + 1, v)
    wb.save(p)
    s = xlsx_io.run_workbook(p)
    assert (s["rows"], s["errors"]) == (3, 0)
    assert any("not in 'Frame Map'" in n and xlsx_io.SHEET_FORCES_EXT in n and ": 7" in n for n in s["notes"])
    st_r, ex_r, sv_r = _results(p).values()
    assert [(v["Frame"], v["Limit state"]) for v in (st_r, ex_r, sv_r)] == [
        ("7", "Strength"), ("E7", "Extreme"), ("S7", "Service")]
    ex_limit = 0.01 if legacy else 1.0
    assert st_r["D/C limit flexure"] == 0.01 and st_r["Status"] == "NG"
    assert st_r["Message"].startswith(f"Not satisfied: flexure D/C {st_r['D/C flexure']:.3f} > limit 0.010 (Frame Map)")
    assert 0.01 < ex_r["D/C flexure"] <= 1
    assert ex_r["D/C limit flexure"] == ex_limit
    assert ex_r["Status"] == ("NG" if legacy else "OK")
    assert sv_r["D/C limit flexure"] is None
    wb = load_workbook(p)
    ws = wb["DC Summary"]
    fm = wb[xlsx_io.SHEET_MAP]
    assert [fm["G4"].value, fm["H4"].value] == ["1%", "1%" if legacy else 1.0]
    heads = [ws.cell(C.RESULTS_HEADER_ROW, c).value for c in range(1, ws.max_column + 1)]
    row = [ws.cell(C.RESULTS_FIRST_DATA_ROW, c).value for c in range(1, len(heads) + 1)]
    assert row[0] == "A8" and row[heads.index("Status")] == "NG" and row[heads.index("Frames")] == "7, E7, S7"
    assert heads[6:10] == ["Max utilization", "Governing check", "D/C", "Limit"]
    assert row[7] == ("Flexure - Strength" if st_r["D/C flexure"] / 0.01 >= ex_r["D/C flexure"] / ex_limit
                      else "Flexure - Extreme")
    assert row[17] == 1.0  # shear: no user limit
    assert row[8:11] == [st_r["D/C flexure"], 0.01, "S1"]
    assert row[12:15] == [ex_r["D/C flexure"], ex_limit, "EQ1"]
    assert row[heads.index("Max utilization")] == pytest.approx(
        max(st_r["D/C flexure"] / 0.01, ex_r["D/C flexure"] / ex_limit))
    assert [point.idx for point in ws._charts[-1].series[0].dPt] == [0]
    assert row[11] == C.RESULTS_FIRST_DATA_ROW and row[15] == C.RESULTS_FIRST_DATA_ROW + 1
    assert [s.tx.v for s in ws._charts[0].series] == ["Strength", "Extreme"]
    assert [s.val.numRef.f for s in ws._charts[0].series] == [
        "'DC Summary'!$I$4", "'DC Summary'!$M$4"]
    if not legacy:
        assert [s.val.numRef.f for s in ws._charts[0]._charts[1].series] == [
            "'DC Summary'!$J$4", "'DC Summary'!$N$4"]
        assert [len(s.dPt) for s in ws._charts[0].series] == [1, 0]
    assert ws._charts[-1].series[0].val.numRef.f == "'DC Summary'!$G$4"
    with zipfile.ZipFile(p) as z:
        assert len([n for n in z.namelist() if n.startswith("xl/charts/chart")]) >= 2


@pytest.mark.parametrize("cell, want", [(None, None), ("", None), (0.86, 0.86), ("86%", 0.86), (86, 0.86),
                                        ("0.9", 0.9), ("abc", None), (0, None), (-0.5, None)])
def test_parse_dc_limit(cell, want):
    got, _ = xlsx_io._parse_dc_limit(cell)
    assert got == (pytest.approx(want) if want is not None else None)


def test_old_frame_map_gets_new_columns(tmp_path):
    """A Frame Map from before 2026-12-11 (Frame, Section ID, Bent, Rows checked only) still runs and gets the
    per-state frame labels and flexure limits on the run."""
    p = str(tmp_path / "oldmap.xlsx")
    xlsx_io.build_template(p)
    _fill(p, [CIRC])
    wb = load_workbook(p)
    ws = wb[xlsx_io.SHEET_MAP]
    for c in range(5, 9):
        ws.cell(C.INPUT_HEADER_ROW, c).value = None
        ws.cell(C.INPUT_HEADER_ROW + 1, c).value = None
    wb.save(p)
    assert xlsx_io.run_workbook(p)["errors"] == 0
    ws = load_workbook(p)[xlsx_io.SHEET_MAP]
    assert [ws.cell(C.INPUT_HEADER_ROW, c).value for c in range(1, 9)] == [m[0] for m in xlsx_io.MAP_COLUMNS]


def test_progress_reporter_throttles_and_pushes_to_page():
    """api._batch_progress_reporter: row updates throttled, phases and the final row always sent, and a
    failing window never breaks the batch."""
    import api

    class Win:
        def __init__(self):
            self.js = []

        def evaluate_js(self, s):
            self.js.append(s)

    a = api.Api()
    a.window = Win()
    rep = a._batch_progress_reporter(min_interval=3600)
    rep({"phase": "Reading workbook"})
    for i in range(5):
        rep({"done": i, "total": 5, "section": "B1", "limit": "Strength"})
    rep({"done": 5, "total": 5, "section": "", "limit": ""})
    assert len(a.window.js) == 2 and all(s.startswith("window.batchProgress && batchProgress(") for s in a.window.js)
    assert '"done": 5' in a.window.js[-1]

    class Broken:
        def evaluate_js(self, s):
            raise RuntimeError("window closed")
    a.window = Broken()
    a._batch_progress_reporter()({"phase": "Writing Results sheet"})  # no exception


def test_ui_buttons_wired():
    html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert 'onclick="runExcelBatch()"' in html and 'onclick="excelBatchTemplate()"' in html
    assert "pywebview.api.run_excel_batch()" in html and "applyProjectData(r.project)" in html
    assert 'id="batchProgress"' in html and "function batchProgress(p)" in html and "hideBatchProgress()" in html
